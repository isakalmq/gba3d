"""Lilycove's Contest Hall: red walls between steel pillars under one big flat roof with dimples.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/lilycove_contest_hall.py \
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/lilycove_contest_hall.glb

Read off the Lilycove tileset (0x2c0-0x2e4 and the General tileset's door 0x1db, seven tiles by seven),
whose sun stands in the north west. Each spot on the roof is dark on its upper left side and pale on its lower
right one, so it is a round dimple, not a stud. The roof's rim is one pale colour with a blue line
round it: grey in front, white on the cut corners that face the sun. So are the walls, which look
orange on those corners. The four pillars stand out: two red posts each, a dark gap between them, and
rungs across it. The stripes along the walls and the pennants under the roof throw no shadow, so
they are painted on. The door's two panes slide apart, half the contest ribbon on each.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

NAME = "lilycove_contest_hall"
COLOURS = {
    "roof": "#9cb4de",
    "rim": "#dfe5ee",
    "dimple": "#c9d6ea",
    "red": "#cd4152",
    "post": "#d9606a",
    "steel": "#62627b",
    "navy": "#414a6a",
    "stripe": "#e58377",
    "blue": "#62acee",
    "gold": "#f6b277",
    "white": "#f4f6fa",
    "grey": "#8a8a92",
    "bow": "#ee8468",
}
HALF, FRONT, BACK, CUT = 3.22, -1.32, 2.42, 0.36  # the walls: half the width, the faces, the cut corners
LOW, TOP = 2.62, 3.72  # the roof's underside and its top
ROOF = (3.47, -1.47, 2.62, 0.5)  # half its width, its front, its back, its cut corners
GRID = (12, 7, 0.5)  # dimples across, front to back, and how far apart
DIMPLE = (0.12, 0.06)  # radius and depth
PILLARS = (-2.75, -0.75, 0.75, 2.75)
DOOR = (1.0, 2.0)
PAINT = 0.008


def octagon(half, y0, y1, c):
    """A rectangle with its corners cut off, from the front left corner on, counter-clockwise."""
    return [
        *((c - half, y0), (half - c, y0), (half, y0 + c), (half, y1 - c)),
        *((half - c, y1), (c - half, y1), (-half, y1 - c), (-half, y0 + c)),
    ]


def bands(p, walls):
    """What is painted on the walls: (colour, bottom, top) round every side but the doorway."""
    corners = octagon(HALF, FRONT, BACK, CUT)
    w = DOOR[0] / 2 + 0.05
    for i in range(8):
        a, b = corners[i], corners[(i + 1) % 8]
        for q0, q1 in [(a, (-w, FRONT)), ((w, FRONT), b)] if i == 0 else [(a, b)]:
            for colour, z0, z1 in walls:
                p.plate(colour, [(*q0, z0), (*q1, z0), (*q1, z1), (*q0, z1)], PAINT, 0)


def walls(p):
    shell = p.plan("red", octagon(HALF, FRONT, BACK, CUT), 0, LOW + 0.05)
    w, top = DOOR
    kit.cut(shell, (-w / 2, FRONT - 0.5, -0.2), (w / 2, FRONT + 1.0, top), p.mat("inside"))
    bands(p, [("stripe", z, z + 0.07) for z in (0.86, 1.02, 1.18)] + [("blue", 0.6, 0.78), ("gold", 0.4, 0.47)])
    p.box("grey", (-w / 2, FRONT - 0.06, 0), (w / 2, FRONT + 1.0, 0.03))
    for side in (-1, 1):  # the pennants, three on either side of the door
        for x in (1.35, 1.75, 2.15):
            pennant(p, side * x)
    for x in PILLARS:
        pillar(p, x, FRONT)
        pillar(p, x, BACK)


def pillar(p, x, y):
    s = -1 if y < 0 else 1
    y0, y1 = sorted((y - s * 0.05, y + s * 0.12))
    for a, b in ((-0.21, -0.09), (0.09, 0.21)):
        p.box("post", (x + a, y0, 0), (x + b, y1, LOW), 0.02)
    y0, y1 = sorted((y - s * 0.05, y + s * 0.03))
    p.box("steel", (x - 0.1, y0, 0), (x + 0.1, y1, LOW))
    y0, y1 = sorted((y, y + s * 0.09))
    for z in (0.3, 1.0, 1.8):
        p.box("post", (x - 0.1, y0, z), (x + 0.1, y1, z + 0.1))
    y0, y1 = sorted((y - s * 0.05, y + s * 0.15))
    p.box("steel", (x - 0.25, y0, 0), (x + 0.25, y1, 0.09), 0.015)


def pennant(p, x):
    top, y = LOW - 0.12, FRONT
    white = [(x, y, top - 0.62), (x + 0.17, y, top), (x - 0.17, y, top)]
    p.plate("white", white, PAINT, 0)
    y -= PAINT * 1.02
    for tip in (white[0],):
        p.plate("gold", [tip, (x + 0.045, y, top - 0.46), (x - 0.045, y, top - 0.46)], PAINT, 0)
    r = 0.062
    spot = [(x + r * math.cos(math.pi * k / 4), y, top - 0.17 + r * math.sin(math.pi * k / 4)) for k in range(8)]
    p.plate("red", spot, PAINT, 0)


def doorway(p):
    w, top = DOOR
    for s in (-1, 1):
        x0, x1 = sorted((s * w / 2, s * (w / 2 + 0.045)))
        p.box("navy", (x0, FRONT - 0.02, 0), (x1, FRONT + 0.1, top + 0.05))
    p.box("navy", (-w / 2, FRONT - 0.02, top), (w / 2, FRONT + 0.1, top + 0.05))


def panes(p):
    """The two panes, each with half the ribbon painted on, sliding into the walls beside them."""
    fixed, leaves = p.take(), []
    y, half, top = FRONT + 0.1, DOOR[0] / 2, DOOR[1]
    for s, motion in ((-1, "slide_left"), (1, "slide_right")):
        x0, x1 = sorted((s * 0.008, s * (half - 0.005)))
        p.box("glass", (x0, y, 0.04), (x1, y + 0.05, top - 0.01))
        for z0, z1 in ((0.04, 0.16), (top - 0.09, top - 0.01)):
            p.box("blue", (x0, y - 0.012, z0), (x1, y + 0.02, z1))
        x0, x1 = sorted((s * 0.008, s * 0.05))
        p.box("navy", (x0, y - 0.016, 0.04), (x1, y + 0.02, top - 0.01))

        def paint(colour, points, layer=1):
            points = [(s * u, y - 0.02 - PAINT * layer, v) for u, v in points]
            p.plate(colour, points if s > 0 else points[::-1], PAINT, 0)

        paint("bow", [(0.05, 1.42), (0.34, 1.24), (0.34, 1.68), (0.05, 1.52)])
        turn = [math.pi * k / 8 - math.pi / 2 for k in range(9)]
        disc = [
            (0.05, 0.72),
            *[(0.05 + 0.2 * math.cos(t), 0.98 + 0.26 * math.sin(t)) for t in turn[1:-1]],
            (0.05, 1.24),
        ]
        paint("white", disc)
        ring = [math.pi * k / 10 - math.pi / 2 for k in range(7)]  # the crescent under it
        for a, b in zip(ring, ring[1:]):
            points = [
                (0.05 + r * math.cos(t), 0.92 + q * math.sin(t))
                for r, q, t in ((0.27, 0.36, a), (0.36, 0.46, a), (0.36, 0.46, b), (0.27, 0.36, b))
            ]
            paint("white", points)
        leaf = kit.door_leaf(p.take(), motion, (s * (half - 0.005), y, 0))
        leaves.append(leaf)
    p.made = fixed
    return leaves


def roof(p):
    half, y0, y1, c = ROOF
    rounded = 0.1
    rings = [  # how far in, and how high: a pale rim with a blue line round it, then the field
        ("rim", 0.02, LOW),
        ("rim", 0, LOW + 0.03),
        ("roof", 0, LOW + 0.6),
        ("rim", 0.03, LOW + 0.76),
        ("rim", 0.03, TOP - rounded),
        ("rim", 0.06, TOP - 0.03),
        ("roof", 0.14, TOP),
    ]
    outlines = [octagon(half - d, y0 + d, y1 - d, c - d * 0.41) for _, d, _ in rings]
    for (colour, _, a), (_, _, b), low, high in zip(rings, rings[1:], outlines, outlines[1:]):
        verts = [(*q, a) for q in low] + [(*q, b) for q in high]
        p.add(
            kit.from_pydata("rim", verts, [(i, (i + 1) % 8, 8 + (i + 1) % 8, 8 + i) for i in range(8)], p.mat(colour))
        )
    p.add(kit.from_pydata("under", [(*q, LOW) for q in outlines[0]], [tuple(range(7, -1, -1))], p.mat("steel")))
    field(p, outlines[-1])


def field(p, outline):
    """The roof's top: a tile of eight faces round each dimple, and a margin out to the rim."""
    across, along, pitch = GRID
    middle = (ROOF[1] + ROOF[2]) / 2
    r, deep = DIMPLE
    turns = [math.pi * (2 * k + 1) / 8 for k in range(8)]
    x0, y0 = -across * pitch / 2, middle - along * pitch / 2
    flat, bowl = ([], []), ([], [])

    def face(to, points):
        verts, faces = to
        faces.append(tuple(range(len(verts), len(verts) + len(points))))
        verts.extend(points)

    for j in range(along):
        for i in range(across):
            x, y, h = x0 + (i + 0.5) * pitch, y0 + (j + 0.5) * pitch, pitch / 2
            hole = [(x + r * math.cos(t), y + r * math.sin(t), TOP) for t in turns]
            foot = [(x + 0.6 * r * math.cos(t), y + 0.6 * r * math.sin(t), TOP - deep) for t in turns]
            corners = [(x + h, y + h, TOP), (x - h, y + h, TOP), (x - h, y - h, TOP), (x + h, y - h, TOP)]
            for k in range(4):  # a corner of the tile between two of the hole's points, then a side
                a, b, c = hole[2 * k], hole[2 * k + 1], hole[(2 * k + 2) % 8]
                face(flat, [corners[k], b, a])
                face(flat, [corners[k], corners[(k + 1) % 4], c, b])
            for k in range(8):
                m = (k + 1) % 8
                face(bowl, [hole[k], hole[m], foot[m], foot[k]])
            face(bowl, foot)
    x1, y1 = -x0, y0 + along * pitch
    q = [(*v, TOP) for v in outline]
    inner = [(x0, y0, TOP), (x1, y0, TOP), (x1, y1, TOP), (x0, y1, TOP)]
    for k in range(4):
        a, b, c = q[2 * k], q[2 * k + 1], q[(2 * k + 2) % 8]
        face(flat, [a, b, inner[(k + 1) % 4], inner[k]])
        face(flat, [b, c, inner[(k + 1) % 4]])
    p.add(kit.from_pydata("field", *flat, p.mat("roof")))
    p.add(kit.from_pydata("dimples", *bowl, p.mat("dimple")))


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(
        kit.Palette(NAME, COLOURS, rough=0.6),
        glass=kit.material("glass", base="#73bdf6", rough=0.2),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    walls(p)
    doorway(p)
    leaves = panes(p)
    roof(p)
    hall = kit.join(p.take(), NAME)
    kit.apply_transforms(hall)
    kit.export([hall, *leaves], NAME, out, blend)
