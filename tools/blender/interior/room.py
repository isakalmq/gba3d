# Put a room together from the interior pieces (godot/assets/interior/*.glb) as a room file
# (rooms/<map>.json) places them, and render it for review next to the GBA screen:
#
#   blender -b --factory-startup -P tools/blender/interior/room.py -- rooms/brendans_house_2f.json OUTDIR \
#       [--ref SCREENSHOT.png] [--samples 32] [--views game,hero,top] [--blend FILE] [--percent 50] [--game]
#
# --game also writes the placements for the game, godot/assets/interior/rooms/<game_map>.json
# (game_map is the map's constant as the bridge names it, e.g. LITTLEROOT_TOWN_BRENDANS_HOUSE_2F),
# with the wall-standing pieces already pushed back and in Godot's axes; World3D reads it
# when the player is on that map. --views none skips the renders.
#
# Room coordinates have the origin at the map's north-west corner, tile (c, r) centred on
# (c + 0.5, -(r + 0.5)), the back wall's face on Y = wall_y. Each piece is
#   {"name": "tv", "at": [x, y, z], "turn": degrees about Z}
# and y = null pushes it back until it touches the wall; y = "wall" puts a wall piece (a
# picture, the stairs: origin on the wall's surface) on the wall. "at" may also be a list of
# positions, for a piece that repeats (trees, flowers): it is imported once and copied.
# Missing pieces are skipped, so this works while the room is being built.
#
# A town has "outdoor": true: no walls, World3D's outdoor light (the sun from the south-east
# and its ambient, scaled in the game by the town's "light", which these renders assume is
# 0.55) instead of the room light, grass round the map, and optionally a "border"
# forest drawn round it for the review, as the game draws the layout's border block there:
#   "border": {"piece": "tree", "margin": 6, "open": [[x0, y0, x1, y1], ...]}
# puts the piece on the 2x2 border block's trunks (even columns, odd rows) out to margin tiles
# beyond the map, except in the open boxes (the exits to the next maps), in tiles.
#   game   World3D's camera on the player standing on player_tile, as in the GBA screenshot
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

a = sys.argv[sys.argv.index("--") + 1:]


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
LIGHT = float(opt("--light", "1.0"))      # scales every light, for calibrating
SCALE = int(opt("--percent", "100"))      # render size in percent, for quick tests
ASSETS = os.path.join(kit.ROOT, "godot", "assets", "interior")
os.makedirs(OUT, exist_ok=True)
E = kit.GAME_EXPOSURE

OUTDOOR = bool(ROOM.get("outdoor"))
WALL_Y = 0.0 if OUTDOOR else ROOM.get("wall_y", -2.0)
MAP_W, MAP_H = ROOM["size"]


def positions(at):
    return at if isinstance(at[0], list) else [at]


PIECES = [(p["name"], *xyz, p.get("turn", 0)) for p in ROOM["pieces"] for xyz in positions(p["at"])]
BORDER = ROOM.get("border") if OUTDOOR else None
GAP = 0.03          # between a piece's back and the wall
CX, FY = MAP_W / 2, (WALL_Y - MAP_H) / 2     # the middle of the floor
K = max(MAP_W, MAP_H) / 9                     # camera distances were set for a 9 x 8 room

kit.reset()
scene = bpy.context.scene


def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def bounds(objs):
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type == "MESH" for c in o.bound_box]
    return (Vector([min(p[i] for p in pts) for i in range(3)]),
            Vector([max(p[i] for p in pts) for i in range(3)]))


imported = {}       # name -> (objects, bounds) of its first copy


def copy_of(objs):
    """Another copy of an imported piece, sharing its meshes."""
    new = {o: o.copy() for o in objs}
    for o, c in new.items():
        bpy.context.collection.objects.link(c)
        if o.parent in new:
            c.parent = new[o.parent]
    return list(new.values())


placed, resolved = [], []
border = []
if BORDER:
    def open_at(x, y):
        return any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in BORDER.get("open", []))
    m = BORDER.get("margin", 6)
    for ty in range(-m + 1, MAP_H + m, 2):      # trunk rows: odd
        for tx in range(-m, MAP_W + m, 2):      # left trunk tiles: even
            inside = -1 <= tx < MAP_W and 0 <= ty <= MAP_H
            if inside or any(open_at(tx + i, ty - j) for i in (0, 1) for j in (0, 1)):
                continue
            border.append((BORDER["piece"], tx + 1.0, -(ty + 0.5), 0.0, 0))
for name, x, y, z, turn in PIECES + border:
    path = os.path.join(ASSETS, name + ".glb")
    if not os.path.exists(path):
        if name not in imported:
            print("missing", name)
            imported[name] = None
        continue
    if imported.get(name):
        objs = copy_of(imported[name][0])
        lo, hi = imported[name][1]
    else:
        objs = import_glb(path)
        lo, hi = bounds(objs)
        imported[name] = (objs, (lo, hi))
    roots = [o for o in objs if o.parent is None]
    if y is None:               # stands against the wall: pushed back until it touches it
        y = WALL_Y - GAP - hi.y
    elif y == "wall":           # hangs on or is set into the wall (origin on its surface)
        y = WALL_Y
    for r in roots:
        r.rotation_mode = "XYZ"
        r.rotation_euler.z += math.radians(turn)
        r.location = Vector((x, y, z)) + r.location
    if (name, x, y, z, turn) in border:
        continue
    placed.append(name)
    resolved.append((name, x, y, z, turn))
    print(f"placed {name} at ({x:.2f}, {y:.2f}, {z:.2f})")

if GAME:
    # Blender (x, y, z), Z up, is Godot (x, z, -y), Y up; a turn about Z is the same turn about Y
    game = {"map": ROOM["game_map"], "source": "tools/blender/interior/rooms/" + os.path.basename(a[0])}
    if OUTDOOR:     # a town: the game lights it as outdoors (scaled by light), and draws people on water at water_level
        game.update(outdoor=True, light=ROOM.get("light", 1.0), water_level=ROOM.get("water_level", 0.0))
    game["pieces"] = [{"name": n, "position": [round(x, 4) + 0.0, round(z, 4) + 0.0, round(-y, 4) + 0.0], "yaw": t}
                      for n, x, y, z, t in resolved]
    path = os.path.join(kit.ROOT, "godot", "assets", "interior", "rooms", ROOM["game_map"] + ".json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:      # one piece per line
        body = ",\n".join("    " + json.dumps(p) for p in game.pop("pieces"))
        f.write(json.dumps(game, indent=2)[:-2] + ',\n  "pieces": [\n' + body + "\n  ]\n}\n")
    print("wrote", path)

# the player on the tile the GBA screenshot centres on
PLAYER_GLB = os.path.join(kit.ROOT, "godot", "assets", "quaternius_characters", "Casual2_Male.glb")
PLAYER_COLOURS = {"Skin": 0xEDBA99, "Hair": 0xE0E0DB, "Shirt": 0xC72921, "Pants": 0x292933, "Belt": 0x1F1F1F}
PLAYER_TILE = tuple(ROOM.get("player_tile", (MAP_W // 2, MAP_H // 2)))
if os.path.exists(PLAYER_GLB):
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
    root.rotation_euler.z += math.pi      # facing south, towards the camera

if OUTDOOR:
    # grass round the map (the game draws its border and the next maps there): a frame, not a
    # plane under the map, which would show through a town's sunken ponds
    g = bpy.data.materials.new("grass_round")
    g.use_nodes = True
    g.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*[c * E for c in kit.rgb("#73c5a4")], 1)
    g.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
    R = 20
    for x0, y0, x1, y1 in ((-R, -R, MAP_W + R, 0), (-R, MAP_H, MAP_W + R, MAP_H + R), (-R, 0, 0, MAP_H), (MAP_W, 0, MAP_W + R, MAP_H)):
        bpy.ops.mesh.primitive_plane_add(size=1, location=((x0 + x1) / 2, -(y0 + y1) / 2, -0.002))
        bpy.context.object.scale = (x1 - x0, y1 - y0, 1)
        bpy.context.object.data.materials.append(g)


def outdoor_light():
    # World3D's town light (its sun and ambient scaled by the room file's "light", 0.55 for
    # Petalburg): the sun from the south-east, 55 degrees up, and an ambient of World3D's
    # colour. Calibrated against Godot renders of the Petalburg ground: grass, sand and water
    # come out within a few levels of the game's (and of the GBA's).
    sd = bpy.data.lights.new("sun", "SUN")
    sd.energy = 2.55 * LIGHT / E
    sd.color = (1.0, 0.96, 0.86)
    sd.angle = math.radians(3)
    so = bpy.data.objects.new("sun", sd)
    so.rotation_euler = (math.radians(35), 0, math.radians(35))
    bpy.context.collection.objects.link(so)
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (*kit.rgb((153, 158, 179)), 1)
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.77 * LIGHT / E
    scene.world = w


def room_light():
    # -- light: World3D's sun (from the south-east, 55 degrees up) and ambient, plus a soft
    #    ceiling light so the room doesn't depend on the sun alone -------------------------------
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


(outdoor_light if OUTDOOR else room_light)()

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
    # World3D.CameraOffset: frames the GBA's 15x10 tiles; at 3:2 the width decides
    pitch, fov = math.radians(60), math.radians(40)
    half_h = max(10 / 2 * math.sin(pitch), 15 / 2 / (RES[0] / RES[1]))
    dist = half_h / math.tan(fov / 2)
    target = Vector((PLAYER_TILE[0] + 0.5, -(PLAYER_TILE[1] + 0.5), 0.5))
    camera("game", target + Vector((0, -math.cos(pitch), math.sin(pitch))) * dist, target, fov_v=40)


views = {
    "game": game,
    "hero": lambda: camera("hero", (CX - 6.7 * K, FY - 6.5 * K, 6.4 * K), (CX + 0.1, FY + 0.6, 0.8), fov_v=38),
    "top": lambda: camera("top", (CX, -MAP_H / 2, 30), (CX, -MAP_H / 2 + 0.0001, 0), ortho=max(MAP_W, MAP_H * 1.5) * 1.07),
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
    cell[y0:y0 + r.shape[0], x0:x0 + r.shape[1]] = r
    tiles.append(cell)
tiles += [pixels(os.path.join(OUT, v + ".png")) for v in done]
cols = 2
rows = (len(tiles) + cols - 1) // cols
sheet = np.ones((rows * H, cols * W, 4), np.float32)
for i, t in enumerate(tiles):
    y = (rows - 1 - i // cols) * H
    sheet[y:y + H, (i % cols) * W:(i % cols + 1) * W] = t[:H, :W]
img = bpy.data.images.new("sheet", cols * W, rows * H)
img.pixels = sheet.ravel()
img.filepath_raw = os.path.join(OUT, "sheet.png")
img.file_format = "PNG"
img.save()
print("placed:", ", ".join(placed))
print("wrote", os.path.join(OUT, "sheet.png"))
if BLEND:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(BLEND))
