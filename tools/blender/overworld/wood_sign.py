"""The wooden notice board of the routes' trainer tips (General 0x01b), one tile.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/wood_sign.py

A brown frame round a pink board with two lines of dark writing, on one post whose top shows
over the frame. It leans back a little so the writing faces the camera.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

LEAN = math.radians(14)
COLOURS = {
    "frame": kit.wood("#6b4252"),
    "lit": kit.wood("#a5736b"),
    "board": kit.wood("#dcb09f"),
    "paper": "#f3dad0",
    "ink": "#5d3b4a",
}
out, blend = kit.cli(kit.OVERWORLD_OUT)
kit.reset()
wood = kit.Palette("wood_sign", COLOURS, rough=0.8)
W, Z0, Z1 = 0.43, 0.33, 0.93  # half the board's width, its bottom and top
T = 0.09  # the frame's timber
parts = []


def box(colour, lo, hi, bevel=0.0):
    parts.append(kit.box_minmax("box", lo, hi, wood[colour], bevel, 2))


box("lit", (-0.07, -0.03, 0), (0.07, 0.07, 1.0), 0.02)
box("board", (-W + 0.03, -0.09, Z0 + 0.03), (W - 0.03, -0.03, Z1 - 0.03))
for z in (Z0, Z1 - T):
    box("frame", (-W, -0.13, z), (W, -0.02, z + T), 0.018)
for x in (-W, W - T):
    box("frame", (x, -0.128, Z0 + 0.01), (x + T, -0.022, Z1 - 0.01), 0.018)
# the sprite's lighter top edge
box("lit", (-W + 0.01, -0.12, Z1 - 0.01), (W - 0.01, -0.03, Z1 + 0.02), 0.008)
box("paper", (-W + T + 0.03, -0.1, Z0 + T + 0.03), (W - T - 0.03, -0.085, Z1 - T - 0.03))
# two lines of writing, as broken as the sprite's
for z, dashes in (
    (0.685, ((-0.27, -0.2), (-0.17, -0.05), (-0.02, 0.05), (0.08, 0.14), (0.17, 0.27))),
    (0.56, ((-0.27, -0.14), (-0.11, -0.04), (-0.01, 0.12), (0.15, 0.22))),
):
    for x0, x1 in dashes:
        box("ink", (x0, -0.108, z - 0.028), (x1, -0.095, z + 0.028))

sign = kit.join(parts, "wood_sign")
sign.rotation_euler.x = -LEAN
kit.apply_transforms(sign)
kit.export([sign], "wood_sign", out, blend)
