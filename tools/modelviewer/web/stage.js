// The 3D side of the viewer: loads a model, paints it with the game's shaders (WorldLighting::paint
// and CharacterModel in client/src do the same in the game) and draws it from any side into a canvas.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/addons/libs/meshopt_decoder.module.js";
import { GodotShaders } from "./godot_shader.js";

// What lights the world: WorldLighting::set_room (client/src/world_lighting.cpp)
const LIGHTS = {
	outdoors: { turn: [-49, 32], sun: [1, 0.955, 0.86], energy: 0.46, shadow: 0.67, sky: [0.6, 0.63, 0.79], skyEnergy: 0.46 },
	indoors: { turn: [-65, 24], sun: [1, 0.925, 0.82], energy: 0.25, shadow: 0.56, sky: [0.78, 0.74, 0.79], skyEnergy: 0.5 },
};
/** How steeply the game looks down (world_view_3d.cpp). */
export const GAME_PITCH = 52;
const STEAM_RISES = 0.58; // in tiles (steam.gdshader)
const FOV = 26;
// MovingSurfaces and SharedFinishes of world_lighting.cpp, by material name
const MOVING = {
	water_pool: "pool", water_flow: "flow", water_dribble: "dribble", water_puddle: "puddle", water_spring: "spring",
	water_fall: "waterfall", water_fall_pool: "waterfall_pool", water_foam: "foam", steam: "steam", flag: "flag",
};
const SOIL = "soft_soil"; // of WorldTerrain's Grounds (world_terrain.cpp); its picture is in the ground's atlas
const FINISHES = { set_glass: "glass", set_wood: "wood", set_metal: "metal", set_painted_metal: "painted_metal", set_stone: "stone" };
const WALK_SPEED = { Walk: 1.45, Run: 1.25 }; // character_model.cpp
const GROUND = [0.3, 0.42, 0.27];
const KEPT = 24; // models in memory

// A material the game leaves to Godot: a light, glass one sees through
const STANDARD = `
uniform vec4 albedo = vec4(1.0);
uniform sampler2D paint_map : source_color, hint_default_white;
uniform vec3 glow = vec3(0.0);
uniform sampler2D glow_map : hint_default_white;
uniform float surface_roughness = 1.0;
uniform float metal = 0.0;

void fragment() {
	vec4 paint = albedo * texture(paint_map, UV);
	ALBEDO = paint.rgb;
	EMISSION = glow * texture(glow_map, UV).rgb;
	ROUGHNESS = surface_roughness;
	METALLIC = metal;
TRANSPARENT}
`;

const srgb = (c) => (c <= 0.0031308 ? c * 12.92 : 1.055 * c ** (1 / 2.4) - 0.055);
const linear = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);

/** A texture's colours as they are stored: that is what the Compatibility renderer shades with. */
function stored(texture) {
	if (texture && texture.colorSpace !== THREE.NoColorSpace) {
		texture.colorSpace = THREE.NoColorSpace;
		texture.needsUpdate = true;
	}
	return texture;
}

/** The meshes of a node: down to the next node with a name, since packing puts nodes of its own in between. */
function ownMeshes(node) {
	const below = node.children.filter((c) => !c.userData.name).flatMap(ownMeshes);
	return node.isMesh ? [node, ...below] : below;
}

function boxOf(meshes) {
	const box = new THREE.Box3();
	for (const mesh of meshes) {
		if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
		box.union(mesh.geometry.boundingBox.clone().applyMatrix4(mesh.matrixWorld));
	}
	return box;
}

export class Stage {
	constructor(shaders) {
		shaders = { ...shaders, "viewer://standard": STANDARD.replace("TRANSPARENT", ""), "viewer://clear": STANDARD.replace("TRANSPARENT", "\tALPHA = paint.a;\n") };
		this.shaders = new GodotShaders(shaders);
		this.loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
		this.loaded = new Map(); // model by key, the least recently used first
		this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
		this.renderer.setPixelRatio(1);
		this.renderer.shadowMap.enabled = true;
		this.renderer.shadowMap.type = THREE.PCFShadowMap;
		this.size = [0, 0];
		this.scene = new THREE.Scene();
		this.camera = new THREE.PerspectiveCamera(FOV, 1, 0.1, 500);
		this.sun = new THREE.DirectionalLight();
		this.sun.castShadow = true;
		this.sun.shadow.mapSize.set(2048, 2048);
		this.sun.shadow.bias = -0.0005;
		this.sun.shadow.normalBias = 0.02;
		this.sun.shadow.radius = 2;
		this.ground = new THREE.Mesh(new THREE.CircleGeometry(1, 96).rotateX(-Math.PI / 2), this.shaders.material("res://assets/lighting/paint.gdshader", { pigment: GROUND }));
		this.ground.receiveShadow = true;
		this.tiles = new THREE.LineSegments(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.16 }));
		this.scene.add(this.sun, this.sun.target, this.ground, this.tiles);
	}

	/** The model of an item's variant, ready to draw. */
	async model(item, variant) {
		const key = JSON.stringify([item.id, variant]);
		let model = this.loaded.get(key);
		this.loaded.delete(key);
		if (!model) model = this.load(item, variant);
		this.loaded.set(key, model);
		if (this.loaded.size > KEPT) {
			const [oldest, old] = this.loaded.entries().next().value;
			this.loaded.delete(oldest);
			old.then((m) => m.free(), () => {});
		}
		try {
			return await model;
		} catch (error) {
			this.loaded.delete(key); // so that it can be tried again
			throw error;
		}
	}

	async load(item, variant) {
		const gltf = await this.loader.loadAsync(`models/${variant.model}.glb`);
		const character = item.person || /^(characters|quaternius)/.test(variant.model);
		const model = new Model(gltf, character ? (item.person ?? { height: 1.5, width: 1, colours: {} }) : null);
		model.indoors = item.group === "furniture" || variant.model.startsWith("interior/");
		if (variant.mesh) model.only(variant.mesh);
		await this.pictures(model.root);
		if (variant.pieces) model.layOut();
		this.paint(model.root, character ? (variant.model.startsWith("characters/generated/") ? "figure" : "person") : "thing", item.person?.colours ?? {});
		if (item.person?.mount) {
			const mount = await this.loader.loadAsync(`models/${item.person.mount}.glb`);
			this.paint(mount.scene, "mount", {});
			model.ride(mount.scene);
		}
		model.measure();
		return model;
	}

	// -- paint --

	/** Loads the ground's atlas, for a model that needs it. */
	async pictures(root) {
		let soil = false;
		root.traverse((node) => (soil ||= node.material?.name === SOIL));
		if (!soil) return;
		this.atlas ??= new THREE.TextureLoader().loadAsync("meadow.png").then((texture) => Object.assign(texture, { flipY: false }));
		this.meadow = stored(await this.atlas);
	}

	paint(root, kind, colours) {
		root.updateMatrixWorld(true);
		const nodes = [root];
		root.traverse((node) => node !== root && node.userData.name && nodes.push(node));
		for (const node of nodes) {
			const meshes = ownMeshes(node);
			// the client's gradient runs over a whole mesh, whatever its materials
			const box = new THREE.Box3();
			for (const mesh of meshes) {
				mesh.geometry.computeBoundingBox();
				box.union(mesh.geometry.boundingBox);
			}
			for (const mesh of meshes) this.dress(mesh, kind, colours, box);
		}
	}

	dress(mesh, kind, colours, box) {
		const { geometry } = mesh;
		const material = this.painted(mesh.material, kind, colours, box);
		mesh.material.dispose();
		mesh.material = material;
		mesh.castShadow = !material.transparent && !material.name.includes("steam");
		mesh.receiveShadow = true;
		mesh.frustumCulled = false; // a skinned mesh's bounds are those of its rest pose
		if (!geometry.attributes.normal) geometry.computeVertexNormals();
		mesh.onBeforeRender = () => {
			material.uniforms.gd_model.value.copy(mesh.matrixWorld);
			material.uniformsNeedUpdate = true;
		};
	}

	painted(source, kind, colours, box) {
		const name = source.name ?? "";
		const finish = name.split(".")[0];
		const lighting = (shader, values, how) => this.shaders.material(`res://assets/lighting/${shader}.gdshader`, values, how);
		if (MOVING[name]) return this.shaders.material(`res://assets/terrain/${MOVING[name]}.gdshader`);
		if (name === SOIL) return this.shaders.material("res://assets/terrain/soil.gdshader", { meadow: this.meadow, ground_size: new THREE.Vector2(1, 1) });
		let colour = name in colours ? new THREE.Color(colours[name]).toArray() : source.color.toArray(); // linear
		const map = stored(source.map);
		const maps = map ? { paint_map: map } : {};
		if (kind === "figure")
			return lighting("paint_figure", { pigment: colour.map(srgb), surface_roughness: Math.max(source.roughness, 0.65), rim: 0.25, rim_tint: 0.85, ...maps });
		const glows = source.emissive.getHex() !== 0 || source.emissiveMap;
		const bothSides = source.side === THREE.DoubleSide;
		if ((glows && finish !== "set_glass") || source.transparent || source.alphaTest > 0) return this.standard(source, colour, maps, bothSides);
		if (kind === "person") colour = colour.map((c) => c * 0.5); // the exposure the kits' own colours have
		let metal = source.metalness;
		let pigment = colour.map(srgb);
		if (name === "grass" && metal > 0.99) [metal, pigment] = [0, [0.205, 0.45, 0.245]];
		const values = { pigment, surface_roughness: source.roughness * (1 - 0.55 * metal), rim_strength: kind === "person" ? 0.32 : 0, ...maps };
		const tall = box.max.y - box.min.y;
		if (kind !== "person" && tall > 1.5) values.height_range = [box.min.y, 1 / tall];
		if (source.normalMap) Object.assign(values, { relief: source.normalMap, relief_scale: Math.abs(source.normalScale.x) });
		if (glows) values.glow = source.emissive.toArray().map((c) => srgb(c) * source.emissiveIntensity);
		const person = kind === "person" || kind === "mount";
		const shader = person ? "paint_person" : !bothSides && FINISHES[finish] ? `paint_${FINISHES[finish]}` : "paint";
		return lighting(shader, values, { bothSides });
	}

	standard(source, colour, maps, bothSides) {
		const values = { albedo: [...colour.map(srgb), source.opacity], surface_roughness: source.roughness, metal: source.metalness, ...maps };
		values.glow = source.emissive.toArray().map((c) => srgb(c) * source.emissiveIntensity);
		if (source.emissiveMap) values.glow_map = stored(source.emissiveMap);
		return this.shaders.material(source.transparent ? "viewer://clear" : "viewer://standard", values, { bothSides });
	}

	// -- drawing --

	light(indoors) {
		const look = LIGHTS[indoors ? "indoors" : "outdoors"];
		const [pitch, yaw] = look.turn.map(THREE.MathUtils.degToRad);
		const to = new THREE.Vector3(0, 0, 1).applyEuler(new THREE.Euler(pitch, yaw, 0, "YXZ"));
		const { gd_to_sun, gd_sun, gd_sky } = this.shaders.world;
		gd_to_sun.value.copy(to);
		gd_sun.value.setRGB(...look.sun.map((c) => linear(c) * look.energy));
		gd_sky.value.setRGB(...look.sky.map((c) => linear(c) * look.skyEnergy));
		this.sun.shadow.intensity = look.shadow;
		return to;
	}

	/**
	 * Draws a model into a canvas from `yaw` and `pitch` (degrees; 0 and 0 is level from the south),
	 * `zoom` times as large as what just fits. `seconds`: the time of moving water and flags.
	 */
	draw(model, canvas, { yaw = 0, pitch = GAME_PITCH, zoom = 1, seconds = 0, tiles = true } = {}) {
		const { width, height } = canvas;
		if (!width || !height) return;
		if (width > this.size[0] || height > this.size[1]) {
			this.size = [Math.max(width, this.size[0]), Math.max(height, this.size[1])];
			this.renderer.setSize(...this.size, false);
		}
		const { middle, radius, floor } = model;
		const to = this.light(model.indoors);
		this.sun.position.copy(middle).addScaledVector(to, radius * 4);
		this.sun.target.position.copy(middle);
		const shadow = this.sun.shadow.camera;
		Object.assign(shadow, { left: -radius * 1.5, right: radius * 1.5, top: radius * 1.5, bottom: -radius * 1.5, near: 0.01, far: radius * 8 });
		shadow.updateProjectionMatrix();
		this.ground.position.set(middle.x, floor - 0.004, middle.z);
		this.ground.scale.setScalar(radius * 1.45);
		this.grid(middle, radius * 1.45, floor, tiles);
		this.shaders.world.gd_time.value = seconds;

		const camera = this.camera;
		camera.aspect = width / height;
		const half = THREE.MathUtils.degToRad(FOV / 2);
		const fit = Math.min(half, Math.atan(Math.tan(half) * camera.aspect));
		const away = (radius * 1.06) / Math.sin(fit) / zoom;
		const [p, y] = [pitch, yaw].map(THREE.MathUtils.degToRad);
		camera.position.set(Math.sin(y) * Math.cos(p), Math.sin(p), Math.cos(y) * Math.cos(p)).multiplyScalar(away).add(middle);
		camera.near = Math.max(0.02, away - radius * 3);
		camera.far = away + radius * 6;
		camera.lookAt(middle);
		camera.updateProjectionMatrix();

		this.scene.add(model.root);
		this.renderer.setViewport(0, 0, width, height);
		this.renderer.setScissor(0, 0, width, height);
		this.renderer.setScissorTest(true);
		this.renderer.render(this.scene, camera);
		this.scene.remove(model.root);
		const to2d = canvas.getContext("2d");
		to2d.clearRect(0, 0, width, height);
		to2d.drawImage(this.renderer.domElement, 0, this.size[1] - height, width, height, 0, 0, width, height);
	}

	/** Lines between the map's tiles, as a measure. */
	grid(middle, reach, y, shown) {
		this.tiles.visible = shown;
		const key = `${middle.x} ${middle.z} ${reach} ${y}`;
		if (!shown || this.gridKey === key) return;
		this.gridKey = key;
		const at = [];
		const across = (from) => Math.sqrt(Math.max(0, reach ** 2 - from ** 2)); // half a chord of the ground's circle
		for (let x = Math.ceil(middle.x - reach); x <= middle.x + reach; x++)
			at.push(x, y, middle.z - across(x - middle.x), x, y, middle.z + across(x - middle.x));
		for (let z = Math.ceil(middle.z - reach); z <= middle.z + reach; z++)
			at.push(middle.x - across(z - middle.z), y, z, middle.x + across(z - middle.z), y, z);
		this.tiles.geometry.dispose();
		this.tiles.geometry = new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(at, 3));
	}
}

class Model {
	/** `person`: how a character is sized ({height, width}); null for a thing, which is as modelled. */
	constructor(gltf, person) {
		this.root = new THREE.Group();
		this.body = gltf.scene;
		this.root.add(this.body);
		this.person = person;
		this.clips = new Map(gltf.animations.map((clip) => [clip.name, clip]));
		this.mixer = new THREE.AnimationMixer(this.body);
		this.root.updateMatrixWorld(true);
		if (person) {
			// CharacterModel::load: the rest pose's mesh gives the height
			const box = boxOf(this.meshes());
			const k = person.height / (box.max.y - box.min.y);
			this.body.scale.set(k * person.width, k, k * person.width);
			this.play("Idle");
		}
	}

	meshes() {
		const found = [];
		this.root.traverse((node) => node.isMesh && found.push(node));
		return found;
	}

	/** Keeps one named mesh, as a prop "file#mesh" draws. */
	only(name) {
		let kept;
		this.body.traverse((node) => {
			if (!kept && node.userData.name === name) kept = ownMeshes(node);
		});
		if (!kept?.length) throw new Error(`no mesh ${name}`);
		for (const mesh of this.meshes()) if (!kept.includes(mesh)) mesh.parent.remove(mesh);
	}

	/** Puts a kit's pieces side by side. */
	layOut() {
		const pieces = [];
		this.body.traverse((node) => {
			if (node.userData.name && ownMeshes(node).length) pieces.push({ node, box: boxOf(ownMeshes(node)) });
		});
		const columns = Math.ceil(Math.sqrt(pieces.length * 1.6));
		const gap = 0.45;
		const wide = Math.max(...pieces.map((p) => p.box.max.x - p.box.min.x)) + gap;
		const deep = Math.max(...pieces.map((p) => p.box.max.z - p.box.min.z)) + gap;
		pieces.forEach(({ node, box }, i) => {
			node.position.x += (i % columns) * wide - box.min.x;
			node.position.z += Math.floor(i / columns) * deep - box.min.z;
		});
	}

	/** Seats a person on a bike, as CharacterModel::mount: the end of SitDown, hips on the saddle. */
	ride(mount) {
		this.root.add(mount);
		this.play("SitDown", true);
		this.riding = true;
		this.root.updateMatrixWorld(true);
		const saddle = new THREE.Vector3(), hips = new THREE.Vector3();
		mount.traverse((node) => node.userData.name === "saddle" && node.getWorldPosition(saddle));
		this.body.traverse((node) => node.userData.name === "Hips" && node.getWorldPosition(hips));
		this.body.position.add(saddle.sub(hips));
	}

	get moves() {
		return !this.riding && this.clips.has("Walk");
	}

	play(name, atEnd = false) {
		const clip = this.clips.get(name);
		if (!clip || this.playing === name || this.riding) return;
		this.playing = name;
		this.mixer.stopAllAction();
		this.mixer.timeScale = WALK_SPEED[name] ?? 1;
		const action = this.mixer.clipAction(clip);
		action.reset().play();
		if (atEnd) {
			action.setLoop(THREE.LoopOnce);
			action.clampWhenFinished = true;
			this.mixer.update(clip.duration);
		} else this.mixer.update(0);
	}

	/** Where it stands and how big it is: what the camera aims at. */
	measure() {
		this.root.updateMatrixWorld(true);
		const box = boxOf(this.meshes());
		if (this.person) {
			// as it stands now: the rest pose has its arms spread out, and a swimmer's is under water
			box.makeEmpty();
			for (const mesh of this.meshes()) {
				if (mesh.isSkinnedMesh) mesh.computeBoundingBox();
				box.union((mesh.boundingBox ?? mesh.geometry.boundingBox).clone().applyMatrix4(mesh.matrixWorld));
			}
		}
		if (this.meshes().some((mesh) => mesh.material.name.endsWith("/steam.gdshader"))) box.max.y += STEAM_RISES;
		// a dock's posts go on down into the water, and a low rope bridge hangs below its tiles
		this.floor = box.min.y < -0.6 || box.max.y < 0.05 ? box.min.y : 0;
		this.middle = box.getCenter(new THREE.Vector3());
		this.radius = Math.max(0.45, box.getSize(new THREE.Vector3()).length() / 2);
	}

	update(seconds) {
		if (!this.riding) this.mixer.update(seconds);
	}

	free() {
		for (const mesh of this.meshes()) {
			mesh.geometry.dispose();
			for (const { value } of Object.values(mesh.material.uniforms ?? {})) if (value?.isTexture && !value.isDataTexture) value.dispose();
			mesh.material.dispose();
		}
	}
}
