"""Puddles and beds of soft soil: patches the General tileset lays on the grass, nine tiles each
(nw n ne / w middle e / sw s se), so any size of patch is put together from their meshes.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/ground_patches.py

  puddle     (0x0c8-0x0da) rounded, filling its tiles inside a thin bank of brown soil
  soil_bed   (0x14b-0x14d, 0x10b-0x10d, 0x113-0x115) where berries grow: a low bed that starts
             a little over half a tile in at the sides and ends in the south row's upper half

People walk over both, so they are nearly flat. The puddle's water is the material
`water_puddle` (WorldLighting); its u is the distance from the bank, in tiles, which the levels
of detail Godot makes of a flat mesh would lose: puddle.glb.import turns them off.
"""

import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

ARC = 8  # segments of a rounded corner
NAMES = (("nw", "n", "ne"), ("w", "middle", "e"), ("sw", "s", "se"))
out, blend = kit.cli(kit.OVERWORLD_OUT)


class Patch:
    """One tile of a patch whose edge stands `margins` (west, north, east, south) in from its
    sides, with corners of `radius`. Blender +X is east and +Y north; the origin is the middle."""

    def __init__(self, row, column, margins, radius):
        west, north, east, south = margins
        self.radius = radius
        # the side the patch ends on, and where, per axis; None where it goes on
        self.x = {0: (-1, -0.5 + west), 1: None, 2: (1, 0.5 - east)}[column]
        self.y = {0: (1, 0.5 - north), 1: None, 2: (-1, -0.5 + south)}[row]

    def edge(self, inset):
        """The patch's edge in this tile, moved `inset` inwards (outwards when negative)."""
        if self.x and self.y:
            (sx, x), (sy, y) = self.x, self.y
            r = self.radius
            cx, cy = x - sx * r, y - sy * r
            points = [(x - sx * inset, -sy * 0.5)]
            for i in range(ARC + 1):
                a = math.pi / 2 * i / ARC
                points.append((cx + sx * (r - inset) * math.cos(a), cy + sy * (r - inset) * math.sin(a)))
            return [*points, (-sx * 0.5, y - sy * inset)]
        if self.x:
            return [(self.x[1] - self.x[0] * inset, t) for t in (-0.5, 0.5)]
        return [(t, self.y[1] - self.y[0] * inset) for t in (-0.5, 0.5)]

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


def build(patch, profile, colour_of, uvs=False):
    """Bands of ground along the edge, by a profile of (inset, height), and the flat middle."""
    faces = []  # (colour, points, u per point)
    if patch.inside:
        z, deep = profile[-1][1], profile[-1][0]
        square = [(-0.5, -0.5, z), (0.5, -0.5, z), (0.5, 0.5, z), (-0.5, 0.5, z)]
        faces.append((colour_of(len(profile) - 1), square, deep))
    else:
        for k, ((d0, z0), (d1, z1)) in enumerate(zip(profile, profile[1:], strict=False)):
            a, b = patch.edge(d0), patch.edge(d1)
            for i in range(len(a) - 1):
                quad = [(*a[i], z0, d0), (*a[i + 1], z0, d0), (*b[i + 1], z1, d1), (*b[i], z1, d1)]
                faces.append((colour_of(k), upwards(quad), None))
        d, z = profile[-1]
        rest = upwards([(*p, z) for p in patch.edge(d) + patch.beyond()])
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
        if uvs and getattr(own[0][0], "name", "") == "water_puddle":
            layer = ob.data.uv_layers.new(name="UVMap")
            flat = [max(0.0, q[3] if d is None else d) for _, p, d in own for q in p]
            for loop, u in zip(layer.data, flat, strict=True):
                loop.uv = (u, 0.5)
        parts.append(ob)
    return parts


def puddle():
    kit.reset()
    soil = kit.Palette("puddle_bank", {"bank": "#8a605c", "wet": "#694654"}, rough=0.9)
    bank, wet = soil["bank"], soil["wet"]
    water = kit.material("water_puddle", base="#73bdf6", rough=0.3)
    # the bank rises out of the grass and dips to the water, whose u then runs from 0
    profile = [(-0.07, -0.01), (-0.035, 0.03), (0.0, 0.012), (0.12, 0.012), (0.24, 0.012), (0.36, 0.012)]
    colours = [bank, wet, water, water, water, water]
    pieces = []
    for row, names in enumerate(NAMES):
        for column, name in enumerate(names):
            patch = Patch(row, column, (0.08, 0.08, 0.08, 0.08), 0.42)
            mesh = kit.join(build(patch, profile, lambda k: colours[k], uvs=True), name)
            kit.apply_transforms(mesh)
            pieces.append(mesh)
    kit.export(pieces, "puddle", out, blend)


def soil_bed():
    kit.reset()
    names = {"soil": "#9c7373", "fringe": "#6f4b55", "furrow": "#84595c", "clod": "#bd948b"}
    palette = kit.Palette("soil", names, rough=0.95)
    colours = {key: palette[key] for key in names}
    profile = [(-0.03, -0.01), (0.02, 0.035), (0.10, 0.06)]
    shades = [colours["fringe"], colours["soil"], colours["soil"]]
    pieces = []
    for row, tiles in enumerate(NAMES):
        for column, name in enumerate(tiles):
            patch = Patch(row, column, (0.64, 0.12, 0.62, 0.60), 0.24)
            parts = build(patch, profile, lambda k: shades[k])
            x0 = patch.x[1] + 0.12 if column == 0 else -0.5
            x1 = patch.x[1] - 0.12 if column == 2 else 0.5
            y0 = patch.y[1] + 0.12 if row == 2 else -0.5
            y1 = patch.y[1] - 0.12 if row == 0 else 0.5
            rng = random.Random(3 * row + column)
            # crumbs of soil on a loose grid, some dark and some pale, clear of the edge
            for i in range(4):
                for j in range(4):
                    x, y = -0.375 + i * 0.25 + rng.uniform(-0.07, 0.07), -0.375 + j * 0.25 + rng.uniform(-0.07, 0.07)
                    if not (x0 + 0.05 < x < x1 - 0.05 and y0 + 0.05 < y < y1 - 0.05):
                        continue
                    r = rng.uniform(0.035, 0.06)
                    colour = colours["clod" if (i + j) % 3 == 0 else "furrow"]
                    parts.append(kit.sphere("clod", r, (x, y, 0.06), colour, 7, 5, (1.25, 1, 0.55)))
            mesh = kit.join(parts, name)
            kit.apply_transforms(mesh)
            pieces.append(mesh)
    kit.export(pieces, "soil_bed", out, blend)


puddle()
soil_bed()
