"""The Battle Arena: a dojo on its wooden deck, and the roofed gate on the way up to it.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/battle_arena.py \\
        [-- OUTDIR] [--variant battle_arena|battle_arena_gate] [--blend FILE]

writes both to godot/assets/overworld, or only --variant's.

Read off the Battle Frontier's eastern tileset (0x263-0x2da and 0x360-0x369, 16 px a tile). The roofs'
stripes are pale on one side and dark on the other: round ribs of tile over a slate slope. The hall has a
slope of its own at each end, whose ribs run out to the sides. The posts and beams stand out from the white
walls, which lie in the shade of the eaves. The deck's darker boards round the hall are its shadow.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of the south edge of the door's row for the hall, of the walls' row for the gate.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "tile": "#666880",
    "tile_side": "#83848e",
    "rib": "#4a5174",
    "navy": "#2f3a62",
    "white": "#ffffff",
    "wood": kit.wood("#d5a85c"),
    "wood_dark": kit.wood("#c08f48"),
    "wood_pale": kit.wood("#eee39c"),
    "deck": kit.wood("#dfcb84"),
    "seam": "#c89c56",
    "cap": "#5a5a72",
    "plaque": kit.wood("#d9b05c"),
}
DECK = 0.06  # the deck's top, which people stand on
FACE = -1.42  # the hall's wall
DOOR, DOOR_TOP = 0.46, 1.62


def slope(p, x0, x1, eave, ridge, step, colour="tile", tilt_out=0.0):
    """A straight slope from the eave to the ridge, both (y, z), with a round rib every `step`."""
    (ya, za), (yb, zb) = eave, ridge
    long = math.dist(eave, ridge)
    ny, nz = -(zb - za) / long, (yb - ya) / long
    if nz < 0:
        ny, nz = -ny, -nz
    t = 0.09
    quad = [(ya, za), (yb, zb), (yb - ny * t, zb - nz * t), (ya - ny * t, za - nz * t)]
    p.side(colour, quad if ya < yb else quad[::-1], x0, x1)
    count = round((x1 - x0) / step)
    for i in range(count + 1):
        x = x0 + (x1 - x0) * i / count
        p.add(kit.tube("rib", [(x, ya, za + 0.015), (x, yb, zb + 0.015)], 0.055, p.mat("rib"), 8))
    # the round ends along the eave, on a dark board
    p.box("navy", (x0 - 0.05, min(ya, ya + 0.07), za - 0.16), (x1 + 0.05, max(ya, ya + 0.07), za - 0.02), 0.012)


def side_slope(p, s, x0, x1, y0, y1, z0, z1, step):
    """The slope at an end of the hall, from (x0, z0) at the eave up to (x1, z1)."""
    long = math.hypot(x1 - x0, z1 - z0)
    nx, nz = (z1 - z0) / long, (x0 - x1) / long
    t = 0.09
    outline = [(s * x0, z0), (s * x1, z1), (s * (x1 - nx * t), z1 - nz * t), (s * (x0 - nx * t), z0 - nz * t)]
    ob = kit.extrude("end", outline, y1 - y0, loc=(0, (y0 + y1) / 2, 0), mat=p.mat("tile_side"))
    p.add(ob)
    count = round((y1 - y0) / step)
    for i in range(count + 1):
        y = y0 + (y1 - y0) * i / count
        p.add(kit.tube("rib", [(s * x0, y, z0 + 0.015), (s * x1, y, z1 + 0.015)], 0.05, p.mat("rib"), 8))
    a, b = sorted((s * x0, s * (x0 - 0.06)))
    p.box("navy", (a, y0 - 0.05, z0 - 0.15), (b, y1 + 0.05, z0 - 0.02), 0.012)
    for y in (y0, y1):  # the pale edge along each end of it
        p.add(kit.tube("edge", [(s * x0, y, z0 + 0.06), (s * x1, y, z1 + 0.06)], 0.05, p.mat("white"), 6))


def ridge(p, half, y, z, ends=None):
    p.box("navy", (-half, y - 0.13, z - 0.1), (half, y + 0.13, z + 0.08), 0.02)
    p.box("white", (-half - 0.02, y - 0.1, z + 0.06), (half + 0.02, y + 0.1, z + 0.17), 0.03)
    if ends:
        p.add(kit.tube("beam", [(-ends, y, z + 0.05), (ends, y, z + 0.05)], 0.075, p.mat("wood_pale"), 10))


def post(p, x, y, z0, z1, r=0.14):
    p.box("wood", (x - r, y - r, z0), (x + r, y + r, z1), 0.025)


def lattice(p, x0, x1, z0, z1, y):
    """Shoji: a lattice over white paper. The squares are the paper, so it is drawn as bars."""
    p.box("wood_dark", (x0, y - 0.012, z0), (x1, y + 0.02, z1))
    n, m = max(2, round((x1 - x0) / 0.24)), 4
    dx, dz = (x1 - x0) / n, (z1 - z0) / m
    shapes = []
    for i in range(n):
        for k in range(m):
            a, b = x0 + (i + 0.24) * dx, x0 + (i + 0.76) * dx
            c, d = z0 + (k + 0.24) * dz, z0 + (k + 0.76) * dz
            shapes.append([(a, y - 0.018, c), (b, y - 0.018, c), (b, y - 0.018, d), (a, y - 0.018, d)])
    p.paint("white", shapes)


def hall(name, out, blend):
    p = parts(name)
    deck(p)
    back, high = 3.7, 2.8
    body = p.box("white", (-3.75, FACE + 0.08, DECK), (3.75, back, high))
    kit.cut(body, (-DOOR - 0.06, FACE - 0.5, DECK + 0.01), (DOOR + 0.06, FACE + 1.3, DOOR_TOP + 0.04), p.mat("inside"))
    xs = (1.25, 2.75, 3.75)
    for s in (-1, 1):
        for x in xs:
            post(p, s * x, FACE + 0.08, DECK, high)
        for y in (0.4, 2.1, back):
            post(p, s * 3.75, y, DECK, high)
        for a, b in ((1.39, 2.61), (2.89, 3.61)):
            x0, x1 = sorted((s * a, s * b))
            lattice(p, x0, x1, 1.05, 1.9, FACE + 0.08)
            p.box("wood_dark", (x0, FACE + 0.03, 0.98), (x1, FACE + 0.1, 1.05))
        # the door's own posts and the dark behind them
        x0, x1 = sorted((s * 0.52, s * 0.68))
        p.box("wood", (x0, FACE - 0.06, DECK), (x1, FACE + 0.16, 1.98), 0.015)
        x0, x1 = sorted((s * 0.46, s * 0.52))
        p.box("navy", (x0, FACE + 0.02, DECK), (x1, FACE + 0.16, 1.9))
    for z in (DECK + 0.12, 2.0):  # the beams, whose ends stick out
        for x0, x1 in ((-3.98, -1.2), (1.2, 3.98)) if z < 1 else ((-3.98, 3.98),):
            p.box("wood", (x0, FACE - 0.1, z - 0.07), (x1, FACE + 0.16, z + 0.09), 0.02)
        for s in (-1, 1):
            a, b = sorted((s * 3.65, s * 3.92))
            p.box("wood", (a, FACE, z - 0.07), (b, back + 0.1, z + 0.09), 0.02)
    p.box("navy", (-0.52, FACE, DOOR_TOP + 0.02), (0.52, FACE + 0.14, 1.95))
    p.box("plaque", (-0.24, FACE - 0.16, 1.66), (0.24, FACE - 0.08, 2.02), 0.025)
    # the roof: a slope to the front and one to the back, and one at each end
    y0, y1, eave, top = FACE - 0.42, back + 0.45, 2.72, 4.75
    middle = (y0 + y1) / 2
    for y in (y0, y1):
        slope(p, -3.55, 3.55, (y, eave), (middle, top), 0.5)
    gable = [(y0 + 0.5, eave + 0.1), (y1 - 0.5, eave + 0.1), (middle, top - 0.08)]
    p.side("white", gable, -3.4, 3.4)
    for s in (-1, 1):
        side_slope(p, s, 4.5, 3.5, y0 + 0.12, y1 - 0.12, eave + 0.02, eave + 0.72, 0.42)
        for y in (y0, y1):  # the pale edges of the great slopes
            p.add(
                kit.tube("edge", [(s * 3.58, y, eave + 0.07), (s * 3.58, middle, top + 0.07)], 0.06, p.mat("white"), 6)
            )
        a, b = sorted((s * 3.5, s * 4.45))
        for y in (y0 + 0.13, y1 - 0.13):  # what closes the end slopes to the front and back
            shape = [(s * 4.45, eave - 0.05), (s * 3.45, eave - 0.05), (s * 3.45, eave + 0.68)]
            p.front("navy", shape if s < 0 else shape[::-1], (0, y - 0.03, 0), 0.06)
    p.box("navy", (-4.4, y0 + 0.16, eave - 0.1), (4.4, y1 - 0.16, eave - 0.02))
    ridge(p, 3.65, middle, top, 4.05)
    leaves = doors(p)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model, *leaves], name, out, blend)


def doors(p):
    """Two leaves of heavy boards with studs, hinged at the posts."""
    leaves, y = [], FACE + 0.1
    kept, p.made = p.made, []
    for s, motion in ((-1, "swing_left"), (1, "swing_right")):
        a, b = sorted((0.008 * s, s * DOOR))
        p.box("wood_dark", (a, y, DECK + 0.01), (b, y + 0.05, DOOR_TOP))
        for k in range(3):
            z = DECK + 0.05 + 0.51 * k
            p.box("wood", (a + 0.03, y - 0.03, z), (b - 0.03, y + 0.02, z + 0.44), 0.015)
            for x in (a + 0.12, b - 0.12):
                p.box("navy", (x - 0.03, y - 0.045, z + 0.22), (x + 0.03, y, z + 0.28))
        leaves.append(kit.door_leaf(p.take(), motion, (s * DOOR, y + 0.02, 0)))
    p.made = kept
    return leaves


def deck(p):
    """The boards, and the railing round three sides of them with its way in at the front."""
    x, y0, y1 = 6.42, -3.44, 4.45
    p.box("wood_dark", (-x, y0, -0.3), (x, y1, DECK - 0.012))
    n = 16
    for k in range(n):
        a = y0 + (y1 - y0) * k / n
        p.box("deck", (-x, a + 0.018, 0), (x, a + (y1 - y0) / n - 0.018, DECK), 0.008)
    front, back, side = y0 + 0.24, y1 - 0.24, x - 0.2
    runs = [((-side, back), (side, back), 9), ((-side, front), (-1.78, front), 9), ((1.78, front), (side, front), 9)]
    runs += [((-side, front), (-side, back), 15), ((side, front), (side, back), 15)]
    for (ax, ay), (bx, by), bars in runs:
        for z, r in ((1.1, 0.055), (0.62, 0.045)):
            p.add(kit.tube("rail", [(ax, ay, z), (bx, by, z)], r, p.mat("wood_pale"), 8))
        for i in range(1, bars):
            u, v = ax + (bx - ax) * i / bars, ay + (by - ay) * i / bars
            p.box("wood", (u - 0.035, v - 0.035, DECK), (u + 0.035, v + 0.035, 0.62))
    for u, v in ((-side, back), (side, back), (-side, front), (side, front), (-1.78, front), (1.78, front)):
        p.lathe("wood_pale", [(0, 0), (0.16, 0), (0.16, 1.3), (0, 1.3)], (u, v, 0), 14)
        cap = [(0, 1.27), (0.2, 1.27), (0.215, 1.44), (0.14, 1.54), (0, 1.57)]
        p.lathe("cap", cap, (u, v, 0), 14)


def gate(name, out, blend):
    p = parts(name)
    face, high = -1.05, 2.45
    for s in (-1, 1):
        for x in (1.75, 3.25):
            post(p, s * x, face, 0, high, 0.17)
        a, b = sorted((s * 1.75, s * 3.25))
        p.box("white", (a, face - 0.05, 0.1), (b, face + 0.1, high))
        p.box("wood", (a - 0.3, face - 0.13, 0.1), (b + 0.3, face + 0.13, 0.27), 0.02)
    p.box("white", (-1.75, face - 0.05, 2.0), (1.75, face + 0.1, high))
    p.box("wood", (-3.55, face - 0.13, 1.84), (3.55, face + 0.13, 2.03), 0.02)
    y0, y1, eave, top = face - 0.75, face + 0.75, 2.38, 3.05
    for y in (y0, y1):
        slope(p, -3.45, 3.45, (y, eave), (face, top), 0.5)
        for s in (-1, 1):
            p.add(
                kit.tube("edge", [(s * 3.48, y, eave + 0.06), (s * 3.48, face, top + 0.06)], 0.055, p.mat("white"), 6)
            )
    p.side("white", [(y0 + 0.25, eave + 0.05), (y1 - 0.25, eave + 0.05), (face, top - 0.06)], -3.35, 3.35)
    p.box("navy", (-3.4, y0 + 0.15, eave - 0.1), (3.4, y1 - 0.15, eave - 0.02))
    # a second, narrow band of tiles under the ridge
    p.box("tile", (-3.48, face - 0.17, top - 0.02), (3.48, face + 0.17, top + 0.16), 0.02)
    ridge(p, 3.5, face, top + 0.2)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model], name, out, blend)


def parts(name):
    kit.reset()
    inside = kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9)
    return kit.Parts(kit.Palette(name, COLOURS, rough=0.65), inside=inside)


MODELS = {"battle_arena": hall, "battle_arena_gate": gate}


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS):
        MODELS[name](name, out, blend)
