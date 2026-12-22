"""Rustboro's fountain (metatiles 0x338-0x34a): an octagonal pool with a bowl in its middle.

  blender -b --factory-startup -P tools/blender/overworld/rustboro_fountain.py [-- OUTDIR]

The origin is the middle of its 3x3 tiles, a flat side to the south.

The wall round the pool is plain cut blocks, a little uneven in tone: upright on both sides under a coping that slopes both
ways from a ridge along its middle (the sprite's line round the rim). Water rises from the bowl,
falls back into it, dribbles over its lip into the pool (the game draws no overflow).

The water moves in the game: WorldLighting draws the materials `water_pool`, `water_flow` and
`water_dribble` with the shaders of those names in assets/terrain, which read these UVs:
  water_pool  the place on the surface from the middle, 1 being where the falling water lands;
              the second set has how far the basin's wall is, in the same units, and 1
              where the jet lands in it or 0 where drops do
  water_flow  u counts the streams round the sheet, v is the time a drop takes, in seconds
  water_dribble  the same, counting the places that drip; the second set's u is 1 on the stone
              and 0 in the air
"""

import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

OUTER, INNER = 1.43, 1.0  # the wall's faces, from the middle to a flat side
EAVES, RIDGE = 0.55, 0.69  # where the coping's slopes start and meet
COURSES = (0.0, 0.215, 0.42)  # the wall's stones below the coping
WATER = 0.4
LIP = (0.56, 0.86)  # the bowl's rim: radius and height
LANDING = 0.555  # where the drops from it meet the pool
STREAMS = 8  # round the jet; pool.gdshader counts on it
DRIPS, LANDS = 13, 1.75  # as in dribble.gdshaderinc: places that drip, seconds to the pool
BOWL_WATER = 0.835
BOWL_LANDING = 0.29  # where the jet falls back
JET = 1.5
GRAVITY = 3.2  # tiles/s2: slow enough to follow by eye at this size
COLOURS = {
    "coping": "#e3e4e4",
    "coping_mark": "#cbced2",
    "block_mark": "#9ea5ae",
    "block_a": "#b7bcc3",
    "block_b": "#adb3bb",
    "block_c": "#c1c5ca",
    "bowl": "#dcdee0",
    "foot": "#9aa1aa",
}


def side_point(side, out, along, z):
    """A point of the wall: `out` from the middle, `along` its side from -1 to 1 (the mitres)."""
    a = side * math.pi / 4
    s = along * out * math.tan(math.pi / 8)
    return (out * math.sin(a) + s * math.cos(a), -out * math.cos(a) + s * math.sin(a), z)


def stone(mat, side, a0, a1, section):
    """One stone: a cross section of (out, z) points carried along a side from a0 to a1."""
    n = len(section)
    verts = [side_point(side, out, a, z) for a in (a0, a1) for out, z in section]
    faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    faces += [(i, i + n, (i + 1) % n + n, (i + 1) % n) for i in range(n)]
    ob = kit.from_pydata("stone", verts, faces, mat)
    kit._fix_normals(ob)
    kit.add_bevel(ob, 0.028, 2)
    return ob


def wall(rng, stones):
    parts, tones, last = [], ("block_a", "block_b", "block_c"), None
    for side in range(8):
        for course, (z0, z1) in enumerate(zip(COURSES, COURSES[1:], strict=False)):
            joints = [-1, 1] if course else [-1, 0, 1]
            for a0, a1 in zip(joints, joints[1:], strict=False):
                last = rng.choice([tone for tone in tones if tone != last])
                section = [(INNER, z0), (OUTER, z0), (OUTER, z1), (INNER, z1)]
                parts.append(stone(stones[last], side, a0, a1, section))
        z = COURSES[-1]
        middle = (OUTER + INNER) / 2
        coping = [(INNER, z), (OUTER, z), (OUTER, EAVES), (middle, RIDGE), (INNER, EAVES)]
        parts.append(stone(stones["coping"], side, -1, 1, coping))
    return parts


def marks(stones):
    """Short dashes on the stones' faces, the buildings' brick marks."""
    middle, slope = (OUTER + INNER) / 2, RIDGE - EAVES
    faces = {"coping_mark": [], "block_mark": []}

    def dash(colour, side, along, half, lower, upper):
        ends = [(along - half, lower), (along + half, lower), (along + half, upper), (along - half, upper)]
        faces[colour].append([side_point(side, out, a, z) for a, (out, z) in ends])

    def on_slope(t):  # from the eaves (0) to the ridge (1), a hair off the stone
        return (OUTER + (middle - OUTER) * t + 0.003, EAVES + slope * t + 0.005)

    for side in range(8):
        for along, t in ((-0.52, 0.32), (0.18, 0.62), (0.6, 0.3)):
            dash("coping_mark", side, along, 0.13, on_slope(t), on_slope(t + 0.2))
        for along, z in ((-0.62, 0.09), (0.35, 0.12), (-0.25, 0.3), (0.55, 0.33)):
            dash("block_mark", side, along, 0.12, (OUTER + 0.005, z), (OUTER + 0.005, z + 0.045))
    return [
        kit.from_pydata(
            "marks", [p for q in quads for p in q], [range(i, i + 4) for i in range(0, 4 * len(quads), 4)], stones[c]
        )
        for c, quads in faces.items()
    ]


def turned(name, profile, mat, segments=28):
    ob = kit.lathe(name, profile, mat=mat, segments=segments)
    kit.smooth(ob, 40)
    return ob


def sheet(name, mat, path, count, segments, leaves=0.0):
    """Water flowing down a surface of revolution; path is (radius, height, seconds). It runs on
    stone until `leaves` seconds."""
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
            u0, u1, v0, v1 = count * i / segments, count * (i + 1) / segments, path[k][2], path[k + 1][2]
            uvs += [(u0, 1 - v0), (u0, 1 - v1), (u1, 1 - v1), (u1, 1 - v0)]  # glTF's v runs down
    ob = with_uvs(kit.from_pydata(name, verts, faces, mat), uvs)
    for loop, (_, v) in zip(ob.data.uv_layers.new(name="Extra").data, uvs, strict=True):
        loop.uv = (float(1 - v <= leaves), 0.0)
    return ob


def with_uvs(ob, uvs):
    layer = ob.data.uv_layers.new(name="UVMap")
    for loop, uv in zip(layer.data, uvs, strict=True):
        loop.uv = uv
    for face in ob.data.polygons:
        face.use_smooth = True
    return ob


def surface(name, mat, radius, z, landing, jet, segments, turn=0.0):
    """Level water, its UVs measured from the middle in `landing`s."""
    ring = [2 * math.pi * i / segments + turn for i in range(segments)]
    points = [(radius * math.cos(a), radius * math.sin(a)) for a in ring]
    corners = [((0.0, 0.0), points[i], points[(i + 1) % segments]) for i in range(segments)]
    verts = [(x, y, z) for x, y in [*points, (0.0, 0.0)]]
    faces = [(segments, i, (i + 1) % segments) for i in range(segments)]
    ob = with_uvs(
        kit.from_pydata(name, verts, faces, mat), [(x / landing, 1 - y / landing) for c in corners for x, y in c]
    )
    to_wall = radius * math.cos(math.pi / segments) / landing
    for k, loop in enumerate(ob.data.uv_layers.new(name="Extra").data):
        loop.uv = (0.0 if k % 3 else to_wall, 1 - jet)
    return ob


def thrown(r0, z0, r1, z1, up, start=0.0, steps=10):
    """The path of water leaving (r0, z0) at `up` tiles/s and coming down at (r1, z1)."""
    end = (up + math.sqrt(up * up + 2 * GRAVITY * (z0 - z1))) / GRAVITY
    times = [end * i / steps for i in range(steps + 1)]
    return [(r0 + (r1 - r0) * t / end, z0 + up * t - GRAVITY * t * t / 2, start + t) for t in times]


def build():
    kit.reset()
    rng = random.Random(7)
    stones = kit.Palette("fountain", COLOURS, rough=1.0)
    pool = kit.material("water_pool", base="#6fb2b4", rough=0.3)
    flow = kit.material("water_flow", base="#e4f5f8", rough=0.3, double_sided=True)

    dribble = kit.material("water_dribble", base="#dcebed", rough=0.3, double_sided=True)

    parts = wall(rng, stones) + marks(stones)
    lip, top = LIP
    foot = [(0, 0.1), (0.3, 0.1), (0.3, 0.43), (0.22, 0.47), (0.2, 0.56), (0, 0.56)]
    parts.append(turned("foot", foot, stones["foot"]))
    # an upright side, which the camera sees and the drops run down
    bowl = [(0, 0.5), (0.24, 0.51), (0.44, 0.56), (lip - 0.04, 0.62), (lip - 0.01, 0.7), (lip, top - 0.025)]
    bowl += [(lip - 0.02, top), (lip - 0.06, top - 0.005), (lip - 0.1, 0.8), (0, 0.76)]
    parts.append(turned("bowl", bowl, stones["bowl"], 39))
    nozzle = [(0, 0.76), (0.1, 0.76), (0.08, 0.86), (0.05, 0.9), (0.05, 0.96), (0, 0.96)]
    parts.append(turned("nozzle", nozzle, stones["foot"], 14))

    parts.append(surface("pool", pool, (INNER + 0.01) / math.cos(math.pi / 8), WATER, LANDING, 0, 8, math.pi / 8))
    parts.append(surface("bowl water", pool, lip - 0.06, BOWL_WATER, BOWL_LANDING, 1, 28))
    # the jet, thin where it leaves the nozzle, opening as it falls
    up = math.sqrt(2 * GRAVITY * (JET - 0.95))
    rise = [
        (r * (0.35 + 0.65 * min(1, t)), z, t) for r, z, t in thrown(0.05, 0.95, BOWL_LANDING, BOWL_WATER, up, 0, 14)
    ]
    parts.append(sheet("jet", flow, rise, STREAMS, 32))
    # drops creep over the lip and down the bowl's side, gather speed and fall off its foot
    over = [(lip - 0.07, BOWL_WATER + 0.004, 0.0), (lip - 0.03, top + 0.01, 0.2), (lip + 0.008, top - 0.015, 0.4)]
    over += [(lip + 0.002, 0.7, 1.05), (lip - 0.03, 0.62, 1.35), (LANDING - 0.015, 0.54, 1.54), (LANDING, WATER, LANDS)]
    parts.append(sheet("dribble", dribble, over, DRIPS, 39, 1.35))
    kit.export([kit.join(parts, "rustboro_fountain")], "rustboro_fountain", *kit.cli(kit.OVERWORLD_OUT))


build()
