"""The low flowers of Ever Grande City's meadows: two cupped blossoms to a tile, each in a rosette of leaves.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/low_flowers.py \
        [-- OUTDIR] [--variant low_flowers_pink|low_flowers_yellow] [--blend FILE]

writes both colours to godot/assets/overworld, or only --variant's. The Ever Grande tileset draws them as
0x288-0x28f (a pink flower and an orange one) and 0x290-0x297 (a yellow and a blue one), eight
metatiles each because the game sways them out of step, and the same again as 0x298-0x2a7 with the
top of a cobblestone wall before them. Of the two plants one stands in the tile's north-east and the
other in its south-west, so a meadow is drawn in slanting rows: the view doesn't turn them.

A blossom's dark rim and pale middle in the drawing are its petals' outsides and the light inside the
cup: the outer petals are the darker colour here and the inner ones the paler.

One mesh per tile, its origin at the tile's centre on the ground.
"""

import math
import os
import random
import sys

import bmesh

here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.join(here, "..", "interior")]
import kit  # noqa: E402
from flowers import leaf  # noqa: E402

GREENS = {"leaf": "#4d9a2c", "young": "#83c562"}
# the outer and inner petals of the north-east plant and of the south-west one
FLOWERS = {
    "low_flowers_pink": (("#e2607f", "#f9a6c6"), ("#e08a12", "#f9bd3c")),
    "low_flowers_yellow": (("#cdae35", "#f3e040"), ("#6a63cc", "#9490fa")),
}
PLANTS = ((0.17, 0.13), (-0.17, -0.21))
# rings of leaves and petals: colour, how many, how far out and how high they start, length, width, pitch,
# bend, fold and stations along each
RINGS = (
    ("leaf", 7, 0.05, 0.03, 0.27, 0.19, 42, 88, 0.3, (0.3, 0.68)),
    ("young", 4, 0.03, 0.08, 0.2, 0.13, 50, 80, 0.3, (0.3, 0.7)),
    ("outer", 6, 0.015, 0.12, 0.29, 0.22, 12, -82, -0.25, (0.25, 0.55, 0.82)),
    ("inner", 4, 0.01, 0.14, 0.2, 0.17, 48, -48, -0.25, (0.35, 0.75)),
)


def build(name, out, blend):
    kit.reset()
    rng = random.Random(5)
    colours = dict(GREENS)
    for i, (outer, inner) in enumerate(FLOWERS[name]):
        colours[f"outer{i}"], colours[f"inner{i}"] = outer, inner
    palette = kit.Palette(name, colours, rough=0.6)
    parts = []
    for i, (x, y) in enumerate(PLANTS):
        for colour, count, far, z, length, width, pitch, bend, fold, stations in RINGS:
            bm = bmesh.new()
            start = rng.uniform(0, math.tau)
            for k in range(count):
                yaw = start + math.tau * k / count + rng.uniform(-0.1, 0.1)
                leaf(
                    bm,
                    (x + far * math.cos(yaw), y + far * math.sin(yaw), z),
                    yaw,
                    length * rng.uniform(0.94, 1.06),
                    width,
                    math.radians(pitch + rng.uniform(-4, 4)),
                    math.radians(bend + rng.uniform(-5, 5)),
                    fold=fold,
                    stations=stations,
                    tip=0.5,
                )
            key = colour if colour in GREENS else f"{colour}{i}"
            parts.append(kit.from_bmesh(key, bm, palette[key]))
            kit.smooth(parts[-1], 70)
    kit.export([kit.join(parts, name)], name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    names = [kit.variant(FLOWERS)[0]] if "--variant" in sys.argv else list(FLOWERS)
    for name in names:
        build(name, out, blend)
