# The cardboard boxes in Professor Birch's lab (LittlerootTown_ProfessorBirchsLab: single
# ones at columns 0 and 9, stacks of two at columns 10 and 12, and one on each of the
# free-standing bookshelves), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/cardboard_box.py -- --variant cardboard_box_low
#
# writes godot/assets/interior/<variant>.glb (cardboard_box by default). Tested with
# Blender 4.5 LTS.
#
# The sprite: a pale yellow top (#efe77b) split by a dark seam (#736329) where the flaps
# meet, an ochre front (#ad9429) with the dark tape running down its middle, outlined in
# slate. Here: a closed carton, its top flaps meeting along the middle, a strip of brown
# tape over the seam and down the front and back, slightly rounded edges. Plain colours.
#
# cardboard_box: a tall carton (0.85 high); cardboard_box_low: a flatter one (0.42 high),
# stacked two or three high in the lab (z = 0.42 per box). Both nearly fill their tile, as
# the sprites do.
#
# Units are tiles. Origin: middle of the footprint at floor level, the front towards -Y.
# 0.92 wide, 0.84 deep.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

NAME, V = kit.variant({
    "cardboard_box": dict(h=0.85),
    "cardboard_box_low": dict(h=0.42),
})
OUT, BLEND = kit.cli()
kit.reset()

W, D, H = 0.92, 0.84, V["h"]
TAPE_W = 0.1
TAPE_DOWN = min(0.2, H * 0.4)       # how far the tape runs down the front and back

PAL = kit.Palette(NAME, {"side": "#b39a32", "top": "#e9dc78", "seam": "#6e5f2a", "tape": "#8a7430"}, rough=0.8)
side_m, top_m, seam_m, tape_m = (PAL[k] for k in ("side", "top", "seam", "tape"))

parts = []
body = kit.box_minmax("body", (-W / 2, -D / 2, 0), (W / 2, D / 2, H - 0.012), side_m, bevel=0.012, segments=2)
parts.append(body)
# the two top flaps, a hair apart along the middle, the seam showing dark between them
for sx in (-1, 1):
    x0, x1 = sorted((sx * 0.004, sx * (W / 2 - 0.004)))
    parts.append(kit.box_minmax(f"flap{sx}", (x0, -D / 2 + 0.004, H - 0.014), (x1, D / 2 - 0.004, H - 0.002), top_m,
                                bevel=0.004, segments=1))
parts.append(kit.box_minmax("seam", (-0.006, -D / 2 + 0.006, H - 0.016), (0.006, D / 2 - 0.006, H - 0.006), seam_m))
# the tape over the seam and down the front and back, with a slit of seam showing on the front
parts.append(kit.box_minmax("tape_top", (-TAPE_W / 2, -D / 2 - 0.002, H - 0.002), (TAPE_W / 2, D / 2 + 0.002, H + 0.001),
                            tape_m))
for sy in (-1, 1):
    y0, y1 = sorted((sy * (D / 2 - 0.001), sy * (D / 2 + 0.002)))
    parts.append(kit.box_minmax(f"tape{sy}", (-TAPE_W / 2, y0, H - TAPE_DOWN), (TAPE_W / 2, y1, H + 0.001), tape_m))
    y0, y1 = sorted((sy * (D / 2 - 0.001), sy * (D / 2 + 0.001)))
    parts.append(kit.box_minmax(f"slit{sy}", (-0.005, y0, 0.03), (0.005, y1, H - TAPE_DOWN), seam_m))

box = kit.join(parts, NAME)
kit.export([box], NAME, OUT, BLEND)
