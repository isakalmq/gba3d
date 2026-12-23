"""Mossdeep's trees, clipped in tiers, and the white rock beside the path to the Space Center.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/mossdeep_nature.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all three to godot/assets/overworld, or only --variant's:

  mossdeep_tree      two tiles by two (0x31a 0x31b over 0x322 0x323, and the same over sand, a cliff's
                     edge and shallow water, also on Route 127): three scalloped tiers, each lying
                     over the next, on a short trunk with its roots spread like a star
  mossdeep_tree_big  three by three (0x302-0x304 over 0x30a-0x30c over 0x312-0x314): a dome of round
                     clumps in rows, under a cap with a scalloped edge
  white_rock         one boulder (0x300) in a few large faces

In a wood the small trees stand two tiles apart in rows a tile apart, so that mesh is kept small.
The leaves are one colour with a dark lower edge; the paler tops in the drawing are light.

Units are tiles, the front faces -Y, and the origin is the trunk's (or the rock's) foot.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import bmesh  # noqa: E402
import kit  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

COLOURS = {
    "leaf": "#88d262",
    "rim": "#3f8c3a",
    "under": "#347a32",
    "bark": "#7a6666",
    "root": "#a5665c",
}
STONE = "#ecece2"
# the tiers from the bottom up: radius, height of the edge and of the middle, scallops and their turn
TIERS = ((0.95, 1.08, 1.52, 9, 0.0), (0.69, 1.50, 1.90, 8, 0.5), (0.38, 1.89, 2.18, 6, 0.0))
CAP = (0.62, 2.42, 2.92, 6, 0.0)
# the big tree's clumps, a row at a time from the bottom: how far out, how high, how many, how big
CLUMPS = ((1.02, 1.28, 10, 0.42), (1.06, 1.68, 11, 0.42), (0.86, 2.08, 9, 0.42), (0.56, 2.38, 7, 0.38))
WHITE_ROCK = (
    ((-0.30, -0.18, 1.0), 0.80),  # the broad top, tipped to the front left
    ((0.55, -0.55, 0.85), 0.86),  # the face to the sun
    ((0.90, 0.35, 0.45), 0.90),
    ((-0.80, -0.75, 0.30), 0.98),  # the left front corner, turned from the sun
    ((0.75, -1.0, -0.10), 1.06),
    ((-1.0, 0.45, 0.35), 0.92),
    ((0.30, 1.0, 0.50), 0.90),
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


def tier(plant, radius, edge, middle, scallops, turn, closed=False):
    """A round of leaves whose edge hangs in scallops: up from under the edge, over it and in to
    the middle. `closed` gives it an underside."""
    per = 4  # points along a scallop
    n = scallops * per
    # (how far out, how high from the edge to the middle, how deep the scallops cut there)
    rings = ((0.80, -0.16, 0.5), (0.97, -0.06, 1.0), (1.0, 0.30, 1.0), (0.87, 0.60, 0.8), (0.56, 0.87, 0.45))
    bm = bmesh.new()
    loops = []
    for out, up, cut in rings:
        loop = []
        for i in range(n):
            across = (i % per) / per * 2 - 1  # -1 at the notch between two scallops, 0 in the middle
            bulge = math.sqrt(1 - across * across)
            r = radius * out * (1 - 0.2 * cut * (1 - bulge))
            z = edge + (middle - edge) * (up - 0.16 * cut * (1 - bulge))
            t = math.tau * (i / n + turn / scallops)
            loop.append(bm.verts.new((r * math.cos(t), r * math.sin(t), z)))
        loops.append(loop)
    top = bm.verts.new((0, 0, middle))
    dark = set()
    for k, (a, b) in enumerate(zip(loops, loops[1:])):
        for i in range(n):
            j = (i + 1) % n
            face = bm.faces.new((a[i], a[j], b[j], b[i]))
            if k < 2:
                dark.add(face)
    for i in range(n):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % n], top))
    if closed:
        foot = bm.verts.new((0, 0, edge - 0.1))
        for i in range(n):
            dark.add(bm.faces.new((loops[0][(i + 1) % n], loops[0][i], foot)))
    plant.add(bm, lambda f: "rim" if f in dark else "leaf", 70)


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
        tier(plant, *spec)
    cone(plant, "under", ((0.78, 1.03), (0.52, 0.80), (0.24, 0.58)), 16)
    cone(plant, "bark", ((0.22, 0.66), (0.19, 0.40), (0.27, 0.13), (0.34, -0.04)), 10)
    roots(plant, 7, 0.62, 0.3)
    return plant


def big():
    plant = Plant("mossdeep_tree_big")
    for out, high, count, size in CLUMPS:
        for i in range(count):
            t = math.tau * (i + 0.5 * (CLUMPS.index((out, high, count, size)) % 2)) / count
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=7, radius=size)
            lean = Matrix.Rotation(t, 4, "Z") @ Matrix.Rotation(0.5, 4, "Y") @ Matrix.Diagonal((0.92, 1.0, 0.8, 1))
            bmesh.ops.transform(bm, matrix=lean, verts=bm.verts)
            bm.normal_update()
            # what faces the trunk is never seen
            inside = Vector((-math.cos(t), -math.sin(t), -0.5)).normalized()
            hidden = [f for f in bm.faces if f.normal.dot(inside) > 0.55]
            bmesh.ops.delete(bm, geom=hidden, context="FACES")
            bmesh.ops.translate(bm, vec=(out * math.cos(t), out * math.sin(t), high), verts=bm.verts)
            plant.add(bm, lambda f: "rim" if f.normal.z < 0.05 else "leaf", 180)
    tier(plant, *CAP)
    # the dark between the clumps, and the trunk
    cone(plant, "under", ((0.3, 2.75), (0.85, 2.25), (1.12, 1.65), (1.05, 1.15), (0.62, 0.86), (0.33, 0.60)), 18)
    cone(plant, "bark", ((0.33, 0.68), (0.28, 0.44), (0.39, 0.14), (0.48, -0.04)), 12)
    roots(plant, 9, 0.86, 0.36, red=(0, 3, 5, 8))
    return plant


def tree(plant):
    model = kit.join(plant.parts, plant.name)
    kit.apply_transforms(model)
    return model


def white_rock():
    kit.reset()
    lumps = (((0.0, 0.0), (0.46, 0.44, 0.66), WHITE_ROCK, 0.0),)
    model = kit.rock(lumps, kit.material("white_stone", base=STONE, rough=0.8))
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
