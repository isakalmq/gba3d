"""Mirage Tower, in the desert of Route 111: three storeys of sandstone blocks, each narrower than the
one below, under a paved top.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/mirage_tower.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/mirage_tower.glb.

Read off the Mauville tileset (0x3d8-0x3f2), 16 px a tile. The storeys are 48, 44 and 36 px wide with
rounded corners. The drawing shows the top's paving, three slabs by three with a small square one in the
middle, and the front. In front the blocks are orange brown and at the corners the colour of sand: they
are other stones, as the change follows the joints. The pale upper edges of the blocks are the light, left
to the renderer. The dark spots between the blocks are holes, sunk in, and the doorway is an
opening with a sill. The sides and the back are made up from the same blocks.

Units are tiles and the front faces -Y. The origin is the middle of the door's tile.
"""

import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "block": "#d0a462",
    "sand": "#d8b76c",
    "pale": "#eee6a4",
    "joint": "#8d8580",
    "groove": "#dccb80",
    "sill": "#acacb4",
    "frame": "#6a6a7b",
    "hole": "#4c4a5e",
}
DOOR, DOOR_TOP, INSIDE = 0.44, 1.5, 1.05
THICK = 0.14  # how thick the blocks are, on a core in the joints' colour
SINK = 0.035  # how far the joints lie in
GAP = 0.022  # half a joint's width
# Each storey: half its width, its front and its back, its corners' radius, and its foot and top
STOREYS = [
    (1.5, -0.47, 2.25, 0.62, 0.0, 1.9),
    (1.375, -0.36, 2.13, 0.58, 1.9, 3.5),
    (1.125, -0.08, 1.9, 0.52, 3.5, 4.85),
]
# Each course of a storey, from its foot: its height, the joints right of the middle as far as the brown
# blocks go (the left has the same), and where they end
COURSES = [
    [(0.8, (0.52, 1.03)), (1.1, (0.52, 0.98))],
    [(0.54, (0.36, 0.92)), (0.52, (0.0, 0.72, 0.98)), (0.54, (0.28, 0.94))],
    [(0.45, (0.42, 0.72)), (0.45, (0.28, 0.62)), (0.45, (0.16, 0.7))],
]
# The holes between the second storey's blocks: their middle, and half their width and height
HOLES = [(x, 2.32, 0.07, 0.1) for x in (-0.36, 0.36)] + [(x, 2.56, 0.08, 0.1) for x in (-0.72, 0.0, 0.72)]


class Wall:
    """A storey's outline from above, by the way along it from the middle of its front to the east."""

    def __init__(self, half, front, back, radius):
        cx, y0, y1 = half - radius, front + radius, back - radius
        self.points = [(0.0, front, 0.0, -1.0)]
        for x, y, start in ((cx, y0, -90), (cx, y1, 0), (-cx, y1, 90), (-cx, y0, 180)):
            for k in range(7):
                a = math.radians(start + 15 * k)
                self.points.append((x + radius * math.cos(a), y + radius * math.sin(a), math.cos(a), math.sin(a)))
        self.points.append((0.0, front, 0.0, -1.0))
        self.along = [0.0]
        for p, q in zip(self.points, self.points[1:]):
            self.along.append(self.along[-1] + math.dist(p[:2], q[:2]))
        self.size = self.along[-1]

    def at(self, s, inwards=0.0):
        s = min(max(s % self.size, 0.0), self.size)
        k = next(i for i in range(1, len(self.along)) if self.along[i] >= s)
        t = (s - self.along[k - 1]) / (self.along[k] - self.along[k - 1])
        x, y, nx, ny = (a + (b - a) * t for a, b in zip(self.points[k - 1], self.points[k]))
        return x - nx * inwards, y - ny * inwards

    def between(self, a, b):
        """The way from a to b, with the corners' points."""
        inner = [s + turn for turn in (-self.size, 0) for s in self.along if a + 0.02 < s + turn < b - 0.02]
        return [a, *sorted(set(inner)), b]

    def ring(self, inwards, z):
        return [(*self.at(s, inwards), z) for s in self.along[:-1]]


def block(p, colour, wall, a, b, z0, z1, out):
    way = wall.between(a + GAP, b - GAP)
    shape = [wall.at(s, -out) for s in way] + [wall.at(s, THICK) for s in reversed(way)]
    ob = p.loft(colour, [[(x, y, z) for x, y in shape] for z in (z0 + GAP, z1 - GAP)])
    kit.add_bevel(ob, 0.022, 1, angle=50)
    return ob


def storey(p, size, courses, rng):
    half, front, back, radius, z, top = size
    wall, made = Wall(half, front, back, radius), []
    p.loft("joint", [wall.ring(SINK, z - 0.05), wall.ring(SINK, top - 0.06)])
    made.append(p.made[-1])
    for high, joints in courses:
        rest = wall.size / 2 - joints[-1]
        count = round(rest / 0.72)
        shift = rng.uniform(-0.1, 0.1)
        far = [joints[-1] + rest * k / count + (shift if 0 < k < count else 0) for k in range(1, count + 1)]
        east = [*joints, *far]
        cuts = sorted({-s for s in east} | set(east))
        for a, b in zip(cuts, cuts[1:]):
            colour = "block" if -joints[-1] - 0.01 <= a and b <= joints[-1] + 0.01 else "sand"
            made.append(block(p, colour, wall, a, b, z, z + high, rng.uniform(-0.008, 0.012)))
        z += high
    return wall, made


def rim(p, wall, top, colours, soft):
    """A storey's upper side: pale stone, worn round at its edge."""
    foot, side = top - 0.05, []
    for k in range(5):
        a = math.pi / 2 * k / 4
        side.append(wall.ring(soft * (1 - math.cos(a)) - 0.012, foot + soft * math.sin(a)))
    side.insert(0, wall.ring(0.05, foot - 0.005))
    ob = p.loft(colours[0], side, angle=60)
    p.repaint(ob, colours[1], lambda c, n: n.z > 0.75)
    return foot + soft


def square(x, y, half):
    return [(x - half, y - half), (x + half, y - half), (x + half, y + half), (x - half, y + half)]


def paving(p, top):
    """Three slabs by three, their outer corners as round as the storey's, and the small one in the middle."""
    half, front, back, radius, _, _ = STOREYS[2]
    edge = 0.24
    x1, y0, y1 = half - edge, front + edge, back - edge
    xs, ys = (-x1, -0.28, 0.28, x1), (y0, y0 + (y1 - y0) * 0.36, y0 + (y1 - y0) * 0.68, y1)
    gap, r = 0.025, radius - edge + 0.02
    for i in range(3):
        for j in range(3):
            a, b, c, d = xs[i] + gap, xs[i + 1] - gap, ys[j] + gap, ys[j + 1] - gap
            outline = []
            for x, y, start in ((a, c, 180), (b, c, 270), (b, d, 0), (a, d, 90)):
                sx, sy = (1 if x == a else -1), (1 if y == c else -1)
                if (i, x) in ((0, a), (2, b)) and (j, y) in ((0, c), (2, d)):
                    turn = [math.radians(start + 15 * k) for k in range(7)]
                    outline += [(x + sx * r + r * math.cos(t), y + sy * r + r * math.sin(t)) for t in turn]
                else:
                    outline.append((x, y))
            p.plan("pale", outline, top - 0.02, top + 0.028, 0.012)
    y = (ys[1] + ys[2]) / 2
    p.plan("groove", square(0, y, 0.21), top, top + 0.032)
    p.plan("pale", square(0, y, 0.175), top, top + 0.052, 0.012)


def build(p):
    rng = random.Random(3)
    front = STOREYS[0][1]
    for k, (size, courses) in enumerate(zip(STOREYS, COURSES)):
        wall, made = storey(p, size, courses, rng)
        if k == 0:
            for ob in made[:]:
                box = [ob.matrix_basis @ v.co for v in ob.data.vertices]
                if min(v.y for v in box) < front + INSIDE and min(abs(v.x) for v in box) < DOOR + 0.1 or ob is made[0]:
                    kit.cut(ob, (-DOOR, front - 0.5, 0.05), (DOOR, front + INSIDE, DOOR_TOP), p.mat("inside"))
        if k == 1:
            for x, z, w, h in HOLES:
                for ob in made:
                    at = [v.co for v in ob.data.vertices]
                    if min(v.x for v in at) < x + w and max(v.x for v in at) > x - w and min(v.y for v in at) < 0.2:
                        if min(v.z for v in at) < z + h and max(v.z for v in at) > z - h:
                            hole = ((x - w, size[1] - 0.2, z - h), (x + w, size[1] + 0.2, z + h))
                            kit.cut(ob, *hole, p.mat("hole"))
        soft = (0.06, 0.08, 0.15)[k]
        top = rim(p, wall, size[5], ("sand" if k < 2 else "pale", "pale"), soft)
    paving(p, top)
    # the doorway's frame and sill
    y = front
    for s in (-1, 1):
        x0, x1 = sorted((s * (DOOR - 0.055), s * (DOOR + 0.04)))
        p.box("frame", (x0, y + 0.05, 0), (x1, y + 0.2, DOOR_TOP + 0.02))
    p.box("frame", (-DOOR, y + 0.05, DOOR_TOP - 0.06), (DOOR, y + 0.2, DOOR_TOP + 0.02))
    p.box("sill", (-DOOR + 0.04, y + 0.01, -0.05), (DOOR - 0.04, y + 0.3, 0.06), 0.012)


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(kit.Palette("mirage_tower", COLOURS, rough=0.9), inside=kit.material("inside", kit.DOOR_INSIDE, 0.9))
    build(p)
    model = kit.join(p.take(), "mirage_tower")
    kit.apply_transforms(model)
    kit.export([model], "mirage_tower", out, blend)


main()
