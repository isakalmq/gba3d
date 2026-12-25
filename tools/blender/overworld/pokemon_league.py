"""The Pokémon League at the top of Ever Grande City.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/pokemon_league.py [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/pokemon_league.glb: the building and the two leaves of its sliding door. Read
off the Ever Grande tileset (0x200-0x227), 16 px a tile, on eleven tiles by six and a porch of five by one.

From the drawing's light: the windows are openings in the wall (dark at their left and top, lit at
their right and foot), the pale bands and the posts stand out, and the brown squares are tiles on the wall
with no shadow at all. The two ends slant back from white corner posts and are faced with glossy orange
tiles. The porch is a curved band of stone on four round columns, with the League's badge on its front, over
a round platform of two steps.

Made up: the roof, which the drawing leaves out as it runs off the top of the map, and the back.
The heights are the drawing's times HIGH, so that the roof stays under the camera of the landscape view.

Units are tiles, the front faces -Y, and the origin is on the ground under the middle of the building,
one and a half tiles north of the south edge of its six rows.
"""

import math
import sys
from pathlib import Path

from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "wall": "#ce7329",
    "tile": "#a55a31",
    "band": "#ef9c5a",
    "line": "#f7bd73",
    "white": "#f2f2e4",
    "pale": "#dedec6",
    "stone": "#c6c6a5",
    "olive": "#a5ad7b",
    "grey": "#84848e",
    "slate": "#63637b",
    "navy": "#424a6b",
    "gold": "#fff773",
}
HIGH = 0.93
FRONT, BACK = -1.05, 4.4
WIDE, CORNER = 5.5, 4.5  # half the building's width, and half its front's
SPLAY, SPLAY_BACK = -0.2, 3.6  # where the slanting ends meet the sides
SET = 0.1  # how far windows and doors stand back in the wall
ROOF = 5.72
DOOR, GLASS, DOOR_TOP = 0.66, 1.82, 1.74  # half the door, half the glass front, its height
CANOPY, CANOPY_TOP = 1.98, 2.80  # a little higher than drawn and less deep, so that the door shows under it
BULGE = 0.88  # how far the band reaches out


def up(px):
    """The height of a pixel row of the front wall, whose foot is at row 94."""
    return (94 - px) / 16 * HIGH


def across(px):
    return px / 16 - 5.5


class Face:
    """An upright wall from `a` to `b` in plan, left to right as seen from outside."""

    def __init__(self, a, b):
        self.a, d = Vector((*a, 0)), Vector((b[0] - a[0], b[1] - a[1], 0))
        self.long = d.length
        self.on = d / d.length
        self.into = Vector((-self.on.y, self.on.x, 0))

    def at(self, u, z, out=0.0):
        return self.a + self.on * u - self.into * out + Vector((0, 0, z))

    def box(self, p, colour, u0, u1, z0, z1, out, deep=0.1, bevel=0.0):
        """A box on the wall that stands `out` from it and goes `deep` into it."""
        ob = p.box(colour, (u0, -out, z0), (u1, deep, z1), bevel)
        turn = Matrix((self.on, self.into, (0, 0, 1))).transposed().to_4x4()
        ob.matrix_basis = Matrix.Translation(self.a) @ turn @ ob.matrix_basis
        return ob

    def mark(self, u0, u1, z0, z1, drop=0.0, out=0.01):
        """A flat mark, its right end `drop` lower than its left."""
        return [self.at(u0, z0, out), self.at(u1, z0 - drop, out), self.at(u1, z1 - drop, out), self.at(u0, z1, out)]


def faces():
    """The building's outline: the front, then round to the right."""
    ring = [(-CORNER, FRONT), (CORNER, FRONT), (WIDE, SPLAY), (WIDE, SPLAY_BACK), (CORNER, BACK), (-CORNER, BACK)]
    ring += [(-WIDE, SPLAY_BACK), (-WIDE, SPLAY)]
    return ring, [Face(a, b) for a, b in zip(ring, ring[1:] + ring[:1])]


# -- the walls -------------------------------------------------------------------------------------
def front(p):
    wall = p.box("wall", (-CORNER + 0.1, FRONT, 0), (CORNER - 0.1, FRONT + 0.3, ROOF))
    kit.cut(wall, (-GLASS, FRONT - 0.2, -0.2), (GLASS, FRONT + 0.5, DOOR_TOP), p.mat("inside"))
    for top in (2, 34):
        for i in range(8):
            window(p, wall, i - 3.5, up(top + 12), up(top))
    for row in (25, 49, 57, 73, 81):
        for i in range(16):
            x0, x1 = across(24 + 8 * i), across(31 + 8 * i)
            if row < 73 or x1 < -GLASS or x0 > GLASS:
                p.box("tile", (x0, FRONT - 0.012, up(row + 7)), (x1, FRONT + 0.05, up(row)))
    for a, b in ((16, 19), (21, 24), (64, 67), (69, 72)):
        p.box("band", (-CORNER + 0.2, FRONT - 0.07, up(b)), (CORNER - 0.2, FRONT + 0.05, up(a)), 0.012)
    for s in (-1, 1):  # the plinth: slate courses between orange ones
        x0, x1 = sorted((s * GLASS, s * (CORNER - 0.2)))
        for a, b, out in ((88, 89, 0.05), (91, 92, 0.08), (93, 95.5, 0.1)):
            p.box("slate", (x0, FRONT - out, max(up(b), 0)), (x1, FRONT + 0.05, up(a)), 0.008)


def window(p, wall, x, z0, z1):
    half = 0.41
    kit.cut(wall, (x - half, FRONT - 0.2, z0 - 0.02), (x + half, FRONT + SET, z1 + 0.02), p.mat("wall"))
    y = FRONT + SET
    for s in (-1, 1):
        a, b = sorted((x + s * half, x + s * (half - 0.075)))
        p.box("navy", (a, y - 0.05, z0 - 0.02), (b, y + 0.01, z1 + 0.02))
    for a, b in ((z0 - 0.02, z0 + 0.05), (z1 - 0.05, z1 + 0.02)):
        p.box("navy", (x - half + 0.07, y - 0.05, a), (x + half - 0.07, y + 0.01, b))
    p.box("glass", (x - half + 0.05, y - 0.015, z0 + 0.03), (x + half - 0.05, y + 0.01, z1 - 0.03))
    p.box("pale", (x - half + 0.07, y - 0.035, z0 + 0.05), (x + half - 0.07, y + 0.01, z0 + 0.16))
    middle = z0 + (z1 - z0) * 0.5
    p.box("slate", (x - half + 0.07, y - 0.035, middle - 0.025), (x + half - 0.07, y + 0.01, middle + 0.025))


def tiled(p, face, bays, lean, start=0.0, end=0.0):
    """A face of glossy orange tiles in `bays` between posts, with streaks of light down to the right
    (lean 1) or to the left (-1), and a grille along its foot."""
    wide = (face.long - start - end) / bays
    lines, streaks, holes = [], [], []
    for i in range(bays):
        u0, u1 = start + i * wide + 0.09, start + (i + 1) * wide - 0.09
        face.box(p, "gloss", u0 - 0.02, u1 + 0.02, 0, ROOF, 0.0)
        for k in range(1, 3):
            u = u0 + (u1 - u0) * k / 3
            lines.append(face.mark(u - 0.012, u + 0.012, 0.75, ROOF - 0.02, out=0.006))
        for k in range(1, 11):
            z = 0.75 + (ROOF - 0.75) * k / 11
            lines.append(face.mark(u0, u1, z - 0.012, z + 0.012, out=0.006))
        fall = (u1 - u0) * lean
        for z, thick in ((7.95, 0.27), (7.5, 0.07), (5.35, 0.27), (4.9, 0.07), (2.75, 0.27), (2.3, 0.07)):
            z -= (u0 - start) * lean if lean > 0 else (u0 - start - face.long) * lean
            if min(z, z - fall) - thick > 0.8 and max(z, z - fall) < ROOF:
                streaks.append(face.mark(u0, u1, z - thick, z, fall, 0.01))
        columns, rows = 5, 6
        du, dz = (u1 - u0) / columns, 0.66 / rows
        for r in range(rows):
            for c in range(columns):
                if (r + c) % 2 == 0:
                    holes.append(
                        face.mark(u0 + c * du, u0 + (c + 1) * du, 0.09 + r * dz, 0.09 + (r + 1) * dz, out=0.008)
                    )
        face.box(p, "slate", u0, u1, 0, 0.09, 0.05, bevel=0.01)
        face.box(p, "band", u0, u1, 0.75 - 0.02, 0.75 + 0.03, 0.03)
    p.paint("line", lines)
    p.paint("glint", streaks)
    p.paint("grey", holes)
    for i in range(bays + 1):
        u = start + i * wide
        if (i == 0 and start) or (i == bays and end):
            continue
        face.box(p, "slate", u - 0.1, u + 0.1, 0, ROOF, 0.03)
        face.box(p, "pale", u - 0.045, u + 0.045, 0, ROOF, 0.07, bevel=0.01)


def walls(p):
    ring, (_, *others) = faces()
    core = [(x * 0.985, y) for x, y in ring]
    core[0], core[1] = (-CORNER + 0.05, FRONT + 0.25), (CORNER - 0.05, FRONT + 0.25)
    body = p.plan("wall", core, 0, ROOF)
    kit.cut(body, (-GLASS, FRONT - 0.5, -0.2), (GLASS, FRONT + 0.75, DOOR_TOP), p.mat("inside"))
    front(p)
    right, east, back_right, _, back_left, west, left = others
    tiled(p, right, 2, -1, start=0.12)
    tiled(p, left, 2, 1, end=0.12)
    tiled(p, east, 4, -1)
    tiled(p, west, 4, 1)
    tiled(p, back_right, 2, -1, end=0.12)
    tiled(p, back_left, 2, 1, start=0.12)
    for y in (FRONT, BACK):  # the white posts at the corners
        for s in (-1, 1):
            x0, x1 = sorted((s * (CORNER - 0.27), s * (CORNER + 0.03)))
            y0, y1 = sorted((y + (-0.12 if y < 0 else 0.1), y + (0.18 if y < 0 else -0.18)))
            p.box("white", (x0, y0, 0), (x1, y1, ROOF + 0.02), 0.02)


def roof(p):
    """Made up: a flat roof inside a low wall, with a lantern over the hall."""
    ring, _ = faces()
    centre = (0, (FRONT + BACK) / 2)

    def at(out):  # the outline moved outwards
        k, m = 1 + out / WIDE, 1 + out / (BACK - centre[1])
        return [(x * k, centre[1] + (y - centre[1]) * m) for x, y in ring]

    p.plan("grey", at(-0.05), ROOF - 0.05, ROOF + 0.02)
    outer, inner = at(0.13), at(-0.2)
    n = len(ring)
    for i in range(n):
        j = (i + 1) % n
        quad = [outer[i], outer[j], inner[j], inner[i]]
        p.plan("band", quad, ROOF - 0.02, ROOF + 0.2)
        p.plan("white", [outer[i], outer[j], inner[j], inner[i]], ROOF + 0.2, ROOF + 0.25)
    y0, y1 = 0.6, 2.9
    p.box("band", (-2.7, y0, ROOF), (2.7, y1, ROOF + 0.28), 0.03)
    p.box("white", (-2.8, y0 - 0.1, ROOF + 0.26), (2.8, y1 + 0.1, ROOF + 0.34), 0.02)
    for i in range(3):  # its panes, three as the slots in the gates' roofs
        y = y0 + 0.2 + i * 0.68
        p.box("navy", (-2.45, y, ROOF + 0.3), (2.45, y + 0.54, ROOF + 0.36), 0.01)
        for k in range(5):
            x = -2.4 + k * 0.97
            p.box("glass", (x, y + 0.05, ROOF + 0.3), (x + 0.92, y + 0.49, ROOF + 0.375))


# -- the porch -------------------------------------------------------------------------------------
def bow(wide, deep, a0=0.0, a1=180.0, steps=36):
    """Points of a half ellipse bulging south from the front wall, from its west end to its east end."""
    turns = [math.radians(a0 + (a1 - a0) * i / steps) for i in range(steps + 1)]
    return [(-wide * math.cos(t), FRONT - deep * math.sin(t)) for t in turns]


def porch(p):
    for wide, deep, z0, z1, colour in ((2.47, 1.65, 0, 0.05, "grey"), (2.36, 1.52, 0.02, 0.1, "pale")):
        p.plan(colour, [*bow(wide, deep), (wide, FRONT + 0.02), (-wide, FRONT + 0.02)], z0, z1, 0.012)
    # the band: its face, the cap on it and the plate of the sign
    outer, inner = bow(2.47, BULGE - 0.03), bow(2.02, BULGE - 0.45)
    p.plan("stone", outer + inner[::-1], CANOPY, CANOPY_TOP - 0.05)
    p.plan("white", bow(2.5, BULGE) + bow(1.98, BULGE - 0.49)[::-1], CANOPY_TOP - 0.05, CANOPY_TOP, 0.012)
    plate = bow(2.5, BULGE, 58, 122, 14) + bow(2.4, BULGE - 0.1, 58, 122, 14)[::-1]
    p.plan("olive", plate, CANOPY - 0.012, CANOPY_TOP - 0.05)
    slab = bow(2.1, BULGE - 0.4)
    p.plan("pale", [*slab, (2.1, FRONT + 0.02), (-2.1, FRONT + 0.02)], CANOPY + 0.3, CANOPY + 0.5)
    badge(p, FRONT - BULGE)
    for x, y in ((1.25, FRONT - 0.57), (2.06, FRONT - 0.27)):
        for s in (-1, 1):
            r, line = 0.24, [(0, 0.06), (0.27, 0.06), (0.27, 0.16)]
            for z in (0.24, 0.36, 0.48):  # the grooves round its foot
                line += [(r, z - 0.03), (r - 0.035, z - 0.02), (r - 0.035, z + 0.02), (r, z + 0.03)]
            line += [(r, CANOPY - 0.08), (0.27, CANOPY - 0.06), (0.27, CANOPY + 0.03), (0, CANOPY + 0.03)]
            p.lathe("slate", line, (s * x, y, 0), 20)


def badge(p, y):
    """The League's sign: a Poké Ball on a star, and three pale squares on either side."""
    z = (CANOPY + CANOPY_TOP) / 2 - 0.02
    star = []
    for i in range(16):
        r = 0.31 if i % 2 else (0.43 if i % 4 == 0 else 0.56)
        turn = math.pi * i / 8
        star.append((r * math.cos(turn), r * math.sin(turn)))
    star = [(x, max(-0.4, min(0.4, h))) for x, h in star]
    p.front("gold", star, (0, y - 0.025, z), 0.08)

    def disc(r, a0=0, a1=360, n=28):
        return [
            (r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + (a1 - a0 < 360))
        ]

    p.front("slate", disc(0.35), (0, y - 0.055, z), 0.08)
    p.front("line", disc(0.29, 8, 172, 14), (0, y - 0.075, z), 0.08)
    p.front("white", disc(0.29, 188, 352, 14), (0, y - 0.075, z), 0.08)
    p.front("olive", disc(0.09), (0, y - 0.085, z), 0.08)
    for s in (-1, 1):
        for x in (0.66, 0.9, 1.14):
            face = FRONT - BULGE * math.sqrt(1 - (x / 2.5) ** 2)
            p.box("pale", (s * x - 0.07, face - 0.02, z - 0.1), (s * x + 0.07, face + 0.06, z + 0.1))


def door(p):
    """The glass front: a fixed pane at each side, the orange posts, and the two leaves between them."""
    y = FRONT + SET
    for s in (-1, 1):
        a, b = sorted((s * (DOOR + 0.02), s * GLASS))
        p.box("glass", (a, y, 0.1), (b, y + 0.03, DOOR_TOP))
        p.box("pale", (a, y - 0.03, 0.17), (b, y + 0.03, 0.28))
        p.box("navy", (a, y - 0.05, 0.05), (b, y + 0.04, 0.17))
        a, b = sorted((s * (GLASS - 0.08), s * GLASS))
        p.box("navy", (a, y - 0.05, 0.1), (b, y + 0.04, DOOR_TOP))
        a, b = sorted((s * DOOR, s * (DOOR + 0.22)))
        p.box("navy", (a, y - 0.07, 0.05), (b, y + 0.04, DOOR_TOP))
        a, b = sorted((s * (DOOR + 0.05), s * (DOOR + 0.17)))
        p.box("wall", (a, y - 0.1, 0.1), (b, y, DOOR_TOP - 0.02), 0.01)
    p.box("navy", (-GLASS, y - 0.06, DOOR_TOP - 0.1), (GLASS, y + 0.04, DOOR_TOP + 0.01))
    p.box("stone", (-GLASS, FRONT - 0.02, 0), (GLASS, FRONT + 0.74, 0.1))
    fixed, leaves = p.take(), []
    for s, motion in ((-1, "slide_left"), (1, "slide_right")):
        a, b = sorted((s * 0.004, s * (DOOR + 0.04)))
        p.box("glass", (a, y + 0.07, 0.12), (b, y + 0.1, DOOR_TOP - 0.02))
        p.box("pale", (a, y + 0.05, 0.17), (b, y + 0.11, 0.28))
        p.box("navy", (a, y + 0.045, 0.11), (b, y + 0.115, 0.17))
        a, b = sorted((s * 0.004, s * 0.07))
        p.box("slate", (a, y + 0.04, 0.11), (b, y + 0.12, DOOR_TOP - 0.02))
        leaves.append(kit.door_leaf(p.take(), motion, (s * (DOOR + 0.04), y + 0.08, 0)))
    p.made = fixed
    return leaves


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    palette = kit.Palette("pokemon_league", COLOURS, rough=0.65)
    p = kit.Parts(
        palette,
        glass=kit.material("glass", base="#84c5de", rough=0.15),
        gloss=kit.material("gloss", base=COLOURS["band"], rough=0.25),
        glint=kit.material("glint", base=COLOURS["pale"], rough=0.3),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    leaves = door(p)
    walls(p)
    roof(p)
    porch(p)
    building = kit.join(p.take(), "pokemon_league")
    kit.apply_transforms(building)
    kit.export([building, *leaves], "pokemon_league", out, blend)


main()
