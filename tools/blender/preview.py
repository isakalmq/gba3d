# Render the Littleroot house (godot/assets/littleroot, made by littleroot_house.py) on a
# tile grid, with its sign and the player model for scale, for review:
#
#   blender -b --factory-startup -P tools/blender/preview.py -- OUTDIR [SAMPLES] [VIEWS...]
#
# VIEWS: view_game (World3D's camera), view_front (orthographic), view_hero, view_back,
# view_top; all by default. Cycles on the CPU, about a minute per view at 64 samples.
import bpy
import math
import os
import re
import sys
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
OUT = os.path.abspath(args[0])
SAMPLES = int(args[1]) if len(args) > 1 else 64
ONLY = set(args[2:])
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
ASSETS = os.path.join(ROOT, "godot", "assets")
PLAYER_GLB = os.path.join(ASSETS, "quaternius_characters", "Casual2_Male.glb")
# the models' colours are scaled for the game's brighter light; undo that here
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "littleroot_house.py")) as f:
    GAME_EXPOSURE = float(re.search(r"^GAME_EXPOSURE = ([0-9.]+)", f.read(), re.M).group(1))
# Brendan's colours from godot/src/Characters.cs
PLAYER_COLOURS = {"Skin": 0xEDBA99, "Hair": 0xE0E0DB, "Shirt": 0xC72921, "Pants": 0x292933, "Belt": 0x1F1F1F}


def lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def mat(name, rgb, rough=0.9):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*[lin(c) * GAME_EXPOSURE for c in rgb], 1)
    b.inputs["Roughness"].default_value = rough
    return m


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
os.makedirs(OUT, exist_ok=True)


def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


import_glb(os.path.join(ASSETS, "littleroot", "littleroot_house.glb"))
# the sign on the tile right of the door, dressed as World3D does: Kenney's, x2.2, facing south
for o in import_glb(os.path.join(ASSETS, "kenney_nature", "sign.glb")):
    if o.parent is None:
        o.location = (3.0, -1.5, 0)
        o.scale = (2.2, 2.2, 2.2)
        o.rotation_mode = "XYZ"
        o.rotation_euler.z += math.pi

# -- ground: one slab per tile, the gaps show the tile grid ---------------------------------
grass, grid = mat("grass", (96, 150, 76)), mat("grid", (70, 112, 58))
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, -0.02))
bpy.context.object.data.materials.append(grid)
bpy.ops.mesh.primitive_cube_add(size=1)
tile = bpy.context.object
tile.scale = (0.97, 0.97, 0.02)
tile.data.materials.append(grass)
tile.name = "tile"
for ty in range(-5, 8):
    for tx in range(-7, 9):
        t = tile.copy()
        t.location = (tx + 0.5, ty + 0.5, -0.01)
        bpy.context.collection.objects.link(t)
bpy.data.objects.remove(tile)

# -- the player for scale: 1.5 tiles tall, on the tile in front of the door ----------------
if os.path.exists(PLAYER_GLB):
    new = import_glb(PLAYER_GLB)
    root = next(o for o in new if o.parent is None)
    arm = next((o for o in new if o.type == "ARMATURE"), None)
    if arm and arm.animation_data:
        idle = next((a for a in bpy.data.actions if a.name.lower().endswith("idle") or "idle" in a.name.lower()), None)
        if idle:
            arm.animation_data.action = idle
    for m in {s.material for o in new for s in getattr(o, "material_slots", []) if s.material}:
        if not m.use_nodes:
            continue
        c = PLAYER_COLOURS.get(m.name.split(".")[0])
        for nd in m.node_tree.nodes:
            if nd.type != "BSDF_PRINCIPLED":
                continue
            bc = nd.inputs["Base Color"]
            if c is not None:
                for l in list(bc.links):
                    m.node_tree.links.remove(l)
                bc.default_value = (lin(c >> 16 & 255), lin(c >> 8 & 255), lin(c & 255), 1)
            bc.default_value = (*[v * GAME_EXPOSURE for v in bc.default_value[:3]], 1)
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in new if o.type == "MESH" for c in o.bound_box]
    hgt = max(p.z for p in pts) - min(p.z for p in pts)
    s = 1.5 / hgt
    root.scale = (root.scale.x * s, root.scale.y * s, root.scale.z * s)
    root.location = (1.0, -2.6, 0)
    root.rotation_mode = "XYZ"
    root.rotation_euler.z += math.radians(-20)

# -- light: a sun and a sky-coloured ambient ------------------------------------------------
sun_data = bpy.data.lights.new("sun", "SUN")
sun_data.energy = 3.2 / GAME_EXPOSURE
sun_data.angle = math.radians(3)
sun = bpy.data.objects.new("sun", sun_data)
sun.rotation_euler = (math.radians(35), math.radians(0), math.radians(-30))
bpy.context.collection.objects.link(sun)
world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (lin(140), lin(184), lin(230), 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.9 / GAME_EXPOSURE
scene.world = world

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.render.film_transparent = False
scene.render.image_settings.file_format = "PNG"


def camera(name, loc, target, lens=None, fov_v=None, ortho=None, res=(1280, 960)):
    cd = bpy.data.cameras.new(name)
    if ortho:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho
    elif fov_v:
        cd.sensor_fit = "VERTICAL"
        cd.angle_y = math.radians(fov_v)
    else:
        cd.lens = lens
    cam = bpy.data.objects.new(name, cd)
    bpy.context.collection.objects.link(cam)
    cam.location = loc
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("rendered", name)


views = {
    # the game's 3D camera: offset (0, 9, 6.5) from the target, 40 degree vertical fov
    "view_game": lambda: camera("view_game", (0.3, -2.0 - 6.5 * 1.25, 9 * 1.25), (0.3, -0.6, 0.6), fov_v=40),
    "view_front": lambda: camera("view_front", (0, -30, 2.6), (0, 0, 2.6), ortho=7.2),
    "view_hero": lambda: camera("view_hero", (-7.8, -9.2, 3.6), (0.2, 0, 1.9), lens=38),
    "view_back": lambda: camera("view_back", (8.5, 8.5, 5.2), (0, 0, 1.8), lens=38),
    "view_top": lambda: camera("view_top", (0, -0.0001, 30), (0, 0, 0), ortho=7.2),
}
for k, f in views.items():
    if not ONLY or k in ONLY:
        f()
