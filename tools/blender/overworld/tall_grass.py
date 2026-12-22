"""The grass wild Pokemon hide in, one mesh per kind, each a tile's worth.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/tall_grass.py

  tuft  tall grass (General 0x00d): a star of broad leaves with pale tips
  long  long grass (General 0x015, Routes 119 and 120): tall upright blades that fill the tile
  ash   grass under volcanic ash (Fallarbor 0x20a, Route 113): the tuft in grey, a little lower

A leaf is a strip folded along its middle, one half lighter than the other. The normals are those
of a dome over the tile rather than the leaves' own, so a field of tufts is lit evenly from the
game's camera instead of flickering between bright and dark leaves.
"""

import math
import os
import random
import sys

from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

out, blend = kit.cli(kit.OVERWORLD_OUT)
kit.reset()

# per kind: the shades from a leaf's foot to its tip, as (left half, right half)
SHADES = {
    "tuft": (("#2f9a58", "#27884c"), ("#38b56a", "#2ba05b"), ("#5ccf88", "#45bb74"), ("#b4ecc6", "#97dcb0")),
    "long": (("#3b8a32", "#327a2c"), ("#55ad45", "#479c3b"), ("#8fd566", "#79c456"), ("#c8f99a", "#b2ec84")),
    "ash": (("#77755a", "#686650"), ("#a19c80", "#8f8a70"), ("#c4c1a0", "#b3af90"), ("#ecebd2", "#dddbc0")),
}


def leaf(foot, yaw, reach, height, width, droop, shades):
    """Faces of one leaf: (colour, points). It leaves `foot` along `yaw`, rises to `height` and
    ends `reach` out, its tip `droop` below the top."""
    ahead, side = Vector((math.cos(yaw), math.sin(yaw), 0)), Vector((-math.sin(yaw), math.cos(yaw), 0))
    rows = []
    for t, breadth in ((0.0, 0.6), (0.3, 1.0), (0.58, 0.92), (0.82, 0.58), (1.0, 0.0)):
        rise = height * math.sin(min(t / 0.75, 1.0) * math.pi / 2) - droop * max(0.0, (t - 0.6) / 0.4) ** 2
        middle = Vector((*foot, 0)) + ahead * reach * t**1.25 + Vector((0, 0, rise))
        wide = side * width / 2 * breadth
        crease = Vector((0, 0, -0.22 * width * breadth))
        rows.append((middle + wide, middle + crease, middle - wide))
    faces = []
    for (a, b), (left, right) in zip(zip(rows, rows[1:], strict=False), shades, strict=True):
        for i, colour in ((0, left), (1, right)):
            points = [a[i], a[i + 1], b[i + 1], b[i]]
            if b[0] == b[2]:
                points = [a[i], a[i + 1], b[1]]
            faces.append((colour, points))
    return faces


def mesh(name, leaves, dome):
    """Join the leaves' faces with the normals of a dome of radius `dome`. Each has its own back:
    a double-sided material would turn the normals round on it, and leave it dark."""
    palette = kit.Palette(f"grass_{name}", {c: c for pair in SHADES[name] for c in pair}, rough=0.95)
    parts = []
    for colour in dict.fromkeys(c for c, _ in leaves):
        verts, faces = [], []
        for c, points in leaves:
            if c != colour:
                continue
            for side in (points, points[::-1]):
                faces.append(range(len(verts), len(verts) + len(side)))
                verts += side
        parts.append(kit.from_pydata(name, verts, faces, palette[colour]))
    ob = kit.join(parts, name)
    kit.apply_transforms(ob)
    for face in ob.data.polygons:
        face.use_smooth = True
    ob.data.normals_split_custom_set_from_vertices(
        [Vector((v.co.x, v.co.y, dome)).normalized() for v in ob.data.vertices]
    )
    return ob


def tuft(name, low=1.0):
    rng = random.Random(7)
    leaves = []
    for count, foot, reach, height, width, droop, turn in (
        (9, 0.06, 0.40, 0.31, 0.20, 0.13, 0.0),  # the star
        (8, 0.04, 0.29, 0.47, 0.18, 0.09, 0.5),
        (6, 0.02, 0.15, 0.60, 0.15, 0.04, 0.2),  # the upright heart
    ):
        for i in range(count):
            yaw = math.tau * (i + turn + rng.uniform(-0.22, 0.22)) / count
            k = rng.uniform(0.82, 1.1)
            at = (foot * math.cos(yaw), foot * math.sin(yaw))
            leaves += leaf(at, yaw, reach * k, height * k * low, width, droop * low, SHADES[name])
    return mesh(name, leaves, 0.7)


def long():
    rng = random.Random(11)
    leaves = []
    for i in range(5):
        for j in range(5):
            at = (-0.4 + 0.2 * i + rng.uniform(-0.05, 0.05), -0.4 + 0.2 * j + rng.uniform(-0.05, 0.05))
            yaw = rng.uniform(0, math.tau)
            k = rng.uniform(0.82, 1.08)
            leaves += leaf(at, yaw, 0.17 * k, 0.86 * k, 0.15, 0.06, SHADES["long"])
    return mesh("long", leaves, 1.0)


kit.export([tuft("tuft"), long(), tuft("ash", 0.8)], "tall_grass", out, blend)
