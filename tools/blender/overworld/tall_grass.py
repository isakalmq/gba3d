"""The grass wild Pokemon hide in, each mesh a tile's worth.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/tall_grass.py

  tuft  tall grass (General 0x00d): clumps of blades that fill the tile, darker than the
        lawn, some with pale tips; tuft_0 to tuft_3 are different shapes
  long  long grass (General 0x015, Routes 119 and 120): tall upright blades that fill the tile
  ash   grass under volcanic ash (Fallarbor 0x20a, Route 113): the tufts in grey, a little lower

The normals are those of a dome over the tile rather than the blades' own, so a field of tufts is
lit evenly from the game's camera instead of flickering between bright and dark blades.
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

VARIANTS = 4  # of the tufts, which world_plan.cpp picks from

# per kind: the ramps its blades take turns with, each from a blade's foot to its tip
SHADES = {
    "tuft": (
        ("#22602c", "#1f9058", "#27ab70", "#62c396"),
        ("#286a30", "#28a268", "#43c08a", "#98d9ba"),
        ("#1f5426", "#1a7d48", "#20945c", "#37b57f"),
    ),
    "long": (
        ("#2f6e26", "#439a38", "#74c052", "#b6f088"),
        ("#3a7f2f", "#55ad45", "#8fd566", "#c8f99a"),
        ("#27601f", "#378630", "#55a544", "#8fd566"),
    ),
    "ash": (
        ("#5f5d45", "#8a876c", "#b0ad90", "#dddbc0"),
        ("#6a684e", "#a19c80", "#c9c6a8", "#f0efd8"),
        ("#55533d", "#787558", "#97937a", "#b8b598"),
    ),
}


def blade(foot, yaw, reach, height, width, droop, shades):
    """Faces of one blade of grass: (colour, points). It leaves `foot` along `yaw`, rises to
    `height` and bends over, its tip `reach` out and `droop` below the top."""
    ahead, side = Vector((math.cos(yaw), math.sin(yaw), 0)), Vector((-math.sin(yaw), math.cos(yaw), 0))
    rows = []
    for t, breadth in ((0.0, 0.8), (0.24, 1.0), (0.58, 0.85), (0.86, 0.45), (1.0, 0.0)):
        rise = height * math.sin(min(t / 0.8, 1.0) * math.pi / 2) - droop * max(0.0, (t - 0.55) / 0.45) ** 2
        middle = Vector((*foot, 0)) + ahead * reach * t**1.4 + Vector((0, 0, rise))
        rows.append((middle + side * width / 2 * breadth, middle - side * width / 2 * breadth))
    faces = []
    for a, b, colour in zip(rows, rows[1:], shades, strict=False):
        faces.append((colour, [a[0], a[1], b[1], b[0]] if b[0] != b[1] else [a[0], a[1], b[0]]))
    return faces


def mesh(name, blades, dome):
    """Join the blades' faces with the normals of a dome of radius `dome`. Each has its own back:
    a double-sided material would turn the normals round on it, and leave it dark."""
    palette = kit.Palette(f"grass_{name}", {c: c for ramp in SHADES[name.split("_")[0]] for c in ramp}, rough=0.95)
    parts = []
    for colour in dict.fromkeys(c for c, _ in blades):
        verts, faces = [], []
        for c, points in blades:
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


def tuft(kind, variant, low=1.0):
    """A tile's worth of grass: clumps of different sizes around the middle that grow into each
    other and reach the tile's sides, so that no two variants have the same outline."""
    rng = random.Random(70 + variant)
    clumps = [(rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05), 1.0, 26)]
    turn = rng.uniform(0, math.tau)
    for i in range(6):
        yaw = turn + math.tau * (i + rng.uniform(-0.3, 0.3)) / 6
        out_from_middle = rng.uniform(0.29, 0.38)
        clumps.append((out_from_middle * math.cos(yaw), out_from_middle * math.sin(yaw), rng.uniform(0.62, 0.85), 12))
    blades = []
    for x, y, size, count in clumps:
        for i in range(count):
            yaw = math.tau * (i + rng.uniform(-0.45, 0.45)) / count
            lean = rng.uniform(0.3, 1.0)  # from nearly upright to bending over the ground
            foot = 0.09 * size * lean
            at = (x + foot * math.cos(yaw), y + foot * math.sin(yaw))
            k = size * rng.uniform(0.85, 1.12)
            shades = SHADES[kind][rng.choice((0, 1, 1, 2, 2))]
            height = (0.56 - 0.28 * lean) * k * low
            blades += blade(at, yaw, 0.38 * lean * k, height, 0.068, 0.16 * lean * k * low, shades)
    return mesh(f"{kind}_{variant}", blades, 0.7)


def long():
    rng = random.Random(11)
    blades = []
    for i in range(6):
        for j in range(6):
            at = (-0.42 + 0.168 * i + rng.uniform(-0.05, 0.05), -0.42 + 0.168 * j + rng.uniform(-0.05, 0.05))
            k = rng.uniform(0.8, 1.1)
            shades = SHADES["long"][rng.randrange(3)]
            blades += blade(at, rng.uniform(0, math.tau), 0.17 * k, 0.86 * k, 0.09, 0.06, shades)
    return mesh("long", blades, 1.0)


tufts = [tuft("tuft", v) for v in range(VARIANTS)]
ashen = [tuft("ash", v, 0.8) for v in range(VARIANTS)]
kit.export([*tufts, long(), *ashen], "tall_grass", out, blend)
