"""Mossdeep's trees, clipped in tiers, and the white rock beside the path to the Space Center.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/mossdeep_nature.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all three to godot/assets/overworld, or only --variant's:

  mossdeep_tree      two tiles by two (0x31a 0x31b over 0x322 0x323, and the same over sand, a cliff's
                     edge and shallow water, also on Route 127): a dome of plump round lobes in four
                     tiers, each hanging over the next, on a short trunk with its roots spread
  mossdeep_tree_big  three by three (0x302-0x304 over 0x30a-0x30c over 0x312-0x314): the same in six
  white_rock         one boulder (0x300), worn flatter in a few places

In a wood the small trees stand two tiles apart in rows a tile apart, so that mesh is kept small.
The leaves are one colour with a dark lower lip, which draws the scallops; the paler tops in the
drawing are light.

Units are tiles, the front faces -Y, and the origin is the trunk's (or the rock's) foot.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import bmesh  # noqa: E402
import kit  # noqa: E402
from mathutils import Vector  # noqa: E402

COLOURS = {
    "leaf": "#86d060",
    "rim": "#3a8a3a",
    "under": "#2f6f30",
    "bark": "#6f6258",
    "root": "#a5665c",
}
STONE = ("#e4e2d4", "#9b9b8a")  # its sunlit top and its sides
# the tiers from the bottom up: radius, height of the edge, how tall, lobes and their turn, and how
# far in the tier above covers it. Together they round off into a dome.
TIERS = (
    (0.93, 0.92, 0.42, 10, 0.0, 0.70),
    (0.80, 1.24, 0.42, 10, 0.5, 0.66),
    (0.58, 1.55, 0.38, 8, 0.0, 0.45),
    (0.32, 1.84, 0.26, 5, 0.5),
)
BIG_TIERS = (
    (1.20, 0.94, 0.50, 11, 0.0, 0.75),
    (1.36, 1.28, 0.54, 13, 0.0, 0.75),
    (1.22, 1.70, 0.54, 12, 0.5, 0.70),
    (0.95, 2.12, 0.50, 10, 0.0, 0.60),
    (0.62, 2.50, 0.42, 7, 0.5),
    (0.24, 2.88, 0.14, 5, 0.0),
)
WHITE_ROCK = (
    ((-0.20, -0.15, 1.0), 0.78),  # the broad top, tipped to the front left
    ((0.50, -0.70, 0.90), 0.84),  # the face to the sun
    ((-0.70, -0.65, 0.75), 0.88),
    ((0.95, 0.20, 0.60), 0.88),
    ((-0.85, -0.70, 0.05), 0.98),  # the left front corner, turned from the sun
    ((0.75, -0.90, -0.05), 1.0),
    ((-1.0, 0.45, 0.45), 0.88),
    ((0.30, 1.0, 0.55), 0.86),
    ((0.90, 0.80, 0.0), 1.02),
)


class Plant:
    def __init__(self, name):
        kit.reset()
        self.name = name
        self.palette = kit.Palette("mossdeep_tree", COLOURS, rough=0.8)
        self.parts = []

    def add(self, bm, colour_of, angle):
        """`bm` smooth where its faces meet at less than `angle`, each face in colour_of(face)."""
        bm.faces.index_update()
        colours = [colour_of(f) for f in bm.faces]
        ob = kit.from_bmesh("part", bm)
        self.palette.paint(ob, "leaf")
        uv = ob.data.uv_layers.active.data
        for face, colour in zip(ob.data.polygons, colours, strict=True):
            for k in face.loop_indices:
                uv[k].uv = ((self.palette.keys.index(colour) + 0.5) / len(self.palette.keys), 0.5)
        kit.smooth(ob, angle)
        self.parts.append(ob)


def tier(plant, radius, edge, tall, lobes, turn, inner=0.0, under=False):
    """A ring of plump round lobes that hang over what is below: up from under their edge, round
    their bellies and in towards the trunk, as far as `inner` of the radius (0 closes the top). Only the lowest needs its underside (`under`)."""
    per = 5  # points along a lobe
    n = lobes * per
    # (how far out, how high, how deep the notches between the lobes cut there)
    rings = [(0.80, -0.10, 0.4)] if under else []
    rings += [(0.97, 0.0, 1.0), (1.0, 0.34, 1.0), (0.89, 0.68, 0.9)]
    if inner < 0.7:
        rings.append((0.68, 0.88, 0.5))
    rings.append((max(inner, 0.3), 1.0, 0.15))
    bm = bmesh.new()
    loops = []
    for out, up, cut in rings:
        loop = []
        for i in range(n):
            across = (i % per) / per * 2 - 1  # -1 in the notch between two lobes, 0 in the middle
            dent = cut * (1 - math.sqrt(1 - across * across))
            r = radius * out * (1 - 0.15 * dent)
            z = edge + tall * up - 0.3 * tall * dent * up
            t = math.tau * (i / n + turn / lobes)
            loop.append(bm.verts.new((r * math.cos(t), r * math.sin(t), z)))
        loops.append(loop)
    colours = {}
    for k, (a, b) in enumerate(zip(loops, loops[1:])):
        for i in range(n):
            j = (i + 1) % n
            colours[bm.faces.new((a[i], a[j], b[j], b[i]))] = "rim" if k <= under else "leaf"
    if not inner:
        top = bm.verts.new((0, 0, edge + tall * 1.03))
        for i in range(n):
            bm.faces.new((loops[-1][i], loops[-1][(i + 1) % n], top))
    plant.add(bm, lambda f: colours.get(f, "leaf"), 75)


def cone(plant, colour, rings, sides):
    """Straight sides through (radius, height) rings, from the top down."""
    bm = bmesh.new()
    loops = [
        [
            bm.verts.new((r * math.cos(math.tau * i / sides), r * math.sin(math.tau * i / sides), z))
            for i in range(sides)
        ]
        for r, z in rings
    ]
    for a, b in zip(loops, loops[1:]):
        for i in range(sides):
            j = (i + 1) % sides
            bm.faces.new((b[i], b[j], a[j], a[i]))
    plant.add(bm, lambda f: colour, 60)


def roots(plant, count, reach, tall, red=()):
    """Roots spread on the ground round the trunk, each a ridge that runs out to a point."""
    for i in range(count):
        t = math.tau * (i + 0.25) / count + 0.18 * math.sin(2.7 * i)
        d, side = Vector((math.cos(t), math.sin(t), 0)), Vector((-math.sin(t), math.cos(t), 0))
        long = reach * (1 + 0.14 * math.cos(3.1 * i))
        bm = bmesh.new()
        a, b = (bm.verts.new(d * reach * 0.3 + side * s * reach * 0.24 + Vector((0, 0, -0.03))) for s in (-1, 1))
        top = bm.verts.new(d * reach * 0.3 + Vector((0, 0, tall)))
        knee = bm.verts.new(d * reach * 0.68 + Vector((0, 0, tall * 0.42)))
        tip = bm.verts.new(d * long + Vector((0, 0, -0.03)))
        for face in ((a, knee, top), (a, tip, knee), (knee, b, top), (knee, tip, b)):
            bm.faces.new(face)
        plant.add(bm, lambda f, i=i: "root" if i in red else "bark", 20)


def small():
    plant = Plant("mossdeep_tree")
    for spec in TIERS:
        tier(plant, *spec, under=spec == TIERS[0])
    cone(plant, "under", ((0.80, 0.93), (0.55, 0.70), (0.24, 0.52)), 12)
    cone(plant, "bark", ((0.23, 0.6), (0.20, 0.36), (0.28, 0.13), (0.36, -0.04)), 8)
    roots(plant, 7, 0.56, 0.26)
    return plant


def big():
    plant = Plant("mossdeep_tree_big")
    for spec in BIG_TIERS:
        tier(plant, *spec, under=spec == BIG_TIERS[0])
    cone(plant, "under", ((1.02, 0.98), (0.62, 0.72), (0.32, 0.52)), 18)
    cone(plant, "bark", ((0.33, 0.6), (0.28, 0.40), (0.39, 0.14), (0.48, -0.04)), 12)
    roots(plant, 9, 0.80, 0.32, red=(0, 3, 5, 8))
    return plant


def tree(plant):
    model = kit.join(plant.parts, plant.name)
    kit.apply_transforms(model)
    return model


def white_rock():
    kit.reset()
    lumps = (((0.0, 0.0), (0.50, 0.47, 0.60), WHITE_ROCK, 0.0),)
    model = kit.rock(lumps, kit.stone("white_rock", *STONE))
    model.name = model.data.name = "white_rock"
    return model


MODELS = {
    "mossdeep_tree": lambda: tree(small()),
    "mossdeep_tree_big": lambda: tree(big()),
    "white_rock": white_rock,
}

if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    names = [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS)
    for name in names:
        kit.export([MODELS[name]()], name, out, blend)
