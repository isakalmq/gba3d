"""Lilycove City's houses: white plaster and blue pillars under a roof of blue tiles.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/lilycove_house.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes both to godot/assets/overworld, or only --variant's:

  lilycove_house       four tiles wide: the town's five houses
  lilycove_house_wide  five tiles wide, a window on either side of the door: the Trainer Fan Club

Read off the Lilycove tileset (0x22d-0x267, 16 px a tile), whose sun stands in the north west. The roof
is one blue, its far side only paler for the sun: cover tiles half a tile apart, pale on their left,
over flat ones that lie deeper between them and break half a course further down. The ridge is one
round bar, pale on top, a little longer than the roof. The two pillars by the door have a pale left
side, a dark right one and a shadow beyond it, so they are round and stand in front of the wall.
The strip along the wall's foot has no shadow: it is painted on. The window's blue surround is pale on
its upper edge only, so it stands out a little, with the panes set back inside it. The door is
panels with dark joints, darker towards the ground because of the light.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge. The roof reaches over the row behind it, which the player walks on.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import bmesh  # noqa: E402
import kit  # noqa: E402

COLOURS = {
    "tile": "#7394d5",
    "pan": "#526cb4",
    "navy": "#414a6a",
    "slate": "#62627b",
    "plaster": "#e6dfe4",
    "strip": "#acbdf6",
    "yellow": "#dede7b",
    "stone": "#83838b",
    "brass": "#ffa439",
}
# width, the door's x, the windows' x
HOUSES = {"lilycove_house": (4, -0.5, (1.0,)), "lilycove_house_wide": (5, 0.0, (-1.5, 1.5))}
FRONT, BACK = -1.25, 0.69  # the walls' faces
RIDGE, EAVE, PITCH = -0.28, 2.85, 0.62  # the ridge's y, the eaves' height, rise per tile
REACH = 1.14  # from the ridge to the eaves, the same on both sides
FOOTING, STRIP = 0.08, 0.56
PILLAR = (0.75, 0.2)  # how far the pillars stand from the door's middle, and their radius
DOOR = (0.9, 2.05)
INSIDE = 1.0  # how far the dark behind the door goes in
SET = 0.1  # how far doors and windows stand back
PAINT = 0.01


class Gable:
    """A roof with its ridge along x, the same at the front and the back: rows of cover tiles over
    flat ones."""

    def __init__(self, ridge, eave, reach, pitch):
        self.ridge, self.eave, self.reach, self.pitch = ridge, eave, reach, pitch
        self.top = eave + reach * pitch
        self.long = reach * math.hypot(1, pitch)

    def at(self, side, down, off, x):
        """A point on one side (-1 the front): `down` the slope from the ridge and `off` its face."""
        n = math.hypot(1, self.pitch)
        return (x, self.ridge + side * (down + off * self.pitch) / n, self.top + (off - down * self.pitch) / n)

    def under(self, y, thick):
        return self.top - abs(y - self.ridge) * self.pitch - thick

    def pans(self, p, colour, x0, x1, courses, start=0.5, lap=0.045):
        """The flat tiles: a slab whose courses each lie on the next. The first ends `start` of a
        course down, so that they break between the covers' joints."""
        step = self.long / courses
        for side in (-1, 1):
            saw, a = [], 0.0
            while a < self.long - 1e-6:
                b = min(self.long, (start + round(a / step - start + 1)) * step)
                saw += [self.at(side, a, 0.0, 0)[1:], self.at(side, b, lap, 0)[1:]]
                a = b
            foot = self.at(side, self.long, -0.1, 0)[1:]
            p.side(colour, [(self.ridge, self.top - 0.12), *saw, foot][::-side], x0, x1)

    def cover(self, p, colour, x, r, courses, over=0.04, arch=1.0):
        """A row of round tiles down each side, each running a little over the next. `arch` is how high
        they stand for their width."""
        turns = [math.pi * (1.1 * k / 7 - 0.05) for k in range(8)]
        long = self.long + over
        step = long / courses
        for side in (-1, 1):
            bm = bmesh.new()

            def ring(down, r):
                points = [(0.02 + arch * r * math.sin(t), x + r * math.cos(t)) for t in turns]
                return [bm.verts.new(self.at(side, down, off, u)) for off, u in points]

            rings = []
            for i in range(courses):
                foot = (i + 1) * step
                rings += [ring(i * step, 0.84 * r), ring(foot - 0.015, r), ring(foot, 0.9 * r)]
            faces = [(a[k], a[k + 1], b[k + 1], b[k]) for a, b in zip(rings, rings[1:]) for k in range(7)]
            faces.append(tuple(rings[-1]))
            for face in faces:
                bm.faces.new(face if side < 0 else face[::-1])
            p.add(kit.from_bmesh("cover", bm, p.mat(colour)), 40)

    def bar(self, p, colour, half, r, lift, caps=()):
        """The round bar along the ridge, its middle `lift` over it. `caps` are (from the end, to, radius)."""
        pieces = [(-half, half, r), *((s * (half - b), s * (half - a), q) for a, b, q in caps for s in (-1, 1))]
        for start, end, thick in pieces:
            x0, x1 = sorted((start, end))
            bevel = min(0.03, (x1 - x0) / 3)
            at = ((x0 + x1) / 2, self.ridge, self.top + lift)
            p.add(
                kit.cylinder("bar", thick, x1 - x0, at, p.mat(colour), 14, axis="X", bevel=bevel, bevel_segments=1), 40
            )


def build(name, out, blend):
    kit.reset()
    width, door_x, windows = HOUSES[name]
    p = kit.Parts(
        kit.Palette("lilycove_house", COLOURS, rough=0.7),
        glass=kit.material("glass", base="#83c5d5", rough=0.25),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    roof = Gable(RIDGE, EAVE, REACH, PITCH)
    end = width / 2 - 0.16
    walls(p, roof, end, door_x)
    for x in windows:
        window(p, x)
    doorway(p, door_x)
    leaf = door(p, door_x)
    tiles(p, roof, width)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model, leaf], name, out, blend)


def walls(p, roof, end, door_x):
    gable = [(FRONT, 0), (BACK, 0)]
    gable += [(y, roof.under(y, 0.06)) for y in (BACK, RIDGE, FRONT)]
    p.shell = p.side("plaster", gable, -end, end)
    w = DOOR[0] / 2
    d0, d1 = door_x - w, door_x + w
    kit.cut(p.shell, (d0, FRONT - 0.5, -0.2), (d1, FRONT + INSIDE, DOOR[1]), p.mat("inside"))
    # the painted strip and the footing, all round but for the door
    for colour, off, z0, z1 in (("strip", PAINT, FOOTING, STRIP), ("slate", 0.03, 0, FOOTING)):
        for x0, x1 in ((-end - off, d0 - 0.06), (d1 + 0.06, end + off)):
            p.box(colour, (x0, FRONT - off, z0), (x1, FRONT + 0.05, z1))
        for s in (-1, 1):
            x0, x1 = sorted((s * (end - 0.05), s * (end + off)))
            p.box(colour, (x0, FRONT + 0.05, z0), (x1, BACK - 0.05, z1))
        p.box(colour, (-end - off, BACK - 0.05, z0), (end + off, BACK + off, z1))
    for s in (-1, 1):  # the boards at the corners
        x0, x1 = sorted((s * (end - 0.09), s * (end + 0.04)))
        for y0, y1, y in ((FRONT - 0.04, FRONT + 0.09, FRONT), (BACK - 0.09, BACK + 0.04, BACK)):
            p.box("strip", (x0, y0, 0), (x1, y1, roof.under(y, 0.08)), 0.015)
    p.box("slate", (-end - 0.02, FRONT - 0.05, 2.62), (end + 0.02, FRONT + 0.05, roof.under(FRONT, 0.03)))
    p.box("slate", (-end - 0.02, BACK - 0.05, 2.62), (end + 0.02, BACK + 0.05, roof.under(BACK, 0.03)))


def window(p, x):
    """Four panes in a dark frame at the back of an opening with a blue surround."""
    w, z0, z1 = 0.74, 0.90, 2.04
    y = FRONT - 0.04
    out = [(x - 0.45, z0 - 0.1), (x + 0.45, z0 - 0.1), (x + 0.45, z1 + 0.28), (x - 0.45, z1 + 0.28)]
    surround = p.front("tile", out, (0, y, 0), 0.08, 0.012)
    p.recess([surround, p.shell], "pan", kit.rounded_rect(w, z1 - z0, 0.01, 1), (x, FRONT, (z0 + z1) / 2), SET + 0.04)
    p.box("glass", (x - w / 2, FRONT + SET, z0), (x + w / 2, FRONT + SET + 0.05, z1))
    front, back, f = FRONT + 0.04, FRONT + SET + 0.02, 0.06
    for x0, x1 in ((x - w / 2, x - w / 2 + f), (x + w / 2 - f, x + w / 2), (x - 0.055, x + 0.055)):
        p.box("navy", (x0, front, z0), (x1, back, z1))
    for a, b in ((z0, z0 + f), (z1 - f, z1), ((z0 + z1) / 2 + 0.04, (z0 + z1) / 2 + 0.1)):
        p.box("navy", (x - w / 2 + 0.01, front + 0.004, a), (x + w / 2 - 0.01, back, b))


def doorway(p, x):
    w, top = DOOR[0] / 2, DOOR[1]
    for s in (-1, 1):
        x0, x1 = sorted((x + s * w, x + s * (w + 0.06)))
        p.box("navy", (x0, FRONT - 0.03, 0), (x1, FRONT + 0.1, top + 0.06), 0.012)
        foot = 0.07
        at = (x + s * PILLAR[0], FRONT - 0.07, 0)
        r = PILLAR[1]
        p.lathe("tile", [(0, foot), (r, foot), (r, EAVE - 0.06), (0, EAVE - 0.06)], at, 20)
        p.lathe("navy", [(0, 0), (r + 0.03, 0), (r + 0.03, foot), (0, foot)], at, 20)
    p.box("navy", (x - w, FRONT - 0.03, top), (x + w, FRONT + 0.1, top + 0.06), 0.012)
    p.box("yellow", (x - w - 0.06, FRONT - 0.02, top + 0.06), (x + w + 0.06, FRONT + 0.05, 2.62))
    p.box("stone", (x - w, FRONT - 0.05, 0), (x + w, FRONT + INSIDE, 0.03))


def door(p, x):
    """The panelled door, hinged on the right as in the game's own frames."""
    w, top = DOOR[0] / 2, DOOR[1]
    fixed = p.take()
    y = FRONT + SET
    px, pz = (2 * w - 0.01) / 14, (top - 0.045) / 17  # the drawing's pixels on the door
    left, foot = x - w + 0.005, 0.035
    p.box("slate", (left, y + 0.025, foot), (left + 14 * px, y + 0.08, foot + 17 * pz))
    for x0, x1, z0, z1 in (
        (0, 2, 0, 17),
        (12, 14, 0, 17),
        (2.8, 11.2, 15, 17),
        (2.8, 11.2, 5, 14.2),
        (2.8, 11.2, 0, 4.2),
    ):
        lo = (left + x0 * px, y, foot + z0 * pz)
        p.box("tile", lo, (left + x1 * px, y + 0.04, foot + z1 * pz), 0.012)
    p.box("navy", (left + 0.1 * px, y - 0.02, foot + 4.8 * pz), (left + 2.6 * px, y + 0.02, foot + 7.9 * pz), 0.01)
    p.add(kit.sphere("knob", 0.055, (left + 1.3 * px, y - 0.05, foot + 6.3 * pz), p.mat("brass"), 10, 6))
    leaf = kit.door_leaf(p.take(), "swing_right", (x + w - 0.005, y, 0))
    p.made = fixed
    return leaf


def tiles(p, roof, width):
    half = width / 2 - 0.06
    roof.pans(p, "pan", -half + 0.03, half - 0.03, 3)
    for i in range(1, width * 2):
        roof.cover(p, "tile", (i - width) * 0.5, 0.15, 3)
    for side in (-1, 1):  # the board along the eaves
        y0, y1 = sorted((RIDGE + side * (REACH - 0.1), RIDGE + side * (REACH - 0.02)))
        p.box("navy", (-half + 0.03, y0, EAVE - 0.11), (half - 0.03, y1, EAVE), 0.012)
    for s in (-1, 1):  # and those along the gables
        a, b = RIDGE - REACH + 0.02, RIDGE + REACH - 0.02
        edge = [(a, EAVE - 0.13), (RIDGE, roof.top - 0.14), (b, EAVE - 0.13)]
        edge += [(b, EAVE + 0.05), (RIDGE, roof.top + 0.04), (a, EAVE + 0.05)]
        x0, x1 = sorted((s * (half - 0.08), s * (half + 0.02)))
        p.side("navy", edge, x0, x1, 0.012)
    roof.bar(p, "tile", width / 2 + 0.02, 0.15, 0.1)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(HOUSES)[0]] if "--variant" in sys.argv else list(HOUSES):
        build(name, out, blend)
