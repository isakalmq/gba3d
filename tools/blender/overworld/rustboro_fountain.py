"""Rustboro's fountain (metatiles 0x338-0x34a): an octagonal pool with a bowl in its middle.

  blender -b --factory-startup -P tools/blender/overworld/rustboro_fountain.py [-- OUTDIR]

The origin is the middle of its 3x3 tiles, a flat side to the south.

The wall round the pool is dressed stone: upright on both sides under a coping that slopes both
ways from a ridge along its middle (the sprite's line round the rim). Water rises from the bowl,
falls back into it, runs over its lip and drops into the pool.

The water moves in the game: WorldLighting draws the materials `water_pool` and `water_flow` with
assets/terrain/pool.gdshader and flow.gdshader, which read these UVs:
  water_pool  the place on the surface from the middle, 1 being where the falling water lands
  water_flow  u once round the sheet, v the time a drop takes to get there, in seconds
"""

import math
import os
import random
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

OUTER, INNER = 1.43, 1.0  # the wall's faces, from the middle to a flat side
EAVES, RIDGE = 0.55, 0.69  # where the coping's slopes start and meet
COURSES = (0.0, 0.215, 0.42)  # the wall's stones below the coping
WATER = 0.4
LIP = (0.56, 0.86)  # the bowl's rim: radius and height
LANDING = 0.68  # where the water that runs over it meets the pool
BOWL_WATER = 0.835
BOWL_LANDING = 0.29  # where the jet falls back
JET = 1.5
GRAVITY = 3.2  # tiles/s2: slow enough to follow by eye at this size


def stone_image():
    """Weathered limestone that tiles: broad stains, fine grain and a few pits."""
    size, rng = 256, np.random.default_rng(3)
    fy, fx = np.meshgrid(np.fft.fftfreq(size) * size, np.fft.fftfreq(size) * size, indexing="ij")
    f = np.hypot(fx, fy)

    def noise(lo, hi):
        band = np.exp(-((f / hi) ** 2)) * (1 - np.exp(-((f / lo) ** 2)))
        n = np.fft.ifft2(np.fft.fft2(rng.standard_normal((size, size))) * band).real
        return n / n.std()

    grain = noise(20, 70)
    tone = 0.88 + 0.02 * noise(1, 4) + 0.016 * noise(5, 14) + 0.02 * grain
    tone -= 0.12 * np.clip(noise(14, 30) - 1.9, 0, 1)
    warm = 0.006 * noise(1, 5)
    rgb = np.stack([tone + warm, tone, tone - warm], -1).clip(0, 1)
    img = bpy.data.images.new("fountain_stone", size, size)
    img.pixels = np.concatenate([rgb, np.ones((size, size, 1))], -1).astype(np.float32).ravel()
    path = os.path.join(tempfile.mkdtemp(prefix="fountain_"), "fountain_stone.png")
    img.filepath_raw, img.file_format = path, "PNG"
    img.save()
    bpy.data.images.remove(img)
    return path


def side_point(side, out, along, z):
    """A point of the wall: `out` from the middle, `along` its side from -1 to 1 (the mitres)."""
    a = side * math.pi / 4
    s = along * out * math.tan(math.pi / 8)
    return (out * math.sin(a) + s * math.cos(a), -out * math.cos(a) + s * math.sin(a), z)


def stone(rng, mat, side, a0, a1, section):
    """One stone: a cross section of (out, z) points carried along a side from a0 to a1."""
    n = len(section)
    verts = [side_point(side, out, a, z) for a in (a0, a1) for out, z in section]
    faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    faces += [(i, i + n, (i + 1) % n + n, (i + 1) % n) for i in range(n)]
    ob = kit.from_pydata("stone", verts, faces, mat)
    kit._fix_normals(ob)
    # each stone is cut from another part of the texture, so neighbours differ in tone
    kit.uv_box(ob, 1.1, offset=(rng.random(), rng.random()))
    kit.add_bevel(ob, 0.014, 2)
    return ob


def wall(rng, mat):
    parts = []
    for side in range(8):
        for course, (z0, z1) in enumerate(zip(COURSES, COURSES[1:], strict=False)):
            joints = [-1, 0.03, 1] if course else [-1, -0.42, 0.45, 1]
            for a0, a1 in zip(joints, joints[1:], strict=False):
                out = OUTER - rng.random() * 0.012
                section = [(INNER, z0), (out, z0), (out, z1), (INNER, z1)]
                parts.append(stone(rng, mat, side, a0, a1, section))
        z = COURSES[-1]
        middle = (OUTER + INNER) / 2
        coping = [(INNER, z), (OUTER, z), (OUTER, EAVES), (middle, RIDGE), (INNER, EAVES)]
        parts.append(stone(rng, mat, side, -1, 1, coping))
    return parts


def turned(name, profile, mat, segments=28):
    """A turned stone, its texture wrapped round it."""
    ob = kit.lathe(name, profile, mat=mat, segments=segments)
    kit.uv_box(ob, 1.1)
    kit.smooth(ob, 40)
    return ob


def sheet(name, mat, path, segments=32):
    """Water flowing down a surface of revolution; path is (radius, height, seconds)."""
    n = len(path)
    verts = [
        (r * math.cos(2 * math.pi * i / segments), r * math.sin(2 * math.pi * i / segments), z)
        for i in range(segments)
        for r, z, _ in path
    ]
    faces, uvs = [], []
    for i in range(segments):
        for k in range(n - 1):
            j = (i + 1) % segments
            faces.append((i * n + k, i * n + k + 1, j * n + k + 1, j * n + k))
            u0, u1, v0, v1 = i / segments, (i + 1) / segments, path[k][2], path[k + 1][2]
            uvs += [(u0, 1 - v0), (u0, 1 - v1), (u1, 1 - v1), (u1, 1 - v0)]  # glTF's v runs down
    return with_uvs(kit.from_pydata(name, verts, faces, mat), uvs)


def with_uvs(ob, uvs):
    layer = ob.data.uv_layers.new(name="UVMap")
    for loop, uv in zip(layer.data, uvs, strict=True):
        loop.uv = uv
    for face in ob.data.polygons:
        face.use_smooth = True
    return ob


def surface(name, mat, radius, z, landing, segments, turn=0.0):
    """Level water, its UVs measured from the middle in `landing`s."""
    ring = [2 * math.pi * i / segments + turn for i in range(segments)]
    points = [(radius * math.cos(a), radius * math.sin(a)) for a in ring]
    ob = kit.from_pydata(name, [(x, y, z) for x, y in points], [range(segments)], mat)
    return with_uvs(ob, [(x / landing, 1 - y / landing) for x, y in points])


def thrown(r0, z0, r1, z1, up, start=0.0, steps=10):
    """The path of water leaving (r0, z0) at `up` tiles/s and coming down at (r1, z1)."""
    end = (up + math.sqrt(up * up + 2 * GRAVITY * (z0 - z1))) / GRAVITY
    times = [end * i / steps for i in range(steps + 1)]
    return [(r0 + (r1 - r0) * t / end, z0 + up * t - GRAVITY * t * t / 2, start + t) for t in times]


def build():
    kit.reset()
    rng = random.Random(7)
    image = stone_image()
    dry = kit.material("fountain_stone", tex=image, tint="#ebe8dd", rough=0.95, bump=1.6)
    wet = kit.material("fountain_stone_wet", tex=image, tint="#9aa39c", rough=0.5, bump=1.0)
    pool = kit.material("water_pool", base="#6fb2b4", rough=0.3)
    flow = kit.material("water_flow", base="#e4f5f8", rough=0.3, double_sided=True)

    parts = wall(rng, dry)
    # the waterline: wet stone just inside the wall
    r = (INNER - 0.004) / math.cos(math.pi / 8)
    ring = [(r * math.cos((i + 0.5) * math.pi / 4), r * math.sin((i + 0.5) * math.pi / 4)) for i in range(8)]
    verts = [(x, y, z) for z in (WATER - 0.02, WATER + 0.045) for x, y in ring]
    band = kit.from_pydata("waterline", verts, [(i, i + 8, (i + 1) % 8 + 8, (i + 1) % 8) for i in range(8)], wet)
    kit.uv_box(band, 1.1)
    parts.append(band)

    lip, top = LIP
    foot = [(0, 0.1), (0.27, 0.1), (0.27, 0.44), (0.19, 0.48), (0.15, 0.58), (0.2, 0.66), (0, 0.66)]
    parts.append(turned("foot", foot, wet))
    bowl = [(0, 0.63), (0.2, 0.64), (0.4, 0.7), (lip - 0.03, 0.79), (lip, top - 0.025), (lip - 0.02, top)]
    bowl += [(lip - 0.06, top - 0.005), (lip - 0.1, 0.8), (0, 0.76)]
    parts.append(turned("bowl", bowl, dry))
    nozzle = [(0, 0.76), (0.1, 0.76), (0.08, 0.86), (0.05, 0.9), (0.05, 0.96), (0, 0.96)]
    parts.append(turned("nozzle", nozzle, wet, 14))

    parts.append(surface("pool", pool, r + 0.03, WATER, LANDING, 8, math.pi / 8))
    parts.append(surface("bowl water", pool, lip - 0.06, BOWL_WATER, BOWL_LANDING, 28))
    # the jet, thin where it leaves the nozzle, opening as it falls
    up = math.sqrt(2 * GRAVITY * (JET - 0.95))
    rise = [
        (r * (0.35 + 0.65 * min(1, t)), z, t) for r, z, t in thrown(0.05, 0.95, BOWL_LANDING, BOWL_WATER, up, 0, 14)
    ]
    parts.append(sheet("jet", flow, rise, 24))
    # over the lip and down into the pool
    over = [(lip - 0.07, BOWL_WATER + 0.004, 0.0), (lip - 0.03, top + 0.012, 0.12)]
    over += thrown(lip + 0.012, top + 0.006, LANDING, WATER, 0, 0.2, 7)
    parts.append(sheet("fall", flow, over, 40))
    kit.export([kit.join(parts, "rustboro_fountain")], "rustboro_fountain", *kit.cli(kit.OVERWORLD_OUT))


build()
