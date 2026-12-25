"""Dewford Town's houses: white plaster between square timber posts, under a roof of blue tiles.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/dewford_house.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes both to godot/assets/overworld, or only --variant's:

  dewford_house  the town's two houses, four tiles wide
  dewford_hall   the Town Hall, a tile wider: the same house with a stretch of plain wall

Read off the Dewford tileset (0x20b-0x227, 16 px a tile), whose sun stands in the north west. Round
cover tiles run down the roof, half a tile apart, over flat ones that lie deeper between them: each
is drawn pale on its left and dark on its right. The roof is one blue, its far side only paler for
the sun. The ridge is two layers with a dark line between them and stands out past the roof's ends.
The two posts stand in front of the wall (a pale left edge, a shadow on their right, and feet a pixel
nearer), and carry a beam. That posts, door and wall all turn darker towards the ground is light,
but for the wall's lowest strip, which nothing in the drawing settles: it is painted on, flat.
The door is boards on a frame, with a dark latch. Door and window are set back.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge. The footprint's top row is roof the player walks behind.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import bmesh  # noqa: E402
import kit  # noqa: E402

COLOURS = {
    "tile": "#689bca",
    "pan": "#4c719e",
    "navy": "#414a6a",
    "slate": "#62627b",
    "timber": "#dcb868",
    "groove": "#8a7a62",
    "plaster": "#e8eae8",
    "strip": "#bccbe0",
    "stone": "#8d8d98",
    "latch": "#3a4262",
}
HOUSES = {"dewford_house": (4, -0.5, 0.5), "dewford_hall": (5, 0.0, 1.0)}  # width, door's x, window's x
FRONT, BACK = -1.27, 1.05  # the walls' faces
RIDGE, EAVE, PITCH = -0.11, 2.56, 0.6  # the ridge's y, the eaves' height, rise per tile
REACH = 1.33  # from the ridge to the eaves, the same on both sides
TOP = EAVE + REACH * PITCH
BEAM = (2.14, 2.36)
FOOTING, STRIP = 0.18, 0.60
POST = (0.32, 0.13)  # a post's width, and how far it stands out of the wall
DOOR = (0.86, 1.92)
INSIDE = 1.0  # how far the dark behind the door goes in
SET = 0.1  # how far doors and windows stand back
PAINT = 0.01
COURSES = 5
COVER = 0.135  # a round tile's radius


def build(name, out, blend):
    kit.reset()
    width, door_x, window_x = HOUSES[name]
    palette = kit.Palette("dewford_house", COLOURS, rough=0.7)
    p = kit.Parts(
        palette,
        glass=kit.material("glass", base="#84bdf0", rough=0.25),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    end = width / 2 - 0.125
    walls(p, end, door_x)
    window(p, window_x)
    doorway(p, door_x)
    leaf = door(p, door_x)
    roof(p, width / 2 - 0.05)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model, leaf], name, out, blend)


def under(y):
    """The height of the roof's underside at y."""
    return TOP - abs(y - RIDGE) * PITCH - 0.06


def walls(p, end, door_x):
    gable = [(FRONT, 0), (BACK, 0), (BACK, under(BACK)), (RIDGE, under(RIDGE)), (FRONT, under(FRONT))]
    p.shell = p.side("plaster", gable, -end, end)
    w = DOOR[0] / 2
    d0, d1 = door_x - w, door_x + w
    kit.cut(p.shell, (d0, FRONT - 0.5, -0.2), (d1, FRONT + INSIDE, DOOR[1]), p.mat("inside"))
    # the painted strip and the footing, all round but for the door
    for colour, off, z0, z1, bevel in (("strip", PAINT, FOOTING, STRIP, 0), ("stone", 0.05, 0, FOOTING, 0.015)):
        for x0, x1 in ((-end - off, d0 - 0.06), (d1 + 0.06, end + off)):
            p.box(colour, (x0, FRONT - off, z0), (x1, FRONT + 0.05, z1), bevel)
        for s in (-1, 1):
            x0, x1 = sorted((s * (end - 0.05), s * (end + off)))
            p.box(colour, (x0, FRONT + 0.05, z0), (x1, BACK - 0.05, z1), bevel)
        p.box(colour, (-end - off, BACK - 0.05, z0), (end + off, BACK + off, z1), bevel)
    # the beam under the eaves, and the board above it in their shadow
    for y0, y1 in ((FRONT - 0.07, FRONT + 0.05), (BACK - 0.05, BACK + 0.05)):
        p.box("timber", (-end - 0.03, y0, BEAM[0]), (end + 0.03, y1, BEAM[1]), 0.015)
    p.box("slate", (-end - 0.02, FRONT - 0.05, BEAM[1]), (end + 0.02, FRONT + 0.05, under(FRONT) + 0.03))
    for s in (-1, 1):
        x0, x1 = sorted((s * (end - 0.05), s * (end + 0.045)))
        p.box("timber", (x0, FRONT + 0.05, BEAM[0]), (x1, BACK - 0.05, BEAM[1]), 0.015)
        p.box("timber", (x0, RIDGE - 0.1, BEAM[1]), (x1, RIDGE + 0.1, under(RIDGE) - 0.05), 0.015)
        x = s * (end - 0.625)
        p.box(
            "timber",
            (x - POST[0] / 2, FRONT - POST[1], 0),
            (x + POST[0] / 2, FRONT + 0.05, BEAM[1] + 0.02),
            0.03,
        )


def window(p, x):
    """Two panes in a dark frame, set back into the wall."""
    w, z0, z1 = 0.90, 0.84, 1.88
    p.recess([p.shell], "plaster", kit.rounded_rect(w, z1 - z0, 0.01, 1), (x, FRONT, (z0 + z1) / 2), SET + 0.04)
    y = FRONT + 0.05
    p.box("glass", (x - w / 2, FRONT + SET, z0), (x + w / 2, FRONT + SET + 0.05, z1))
    f = 0.075
    for x0, x1 in ((x - w / 2, x - w / 2 + f), (x + w / 2 - f, x + w / 2), (x - 0.06, x + 0.06)):
        p.box("navy", (x0, y, z0), (x1, FRONT + SET + 0.02, z1))
    for z in (z0, z1 - f):
        p.box("navy", (x - w / 2 + 0.01, y + 0.004, z), (x + w / 2 - 0.01, FRONT + SET + 0.02, z + f))


def doorway(p, x):
    w, top = DOOR[0] / 2, DOOR[1]
    for s in (-1, 1):
        x0, x1 = sorted((x + s * w, x + s * (w + 0.07)))
        p.box("navy", (x0, FRONT - 0.03, 0), (x1, FRONT + 0.1, top + 0.07), 0.012)
    p.box("navy", (x - w, FRONT - 0.03, top), (x + w, FRONT + 0.1, top + 0.07), 0.012)
    p.box("stone", (x - w, FRONT - 0.05, 0), (x + w, FRONT + INSIDE, 0.03))


def door(p, x):
    """The board door, hinged on the right as in the game's own frames: two stiles, three rails, and
    three slats above and below the middle one, with the gaps between them showing dark."""
    w, top = DOOR[0] / 2, DOOR[1]
    fixed = p.take()
    y = FRONT + SET
    px, pz = (2 * w - 0.01) / 14, (top - 0.045) / 17  # the drawing's pixels on the door
    left, foot = x - w + 0.005, 0.035
    p.box("groove", (left, y + 0.03, foot), (left + 14 * px, y + 0.08, foot + 17 * pz))

    def board(x0, x1, z0, z1):
        p.box("timber", (left + x0 * px, y, foot + z0 * pz), (left + x1 * px, y + 0.04, foot + z1 * pz), 0.012)

    for x0 in (0, 11.7):
        board(x0, x0 + 2.3, 0, 17)
    for z0, z1 in ((0, 2), (6.7, 9.3), (14.7, 17)):
        board(2.3, 11.7, z0, z1)
    for x0 in (3.0, 5.9, 8.8):
        board(x0, x0 + 2.2, 2.7, 6.0)
        board(x0, x0 + 2.2, 10.0, 14.0)
    p.box("latch", (left + 0.9 * px, y - 0.045, foot + 5.8 * pz), (left + 2.7 * px, y + 0.02, foot + 8.8 * pz), 0.015)
    leaf = kit.door_leaf(p.take(), "swing_right", (x + w - 0.005, y, 0))
    p.made = fixed
    return leaf


def at(side, down, off, x):
    """A point on one side of the roof: `down` the slope from the ridge and `off` its face."""
    n = math.hypot(1, PITCH)
    return (x, RIDGE + side * (down + off * PITCH) / n, TOP + (off - down * PITCH) / n)


def cover(p, side, x, r, long):
    """A row of round tiles down the roof, each running a little over the next."""
    turns = [math.pi * (1.1 * k / 7 - 0.05) for k in range(8)]
    bm = bmesh.new()

    def ring(down, r):
        return [bm.verts.new(at(side, down, 0.02 + r * math.sin(t), x + r * math.cos(t))) for t in turns]

    step = long / COURSES
    rings = []
    for i in range(COURSES):
        rings += [ring(i * step, 0.84 * r), ring((i + 1) * step - 0.015, r), ring((i + 1) * step, 0.9 * r)]
    faces = [(a[k], a[k + 1], b[k + 1], b[k]) for a, b in zip(rings, rings[1:]) for k in range(7)]
    faces.append(tuple(rings[-1]))
    for face in faces:
        bm.faces.new(face if side < 0 else face[::-1])
    p.add(kit.from_bmesh("cover", bm, p.mat("tile")), 40)


def roof(p, half):
    n = math.hypot(1, PITCH)
    long = REACH * n
    step = long / COURSES
    for side in (-1, 1):
        saw = []
        for i in range(COURSES):
            saw += [at(side, i * step, 0.0, 0)[1:], at(side, (i + 1) * step, 0.045, 0)[1:]]
        foot = at(side, long, -0.1, 0)[1:]
        p.side("pan", [(RIDGE, TOP - 0.12), *saw, foot][::-side], -half + 0.03, half - 0.03)
        # tiles over the joints, a slimmer row along each end
        count = round(2 * half / 0.5)
        for i in range(1, count):
            cover(p, side, (i - count / 2) * 0.5, COVER, long + 0.04)
        for s in (-1, 1):
            cover(p, side, s * (half - 0.07), 0.085, long + 0.02)
        y0, y1 = sorted((RIDGE + side * (REACH - 0.1), RIDGE + side * (REACH - 0.02)))
        p.box("navy", (-half + 0.03, y0, EAVE - 0.11), (half - 0.03, y1, EAVE), 0.012)
    for s in (-1, 1):  # the boards along the gables
        a, b = RIDGE - REACH + 0.02, RIDGE + REACH - 0.02
        edge = [(a, EAVE - 0.13), (RIDGE, TOP - 0.14), (b, EAVE - 0.13)]
        edge += [(b, EAVE + 0.04), (RIDGE, TOP + 0.03), (a, EAVE + 0.04)]
        x0, x1 = sorted((s * (half - 0.08), s * (half + 0.03)))
        p.side("navy", edge, x0, x1, 0.012)
    # the ridge: a broad layer, a dark line and a row of rounded caps
    end = half + 0.07
    p.box("tile", (-end + 0.02, RIDGE - 0.21, TOP - 0.06), (end - 0.02, RIDGE + 0.21, TOP + 0.13), 0.02)
    p.box("navy", (-end + 0.04, RIDGE - 0.15, TOP + 0.1), (end - 0.04, RIDGE + 0.15, TOP + 0.27))
    profile = [(0.19, 0.17), (0.19, 0.26), (0.15, 0.33), (0.07, 0.37)]
    profile = [(RIDGE + y, TOP + z) for y, z in profile] + [(RIDGE - y, TOP + z) for y, z in profile[::-1]]
    count = round(2 * end / 0.5)
    for i in range(count):
        x0 = -end + 2 * end * i / count
        gap = [0.012 if j else 0.0 for j in (i, count - 1 - i)]
        kit.smooth(p.side("tile", profile, x0 + gap[0], x0 + 2 * end / count - gap[1], 0.012), 40)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(HOUSES)[0]] if "--variant" in sys.argv else list(HOUSES):
        build(name, out, blend)
