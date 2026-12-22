"""Rustboro City's wrought iron railing, one mesh per connection shape (`fence.rustboro`).

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/iron_fence.py

The sprite (0x2a7) has, per tile, one post and two upright oval links, each on a stem between a
double top rail and a bottom rail, in the navy iron of the lamp posts. It is 14 px tall to the
player's 21. Bars are a little thicker than the sprite's so they hold at the game's zoom.

The post stands in the middle of the tile and an arm with one link reaches each joined
neighbour, so the same arm serves runs, corners and junctions, and a run repeats every tile.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

TOP = 0.88
BOTTOM_RAIL = (0.13, 0.19)
UNDER_RAIL = (0.70, 0.76)  # the darker line under the top rail
LINK_X, LINK_Z = 0.25, 0.445  # a link's middle along its arm
LINK_W, LINK_H = 0.085, 0.185  # half its size, to the middle of the bar
BAR, DEPTH = 0.042, 0.05
END = 0.42  # how far an open end reaches past its post

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)
iron = kit.Palette("iron", {"rail": "#66708f", "bar": "#4e5878", "shade": "#414a69"}, rough=0.45)


def link(x):
    """The oval: a flat bar bent round, open in the middle."""
    n, half, verts, faces = 14, DEPTH / 2, [], []
    for i in range(n):
        c, s = math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)
        for y, grow in ((-half, BAR / 2), (-half, -BAR / 2), (half, -BAR / 2), (half, BAR / 2)):
            verts.append((x + c * (LINK_W + grow), y, LINK_Z + s * (LINK_H + grow)))
    for i in range(n):
        j = (i + 1) % n
        faces += [(4 * i + k, 4 * j + k, 4 * j + (k + 1) % 4, 4 * i + (k + 1) % 4) for k in range(4)]
    ob = kit.from_pydata("link", verts, faces, iron["bar"])
    kit._fix_normals(ob)
    return ob


def box(colour, x0, x1, half, z0, z1, bevel=0.0):
    return kit.box_minmax("bar", (x0, -half, z0), (x1, half, z1), iron[colour], bevel, 1)


def arm(reach, turn):
    """From the post to `reach`, turned to its side (0 east, 1 north...). The end is square so
    neighbouring rails meet."""
    parts = [
        box("rail", 0, reach, 0.048, UNDER_RAIL[1], TOP - 0.02),
        box("shade", 0, reach, 0.032, *UNDER_RAIL),
        box("bar", 0, reach, 0.034, *BOTTOM_RAIL),
        link(LINK_X),
        box("bar", LINK_X - 0.022, LINK_X + 0.022, 0.024, BOTTOM_RAIL[1], LINK_Z - LINK_H),
        box("bar", LINK_X - 0.022, LINK_X + 0.022, 0.024, LINK_Z + LINK_H, UNDER_RAIL[0]),
        # the knots where stem and link meet
        box("rail", LINK_X - 0.045, LINK_X + 0.045, 0.036, LINK_Z - LINK_H - 0.03, LINK_Z - LINK_H + 0.02),
        box("rail", LINK_X - 0.045, LINK_X + 0.045, 0.036, LINK_Z + LINK_H - 0.02, LINK_Z + LINK_H + 0.03),
    ]
    for ob in parts:
        kit.apply_transforms(ob)  # so it turns about the post, not its own middle
        ob.rotation_euler.z = turn * math.pi / 2
    return parts


def post(x):
    return [
        box("bar", x - 0.045, x + 0.045, 0.045, 0, TOP - 0.03),
        box("shade", x - 0.07, x + 0.07, 0.07, 0, 0.06, 0.012),
        box("rail", x - 0.066, x + 0.066, 0.066, TOP - 0.03, TOP + 0.03, 0.016),
    ]


# Blender +X is east and +Y is north. WorldView3D rotates these shapes for the other directions.
E, N, W, S = range(4)
pieces = []
for name, joined, ends in (
    ("straight", (E, W), ()),
    ("end", (E,), (W,)),
    ("single", (), (E, W)),
    ("corner", (E, N), ()),
    ("tee", (E, N, W), ()),
    ("cross", (E, N, W, S), ()),
):
    parts = post(0)
    for side in joined:
        parts += arm(0.5, side)
    for side in ends:
        parts += arm(END, side) + post(END if side == E else -END)
    mesh = kit.join(parts, name)
    kit.apply_transforms(mesh)
    pieces.append(mesh)
kit.export(pieces, "iron_fence", out, blend)
