"""Pacifidlog Town's house: a small hut of timber and straw under a round roof of big leaves.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/pacifidlog_house.py

writes godot/assets/overworld/pacifidlog_house.glb. The town's five houses are all this one, each on a
raft of its own (raft.py), which isn't part of the model.

Read off the Pacifidlog tileset (0x202 to 0x21b, 16 px a tile), whose sun stands in the north west:

- The hut's shadow falls to its right. It is a block with its corners cut off: a front two tiles wide,
  and a narrow slanted wall on either side of it. The left one is the paler of the two, which is light.
- A stout post stands at each cut corner, pale on the side of the slanted wall and dark on the side of the
  front: one post, seen on two of its sides. Beside the door stand two thin posts, chequered pale and dark
  between a brown head and foot: bound with rope.
- In each slanted wall is a tall dark opening over a sill that catches the light.
- The door is a brown frame round three slats with dark gaps between them, its latch on the left. In
  the game's own frames it turns about its right side.
- The roof is a round hat, sloping gently and then turning down at the rim. Dark lines part it into
  big leaves in three rows, each lying over the joint of the row below. Its front is darker than its
  sides, evenly, which is light again: the leaves are one green.
- The leaves' stalks are bound with two turns of rope at the top and end in a green ball with a hole in it.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles north
of its south edge. The roof reaches over the row behind the footprint, which is open water.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import bmesh  # noqa: E402
import kit  # noqa: E402

COLOURS = {
    "straw": "#ecc46a",
    "timber": "#d09a45",
    "brown": "#875433",
    "slat": "#c9972f",
    "groove": "#4a3a30",
    "board": "#b27a3c",
    "rope": "#efcf80",
    "rope_dark": "#c4933c",
    "leaf": "#bbc67f",
    "seam": "#525b26",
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
ROWS = ((0.02, 0.40), (0.34, 0.73), (0.67, 1.0))  # where each row of leaves starts and ends down the slope
LEAVES = 8
LEAF = (8, 6)  # a leaf's faces across and down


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
        bound_post(p, x * 0.60)
        window(p, shell, x)


def rod(r, z0, z1):
    return [(0, z0), (r, z0), (r, z1), (0, z1)]


def bound_post(p, x):
    """A thin post beside the door, bound with rope between its head and its foot."""
    at = (x, FRONT - 0.05, 0)
    p.lathe("brown", rod(0.075, 0, DOOR[1] + 0.02), at, 10, 30)
    z0, turn, count = 0.20, 0.106, 15
    for i in range(count):
        a, b = z0 + i * turn, z0 + (i + 1) * turn
        ring = [(0.07, a), (0.10, a + 0.02), (0.10, b - 0.02), (0.07, b)]
        p.lathe("rope_dark" if i % 2 else "rope", [(0, a), *ring, (0, b)], at, 10, 60)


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


def leaf(p, turn, start, end, wide):
    """One leaf: its upper end under the row above, its lower end round and standing off the roof."""
    across, down = LEAF
    bm = bmesh.new()
    rows = []
    for j in range(down + 1):
        v = j / down
        row = []
        for i in range(across + 1):
            u = 2 * i / across - 1
            # the lower corners are rounded: the leaf's edge curves up towards its sides
            t = start + (end - start) * v * (1 - 0.20 * abs(u) ** 3)
            off = 0.015 + 0.055 * v + 0.045 * (1 - u * u)
            row.append(bm.verts.new(on_roof(turn + u * wide * (1 - 0.10 * v * v), t, off)))
        rows.append(row)
    for a, b in zip(rows, rows[1:]):
        for i in range(across):
            bm.faces.new((a[i], b[i], b[i + 1], a[i + 1]))
    # its thickness, along the sides and the lower end
    edge = [row[0] for row in rows] + rows[-1][1:-1] + [row[-1] for row in reversed(rows)]
    under = []
    for v in edge:
        d = (v.co.x, v.co.y - MIDDLE)
        n = math.hypot(*d)
        under.append(bm.verts.new((v.co.x - d[0] / n * 0.05, v.co.y - d[1] / n * 0.05, v.co.z - 0.07)))
    for a, b, c, d in zip(edge, edge[1:], under[1:], under):
        bm.faces.new((a, d, c, b))
    p.add(kit.from_bmesh("leaf", bm, p.mat("leaf")), 50)


def roof(p):
    # what shows between the leaves, and the roof's underside
    outside = [(r * HALF[0], z) for r, z in reversed(ROOF)]
    core = kit.lathe(
        "core", [(0, WALL - 0.02), (outside[0][0] - 0.10, WALL - 0.02), *outside, (0, ROOF[0][1])], (0, 0, 0), None, 32
    )
    p.palette.paint(core, "seam")
    core.scale.y = HALF[1] / HALF[0]
    core.location.y = MIDDLE
    p.add(core, 50)
    kit.apply_transforms(core)
    for k, (start, end) in enumerate(ROWS):
        for i in range(LEAVES):
            # the middle row has a leaf in the middle of the front, the others a joint
            turn = math.tau * (i + (0 if k == 1 else 0.5)) / LEAVES
            leaf(p, turn, start, end, math.pi / LEAVES * 0.94)
    # the rope round the stalks, and the ball they end in
    top = ROOF[0][1]
    at = (0, MIDDLE, 0)
    p.lathe("leaf", rod(0.16, top - 0.1, top + 0.45), at, 16)
    for z in (top + 0.09, top + 0.23):
        turn = [
            (0, z - 0.055),
            (0.18, z - 0.055),
            (0.235, z - 0.03),
            (0.235, z + 0.03),
            (0.18, z + 0.055),
            (0, z + 0.055),
        ]
        p.lathe("rope", turn, at, 16, 60)
    ball = [(0, 0.31), (0.16, 0.32), (0.29, 0.42), (0.375, 0.58), (0.375, 0.75), (0.30, 0.91), (0.21, 1.0)]
    ball += [(0.16, 1.01), (0.125, 0.98)]
    p.lathe("leaf", [(r, top + z) for r, z in [*ball, (0, 0.98)]], at, 20, 60)
    p.lathe("seam", rod(0.123, top + 0.87, top + 0.985), at, 16)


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
