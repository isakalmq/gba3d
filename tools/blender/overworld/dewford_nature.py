"""Dewford's slim tree, and the brown boulder that stands on beaches and in the desert.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/dewford_nature.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes both to godot/assets/overworld, or only --variant's:

  dewford_tree  one tile wide and two tall (0x239 over 0x23a, and the same crown over sea, rock and
                other trees), in Dewford and on Routes 105 to 107: a column of drooping leaves in
                three whorls, each a star seen from above, on a thin trunk with its roots spread
  brown_rock    one boulder (General 0x0e2), worn flatter in a few places: pale on top, dark brown below

In a wood the trees stand a tile apart both ways and close together, so the mesh is kept small. The
pale middle and tips of each whorl in the drawing are light on leaves that arch up and droop; the
gaps between them show dark.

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
    "top": "#8ccf5c",
    "leaf": "#6cb04a",
    "low": "#569540",
    "rim": "#2f6f2c",
    "under": "#33601f",
    "bark": "#9c8670",
    "root": "#c07c70",
}
ROCK = ("#deaa98", "#865a64")  # its sunlit top and its sides
# the whorls from the bottom up: their colour, how far the leaves reach, the height they grow from, how far their
# tips hang below that, how many, and their turn in steps
WHORLS = (
    ("low", 0.50, 1.24, 0.46, 9, 0.0),
    ("leaf", 0.55, 1.80, 0.48, 9, 0.5),
    ("top", 0.43, 2.26, 0.38, 7, 0.25),
)
BOULDER = (
    ((-0.25, -0.25, 1.0), 0.80),  # the broad top, tipped to the front left
    ((-0.75, -0.55, 0.70), 0.86),
    ((0.45, -0.80, 0.70), 0.86),  # the face to the sun
    ((0.90, 0.10, 0.65), 0.88),
    ((-0.80, -0.75, -0.05), 1.02),
    ((0.80, -0.80, -0.10), 1.0),
    ((-0.95, 0.50, 0.35), 0.92),
    ((0.10, 1.0, 0.65), 0.86),
    ((0.85, 0.85, 0.05), 1.0),
)


class Plant:
    """The parts of the tree as they are made, each face in a colour of one palette."""

    def __init__(self):
        kit.reset()
        self.palette = kit.Palette("dewford_tree", COLOURS, rough=0.8)
        self.parts = []

    def add(self, bm, colours, angle):
        """`bm` smooth where its faces meet at less than `angle`, its faces in `colours` in order."""
        bm.faces.index_update()
        ob = kit.from_bmesh("part", bm)
        self.palette.paint(ob, "leaf")
        uv = ob.data.uv_layers.active.data
        for face in ob.data.polygons:
            for k in face.loop_indices:
                uv[k].uv = ((self.palette.keys.index(colours[face.index]) + 0.5) / len(self.palette.keys), 0.5)
        kit.smooth(ob, angle)
        self.parts.append(ob)


def whorl(plant, colour, reach, height, drop, count, turn, last):
    """A ring of leaves that arch out from the trunk and hang down to a point, over a dark skirt."""
    bm = bmesh.new()
    colours = []

    def face(shade, *verts):
        bm.faces.new(verts)
        colours.append(shade)

    wide = 0.90 * math.pi * reach / count  # half a leaf's width where it is widest
    # along a leaf: how far out, how far down, how wide, and how far its edges hang below its ridge
    spine = ((0.10, 0.0, 0.40, 0.02), (0.55, 0.05, 0.60, 0.08), (0.88, 0.42, 0.80, 0.10), (1.0, 1.0, 0.0, 0.0))
    for i in range(count):
        t = math.tau * (i + turn) / count
        d, side = Vector((math.cos(t), math.sin(t), 0)), Vector((-math.sin(t), math.cos(t), 0))
        rows = []
        for out, down, w, hang in spine:
            middle = d * reach * out + Vector((0, 0, height - drop * down))
            if not w:
                rows.append((bm.verts.new(middle),))
                continue
            edge = [middle + side * s * wide * w * (0.4 if out < 0.2 else 1) - Vector((0, 0, hang)) for s in (-1, 1)]
            rows.append((bm.verts.new(edge[0]), bm.verts.new(middle), bm.verts.new(edge[1])))
        for a, b in zip(rows, rows[1:]):
            if len(b) == 3:
                face(colour, a[0], b[0], b[1], a[1])
                face(colour, a[1], b[1], b[2], a[2])
            else:
                face(colour, a[0], b[0], a[1])
                face(colour, a[1], b[0], a[2])
        # the dark lip along the leaf's edge, turned under
        for s in (0, 2):
            a, b, tip = rows[1][s], rows[2][s], rows[3][0]
            low = [bm.verts.new(v.co - d * reach * 0.05 - Vector((0, 0, 0.07))) for v in (a, b)]
            low.append(bm.verts.new(tip.co - d * reach * 0.06 - Vector((0, 0, 0.07))))
            for (u, v), (x, y) in (((a, b), low[:2]), ((b, tip), low[1:])):
                face("rim", *((u, x, y, v) if s == 0 else (v, y, x, u)))
    if last:
        rim = [bm.verts.new((0.07 * math.cos(t), 0.07 * math.sin(t), height)) for t in turns(count, turn)]
        bud = bm.verts.new((0, 0, height + 0.09))
        for i in range(count):
            face(colour, rim[i], rim[(i + 1) % count], bud)
    plant.add(bm, colours, 24)
    # the skirt fills the gaps between the leaves
    rings = ((0.12, 0.05), (0.62, 0.30), (0.80, 0.80), (0.30, 1.0))
    cone(plant, "under", [(reach * out, height - drop * down - 0.05) for out, down in rings], count + 1)


def turns(count, turn=0.0):
    return [math.tau * (i + turn) / count for i in range(count)]


def cone(plant, colour, rings, sides):
    """Straight sides through (radius, height) rings, from the top down."""
    bm = bmesh.new()
    loops = [[bm.verts.new((r * math.cos(t), r * math.sin(t), z)) for t in turns(sides)] for r, z in rings]
    for a, b in zip(loops, loops[1:]):
        for i in range(sides):
            j = (i + 1) % sides
            bm.faces.new((b[i], b[j], a[j], a[i]))
    plant.add(bm, [colour] * len(bm.faces), 60)


def roots(plant, count, reach, tall):
    """Roots spread on the ground round the trunk, each a ridge that runs out to a point."""
    for i in range(count):
        t = math.tau * (i + 0.25) / count
        d, side = Vector((math.cos(t), math.sin(t), 0)), Vector((-math.sin(t), math.cos(t), 0))
        bm = bmesh.new()
        a, b = (bm.verts.new(d * 0.08 + side * s * 0.075 + Vector((0, 0, -0.03))) for s in (-1, 1))
        top = bm.verts.new(d * 0.09 + Vector((0, 0, tall)))
        tip = bm.verts.new(d * reach * (1 + 0.15 * math.cos(3.1 * i)) + Vector((0, 0, -0.03)))
        bm.faces.new((a, tip, top))
        bm.faces.new((tip, b, top))
        plant.add(bm, ["root" if i % 3 == 1 else "bark"] * 2, 20)


def tree():
    plant = Plant()
    for spec in WHORLS:
        whorl(plant, *spec, last=spec == WHORLS[-1])
    cone(plant, "bark", ((0.10, 0.95), (0.115, 0.4), (0.13, 0.15), (0.17, -0.04)), 8)
    roots(plant, 6, 0.32, 0.22)
    model = kit.join(plant.parts, "dewford_tree")
    kit.apply_transforms(model)
    return model


def brown_rock():
    kit.reset()
    lumps = (((0.0, 0.0), (0.50, 0.47, 0.64), BOULDER, 0.0),)
    model = kit.rock(lumps, kit.stone("brown_rock", *ROCK))
    model.name = model.data.name = "brown_rock"
    return model


MODELS = {"dewford_tree": tree, "brown_rock": brown_rock}

if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS):
        kit.export([MODELS[name]()], name, out, blend)
