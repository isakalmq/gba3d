# The dining chair of the sunlit rooms: chunky oak legs, two tall back posts with a broad slat
# between them and a green cushion. Built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/dining_chair_oak.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/dining_chair_oak.glb. Units are tiles. Origin: middle of the
# footprint at floor level. As desk_chair.py, it faces +Y and its back is at -Y. 0.66 wide, 0.68
# deep, the seat at 0.46, the back 0.98 high.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

W, D, SEAT, TOP = 0.66, 0.68, 0.36, 0.98
LEG = 0.1

oak_m = sunlit.wood("chair_oak", sunlit.OAK)
cushion_m = kit.material("chair_cushion", "#78cc62", rough=0.75)
parts = []


def oak(name, lo, hi, bevel=0.02):
    ob = kit.box_minmax(name, lo, hi, oak_m, bevel=bevel, segments=3)
    kit.uv_grain(ob)
    parts.append(ob)


for sx in (-1, 1):
    a, b = sorted((sx * W / 2, sx * (W / 2 - LEG)))
    oak(f"front{sx}", (a, D / 2 - LEG, 0), (b, D / 2, SEAT))
    oak(f"back{sx}", (a, -D / 2, 0), (b, -D / 2 + LEG, TOP))
oak("frame", (-W / 2 + 0.012, -D / 2 + 0.02, SEAT - 0.1), (W / 2 - 0.012, D / 2 - 0.012, SEAT))
oak("slat", (-W / 2 + LEG - 0.02, -D / 2 + 0.025, 0.56), (W / 2 - LEG + 0.02, -D / 2 + 0.075, TOP - 0.06))
seat = kit.box_minmax(
    "cushion", (-W / 2 + 0.012, -D / 2 + LEG, SEAT - 0.005), (W / 2 - 0.012, D / 2 - 0.004, SEAT + 0.1), cushion_m
)
kit.add_bevel(seat, 0.045, 5)
parts.append(seat)

sunlit.export([kit.join(parts, "dining_chair_oak")], "dining_chair_oak", OUT, BLEND, turns=True)
