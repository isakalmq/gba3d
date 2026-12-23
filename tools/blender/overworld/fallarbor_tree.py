"""The clipped tree of Fallarbor and Routes 113 and 114: three cushions of leaves on a crooked trunk.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/fallarbor_tree.py \
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/fallarbor_tree.glb. The Fallarbor tileset draws it two tiles by two
(0x206 0x207 over 0x20e 0x20f, 0x204 0x205 over 0x20c 0x20d on ash, and packed in a wood as
0x26b-0x276), always the same way round: a cushion at the lower left, one at the right a little
higher and one on top, each a flat oval with a dark rim and a dusting of light leaves along its
upper edge, over a short brown trunk with its roots spread. In a wood the trees stand two tiles
apart in rows a tile apart, so the mesh is kept small.

Units are tiles, the front faces -Y, and the origin is the trunk's foot on the ground.
"""

import math
import os
import random
import sys

import bmesh
from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

COLOURS = {
    "leaf": "#98b95f",
    "tuft": "#bfe487",
    "rim": "#65802f",
    "bark": "#a4724c",
    "root": "#8a5a38",
}
# each cushion: its middle, its width and depth from the middle, and its height above and below.
# They step back as they rise, so that the game's camera sees all three, as the sprite does.
CUSHIONS = (
    ((-0.43, -0.26, 0.80), (0.54, 0.45), (0.29, 0.22)),
    ((0.45, -0.02, 1.14), (0.53, 0.45), (0.29, 0.22)),
    ((-0.02, 0.30, 1.62), (0.57, 0.46), (0.30, 0.22)),
)
SIDES = 22
RINGS = (74, 57, 41, 26, 11, -4, -30, -62)  # degrees above the middle: the lower bands are the dark rim
RIM = 5  # the ring it starts under
LUMPS = ((0, 1), (34, 6), (66, 9))  # clumps of leaves: how far down from the top, and how many there


def cushion(add, palette, middle, across, tall, seed):
    """A plump oval of leaves in soft round clumps, which scallop its edge, dark below, and with a
    dusting of light leaves along the far edge of its top."""
    middle = Vector(middle)
    scale = lambda up: Vector((*across, tall[0] if up > 0 else tall[1]))  # noqa: E731

    lumps = []
    for k, (down, count) in enumerate(LUMPS):
        for i in range(count):
            up, turn = math.radians(88 - down * 1.25), math.tau * (i + k % 2 / 2) / count + 0.5 * seed
            lumps.append(Vector((math.cos(up) * math.cos(turn), math.cos(up) * math.sin(turn), math.sin(up))))

    def point(up, turn, out=1.0):
        ball = Vector((math.cos(up) * math.cos(turn), math.cos(up) * math.sin(turn), math.sin(up)))
        near = min((ball - lump).length for lump in lumps)
        out *= 0.8 + 0.26 * math.sqrt(max(0.0, 1 - (near / 0.42) ** 2))
        return middle + ball * scale(up) * out

    bm = bmesh.new()
    top, foot = bm.verts.new(point(math.pi / 2, 0)), bm.verts.new(point(-math.pi / 2, 0))
    loops = [
        [bm.verts.new(point(math.radians(up), math.tau * (i + r % 2 / 2) / SIDES)) for i in range(SIDES)]
        for r, up in enumerate(RINGS)
    ]
    dark = set()
    for i in range(SIDES):
        j = (i + 1) % SIDES
        bm.faces.new((top, loops[0][i], loops[0][j]))
        dark.add(bm.faces.new((foot, loops[-1][j], loops[-1][i])))
        for r, (a, b) in enumerate(zip(loops, loops[1:])):
            # rings are turned half a step from each other, which splits the band in even triangles
            faces = [(a[i], b[i], a[j]), (a[j], b[i], b[j])] if r % 2 == 0 else [(a[i], b[i], b[j]), (a[i], b[j], a[j])]
            for f in faces:
                face = bm.faces.new(f)
                if r >= RIM:
                    dark.add(face)
    bm.faces.index_update()
    under = {f.index for f in dark}
    ob = add("leaf", bm, 180)
    u = (palette.keys.index("rim") + 0.5) / len(palette.keys)
    for f in ob.data.polygons:
        if f.index in under:
            for k in f.loop_indices:
                ob.data.uv_layers.active.data[k].uv = (u, 0.5)

    # the dusting: two rows of small scales side by side, a gap in each, as the sprite's checks
    rng = random.Random(40 + seed)
    bm = bmesh.new()
    for row, (up, first, count) in enumerate(((47, 52, 6), (64, 66, 4))):
        for i in range(count):
            turn = math.radians(first + 18 * (1 + 0.45 * row) * i + rng.uniform(-3, 3))
            high = math.radians(up + rng.uniform(-3, 3))
            size = rng.uniform(0.125, 0.16)
            ring = []
            for x, y in ((0, -1), (0.62, -0.1), (0.4, 0.75), (-0.4, 0.75), (-0.62, -0.1)):
                ring.append(bm.verts.new(point(high + y * size, turn + x * size / math.cos(high), 1.01)))
            heart = bm.verts.new(point(high, turn, 1.045))
            for a, b in zip(ring, ring[1:] + ring[:1]):
                bm.faces.new((a, b, heart))
    add("tuft", bm, 180)


def branch(add, points, radii, sides=7):
    """A tapering limb through `points`."""
    bm = bmesh.new()
    loops = []
    points = [Vector(p) for p in points]
    for i, (p, r) in enumerate(zip(points, radii, strict=True)):
        along = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
        u = along.cross(Vector((0, 1, 0))).normalized()
        v = along.cross(u)
        loops.append(
            [
                bm.verts.new(p + (u * math.cos(math.tau * k / sides) + v * math.sin(math.tau * k / sides)) * r)
                for k in range(sides)
            ]
        )
    for a, b in zip(loops, loops[1:]):
        for k in range(sides):
            bm.faces.new((a[k], a[(k + 1) % sides], b[(k + 1) % sides], b[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    middle = (points[0] + points[1]) / 2
    if sum((f.calc_center_median() - middle).dot(f.normal) for f in bm.faces[:sides]) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    add("bark", bm, 60)


def trunk(add):
    branch(
        add,
        [(0, 0, -0.08), (0.0, 0, 0.2), (0.06, 0.02, 0.52), (0.04, 0.14, 0.92), (-0.02, 0.28, 1.45)],
        [0.17, 0.13, 0.12, 0.09, 0.06],
    )
    branch(add, [(0.03, 0, 0.3), (-0.16, -0.1, 0.5), (-0.38, -0.22, 0.64)], [0.09, 0.07, 0.05])
    branch(add, [(0.05, 0, 0.5), (0.24, -0.01, 0.76), (0.42, -0.02, 0.96)], [0.09, 0.07, 0.05])
    # the roots, spread on the ground
    bm = bmesh.new()
    for i in range(6):
        turn = math.tau * (i + 0.25) / 6 + 0.2 * math.sin(2.7 * i)
        d, side = Vector((math.cos(turn), math.sin(turn), 0)), Vector((-math.sin(turn), math.cos(turn), 0))
        reach = 0.31 + 0.05 * math.cos(3.1 * i)
        a = [bm.verts.new(d * 0.08 + side * s * 0.075 + Vector((0, 0, -0.02))) for s in (-1, 1)]
        top = bm.verts.new(d * 0.1 + Vector((0, 0, 0.2)))
        tip = bm.verts.new(d * reach + Vector((0, 0, -0.01)))
        bm.faces.new((a[0], tip, top))
        bm.faces.new((tip, a[1], top))
    add("root", bm, 30)


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    palette = kit.Palette("fallarbor_tree", COLOURS, rough=0.8)
    parts = []

    def add(colour, bm, angle):
        """`bm` in one of the colours, smooth where its faces meet at less than `angle`."""
        parts.append(kit.from_bmesh(colour, bm))
        palette.paint(parts[-1], colour)
        kit.smooth(parts[-1], angle)
        return parts[-1]

    trunk(add)
    for i, spec in enumerate(CUSHIONS):
        cushion(add, palette, *spec, seed=i)
    tree = kit.join(parts, "fallarbor_tree")
    kit.apply_transforms(tree)
    kit.export([tree], "fallarbor_tree", out, blend)


main()
