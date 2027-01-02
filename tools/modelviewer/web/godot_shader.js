// Runs the game's own Godot shaders (godot/assets/**/*.gdshader) in three.js, so the viewer paints a
// model as the game does and follows every change to them. Godot's shading language is GLSL with its
// own names: this takes out what GLSL doesn't know (shader_type, uniforms' hints and defaults),
// gives the built-in names a meaning and adds the light as Godot's Compatibility renderer does it
// (drivers/gles3/shaders/scene.glsl). Only what the models' shaders use is covered.
import * as THREE from "three";

const SIZES = { float: 1, vec2: 2, vec3: 3, vec4: 4, mat4: 16 };

/** The source with its #includes in place (from `files`, by res:// path). */
function joined(files, path, seen = new Set()) {
	if (!(path in files)) throw new Error(`no shader ${path}`);
	return files[path].replace(/^[ \t]*#include "(.*)"$/gm, (_, name) => {
		if (seen.has(name)) return "";
		seen.add(name);
		return joined(files, name, seen);
	});
}

/** Takes `void name() {...}` out of the source: [the rest, the function]. */
function cut(source, name) {
	const start = source.search(new RegExp(`^void ${name}\\(\\) \\{`, "m"));
	if (start < 0) return [source, ""];
	let end = source.indexOf("{", start) + 1;
	for (let depth = 1; depth; end++) depth += { "{": 1, "}": -1 }[source[end]] ?? 0;
	return [source.slice(0, start) + source.slice(end), source.slice(start, end)];
}

/** The shared source with only the functions `main` leads to: GLSL has no fwidth() in a vertex stage, even
 * in a function that only the other stage calls. */
function usedBy(main, shared) {
	const functions = /^\w+ (\w+)\([^;{]*\)\s*\{(?:[^\n]*\}$|[\s\S]*?^\})/gm;
	const found = [...shared.matchAll(functions)].map(([text, name]) => ({ text, name, used: false }));
	const reach = (source) => {
		for (const f of found)
			if (!f.used && new RegExp(`\\b${f.name}\\(`).test(source)) {
				f.used = true;
				reach(f.text);
			}
	};
	reach(main + shared.replace(functions, ""));
	let i = 0;
	return shared.replace(functions, (text) => (found[i++].used ? text : ""));
}

function defaultOf(type, count, hints, text) {
	if (type === "sampler2D") return /hint_normal/.test(hints) ? flat(128, 128, 255) : /black|transparent/.test(hints) ? flat(0, 0, 0) : flat(255, 255, 255);
	const numbers = (text?.match(/-?\d+(\.\d+)?/g) ?? []).map(Number);
	if (/^(bool|u?int)$/.test(type)) return text === "true" ? 1 : (numbers[0] ?? 0);
	const given = text?.startsWith("vec") || text?.startsWith("mat") ? numbers.slice(1) : numbers; // not the 3 of vec3
	const size = SIZES[type];
	const one = Array.from({ length: size }, (_, i) => given[i] ?? given[0] ?? 0);
	return count ? new Float32Array(size * count) : size === 1 ? one[0] : type === "mat4" ? new THREE.Matrix4().fromArray(one) : one;
}

const plain = new Map();
function flat(r, g, b) {
	const key = `${r} ${g} ${b}`;
	if (!plain.has(key)) {
		const texture = new THREE.DataTexture(new Uint8Array([r, g, b, 255]), 1, 1);
		texture.needsUpdate = true;
		plain.set(key, texture);
	}
	return plain.get(key);
}

/** A shader of the game as the GLSL of its two stages, with its uniforms' defaults. */
function translate(files, path) {
	let source = joined(files, path).replace(/\/\/.*$/gm, "");
	const modes = new Set((source.match(/render_mode ([^;]*);/)?.[1] ?? "").split(",").map((m) => m.trim()));
	const defaults = {};
	source = source
		.replace(/shader_type [^;]*;|render_mode [^;]*;/g, "")
		.replace(/^(?:global |instance )?uniform (\w+) (\w+)(?:\[(\d+)\])?\s*(:[^=;]*)?(?:=\s*([^;]*))?;/gm, (_, type, name, count, hints, value) => {
			defaults[name] = defaultOf(type, Number(count ?? 0), hints ?? "", value);
			return `uniform ${type} ${name}${count ? `[${count}]` : ""};`;
		})
		.replace(/^varying flat /gm, "flat varying ");
	let vertex, fragment, light;
	[source, vertex] = cut(source, "vertex");
	[source, fragment] = cut(source, "fragment");
	[source, light] = cut(source, "light");
	return { modes, defaults, shared: source, vertex, fragment, light };
}

const VERTEX_HEAD = `
#include <common>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
attribute vec2 uv1;
attribute vec4 color;
uniform float gd_time;
varying vec3 gd_at, gd_normal;
varying vec2 gd_uv, gd_uv2;
varying vec4 gd_colour;
vec3 VERTEX, NORMAL;
vec2 UV, UV2;
vec4 COLOR;
const vec4 INSTANCE_CUSTOM = vec4(0.0);
const uint CAMERA_VISIBLE_LAYERS = 1u;
const bool IN_SHADOW_PASS = false;
#define TAU PI2
#define TIME gd_time
#define MODEL_MATRIX modelMatrix
#define VIEW_MATRIX viewMatrix
`;
const VERTEX_MAIN = `
void main() {
	vec3 objectNormal = normal, transformed = position;
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <skinning_vertex>
	VERTEX = transformed; NORMAL = objectNormal; UV = uv; UV2 = uv1; COLOR = color;
	vertex();
	gd_uv = UV; gd_uv2 = UV2; gd_colour = COLOR;
	vec3 transformedNormal = normalMatrix * NORMAL;
	gd_normal = transformedNormal;
	vec4 worldPosition = modelMatrix * vec4(VERTEX, 1.0);
	vec4 mvPosition = viewMatrix * worldPosition;
	gd_at = mvPosition.xyz;
	gl_Position = projectionMatrix * mvPosition;
	#include <shadowmap_vertex>
}`;
const FRAGMENT_HEAD = `
#include <common>
#include <packing>
uniform bool receiveShadow;
#include <shadowmap_pars_fragment>
#include <shadowmask_pars_fragment>
uniform mat4 gd_model;
uniform float gd_time;
uniform vec3 gd_to_sun, gd_sun, gd_sky; // in the world; linear, with their energy
varying vec3 gd_at, gd_normal;
varying vec2 gd_uv, gd_uv2;
varying vec4 gd_colour;
vec3 ALBEDO = vec3(1.0), EMISSION = vec3(0.0), NORMAL, VIEW, NORMAL_MAP = vec3(0.5, 0.5, 1.0);
float ALPHA = 1.0, ROUGHNESS = 1.0, METALLIC = 0.0, RIM = 0.0, RIM_TINT = 0.5, NORMAL_MAP_DEPTH = 0.0;
vec3 LIGHT, LIGHT_COLOR, DIFFUSE_LIGHT = vec3(0.0), SPECULAR_LIGHT = vec3(0.0);
float ATTENUATION;
const bool LIGHT_IS_DIRECTIONAL = true;
#define TAU PI2
#define TIME gd_time
#define UV gd_uv
#define UV2 gd_uv2
#define COLOR gd_colour
#define VERTEX gd_at
#define VIEW_MATRIX viewMatrix
#define INV_VIEW_MATRIX inverse(viewMatrix)
#define MODEL_MATRIX gd_model
`;
// Godot's own light, for a shader without one: wrapped Lambert or Burley's, close to Lambert, with a GGX
// highlight and a rim
const BUILT_IN_LIGHT = `
void light() {
	float facing = dot(NORMAL, LIGHT), from_eye = max(dot(NORMAL, VIEW), 1e-4), lit = max(facing, 0.0);
#ifdef WRAPPED
	float wrap = 1.0 + ROUGHNESS;
	float diffuse = max(0.0, (facing + ROUGHNESS) / (wrap * wrap)) / PI;
#else
	float diffuse = lit / PI;
#endif
	DIFFUSE_LIGHT += LIGHT_COLOR * diffuse * ATTENUATION * (1.0 - METALLIC);
	float rim = pow(max(1e-4, 1.0 - from_eye), max(0.0, (1.0 - ROUGHNESS) * 16.0));
	DIFFUSE_LIGHT += rim * RIM * mix(vec3(1.0), ALBEDO, RIM_TINT) * LIGHT_COLOR;
	vec3 halfway = normalize(LIGHT + VIEW);
	float a = ROUGHNESS * ROUGHNESS, n = max(dot(NORMAL, halfway), 0.0);
	float d = n * n * (a * a - 1.0) + 1.0;
	float spread = a * a / (PI * d * d);
	float masking = 0.5 / max(mix(2.0 * lit * from_eye, lit + from_eye, a), 1e-4);
	vec3 f0 = mix(vec3(0.04), ALBEDO, METALLIC);
	vec3 fresnel = f0 + (1.0 - f0) * pow(1.0 - max(dot(LIGHT, halfway), 0.0), 5.0);
	SPECULAR_LIGHT += lit * spread * masking * fresnel * LIGHT_COLOR * ATTENUATION;
}`;
const FRAGMENT_MAIN = `
vec3 gd_linear(vec3 c) {
	return mix(c / 12.92, pow((max(c, 0.0) + 0.055) / 1.055, vec3(2.4)), step(0.04045, c));
}
// Environment's filmic tone mapping, with exposure and white at 1, and the way to the screen's colours
vec3 gd_shown(vec3 c) {
	const float A = 0.88, B = 0.6, C = 0.1, D = 0.2, E = 0.01, F = 0.3;
	vec3 mapped = (c * (A * c + C * B) + D * E) / (c * (A * c + B) + D * F) - E / F;
	float white = (A + C * B + D * E) / (A + B + D * F) - E / F;
	return max(1.055 * pow(clamp(mapped / white, 0.0, 1.0), vec3(1.0 / 2.4)) - 0.055, 0.0);
}
// The normal map's slopes without tangents, from how the place and the UVs change across the screen
vec3 gd_bumped(vec3 normal) {
	vec3 across = dFdx(gd_at), down = dFdy(gd_at);
	vec2 u = dFdx(gd_uv), v = dFdy(gd_uv);
	vec3 p = cross(down, normal), q = cross(normal, across);
	vec3 t = p * u.x + q * v.x, b = p * u.y + q * v.y;
	float size = max(dot(t, t), dot(b, b));
	if (size == 0.0) return normal;
	vec2 slope = NORMAL_MAP.xy * 2.0 - 1.0;
	slope.y = -slope.y; // a GLB's V runs down the image
	float up = sqrt(max(0.0, 1.0 - dot(slope, slope)));
	vec3 bent = (t * slope.x + b * slope.y) * inversesqrt(size) + normal * up;
	return normalize(mix(normal, bent, NORMAL_MAP_DEPTH));
}
void main() {
	NORMAL = normalize(gd_normal);
#ifdef BOTH_SIDES
	if (!gl_FrontFacing) NORMAL = -NORMAL;
#endif
	VIEW = normalize(-gd_at);
	fragment();
	// the shaders write colours as they look; the light works on linear ones
	ALBEDO = gd_linear(ALBEDO);
	EMISSION = gd_linear(EMISSION);
	if (NORMAL_MAP_DEPTH > 0.0) NORMAL = gd_bumped(NORMAL);
#ifdef UNSHADED
	vec3 seen = gd_shown(ALBEDO);
#else
	LIGHT = normalize(mat3(viewMatrix) * gd_to_sun);
	LIGHT_COLOR = gd_sun * PI;
	ATTENUATION = getShadowMask();
	light();
	// a light with shadows is a pass of its own, added to the screen's colours
	vec3 seen = gd_shown(gd_sky * ALBEDO * (1.0 - METALLIC) + EMISSION) + gd_shown(DIFFUSE_LIGHT * ALBEDO + SPECULAR_LIGHT);
#endif
	gl_FragColor = vec4(seen, ALPHA);
}`;

export class GodotShaders {
	/** `files`: the shaders' sources by res:// path. */
	constructor(files) {
		this.files = files;
		this.translated = new Map();
		// shared by every material, so the stage sets them once
		this.world = {
			gd_time: { value: 0 },
			gd_to_sun: { value: new THREE.Vector3(0, 1, 0) },
			gd_sun: { value: new THREE.Color() },
			gd_sky: { value: new THREE.Color() },
		};
	}

	/** A material of the shader at `path` with these uniforms. */
	material(path, values = {}, { bothSides = false, transparent = false } = {}) {
		if (!this.translated.has(path)) this.translated.set(path, translate(this.files, path));
		const { modes, defaults, shared, vertex, fragment, light } = this.translated.get(path);
		const both = bothSides || modes.has("cull_disabled");
		const defines = { HAS_NORMAL: "" };
		if (both) defines.BOTH_SIDES = "";
		if (modes.has("unshaded")) defines.UNSHADED = "";
		if (modes.has("diffuse_lambert_wrap")) defines.WRAPPED = "";
		const uniforms = { ...THREE.UniformsUtils.clone(THREE.UniformsLib.lights), receiveShadow: { value: true }, gd_model: { value: new THREE.Matrix4() } };
		for (const [name, value] of Object.entries({ ...defaults, ...values })) uniforms[name] = { value };
		const material = new THREE.ShaderMaterial({
			name: path,
			uniforms: Object.assign(uniforms, this.world),
			defines,
			lights: true,
			side: both ? THREE.DoubleSide : THREE.FrontSide,
			transparent: transparent || /\bALPHA\s*=/.test(fragment),
			depthWrite: !modes.has("depth_draw_never"),
			vertexShader: VERTEX_HEAD + usedBy(vertex, shared) + (vertex || "void vertex() {}") + VERTEX_MAIN,
			fragmentShader: FRAGMENT_HEAD + shared + fragment + (light || BUILT_IN_LIGHT) + FRAGMENT_MAIN,
		});
		return material;
	}
}
