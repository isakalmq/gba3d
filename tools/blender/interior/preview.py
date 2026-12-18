# Render an interior piece (a GLB from tools/blender/interior/) for review, on a floor of
# tiles with the player model for scale:
#
#   blender -b --factory-startup -P tools/blender/interior/preview.py -- GLB OUTDIR \
#       [--ref CROP.png] [--wall] [--outdoor] [--grid X,Y] [--no-player] [--samples 24] [--res 800x600]
#       [--views game,hero,front,top]
#
# Writes OUTDIR/<view>.png for each view and OUTDIR/sheet.png: the GBA reference crop
# (scaled up, pixels kept sharp) next to the views. --wall puts a back wall right behind
# the piece (for pieces that stand against or hang on a wall). --outdoor is for the overworld
# models (tools/blender/overworld/): grass tiles in the GBA's colour, lit by a sun from where
# WorldView3D's comes from (south-south-east, 55 degrees up) and a sky, instead of a room. --grid X,Y
# puts a tile's centre at (X, Y), so the tiles line up with the piece's own (a one-tile piece
# whose origin is its tile's centre: --grid 0,0); by default a tile corner is at the origin.
# --no-player leaves the player out (he stands right of the piece, in front of the side view). Views:
#   game   WorldView3D's camera angle (60 degrees down, 40 degree fov), closer in
#   hero   a three-quarter view from the front left
#   front  an orthographic front elevation
#   top    an orthographic plan, as the GBA's top-down view
#   side   an orthographic elevation from the right
# Cycles on the CPU; a few seconds to a minute per view depending on the load.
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


GLB, OUT = os.path.abspath(a[0]), os.path.abspath(a[1])
REF = opt("--ref")
WALL = "--wall" in a
OUTDOOR = "--outdoor" in a
GRID = tuple(float(v) for v in opt("--grid").split(",")) if opt("--grid") else None
PLAYER = "--no-player" not in a
SAMPLES = int(opt("--samples", "24"))
RES = tuple(int(v) for v in opt("--res", "800x600").split("x"))
VIEWS = opt("--views", "game,hero,front,top").split(",")
os.makedirs(OUT, exist_ok=True)
E = kit.GAME_EXPOSURE

kit.reset()
scene = bpy.context.scene


def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def bounds(objs):
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type == "MESH" for c in o.bound_box]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def mat(name, srgb, rough=0.8):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*[c * E for c in kit.rgb(srgb)], 1)
    b.inputs["Roughness"].default_value = rough
    return m


piece = import_glb(GLB)
lo, hi = bounds(piece)
size = hi - lo
centre = (lo + hi) / 2
print(f"piece bounds {tuple(round(c, 3) for c in lo)} .. {tuple(round(c, 3) for c in hi)}")

# -- floor: one slab per tile, the gaps show the tile grid; its top is 1 cm below z = 0 so
#    a piece with its own floor at z = 0 (a room shell) does not coincide with it ------------
if OUTDOOR:
    floor_m, gap_m = mat("floor", "#73c6a5"), mat("gap", "#5fae8f")  # Littleroot's grass
else:
    floor_m, gap_m = mat("floor", "#cfc4a4"), mat("gap", "#8f8670")
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -0.035))
bpy.context.object.data.materials.append(gap_m)
bpy.ops.mesh.primitive_cube_add(size=1)
tile = bpy.context.object
tile.scale = (0.98, 0.98, 0.02)
tile.data.materials.append(floor_m)
gx, gy = (GRID[0] - 0.5, GRID[1] - 0.5) if GRID else (0.0, 0.0)  # a tile corner
for ty in range(-7, 6):
    for tx in range(-7, 8):
        t = tile.copy()
        t.location = (math.floor(centre.x - gx) + gx + tx + 0.5, math.floor(centre.y - gy) + gy + ty + 0.5, -0.02)
        bpy.context.collection.objects.link(t)
bpy.data.objects.remove(tile)

wall_y = hi.y + 0.001
if WALL:
    wm = mat("wall", "#e6e2c8", 0.9)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(centre.x, wall_y + 0.1, 1.25))
    w = bpy.context.object
    w.scale = (14, 0.2, 2.5)
    w.data.materials.append(wm)

# -- the player for scale: 1.5 tiles tall, to the right of the piece --------------------------
PLAYER_GLB = os.path.join(kit.ROOT, "godot", "assets", "quaternius_characters", "Casual2_Male.glb")
PLAYER_COLOURS = {"Skin": 0xEDBA99, "Hair": 0xE0E0DB, "Shirt": 0xC72921, "Pants": 0x292933, "Belt": 0x1F1F1F}
if os.path.exists(PLAYER_GLB) and PLAYER:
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
    py = (wall_y - 0.55) if WALL else centre.y
    root.location = (hi.x + 0.6, py, 0)
    root.rotation_mode = "XYZ"
    root.rotation_euler.z += math.radians(-25)
    player_top = 1.5
else:
    player_top = 0


# -- light: a warm key from the front left, a cool fill, a soft room ambient ------------------
def area(name, loc, target, energy, size, colour):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy / E
    ld.size = size
    ld.color = colour
    ob = bpy.data.objects.new(name, ld)
    bpy.context.collection.objects.link(ob)
    ob.location = Vector(loc)
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


world = bpy.data.worlds.new("w")
world.use_nodes = True
scene.world = world
if OUTDOOR:
    # WorldView3D's sun points 55 degrees down, turned 35 degrees: it shines from the
    # south-south-east. Sun and sky are set so an unshaded horizontal surface renders at about
    # its sRGB colour (2/3 from the sun, 1/3 from the sky), as the GBA shows it.
    sd = bpy.data.lights.new("sun", "SUN")
    sd.energy = 2.0 * 0.65 * math.pi / math.sin(math.radians(55))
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
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (*kit.rgb("#dfe8f2"), 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 2.0 * 0.35
else:
    area("key", centre + Vector((-3, -4, 5)), centre, 380, 4, (1.0, 0.96, 0.9))
    area("fill", centre + Vector((4, -3, 2.5)), centre, 90, 4, (0.9, 0.95, 1.0))
    area("top", centre + Vector((0, 0, 6)), centre, 120, 6, (1, 1, 1))
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (*kit.rgb("#d8d4c8"), 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.3 / E

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_adaptive_sampling = True
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.render.image_settings.file_format = "PNG"
scene.render.resolution_x, scene.render.resolution_y = RES
scene.render.resolution_percentage = 100

# frame the piece (and the player's height when the piece is small, for scale)
fr_lo = Vector((lo.x, lo.y, 0))
fr_hi = Vector((hi.x + (1.0 if player_top else 0), hi.y, max(hi.z, 0.3)))
fc = (fr_lo + fr_hi) / 2
radius = max((fr_hi - fr_lo).length / 2, 0.4)
aspect = RES[0] / RES[1]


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


def persp(name, yaw, pitch, fov):
    d = radius / math.sin(math.radians(fov / 2)) * 1.08
    dirn = Vector(
        (
            math.sin(math.radians(yaw)) * math.cos(math.radians(pitch)),
            -math.cos(math.radians(yaw)) * math.cos(math.radians(pitch)),
            math.sin(math.radians(pitch)),
        )
    )
    camera(name, fc + dirn * d, fc, fov_v=fov)


def ortho(name, dirn, w, h):
    s = max(w / aspect, h) * 1.25
    camera(name, fc + Vector(dirn) * 30, fc, ortho=s)


views = {
    "game": lambda: persp("game", 0, 60, 40),
    "hero": lambda: persp("hero", -38, 24, 35),
    "front": lambda: ortho("front", (0, -1, 0), fr_hi.x - fr_lo.x, fr_hi.z - fr_lo.z),
    "top": lambda: ortho("top", (0, -0.0001, 1), fr_hi.x - fr_lo.x, fr_hi.y - fr_lo.y),
    "side": lambda: ortho("side", (1, 0, 0), fr_hi.y - fr_lo.y, fr_hi.z - fr_lo.z),
}
done = []
for v in VIEWS:
    views[v]()
    done.append(v)


# -- contact sheet: the reference crop and the views, two per row ------------------------------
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
    k = max(1, min(W // r.shape[1], H // r.shape[0]))
    r = np.repeat(np.repeat(r, k, 0), k, 1)
    step = max(1, -(-r.shape[0] // H), -(-r.shape[1] // W))  # a reference bigger than a view: shrink it
    r = r[::step, ::step]
    cell = np.zeros((H, W, 4), np.float32)
    cell[..., :3] = 0.12
    cell[..., 3] = 1
    y0, x0 = (H - r.shape[0]) // 2, (W - r.shape[1]) // 2
    cell[y0 : y0 + r.shape[0], x0 : x0 + r.shape[1]] = r
    tiles.append(cell)
for v in done:
    tiles.append(pixels(os.path.join(OUT, v + ".png")))
cols = 2
rows = (len(tiles) + cols - 1) // cols
sheet = np.ones((rows * H, cols * W, 4), np.float32)
for i, t in enumerate(tiles):
    rr, cc = i // cols, i % cols
    # image rows run bottom-up: the first tile goes at the top
    y = (rows - 1 - rr) * H
    sheet[y : y + H, cc * W : (cc + 1) * W] = t[:H, :W]
img = bpy.data.images.new("sheet", cols * W, rows * H)
img.pixels = sheet.ravel()
img.filepath_raw = os.path.join(OUT, "sheet.png")
img.file_format = "PNG"
img.save()
print("wrote", os.path.join(OUT, "sheet.png"))
