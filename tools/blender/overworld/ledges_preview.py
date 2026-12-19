# Render the ledge kit (godot/assets/overworld/ledges.glb) laid out the way WorldView3D places it,
# for review:
#
#   blender -b --factory-startup -P tools/blender/overworld/ledges_preview.py -- OUTDIR \
#       [--layout route101|corners|kit] [--ref IMG] [--samples 24] [--res 960x640] [--views game,close,hero]
#       [--glb PATH]
#
# Layouts: route101 is Route 101's two ledges as the bridge reports them (the upper one turns
# through an inner and an outer corner); corners frames that turn up close; kit is a raised square ringed by ledges dropping all
# four ways, a run with both ends and a one-tile ledge. Each placement is (x, y, piece, facing)
# in map coordinates (tile (x, y) spans [x, x+1] x [y, y+1], +y south), as in WorldView3D.
# The light imitates WorldView3D's sun and ambient. Writes OUTDIR/<view>.png and OUTDIR/sheet.png
# with the reference image (e.g. the GBA's picture of the place) first.
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "interior"))
import kit  # noqa: E402

a = sys.argv[sys.argv.index("--") + 1 :]


def opt(name, default=None):
    return a[a.index(name) + 1] if name in a else default


OUT = os.path.abspath(a[0])
LAYOUT = opt("--layout", "route101")
REF = opt("--ref")
SAMPLES = int(opt("--samples", "24"))
RES = tuple(int(v) for v in opt("--res", "960x640").split("x"))
VIEWS = opt("--views", "game,close,hero").split(",")
GLB = opt("--glb", os.path.join(kit.OVERWORLD_OUT, "ledges.glb"))
os.makedirs(OUT, exist_ok=True)
E = kit.GAME_EXPOSURE

S, N, W_, E_ = "S", "N", "W", "E"
LAYOUTS = {
    # native/tests/rom_tests.cpp: "the ledges of Route 101"
    "route101": dict(
        area=(0, 3, 15, 15),
        player=(8, 5),
        pieces=[
            (6, 6, "corner_inner", S),
            (7, 6, "straight", S),
            (8, 6, "straight", S),
            (9, 6, "straight", S),
            (10, 6, "end_right", S),
            (2, 7, "end_left", S),
            (3, 7, "straight", S),
            (4, 7, "straight", S),
            (5, 7, "straight", S),
            (6, 7, "corner_outer", S),
            (8, 13, "end_left", S),
            (9, 13, "straight", S),
            (10, 13, "straight", S),
            (11, 13, "end_right", S),
        ],
    ),
    # Route 101's corners up close
    "corners": dict(
        area=(5, 5, 9, 9),
        player=(8, 5),
        pieces=[
            (6, 6, "corner_inner", S),
            (7, 6, "straight", S),
            (8, 6, "straight", S),
            (9, 6, "straight", S),
            (10, 6, "end_right", S),
            (2, 7, "end_left", S),
            (3, 7, "straight", S),
            (4, 7, "straight", S),
            (5, 7, "straight", S),
            (6, 7, "corner_outer", S),
        ],
    ),
    "kit": dict(
        area=(0, 0, 15, 8),
        player=(3, 2),
        pieces=[
            (1, 1, "corner_outer", N),
            (2, 1, "straight", N),
            (3, 1, "straight", N),
            (4, 1, "straight", N),
            (5, 1, "corner_outer", E_),
            (1, 2, "straight", W_),
            (1, 3, "straight", W_),
            (5, 2, "straight", E_),
            (5, 3, "straight", E_),
            (1, 4, "corner_outer", W_),
            (2, 4, "straight", S),
            (3, 4, "straight", S),
            (4, 4, "straight", S),
            (5, 4, "corner_outer", S),
            (8, 2, "end_left", S),
            (9, 2, "straight", S),
            (10, 2, "end_right", S),
            (12, 2, "single", S),
            (8, 5, "corner_inner", S),
            (9, 5, "straight", S),
            (10, 5, "end_right", S),
            (7, 6, "end_left", S),
            (8, 6, "corner_outer", S),
            (12, 4, "end_right", E_),
            (12, 5, "straight", E_),
            (12, 6, "end_left", E_),
        ],
    ),
}
YAW = {"S": 0.0, "E": math.pi / 2, "N": math.pi, "W": -math.pi / 2}  # WorldView3D.Yaw

kit.reset()
scene = bpy.context.scene


def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def mat(name, srgb, rough=0.9):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*[c * E for c in kit.rgb(srgb)], 1)
    b.inputs["Roughness"].default_value = rough
    return m


layout = LAYOUTS[LAYOUT]
x0, y0, x1, y1 = layout["area"]

# -- the pieces, placed like WorldView3D: tile centre, turned by the drop -------------------------
src = {o.name.split(".")[0]: o for o in import_glb(GLB) if o.type == "MESH"}
for o in src.values():
    o.hide_render = True
for x, y, piece, f in layout["pieces"]:
    o = src["ledge_" + piece].copy()
    o.hide_render = False
    bpy.context.collection.objects.link(o)
    o.location = (x + 0.5, -(y + 0.5), 0)
    o.rotation_mode = "XYZ"
    o.rotation_euler = (0, 0, YAW[f])

# -- ground: WorldView3D's grass boxes (top at 0), with hairline gaps so the tiles show ------------
ground, gap = mat("ground", "#75af5e"), mat("gap", "#5f9a4c")
bpy.ops.mesh.primitive_plane_add(size=80, location=((x0 + x1) / 2, -(y0 + y1) / 2, -0.004))
bpy.context.object.data.materials.append(gap)
bpy.ops.mesh.primitive_plane_add(size=1)
t = bpy.context.object
t.scale = (0.985, 0.985, 1)
t.data.materials.append(ground)
for ty in range(y0 - 6, y1 + 6):
    for tx in range(x0 - 8, x1 + 8):
        c = t.copy()
        c.location = (tx + 0.5, -(ty + 0.5), 0)
        bpy.context.collection.objects.link(c)
bpy.data.objects.remove(t)

# -- the player for scale ------------------------------------------------------------------------
PLAYER_GLB = os.path.join(kit.ROOT, "godot", "assets", "quaternius_characters", "Casual2_Male.glb")
PLAYER_COLOURS = {"Skin": 0xEDBA99, "Hair": 0xE0E0DB, "Shirt": 0xC72921, "Pants": 0x292933, "Belt": 0x1F1F1F}
if os.path.exists(PLAYER_GLB):
    new = import_glb(PLAYER_GLB)
    root = next(o for o in new if o.parent is None)
    for m in {s.material for o in new for s in getattr(o, "material_slots", []) if s.material}:
        if not m.use_nodes:
            continue
        col = PLAYER_COLOURS.get(m.name.split(".")[0])
        for nd in m.node_tree.nodes:
            if nd.type != "BSDF_PRINCIPLED":
                continue
            bc = nd.inputs["Base Color"]
            for link in list(bc.links):
                m.node_tree.links.remove(link)
            if col is not None:
                bc.default_value = (*kit.rgb((col >> 16 & 255, col >> 8 & 255, col & 255)), 1)
            bc.default_value = (*[v * E for v in bc.default_value[:3]], 1)
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in new if o.type == "MESH" for c in o.bound_box]
    s = 1.5 / (max(p.z for p in pts) - min(p.z for p in pts))
    root.scale = tuple(v * s for v in root.scale)
    px, py = layout["player"]
    root.location = (px + 0.5, -(py + 0.5), 0)

# -- light: WorldView3D's sun (RotationDegrees -55, 35, 0; energy 0.85) and ambient (0.6, 0.62, 0.7
#    at 0.9). Godot's light of energy 1 gives albedo x N.L; Blender's sun gives albedo x S x N.L / pi.
sun_dir_godot = Vector((-0.329, -0.819, -0.470))  # -Z of that rotation
sun_dir = Vector((sun_dir_godot.x, -sun_dir_godot.z, sun_dir_godot.y))  # Godot (x, y, z) -> Blender (x, -z, y)
ld = bpy.data.lights.new("sun", "SUN")
ld.energy = 0.85 * math.pi / E
ld.angle = math.radians(4)
ld.color = (1.0, 0.97, 0.9)
sun = bpy.data.objects.new("sun", ld)
bpy.context.collection.objects.link(sun)
sun.rotation_euler = sun_dir.to_track_quat("-Z", "Y").to_euler()
world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (*kit.rgb((153, 158, 179)), 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.9 / E
scene.world = world

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_adaptive_sampling = True
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 3
scene.view_settings.view_transform = "Standard"
scene.render.image_settings.file_format = "PNG"
scene.render.resolution_x, scene.render.resolution_y = RES
scene.render.resolution_percentage = 100


def camera(name, loc, target, fov_v):
    cd = bpy.data.cameras.new(name)
    cd.sensor_fit = "VERTICAL"
    cd.angle_y = math.radians(fov_v)
    cam = bpy.data.objects.new(name, cd)
    bpy.context.collection.objects.link(cam)
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    scene.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("rendered", name)


centre = Vector(((x0 + x1) / 2, -(y0 + y1) / 2, 0.5))


def game(name, zoom):
    """WorldView3D's camera: 60 degrees down, 40 degree fov, framing 15 x 10 tiles at zoom 1."""
    pitch, fov = math.radians(60), 40
    half = max(10 / 2 * math.sin(pitch), 15 / 2 / (RES[0] / RES[1]))
    dist = half / math.tan(math.radians(fov) / 2) * zoom
    camera(name, centre + Vector((0, -math.cos(pitch), math.sin(pitch))) * dist, centre, fov)


views = {
    "game": lambda: game("game", 1.0),
    "close": lambda: game("close", 0.55),
    "hero": lambda: camera("hero", centre + Vector((-5.5, -7.5, 3.2)), centre + Vector((0, 0, -0.3)), 40),
}
done = []
for v in VIEWS:
    views[v]()
    done.append(v)


# -- sheet: the reference and the views, two per row ---------------------------------------------
def pixels(path):
    img = bpy.data.images.load(path)
    w, h = img.size
    p = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    bpy.data.images.remove(img)
    return p


tiles = []
W, H = RES
if REF and os.path.exists(REF):
    r = pixels(os.path.abspath(REF))
    k = min(W / r.shape[1], H / r.shape[0])
    if k >= 1:
        k = int(k)
        r = np.repeat(np.repeat(r, k, 0), k, 1)
    else:  # shrink by sampling, keeping pixels sharp
        ys = (np.arange(int(r.shape[0] * k)) / k).astype(int)
        xs = (np.arange(int(r.shape[1] * k)) / k).astype(int)
        r = r[ys][:, xs]
    cell = np.zeros((H, W, 4), np.float32)
    cell[..., :3] = 0.12
    cell[..., 3] = 1
    yy, xx = (H - r.shape[0]) // 2, (W - r.shape[1]) // 2
    cell[yy : yy + r.shape[0], xx : xx + r.shape[1]] = r
    tiles.append(cell)
for v in done:
    tiles.append(pixels(os.path.join(OUT, v + ".png")))
cols = 2
rows = (len(tiles) + cols - 1) // cols
sheet = np.ones((rows * H, cols * W, 4), np.float32)
for i, tl in enumerate(tiles):
    rr, cc = i // cols, i % cols
    y = (rows - 1 - rr) * H
    sheet[y : y + H, cc * W : (cc + 1) * W] = tl[:H, :W]
img = bpy.data.images.new("sheet", cols * W, rows * H)
img.pixels = sheet.ravel()
img.filepath_raw = os.path.join(OUT, "sheet.png")
img.file_format = "PNG"
img.save()
print("wrote", os.path.join(OUT, "sheet.png"))
