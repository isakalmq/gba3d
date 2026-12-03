# The potted trees in the shared house layouts (LAYOUT_HOUSE1 columns 8-9 row 1 and 9 row 7,
# LAYOUT_HOUSE2 columns 0 and 10 row 6), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/potted_tree.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/potted_tree.glb. Flat colours.
#
# The sprite (16 x 30 px): a round, bushy crown of light green leaves (#a4cd6a, lit
# #c5ffac, shaded #6a8b31) on a short olive trunk (#bdb431), in a square grey pot
# (#bdbda4, rim #d5d5b4, outlined #7b7b83). Here a little topiary tree: a crown of
# overlapping leaf clusters, a slim trunk and a square, slightly tapered pot.
#
# Origin: the middle of the base at floor level. 0.8 across, 1.75 tall.
import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()
leaf = kit.material("leaves", base="#a4cd6a", rough=0.75)
leaf_lit = kit.material("leaves_lit", base="#b8e888", rough=0.75)
trunk = kit.material("trunk", base="#9c8a3a", rough=0.8)
pot = kit.material("pot", base="#bdbda4", rough=0.6)
rim = kit.material("rim", base="#d5d5b4", rough=0.5)
soil = kit.material("soil", base="#5a4a30", rough=1.0)
rng = random.Random(4)
P = 0.62
body = kit.lathe("pot", [(0, 0), (P / 2 * 0.82, 0), (P / 2, 0.52), (0, 0.52)], mat=pot, segments=4)
body.rotation_euler.z = math.pi / 4
kit.apply_transforms(body)
lip = kit.box_minmax("rim", (-P / 2 - 0.02, -P / 2 - 0.02, 0.5), (P / 2 + 0.02, P / 2 + 0.02, 0.58), rim, bevel=0.015, segments=2)
dirt = kit.box_minmax("soil", (-P / 2 + 0.04, -P / 2 + 0.04, 0.5), (P / 2 - 0.04, P / 2 - 0.04, 0.57), soil)
stem = kit.cylinder("trunk", 0.05, 0.6, (0, 0, 0.85), trunk, segments=8)
parts = [body, lip, dirt, stem]
# the crown: clusters on a sphere round (0, 0, 1.35)
for i in range(14):
    a = rng.uniform(0, 2 * math.pi)
    e = rng.uniform(-0.6, 1.0)
    r = 0.24
    c = (r * math.cos(a) * math.cos(e), r * math.sin(a) * math.cos(e), 1.35 + r * math.sin(e))
    s = rng.uniform(0.17, 0.23)
    parts.append(kit.sphere(f"leaf{i}", s, c, leaf_lit if e > 0.3 else leaf, segments=10, rings=6))
parts.append(kit.sphere("core", 0.3, (0, 0, 1.33), leaf, segments=12, rings=8))
ob = kit.join(parts, "potted_tree")
kit.export([ob], "potted_tree", OUT, BLEND)
