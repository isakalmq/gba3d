"""The tall flowers of Verdanturf and Route 117: two blossoms on stems over a star of leaves.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/tall_flowers.py \
        [-- OUTDIR] [--variant tall_flowers_yellow|tall_flowers_pink] [--blend FILE]

writes both colours to godot/assets/overworld, or only --variant's. The Mauville tileset draws
them as 0x208-0x20f (a pink flower and a white one) and 0x210-0x217 (a yellow and a pale blue
one), eight metatiles each because the game sways them out of step. The sprite is a tile
square: blossoms 7 px wide in its top rows, stems to its middle, and pointed leaves spread
over the lower half. One mesh per tile, its origin at the tile's centre on the ground, and
it looks right from any side, since the view turns every clump.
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

GREENS = {"leaf": "#3f9434", "young": "#7cc258", "stem": "#4a6a1c"}
# each flower's petals and centre, the taller one first
FLOWERS = {
    "tall_flowers_yellow": (("#f2bf6a", "#fff04c"), ("#aec3ec", "#ffdf8c")),
    "tall_flowers_pink": (("#e87fb4", "#fff04c"), ("#fbfbfb", "#ffa6da")),
}
HEADS = ((-0.15, 0.09, 0.56), (0.17, -0.07, 0.47))


def build(name, out, blend):
    kit.reset()
    rng = random.Random(7)
    colours = dict(GREENS)
    for i, (petal, centre) in enumerate(FLOWERS[name]):
        colours[f"petal{i}"], colours[f"centre{i}"] = petal, centre
    palette = kit.Palette(name, colours, rough=0.55)
    parts = []

    def add(bm, colour, angle=70):
        parts.append(kit.from_bmesh(colour, bm, palette[colour]))
        kit.smooth(parts[-1], angle)

    # a skirt of long leaves down to the grass, and shorter, lighter ones standing above it
    for colour, count, length, width, pitch, bend, z in (
        ("leaf", 7, 0.47, 0.19, 46, 78, 0.04),
        ("young", 5, 0.33, 0.14, 62, 74, 0.1),
    ):
        bm = bmesh.new()
        for i in range(count):
            yaw = math.tau * (i + (0.5 if colour == "young" else 0)) / count + rng.uniform(-0.15, 0.15)
            leaf(
                bm,
                (0.03 * math.cos(yaw), 0.03 * math.sin(yaw), z),
                yaw,
                length * rng.uniform(0.93, 1.07),
                width,
                math.radians(pitch + rng.uniform(-5, 5)),
                math.radians(bend + rng.uniform(-6, 6)),
                side=rng.uniform(-0.2, 0.2),
                fold=0.34,
                stations=(0.18, 0.45, 0.75),
            )
        add(bm, colour)

    for i, (x, y, z) in enumerate(HEADS):
        points = [(0.15 * x, 0.15 * y, 0.02), (0.45 * x, 0.45 * y, 0.6 * z), (x, y, z - 0.01)]
        parts.append(kit.tube("stem", points, 0.017, palette["stem"], segments=8))
        petals, centre = bmesh.new(), bmesh.new()
        blossom(
            petals,
            centre,
            Vector((x, y, z)),
            rng.uniform(0, math.tau),
            Vector((x, y)).normalized(),
            cup=0.045,
            under=0.05,
            size=1.35,
            tilt=math.radians(12),
        )
        add(petals, f"petal{i}")
        add(centre, f"centre{i}")
    kit.export([kit.join(parts, name)], name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    names = [kit.variant(FLOWERS)[0]] if "--variant" in sys.argv else list(FLOWERS)
    for name in names:
        build(name, out, blend)
