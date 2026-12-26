"""The log fence of Mauville's tileset (`fence.mauville`: Mauville City, Routes 111 and 117), one
mesh per connection shape.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/log_fence.py

The sprite (0x291) is a row of short logs standing in the grass, two a tile with nothing between
them, whichever way the row runs: brown bark, lit on the left, and a pale sawn top. They are
5 px across and 11 px tall to the player's 21.
"""

import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

RADIUS, HEIGHT = 0.155, 0.56
SIDES = 12
COLOURS = {
    "bark": kit.wood("#a0665a"),
    "groove": kit.wood("#7c5450"),
    "rim": "#d99a74",
    "wood": kit.wood("#f7c79a"),
    "ring": "#e3a77f",
}

out, blend = kit.cli(kit.OVERWORLD_OUT)
kit.reset()
colours = kit.Palette("logs", COLOURS, rough=0.9)


def log(x, y, rng):
    r, h = RADIUS, HEIGHT + rng.uniform(-0.025, 0.025)
    bark = [(0, 0), (r * 1.12, 0), (r * 1.02, 0.07), (r, h - 0.035), (0, h - 0.035)]
    top = [(0, h - 0.04), (r * 0.99, h - 0.04), (r * 0.99, h - 0.012), (r * 0.9, h), (0, h)]
    parts = [
        kit.lathe("bark", bark, mat=colours["bark"], segments=SIDES),
        kit.lathe("top", top, mat=colours["rim"], segments=SIDES),
        kit.lathe(
            "wood",
            [(0, h - 0.01), (r * 0.8, h - 0.01), (r * 0.8, h + 0.004), (0, h + 0.004)],
            mat=colours["wood"],
            segments=SIDES,
        ),
    ]
    # a growth ring, and grooves down the bark
    ring, grooves = [], []
    for i in range(SIDES):
        a, b = 2 * math.pi * i / SIDES, 2 * math.pi * (i + 1) / SIDES
        inner, outer = r * 0.36, r * 0.5
        ring.append(
            [(q * math.cos(t), q * math.sin(t), h + 0.007) for q, t in ((inner, a), (outer, a), (outer, b), (inner, b))]
        )
        if i % 2:
            continue
        z0, z1 = rng.uniform(0.09, 0.2), h - rng.uniform(0.08, 0.2)
        middle, half = (a + b) / 2, 0.1
        out_r = r * 1.03
        grooves.append(
            [
                (out_r * math.cos(t), out_r * math.sin(t), z)
                for t, z in ((middle - half, z0), (middle + half, z0), (middle + half, z1), (middle - half, z1))
            ]
        )
    for colour, quads in (("ring", ring), ("groove", grooves)):
        faces = [range(i, i + 4) for i in range(0, 4 * len(quads), 4)]
        parts.append(kit.from_pydata(colour, [p for q in quads for p in q], faces, colours[colour]))
    turn = rng.uniform(0, math.pi)
    for ob in parts:
        ob.rotation_euler.z = turn
        ob.location.x, ob.location.y = x, y
    return parts


# Blender +X is east and +Y is north. WorldView3D rotates these shapes for the other directions.
# A row's logs stand half a tile apart; a turn has one in the middle and one on each arm.
PAIR = ((-0.25, 0), (0.25, 0))
ARM = 0.38
SHAPES = {
    "straight": PAIR,
    "end": PAIR,
    "single": PAIR,
    "corner": ((0, 0), (ARM, 0), (0, ARM)),
    "tee": ((0, 0), (ARM, 0), (0, ARM), (-ARM, 0)),
    "cross": ((0, 0), (ARM, 0), (0, ARM), (-ARM, 0), (0, -ARM)),
}
pieces = []
for name, places in SHAPES.items():
    rng = random.Random(len(places))
    mesh = kit.join([ob for x, y in places for ob in log(x, y, rng)], name)
    kit.apply_transforms(mesh)
    pieces.append(mesh)
kit.export(pieces, "log_fence", out, blend)
