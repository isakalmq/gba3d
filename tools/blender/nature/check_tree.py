# Checks the tree models (godot/assets/nature/tree.glb and tree_b.glb, made by tree.py) against
# the things their shape is tuned for:
#
#   blender -b --factory-startup -P tools/blender/nature/check_tree.py [-- GLB ...]
#
# 1. Trunk visibility. World3D looks down at 60 degrees (CameraPitchDeg in client/src/world_view_3d.cpp), and
#    a canopy that is widest low down hides the whole trunk from there. For three angles
#    around the front (-30, 0, +30 degrees), a ray goes from the trunk's surface towards the
#    camera, going up in 0.05 steps; the height reached before a leaf or the core blocks it
#    is the part of the trunk the player sees. The trunk's own roots do not count.
# 2. Gaps in the canopy. Rays from 16 views (60 and 35 degrees above the horizon, 8 directions
#    each) over the canopy: the share where the dark core shows between leaves, and the share
#    where you can see straight through to the sky or ground (a gap inside the canopy's
#    outline, not the ragged edge of the outline itself).
# 3. Tidiness. The number of pairs of leaves whose triangles cut through each other. Leaves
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
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "..", "..", "godot", "assets", "nature")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
GLBS = [os.path.abspath(a) for a in ARGS] or [os.path.join(ASSETS, n) for n in ("tree.glb", "tree_b.glb")]


def check(glb):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    ob = next(o for o in bpy.data.objects if o.type == "MESH")
    me = ob.data
    mat = [m.name for m in me.materials]
    bvh = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get())
    print(f"-- {os.path.basename(glb)}")

    # -- trunk visibility -----------------------------------------------------------------
    bark = [p for p in me.polygons if mat[p.material_index] == "bark"]
    to_camera = Vector((0, -math.cos(math.radians(CAMERA_PITCH)), math.sin(math.radians(CAMERA_PITCH))))
    seen = []
    for az in (-30, 0, 30):
        a = math.radians(az)
        out = Vector((math.sin(a), -math.cos(a), 0))               # towards the camera, turned by az
        candidates = [p for p in bark
                      if math.hypot(p.center.x, p.center.y) > 1e-6
                      and Vector((p.center.x, p.center.y, 0)).normalized().dot(out) > 0.985
                      and p.normal.dot(out) > 0.3]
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

    # -- gaps in the canopy ---------------------------------------------------------------
    n = 90
    span = [-1.3 + 2.6 * i / (n - 1) for i in range(n)]
    core_n = through_n = canopy_n = 0
    for pitch in (60, 35):
        for az in range(0, 360, 45):
            a, p = math.radians(az), math.radians(pitch)
            to_cam = Vector((math.sin(a) * math.cos(p), -math.cos(a) * math.cos(p), math.sin(p)))
            u = to_cam.cross(Vector((0, 0, 1))).normalized()
            v = to_cam.cross(u).normalized()
            cell = [[None] * n for _ in range(n)]        # what each ray hits first: material or None
            for yi, j in enumerate(span):
                for xi, i in enumerate(span):
                    h = bvh.ray_cast(Vector((0, 0, 1.9)) + u * i + v * j + to_cam * 6, -to_cam)
                    cell[yi][xi] = mat[me.polygons[h[2]].material_index] if h[0] is not None else None
            outside = set()                              # empty cells connected to the border: the sky around the tree
            todo = [(y, x) for y in range(n) for x in range(n) if y in (0, n - 1) or x in (0, n - 1)]
            while todo:
                y, x = todo.pop()
                if not (0 <= y < n and 0 <= x < n) or (y, x) in outside or cell[y][x] is not None:
                    continue
                outside.add((y, x))
                todo += [(y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)]
            for y in range(n):
                for x in range(n):
                    c = cell[y][x]
                    if c in ("leaf", "canopy_core"):
                        canopy_n += 1
                        core_n += c == "canopy_core"
                    elif c is None and (y, x) not in outside:
                        canopy_n += 1
                        through_n += 1
    print(f"gaps in the canopy: the core shows in {100 * core_n / canopy_n:.1f}% of it, "
          f"you see through it in {100 * through_n / canopy_n:.1f}%")

    # -- leaves cutting through each other ------------------------------------------------
    leaf_polys = [p for p in me.polygons if mat[p.material_index] == "leaf"]
    parent = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for p in leaf_polys:                                       # a leaf = a connected set of triangles
        vs = list(p.vertices)
        for v in vs[1:]:
            parent[find(v)] = find(vs[0])
    leaf_of = {p.index: find(p.vertices[0]) for p in leaf_polys}
    pairs = {tuple(sorted((leaf_of[a], leaf_of[b]))) for a, b in bvh.overlap(bvh)
             if a in leaf_of and b in leaf_of and leaf_of[a] != leaf_of[b]}
    print(f"{len(set(leaf_of.values()))} leaves; {len(pairs)} pairs of leaves cut through each other")


for g in GLBS:
    check(g)
