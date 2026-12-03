# The escalator up to the Pokémon Center's first floor (LAYOUT_POKEMON_CENTER_1F, columns
# 0-1, rows 5-7, coming out of the west wall), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/escalator.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/escalator.glb. Flat colours.
#
# Read off the sprite (34 x 36 px): two balustrades of pale green panels (#c5decd, the edge
# #8bb4ac) with a red handrail (#bd5220) along the top and a white cap at the foot, and
# between them dark slate steps (#52526a) with grey nosings (#9494a4), rising to the west
# into the wall. Here: the steps rise from a landing plate at the east end (X +0.95) to 1.1
# at the wall (X -0.95) and run on into it; each balustrade is a solid slab with the
# handrail on top, level with the landing for its first 0.4 and then rising with the steps.
#
# Origin: the middle of the footprint at floor level; X [-0.95, 0.95] (east is +X), Y
# [-1.1, 1.1].
import math
import os
import sys

import bmesh

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()
M = {k: kit.material(k, base=c, rough=r) for k, (c, r) in {
    "panel": ("#c5decd", 0.15), "edge": ("#8bb4ac", 0.3), "rail": ("#c85a28", 0.35),
    "cap": ("#f4f4f0", 0.3), "step": ("#52526a", 0.5), "nosing": ("#9494a4", 0.35),
    "plate": ("#a8a8b4", 0.3),
}.items()}

XE, XW = 0.95, -1.2            # east end (the foot) and how far west it runs (into the wall)
FLAT = 0.4                     # the landing at the foot before the rise
TOP = 1.2                      # height at XW
HW = 0.7                       # half the steps' width
BW = 0.18                      # balustrade thickness
BH = 0.75                      # balustrade height above the steps


def rise(x):
    """The steps' surface height at x."""
    x0 = XE - FLAT
    return 0.0 if x >= x0 else (x0 - x) / (x0 - XW) * TOP


parts = [kit.box_minmax("plate", (XE - FLAT, -HW, 0), (XE, HW, 0.03), M["plate"])]
# steps: each a box from the floor to its tread, a grey nosing at its front (east) edge
n = 9
x0 = XE - FLAT
for i in range(n):
    a = x0 - (x0 - XW) * i / n
    b = x0 - (x0 - XW) * (i + 1) / n
    h = rise(b)
    parts.append(kit.box_minmax(f"step{i}", (b, -HW, 0), (a, HW, h), M["step"]))
    parts.append(kit.box_minmax(f"nose{i}", (a - 0.06, -HW, h - 0.005), (a, HW, h + 0.01), M["nosing"]))
# the balustrades: a side profile (flat at the foot, then rising) extruded across BW
for side, y in (("n", HW + BW / 2), ("s", -HW - BW / 2)):
    prof = [(XE, 0), (XE, BH), (x0, BH), (XW, TOP + BH), (XW, 0)]
    bm = bmesh.new()
    vs0 = [bm.verts.new((x, y - BW / 2, z)) for x, z in prof]
    vs1 = [bm.verts.new((x, y + BW / 2, z)) for x, z in prof]
    k = len(prof)
    bm.faces.new(vs0)
    bm.faces.new(list(reversed(vs1)))
    for i in range(k):
        j = (i + 1) % k
        bm.faces.new((vs0[i], vs1[i], vs1[j], vs0[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = kit.from_bmesh(f"balustrade_{side}", bm, M["panel"])
    kit.set_material(ob, M["edge"], kit.faces_where(ob, lambda c, nn: abs(nn.y) < 0.5))
    parts.append(ob)
    # the handrail along the top and the white cap where it turns down at the foot
    pts = [(XE - 0.05, y, BH + 0.02), (x0, y, BH + 0.02), (XW, y, TOP + BH + 0.02)]
    parts.append(kit.tube(f"rail_{side}", pts, 0.06, M["rail"], segments=8))
    parts.append(kit.sphere(f"cap_{side}", 0.075, (XE - 0.05, y, BH + 0.02), M["cap"], segments=10, rings=6))
ob = kit.join(parts, "escalator")
kit.export([ob], "escalator", OUT, BLEND)
