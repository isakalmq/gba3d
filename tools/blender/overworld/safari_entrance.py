"""The Safari Zone's entrance on Route 121: a low, deep hall with a flat roof and grass painted round its foot.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/safari_entrance.py \\
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/safari_entrance.glb

Read off the Lilycove tileset (0x324-0x345, five tiles by six), whose sun stands in the north west:

- The roof is one slab, pale on top with a darker front. The line inside its rim is dark along the left, so
  its floor lies lower than the rim. The net of diamonds on the floor is paint.
- The grass along the foot of the wall is inside the building's outline and throws no shadow, and so are
  the squares at the corners and the ribs over the door: all paint.
- The windows have a pale line on the right and below, so they are sunk in.
- The canopy's pale top gets narrower towards the front, and so do its sides: its faces slope.
- The door's two middle panes slide apart (door_anims/safari_zone.png). Each has half of a pale Poké Ball on
  it. The bands at the foot of the glass are reflections.

The drawing runs out of the top of the map, so the roof's northern rim is made up.

Units are tiles and the front faces -Y. The origin is on the ground in the middle of its southern row.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

NAME = "safari_entrance"
COLOURS = {
    "roof": "#dedeb4",
    "wall": "#c3c3a1",
    "mark": "#a49c83",
    "net": "#c6c69f",
    "cream": "#eeeed8",
    "olive": "#83835a",
    "navy": "#414a6a",
    "grass": "#41b483",
    "deep": "#18946a",
    "sign": "#73c5a4",
    "step": "#8d8d7c",
}
END, FRONT, BACK = 2.38, -0.36, 5.38  # the walls' faces
EAVE, TOP, FLOOR = 2.4, 2.78, 2.66  # the roof's lower side, its rim and its floor
OUT, RIM = 0.08, 0.24  # how far the roof reaches out, and its rim's width
WINDOW = (1.5, 0.76, 1.14, 2.08)  # the windows' middle, width, sill and top
WAY_IN = (0.87, 1.42)  # half the glass front's width, and its height
DOOR = 0.5  # half the width of the part that opens
BALL = (0.74, 0.31)  # the height of the Poké Ball on the panes and its radius
PAINT = 0.008


def roof(p):
    x, y0, y1 = END + OUT, FRONT - OUT, BACK + OUT
    slab = p.box("roof", (-x, y0, EAVE), (x, y1, TOP))
    kit.cut(slab, (-x + RIM, y0 + RIM, FLOOR), (x - RIM, y1 - RIM, TOP + 0.2), p.mat("roof"))
    kit.add_bevel(slab, 0.025, 2)
    # the darker front of the slab, a band all round it
    low, high = EAVE + 0.02, TOP - 0.07
    for a, b in (((-x, y0), (x, y0)), ((x, y0), (x, y1)), ((x, y1), (-x, y1)), ((-x, y1), (-x, y0))):
        (ax, ay), (bx, by) = a, b
        size = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / size, (by - ay) / size
        ax, ay, bx, by = ax + ux * 0.03, ay + uy * 0.03, bx - ux * 0.03, by - uy * 0.03
        ox, oy = uy * PAINT, -ux * PAINT
        p.paint("mark", [[(px + ox, py + oy, z) for px, py, z in corners(ax, ay, bx, by, low, high)]])
    # the net: lines both ways across the floor, clipped to it
    fx, fy0, fy1 = x - RIM, y0 + RIM, y1 - RIM
    half, lines = 0.028, []
    for way, z in ((1, FLOOR + 0.004), (-1, FLOOR + 0.007)):  # apart where they cross
        count = int((fx + fy1 - fy0) / 0.5) + 2
        for k in range(-count, count + 1):
            # y = fy0 + way * x + c
            c = 0.25 + 0.5 * k
            ends = sorted((v - c) * way for v in (0.0, fy1 - fy0))
            a, b = max(-fx, ends[0]), min(fx, ends[1])
            if b - a < 0.1:
                continue
            q = [(a, fy0 + way * a + c), (b, fy0 + way * b + c)]
            off = half * math.sqrt(0.5)
            nx, ny = -way * off, off
            lines.append(
                [(px + s * nx, py + s * ny, z) for (px, py), s in ((q[0], -1), (q[1], -1), (q[1], 1), (q[0], 1))]
            )
    p.paint("net", lines)


def corners(ax, ay, bx, by, low, high):
    return [(ax, ay, low), (bx, by, low), (bx, by, high), (ax, ay, high)]


def walls(p):
    p.shell = p.box("wall", (-END, FRONT, -0.1), (END, BACK, EAVE + 0.05))
    middle, wide, sill, top = WINDOW
    for x in (-middle, middle):
        w, h = wide / 2, top - sill
        p.recess([p.shell], "navy", kit.rounded_rect(wide, h, 0.01, 1), (x, FRONT, sill + h / 2), 0.14)
        p.box("glass", (x - w + 0.08, FRONT + 0.1, sill + 0.08), (x + w - 0.08, FRONT + 0.15, top - 0.08))
        for x0, x1, z0, z1 in (
            (x - w, x - w + 0.09, sill, top),
            (x + w - 0.09, x + w, sill, top),
            (x - w, x + w, sill, sill + 0.09),
            (x - w, x + w, top - 0.09, top),
            (x - w, x + w, sill + h / 2 - 0.03, sill + h / 2 + 0.03),
        ):
            p.box("navy", (x0, FRONT + 0.06, z0), (x1, FRONT + 0.14, z1))
        p.box("roof", (x - w * 0.8, FRONT - 0.04, sill - 0.12), (x + w * 0.8, FRONT + 0.03, sill - 0.01), 0.012)
    w, top = WAY_IN
    p.recess([p.shell], "navy", [(-w, -0.2), (w, -0.2), (w, top), (-w, top)], (0, FRONT, 0), 0.2)
    kit.cut(p.shell, (-DOOR, FRONT - 0.5, -0.2), (DOOR, FRONT + 1.1, top - 0.06), p.mat("inside"))


def marks(p):
    """The paint on the walls: the grass, the squares at the corners and the ribs over the canopy."""
    faces = (
        (lambda x, off, z: (x, FRONT - off, z), END, WAY_IN[0]),
        (lambda x, off, z: (-x, BACK + off, z), END, 0),
        (lambda x, off, z: (END + off, (FRONT + BACK) / 2 + x, z), (BACK - FRONT) / 2, 0),
        (lambda x, off, z: (-END - off, (FRONT + BACK) / 2 - x, z), (BACK - FRONT) / 2, 0),
    )
    for at, half, gap in faces:
        spans = [(-half, -gap), (gap, half)] if gap else [(-half, half)]
        for colour, low, high, off, shift in (("grass", 0.44, 0.72, PAINT, 0), ("deep", 0.14, 0.38, 2 * PAINT, 0.5)):
            blades = []
            for a, b in spans:
                count = round((b - a) / 0.25)
                wide = (b - a) / count
                for k in range(count + (1 if shift else 0)):
                    x0, x1 = a + (k - shift) * wide, a + (k + 1 - shift) * wide
                    blades.append([at(x, off, z) for x, z in blade(x0, x1, low, high, a, b)])
            p.paint(colour, blades)
        squares = []
        for x in (-half + 0.31, half - 0.31):
            squares += [[at(x + u, PAINT, 1.12 + 0.3 * k + v) for u, v in square(0.06, 0.07)] for k in range(4)]
        p.paint("mark", squares)
    ribs = []
    for x in (-0.75, -0.25, 0.25, 0.75):
        for u, wide, z0, z1 in ((-0.16, 0.03, 1.6, EAVE), (0.16, 0.03, 1.6, EAVE), (0, 0.06, 1.99, 2.25)):
            z = (z0 + z1) / 2
            ribs.append([(x + u + a, FRONT - PAINT, z + b) for a, b in square(wide, (z1 - z0) / 2)])
    p.paint("mark", ribs)


def square(w, h):
    return [(-w, -h), (w, -h), (w, h), (-w, h)]


def blade(x0, x1, low, high, a, b):
    """One blade of the painted grass, with a blunt tip, cut off at `a` and `b`."""
    middle, r = (x0 + x1) / 2, (x1 - x0) / 2
    points = [(x0, 0.0), (x1, 0.0), (x1, low)]
    for u, v in ((0.62, 0.45), (0.3, 0.88), (0.1, 1.0), (-0.1, 1.0), (-0.3, 0.88), (-0.62, 0.45)):
        points.append((middle + u * r, low + v * (high - low)))
    points.append((x0, low))
    if x0 < a - 1e-6:  # its right half
        points = [(a, 0.0), *points[1:6], (a, high)]
    elif x1 > b + 1e-6:  # its left half
        points = [points[0], (b, 0.0), (b, high), *points[6:]]
    return points


def entrance(p):
    w, top = WAY_IN
    y = FRONT + 0.08
    for s in (-1, 1):
        x0, x1 = sorted((s * (DOOR - 0.01), s * (w - 0.02)))  # the narrow pane beside the door
        p.box("glass", (x0, y + 0.01, 0.06), (x1, y + 0.05, top - 0.06))
        for a, b in ((DOOR - 0.03, DOOR + 0.05), (w - 0.09, w)):
            x0, x1 = sorted((s * a, s * b))
            p.box("navy", (x0, y - 0.02, 0), (x1, y + 0.055, top - 0.03))
        x0, x1 = sorted((s * DOOR, s * w))
        p.box("navy", (x0, y - 0.01, 0), (x1, y + 0.055, 0.08))
    p.box("navy", (-w, y - 0.02, top - 0.09), (w, y + 0.055, top))
    p.box("step", (-w, FRONT - 0.06, -0.05), (w, FRONT + 1.1, 0.03), 0.012)
    # the canopy, whose upper side and ends slope to a smaller front
    reach = 0.3
    back = [(-1.0, 1.44), (1.0, 1.44), (1.0, 1.88), (-1.0, 1.88)]
    front = [(-0.84, 1.44), (0.84, 1.44), (0.84, 1.74), (-0.84, 1.74)]
    hood = p.loft("cream", [[(x, FRONT + 0.03, z) for x, z in back], [(x, FRONT - reach, z) for x, z in front]])
    kit.add_bevel(hood, 0.02, 2)
    face = FRONT - reach
    p.paint("mark", [[(x, face - 0.004, 1.59 + z) for x, z in square(0.8, 0.115)]])
    p.paint("sign", [[(x, face - 0.008, 1.59 + z) for x, z in square(0.74, 0.055)]])


def panes(p):
    """The two sliding panes, each behind the narrow one on its side once it is open."""
    fixed, leaves = p.take(), []
    y, top = FRONT + 0.15, WAY_IN[1] - 0.07
    z, r = BALL
    for s, motion in ((-1, "slide_left"), (1, "slide_right")):
        x0, x1 = sorted((s * 0.004, s * DOOR))
        p.box("glass", (x0, y, 0.04), (x1, y + 0.04, top))
        for colour, a, b in (("olive", 0.004, 0.05), ("navy", DOOR - 0.04, DOOR)):
            u0, u1 = sorted((s * a, s * b))
            p.box(colour, (u0, y - 0.012, 0.04), (u1, y + 0.03, top))
        for z0, z1 in ((0.04, 0.1), (top - 0.05, top)):
            p.box("navy", (x0, y - 0.01, z0), (x1, y + 0.02, z1))
        # its half of the ball: a piece above the open band and one below, and half the button
        for up in (1, -1):
            a0 = math.asin(0.07 / r)
            arc = [a0 + (math.pi / 2 - a0) * k / 7 for k in range(8)]
            quarter = [(0.05, 0.07)] + [(max(0.05, r * math.cos(a)), r * math.sin(a)) for a in arc]
            quarter = [(s * u, up * v) for u, v in quarter][:: s * up]
            p.front("cream", quarter, (0, y - 0.014, z), 0.02)
        button = [(0.1 * math.sin(math.pi * k / 8), -0.1 * math.cos(math.pi * k / 8)) for k in range(9)]
        p.front("olive", [(s * max(0.004, u), v) for u, v in button][::s], (0, y - 0.022, z), 0.03)
        leaves.append(kit.door_leaf(p.take(), motion, (s * DOOR, y, 0)))
    p.made = fixed
    return leaves


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(
        kit.Palette(NAME, COLOURS, rough=0.7),
        glass=kit.glass("#73bdf6"),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    walls(p)
    marks(p)
    entrance(p)
    leaves = panes(p)
    roof(p)
    hall = kit.join(p.take(), NAME)
    kit.apply_transforms(hall)
    kit.export([hall, *leaves], NAME, out, blend)
