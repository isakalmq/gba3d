"""Trainer Hill on Route 111: the hall behind the rocks and the gate in the cliff below it.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/trainer_hill.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/trainer_hill.glb and trainer_hill_gate.glb.

Read off the Mauville tileset (0x39d-0x3fd), 16 px a tile, whose sun stands in the north west:

- The hall's roof is one white slab, wide and with a point to the south and one to the north. Its pale floor
  lies in it, below the rim: the line inside the rim is dark along the top. Two green panels with the Poké
  Ball are paint, and the hexagon between them stands on the floor, a dark side below it, with a pyramid of
  six faces. The two tones of each face pair are the light.
- The wall follows the roof: flat bays at the sides, then two that slant out to a pillar under the point.
  The windows of the slanting bays look slanted for that reason only. The narrow posts are pale on one side
  and dark on the other, so they are round. The windows' stripes are reflections.
- The foot of the hall is behind the rocks and its back in the cliff, so both are made up.
- The gate has cut upper corners. The band along the top is its upper side, so it stands out of the
  cliff. The Poké Ball over the opening has no shadow: paint. The game never closes it.

Units are tiles and the front faces -Y. The hall's origin is on the ground in the middle of its southern
row, the gate's the middle of its opening's tile.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "white": "#f4f7fa",
    "panel": "#dee6ee",
    "fascia": "#a4b4c5",
    "floor": "#eed5cd",
    "teal": "#62c5b4",
    "pale": "#93dfcd",
    "deep": "#4a9483",
    "dark": "#34705f",
    "sill": "#a4a4ac",
}
SIDE, FOLD, POINT = 2.46, 1.375, 0.7  # half the roof's width, where its points begin, and how far they reach
FRONT, BACK = 0.07, 2.45  # the y of its straight edges
EAVE, ROOF = 2.75, 3.12  # the heights of its lower and its upper side
RIM = 0.25  # the rim's width
FLOOR = ROOF - 0.09
WALL = 0.13  # how far the wall stands back under the roof
MIDDLE = (FRONT + BACK) / 2
HEXAGON = [(0, -1.03), (0.97, -0.6), (0.97, 0.6), (0, 1.03), (-0.97, 0.6), (-0.97, -0.6)]
GATE = (0.76, 0.24)  # half its width, and how much its corners are cut
GATE_TOP, GATE_FRONT, GATE_BACK = 2.12, -0.34, 0.75
DOOR, DOOR_TOP, INSIDE = 0.5, 1.5, 0.5


def inset(points, by):
    """A counter-clockwise outline drawn in by `by` on every side."""
    lines = []
    for (ax, ay), (bx, by_) in zip(points, points[1:] + points[:1]):
        size = math.hypot(bx - ax, by_ - ay)
        ux, uy = (bx - ax) / size, (by_ - ay) / size
        lines.append((ax - uy * by, ay + ux * by, ux, uy))
    out = []
    for (px, py, ux, uy), (qx, qy, vx, vy) in zip(lines[-1:] + lines[:-1], lines):
        t = ((qx - px) * vy - (qy - py) * vx) / (ux * vy - uy * vx)
        out.append((px + ux * t, py + uy * t))
    return out


def ball(p, x, y, z, r, upper, lower, field, up):
    """The Poké Ball as paint: two halves, the band between them in the colour below, and its button. `up`
    turns a point (across, up) of it into space."""
    band = 0.16 * r

    def half(sign):
        a0 = math.asin(band / r)
        points = [
            (r * math.cos(a), sign * r * math.sin(a)) for a in (a0 + (math.pi - 2 * a0) * k / 12 for k in range(13))
        ]
        return points[::sign]

    def disc(radius):
        return [(radius * math.cos(math.tau * k / 16), radius * math.sin(math.tau * k / 16)) for k in range(16)]

    marks = ((upper, half(1), 0), (lower, half(-1), 0), (field, disc(0.44 * r), 0.004), (lower, disc(0.27 * r), 0.008))
    for colour, points, off in marks:
        p.paint(colour, [[up(x + u, y + v, z + off) for u, v in points]])


def roof(p):
    outline = [(-SIDE, FRONT), (-FOLD, FRONT), (0, FRONT - POINT), (FOLD, FRONT), (SIDE, FRONT)]
    outline += [(x, 2 * MIDDLE - y) for x, y in reversed(outline)]
    p.plan("fascia", inset(outline, 0.05), EAVE - 0.12, EAVE + 0.02)
    slab = p.plan("white", outline, EAVE, ROOF)
    kit.carve(slab, kit.extrude("floor", inset(outline, RIM), 0.4, "XY", (0, 0, FLOOR), p.mat("floor")))
    kit.add_bevel(slab, 0.02, 1)
    # the painted panels: green, a white line, and paler green with the Poké Ball
    for s in (-1, 1):
        for colour, x0, x1, half, z in (
            ("teal", 0.9, 2.06, 0.62, 0.004),
            ("white", 0.9, 1.94, 0.5, 0.007),
            ("pale", 0.9, 1.885, 0.445, 0.010),
        ):
            a, b = sorted((s * x0, s * x1))
            y0, y1, up = MIDDLE - half, MIDDLE + half, FLOOR + z
            p.paint(colour, [[(a, y0, up), (b, y0, up), (b, y1, up), (a, y1, up)]])
        ball(p, s * 1.44, MIDDLE, FLOOR + 0.013, 0.26, "floor", "white", "pale", lambda x, y, z: (x, y, z))
    # the hexagon, a white line along its edge, and the pyramid
    hexagon = [(x, MIDDLE + y) for x, y in HEXAGON]
    top = FLOOR + 0.3
    p.plan("teal", hexagon, FLOOR - 0.02, top, 0.015)
    p.plan("white", inset(hexagon, 0.1), top - 0.01, top + 0.012)
    foot, tip = inset(hexagon, 0.15), 0.07
    rings = [(foot, top), (foot, top + 0.03), ([(x * tip, MIDDLE + (y - MIDDLE) * tip) for x, y in foot], top + 0.62)]
    p.loft("glass", [[(x, y, z) for x, y in ring] for ring, z in rings])
    p.box("white", (-0.07, MIDDLE - 0.07, top + 0.56), (0.07, MIDDLE + 0.07, top + 0.65), 0.015)


def hall(p):
    side, fold, y0 = 2.33, 1.32, FRONT + WALL
    tip = y0 - POINT * 0.96
    front = [(-side, y0), (-fold, y0), (0, tip), (fold, y0), (side, y0)]
    top = EAVE - 0.05
    body = p.plan("teal", [*front, (side, BACK - WALL), (-side, BACK - WALL)], -0.1, top)
    rows = [0.25 + 0.5 * k for k in range(4)]
    size = math.hypot(fold, y0 - tip)

    def bay(s, along, out, z):
        """A point of a slanting bay: how far from the pillar, how far out of the wall, and its height."""
        ux, uy = s * fold / size, (y0 - tip) / size
        return (ux * along + s * uy * out, tip + uy * along - abs(ux) * out, z)

    def slab(s, colour, a, b, z0, z1, out, back):
        corners = [bay(s, a, out, 0), bay(s, b, out, 0), bay(s, b, -back, 0), bay(s, a, -back, 0)]
        corners = corners if s > 0 else corners[::-1]
        return p.loft(colour, [[(x, y, z) for x, y, _ in corners] for z in (z0, z1)])

    for s in (-1, 1):
        # the white part of the flat bay, its windows and the posts on both sides of it
        a, b = sorted((s * 1.34, s * 2.03))
        white = p.box("panel", (a, y0 - 0.1, -0.1), (b, y0 + 0.2, top))
        middle = (a + b) / 2
        for z in rows:
            kit.cut(white, (middle - 0.19, y0 - 0.2, z), (middle + 0.19, y0 + 0.1, z + 0.31), p.mat("panel"))
            p.box("window", (middle - 0.2, y0 - 0.005, z - 0.01), (middle + 0.2, y0 + 0.03, z + 0.32))
        for x, r in ((2.17, 0.13), (1.19, 0.16)):
            y = y0 - 0.02 if x > fold else y0 - 0.05
            p.lathe("pale", [(0, -0.1), (r, -0.1), (r, top), (0, top)], (s * x, y, 0), 16)
        # the slanting bay: a white strip with wide low windows across it
        near, far = 0.36, 1.12
        for z in rows:
            low = z + 0.02
            holes = [bay(s, at, out, 0) for at, out in ((near, 0.2), (far, 0.2), (far, -0.1), (near, -0.1))]
            holes = holes if s > 0 else holes[::-1]
            hole = [[(x, y, h) for x, y, _ in holes] for h in (low, low + 0.27)]
            cut = kit.Parts(p.palette).loft("dark", hole)
            kit.carve(body, cut)
            slab(s, "window", near + 0.03, far - 0.03, low + 0.03, low + 0.24, -0.08, 0.11)
        ends = [0.0] + [v for z in rows for v in (z + 0.02, z + 0.29)] + [top]
        for z0, z1 in zip(ends[::2], ends[1::2]):
            slab(s, "white", 0.62, 0.86, z0, z1, 0.012, 0.02)
    # the pillar under the roof's point
    wide = 0.27
    outer = [bay(s, wide, 0.05, 0)[:2] for s in (-1, 1)]
    fold_out = tip - 0.05 * size / fold
    p.plan("pale", [outer[0], (0, fold_out), outer[1], (0.1, tip + 0.3), (-0.1, tip + 0.3)], -0.1, top)


def gate(p):
    half, cut = GATE
    shape = [(-half, -0.1), (half, -0.1), (half, GATE_TOP - cut), (half - cut, GATE_TOP), (cut - half, GATE_TOP)]
    shape.append((-half, GATE_TOP - cut))
    solid = p.front("teal", shape, (0, GATE_FRONT, 0), GATE_BACK - GATE_FRONT)
    # its front is a darker panel inside a narrow frame
    panel = inset(shape, 0.07)
    panel[0], panel[1] = (panel[0][0], -0.2), (panel[1][0], -0.2)
    p.recess([solid], "deep", panel, (0, GATE_FRONT, 0), 0.035)
    face = GATE_FRONT + 0.035
    kit.cut(solid, (-DOOR, face - 0.2, 0.03), (DOOR, face + INSIDE, DOOR_TOP), p.mat("inside"))
    kit.add_bevel(solid, 0.014, 1)
    for s in (-1, 1):
        a, b = sorted((s * (DOOR - 0.045), s * (DOOR + 0.02)))
        p.box("dark", (a, face + 0.08, 0), (b, face + 0.18, DOOR_TOP + 0.01))
    p.box("dark", (-DOOR + 0.045, face + 0.08, DOOR_TOP - 0.045), (DOOR - 0.045, face + 0.18, DOOR_TOP + 0.01))
    p.box("sill", (-DOOR + 0.04, face - 0.02, -0.05), (DOOR - 0.04, face + 0.3, 0.05), 0.012)
    ball(p, 0, 1.76, 0, 0.18, "teal", "teal", "deep", lambda x, z, off: (x, face - 0.006 - off, z))


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    inside = kit.material("inside", kit.DOOR_INSIDE, 0.9)
    for name, make in (("trainer_hill", hall), ("trainer_hill_gate", gate)):
        glass = dict(glass=kit.glass("#7bd2bf"), window=kit.glass("#7bbffa")) if make is hall else dict(inside=inside)
        p = kit.Parts(kit.Palette(name, COLOURS, rough=0.7), **glass)
        make(p)
        if make is hall:
            roof(p)
        model = kit.join(p.take(), name)
        kit.apply_transforms(model)
        kit.export([model], name, out, blend)


main()
