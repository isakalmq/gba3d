"""Verdanturf's wooden flower boxes, full of red roses.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/flower_box.py \
        [-- OUTDIR] [--variant flower_box|flower_box_long] [--blend FILE]

writes both to godot/assets/overworld, or only --variant's: the box of one tile that stands in
a row by the south path (Mauville 0x2b3) and the one two tiles deep beside the west house
(0x2b4 over 0x2bc). In the sprite the front is half a tile of two reddish boards in a dark
frame, with a lighter board down each side and the roses standing just over the rim. The
origin is the middle of the footprint, on the ground.
"""

import math
import os
import random
import sys

import bmesh
from mathutils import Vector

here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.join(here, "..", "interior")]
import kit  # noqa: E402
from flowers import blossom, leaf  # noqa: E402

COLOURS = {
    "frame": kit.wood("#6d5555"),
    "board": kit.wood("#dc8e6c"),
    "rim": kit.wood("#fabd8c"),
    "soil": "#4c3a36",
    "leaf": "#3d8f34",
    "young": "#8fd460",
    "rose": "#de5f5a",
    "rose_in": "#f7a683",
    "heart": "#c83c4e",
}
BOXES = {"flower_box": 1, "flower_box_long": 2}  # tiles deep
# roses in one tile, across and back from its front edge
ROSES = ((-0.25, 0.24), (0.2, 0.17), (-0.02, 0.48), (0.26, 0.62), (-0.25, 0.8))
WIDTH, HEIGHT = 0.96, 0.44


def build(name, out, blend):
    kit.reset()
    rng = random.Random(3)
    depth = BOXES[name] - 0.04
    palette = kit.Palette("flower_box", COLOURS, rough=0.75)
    parts = []

    def box(colour, lo, hi, bevel=0.012):
        parts.append(kit.box_minmax("box", lo, hi, palette[colour], bevel, 1))

    x, y = WIDTH / 2, depth / 2
    box("frame", (-x + 0.03, -y + 0.03, 0), (x - 0.03, y - 0.03, HEIGHT - 0.1), 0)
    box("soil", (-x + 0.08, -y + 0.08, 0.1), (x - 0.08, y - 0.08, HEIGHT - 0.06), 0)
    for z0, z1 in ((0.03, 0.19), (0.215, 0.375)):  # two boards a side
        for s in (-1, 1):
            a, b = sorted((s * (y - 0.045), s * (y - 0.01)))
            box("board", (-x + 0.06, a, z0), (x - 0.06, b, z1))
            a, b = sorted((s * (x - 0.045), s * (x - 0.01)))
            box("board", (a, -y + 0.06, z0), (b, y - 0.06, z1))
    for sx in (-1, 1):  # corner posts, and the rim laid over them
        for sy in (-1, 1):
            (a, b), (c, d) = sorted((sx * x, sx * (x - 0.08))), sorted((sy * y, sy * (y - 0.08)))
            box("rim", (a, c, 0), (b, d, HEIGHT - 0.04))
        a, b = sorted((sx * (x + 0.005), sx * (x - 0.09)))
        box("rim", (a, -y - 0.005, HEIGHT - 0.055), (b, y + 0.005, HEIGHT), 0.015)
        a, b = sorted((sx * (y + 0.001), sx * (y - 0.09)))
        box("rim", (-x + 0.05, a, HEIGHT - 0.055), (x - 0.05, b, HEIGHT - 0.004), 0.015)

    leaves = {"leaf": bmesh.new(), "young": bmesh.new()}
    rose, rose_in, heart = bmesh.new(), bmesh.new(), bmesh.new()
    top = HEIGHT - 0.06
    for tile in range(BOXES[name]):
        for i, (u, v) in enumerate(ROSES):
            px, py = (u if tile % 2 == 0 else -u), -y + (tile + v) * depth / BOXES[name]
            z = top + rng.uniform(0.15, 0.2)
            spin = rng.uniform(0, math.tau)
            lean = Vector((px, py - (tile + 0.5 - BOXES[name] / 2))).normalized()
            blossom(rose, heart, Vector((px, py, z)), spin, lean, per=4, cup=0.035, under=0.05, size=0.92)
            blossom(rose_in, heart, Vector((px, py, z + 0.026)), spin + 0.6, lean, per=3, cup=0.045, size=0.56)
            for k in range(5):  # a whorl of leaves round each rose
                yaw = spin + math.tau * k / 5
                leaf(
                    leaves["young" if (k + i) % 3 == 0 else "leaf"],
                    (px, py, top - 0.01),
                    yaw,
                    0.24,
                    0.15,
                    1.1,
                    1.5,
                    side=rng.uniform(-0.3, 0.3),
                    fold=0.34,
                    stations=(0.25, 0.6),
                )
        for i in range(12):  # and low leaves over the soil between them
            leaf(
                leaves["young" if i % 2 else "leaf"],
                ((i % 4 - 1.5) * 0.2, -y + (tile + (i // 4 + 0.5) / 3) * depth / BOXES[name], top - 0.02),
                rng.uniform(0, math.tau),
                0.26,
                0.17,
                1.0,
                1.3,
                fold=0.3,
                stations=(0.25, 0.6),
            )
    for bm, colour in (*((bm, c) for c, bm in leaves.items()), (rose, "rose"), (rose_in, "rose_in"), (heart, "heart")):
        parts.append(kit.from_bmesh(colour, bm, palette[colour]))
        kit.smooth(parts[-1], 70)
    model = kit.join(parts, name)
    kit.apply_transforms(model)
    kit.export([model], name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    names = [kit.variant(BOXES)[0]] if "--variant" in sys.argv else list(BOXES)
    for name in names:
        build(name, out, blend)
