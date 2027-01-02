"""Puddles and beds of soft soil: patches the General tileset lays on the grass, nine tiles each
(nw n ne / w middle e / sw s se), so any size of patch is put together from their meshes.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/ground_patches.py

  puddle     (0x0c8-0x0da) rounded, filling its tiles inside a thin bank of brown soil
  soil_bed   (0x14b-0x14d, 0x10b-0x10d, 0x113-0x115) where berries grow: a low bed that starts
             a little over half a tile in at the sides and ends in the south row's upper half.
             The game also has it half a tile lower (0x103-0x105 and Fortree's 0x293-0x29c):
             `nw_low` ... start in the lower half of their tiles, `sw_low` ... end there.
             Lilycove's corners (0x273, 0x275, 0x27b, 0x27d) fill their tiles: `nw_wide` ...

Neither has a straight edge in the game: the puddle's bank steps in for a stretch of every tile,
and the bed's edge waves, with the lawn growing ragged over it. Each tile's edge starts and ends on
its line, so tiles still join.

People walk over both, so they are nearly flat. The puddle's water is the material
`water_puddle` (WorldLighting), and the whole bed is `soft_soil` (WorldTerrain's Grounds): soil.gdshader
draws the earth and the grass along its edge. For both, u is the distance from the edge, in tiles,
which the levels of detail Godot makes of a flat mesh would lose: their .glb.import turns them off.
The bed's v is how light its soil is: 0.5, and more or less on its clods, whose u is 1 and their
number: the shader leaves some out, others on each tile.
"""

import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

STEPS = 24  # segments of a tile's edge
NAMES = (("nw", "n", "ne"), ("w", "middle", "e"), ("sw", "s", "se"))
CRUMBS = ((-1, 1), (1, 1), (-2, 0), (0, 0), (2, 0), (-1, -1), (1, -1))
SHADED_BY_DISTANCE = ("water_puddle", "soft_soil")  # materials whose u is the distance from the edge
out, blend = kit.cli(kit.OVERWORLD_OUT)


class Patch:
    """One tile of a patch whose edge stands `margins` (west, north, east, south) in from its
    sides, with corners of `radius`. `uneven` says how far in the edge strays, by how far along
    the tile it is (0 to 1); it is 0 at both ends. Blender +X is east and +Y north; the origin
    is the middle."""

    def __init__(self, row, column, margins, radius, uneven):
        west, north, east, south = margins
        self.radius = radius
        self.uneven = uneven
        # the side the patch ends on, and where, per axis; None where it goes on
        self.x = {0: (-1, -0.5 + west), 1: None, 2: (1, 0.5 - east)}[column]
        self.y = {0: (1, 0.5 - north), 1: None, 2: (-1, -0.5 + south)}[row]

    def edge(self, inset, stray=1.0):
        """The patch's edge in this tile, moved `inset` inwards (outwards when negative), with
        `stray` of its unevenness."""
        points = []
        for i in range(STEPS + 1):
            along = i / STEPS
            x, y, inwards = self.line(along)
            d = inset + stray * self.uneven(along)
            points.append((x + inwards[0] * d, y + inwards[1] * d))
        return points

    def line(self, along):
        """The even edge at `along` (0 to 1): the point, and the direction into the patch."""
        if self.x and self.y:
            (sx, x), (sy, y) = self.x, self.y
            r = self.radius
            # straight up to the arc, round it, and straight on
            first, arc, last = 0.5 + sy * y - r, math.pi / 2 * r, 0.5 + sx * x - r
            s = along * (first + arc + last)
            if s < first:
                return x, sy * (s - 0.5), (-sx, 0)
            if s > first + arc:
                return sx * (first + arc + last - s - 0.5), y, (0, -sy)
            a = (s - first) / r
            c, n = math.cos(a), math.sin(a)
            return x - sx * r * (1 - c), y - sy * r * (1 - n), (-sx * c, -sy * n)
        if self.x:
            return self.x[1], along - 0.5, (-self.x[0], 0)
        return along - 0.5, self.y[1], (0, -self.y[0])

    def beyond(self):
        """The tile's corners on the patch's inner side, to close a polygon with an edge."""
        if self.x and self.y:
            return [(-self.x[0] * 0.5, -self.y[0] * 0.5)]
        if self.x:
            return [(-self.x[0] * 0.5, 0.5), (-self.x[0] * 0.5, -0.5)]
        return [(0.5, -self.y[0] * 0.5), (-0.5, -self.y[0] * 0.5)]

    @property
    def inside(self):
        return self.x is None and self.y is None


def upwards(points):
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1], strict=True))
    return points if area > 0 else points[::-1]


def build(patch, profile, colour_of):
    """Bands of ground along the edge, by a profile of (inset, height, share of the edge's
    unevenness), and the flat middle."""
    faces = []  # (colour, points, u per point)
    if patch.inside:
        z, deep = profile[-1][1], profile[-1][0]
        square = [(-0.5, -0.5, z), (0.5, -0.5, z), (0.5, 0.5, z), (-0.5, 0.5, z)]
        faces.append((colour_of(len(profile) - 1), square, deep))
    else:
        for k, ((d0, z0, s0), (d1, z1, s1)) in enumerate(zip(profile, profile[1:], strict=False)):
            a, b = patch.edge(d0, s0), patch.edge(d1, s1)
            for i in range(len(a) - 1):
                quad = [(*a[i], z0, d0), (*a[i + 1], z0, d0), (*b[i + 1], z1, d1), (*b[i], z1, d1)]
                faces.append((colour_of(k), upwards(quad), None))
        d, z, stray = profile[-1]
        rest = upwards([(*p, z) for p in patch.edge(d, stray) + patch.beyond()])
        faces.append((colour_of(len(profile) - 1), rest, d))
    parts = []
    for colour in dict.fromkeys(id(c) for c, _, _ in faces):
        own = [(c, p, d) for c, p, d in faces if id(c) == colour]
        verts = [q for _, p, _ in own for q in p]
        index, at = [], 0
        for _, p, _ in own:
            index.append(range(at, at + len(p)))
            at += len(p)
        ob = kit.from_pydata("patch", [v[:3] for v in verts], index, own[0][0])
        if getattr(own[0][0], "name", "") in SHADED_BY_DISTANCE:
            layer = ob.data.uv_layers.new(name="UVMap")
            flat = [max(0.0, q[3] if d is None else d) for _, p, d in own for q in p]
            for loop, u in zip(layer.data, flat, strict=True):
                loop.uv = (u, 0.5)
        parts.append(ob)
    return parts


# Where along each tile's edge a puddle's bank steps in (on the straight part of a corner), and
# which way it waves. A corner's edge runs from its west or east side to its north or south side.
STEPS_IN = (
    ((0.84, 1), (0.32, 1), (0.16, 1)),
    ((0.36, -1), (0.5, 0), (0.66, 1)),
    ((0.16, -1), (0.70, -1), (0.84, -1)),
)


def stepped_bank(row, column):
    """A puddle's bank: one soft step inwards for about a third of the tile, as in the sprites,
    at another place on each side, and a slight wave."""
    at, wave = STEPS_IN[row][column]

    def uneven(along):
        step = math.exp(-(((along - at) / 0.10) ** 4)) * 0.055
        return step + 0.010 * wave * math.sin(4 * math.pi * along)

    return uneven


def waving_edge(row, column):
    """The edge of a bed of soil: two slow waves, which leave and meet the next tile level."""
    rng = random.Random(100 + 3 * row + column)
    a, b = rng.uniform(0.6, 1.0) * rng.choice((-1, 1)), rng.uniform(-1.0, 1.0)

    def uneven(along):
        calm = math.sin(math.pi * along) ** 2
        return calm * (0.022 * a * math.sin(3 * math.pi * along) + 0.014 * b * math.sin(7 * math.pi * along))

    return uneven


def clod(x, y, z, size, uv, material, rng):
    """A lump of earth lying in the bed: uneven and a little flattened."""
    ob = kit.sphere("clod", size, (0, 0, 0), material, 7, 5, (1, 1, 1))
    kit.apply_transforms(ob)
    wave = [rng.uniform(0, 2 * math.pi) for _ in range(3)]
    wide, turn = rng.uniform(1.0, 1.45), rng.uniform(0, math.pi)
    for v in ob.data.vertices:
        a = math.atan2(v.co.y, v.co.x)
        k = (
            1
            + 0.13 * math.sin(2 * a + wave[0])
            + 0.10 * math.sin(3 * a + wave[1])
            + 0.08 * math.sin(40 * v.co.z + wave[2])
        )
        px, py = v.co.x * k * wide, v.co.y * k
        v.co = (
            x + px * math.cos(turn) - py * math.sin(turn),
            y + px * math.sin(turn) + py * math.cos(turn),
            z + v.co.z * 0.72,
        )
    while ob.data.uv_layers:
        ob.data.uv_layers.remove(ob.data.uv_layers[0])
    for loop in ob.data.uv_layers.new(name="UVMap").data:
        loop.uv = uv
    return ob


def puddle():
    kit.reset()
    soil = kit.Palette("puddle_bank", {"bank": "#8a605c", "wet": "#694654"}, rough=0.9)
    bank, wet = soil["bank"], soil["wet"]
    water = kit.material("water_puddle", base="#73bdf6", rough=0.3)
    # the bank rises out of the grass and dips to the water, whose u then runs from 0
    edge = [(-0.07, -0.01), (-0.035, 0.03), (0.0, 0.012), (0.12, 0.012), (0.24, 0.012), (0.36, 0.012)]
    profile = [(d, z, 1.0) for d, z in edge]
    colours = [bank, wet, water, water, water, water]
    pieces = []
    for row, names in enumerate(NAMES):
        for column, name in enumerate(names):
            # the water fills its tiles, so that where two puddles meet corner to corner (Route 104)
            # the banks beside a middle tile meet too
            patch = Patch(row, column, (0, 0, 0, 0), 0.46, stepped_bank(row, column))
            mesh = kit.join(build(patch, profile, lambda k: colours[k]), name)
            kit.apply_transforms(mesh)
            pieces.append(mesh)
    kit.export(pieces, "puddle", out, blend)


def soil_bed():
    kit.reset()
    soil = kit.material("soft_soil", base="#9c7373", rough=0.95)
    # a low heap of loose earth: up from under the lawn, a rounded rim, and a slight dip to the level middle
    edge = [(0.0, -0.01), (0.03, 0.028), (0.07, 0.056), (0.12, 0.070), (0.18, 0.066), (0.26, 0.058)]
    profile = [(d, z, max(0.0, 1.0 - 4.0 * d)) for d, z in edge]
    pieces = []
    # how far in from each side the bed's edge is, by what its pieces' names end in (the lawn covers about
    # 0.06 more)
    inset = {"": (0.56, 0.05, 0.54, 0.52), "_low": (0.56, 0.55, 0.54, 0.05), "_wide": (0.06, 0.05, 0.05, 0.52)}
    # (row, the columns, what their names end in, where its crumbs are)
    rows = [(row, (0, 1, 2), "", y) for row, y in enumerate((-0.18, 0.0, 0.2))]
    rows += [(row, (0, 1, 2), "_low", y) for row, y in ((0, -0.33), (2, 0.05))]
    rows += [(row, (0, 2), "_wide", y) for row, y in ((0, -0.18), (2, 0.2))]
    for row, columns, kind, middle in rows:
        for column in columns:
            name = NAMES[row][column] + kind
            patch = Patch(row, column, inset[kind], 0.38, waving_edge(row, column))
            parts = build(patch, profile, lambda _: soil)
            mesh = kit.join(parts + clods(patch, middle, soil, random.Random(3 * row + column)), name)
            kit.apply_transforms(mesh)
            pieces.append(mesh)
    kit.export(pieces, "soil_bed", out, blend)


def clods(patch, middle, soil, rng):
    """The sprites' marks on a tile of a bed: a patch of dark crumbs, and a few pale ones by themselves.
    `middle` is how far north the dark ones are."""
    cx, cy = rng.uniform(-0.12, 0.12), middle + rng.uniform(-0.06, 0.06)
    marks = [(cx + dx * 0.10, cy + dy * 0.09, rng.uniform(0.34, 0.46)) for dx, dy in CRUMBS]
    pale = ((-0.30, 0.24), (0.31, 0.10), (0.20, -0.30), (-0.12, -0.16), (0.05, 0.36), (-0.38, -0.04))
    pale += ((0.38, -0.12), (-0.22, -0.34), (0.16, 0.20), (-0.40, 0.38), (0.40, 0.34))
    marks += [(cx + dx, cy + dy, rng.uniform(0.55, 0.68)) for dx, dy in pale]
    west, east = patch.x[1] if patch.x and patch.x[0] < 0 else -0.6, patch.x[1] if patch.x and patch.x[0] > 0 else 0.6
    south, north = patch.y[1] if patch.y and patch.y[0] < 0 else -0.6, patch.y[1] if patch.y and patch.y[0] > 0 else 0.6
    parts = []  # with v counted from the top, as in the exported model
    for x, y, shade in marks:
        x, y = x + rng.uniform(-0.03, 0.03), y + rng.uniform(-0.03, 0.03)
        # inside the bed's rim, and the tile's sides, where the next tile's own begin
        if min(x - west, east - x, y - south, north - y) > 0.16 and max(abs(x), abs(y)) < 0.46:
            parts.append(clod(x, y, 0.060, rng.uniform(0.028, 0.052), (1.0 + len(parts), 1.0 - shade), soil, rng))
    return parts


puddle()
soil_bed()
