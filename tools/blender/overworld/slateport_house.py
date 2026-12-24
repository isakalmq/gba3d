"""Slateport City's houses: yellow brick under a roof of purple slates.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/slateport_house.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all three to godot/assets/overworld, or only --variant's:

  slateport_house       the Name Rater's and the one by the shipyard, four tiles wide
  slateport_house_wide  the house without a door beside the latter, six tiles wide
  seashore_house        Route 109's, five tiles wide, whose doorway stands open

Read off the Slateport tileset (0x2c0-0x2dc, 16 px a tile), whose sun stands in the north west. The
roof is one purple: its far side is only drawn paler for the sun. The slates are eight-sided with
small square ones between them, dark gaps all round. On the wall the round posts stand out (a pale
left edge, a dark right one) and so does the footing, which catches the light along its top. The
door and windows are set back.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge. The footprint's top row is roof the player walks behind.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "slate": "#8a6cb4",
    "gap": "#54546c",
    "ridge": "#b5abc4",
    "trim": "#6c6c86",
    "brick": "#e4cf86",
    "course": "#cfae62",
    "wall": "#dcb868",
    "footing": "#cf9a50",
    "navy": "#474f6e",
    "lintel": "#8a8a92",
    "sill": "#ecdc9c",
    "pane": "#c4d6ec",
    "door": "#d9505a",
    "knob": "#dfe7f4",
}
WIDTHS = {"slateport_house": 4, "slateport_house_wide": 6, "seashore_house": 5}
FRONT, BACK = -1.32, 1.0  # the walls' faces
RIDGE, EAVE, PITCH = 0.04, 2.48, 0.56  # the ridge's y, the front eave's height, rise per tile
REACH_FRONT, REACH_BACK = 1.52, 1.22  # from the ridge to the eaves
TOP = EAVE + REACH_FRONT * PITCH
FOOTING, PLATE = 0.56, 2.46
DOOR = (0.86, 1.92)
INSIDE = 1.0  # how far the dark behind the door goes in
PAINT = 0.008
STEP = 0.5  # the slates' pitch along the roof


def build(name, out, blend):
    kit.reset()
    width = WIDTHS[name]
    palette = kit.Palette("slateport_house", COLOURS, rough=0.7)
    p = kit.Parts(
        palette,
        glass=kit.material("glass", base="#6fb6ee", rough=0.25),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    end = width / 2 - 0.13
    door_x = {4: -0.5, 5: 0.0, 6: None}[width]
    walls(p, end, door_x)
    for x in {4: (0.5,), 5: (-1.0, 1.0), 6: (-1.5, 0.5)}[width]:
        window(p, x)
    leaf = []
    if door_x is not None:
        doorway(p, door_x)
        if width == 4:
            leaf.append(door(p, door_x))
    roof(p, width / 2 - 0.03)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model, *leaf], name, out, blend)


def under(y):
    """The height of the roof's underside at y."""
    return TOP - abs(y - RIDGE) * PITCH - 0.05


def walls(p, end, door_x):
    gable = [(FRONT, 0), (BACK, 0), (BACK, under(BACK)), (RIDGE, under(RIDGE)), (FRONT, under(FRONT))]
    shell = p.side("brick", gable, -end + 0.03, end - 0.03)
    if door_x is not None:
        d0, d1 = door_x - DOOR[0] / 2, door_x + DOOR[0] / 2
        kit.cut(shell, (d0, FRONT - 0.5, -0.2), (d1, FRONT + INSIDE, DOOR[1]), p.mat("inside"))
        spans = ((-end, d0 - 0.06), (d1 + 0.06, end))
    else:
        spans = ((-end, end),)
    p.shell = shell
    # the footing stands out a little, all round
    for x0, x1 in spans:
        p.box("footing", (x0, FRONT - 0.05, 0), (x1, FRONT + 0.05, FOOTING), 0.02)
    for s in (-1, 1):
        x0, x1 = sorted((s * (end - 0.08), s * (end + 0.02)))
        p.box("footing", (x0, FRONT, 0), (x1, BACK + 0.03, FOOTING), 0.02)
    p.box("footing", (-end, BACK - 0.05, 0), (end, BACK + 0.04, FOOTING), 0.02)
    p.box("trim", (-end, FRONT - 0.05, PLATE - 0.1), (end, FRONT + 0.05, PLATE + 0.06), 0.015)
    for s in (-1, 1):
        # a round post in from the corner, with a dark gap between it and the corner's brick
        x = s * (end - 0.52)
        gap = s * (end - 0.27)
        p.box("gap", (gap - 0.055, FRONT - 0.03, 0), (gap + 0.055, FRONT + 0.02, PLATE - 0.1))
        for colour, r, z0, z1 in (("footing", 0.2, 0, FOOTING), ("wall", 0.18, FOOTING, PLATE - 0.1)):
            half = [(x + r * math.cos(t), FRONT + 0.02 + 0.8 * r * math.sin(t)) for t in arc(math.pi, 2 * math.pi, 8)]
            kit.smooth(p.plan(colour, half, z0, z1), 40)
    marks(p, end, door_x)


def arc(a, b, steps):
    return [a + (b - a) * i / steps for i in range(steps + 1)]


def marks(p, end, door_x):
    """The brickwork, painted on: whole courses on the narrow corners, bricks on a wide wall."""
    rows = [FOOTING + 0.12 + 0.2 * i for i in range(9)]
    y = FRONT - PAINT

    def dash(x0, x1, z):
        p.plate(
            "course",
            [(x0, y + 0.006, z), (x1, y + 0.006, z), (x1, y + 0.006, z + 0.05), (x0, y + 0.006, z + 0.05)],
            0.004,
            0,
        )

    for z in rows:
        for s in (-1, 1):
            x0, x1 = sorted((s * (end - 0.2), s * (end - 0.04)))
            dash(x0, x1, z)
    if door_x is None:
        for i, z in enumerate(rows):
            for x0, x1 in ((-0.95, -0.08), (1.02, 2.02)):
                x = x0 + (0.17 if i % 2 else 0.0)
                while x < x1 - 0.08:
                    dash(x, min(x + 0.26, x1), z)
                    x += 0.34


def window(p, x):
    """Two by three panes in a dark frame, set back into the wall, over a sill."""
    w, z0, z1 = 0.88, 0.82, 2.02
    middle = (x, FRONT, (z0 + z1) / 2)
    p.recess([p.shell], "wall", kit.rounded_rect(w, z1 - z0, 0.01, 1), middle, 0.1)
    y = FRONT + 0.06
    p.box("pane", (x - w / 2, FRONT + 0.092, z0), (x + w / 2, FRONT + 0.12, z1))
    f = 0.07
    for x0, x1 in ((x - w / 2, x - w / 2 + f), (x + w / 2 - f, x + w / 2), (x - 0.055, x + 0.055)):
        p.box("navy", (x0, y, z0), (x1, y + 0.05, z1))
    for i in range(4):
        z = z0 + (z1 - z0 - f) * i / 3
        p.box("navy", (x - w / 2 + 0.01, y + 0.004, z), (x + w / 2 - 0.01, y + 0.05, z + f))
    p.box("sill", (x - w / 2 - 0.04, FRONT - 0.06, z0 - 0.08), (x + w / 2 + 0.04, FRONT + 0.06, z0), 0.015)


def doorway(p, x):
    w, top = DOOR[0] / 2, DOOR[1]
    for s in (-1, 1):
        x0, x1 = sorted((x + s * w, x + s * (w + 0.07)))
        p.box("navy", (x0, FRONT - 0.04, 0), (x1, FRONT + 0.1, top + 0.07), 0.012)
    p.box("navy", (x - w, FRONT - 0.04, top), (x + w, FRONT + 0.1, top + 0.07), 0.012)
    p.box("lintel", (x - w - 0.07, FRONT - 0.02, top + 0.07), (x + w + 0.07, FRONT + 0.1, PLATE - 0.1))
    p.box("lintel", (x - w, FRONT - 0.05, 0), (x + w, FRONT + INSIDE, 0.03))


def door(p, x):
    """The red door with its blue pane, hinged on the right as in the game's own frames."""
    w, top = DOOR[0] / 2, DOOR[1]
    fixed = p.take()
    y = FRONT + 0.1
    leaf = p.box("door", (x - w + 0.005, y, 0.035), (x + w - 0.005, y + 0.07, top - 0.005))
    p.recess([leaf], "navy", kit.rounded_rect(0.58, 0.42, 0.02, 2), (x, y, 1.40), 0.03)
    p.box("glass", (x - 0.22, y + 0.015, 1.26), (x + 0.22, y + 0.04, 1.54))
    p.box("navy", (x - w + 0.03, y - 0.012, 0.84), (x - w + 0.17, y + 0.02, 1.06))
    p.add(kit.sphere("knob", 0.06, (x - w + 0.1, y - 0.045, 0.95), p.mat("knob"), segments=10, rings=6))
    leaf = kit.door_leaf(p.take(), "swing_right", (x + w - 0.005, y, 0))
    p.made = fixed
    return leaf


def slates(p, side, half, reach, seams):
    """One side of the roof. `seams` are the heights of the lines between the rows of slates, as
    shares of the way down: a small square slate stands on each where two columns meet."""
    run = reach - 0.1
    n = math.hypot(1, PITCH)

    def at(x, down, off=0.03):
        d = 0.1 + run * down
        return (x, RIDGE + side * (d + off * PITCH / n), TOP - d * PITCH + off / n)

    long = run * n
    edges = [0.0, *seams, 1.0]
    cut, g = 0.15, 0.022  # how far the corners are cut, and half the gap
    lines = [-half + 0.14, *[k * STEP for k in range(-int(half / STEP), int(half / STEP) + 1)], half - 0.14]
    lines = [x for i, x in enumerate(lines) if i in (0, len(lines) - 1) or abs(x) < half - 0.3]

    def lay(shape):
        points = [at(x, d) for x, d in shape]
        p.plate("slate", points if side < 0 else points[::-1], 0.05, 0.016)

    for j, (d0, d1) in enumerate(zip(edges, edges[1:])):
        for i, (x0, x1) in enumerate(zip(lines, lines[1:])):
            a, b, u, v = x0 + g, x1 - g, d0 + g / long, d1 - g / long
            c = cut / long

            def corner(inner, x, d, dx, dd):
                return [(x + dx, d), (x, d + dd)] if inner else [(x, d)]

            left, right = i > 0, i < len(lines) - 2
            upper, lower = j > 0, j < len(edges) - 2
            shape = [
                *corner(left and upper, a, u, cut, c),
                *corner(left and lower, a, v, cut, -c)[::-1],
                *corner(right and lower, b, v, -cut, -c),
                *corner(right and upper, b, u, -cut, c)[::-1],
            ]
            lay(shape)
    r = cut - 0.012
    for d in seams:
        for x in lines[1:-1]:
            lay([(x, d - r / long), (x - r, d), (x, d + r / long), (x + r, d)])


def roof(p, half):
    front, back = RIDGE - REACH_FRONT, RIDGE + REACH_BACK
    low = TOP - REACH_BACK * PITCH
    outline = [(front, EAVE - 0.06), (RIDGE, TOP - 0.06), (back, low - 0.06), (back, low), (RIDGE, TOP), (front, EAVE)]
    p.side("gap", outline, -half + 0.03, half - 0.03)
    slates(p, -1, half, REACH_FRONT, (0.29, 0.69))
    slates(p, 1, half, REACH_BACK, (0.5,))
    for s in (-1, 1):  # the boards along the gables' edges
        edge = [(front, EAVE - 0.17), (RIDGE, TOP - 0.17), (back, low - 0.17), (back, low + 0.1)]
        edge += [(RIDGE, TOP + 0.1), (front, EAVE + 0.1)]
        x0, x1 = sorted((s * half, s * (half - 0.12)))
        p.side("trim", edge, x0, x1, 0.018)
    p.box("trim", (-half + 0.02, front - 0.03, EAVE - 0.15), (half - 0.02, front + 0.07, EAVE + 0.09), 0.018)
    p.box("trim", (-half + 0.02, back - 0.07, low - 0.15), (half - 0.02, back + 0.03, low + 0.09), 0.018)
    # the ridge: a row of caps on a dark bed
    p.box("trim", (-half + 0.05, RIDGE - 0.2, TOP - 0.1), (half - 0.05, RIDGE + 0.2, TOP + 0.04), 0.02)
    count = round((2 * half - 0.3) / STEP)
    long = (2 * half - 0.24) / count
    for i in range(count):
        x = -half + 0.12 + i * long
        profile = [(RIDGE + 0.15 * math.cos(t), TOP + 0.02 + 0.13 * math.sin(t)) for t in arc(0, math.pi, 6)]
        kit.smooth(p.side("ridge", profile, x + 0.02, x + long - 0.02), 40)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(WIDTHS)[0]] if "--variant" in sys.argv else list(WIDTHS):
        build(name, out, blend)
