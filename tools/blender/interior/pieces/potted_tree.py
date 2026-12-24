# The potted trees in the shared house layouts (LAYOUT_HOUSE1 columns 8-9 row 1 and 9 row 7,
# LAYOUT_HOUSE2 columns 0 and 10 row 6), built from code after the user's reference photo:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/potted_tree.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/potted_tree.glb. Flat colours.
#
# The sprite (16 x 30 px): a round crown of light green leaves (#a4cd6a, lit #c5ffac), a short
# olive trunk and a round grey-white pot. The reference photo (a toy-like little tree): a
# plain white glazed pot, straight-sided with a rounded rim, dark soil; a slim brown trunk with
# a kink and a stub of a branch; a dome of a crown made of rosettes of small, cushiony oval
# leaves, matte like modelling clay, and strings of leaves hanging from its edge. Here the
# same: the crown is a dark green core covered in rosettes (a ring of leaves round a few
# smaller upright ones), placed over the dome on a Fibonacci spiral, and strings of paired
# leaves hang from round its lower edge; every leaf is one small cushion mesh, all in one
# object, in two greens.
#
# Origin: the middle of the base at floor level. The pot is 0.56 across and 0.6 tall, the
# crown about 0.75 across on a stem that shows for half a tile above the pot, so that the game
# camera sees it under the crown as the sprite does; 1.8 tall in all.
import math
import os
import random
import sys

import bmesh
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

M = {
    k: kit.material(k, base=c, rough=r)
    for k, (c, r) in {
        "pot": ("#f2f0ea", 0.25),
        "soil": ("#2f2b28", 1.0),
        "trunk": ("#8a5634", 0.8),
        "leaf": ("#a6d28a", 0.7),
        "leaf_light": ("#bce1a2", 0.7),
        "core": ("#96c47c", 0.8),
    }.items()
}
rng = random.Random(9)
parts = []

# -- pot: a straight-sided white cylinder with a rounded rim, soil inside ------------------------
POT_R, POT_H = 0.28, 0.6
SOIL_Z = POT_H - 0.05
prof = [
    (0.0, 0.0),
    (POT_R - 0.03, 0.0),
    (POT_R - 0.008, 0.012),
    (POT_R, 0.04),
    (POT_R, POT_H - 0.02),
    (POT_R - 0.012, POT_H),
    (POT_R - 0.035, POT_H - 0.005),
    (POT_R - 0.04, POT_H - 0.03),
    (POT_R - 0.04, SOIL_Z - 0.01),
    (0.0, SOIL_Z - 0.01),
]
pot = kit.lathe("pot", prof, mat=M["pot"], segments=32)
kit.smooth(pot, angle=50)
parts.append(pot)
soil = kit.cylinder("soil", POT_R - 0.04, 0.02, (0, 0, SOIL_Z - 0.005), M["soil"], segments=40)
parts.append(soil)

# -- trunk: slim, with a kink and a stub of a branch ----------------------------------------------
CROWN_C = Vector((0.0, 0.0, 1.45))  # high enough that the game camera (60 degrees down)
CROWN_R = Vector((0.31, 0.31, 0.27))  # sees the stem under the crown; where the rosettes sit
LEAF = 0.82  # leaf size, relative to the photo-sized first build
trunk_pts = [
    (0.0, 0.0, SOIL_Z - 0.02),
    (0.012, 0.0, SOIL_Z + 0.1),
    (-0.008, 0.005, SOIL_Z + 0.22),
    (0.006, 0.0, CROWN_C.z - 0.1),
]
parts.append(kit.tube("trunk", trunk_pts, 0.032, M["trunk"], segments=10))
parts.append(kit.tube("stub", [(0.0, 0.0, SOIL_Z + 0.2), (0.045, 0.0, SOIL_Z + 0.24)], 0.016, M["trunk"], segments=8))

# -- crown core ------------------------------------------------------------------------------------
core = kit.sphere("core", 1.0, tuple(CROWN_C), M["core"], segments=18, rings=10, scale=tuple(CROWN_R * 0.93))
parts.append(core)


# -- leaves: one bmesh for all of them ----------------------------------------------------------------
def leaf_shape(n=6):
    """A cushion leaf in its own frame: base at the origin, tip along +Y, face up +Z; unit
    length and width (scaled per leaf). Returns (verts, faces)."""
    verts = [(0.0, 0.48, 0.32), (0.0, 0.5, -0.14)]  # top and bottom centres: a cushion
    ring = []
    for i in range(n):
        a = 2 * math.pi * i / n
        x = 0.5 * math.sin(a)
        y = 0.5 - 0.5 * math.cos(a)  # from 0 (base) to 1 (tip)
        y = y**0.9  # a little fuller at the tip
        ring.append((x, y, 0.0))
    verts += ring
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces.append((0, 2 + i, 2 + j))
        faces.append((1, 2 + j, 2 + i))
    return verts, faces


LEAF_V, LEAF_F = leaf_shape()
bm = bmesh.new()
mat_of_face = []


def add_leaf(base, direction, normal, length, width, thick, light):
    """A leaf from base, pointing along direction, its face towards normal."""
    y = direction.normalized()
    z = (normal - y * normal.dot(y)).normalized()
    x = y.cross(z)
    m = Matrix((x * width, y * length, z * thick)).transposed()  # columns: x, y, z axes scaled
    vs = [bm.verts.new(base + m @ Vector(v)) for v in LEAF_V]
    for f in LEAF_F:
        bm.faces.new([vs[i] for i in f])
        mat_of_face.append(1 if light else 0)


def ellipsoid(u):
    """Point and outward normal on the crown's surface in unit direction u."""
    p = CROWN_C + Vector((u.x * CROWN_R.x, u.y * CROWN_R.y, u.z * CROWN_R.z))
    n = Vector((u.x / CROWN_R.x, u.y / CROWN_R.y, u.z / CROWN_R.z)).normalized()
    return p, n


# rosettes over the dome, on a Fibonacci spiral (not right underneath)
N_SPIRAL = 72
golden = math.pi * (3 - math.sqrt(5))
for i in range(N_SPIRAL):
    zz = 1 - 2 * (i + 0.5) / N_SPIRAL
    if zz < -0.55:
        continue
    r = math.sqrt(1 - zz * zz)
    th = golden * i
    u = Vector((r * math.cos(th), r * math.sin(th), zz))
    c, n = ellipsoid(u)
    t1 = n.cross(Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((1, 0, 0))).normalized()
    t2 = n.cross(t1)
    k = 7
    spin = rng.uniform(0, 2 * math.pi)
    for j in range(k):
        phi = spin + 2 * math.pi * j / k + rng.uniform(-0.15, 0.15)
        d = t1 * math.cos(phi) + t2 * math.sin(phi)
        lift = math.radians(rng.uniform(18, 32))
        direction = d * math.cos(lift) + n * math.sin(lift)
        add_leaf(
            c + d * 0.02 + n * 0.012,
            direction,
            n,
            rng.uniform(0.11, 0.13) * LEAF,
            rng.uniform(0.07, 0.08) * LEAF,
            0.07 * LEAF,
            rng.random() < 0.35,
        )
    for j in range(3):  # the small upright leaves in the middle
        phi = spin + 2 * math.pi * j / 3 + 0.5
        d = t1 * math.cos(phi) + t2 * math.sin(phi)
        direction = d * 0.5 + n * 0.87
        add_leaf(c + n * 0.03, direction, d * -1 + n * 0.3, 0.08 * LEAF, 0.055 * LEAF, 0.06 * LEAF, True)

# strings of leaves hanging from round the crown's lower edge, longer at the sides
for i in range(10):
    th = 2 * math.pi * i / 10 + rng.uniform(-0.2, 0.2)
    side = abs(math.cos(th)) ** 2  # the photo's longest strings hang left and right
    u = Vector((math.cos(th) * 0.86, math.sin(th) * 0.86, -0.5)).normalized()
    p, n = ellipsoid(u)
    out = Vector((math.cos(th), math.sin(th), 0.0))
    across = Vector((-math.sin(th), math.cos(th), 0.0))
    steps = 1 + int(round(3.5 * side + rng.uniform(0, 1.0)))
    for s in range(steps):
        q = p + out * (0.015 * s) + Vector((0, 0, -0.05 * s))
        for sgn in (-1, 1):
            direction = Vector((0, 0, -0.75)) + across * (0.55 * sgn) + out * 0.25
            add_leaf(
                q + across * (0.008 * sgn), direction, out, 0.08 * LEAF, 0.05 * LEAF, 0.07 * LEAF, rng.random() < 0.3
            )

leaves = kit.from_bmesh("leaves", bm)
leaves.data.materials.append(M["leaf"])
leaves.data.materials.append(M["leaf_light"])
for poly, mi in zip(leaves.data.polygons, mat_of_face):
    poly.material_index = mi
kit.smooth(leaves, angle=75)
parts.append(leaves)

tree = kit.join(parts, "potted_tree")
sunlit.export([tree], "potted_tree", OUT, BLEND)
