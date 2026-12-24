# The chests of drawers in the shared house layouts, built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/chest_of_drawers.py -- --variant chest_of_drawers_low
#
#   chest_of_drawers      LAYOUT_HOUSE1 columns 2-3, row 1: 1.35 wide and as tall as the display
#                         cabinet beside it (1.62), three small drawers over two rows of two, on
#                         short feet
#   chest_of_drawers_low  the kitchen chest in LAYOUT_HOUSE2 column 7, row 1: two drawers with
#                         grey fronts, between the counter and the cabinet in height
#
# writes godot/assets/interior/<variant>.glb (chest_of_drawers by default).
#
# The sprites: an olive-gold body (#bdac52, shaded #ac8b39) with a pale yellow top (#d5cd62),
# the drawer fronts outlined in slate (#414a6a) with a small dark slot of a handle each; the
# tall chest's fronts olive, the kitchen chest's grey (#b4b4a4). Here a chest in the desk's
# maple grain (desk_wood.jpg, already generated) tinted olive, with a painted top.
#
# Origin: the middle of the base at floor level, its back to the wall.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

NAME, V = kit.variant(
    {
        # drawers per row, from the bottom up
        "chest_of_drawers": dict(size=(1.35, 0.5, 1.62), rows=(2, 2, 3), fronts=None),
        "chest_of_drawers_low": dict(size=(0.92, 0.5, 1.2), rows=(1, 1), fronts="#b4b4a8"),
    }
)
OUT, BLEND = kit.cli()
kit.reset()
wood = kit.material("wood", tex="desk_wood.jpg", tint=kit.matched_tint("desk_wood.jpg", (189, 172, 82)), rough=0.5)
front = (
    kit.material("front", base=V["fronts"], rough=0.4)
    if V["fronts"]
    else kit.material("front", tex="desk_wood.jpg", tint=kit.matched_tint("desk_wood.jpg", (200, 182, 92)), rough=0.45)
)
top = kit.material("top", base="#d5cd62", rough=0.4)
slate = kit.material("slate", base="#414a6a", rough=0.5)
W, D, H = V["size"]
B = kit.box_minmax
parts = [
    B("body", (-W / 2, -D / 2, 0.08), (W / 2, D / 2, H - 0.05), wood, bevel=0.015, segments=2),
    B("top", (-W / 2 - 0.02, -D / 2 - 0.02, H - 0.05), (W / 2 + 0.02, D / 2, H), top, bevel=0.015, segments=2),
]
for sx in (-1, 1):
    parts.append(
        B(
            f"foot{sx}",
            (sx * (W / 2 - 0.05) - 0.04, -D / 2 + 0.02, 0),
            (sx * (W / 2 - 0.05) + 0.04, -D / 2 + 0.1, 0.08),
            slate,
        )
    )
    parts.append(
        B(
            f"footb{sx}",
            (sx * (W / 2 - 0.05) - 0.04, D / 2 - 0.1, 0),
            (sx * (W / 2 - 0.05) + 0.04, D / 2 - 0.02, 0.08),
            slate,
        )
    )
rh = (H - 0.2) / len(V["rows"])
for r, n_cols in enumerate(V["rows"]):
    cw = (W - 0.08) / n_cols
    for c in range(n_cols):
        x0 = -W / 2 + 0.04 + c * cw
        z0 = 0.12 + r * rh
        parts.append(
            B(
                f"drawer{r}{c}",
                (x0 + 0.02, -D / 2 - 0.03, z0 + 0.02),
                (x0 + cw - 0.02, -D / 2 + 0.01, z0 + rh - 0.03),
                front,
                bevel=0.01,
                segments=1,
            )
        )
        cx = x0 + cw / 2
        hw = min(0.08, cw * 0.22)
        parts.append(
            B(
                f"handle{r}{c}",
                (cx - hw, -D / 2 - 0.045, z0 + rh / 2 - 0.02),
                (cx + hw, -D / 2 - 0.02, z0 + rh / 2 + 0.02),
                slate,
            )
        )
for ob in parts:
    if ob.data.uv_layers:
        continue
    kit.uv_box(ob, scale=1.5)
ob = kit.join(parts, NAME)
sunlit.export([ob], NAME, OUT, BLEND)
