"""Pacifidlog Town's house: a small hut of timber and straw under a round thatched roof.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/pacifidlog_house.py

writes godot/assets/overworld/pacifidlog_house.glb. The town's five houses are all this one, each on a
raft of its own (raft.py), which isn't part of the model.

Read off the Pacifidlog tileset (0x202 to 0x21b, 16 px a tile), whose sun stands in the north west:

- The hut's shadow falls to its right. It is a block with its corners cut off: a front two tiles wide,
  and a narrow slanted wall on either side of it. The left one is the paler of the two, which is light.
- A stout post stands at each cut corner, pale on the side of the slanted wall and dark on the side of the
  front: one post, seen on two of its sides. Beside the door stand two thin posts, chequered pale and dark
  between a brown head and foot: a pair of bamboo canes side by side, their joints at different heights
  (Isak's wish, for these two only).
- In each slanted wall is a tall dark opening over a sill that catches the light.
- The door is a brown frame round three slats with dark gaps between them, its latch on the left. In
  the game's own frames it turns about its right side.
- The roof is a round hat, sloping gently and then turning down at the rim. Dark lines part it into
  bundles in three rows, each lying over the joint of the row below. Its front is darker than its sides,
  evenly, which is light: the roof has one green. It is thatch (Isak's wish): stems laid down the slope,
  bundle by bundle, their ends uneven.
- The stems are gathered at the top, bound with two turns of rope, and swell above it into a ball, their ends
  tucked into the hole in its top.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles north
of its south edge. The roof reaches over the row behind the footprint, which is open water.
"""

import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "straw": "#ecc46a",
    "timber": kit.wood("#d09a45"),
    "brown": kit.wood("#875433"),
    "slat": kit.wood("#c9972f"),
    "groove": "#4a3a30",
    "board": kit.wood("#b27a3c"),
    "rope": "#efcf80",
    "stem": "#bbc67f",
    "stem_pale": "#cad38f",
    "stem_deep": "#a4b06a",
    "seam": "#525b26",
    "cane": "#d8a850",
    "cane_joint": "#f0d48c",
    "cane_dark": "#8a5a2a",
    "latch": "#efc563",
    "sill": "#f0d890",
}
FRONT, BACK = -1.27, 0.42  # the walls' faces
SIDE = 1.31  # the side walls', from the middle
CUT = (0.40, 0.42)  # how much of a corner is cut off, across and deep
WALL = 2.47  # the walls' height, up to the roof's rim
DOOR = (0.88, 1.95)
INSIDE = 1.0  # how far the dark behind the door goes in
SET = 0.1  # how far the door and the windows stand back
WINDOW = (0.86, 1.94)
POST = 0.135
MIDDLE = (FRONT + BACK) / 2
# the roof, from its top: how far out (a share of its half width and half depth) and how high
ROOF = [(0.13, 3.97), (0.24, 3.83), (0.42, 3.58), (0.62, 3.31), (0.80, 3.07), (0.92, 2.87), (0.985, 2.68), (1.0, 2.47)]
HALF = (1.48, 1.12)  # the roof's half width and half depth
ROWS = ((0.0, 0.40), (0.30, 0.72), (0.62, 1.0))  # where each row of thatch starts and ends down the slope
BUNDLES = 14  # to a row
STEMS = 5  # to a bundle
DOWN = 4  # a stem's faces down the slope


def ground_plan(grow=0.0):
    x, dx, dy = SIDE + grow, CUT[0] + grow * 0.4, CUT[1] + grow * 0.4
    y0, y1 = FRONT - grow, BACK + grow
    corners = [(x - dx, y0), (x, y0 + dy), (x, y1 - dy), (x - dx, y1)]
    return corners + [(-a, b) for a, b in reversed(corners)]


def walls(p):
    shell = p.plan("straw", ground_plan(), 0, WALL)
    w = DOOR[0] / 2
    # brown boards round the doorway and along the foot
    board = p.box("board", (-0.80, FRONT - 0.02, 0), (0.80, FRONT + 0.3, WALL - 0.05))
    foot = p.plan("brown", ground_plan(0.035), 0, 0.10)
    for solid in (shell, board, foot):
        kit.cut(solid, (-w, FRONT - 0.5, -0.2), (w, FRONT + INSIDE, DOOR[1]), p.mat("inside"))
    p.box("brown", (-w, FRONT - 0.03, 0), (w, FRONT + INSIDE, 0.03))
    p.box("brown", (-0.72, FRONT - 0.07, DOOR[1] + 0.01), (0.72, FRONT + 0.05, DOOR[1] + 0.16), 0.02)  # the lintel
    # the stout posts, at all four cut corners, and thin ones where the slanted walls meet the sides
    for x in (-1, 1):
        for y, back in ((FRONT, 1), (BACK, -1)):
            p.lathe("timber", rod(POST, 0, WALL), (x * (SIDE - CUT[0]), y + back * 0.03, 0), 10, 30)
            p.lathe("timber", rod(0.07, 0, WALL), (x * (SIDE - 0.02), y + back * CUT[1], 0), 8, 30)
        door_post(p, x * 0.60)
        window(p, shell, x)


def rod(r, z0, z1):
    return [(0, z0), (r, z0), (r, z1), (0, z1)]


def cane(p, at, r, z0, z1, length, first, segments=10):
    """A bamboo cane from z0 to z1: a pale swollen joint every `length`, the first `first` above its foot, with
    a dark line under it, and the cane a little slimmer between two joints."""
    at = (*at, 0)
    tube, z, joint = [(r, z0)], z0, z0 + first
    while joint < z1 - 0.06:
        tube += [(r * 0.93, (z + joint) / 2), (r, joint)]
        p.lathe("cane_dark", [(r, joint - 0.03), (r * 1.05, joint - 0.03), (r * 1.05, joint)], at, segments)
        p.lathe("cane_joint", [(r, joint - 0.01), (r * 1.18, joint + 0.006), (r, joint + 0.03)], at, segments, 60)
        z, joint = joint, joint + length
    p.lathe("cane", [*tube, (r * 0.94, (z + z1) / 2), (r, z1)], at, segments, 40)


def door_post(p, x):
    """Two thin canes side by side by the door, in a brown foot and under a brown head."""
    y = FRONT - 0.05
    for side, first in ((-1, 0.10), (1, 0.24)):
        cane(p, (x + side * 0.058, y), 0.058, 0.08, DOOR[1] - 0.06, 0.28, first, 8)
    for z0, z1 in ((0, 0.12), (DOOR[1] - 0.10, DOOR[1] + 0.02)):
        p.box("brown", (x - 0.13, y - 0.075, z0), (x + 0.13, y + 0.08, z1), 0.015)


def window(p, shell, side):
    """The opening in the slanted wall on one side of the front."""
    ax, ay = side * (SIDE - CUT[0]), FRONT
    bx, by = side * SIDE, FRONT + CUT[1]
    long = math.hypot(bx - ax, by - ay)
    along, out = ((bx - ax) / long, (by - ay) / long), (side * (by - ay) / long, -abs(bx - ax) / long)
    turn = math.atan2(out[1], out[0]) + math.pi / 2
    mx, my = ax + along[0] * long * 0.58, ay + along[1] * long * 0.58  # clear of the stout post
    z0, z1 = WINDOW

    def slab(name, colour, wide, lo, hi, z0, z1, bevel=0.0):
        """A box against the wall, from `lo` to `hi` out from its face."""
        d = (lo + hi) / 2
        ob = kit.box(name, (wide, hi - lo, z1 - z0), (0, 0, 0), p.mat(colour), bevel, 1)
        ob.rotation_euler.z = turn
        ob.location = (mx + out[0] * d, my + out[1] * d, (z0 + z1) / 2)
        return ob

    kit.carve(shell, slab("hole", "groove", 0.28, -SET, 0.3, z0, z1))
    p.add(slab("dark", "inside", 0.29, -SET - 0.02, -SET + 0.01, z0, z1))
    p.add(slab("sill", "sill", 0.36, -0.03, 0.045, z0 - 0.07, z0, 0.012))
    p.add(slab("head", "brown", 0.36, -0.03, 0.03, z1, z1 + 0.08, 0.012))


def door(p):
    """The door: a frame round three slats, hinged on the right."""
    fixed = p.take()
    w, top, y = DOOR[0] / 2 - 0.006, DOOR[1] - 0.012, FRONT + SET
    stile, foot = 0.13, 0.035
    for x0, x1 in ((-w, -w + stile), (w - stile, w)):
        p.box("brown", (x0, y, foot), (x1, y + 0.07, top), 0.012)
    p.box("brown", (-w + stile, y, foot), (w - stile, y + 0.07, foot + 0.15))
    p.box("brown", (-w + stile, y, top - 0.17), (w - stile, y + 0.07, top))
    p.box("groove", (-w + stile, y + 0.045, foot + 0.1), (w - stile, y + 0.065, top - 0.1))
    inner = 2 * (w - stile)
    for i in range(3):
        x = -w + stile + inner * (i + 0.5) / 3
        p.box("slat", (x - 0.075, y + 0.015, foot + 0.19), (x + 0.075, y + 0.055, top - 0.21), 0.012)
    p.box("latch", (-w + 0.02, y - 0.05, 0.70), (-w + 0.12, y + 0.02, 0.82), 0.015)
    leaf = kit.door_leaf(p.take(), "swing_right", (w, y, 0))
    p.made = fixed
    return leaf


def slope(t):
    """How far out and how high the roof is at t down its slope (0 its top, 1 its rim)."""
    spans = [math.dist((a[0] * HALF[0], a[1]), (b[0] * HALF[0], b[1])) for a, b in zip(ROOF, ROOF[1:])]
    s = max(min(t, 1.0), 0.0) * sum(spans)
    for (a, b), span in zip(zip(ROOF, ROOF[1:]), spans):
        if s <= span + 1e-9:
            return tuple(u + (v - u) * s / span for u, v in zip(a, b))
        s -= span
    return ROOF[-1]


def on_roof(turn, t, off):
    """A point on the roof, `turn` round it from the front and `off` out from its face."""
    r, z = slope(t)
    (r0, z0), (r1, z1) = slope(t - 0.02), slope(t + 0.02)
    dr, dz = (r1 - r0) * HALF[0], z1 - z0
    n = math.hypot(dr, dz)
    x, y = math.sin(turn), -math.cos(turn)
    out = -dz / n * off
    return (x * (r * HALF[0] + out), MIDDLE + y * (r * HALF[1] + out), z + dr / n * off)


def thatch(p, row, start, end):
    """One row of thatch: stems down the slope, each a ridge, bundle by bundle. The bundles' ends are round and
    the stems' own a little uneven; their upper ends lie under the row above."""
    r = random.Random(row)
    parts = {"stem": [], "stem_pale": [], "stem_deep": []}
    verts = []
    count = BUNDLES * STEMS
    for i in range(count):
        # every other row has a bundle in the middle of the front, the others a joint
        bundle = (i % STEMS + 0.5) / STEMS * 2 - 1  # -1 to 1 across the bundle
        turn = math.tau * (i + 0.5 + (STEMS / 2 if row % 2 == 0 else 0)) / count - math.tau / BUNDLES / 2
        half = math.pi / count
        last = end - 0.045 * bundle**2 - r.uniform(0, 0.028)
        lift = 0.035 * (1 - bundle * bundle) + r.uniform(0, 0.012)
        first = len(verts)
        for j in range(DOWN + 1):
            v = j / DOWN
            t = start + (last - start) * v
            off = 0.012 + 0.075 * v + lift * (0.3 + 0.7 * v)
            verts += [on_roof(turn - half, t, off - 0.028), on_roof(turn, t, off), on_roof(turn + half, t, off - 0.028)]
        verts += [on_roof(turn + k * half * 0.9, last - 0.015, 0.0) for k in (-1, 0, 1)]
        faces = []
        for j in range(DOWN + 1):  # the last ones are the stem's cut end
            a, b = first + 3 * j, first + 3 * j + 3
            faces += [(a, b, b + 1, a + 1), (a + 1, b + 1, b + 2, a + 2)]
        # the sides, seen where a stem reaches further or lies higher than the next
        j0 = first + 3 * DOWN
        for k in (0, 2):
            side = (j0 - 3 + k, j0 + 3 + k, j0 + k)
            faces.append(side if k == 0 else side[::-1])
        shade = r.random()
        parts["stem_pale" if shade < 0.18 else "stem_deep" if shade > 0.80 else "stem"] += faces
    for colour, faces in parts.items():
        p.add(kit.from_pydata("thatch", verts, faces, p.mat(colour)))


def ball(p, top):
    """The ball on the roof: the thatch's stems, swelling out over the rope with a twist, and gathered again
    round the hole in its top, where their ends stick up."""
    profile = [(0.15, -0.02), (0.15, 0.30), (0.25, 0.36), (0.34, 0.48), (0.375, 0.62), (0.35, 0.77), (0.27, 0.89)]
    profile += [(0.17, 0.95), (0.13, 1.0)]
    count, twist, r = 26, 0.9, random.Random(7)
    for i in range(count):
        verts = []
        swell, tip = r.uniform(-0.012, 0.014), r.uniform(-0.03, 0.06)
        line = [(d + swell * (d > 0.2), z) for d, z in profile[:-1]] + [(profile[-1][0], profile[-1][1] + tip)]
        for (d, z), (d0, z0), (d1, z1) in zip(line, [line[0], *line], [*line[1:], line[-1]]):
            n = math.hypot(d1 - d0, z1 - z0)
            ox, oz = (z1 - z0) / n, -(d1 - d0) / n  # the way out of the ball
            turn = math.tau * (i + 0.5) / count + twist * max(z - 0.3, 0)
            half = math.pi / count
            for across, out in ((-1, -0.015), (0, 0.024), (1, -0.015)):
                far, a = d + ox * out, turn + across * half * 1.05
                verts.append((far * math.sin(a), MIDDLE - far * math.cos(a), top + z + oz * out))
        faces = [
            (3 * j + k, 3 * j + k + 1, 3 * j + k + 4, 3 * j + k + 3) for j in range(len(line) - 1) for k in range(2)
        ]
        shade = r.random()
        colour = "stem_deep" if shade < 0.25 else "stem_pale" if shade > 0.72 else "stem"
        # and their backs, seen across the hole
        end = 3 * (len(line) - 2)
        faces += [(end + 1, end, end + 3, end + 4), (end + 2, end + 1, end + 4, end + 5)]
        p.add(kit.from_pydata("stem", verts, faces, p.mat(colour)), 40)
    # the dark between the stems and in the hole
    inside = [(0.13, 0), (0.13, 0.30), (0.33, 0.50), (0.35, 0.65), (0.26, 0.86), (0.14, 0.90), (0, 0.90)]
    p.lathe("seam", [(d, top + z) for d, z in inside], (0, MIDDLE, 0), 16, 60)


def roof(p):
    # what shows between the bundles, and the roof's underside
    outside = [(r * HALF[0], z) for r, z in reversed(ROOF)]
    core = kit.lathe(
        "core", [(0, WALL - 0.02), (outside[0][0] - 0.10, WALL - 0.02), *outside, (0, ROOF[0][1])], (0, 0, 0), None, 32
    )
    p.palette.paint(core, "seam")
    core.scale.y = HALF[1] / HALF[0]
    core.location.y = MIDDLE
    p.add(core, 50)
    kit.apply_transforms(core)
    for row, (start, end) in enumerate(ROWS):
        thatch(p, row, start, end)
    top = ROOF[0][1]
    ball(p, top)
    for z in (top + 0.07, top + 0.21):  # the rope round the stems
        turn = [(0.18, z - 0.055), (0.235, z - 0.03), (0.235, z + 0.03), (0.18, z + 0.055)]
        p.lathe("rope", [(0, z - 0.055), *turn, (0, z + 0.055)], (0, MIDDLE, 0), 16, 60)


def build(out, blend):
    kit.reset()
    palette = kit.Palette("pacifidlog_house", COLOURS, rough=0.85)
    p = kit.Parts(palette, inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9))
    walls(p)
    moving = door(p)
    roof(p)
    model = kit.join(p.take(), "pacifidlog_house")
    kit.apply_transforms(model)
    kit.export([model, moving], "pacifidlog_house", out, blend)


if __name__ == "__main__":
    build(*kit.cli(kit.OVERWORLD_OUT))
