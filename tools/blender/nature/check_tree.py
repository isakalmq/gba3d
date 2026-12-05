# Checks the tree model (godot/assets/nature/tree.glb, made by tree.py) against the two
# things its shape is tuned for:
#
#   blender -b --factory-startup -P tools/blender/nature/check_tree.py [-- GLB]
#
# 1. Trunk visibility. World3D looks down at 60 degrees (CameraPitchDeg in World3D.cs), and
#    a canopy that is widest low down hides the whole trunk from there. For three angles
#    around the front (-30, 0, +30 degrees), a ray goes from the trunk's surface towards the
#    camera, going up in 0.05 steps; the height reached before a leaf or the core blocks it
#    is the part of the trunk the player sees. The trunk's own roots do not count.
# 2. Tidiness. The number of pairs of leaves whose triangles cut through each other. Leaves
#    that overlap are fine, those that interpenetrate z-fight. A tree whose leaves are
#    scattered in random directions has several hundred; tree.py tests each leaf against the
#    ones before it, so this should print 0.
#
# Prints a short report; nothing is written.
import math
import os
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

CAMERA_PITCH = 60.0      # degrees below the horizon, as World3D.CameraPitchDeg
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
GLB = os.path.abspath(ARGS[0]) if ARGS else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "godot", "assets", "nature", "tree.glb")

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
ob = next(o for o in bpy.data.objects if o.type == "MESH")
me = ob.data
mat = [m.name for m in me.materials]
bvh = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get())

# -- trunk visibility ---------------------------------------------------------------------
bark = [p for p in me.polygons if mat[p.material_index] == "bark"]
to_camera = Vector((0, -math.cos(math.radians(CAMERA_PITCH)), math.sin(math.radians(CAMERA_PITCH))))
seen = []
for az in (-30, 0, 30):
    a = math.radians(az)
    out = Vector((math.sin(a), -math.cos(a), 0))               # towards the camera, turned by az
    candidates = [p for p in bark
                  if math.hypot(p.center.x, p.center.y) > 1e-6
                  and Vector((p.center.x, p.center.y, 0)).normalized().dot(out) > 0.985 and p.normal.dot(out) > 0.3]
    free = 0.0
    for k in range(1, 40):
        h = 0.05 * k
        f = min(candidates, key=lambda p: abs(p.center.z - h))
        hit = bvh.ray_cast(f.center + f.normal * 0.01, to_camera)
        if hit[0] is not None and mat[me.polygons[hit[2]].material_index] in ("leaf", "canopy_core"):
            break
        free = h
    seen.append(free)
height = max(v.co.z for v in me.vertices)
print(f"tree {height:.2f} tall; trunk visible from the ground up to "
      f"{seen[0]:.2f} / {seen[1]:.2f} / {seen[2]:.2f} at -30 / 0 / +30 degrees ({CAMERA_PITCH:.0f} degree camera)")

# -- leaves cutting through each other ----------------------------------------------------
leaf_polys = [p for p in me.polygons if mat[p.material_index] == "leaf"]
parent = {}


def find(a):
    while parent.setdefault(a, a) != a:
        parent[a] = parent[parent[a]]
        a = parent[a]
    return a


for p in leaf_polys:                                           # a leaf = a connected set of triangles
    vs = list(p.vertices)
    for v in vs[1:]:
        parent[find(v)] = find(vs[0])
leaf_of = {p.index: find(p.vertices[0]) for p in leaf_polys}
pairs = {tuple(sorted((leaf_of[a], leaf_of[b]))) for a, b in bvh.overlap(bvh)
         if a in leaf_of and b in leaf_of and leaf_of[a] != leaf_of[b]}
print(f"{len(set(leaf_of.values()))} leaves; {len(pairs)} pairs of leaves cut through each other")
