"""Renders generated characters side by side for review.

    blender -b --factory-startup -P tools/blender/characters/lineup.py -- OUT.png a.glb b.glb ... \
        [--pose Idle|Walk|Run] [--frame 8] [--expression 0-4] [--view front|game] [--yaw degrees] [--studio] [--no-denoise] [--res 1600x700]

Each character is posed at a frame of a clip and scaled to the height the game gives it
(--heights NAME=tiles,...; default 1.5). --expression shifts the Face material's UV by a
fifth per step, the way a client would pick an expression from the atlas.
"""

import math
import os
import sys

import bpy
import _cycles


argv = sys.argv[sys.argv.index("--") + 1 :]


def opt(name, default=None):
    if name in argv:
        i = argv.index(name)
        v = argv[i + 1]
        del argv[i : i + 2]
        return v
    return default


POSE = opt("--pose", "Idle")
FRAME = float(opt("--frame", "1"))
EXPR = int(opt("--expression", "0"))
VIEW = opt("--view", "front")
YAW = math.radians(float(opt("--yaw", "0")))
STUDIO = "--studio" in argv
if STUDIO:
    argv.remove("--studio")
RES = [int(x) for x in opt("--res", "1600x700").split("x")]
SAMPLES = int(opt("--samples", "32"))
HEIGHTS = dict((k, float(v)) for k, v in (kv.split("=") for kv in opt("--heights", "").split(",") if kv))
POSES = dict((k, v) for k, v in (kv.split("=") for kv in opt("--poses", "").split(",") if kv))
EXPRS = dict((k, int(v)) for k, v in (kv.split("=") for kv in opt("--expressions", "").split(",") if kv))
out, files = argv[0], [p for p in argv[1:] if p != "--no-denoise"]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

x = 0.0
gap = 1.25
for path in files:
    name = os.path.splitext(os.path.basename(path))[0]
    before = set(bpy.data.objects)
    old_actions = set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == "ARMATURE")
    body = next(o for o in new if o.type == "MESH")
    root = next((o for o in new if o.parent is None), arm)
    pose = POSES.get(name, POSE)
    # Each GLB has a different rest pose. Never borrow another model's action.
    actions = set(bpy.data.actions) - old_actions
    act = next(a for a in actions if a.name.split(".")[0].split("_")[0] == pose)
    arm.animation_data_create()
    arm.animation_data.action = act
    if hasattr(act, "slots"):
        arm.animation_data.action_slot = act.slots[0]
    # Match the other Blender previews. Remove only the export-time light
    # compensation for the game, leaving vertex occlusion and textures intact.
    exposure = body.get("game_exposure", 1.0)
    if exposure != 1.0:
        for m in body.data.materials:
            lift = body.get("skin_light", 1.0) if m.name.split(".")[0] in ("Skin", "Face", "Eyes") else 1.0
            nt = m.node_tree
            base = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"]
            if base.is_linked:
                scale = nt.nodes.new("ShaderNodeVectorMath")
                scale.operation = "SCALE"
                scale.inputs["Scale"].default_value = 1 / (exposure * lift)
                nt.links.new(base.links[0].from_socket, scale.inputs[0])
                nt.links.new(scale.outputs[0], base)
            else:
                base.default_value = (*(c / (exposure * lift) for c in base.default_value[:3]), 1)
    # face expression
    e = EXPRS.get(name, EXPR)
    for m in body.data.materials:
        if m.name.startswith("Face") and m.node_tree:
            nt = m.node_tree
            tex = next(n for n in nt.nodes if n.type == "TEX_IMAGE")
            mp = nt.nodes.new("ShaderNodeMapping")
            mp.inputs["Location"].default_value[0] = 0.2 * e
            uvn = nt.nodes.new("ShaderNodeUVMap")
            nt.links.new(uvn.outputs["UV"], mp.inputs["Vector"])
            nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    scene.frame_set(int(FRAME))
    bpy.context.view_layer.update()
    # height from the evaluated mesh
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    zs = [(body.matrix_world @ v.co).z for v in ev.data.vertices]
    h = max(zs) - min(zs)
    k = HEIGHTS.get(name, 1.5) / h
    root.scale = (k * root.scale[0], k * root.scale[1], k * root.scale[2])
    # A swimmer's origin is on the water, not on the ground.
    root.location = (x, 0, (root.location.z - min(zs)) * k)
    root.rotation_mode = "XYZ"
    root.rotation_euler.z += YAW
    x += gap

# ground, light, camera
bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, 0))
g = bpy.context.object
gm = bpy.data.materials.new("ground")
gm.use_nodes = True
gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (
    (0.72, 0.72, 0.72, 1) if STUDIO else (0.17, 0.55, 0.38, 1)
)
gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1
g.data.materials.append(gm)

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 3.2
sun.rotation_euler = (math.radians(40), 0, math.radians(-25))
scene.collection.objects.link(sun)
world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (
    (0.8, 0.8, 0.8, 1) if STUDIO else (0.75, 0.85, 1.0, 1)
)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.49 if STUDIO else 0.9
if STUDIO:  # soft key light from the front left, like a product shot
    sun.data.energy = 2.0
    sun.data.angle = math.radians(42)
    sun.rotation_euler = (math.radians(56), 0, math.radians(-24))
    rim = bpy.data.objects.new("Rim", bpy.data.lights.new("Rim", "SUN"))
    rim.data.energy = 1.65
    rim.data.angle = math.radians(36)
    rim.rotation_euler = (math.radians(55), 0, math.radians(150))
    scene.collection.objects.link(rim)
scene.world = world

cx = (x - gap) / 2
tallest = max([1.5, *HEIGHTS.values()])
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(cam)
cam.data.type = "ORTHO"
if VIEW == "game":  # WorldView3D's angle outdoors: from the south, looking 52 degrees down
    pitch = math.radians(90 - 52)
else:
    pitch = math.radians(78)
cam.rotation_euler = (pitch, 0, 0)
d = 20
cam.location = (cx, -d * math.sin(pitch), tallest / 2 + d * math.cos(pitch))
cam.data.ortho_scale = max(x + 0.1, (tallest + 0.25) * RES[0] / RES[1])
scene.camera = cam

scene.render.engine = "CYCLES"
scene.cycles.samples = SAMPLES
scene.cycles.max_bounces = 3
scene.cycles.diffuse_bounces = 2
scene.cycles.use_denoising = getattr(_cycles, "with_openimagedenoise", False) and "--no-denoise" not in sys.argv
scene.cycles.device = "CPU"
scene.render.resolution_x, scene.render.resolution_y = RES
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
print("WROTE", out)
