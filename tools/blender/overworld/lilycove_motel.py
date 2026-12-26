"""The Cove Lily Motel: an inn of logs and plaster, with a second, smaller roof over the first.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/lilycove_motel.py \
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/lilycove_motel.glb

Read off the Lilycove tileset (0x28e and 0x293-0x2bf, six tiles by four and two more half rows of roof),
whose sun stands in the north west. Both roofs are one straw yellow, pale past the ridge for the sun:
broad rows with a pale left edge, which are round, over deeper ones tied with a cord, whose dark
stitches are painted. Along each ridge lies a log, pale on top and dark below, with a ring near each end.
The upper roof throws a shadow on the lower one and stands on a low blue wall. The three
thick posts have a pale left side and a dark right one, so they are round; the marks of their bark
have no shadow. The beam between two dark lines on the wall stands out, the zigzags on the plaster and the
blue strip along its foot are painted. The door is boards with dark joints.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge.
"""

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "interior"), str(HERE)]
import kit  # noqa: E402
from lilycove_house import Gable  # noqa: E402

NAME = "lilycove_motel"
COLOURS = {
    "cover": "#dcbc74",
    "straw": "#c08f4a",
    "stitch": "#6d5a52",
    "log": kit.wood("#e6d28e"),
    "ring": "#f4ecc4",
    "slate": "#62627b",
    "navy": "#414a6a",
    "post": kit.wood("#d9b76c"),
    "bark": kit.wood("#e4cd88"),
    "wall": "#bdcde6",
    "strip": "#9cb4de",
    "zigzag": "#e9eff5",
    "door": kit.wood("#cf9f56"),
    "stone": "#83838b",
    "steel": "#dfe6f2",
}
FRONT, BACK, END = -1.22, 0.62, 2.84  # the walls' faces
RIDGE = -0.3
LOWER = Gable(RIDGE, 2.8, 1.12, 0.55)
UPPER = Gable(RIDGE, 4.45, 1.1, 0.55)
WIDE = (2.95, 1.94)  # half the length of the two roofs
STOREY = (1.78, -0.92, 0.32)  # the wall between them: half its width, its front and its back
FOOTING, STRIP = 0.08, 0.62
POSTS = (-2.25, -0.75, 2.25)
DOOR = (-1.5, 0.9, 1.95)  # its middle, its width and its height
WINDOWS = (0.25, 1.25)
INSIDE = 1.0
SET = 0.1
PAINT = 0.01


def walls(p):
    gable = [(FRONT, 0), (BACK, 0)] + [(y, LOWER.under(y, 0.06)) for y in (BACK, RIDGE, FRONT)]
    shell = p.side("wall", gable, -END, END)
    x, w, top = DOOR
    d0, d1 = x - w / 2, x + w / 2
    kit.cut(shell, (d0, FRONT - 0.5, -0.2), (d1, FRONT + INSIDE, top), p.mat("inside"))
    for wx in WINDOWS:
        window(p, shell, wx)
    for colour, off, z0, z1 in (("strip", PAINT, FOOTING, STRIP), ("navy", 0.03, 0, FOOTING)):
        for x0, x1 in ((-END - off, d0 - 0.05), (d1 + 0.05, END + off)):
            p.box(colour, (x0, FRONT - off, z0), (x1, FRONT + 0.05, z1))
        for s in (-1, 1):
            x0, x1 = sorted((s * (END - 0.05), s * (END + off)))
            p.box(colour, (x0, FRONT + 0.05, z0), (x1, BACK - 0.05, z1))
        p.box(colour, (-END - off, BACK - 0.05, z0), (END + off, BACK + off, z1))
    zigzags(p)
    # the beam over the windows, between two dark lines
    for a, b in ((-END, -2.4), (-0.6, 2.1), (2.4, END)):
        p.box("slate", (a, FRONT - 0.02, 2.14), (b, FRONT + 0.05, 2.36))
        p.box("post", (a, FRONT - 0.05, 2.19), (b, FRONT + 0.05, 2.31), 0.012)
    p.box("slate", (-END - 0.02, FRONT - 0.05, 2.56), (END + 0.02, FRONT + 0.05, LOWER.under(FRONT, 0.03)))
    p.box("slate", (-END - 0.02, BACK - 0.05, 2.56), (END + 0.02, BACK + 0.05, LOWER.under(BACK, 0.03)))
    for s in (-1, 1):  # slim posts at the corners
        for y in (FRONT + 0.03, BACK - 0.03):
            p.lathe("post", [(0, 0), (0.1, 0), (0.1, 2.62), (0, 2.62)], (s * (END - 0.03), y, 0), 12)
    for x in POSTS:
        post(p, x)


def zigzags(p):
    """Three white waves painted on the plaster, between the posts and round the windows."""
    y, step = FRONT - PAINT, 0.125
    marks = []
    free = [(-0.5, WINDOWS[0] - 0.29), (WINDOWS[0] + 0.29, WINDOWS[1] - 0.29), (WINDOWS[1] + 0.29, 2.03)]
    for z in (1.10, 1.45, 1.80):
        for x0, x1 in free:
            count = max(2, round((x1 - x0) / step))
            points = [(x0 + (x1 - x0) * i / count, z + (0.07 if i % 2 else -0.07)) for i in range(count + 1)]
            for (a, u), (b, v) in zip(points, points[1:]):
                marks.append([(a, y, u - 0.06), (b, y, v - 0.06), (b, y, v + 0.06), (a, y, u + 0.06)])
    p.paint("zigzag", marks)


def post(p, x):
    """A round log with marks of bark, one row shifted against the next."""
    r, y = 0.21, FRONT - 0.07
    p.lathe("post", [(0, 0.07), (r, 0.07), (r, 2.72), (0, 2.72)], (x, y, 0), 20)
    p.lathe("navy", [(0, 0), (r + 0.03, 0), (r + 0.03, 0.07), (0, 0.07)], (x, y, 0), 20)
    marks = []
    for row in range(13):
        for turn in (-0.62, 0.0, 0.62) if row % 2 else (-0.31, 0.31, 0.93):
            a, z = turn - math.pi / 2, 0.2 + 0.19 * row
            out = r + PAINT
            for t0, t1 in ((-0.2, 0), (0, 0.2)):
                (x0, y0), (x1, y1) = ((x + out * math.cos(a + t), y + out * math.sin(a + t)) for t in (t0, t1))
                marks.append([(x0, y0, z), (x1, y1, z), (x1, y1, z + 0.1), (x0, y0, z + 0.1)])
    p.paint("bark", marks)


def window(p, shell, x):
    w, z0, z1 = 0.46, 1.08, 1.94
    p.recess([shell], "navy", kit.rounded_rect(w, z1 - z0, 0.01, 1), (x, FRONT, (z0 + z1) / 2), SET + 0.04)
    p.box("glass", (x - w / 2, FRONT + SET, z0), (x + w / 2, FRONT + SET + 0.05, z1))
    for u0, u1, a, b in (
        (-w / 2, -w / 2 + 0.055, z0, z1),
        (w / 2 - 0.055, w / 2, z0, z1),
        (-w / 2, w / 2, z0, z0 + 0.06),
        (-w / 2, w / 2, z1 - 0.06, z1),
    ):
        p.box("navy", (x + u0, FRONT + 0.03, a), (x + u1, FRONT + SET + 0.02, b))


def doorway(p):
    x, w, top = DOOR
    for s in (-1, 1):
        x0, x1 = sorted((x + s * w / 2, x + s * (w / 2 + 0.06)))
        p.box("navy", (x0, FRONT - 0.03, 0), (x1, FRONT + 0.1, top + 0.06), 0.012)
    p.box("navy", (x - w / 2, FRONT - 0.03, top), (x + w / 2, FRONT + 0.1, top + 0.06), 0.012)
    p.box("strip", (x - w / 2 - 0.06, FRONT - 0.015, top + 0.06), (x + w / 2 + 0.06, FRONT + 0.05, 2.56))
    p.box("stone", (x - w / 2, FRONT - 0.05, 0), (x + w / 2, FRONT + INSIDE, 0.03))


def door(p):
    """Five boards with dark joints, hinged on the right as in the game's own frames."""
    x, w, top = DOOR
    fixed = p.take()
    y, left, wide = FRONT + SET, x - w / 2 + 0.005, w - 0.01
    p.box("slate", (left, y + 0.03, 0.035), (left + wide, y + 0.08, top - 0.01))
    for i in range(5):
        a = left + wide * i / 5
        p.box("door", (a + 0.018, y, 0.04), (a + wide / 5 - 0.018, y + 0.04, top - 0.015), 0.012)
    p.box("navy", (left + 0.01, y - 0.02, 0.62), (left + 0.2, y + 0.02, 0.92), 0.01)
    p.box("steel", (left + 0.03, y - 0.06, 0.69), (left + 0.15, y - 0.01, 0.85), 0.015)
    leaf = kit.door_leaf(p.take(), "swing_right", (x + w / 2 - 0.005, y, 0))
    p.made = fixed
    return leaf


def thatch(p, roof, half):
    """Round rows half a tile apart, and stitches across the deeper ones between them."""
    roof.pans(p, "straw", -half + 0.03, half - 0.03, 1, 1.0, 0)
    count = round(2 * half / 0.5)
    rows = [(i - (count - 1) / 2) * 0.5 for i in range(count)]
    for x in rows:
        roof.cover(p, "cover", x, 0.155, 1, 0.03, 0.75)
    marks = []
    for a, b in zip(rows, rows[1:]):
        x = (a + b) / 2
        for side in (-1, 1):
            n = round(roof.long / 0.19)
            for i in range(n):
                s = roof.long * (i + 0.35) / n
                t = s + 0.1
                q = [roof.at(side, u, PAINT, x + v) for u, v in ((t, -0.09), (t, -0.03), (s, 0.09), (s, 0.03))]
                marks.append(q if side < 0 else q[::-1])
    p.paint("stitch", marks)
    eave = roof.eave
    for side in (-1, 1):
        y0, y1 = sorted((roof.ridge + side * (roof.reach - 0.1), roof.ridge + side * (roof.reach - 0.02)))
        p.box("slate", (-half + 0.03, y0, eave - 0.12), (half - 0.03, y1, eave - 0.01), 0.012)
    for s in (-1, 1):
        a, b = roof.ridge - roof.reach + 0.02, roof.ridge + roof.reach - 0.02
        edge = [(a, eave - 0.13), (roof.ridge, roof.top - 0.14), (b, eave - 0.13)]
        edge += [(b, eave + 0.03), (roof.ridge, roof.top + 0.02), (a, eave + 0.03)]
        x0, x1 = sorted((s * (half - 0.08), s * (half + 0.02)))
        p.side("cover", edge, x0, x1, 0.012)
    roof.bar(p, "log", half + 0.05, 0.16, 0.1)
    for s in (-1, 1):  # a band round the log at each end, and a dark line further in
        for colour, a, b, r in (("ring", 0.0, 0.1, 0.18), ("ring", 0.15, 0.25, 0.18), ("slate", 0.36, 0.41, 0.166)):
            x0, x1 = sorted((s * (half + 0.06 - a), s * (half + 0.06 - b)))
            at = ((x0 + x1) / 2, roof.ridge, roof.top + 0.1)
            p.add(kit.cylinder("ring", r, x1 - x0, at, p.mat(colour), 14, axis="X"), 40)


def storey(p):
    """The low wall that carries the upper roof."""
    half, y0, y1 = STOREY
    gable = [(y0, 2.9), (y1, 2.9)] + [(y, UPPER.under(y, 0.06)) for y in (y1, RIDGE, y0)]
    p.side("wall", gable, -half, half)
    p.box(
        "slate",
        (-half - 0.05, y0 - 0.05, LOWER.under(y0, -0.02)),
        (half + 0.05, y1 + 0.05, LOWER.under(y0, -0.2)),
        0.01,
    )
    p.box("slate", (-half - 0.05, y0 - 0.05, 4.23), (half + 0.05, y1 + 0.05, 4.43), 0.01)
    for s in (-1, 1):
        for y in (y0, y1):
            x0, x1 = sorted((s * (half - 0.13), s * (half + 0.03)))
            p.box("post", (x0, y - 0.05, 3.0), (x1, y + 0.05, 4.3), 0.015)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(
        kit.Palette(NAME, COLOURS, rough=0.75),
        glass=kit.glass("#62acee"),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    walls(p)
    doorway(p)
    leaf = door(p)
    storey(p)
    thatch(p, LOWER, WIDE[0])
    thatch(p, UPPER, WIDE[1])
    motel = kit.join(p.take(), NAME)
    kit.apply_transforms(motel)
    kit.export([motel, leaf], NAME, out, blend)
