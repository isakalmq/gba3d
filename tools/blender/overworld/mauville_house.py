"""Mauville City's houses, and those drawn from the same parts on the routes round it: yellow brick or
iron sheets, under a ribbed violet roof or a flat one behind a parapet.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/mauville_house.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all of HOUSES to godot/assets/overworld, or only --variant's.

Read off the Mauville tileset (0x26f-0x2af, 16 px a tile), whose sun stands in the north west:

  the roof   one violet: the far side is only paler and the lip along the eaves only darker for the
             light. The broad ribs stand up from the sheet, since their upper ends are drawn a pixel
             higher and their lower ones a pixel lower than the channels between them. The ridge has
             a cap with a pale top and a dark front.
  the wall   the posts are round (pale down the middle) and stand in front, for their feet are drawn a
             pixel lower. The corners are smooth piers. The footing has a pale line along its top, so
             it stands out. The bricks' joints have no shadow: they are painted on.
  the iron   one grey: ribs with a pale left side and a dark right one, pinched in at even heights.
  the flat   a parapet of blocks, every other one a little higher, round a floor that lies lower: the
             parapet's shadow falls on it along its upper and left sides.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge. The footprint's top row is roof the player walks behind.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "roof": "#c88acc",
    "sheet": "#b06ea4",
    "slate": "#62627b",
    "navy": "#414a6a",
    "brick": "#eeea5a",
    "joint": "#cfc74e",
    "pier": "#faf684",
    "footing": "#d6cc58",
    "post": "#faeeb8",
    "iron": "#bebec2",
    "stone": "#bcbcc2",
    "floor": "#d2d2d4",
    "fleck": "#b4b4bc",
    "lintel": "#94949c",
    "door": "#e69cee",
    "slat": "#f4c4f8",
    "slot": "#94626a",
    "surround": "#f0c8f8",
    "bars": "#94949c",
    "curtain": "#f8f3a0",
    "knob": "#d5d5d5",
}
# the footprint's width and the middles of the doors, windows and posts, read off the sprites'
# pixels are 16 a tile
HOUSES = {
    "mauville_house": {"width": 4, "doors": [-0.5], "windows": [0.5], "posts": [-1.25, 1.25]},
    "mauville_house_shut": {"width": 4, "windows": [0.5], "posts": [-1.25, 1.25]},
    "mauville_bike_shop": {"width": 5, "doors": [-1.0], "windows": [1.0], "posts": [-1.75, -0.25, 1.75]},
    "mauville_house_iron": {"width": 5, "doors": [-1.0], "windows": [1.0], "posts": [-1.75, 1.75], "iron": True},
    "trick_house": {
        "width": 5,
        "doors": [0.0],
        "windows": [-1.0, 1.0],
        "posts": [-1.75, 1.75],
        "iron": True,
        "reach": 1.75,
        "loft": True,
    },
    "mauville_block": {"width": 4, "windows": [-0.5, 0.5], "flat": True},
    "cycling_road_gate": {"width": 6, "doors": [-1.5, 1.5], "windows": [-0.5, 0.5], "flat": True},
    "winstrate_house": {"width": 5, "doors": [0.0], "windows": [-1.0, 1.0], "flat": True},
}
FRONT = -1.32  # the front wall's face
SET = 0.1  # how far doors and windows stand back
PAINT = 0.008
INSIDE = 1.0  # how far the dark behind the door goes in
DOOR = (0.84, 1.9)
FOOTING = 0.5
PIER = 0.36  # how wide the corners are
# the ribbed roof, the same at the front and the back: how far its eaves stand out from the wall, their
# height, how far they are from the ridge, the lip along them (how deep and how high) and the slope
OUT, EAVE, REACH, LIP, PITCH = 0.21, 2.62, 1.28, (0.16, 0.4), 0.62
RIB = (0.3, 0.11)  # a rib's width and height; they stand half a tile apart
# the flat roof: the wall's top, the parapet's and that of its higher blocks, the floor, its thickness
WALL, PARAPET, BLOCK, FLOOR, THICK = 3.66, 4.12, 4.26, 3.9, 0.3
FLAT_BACK = 0.98
# the Trick House's upper storey: its half width, how far in its walls are, how much higher its eaves
LOFT = (1.42, 0.1, 1.12)


def build(name, out, blend):
    kit.reset()
    house = {"doors": [], "windows": [], "posts": [], "iron": False, "flat": False, "reach": REACH, **HOUSES[name]}
    p = kit.Parts(
        kit.Palette("mauville_house", COLOURS, rough=0.7),
        glass=kit.material("glass", base="#a4cdea", rough=0.25),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    end = house["width"] / 2 - 0.1
    openings = [doorway(x) for x in house["doors"]]
    openings += [pane(x) if house["iron"] else arch(x, 1.62 if house["flat"] else 0.84) for x in house["windows"]]
    if house["flat"]:
        back, top = FLAT_BACK, lambda y: WALL
        shell = p.box("brick", (-end + 0.03, FRONT, 0), (end - 0.03, back, WALL))
        flat_roof(p, house["width"] / 2 - 0.03, back)
    else:
        ridge = FRONT - OUT + house["reach"]
        cover = Roof(ridge, EAVE, house["reach"])
        back, top = 2 * ridge - FRONT, cover.under
        shell = gabled(p, "iron" if house["iron"] else "brick", end - 0.03, FRONT, 0, cover)
        cover.lay(p, house["width"])
    for x in house["doors"]:
        kit.cut(
            shell, (x - DOOR[0] / 2, FRONT - 0.5, -0.2), (x + DOOR[0] / 2, FRONT + INSIDE, DOOR[1]), p.mat("inside")
        )
    if house["iron"]:
        corrugation(p, end, FRONT, back, 0, top, openings)
        if "loft" in house:
            loft(p, cover)
        for x in house["windows"]:
            wide_window(p, shell, x)
    else:
        masonry(p, end, back, top, openings, house["posts"])
        for x in house["windows"]:
            arched_window(p, shell, x, 1.62 if house["flat"] else 0.84)
    for x in house["posts"]:
        r, y, high = 0.18, FRONT - 0.02, EAVE + 0.02
        p.lathe("post", [(0, 0.06), (r, 0.06), (r, high), (0, high)], (x, y, 0), 20)
        p.lathe("navy", [(0, 0), (r + 0.03, 0), (r + 0.03, 0.06), (0, 0.06)], (x, y, 0), 20)
    if not house["flat"]:  # the beam under the eaves
        for y0, y1 in ((FRONT - 0.075, FRONT + 0.05), (back - 0.05, back + 0.075)):
            p.box("slate", (-end - 0.03, y0, 2.46), (end + 0.03, y1, EAVE + 0.1))
    leaves = []
    for x in house["doors"]:
        door_frame(p, x)
        leaves.append(door(p, x))
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model, *leaves], name, out, blend)


# -- what the wall's joints and ribs keep clear of: (x0, x1, z0, z1) -----------------------------------
def doorway(x):
    return (x - DOOR[0] / 2 - 0.09, x + DOOR[0] / 2 + 0.09, 0, 2.3)


def arch(x, sill):
    return (x - 0.43, x + 0.43, sill - 0.1, sill + 1.47)


def pane(x):
    return (x - 0.52, x + 0.52, 1.12, 2.06)


def clear(x0, x1, z, taken):
    """The parts of the line from x0 to x1 at height z that lie in none of `taken`."""
    spans = [(x0, x1)]
    for a, b, low, high in taken:
        if low < z < high:
            spans = [s for u, v in spans for s in ((u, min(v, a)), (max(u, b), v)) if s[1] - s[0] > 0.15]
    return spans


def gabled(p, colour, half, front, z0, cover):
    """The walls under a ribbed roof, from z0 up, the same at the front and the back."""
    back = 2 * cover.ridge - front
    shape = [(front, z0), (back, z0), *((y, cover.under(y)) for y in (back, cover.ridge, front))]
    return p.side(colour, shape, -half, half)


def loft(p, cover):
    """The Trick House's upper storey: a low iron wall and two short posts on the roof, and one more roof."""
    half, inset, lift = LOFT
    front, back = FRONT + inset, 2 * cover.ridge - FRONT - inset
    upper = Roof(cover.ridge, EAVE + lift, cover.reach - inset)
    z0 = cover.under(front) - 0.2
    gabled(p, "iron", half - 0.03, front, z0, upper)
    corrugation(p, half, front, back, z0, upper.under, [])
    for x in (-0.75, 0.75):
        p.lathe(
            "post", [(0, z0), (0.17, z0), (0.17, upper.eave + 0.02), (0, upper.eave + 0.02)], (x, front - 0.02, 0), 20
        )
    upper.lay(p, 3)


def masonry(p, end, back, top, openings, posts):
    """The brick wall's corner piers, footing and painted joints."""
    # the piers stand out at every corner, the footing all round but for the doors
    for sx in (-1, 1):
        x0, x1 = sorted((sx * (end - PIER), sx * (end + 0.02)))
        for y0, y1, wall in ((FRONT - 0.05, FRONT + PIER, FRONT), (back - PIER, back + 0.05, back)):
            p.box("pier", (x0, y0, 0), (x1, y1, top(wall) - 0.02), 0.02)
        a, b = sorted((sx * (end - 0.1), sx * (end + 0.07)))
        p.box("footing", (a, FRONT + 0.05, 0), (b, back - 0.05, FOOTING), 0.02)
    doors = [o for o in openings if o[2] == 0]
    for x0, x1 in clear(-end - 0.07, end + 0.07, 0.1, doors):
        p.box("footing", (x0, FRONT - 0.1, 0), (x1, FRONT + 0.05, FOOTING), 0.02)
    p.box("footing", (-end - 0.07, back - 0.05, 0), (end + 0.07, back + 0.1, FOOTING), 0.02)
    # one course of tall bricks, then two of low ones
    line, taken = 0.045, openings + [(x - 0.2, x + 0.2, 0, 9) for x in posts]
    front, sides, z, course = [], [], FOOTING + 0.06, 0
    inner = end - PIER
    y0, y1 = FRONT + PIER, back - PIER
    middle = (FRONT + back) / 2
    while z < top(middle) - 0.12:
        high = 0.34 if course % 3 == 0 else 0.19
        upper = z + high
        if z < top(FRONT) - 0.12:
            front += [(a, b, z, z + line) for a, b in clear(-inner, inner, z + line / 2, taken)]
        for k in range(-int(inner / 0.5) - 1, int(inner / 0.5) + 2):
            x = k * 0.5 + (0.25 if course % 2 else 0.0)
            free = all(clear(x - 0.1, x + 0.1, h, taken) == [(x - 0.1, x + 0.1)] for h in (z + line / 2, upper))
            if abs(x) < inner - 0.05 and upper < top(FRONT) and free:
                front.append((x - line / 2, x + line / 2, z + line, upper))
        a, b = y0, y1
        while top(a) < z + line + 0.02:  # up in the gable, only as far as the roof
            a, b = a + 0.02, b - 0.02
        if b - a > 0.1:
            sides.append((a, b, z, z + line))
        for k in range(-3, 4):
            y = k * 0.5 + (0.25 if course % 2 else 0.0)
            if y0 + 0.05 < y < y1 - 0.05 and top(y - line) > upper < top(y + line):
                sides.append((y - line / 2, y + line / 2, z + line, upper))
        z, course = z + high, course + 1
    f, e = FRONT - PAINT, end - 0.03 + PAINT
    shapes = [[(a, f, c), (b, f, c), (b, f, d), (a, f, d)] for a, b, c, d in front]
    shapes += [[(e, a, c), (e, b, c), (e, b, d), (e, a, d)] for a, b, c, d in sides]
    shapes += [[(-e, b, c), (-e, a, c), (-e, a, d), (-e, b, d)] for a, b, c, d in sides]
    p.paint("joint", shapes)


def corrugation(p, end, front, back, foot_z, top, openings):
    """The iron walls' upright ribs from foot_z up, pinched in every 0.87 tiles."""
    wide, foot, deep = 0.17, 0.215, 0.085

    def rib(place, z0, z1):
        cuts = {z0: 1.0, z1: 1.0}
        for k in range(3):
            middle = 0.42 + 0.87 * k
            for off, w in ((-0.16, 1.0), (-0.06, 0.84), (0.06, 0.84), (0.16, 1.0)):
                if z0 < middle + off < z1:
                    cuts[middle + off] = w
        verts, faces = [], []
        for z in sorted(cuts):
            w = cuts[z]
            verts += [
                place(-foot * w, 0, z),
                place(-wide * w, deep, z),
                place(wide * w, deep, z),
                place(foot * w, 0, z),
            ]
        for r in range(len(cuts) - 1):
            faces += [(4 * r + i, 4 * r + i + 1, 4 * r + i + 5, 4 * r + i + 4) for i in range(3)]
        last = 4 * (len(cuts) - 1)
        faces += [(3, 2, 1, 0), (last, last + 1, last + 2, last + 3)]
        p.add(kit.from_pydata("rib", verts, faces, p.mat("iron")))

    for k in range(int(end / 0.5) * 2 + 2):
        x = max(0.22 - end, min((k + 0.5) * 0.5 - int(end / 0.5) * 0.5 - 0.5, end - 0.22))
        z0 = foot_z
        for _, _, low, high in [o for o in openings if o[0] < x + 0.1 and x - 0.1 < o[1]]:
            if low > z0:
                rib(lambda u, off, z, x=x: (x + u, front - off, z), z0, low)
            z0 = high
        rib(lambda u, off, z, x=x: (x + u, front - off, z), z0, top(front - deep) - 0.02)
        rib(lambda u, off, z, x=x: (x - u, back + off, z), foot_z, top(back + deep) - 0.02)
    middle, e = (front + back) / 2, end - 0.03
    count = int((back - front - 0.3) / 2 / 0.45)
    for i in range(-count, count + 1):
        y = middle + i * 0.45
        rib(lambda u, off, z, y=y: (e + off, y + u, z), foot_z, top(y) - 0.07)
        rib(lambda u, off, z, y=y: (-e - off, y - u, z), foot_z, top(y) - 0.07)


# -- windows and doors ---------------------------------------------------------------------------------
def arch_outline(w, h, rise, steps=8):
    """An opening `w` wide and `h` high from its foot, its top a flat arch `rise` high."""
    points = [(-w / 2, 0), (w / 2, 0)]
    for i in range(steps + 1):
        t = math.pi * i / steps
        points.append((w / 2 * math.cos(t), h - rise + rise * math.sin(t)))
    return points


def arched_window(p, shell, x, sill):
    """Two casements at the back of an arched opening in a lilac surround, a curtain in their lower half."""
    w, h, rise = 0.62, 1.34, 0.3
    edge = 0.105
    out = [(u, v - edge) for u, v in arch_outline(w + 2 * edge, h + 2 * edge, rise + edge)]
    surround = p.front("surround", out, (x, FRONT - 0.05, sill), 0.05, 0.015)
    p.recess([surround, shell], "surround", arch_outline(w, h, rise), (x, FRONT, sill), SET)
    y = FRONT + SET
    p.front("glass", arch_outline(w + 0.02, h + 0.02, rise), (x, y - 0.012, sill - 0.01), 0.05)
    p.box("curtain", (x - w / 2 - 0.01, y - 0.02, sill - 0.01), (x + w / 2 + 0.01, y + 0.02, sill + 0.52))
    # the casements' bars, in front of both
    f, near, far = 0.06, y - 0.05, y
    ring = arch_outline(w - 0.004, h - 0.004, rise)
    bars = p.front("bars", ring, (x, near, sill + 0.002), far - near)
    inner = [(u * (w - 2 * f) / w, f + v * (h - 2 * f) / h) for u, v in ring]
    kit.carve(bars, kit.extrude("hole", inner, 0.4, loc=(x, near, sill), mat=p.mat("bars")))
    p.box("bars", (x - 0.05, near + 0.004, sill + f / 2), (x + 0.05, far, sill + h - f / 2))
    p.box("bars", (x - w / 2 + f / 2, near + 0.008, sill + 0.36), (x + w / 2 - f / 2, far, sill + 0.42))


def wide_window(p, shell, x):
    """The iron house's: two panes side by side in a plain frame, wide and low."""
    x0, x1, z0, z1 = x - 0.5, x + 0.5, 1.14, 2.04
    f, y = 0.075, FRONT + SET
    frame = p.box("bars", (x0, FRONT - 0.1, z0), (x1, FRONT, z1), 0.012)
    hole = kit.rounded_rect(x1 - x0 - 2 * f, z1 - z0 - 2 * f, 0.01, 1)
    p.recess([frame, shell], "slate", hole, (x, FRONT, (z0 + z1) / 2), SET)
    p.box("glass", (x0 + f, y - 0.012, z0 + f), (x1 - f, y + 0.03, z1 - f))
    p.box("slate", (x - 0.04, y - 0.06, z0 + f), (x + 0.04, y, z1 - f))


def door_frame(p, x):
    """Dark jambs, and the grey board over the door."""
    w, top = DOOR[0] / 2, DOOR[1]
    for s in (-1, 1):
        x0, x1 = sorted((x + s * w, x + s * (w + 0.08)))
        p.box("navy", (x0, FRONT - 0.04, 0), (x1, FRONT + 0.1, top + 0.08), 0.012)
    p.box("slate", (x - w - 0.08, FRONT - 0.045, top), (x + w + 0.08, FRONT + 0.1, top + 0.4), 0.012)
    p.box("lintel", (x - w, FRONT - 0.06, top + 0.11), (x + w, FRONT, top + 0.33), 0.01)
    p.box("lintel", (x - w, FRONT - 0.05, 0), (x + w, FRONT + INSIDE, 0.03))


def door(p, x):
    """The violet door with four slats in a slot, hinged on the right as in the game's own frames."""
    w, top = DOOR[0] / 2, DOOR[1]
    fixed = p.take()
    y = FRONT + SET
    leaf = p.box("door", (x - w + 0.005, y, 0.035), (x + w - 0.005, y + 0.08, top - 0.005))
    # px of the drawing: the door is 14 wide and 17 high, the slot from 2 to 12 and from 2 to 15
    a, b, c, d = x - 0.29, x + 0.29, 0.24, 1.66
    p.recess([leaf], "slot", kit.rounded_rect(b - a, d - c, 0.01, 1), ((a + b) / 2, y, (c + d) / 2), 0.05)
    a, b, step = a + 0.05, b - 0.05, (d - c - 0.06) / 4
    for i in range(4):
        z = c + 0.03 + i * step
        slat = [(y + 0.052, z + 0.05), (y + 0.052, z + step - 0.06), (y + 0.045, z + step - 0.06), (y - 0.02, z + 0.09)]
        p.side("slat", [*slat, (y - 0.02, z + 0.05)][::-1], a, b)
    p.box("slate", (x - w + 0.02, y - 0.015, 0.62), (x - w + 0.17, y + 0.02, 0.9), 0.01)
    p.add(kit.sphere("knob", 0.055, (x - w + 0.095, y - 0.045, 0.76), p.mat("knob"), segments=10, rings=6))
    leaf = kit.door_leaf(p.take(), "swing_right", (x + w - 0.005, y, 0))
    p.made = fixed
    return leaf


# -- roofs ---------------------------------------------------------------------------------------------
class Roof:
    """The ribbed sheet: down both sides from the ridge, then bent steeply down at the eaves."""

    def __init__(self, ridge, eave, reach):
        self.ridge, self.eave, self.reach = ridge, eave, reach
        self.bend = reach - LIP[0]  # from the ridge to the bend
        self.top = eave + LIP[1] + self.bend * PITCH

    def line(self, off):
        """The sheet's profile (y, z) from the back eaves over the ridge to the front ones, moved out by
        `off`. The eaves' ends stay level."""
        points = [(self.reach, self.eave), (self.bend, self.eave + LIP[1]), (0, self.top)]
        normals = []
        for (a, b), (c, d) in zip(points, points[1:]):
            n = math.hypot(a - c, d - b)
            normals.append(((d - b) / n, (a - c) / n))
        (ax, az), (bx, bz) = normals
        k = off / (1 + ax * bx + az * bz)
        half = [
            (points[0][0] + off / ax, points[0][1]),
            (points[1][0] + (ax + bx) * k, points[1][1] + (az + bz) * k),
            (0, points[2][1] + off / bz),
        ]
        return [(self.ridge + d, z) for d, z in half] + [(self.ridge - d, z) for d, z in half[1::-1]]

    def under(self, y):
        d = abs(y - self.ridge)
        return self.top - d * PITCH - max(0, d - self.bend) * (LIP[1] / LIP[0] - PITCH) - 0.07

    def lay(self, p, width):
        half = width / 2 - 0.03

        def strip(colour, low, high, x0, x1, bevel=0.0):
            return p.side(colour, self.line(high)[::-1] + self.line(low), x0, x1, bevel)

        strip("sheet", -0.05, 0.0, -half, half)
        for s in (-1, 1):  # the boards under the gables' edges
            x0, x1 = sorted((s * (half - 0.09), s * (half - 0.01)))
            strip("slate", -0.15, -0.04, x0, x1)
        w, high = RIB
        for k in range(width * 2):
            x = (k + 0.5 - width) * 0.5
            x0 = max(x - w / 2, -half - 0.01)
            strip("roof", -0.02, high, x0, min(x + w / 2, half + 0.01), 0.022)
        cap = [(-0.2, 0.0), (0.2, 0.0), (0.2, 0.03), (0.13, 0.17), (-0.13, 0.17), (-0.2, 0.03)]
        p.side("roof", [(self.ridge + y, self.top + z) for y, z in cap], -half - 0.03, half + 0.03, 0.02)


def flat_roof(p, half, back):
    """The parapet: a band round the roof, on it corners and blocks half a tile apart, and the floor."""
    front, rear = FRONT - 0.06, back + 0.06
    p.box("slate", (-half + 0.03, front + 0.03, WALL - 0.1), (half - 0.03, rear - 0.03, WALL + 0.03))
    p.box("floor", (-half + 0.1, front + 0.1, WALL), (half - 0.1, rear - 0.1, FLOOR))
    for y0, y1 in ((front, front + THICK), (rear - THICK, rear)):
        p.box("stone", (-half, y0, WALL), (half, y1, PARAPET), 0.02)
    for s in (-1, 1):
        x0, x1 = sorted((s * (half - THICK), s * half))
        p.box("stone", (x0, front + THICK, WALL), (x1, rear - THICK, PARAPET), 0.02)
    long, z0 = 0.62, PARAPET
    for sx in (-1, 1):
        for y, sy in ((front, 1), (rear, -1)):
            shape = [(0, 0), (long, 0), (long, THICK), (THICK, THICK), (THICK, long), (0, long)]
            shape = [(sx * (u - half), y + sy * v) for u, v in shape]
            p.plan("stone", shape if sx == sy else shape[::-1], z0, BLOCK, 0.02)
    for k in range(1, round(2 * half / 0.5) - 1):
        x = -round(half + 0.03) if (half + 0.03) % 1 == 0 else -(half + 0.03)
        x += 0.5 + 0.5 * k
        if abs(x) > half - long - 0.2:
            continue
        for y in (front, rear - THICK):
            p.box("stone", (x - 0.14, y, z0), (x + 0.14, y + THICK, BLOCK), 0.02)
    count = round((rear - front - 2 * long) / 0.5)
    step = (rear - front - 2 * long) / (count + 0.5)
    for k in range(count):
        y = front + long + (k + 0.75) * step
        for x in (-half, half - THICK):
            p.box("stone", (x, y - 0.16, z0), (x + THICK, y + 0.16, BLOCK), 0.02)
    # flecks in slanting rows, painted on the floor
    z, w = FLOOR + PAINT, 0.03
    x0, x1, y0, y1 = -half + THICK, half - THICK, front + THICK, rear - THICK
    flecks = []
    for i in range(int((x1 - x0) / 0.5) + 1):
        for j in range(int((y1 - y0) / 0.25) + 1):
            x, y = x0 + 0.08 + 0.5 * i + (0.25 if j % 2 else 0.0), y0 + 0.06 + 0.25 * j
            if x + 0.16 < x1 and y + 0.16 < y1:
                flecks.append([(x, y, z), (x + w, y - w, z), (x + 0.13 + w, y + 0.13 - w, z), (x + 0.13, y + 0.13, z)])
    p.paint("fleck", flecks)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(HOUSES)[0]] if "--variant" in sys.argv else list(HOUSES):
        build(name, out, blend)
