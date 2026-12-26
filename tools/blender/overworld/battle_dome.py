"""The Battle Dome: a white shell with five round ribs over it, an orange ring about it, and two tiers of
blue glass at the front.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/battle_dome.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/battle_dome.glb.

Read off the Battle Frontier's western tileset (0x27a-0x2df, 16 px a tile): twelve tiles wide. The ribs
have a dark side along both edges and curved ends: they are half round tubes that run from front to back,
the middle one highest. The shell's shades run with its curve, so it is one white. Its sides are one long
curve from the back to the corners of the lower tier, widest in the middle. The ring follows them. It is
drawn pale along its outer edge and darker towards the front, where it ends cut off over the lower tier's
roof: a sloping band level all the way round. The dark corners at the top of the panes are the posts' brackets.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402
from mathutils import Vector  # noqa: E402

COLOURS = {
    "white": "#f4f6fa",
    "rib": "#dfe6f0",
    "groove": "#8f9ab4",
    "edge": "#fcb680",
    "orange": "#ee9473",
    "coral": "#e06a62",
    "red": "#cd4a55",
    "pale": "#c3d0e8",
    "slate": "#62627b",
    "navy": "#414a6a",
    "grey": "#83838b",
}
MIDDLE, WIDE = 4.8, 5.65  # the building's middle (north), and half its width there
BACK, FRONT = 4.9, 11.3  # how deep the curve of its sides is to the north and to the south, where it is cut off
CUT = -0.3  # where the front cuts the walls off, inside the lower tier
WALL, CROWN = 1.75, 4.85  # the height of its walls, and of the shell's top
SHELL = 0.9  # how much of that width the shell takes up inside the ring
RING_END = -0.45  # where the ring is cut off, over the lower tier's roof
# the ribs: how far east, their top
RIBS = [(-2.0, 5.05), (-1.0, 5.4), (0.0, 5.65), (1.0, 5.4), (2.0, 5.05)]
RIB, RIB_FRONT, RIB_FOOT = 0.5, 0.72, 3.3
DOOR, DOOR_TOP, INSIDE = 0.42, 1.55, 1.0


def side(t, grow=1.0):
    """The building's plan at the angle t, `grow` times its size: round at the back, and at the front its
    sides curve in slowly to the corners of the lower tier."""
    c, s = math.cos(t), math.sin(t)
    return c * WIDE * grow, MIDDLE + s * (BACK if s > 0 else FRONT) * grow


def shell(p):
    n = 72
    angles = [math.tau * k / n for k in range(n)]
    # the walls swell a little from the ground up to the ring
    walls = []
    for grow, z in ((0.965, 0), (0.982, 0.4), (0.994, 0.85), (1.0, 1.35), (1.0, WALL)):
        walls.append([(x, max(y, CUT), z) for x, y in (side(t, grow) for t in angles)])
    p.loft("white", walls, 40)
    foot = [(x, max(y, CUT)) for x, y in (side(t, 0.975) for t in angles)]
    p.loft("slate", [[(x, y, z) for x, y in foot] for z in (0, 0.12)], 40)

    def around(t, grow):
        c, s = math.cos(t), math.sin(t)
        x, y = (math.copysign(abs(v) ** (2 / 2.2), v) for v in (c, s))
        return x * WIDE * SHELL * grow, MIDDLE + y * 4.35 * grow

    rings = []
    for k in range(12):
        a = math.pi / 2 * k / 12
        rings.append([(*around(t, math.cos(a)), WALL + (CROWN - WALL) * math.sin(a)) for t in angles])
    rings.append([(*around(t, 0.02), CROWN) for t in angles])
    p.loft("white", rings, 40)


def ring(p):
    """The orange ring, sweeping from over one end of the lower tier round the back to the other."""
    n = 72
    section = [(1.0, WALL - 0.16), (1.026, WALL - 0.08), (1.026, WALL + 0.1), (1.0, WALL + 0.17), (0.885, WALL + 0.74)]
    section += [(0.86, WALL + 0.7), (0.88, WALL - 0.16)]
    m = len(section)
    verts, faces = [], []
    ends = [math.asin((RING_END - MIDDLE) / (FRONT * grow)) for grow, _ in section]
    for k in range(n + 1):
        verts += [(*side(a + (math.pi - 2 * a) * k / n, grow), z) for a, (grow, z) in zip(ends, section)]
    for k in range(n):
        faces += [(k * m + i, (k + 1) * m + i, (k + 1) * m + (i + 1) % m, k * m + (i + 1) % m) for i in range(m)]
    faces += [tuple(range(m)), tuple(n * m + i for i in reversed(range(m)))]
    ob = kit.from_pydata("ring", verts, faces, p.mat("orange"))
    kit._fix_normals(ob)
    p.add(ob, 30)
    p.repaint(ob, "edge", {k * m + i for k in range(n) for i in (1, 2)})
    p.repaint(ob, "coral", {k * m + 3 for k in range(n) if min(k, n - 1 - k) < 4})
    p.repaint(ob, "red", {n * m, n * m + 1})


def ribs(p):
    """Tubes over the shell, upright where they begin at the front."""
    back = MIDDLE + 5.0
    for x, top in RIBS:
        spine = []
        for k in range(21):
            t = math.pi * k / 20
            foot = RIB_FOOT if k <= 10 else WALL
            y = MIDDLE - math.cos(t) * ((MIDDLE - RIB_FRONT) if k <= 10 else (back - MIDDLE) * (0.6 + 0.4 * top / 5.65))
            spine.append(Vector((x, y, foot + (top - RIB - foot) * math.sin(t))))
        verts, faces, m = [], [], 16
        for k, at in enumerate(spine):
            on = (spine[min(k + 1, 20)] - spine[max(k - 1, 0)]).normalized()
            if k == 0:
                on = Vector((0, 0.25, 1)).normalized()
            up = Vector((1, 0, 0)).cross(on)
            for i in range(m):
                a = math.tau * i / m
                verts.append(at + Vector((1, 0, 0)) * (RIB - 0.012) * math.cos(a) + up * RIB * math.sin(a))
        for k in range(20):
            faces += [(k * m + i, k * m + (i + 1) % m, (k + 1) * m + (i + 1) % m, (k + 1) * m + i) for i in range(m)]
        faces += [tuple(reversed(range(m))), tuple(20 * m + i for i in range(m))]
        tube = kit.from_pydata("rib", verts, faces, p.mat("rib"))
        kit._fix_normals(tube)
        p.add(tube, 50)
        # the dark along both of its edges
        p.repaint(tube, "groove", lambda c, n: abs(n.x) > 0.93)


def plan(half, y0, y1, z, cut=0.22, grow=0.0):
    points = [(-half - grow, y0 + cut), (-half + cut, y0 - grow), (half - cut, y0 - grow), (half + grow, y0 + cut)]
    return [(x, y, z) for x, y in [*points, (half + grow, y1), (-half - grow, y1)]]


def tier(p, half, y0, y1, z0, z1, posts):
    """A box of glass on a grey foot, with pale cut corners. Returns its solids."""
    solids = [p.loft("glass", [plan(half, y0, y1, z) for z in (z0 + 0.12, z1)])]
    solids.append(p.loft("grey", [plan(half, y0, y1, z, grow=0.035) for z in (z0, z0 + 0.14)]))
    for s in (-1, 1):
        a, b = (s * (half - 0.22), y0), (s * half, y0 + 0.22)
        quad = [
            (a[0], a[1] - 0.02),
            (b[0] + s * 0.02, b[1]),
            (b[0] - s * 0.1, b[1] + 0.05),
            (a[0] - s * 0.05, a[1] + 0.1),
        ]
        quad = quad if s > 0 else quad[::-1]
        p.loft("pale", [[(x, y, z) for x, y in quad] for z in (z0 + 0.13, z1)])
    for x in posts:
        p.box("navy", (x - 0.035, y0 - 0.03, z0 + 0.13), (x + 0.035, y0 + 0.05, z1))
        p.front("navy", [(-0.12, 0), (-0.03, -0.12), (0.03, -0.12), (0.12, 0)], (x, y0 - 0.022, z1), 0.05)
    return solids


def lip(p, colour, half, y0, y1, z, tall, grow=0.06):
    p.loft(colour, [plan(half, y0, y1, h, grow=grow) for h in (z, z + tall)])


def rounded(half, y0, z, y1=3.4, steps=10):
    """The outline of the upper roof at the height z: straight along the front, with round corners."""
    r = 0.24 + (z - 2.94) * 0.9
    points = [
        (half - r + r * math.sin(t), y0 + r - r * math.cos(t))
        for t in (math.pi / 2 * k / steps for k in range(steps + 1))
    ]
    points = [(-x, y) for x, y in reversed(points)] + points
    return [(x, y, z) for x, y in [*points, (half, y1), (-half, y1)]]


def front(p):
    # the lower tier and its roof, which rises to the upper one
    low, half = -0.86, 4.98
    solids = tier(p, half, low, 0.6, 0, 1.5, [s * x for s in (-1, 1) for x in (4.0, 3.0, 2.0)])
    lip(p, "red", half, low, 0.6, 1.48, 0.07)
    lip(p, "coral", half, low, 0.6, 1.54, 0.12, 0.05)
    foot, head = plan(half, low, 0.6, 1.65, grow=0.02), plan(half - 0.25, 0.3, 0.6, 1.93)
    p.loft("orange", [foot, head])
    # the upper tier and its roof, rising to the ribs' ends
    high, half = 0.02, 3.98
    tier(p, half, high, 3.4, 1.92, 2.82, [x - 3.5 for x in range(8)])
    lip(p, "red", half, high, 3.4, 2.8, 0.06)
    lip(p, "coral", half, high, 3.4, 2.85, 0.1, 0.05)
    # its roof is round, like the shell behind it
    rings = []
    for k in range(10):
        a = math.pi / 2 * k / 10
        rings.append(rounded(half * (0.42 + 0.58 * math.cos(a)), high + 1.25 * math.sin(a), 2.94 + 0.9 * math.sin(a)))
    roof = p.loft("orange", rings, 40)
    n = len(rings[0])
    p.repaint(roof, "coral", set(range(2 + 4 * n, 2 + 7 * n)))
    p.repaint(roof, "red", {1, *range(2 + 7 * n, 2 + 9 * n)})
    # the porch
    y = -1.44
    porch = tier(p, 1.48, y, 0.4, 0, 1.62, [])
    for s in (-1, 1):  # panes beside the door
        a, b = sorted((s * DOOR, s * (DOOR + 0.12)))
        p.box("slate", (a, y - 0.05, 0), (b, y + 0.12, 1.62))
        a, b = sorted((s * (DOOR + 0.03), s * (DOOR + 0.09)))
        p.box("pale", (a, y - 0.065, 0.05), (b, y, 1.58))
    for solid in [*porch, *solids]:
        kit.cut(solid, (-DOOR, y - 0.5, 0.04), (DOOR, y + INSIDE, DOOR_TOP), p.mat("inside"))
    p.box("slate", (-DOOR, y - 0.02, DOOR_TOP - 0.02), (DOOR, y + 0.14, 1.63))
    lip(p, "red", 1.48, y, 0.4, 1.6, 0.07)
    lip(p, "coral", 1.48, y, 0.4, 1.66, 0.1, 0.05)
    p.loft("orange", [plan(1.48, y, 0.4, 1.75, grow=0.02), plan(1.4, -0.5, 0.4, 1.95)])
    p.box("red", (-0.5, y - 0.1, 1.55), (0.5, y + 0.05, 1.68), 0.03)
    p.box("coral", (-0.46, y - 0.11, 1.66), (0.46, y + 0.05, 1.77), 0.03)


def door(p):
    """Two panes of glass that part."""
    leaves, y = [], -1.34
    kept, p.made = p.made, []
    for s, motion in ((-1, "slide_left"), (1, "slide_right")):
        a, b = sorted((0.004 * s, s * DOOR))
        p.box("slate", (a, y, 0.05), (b, y + 0.05, DOOR_TOP - 0.01))
        p.box("glass", (a + 0.045, y - 0.015, 0.1), (b - 0.045, y + 0.02, DOOR_TOP - 0.06))
        c, d = sorted((s * (DOOR - 0.045), s * (DOOR - 0.14)))
        p.box("pale", (c, y - 0.02, 0.1), (d, y, DOOR_TOP - 0.06))
        leaves.append(kit.door_leaf(p.take(), motion, (0, y, 0)))
    p.made = kept
    return leaves


def build(name, out, blend):
    kit.reset()
    p = kit.Parts(
        kit.Palette(name, COLOURS, rough=0.5),
        glass=kit.glass("#62acee"),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    shell(p)
    ring(p)
    ribs(p)
    front(p)
    leaves = door(p)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model, *leaves], name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    build("battle_dome", out, blend)
