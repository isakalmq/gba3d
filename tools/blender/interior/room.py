# Put a room together from the interior pieces (godot/assets/interior/*.glb) as a room file
# (rooms/<map>.json) places them, and render it for review next to the GBA screen:
#
#   blender -b --factory-startup -P tools/blender/interior/room.py -- rooms/brendans_house_2f.json OUTDIR \
#       [--ref SCREENSHOT.png] [--samples 32] [--views game,hero,top,map] [--blend FILE] [--percent 50] [--game]
#
# --game also writes the placements for the game, godot/assets/interior/rooms/<game_map>.json
# (game_map is the map's constant as the bridge names it, e.g. LITTLEROOT_TOWN_BRENDANS_HOUSE_2F;
# "also_maps" lists other maps with the same layout, which get the same file),
# with the wall-standing pieces already pushed back and in Godot's axes; WorldView3D reads it
# when the player is on that map. --views none skips the renders.
#
# Room coordinates have the origin at the map's north-west corner, tile (c, r) centred on
# (c + 0.5, -(r + 0.5)), the back wall's face on Y = wall_y. Each piece is
#   {"name": "tv", "at": [x, y, z], "turn": degrees about Z, "scale": 1.2}
# (scale is optional, uniform, for a piece shared with a room that wants it bigger)
# and y = null pushes it back until it touches the wall; y = "wall" puts a wall piece (a
# picture, the stairs: origin on the wall's surface) on the wall. A back wall in steps is
# given as "back": [[x from, x to, Y of its face], ...], and pieces at x meet the run there. Missing pieces are skipped, so this
# works while the room is being built. A name is a GLB in godot/assets/interior, or a path under
# godot/assets with its folder ("overworld/tree", "littleroot/birch_lab").
#
# An outdoor scene ("outdoor": true) is put together the same way, for review only (the game
# places outdoor models itself, from MapFeatures): it stands on grass in the GBA's colour, lit
# by WorldView3D's sun and a sky instead of the room's lights, and has no --game file. Its
# "player_tile" is where the game camera looks; "show_player": false leaves the player out
# (a GBA screenshot taken while the player is hidden in a doorway).
#   game   WorldView3D's camera on the player standing on player_tile, as in the GBA screenshot
#   hero   a three-quarter view from the front left
#   top    an orthographic plan
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit  # noqa: E402

a = sys.argv[sys.argv.index("--") + 1 :]


def opt(name, default=None):
    return a[a.index(name) + 1] if name in a else default


with open(a[0]) as f:
    ROOM = json.load(f)
OUT = os.path.abspath(a[1])
REF = opt("--ref")
SAMPLES = int(opt("--samples", "32"))
VIEWS = [v for v in opt("--views", "game,hero").split(",") if v != "none"]
GAME = "--game" in a
BLEND = opt("--blend")
LIGHT = float(opt("--light", "1.0"))  # scales every light, for calibrating
SCALE = int(opt("--percent", "100"))  # render size in percent, for quick tests
ASSETS = os.path.join(kit.ROOT, "godot", "assets", "interior")
os.makedirs(OUT, exist_ok=True)
E = kit.GAME_EXPOSURE

WALL_Y = ROOM.get("wall_y", -2.0)
# a back wall in steps: [[x from, x to, Y of the face], ...] (as house_shell.py builds it)
BACK = ROOM.get("back", [[-1e9, 1e9, WALL_Y]])


def wall_y_at(x):
    """The Y of the back wall's face at x."""
    return next((y for x0, x1, y in BACK if x0 <= x <= x1), WALL_Y)


MAP_W, MAP_H = ROOM["size"]
PIECES = [(p["name"], *p["at"], p.get("turn", 0), p.get("scale", 1.0)) for p in ROOM["pieces"]]
OUTDOOR = ROOM.get("outdoor", False)
if GAME and OUTDOOR:
    sys.exit("an outdoor scene is for review only: WorldView3D places outdoor models from the map")
GAP = 0.03  # between a piece's back and the wall
CX, FY = MAP_W / 2, (WALL_Y - MAP_H) / 2  # the middle of the floor
K = max(MAP_W, MAP_H) / 9  # camera distances were set for a 9 x 8 room

kit.reset()
scene = bpy.context.scene


def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def bounds(objs):
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type == "MESH" for c in o.bound_box]
    return (Vector([min(p[i] for p in pts) for i in range(3)]), Vector([max(p[i] for p in pts) for i in range(3)]))


placed, resolved = [], []
for name, x, y, z, turn, sc in PIECES:
    path = (
        os.path.join(kit.ROOT, "godot", "assets", name + ".glb") if "/" in name else os.path.join(ASSETS, name + ".glb")
    )
    if not os.path.exists(path):
        print("missing", name)
        continue
    objs = import_glb(path)
    roots = [o for o in objs if o.parent is None]
    if sc != 1.0:  # about the piece's origin (the middle of its foot)
        for r in roots:
            r.location = r.location * sc
            r.scale = r.scale * sc
    lo, hi = bounds(objs)
    if turn:  # the depth that meets the wall is the turned piece's
        for r in roots:
            r.rotation_mode = "XYZ"
            r.rotation_euler.z += math.radians(turn)
        lo, hi = bounds(objs)
        turn_done = True
    else:
        turn_done = False
    if y is None:  # stands against the wall: pushed back until it touches it
        y = wall_y_at(x) - GAP - hi.y
    elif y == "wall":  # hangs on or is set into the wall (origin on its surface)
        y = wall_y_at(x)
    for r in roots:
        if not turn_done:
            r.rotation_mode = "XYZ"
            r.rotation_euler.z += math.radians(turn)
        r.location = Vector((x, y, z)) + r.location
    placed.append(name)
    resolved.append((name, x, y, z, turn, sc))
    print(f"placed {name} at ({x:.2f}, {y:.2f}, {z:.2f})")

# -- the floor's shading: contact shadows and wear, baked into a texture laid over the floor --
# The GBA draws shadows into its floor tiles: grey bands along the walls and under the
# furniture. Godot's Compatibility renderer has no ambient occlusion, so the room bakes its
# own: ambient occlusion on the floor from everything placed (the player is added later),
# softened, plus faint mottling and a few scuffs so the tiles don't repeat cleanly. The game
# multiplies the floor by it (WorldView3D); the renders here lay it over the floor the same way.
SHADE_PX = 32  # texels per tile
SHADE_AO = 0.5  # how dark full occlusion gets (0 = none)
SHADE_GAIN = 2.4  # occlusion is boosted by this, so the shadows reach out as the GBA's do
SHADE_DIST = 1.5  # the reach of the occlusion, in tiles
SHADE_Y = 0.004  # the overlay's height over the floor (rugs are thicker)
SHADE = SHADE_AO > 0 and "--no-shade" not in a and (GAME or VIEWS) and not OUTDOOR
Y_N = max(y for _, _, y in BACK)  # the northernmost wall face: the floor reaches it
shade_png = os.path.join(OUT, "floor_shade.png")


def blur(img, r):
    """A separable Gaussian blur (radius about 2 sigma), edges clamped."""
    sig = max(r / 2, 0.5)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sig) ** 2)
    k /= k.sum()
    for ax in (0, 1):
        pad = [(r, r) if i == ax else (0, 0) for i in range(2)]
        p = np.pad(img, pad, mode="edge")
        img = sum(k[i] * np.take(p, range(i, i + img.shape[ax]), axis=ax) for i in range(len(k)))
    return img


def bake_floor_shade():
    w, h = int(MAP_W * SHADE_PX), int(round((Y_N + MAP_H) * SHADE_PX))
    me = bpy.data.meshes.new("floor_shade")
    me.from_pydata(
        [(0, -MAP_H, SHADE_Y), (MAP_W, -MAP_H, SHADE_Y), (MAP_W, Y_N, SHADE_Y), (0, Y_N, SHADE_Y)], [], [(0, 1, 2, 3)]
    )
    uv = me.uv_layers.new()
    for li, c in zip(range(4), ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[li].uv = c
    ob = bpy.data.objects.new("floor_shade", me)
    bpy.context.collection.objects.link(ob)
    img = bpy.data.images.new("floor_ao", w, h)
    mat = bpy.data.materials.new("floor_bake")
    mat.use_nodes = True
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = img
    mat.node_tree.nodes.active = node
    me.materials.append(mat)
    w_ = bpy.data.worlds.new("bake")
    w_.light_settings.distance = SHADE_DIST
    scene.world = w_
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 128
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.bake(type="AO", margin=2)
    ao = np.array(img.pixels[:], np.float32).reshape(h, w, 4)[..., 0]  # rows from the south
    ao = blur(ao, 4)
    shade = 1 - SHADE_AO * np.clip((1 - ao) * SHADE_GAIN, 0, 1) ** 1.2
    # wear: soft mottling at two scales, and scuffs (short dark strokes) scattered over the
    # floor, fewer near the walls where nobody walks
    rng = np.random.default_rng(len(ROOM["map"]))
    mott = sum(blur(rng.standard_normal((h, w)).astype(np.float32), r) * a for r, a in ((24, 0.6), (8, 0.25)))
    shade *= 1 + 0.035 * mott / (np.abs(mott).max() + 1e-6)
    scuff = np.zeros((h, w), np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for _ in range(int(MAP_W * MAP_H * 0.3)):
        cx, cy = rng.uniform(0, w), rng.uniform(0, h)
        ang, ln, wd = rng.uniform(0, np.pi), rng.uniform(0.06, 0.2) * SHADE_PX, rng.uniform(0.02, 0.045) * SHADE_PX
        x0, x1, y0, y1 = int(max(cx - ln, 0)), int(min(cx + ln + 1, w)), int(max(cy - ln, 0)), int(min(cy + ln + 1, h))
        dx, dy = xx[y0:y1, x0:x1] - cx, yy[y0:y1, x0:x1] - cy
        u, v = dx * np.cos(ang) + dy * np.sin(ang), -dx * np.sin(ang) + dy * np.cos(ang)
        scuff[y0:y1, x0:x1] += rng.uniform(0.3, 1.0) * np.exp(-((u / ln) ** 4) * 4 - (v / wd) ** 2)
    shade *= 1 - 0.06 * np.clip(scuff, 0, 1.5) * np.clip(ao * 1.4 - 0.4, 0, 1)
    shade = np.clip(shade, 0, 1)
    img.pixels = np.dstack([shade, shade, shade, np.ones_like(shade)]).ravel()
    img.filepath_raw = shade_png
    img.file_format = "PNG"
    img.save()
    # for the renders: seen by the camera only, multiplying what lies under it
    mat.node_tree.nodes.clear()
    nt = mat.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tex.outputs["Color"], tr.inputs["Color"])
    nt.links.new(tr.outputs["BSDF"], out.inputs["Surface"])
    for attr in (
        "visible_diffuse",
        "visible_glossy",
        "visible_shadow",
        "visible_transmission",
        "visible_volume_scatter",
    ):
        setattr(ob, attr, False)
    print(f"baked the floor's shading ({w} x {h})")


if SHADE:
    bake_floor_shade()

if GAME:
    # Blender (x, y, z), Z up, is Godot (x, z, -y), Y up; a turn about Z is the same turn about Y
    game = {
        "map": ROOM["game_map"],
        "source": "tools/blender/interior/rooms/" + os.path.basename(a[0]),
        **(
            {
                "floor_shade": {
                    "image": ROOM["game_map"] + "_floor.png",
                    "rect": [0.0, round(-Y_N, 4) + 0.0, float(MAP_W), float(MAP_H)],
                    "height": SHADE_Y,
                }
            }
            if SHADE
            else {}
        ),
        "pieces": [
            {
                "name": n,
                "position": [round(x, 4) + 0.0, round(z, 4) + 0.0, round(-y, 4) + 0.0],
                "yaw": t,
                **({"scale": sc} if sc != 1.0 else {}),
            }
            for n, x, y, z, t, sc in resolved
        ],
    }
    # a layout many maps share (every town's Pokémon Center) lists the others in "also_maps":
    # each gets the same file, all pointing at the one floor shading image
    pieces = game.pop("pieces")
    for m in [ROOM["game_map"]] + ROOM.get("also_maps", []):
        game["map"] = m
        path = os.path.join(kit.ROOT, "godot", "assets", "interior", "rooms", m + ".json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:  # one piece per line
            body = ",\n".join("    " + json.dumps(p) for p in pieces)
            f.write(json.dumps(game, indent=2)[:-2] + ',\n  "pieces": [\n' + body + "\n  ]\n}\n")
        print("wrote", path)
    path = os.path.join(kit.ROOT, "godot", "assets", "interior", "rooms", ROOM["game_map"] + ".json")
    if SHADE:
        import shutil

        shutil.copyfile(shade_png, os.path.join(os.path.dirname(path), ROOM["game_map"] + "_floor.png"))

# the player on the tile the GBA screenshot centres on
PLAYER_GLB = os.path.join(kit.ROOT, "godot", "assets", "quaternius_characters", "Casual2_Male.glb")
PLAYER_COLOURS = {"Skin": 0xEDBA99, "Hair": 0xE0E0DB, "Shirt": 0xC72921, "Pants": 0x292933, "Belt": 0x1F1F1F}
PLAYER_TILE = tuple(ROOM.get("player_tile", (MAP_W // 2, MAP_H // 2)))
if os.path.exists(PLAYER_GLB) and ROOM.get("show_player", True):
    new = import_glb(PLAYER_GLB)
    root = next(o for o in new if o.parent is None)
    for m in {s.material for o in new for s in getattr(o, "material_slots", []) if s.material}:
        if not m.use_nodes:
            continue
        c = PLAYER_COLOURS.get(m.name.split(".")[0])
        for nd in m.node_tree.nodes:
            if nd.type != "BSDF_PRINCIPLED":
                continue
            bc = nd.inputs["Base Color"]
            for link in list(bc.links):
                m.node_tree.links.remove(link)
            if c is not None:
                bc.default_value = (*kit.rgb((c >> 16 & 255, c >> 8 & 255, c & 255)), 1)
            bc.default_value = (*[v * E for v in bc.default_value[:3]], 1)
    plo, phi = bounds(new)
    s = 1.5 / (phi.z - plo.z)
    root.scale = tuple(v * s for v in root.scale)
    root.location = (PLAYER_TILE[0] + 0.5, -(PLAYER_TILE[1] + 0.5), 0)
    root.rotation_mode = "XYZ"
    root.rotation_euler.z += math.pi  # facing south, towards the camera


def outdoor_light():
    """WorldView3D's sun (55 degrees down, turned 35 degrees: from the south-south-east) and a sky,
    set as preview.py --outdoor does: an unshaded horizontal surface renders at about its sRGB
    colour. Grass in the GBA's colour under the scene, one slab per tile."""
    sd = bpy.data.lights.new("sun", "SUN")
    sd.energy = 2.0 * 0.65 * math.pi / math.sin(math.radians(55)) * LIGHT
    sd.angle = math.radians(4)
    sd.color = (1.0, 0.97, 0.92)
    sun = bpy.data.objects.new("sun", sd)
    bpy.context.collection.objects.link(sun)
    down = Vector(
        (
            -math.sin(math.radians(35)) * math.cos(math.radians(55)),
            math.cos(math.radians(35)) * math.cos(math.radians(55)),
            -math.sin(math.radians(55)),
        )
    )
    sun.rotation_euler = down.to_track_quat("-Z", "Y").to_euler()
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (*kit.rgb("#dfe8f2"), 1)
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 2.0 * 0.35 * LIGHT
    scene.world = w

    def m(name, c):
        mt = bpy.data.materials.new(name)
        mt.use_nodes = True
        mt.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*[v * E for v in kit.rgb(c)], 1)
        mt.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
        return mt

    bpy.ops.mesh.primitive_plane_add(size=1, location=(MAP_W / 2, -MAP_H / 2, -0.03))
    gap = bpy.context.object
    gap.scale = (MAP_W + 30, MAP_H + 30, 1)
    gap.data.materials.append(m("grass_gap", "#69ba9b"))
    bpy.ops.mesh.primitive_cube_add(size=1)
    tile = bpy.context.object
    tile.scale = (0.985, 0.985, 0.02)
    tile.data.materials.append(m("grass", "#73c6a5"))
    for ty in range(-8, MAP_H + 8):
        for tx in range(-8, MAP_W + 8):
            t = tile.copy()
            t.location = (tx + 0.5, -(ty + 0.5), -0.02)
            bpy.context.collection.objects.link(t)
    bpy.data.objects.remove(tile)


# -- light: WorldView3D's sun (from the south-east, 55 degrees up) and ambient, plus a soft
#    ceiling light so the room doesn't depend on the sun alone ---------------------------------
if OUTDOOR:
    outdoor_light()
if not OUTDOOR:
    sun_d = bpy.data.lights.new("sun", "SUN")
    sun_d.energy = 1.2 * LIGHT / E
    sun_d.angle = math.radians(8)
    sun = bpy.data.objects.new("sun", sun_d)
    sun.rotation_euler = (math.radians(55), 0, math.radians(-20))
    bpy.context.collection.objects.link(sun)
    ceil_d = bpy.data.lights.new("ceiling", "AREA")
    ceil_d.energy = 40 * LIGHT / E
    ceil_d.size = 4
    ceil = bpy.data.objects.new("ceiling", ceil_d)
    ceil.location = (CX, FY, 3.2)
    bpy.context.collection.objects.link(ceil)
    # a broad fill from behind the camera, so the walls and the fronts of the furniture read as
    # evenly as on the GBA
    fill_d = bpy.data.lights.new("fill", "AREA")
    fill_d.energy = 1200 * LIGHT / E
    fill_d.size = 8
    fill = bpy.data.objects.new("fill", fill_d)
    fill.location = (CX, FY - 10 * K, 5.0)
    fill.rotation_euler = (Vector((CX, WALL_Y - 1, 1.0)) - fill.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(fill)
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (*kit.rgb("#d8d4c8"), 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.65 * LIGHT / E
    scene.world = world

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_adaptive_sampling = True
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 6
scene.view_settings.view_transform = "Standard"
scene.render.image_settings.file_format = "PNG"
RES = (1200, 800)
scene.render.resolution_x, scene.render.resolution_y = RES
scene.render.resolution_percentage = SCALE


def camera(name, loc, target, fov_v=None, ortho=None):
    cd = bpy.data.cameras.new(name)
    cd.sensor_fit = "VERTICAL"
    if ortho:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho
    else:
        cd.angle_y = math.radians(fov_v)
    cam = bpy.data.objects.new(name, cd)
    bpy.context.collection.objects.link(cam)
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    scene.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("rendered", name)


def game():
    # WorldView3D.CameraOffset: frames the GBA's 15x10 tiles; at 3:2 the width decides
    pitch, fov = math.radians(60), math.radians(40)
    half_h = max(10 / 2 * math.sin(pitch), 15 / 2 / (RES[0] / RES[1]))
    dist = half_h / math.tan(fov / 2)
    target = Vector((PLAYER_TILE[0] + 0.5, -(PLAYER_TILE[1] + 0.5), 0.5))
    camera("game", target + Vector((0, -math.cos(pitch), math.sin(pitch))) * dist, target, fov_v=40)


def whole_map():
    # the game camera's angle, pulled back to frame the whole map (for rooms bigger than
    # the GBA screen, to compare with a full-map capture)
    pitch, fov = math.radians(60), math.radians(40)
    half_h = max((MAP_H * math.sin(pitch) + 2.5 * math.cos(pitch)) / 2, MAP_W / 2 / (RES[0] / RES[1])) * 1.1
    dist = half_h / math.tan(fov / 2)
    target = Vector((MAP_W / 2, -MAP_H / 2 - 0.4, 0.6))
    camera("map", target + Vector((0, -math.cos(pitch), math.sin(pitch))) * dist, target, fov_v=40)


views = {
    "game": game,
    "map": whole_map,
    "hero": lambda: camera("hero", (CX - 6.7 * K, FY - 6.5 * K, 6.4 * K), (CX + 0.1, FY + 0.6, 0.8), fov_v=38),
    "top": lambda: camera(
        "top", (CX, -MAP_H / 2, 30), (CX, -MAP_H / 2 + 0.0001, 0), ortho=max(MAP_W, MAP_H * 1.5) * 1.07
    ),
}
done = []
for v in VIEWS:
    views[v]()
    done.append(v)


def pixels(path):
    img = bpy.data.images.load(path)
    w, h = img.size
    p = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    bpy.data.images.remove(img)
    return p


if not done:
    sys.exit(0)
W, H = RES[0] * SCALE // 100, RES[1] * SCALE // 100
tiles = []
if REF and os.path.exists(REF):
    r = pixels(os.path.abspath(REF))
    k = max(1, min(W // r.shape[1], H // r.shape[0]))
    r = np.repeat(np.repeat(r, k, 0), k, 1)
    cell = np.zeros((H, W, 4), np.float32)
    cell[..., 3] = 1
    y0, x0 = (H - r.shape[0]) // 2, (W - r.shape[1]) // 2
    cell[y0 : y0 + r.shape[0], x0 : x0 + r.shape[1]] = r
    tiles.append(cell)
tiles += [pixels(os.path.join(OUT, v + ".png")) for v in done]
cols = 2
rows = (len(tiles) + cols - 1) // cols
sheet = np.ones((rows * H, cols * W, 4), np.float32)
for i, t in enumerate(tiles):
    y = (rows - 1 - i // cols) * H
    sheet[y : y + H, (i % cols) * W : (i % cols + 1) * W] = t[:H, :W]
img = bpy.data.images.new("sheet", cols * W, rows * H)
img.pixels = sheet.ravel()
img.filepath_raw = os.path.join(OUT, "sheet.png")
img.file_format = "PNG"
img.save()
print("placed:", ", ".join(placed))
print("wrote", os.path.join(OUT, "sheet.png"))
if BLEND:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(BLEND))
