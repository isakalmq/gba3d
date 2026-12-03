# The olive wooden chests of drawers in the shared house layouts (LAYOUT_HOUSE1 column 2,
# row 1: tall, three rows of two drawers; LAYOUT_HOUSE2 column 7, row 1: low, two drawers),
# built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/chest_of_drawers.py -- --variant chest_of_drawers_low
#
# writes godot/assets/interior/<variant>.glb (chest_of_drawers by default).
#
# The sprite (14 x 28 px tall, 14 x 22 low): an olive-gold body (#bdac52, shaded #ac8b39)
# with a pale yellow top (#d5cd62), the drawer fronts outlined in slate (#414a6a) with a
# small dark slot of a handle each, on short feet. Here a chest in the desk's maple grain
# (desk_wood.jpg, already generated) tinted olive, with a painted top.
#
# Origin: the middle of the base at floor level, its back to the wall.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

NAME, V = kit.variant({
    "chest_of_drawers": dict(size=(0.92, 0.5, 1.45), rows=3, cols=2),
    "chest_of_drawers_low": dict(size=(0.92, 0.5, 1.0), rows=2, cols=1),
})
OUT, BLEND = kit.cli()
kit.reset()
wood = kit.material("wood", tex="desk_wood.jpg", tint=kit.matched_tint("desk_wood.jpg", (189, 172, 82)), rough=0.5)
front = kit.material("front", tex="desk_wood.jpg", tint=kit.matched_tint("desk_wood.jpg", (200, 182, 92)), rough=0.45)
top = kit.material("top", base="#d5cd62", rough=0.4)
slate = kit.material("slate", base="#414a6a", rough=0.5)
W, D, H = V["size"]
B = kit.box_minmax
parts = [B("body", (-W / 2, -D / 2, 0.08), (W / 2, D / 2, H - 0.05), wood, bevel=0.015, segments=2),
         B("top", (-W / 2 - 0.02, -D / 2 - 0.02, H - 0.05), (W / 2 + 0.02, D / 2, H), top, bevel=0.015, segments=2)]
for sx in (-1, 1):
    parts.append(B(f"foot{sx}", (sx * (W / 2 - 0.05) - 0.04, -D / 2 + 0.02, 0), (sx * (W / 2 - 0.05) + 0.04, -D / 2 + 0.1, 0.08), slate))
    parts.append(B(f"footb{sx}", (sx * (W / 2 - 0.05) - 0.04, D / 2 - 0.1, 0), (sx * (W / 2 - 0.05) + 0.04, D / 2 - 0.02, 0.08), slate))
rh = (H - 0.2) / V["rows"]
cw = (W - 0.08) / V["cols"]
for r in range(V["rows"]):
    for c in range(V["cols"]):
        x0 = -W / 2 + 0.04 + c * cw
        z0 = 0.12 + r * rh
        parts.append(B(f"drawer{r}{c}", (x0 + 0.02, -D / 2 - 0.03, z0 + 0.02), (x0 + cw - 0.02, -D / 2 + 0.01, z0 + rh - 0.03), front, bevel=0.01, segments=1))
        cx = x0 + cw / 2
        parts.append(B(f"handle{r}{c}", (cx - 0.08, -D / 2 - 0.045, z0 + rh / 2 - 0.02), (cx + 0.08, -D / 2 - 0.02, z0 + rh / 2 + 0.02), slate))
for ob in parts:
    if ob.data.uv_layers:
        continue
    kit.uv_box(ob, scale=1.5)
ob = kit.join(parts, NAME)
kit.export([ob], NAME, OUT, BLEND)
