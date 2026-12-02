# Put Brendan's room together from the interior pieces (godot/assets/interior/*.glb) and
# render it for review, next to the GBA screen if one is given:
#
#   blender -b --factory-startup -P tools/blender/interior/brendans_room.py -- OUTDIR \
#       [--ref SCREENSHOT.png] [--samples 32] [--views game,hero,top] [--blend FILE]
#
# The placements follow README.md's table: room coordinates with the origin at the map's
# north-west corner, tile (c, r) centred on (c + 0.5, -(r + 0.5)), the back wall's face on
# Y = -2. Pieces that stand against the wall are pushed back until they touch it. Missing
# pieces are skipped, so this works while the room is being built.
#   game   World3D's camera on the player standing on tile (4, 4), as in the GBA screenshot
#   hero   a three-quarter view from the front left
#   top    an orthographic plan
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


OUT = os.path.abspath(a[0])
REF = opt("--ref")
SAMPLES = int(opt("--samples", "32"))
VIEWS = opt("--views", "game,hero").split(",")
BLEND = opt("--blend")
LIGHT = float(opt("--light", "1.0"))      # scales every light, for calibrating
SCALE = int(opt("--percent", "100"))      # render size in percent, for quick tests
ASSETS = os.path.join(kit.ROOT, "godot", "assets", "interior")
os.makedirs(OUT, exist_ok=True)
E = kit.GAME_EXPOSURE

WALL_Y = -2.0
DESK_TOP = 0.75
# name, x, y (None: back against the wall), z, turn about Z in degrees
PIECES = [
    ("brendans_room_shell", 0.0, 0.0, 0.0, 0),
    ("desk", 1.0, None, 0.0, 0),
    ("pc", 0.5, None, DESK_TOP, 0),
    # the sprite shows the chair side-on, facing east (backrest to the west)
    ("desk_chair", 0.5, -2.75, 0.0, -90),
    ("picture", 2.5, WALL_Y, 0.0, 0),
    ("game_console", 3.5, None, 0.0, 0),
    ("tv", 4.5, None, 0.0, 0),
    ("wall_clock", 5.5, WALL_Y, 0.0, 0),
    ("stairs", 7.5, WALL_Y, 0.0, 0),
    ("bed", 1.5, -5.0, 0.0, 0),
    ("rug", 6.0, -5.0, 0.0, 0),
]
GAP = 0.03          # between a piece's back and the wall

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


placed = []
for name, x, y, z, turn in PIECES:
    path = os.path.join(ASSETS, name + ".glb")
    if not os.path.exists(path):
        print("missing", name)
        continue
    objs = import_glb(path)
    roots = [o for o in objs if o.parent is None]
    lo, hi = bounds(objs)
    if y is None:
        y = WALL_Y - GAP - hi.y
    for r in roots:
        r.rotation_mode = "XYZ"
        r.rotation_euler.z += math.radians(turn)
        r.location = Vector((x, y, z)) + r.location
    placed.append(name)
    print(f"placed {name} at ({x:.2f}, {y:.2f}, {z:.2f})")

# the player on the tile the GBA screenshot centres on
PLAYER_GLB = os.path.join(kit.ROOT, "godot", "assets", "quaternius_characters", "Casual2_Male.glb")
PLAYER_COLOURS = {"Skin": 0xEDBA99, "Hair": 0xE0E0DB, "Shirt": 0xC72921, "Pants": 0x292933, "Belt": 0x1F1F1F}
PLAYER_TILE = (4, 4)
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

# -- light: World3D's sun (from the south-east, 55 degrees up) and ambient, plus a soft
#    ceiling light so the room doesn't depend on the sun alone ---------------------------------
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
ceil.location = (4.5, -5.0, 3.2)
bpy.context.collection.objects.link(ceil)
# a broad fill from behind the camera, so the walls and the fronts of the furniture read as
# evenly as on the GBA
fill_d = bpy.data.lights.new("fill", "AREA")
fill_d.energy = 1200 * LIGHT / E
fill_d.size = 8
fill = bpy.data.objects.new("fill", fill_d)
fill.location = (4.5, -15.0, 5.0)
fill.rotation_euler = (Vector((4.5, -3.0, 1.0)) - fill.location).to_track_quat("-Z", "Y").to_euler()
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
    # World3D.CameraOffset: frames the GBA's 15x10 tiles; at 3:2 the width decides
    pitch, fov = math.radians(60), math.radians(40)
    half_h = max(10 / 2 * math.sin(pitch), 15 / 2 / (RES[0] / RES[1]))
    dist = half_h / math.tan(fov / 2)
    target = Vector((PLAYER_TILE[0] + 0.5, -(PLAYER_TILE[1] + 0.5), 0.5))
    camera("game", target + Vector((0, -math.cos(pitch), math.sin(pitch))) * dist, target, fov_v=40)


views = {
    "game": game,
    "hero": lambda: camera("hero", (-2.2, -11.5, 6.4), (4.6, -4.4, 0.8), fov_v=38),
    "top": lambda: camera("top", (4.5, -4.0, 30), (4.5, -3.9999, 0), ortho=9.6),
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


W, H = RES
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
