"""The iron railings of Rustboro City (`fence.rustboro`) and of Lilycove's tileset
(`fence.lilycove`: Lilycove City, Route 121, the Safari Zone), one mesh per connection shape.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/iron_fence.py

Both sprites have a double top rail, a bottom rail and one post per tile, 14 px tall to the
player's 21. Rustboro's (0x2a7), in the navy iron of the lamp posts, has two upright oval links
between its posts, each on a stem. Lilycove's (0x251) is blue: between its posts stand two
pairs of upright bars, each pair joined by a short crossbar, like an H. Bars are a
little thicker than the sprites' so they hold at the game's zoom.

The post stands in the middle of the tile and an arm reaches each joined neighbour, so the same
arm serves runs, corners and junctions, and a run repeats every tile.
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
UPRIGHTS = (0.19, 0.39)  # Lilycove's H along an arm: its two bars
CROSSBAR = (0.42, 0.48)  # lower than the sprite's, or the top rail hides the gap above it
END = 0.42  # how far an open end reaches past its post

out, blend = kit.cli(kit.OVERWORLD_OUT)
IRON = {
    "rail": kit.painted_metal("#66708f"),
    "bar": kit.painted_metal("#4e5878"),
    "shade": kit.painted_metal("#414a69"),
}
BLUE = {
    "rail": kit.painted_metal("#7f96dc"),
    "bar": kit.painted_metal("#5f78c6"),
    "shade": kit.painted_metal("#465489"),
}


def box(colour, x0, x1, half, z0, z1, bevel=0.0):
    return kit.box_minmax("bar", (x0, -half, z0), (x1, half, z1), colours[colour], bevel, 1)


def oval(x):
    """The oval: a flat bar bent round, open in the middle."""
    n, half, verts, faces = 14, DEPTH / 2, [], []
    for i in range(n):
        c, s = math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)
        for y, grow in ((-half, BAR / 2), (-half, -BAR / 2), (half, -BAR / 2), (half, BAR / 2)):
            verts.append((x + c * (LINK_W + grow), y, LINK_Z + s * (LINK_H + grow)))
    for i in range(n):
        j = (i + 1) % n
        faces += [(4 * i + k, 4 * j + k, 4 * j + (k + 1) % 4, 4 * i + (k + 1) % 4) for k in range(4)]
    ob = kit.from_pydata("link", verts, faces, colours["bar"])
    kit._fix_normals(ob)
    return ob


def links():
    x = LINK_X
    return [
        oval(x),
        box("bar", x - 0.022, x + 0.022, 0.024, BOTTOM_RAIL[1], LINK_Z - LINK_H),
        box("bar", x - 0.022, x + 0.022, 0.024, LINK_Z + LINK_H, UNDER_RAIL[0]),
        # the knots where stem and link meet
        box("rail", x - 0.045, x + 0.045, 0.036, LINK_Z - LINK_H - 0.03, LINK_Z - LINK_H + 0.02),
        box("rail", x - 0.045, x + 0.045, 0.036, LINK_Z + LINK_H - 0.02, LINK_Z + LINK_H + 0.03),
    ]


def uprights():
    left, right = UPRIGHTS
    return [
        box("bar", left - 0.025, left + 0.025, 0.025, BOTTOM_RAIL[1], UNDER_RAIL[0]),
        box("bar", right - 0.025, right + 0.025, 0.025, BOTTOM_RAIL[1], UNDER_RAIL[0]),
        box("bar", left, right, 0.022, *CROSSBAR),
    ]


def arm(reach, turn, filling):
    """From the post to `reach`, turned to its side (0 east, 1 north...). The end is square so
    neighbouring rails meet."""
    parts = [
        box("rail", 0, reach, 0.048, UNDER_RAIL[1], TOP - 0.02),
        box("shade", 0, reach, 0.032, *UNDER_RAIL),
        box("bar", 0, reach, 0.034, *BOTTOM_RAIL),
        *filling(),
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
SHAPES = (
    ("straight", (E, W), ()),
    ("end", (E,), (W,)),
    ("single", (), (E, W)),
    ("corner", (E, N), ()),
    ("tee", (E, N, W), ()),
    ("cross", (E, N, W, S), ()),
)
for model, palette, filling in (("iron_fence", IRON, links), ("blue_fence", BLUE, uprights)):
    kit.reset()
    colours = kit.Palette(model, palette, rough=0.45)
    pieces = []
    for name, joined, ends in SHAPES:
        parts = post(0)
        for side in joined:
            parts += arm(0.5, side, filling)
        for side in ends:
            parts += arm(END, side, filling) + post(END if side == E else -END)
        mesh = kit.join(parts, name)
        kit.apply_transforms(mesh)
        pieces.append(mesh)
    kit.export(pieces, model, out, blend)
