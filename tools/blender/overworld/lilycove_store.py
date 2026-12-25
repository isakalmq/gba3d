"""Lilycove's Department Store: a tall pale blue building with arched windows and striped awnings.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/lilycove_store.py \
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/lilycove_store.glb

Read off the Lilycove tileset (0x2d6-0x30f, nine tiles by seven), whose sun stands in the north west. The
wall's stripes and dashes, the squares down its corners, the golden ball over the way in and the rays
round it throw no shadow: they are all painted on. The arched windows are pale along their right
and lower sides, so they are sunk in. The awnings and the canopy have a shadow below them and stand
out, and so does the wall's foot, in two steps. The canopy's top is pale, its front is
darker and carries a yellow sign with a row of lamps. The door's two middle panes slide apart, behind
the narrow ones beside them.

The drawing runs out of the top of the map, so the roof is made up: flat behind a parapet, with the
house over the stairs that lead up to it. The wall is lower than the drawing's: two rows of
arched windows closer together, so that the roof stays below the game's camera.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

NAME = "lilycove_store"
COLOURS = {
    "wall": "#bdcde6",
    "stripe": "#a3b8df",
    "pale": "#dfe7ef",
    "base": "#a9bde1",
    "navy": "#414a6a",
    "slate": "#83838b",
    "deck": "#c3c8d2",
    "orange": "#f3a26e",
    "white": "#f6f6f8",
    "frame": "#ee9473",
    "gold": "#d3a357",
    "sign": "#e2d288",
    "lamp": "#d08a45",
}
END, FRONT, BACK, TOP = 4.4, -1.28, 5.2, 7.3  # the walls' faces and the roof's height
RIM, WIDE = 0.35, 0.28  # the parapet's height and width
WINDOWS = [(-2.5, 3.35), (2.5, 3.35), (-2.5, 5.35), (0.0, 5.35), (2.5, 5.35)]  # their middles and sills
ARCH = (0.72, 1.3)  # a window's width and height
STALLS = (-3.5, -2.5, 2.5, 3.5)  # the windows under the awnings
SHOP = (0.62, 0.88, 1.78)  # their width, sill and top
EMBLEM = (4.0, 0.5)  # the ball's height and radius
WAY_IN = (0.86, 1.95)  # half the width of the glass front, and its height
DOOR = 0.5  # half the width of the part that opens
FOOT = 0.6
PAINT = 0.008


def arched(w, tall, steps=8):
    r = w / 2
    turns = [math.pi * i / steps for i in range(steps + 1)]
    return [(-r, 0), (r, 0)] + [(r * math.cos(t), tall - r + r * math.sin(t)) for t in turns]


def walls(p):
    p.shell = p.box("wall", (-END, FRONT, 0), (END, BACK, TOP))
    for x, z in WINDOWS:
        window(p, x, z)
    for x in STALLS:
        shop_window(p, x)
    w, top = WAY_IN
    p.recess([p.shell], "navy", [(-w, -0.1), (w, -0.1), (w, top), (-w, top)], (0, FRONT, 0), 0.2)
    kit.cut(p.shell, (-DOOR, FRONT - 0.5, -0.2), (DOOR, FRONT + 1.1, top - 0.06), p.mat("inside"))
    for out, z0, z1 in ((0.1, 0, FOOT / 2), (0.06, FOOT / 2, FOOT)):  # the foot, in two steps
        for a, b in ((-END - out, -w - 0.08), (w + 0.08, END + out)):
            p.box("base", (a, FRONT - out, z0), (b, FRONT + 0.05, z1), 0.02)
        for s in (-1, 1):
            x0, x1 = sorted((s * (END - 0.05), s * (END + out)))
            p.box("base", (x0, FRONT, z0), (x1, BACK, z1), 0.02)
        p.box("base", (-END - out, BACK - 0.05, z0), (END + out, BACK + out, z1), 0.02)


def stripes(p):
    """The paint on the walls: two lines and a run of dashes to every half tile, and squares down the
    corners. The front leaves room for its windows, the ball and the canopy."""
    taken = [(x - 0.5, x + 0.5, z - 0.16, z + ARCH[1] + 0.1) for x, z in WINDOWS]
    taken += [(x - 0.46, x + 0.46, 0, 2.62) for x in STALLS]
    taken += [(-1.04, 1.04, 0, 2.62), (-0.98, 0.98, EMBLEM[0] - 0.72, EMBLEM[0] + 0.72)]
    z0, z1 = FOOT, TOP - 0.1
    marks = []

    def mark(at, x0, x1, a, b, gaps):
        spans = [(a, b)]
        for g0, g1, low, high in gaps:
            if x1 > g0 and x0 < g1:
                spans = [s for u, v in spans for s in ((u, min(v, low)), (max(u, high), v)) if s[1] - s[0] > 0.05]
        marks.extend([at(x0, u), at(x1, u), at(x1, v), at(x0, v)] for u, v in spans)

    def side(at, half, gaps):
        count = int((half - 0.42) / 0.25)
        for i in range(-count, count + 1):
            x = i * 0.25
            if i % 2:
                mark(at, x - 0.155, x - 0.095, z0, z1, gaps)
                mark(at, x + 0.095, x + 0.155, z0, z1, gaps)
                for k in range(int((z1 - z0) / 0.6)):
                    z = z1 - 0.45 - 0.6 * k
                    if not any(x > g0 and x < g1 and z + 0.3 > low and z < high for g0, g1, low, high in gaps):
                        mark(at, x - 0.055, x + 0.055, z, z + 0.3, [])
        for s in (-1, 1):
            for k in range(int((z1 - z0) / 0.3)):
                z = z0 + 0.12 + 0.3 * k
                x = s * (half - 0.2)
                mark(at, x - 0.06, x + 0.06, z, z + 0.14, [])

    middle, deep = (FRONT + BACK) / 2, (BACK - FRONT) / 2
    side(lambda x, z: (x, FRONT - PAINT, z), END, taken)
    side(lambda x, z: (-x, BACK + PAINT, z), END, [])
    side(lambda x, z: (END + PAINT, middle + x, z), deep, [])
    side(lambda x, z: (-END - PAINT, middle - x, z), deep, [])
    p.paint("stripe", marks)


def window(p, x, z):
    w, tall = ARCH
    p.recess([p.shell], "navy", arched(w, tall), (x, FRONT, z), 0.15)
    p.front("glass", arched(w - 0.12, tall - 0.12), (x, FRONT + 0.11, z + 0.06), 0.05)
    p.box("navy", (x - w / 2, FRONT + 0.05, z + 0.62), (x + w / 2, FRONT + 0.12, z + 0.69))
    p.box("navy", (x - 0.045, FRONT + 0.05, z + 0.65), (x + 0.045, FRONT + 0.12, z + tall - 0.02))
    p.box("pale", (x - w / 2 - 0.05, FRONT - 0.06, z - 0.09), (x + w / 2 + 0.05, FRONT + 0.06, z), 0.015)


def shop_window(p, x):
    """A window in an orange frame, under a striped awning."""
    w, z0, z1 = SHOP
    out = [(x - w / 2 - 0.09, FOOT), (x + w / 2 + 0.09, FOOT), (x + w / 2 + 0.09, 2.1), (x - w / 2 - 0.09, 2.1)]
    frame = p.front("frame", out, (0, FRONT - 0.03, 0), 0.08, 0.01)
    hole = kit.rounded_rect(w, z1 - z0, 0.01, 1)
    p.recess([frame, p.shell], "navy", hole, (x, FRONT, (z0 + z1) / 2), 0.14)
    p.box("glass", (x - w / 2, FRONT + 0.1, z0), (x + w / 2, FRONT + 0.15, z1))
    for a, b, c, d in (
        (-w / 2, -w / 2 + 0.06, z0, z1),
        (w / 2 - 0.06, w / 2, z0, z1),
        (-w / 2, w / 2, z0, z0 + 0.06),
    ):
        p.box("navy", (x + a, FRONT + 0.03, c), (x + b, FRONT + 0.12, d))
    # the awning: sloping down to a short hanging edge, six stripes
    wide, reach = 0.44, 0.42
    profile = [(FRONT + 0.02, 2.55), (FRONT - 0.04, 2.55), (FRONT - reach, 2.16), (FRONT - reach, 1.94)]
    profile += [(FRONT - reach + 0.04, 1.94), (FRONT - reach + 0.04, 2.12), (FRONT + 0.02, 2.45)]
    for i in range(6):
        a = x - wide + 2 * wide * i / 6
        p.side("white" if i % 2 else "orange", profile[::-1], a, a + 2 * wide / 6)
    p.box("slate", (x - wide - 0.02, FRONT - 0.08, 2.53), (x + wide + 0.02, FRONT + 0.05, 2.6), 0.012)


def emblem(p):
    """The golden ball and the rays round it."""
    z, r = EMBLEM
    y = FRONT - PAINT

    def arc(r0, r1, a0, a1, steps=8):
        turns = [math.radians(a0 + (a1 - a0) * i / steps) for i in range(steps + 1)]
        return [
            [(q * math.cos(t), y, z + q * math.sin(t)) for q, t in ((r0, a), (r1, a), (r1, b), (r0, b))]
            for a, b in zip(turns, turns[1:])
        ]

    p.paint("gold", arc(0.22, r, 8, 172, 14))
    p.paint("white", arc(0.22, r, 188, 352, 14))
    p.paint("white", [[(0.15 * math.cos(math.pi * k / 6), y, z + 0.15 * math.sin(math.pi * k / 6)) for k in range(12)]])
    rays = arc(0.6, 0.68, -38, 38) + arc(0.6, 0.68, 142, 218)
    for s in (-1, 1):
        x0, x1 = sorted((s * 0.72, s * 0.96))
        rays.append([(x0, y, z - 0.045), (x1, y, z - 0.045), (x1, y, z + 0.045), (x0, y, z + 0.045)])
        for t in (-1, 1):
            c = [
                (s * 0.8 + 0.1 * math.cos(math.pi * k / 4), y, z + t * 0.42 + 0.1 * math.sin(math.pi * k / 4))
                for k in range(8)
            ]
            rays.append(c)
    p.paint("stripe", rays)


def entrance(p):
    w, top = WAY_IN
    y = FRONT + 0.05
    for s in (-1, 1):
        x0, x1 = sorted((s * w, s * (w + 0.08)))
        p.box("navy", (x0, FRONT - 0.04, 0), (x1, FRONT + 0.1, top + 0.02), 0.012)
        x0, x1 = sorted((s * (DOOR - 0.01), s * (w - 0.02)))  # the narrow pane beside the door
        p.box("glass", (x0, y + 0.01, 0.1), (x1, y + 0.05, top - 0.06))
        for a, b in ((DOOR - 0.03, DOOR + 0.035), (w - 0.05, w)):
            x0, x1 = sorted((s * a, s * b))
            p.box("navy", (x0, y, 0), (x1, y + 0.055, top - 0.05))
        x0, x1 = sorted((s * DOOR, s * w))
        p.box("navy", (x0, y, 0), (x1, y + 0.055, 0.1))
    p.box("navy", (-w, y, top - 0.09), (w, y + 0.055, top))
    p.box("slate", (-w, FRONT - 0.1, 0), (w, FRONT + 1.1, 0.03))
    half, reach, z0, z1 = 1.02, 0.46, top + 0.02, top + 0.58  # the canopy
    p.box("navy", (-half, FRONT - reach, z0), (half, FRONT + 0.05, z0 + 0.07), 0.012)
    p.box("base", (-half, FRONT - reach, z0 + 0.06), (half, FRONT + 0.05, z1 - 0.06), 0.012)
    p.box("pale", (-half - 0.03, FRONT - reach - 0.03, z1 - 0.07), (half + 0.03, FRONT + 0.05, z1), 0.02)
    p.box("sign", (-0.84, FRONT - reach - 0.025, z0 + 0.14), (0.84, FRONT - reach + 0.05, z0 + 0.4), 0.01)
    for i in range(9):
        x = (i - 4) * 0.19
        p.box("lamp", (x - 0.035, FRONT - reach - 0.045, z0 + 0.18), (x + 0.035, FRONT - reach, z0 + 0.25), 0.012)


def panes(p):
    """The two sliding panes, each behind the narrow one on its side once it is open."""
    fixed, leaves = p.take(), []
    y, top = FRONT + 0.125, WAY_IN[1] - 0.07
    for s, motion in ((-1, "slide_left"), (1, "slide_right")):
        x0, x1 = sorted((s * 0.006, s * DOOR))
        p.box("glass", (x0, y, 0.04), (x1, y + 0.04, top))
        for a, b in ((0.006, 0.06), (DOOR - 0.04, DOOR)):
            u0, u1 = sorted((s * a, s * b))
            p.box("slate", (u0, y - 0.012, 0.04), (u1, y + 0.02, top))
        for z0, z1 in ((0.04, 0.12), (top - 0.06, top)):
            p.box("slate", (x0, y - 0.01, z0), (x1, y + 0.02, z1))
        leaves.append(kit.door_leaf(p.take(), motion, (s * DOOR, y, 0)))
    p.made = fixed
    return leaves


def roof(p):
    out = 0.07
    x, y0, y1 = END + out, FRONT - out, BACK + out
    p.box("slate", (-x + 0.03, y0 + 0.03, TOP - 0.16), (x - 0.03, y1 - 0.03, TOP - 0.06), 0.015)
    top = TOP + RIM
    for lo, hi in (
        ((-x, y0), (x, y0 + WIDE)),
        ((-x, y1 - WIDE), (x, y1)),
        ((-x, y0 + WIDE - 0.02), (-x + WIDE, y1 - WIDE + 0.02)),
        ((x - WIDE, y0 + WIDE - 0.02), (x, y1 - WIDE + 0.02)),
    ):
        p.box("pale", (*lo, TOP - 0.08), (*hi, top), 0.03)
    p.box("deck", (-END, FRONT, TOP - 0.05), (END, BACK, TOP + 0.02))
    # the house over the stairs, with a door of its own
    hx0, hx1, hy0, hy1, hz = 1.4, 3.6, 2.9, 4.5, TOP + 1.05
    p.box("wall", (hx0, hy0, TOP), (hx1, hy1, hz))
    p.box("pale", (hx0 - 0.08, hy0 - 0.08, hz - 0.02), (hx1 + 0.08, hy1 + 0.08, hz + 0.1), 0.02)
    p.box("navy", (hx0 + 0.3, hy0 - 0.012, TOP), (hx0 + 0.95, hy0 + 0.05, hz - 0.15))
    p.box("stripe", (hx0 + 0.36, hy0 - 0.02, TOP + 0.04), (hx0 + 0.89, hy0 + 0.05, hz - 0.21))


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(
        kit.Palette(NAME, COLOURS, rough=0.65),
        glass=kit.material("glass", base="#73bdf6", rough=0.2),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    walls(p)
    stripes(p)
    emblem(p)
    entrance(p)
    leaves = panes(p)
    roof(p)
    store = kit.join(p.take(), NAME)
    kit.apply_transforms(store)
    kit.export([store, *leaves], NAME, out, blend)
