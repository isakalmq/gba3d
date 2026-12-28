"""The small tree that Cut fells (misc/cuttable_tree.png), wherever the game has one.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/cut_tree.py \\
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/cut_tree.glb

A tile across, and all of it smooth round balls:

  - the cap, one big pale puff of balls that melt into each other
  - four large dark green balls under it, one at each corner of the tile, the front right one the largest
  - a small pale ball at the left side alone, between the front one and the back one
  - the underside, a ring of darker balls round a short red trunk
  - four pale buds on the ground at the trunk's foot

A clump of balls that melt into each other is one surface (`Clump`), and where two clumps meet there is a crease.
The colour of every spot is a place on a ramp: paler the higher in its clump it is and the more it faces up, and
darker in the creases (`hollow`), so that the clumps read as separate from above, where the sun lights them all alike.

Units are tiles, the front faces -Y. The origin is the trunk's foot, in the middle of the tile.
"""

import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

NAME = "cut_tree"
GREENS = ("#0b2c1c", "#0f4320", "#1c6416", "#2f7f13", "#58990f", "#85b80d", "#aad20e", "#bde012")
REDS = ("#4a1a22", "#6b252c", "#86353a", "#9c4444")
RAMP = 256  # the texture's width and height


class Clump:
    """Balls that melt into each other: each (middle, size), sizes across, deep and up.

    `melt` is how far from each other they start to, `green` the ramp from the clump's underside to its top.
    """

    def __init__(self, balls, melt, green, turns, rows):
        self.middles = np.array([middle for middle, _ in balls], float)
        self.sizes = np.array([size for _, size in balls], float)
        self.melt, self.green, self.turns, self.rows = melt, green, turns, rows

    def outside(self, points):
        """How far each point is outside the clump, below 0 inside it."""
        apart = points[..., None, :] - self.middles
        scaled = np.linalg.norm(apart / self.sizes, axis=-1)
        slope = np.maximum(np.linalg.norm(apart / self.sizes**2, axis=-1), 1e-9)
        far = scaled * (scaled - 1) / slope
        near = far.min(-1, keepdims=True)
        return near[..., 0] - self.melt * np.log(np.exp((near - far) / self.melt).sum(-1))

    def normals(self, points):
        step = 1e-3 * np.eye(3)
        slope = np.stack([self.outside(points + s) - self.outside(points - s) for s in step], -1)
        return slope / np.linalg.norm(slope, axis=-1, keepdims=True)

    def surface(self):
        """Points on it, a row from its top down for each turn: where rays from its middle leave it."""
        polar = np.linspace(0, math.pi, self.rows + 1)[:, None]
        turn = np.arange(self.turns)[None] * math.tau / self.turns
        ways = np.stack([np.sin(polar) * np.cos(turn), np.sin(polar) * np.sin(turn), np.cos(polar) + 0 * turn], axis=-1)
        middle = self.middles.mean(0)
        near, far = np.zeros(ways.shape[:2]), np.ones(ways.shape[:2])
        for _ in range(30):
            half = (near + far) / 2
            inside = self.outside(middle + ways * half[..., None]) < 0
            near, far = np.where(inside, half, near), np.where(inside, far, half)
        return middle + ways * near[..., None]


def ball(middle, size, green, turns=20, rows=12):
    return Clump([(middle, size)], 0.01, green, turns, rows)


def crown():
    """The clumps above the ground."""
    cap = [((0, 0.0, 0.855), (0.225, 0.225, 0.215)), ((0, -0.105, 0.755), (0.245, 0.235, 0.240))]
    cap += [((side * 0.185, 0.0, 0.765), (0.185, 0.225, 0.215)) for side in (-1, 1)]
    cap += [((0, 0.13, 0.78), (0.22, 0.20, 0.21))]
    made = [Clump(cap, 0.026, (0.16, 0.90), 40, 20)]
    made.append(ball((-0.255, -0.200, 0.53), (0.200, 0.195, 0.185), (0.18, 0.48)))
    made.append(ball((0.240, -0.165, 0.54), (0.250, 0.245, 0.230), (0.18, 0.50), 24, 14))
    made += [ball((side * 0.250, 0.215, 0.55), (0.200, 0.195, 0.185), (0.18, 0.48)) for side in (-1, 1)]
    made.append(ball((-0.415, 0.01, 0.56), (0.080, 0.110, 0.095), (0.50, 0.92), 14, 9))
    under = [((0, 0, 0.42), (0.27, 0.27, 0.17))]
    for turn in range(8):
        angle = math.radians(45 * turn + 22.5)
        under.append(((0.215 * math.cos(angle), 0.215 * math.sin(angle), 0.385), (0.145, 0.145, 0.125)))
    made.append(Clump(under, 0.012, (0.06, 0.36), 32, 12))
    return made


def buds():
    made = []
    for x, y, size in ((-0.155, -0.165, 1.0), (0.155, -0.165, 1.0), (-0.215, 0.02, 0.85), (0.215, 0.02, 0.85)):
        out = np.array([x, y]) / math.hypot(x, y)
        halves = [((x + s * out[1] * 0.02, y - s * out[0] * 0.02, 0.045), np.full(3, 0.052 * size)) for s in (-1, 1)]
        made.append(Clump(halves, 0.004, (0.38, 0.76), 12, 7))
    return made


def trunk():
    """Round, and wider at the foot."""
    return Clump(
        [((0, 0, 0.02), (0.185, 0.185, 0.13)), ((0, 0, 0.20), (0.135, 0.135, 0.22))], 0.03, (0.25, 0.85), 20, 12
    )


def hollow(points, normals, clumps):
    """How shut in by the clumps each point is, 0 in the open to 1 in a crease."""
    shut = np.zeros(points.shape[:-1])
    for far, weight in ((0.03, 0.40), (0.07, 0.35), (0.14, 0.25)):
        room = np.min([c.outside(points + normals * far) for c in clumps], axis=0)
        shut += weight * np.clip(1 - room / far, 0, 1)
    return shut


class Mesh:
    """Smooth faces, with a place on the ramps for every vertex."""

    def __init__(self):
        self.verts, self.normals, self.places, self.faces = [], [], [], []

    def add(self, clump, clumps, row):
        points = clump.surface()
        normals = clump.normals(points)
        low, high = clump.green
        tall = points[..., 2]
        tall = (tall - tall.min()) / (tall.max() - tall.min())
        up = np.clip(0.20 + 0.30 * normals[..., 2] + 0.50 * tall, 0, 1)
        shut = hollow(points, normals, clumps)
        light = (low + (high - low) * up) * (1 - 0.65 * shut)
        others = [c for c in clumps if c is not clump]
        hidden = np.min([c.outside(points) for c in others], axis=0) < -0.012
        hidden |= points[..., 2] < -0.05
        kept = {}

        def vertex(j, i):
            spot = (j, i % clump.turns if 0 < j < clump.rows else 0)
            if spot not in kept:
                kept[spot] = len(self.verts)
                self.verts.append(tuple(points[spot]))
                self.normals.append(tuple(normals[spot]))
                self.places.append((0.01 + 0.98 * float(np.clip(light[spot], 0, 1)), row))
            return kept[spot]

        for j in range(clump.rows):
            for i in range(clump.turns):
                spots = dict.fromkeys(
                    (k, n % clump.turns if 0 < k < clump.rows else 0)
                    for k, n in ((j, i), (j + 1, i), (j + 1, i + 1), (j, i + 1))
                )
                if not all(hidden[spot] for spot in spots):
                    self.faces.append(tuple(vertex(*spot) for spot in spots))

    def object(self, material):
        ob = kit.from_pydata(NAME, self.verts, self.faces, material)
        layer = ob.data.uv_layers.new()
        for loop, uv in zip(ob.data.loops, layer.data, strict=True):
            uv.uv = self.places[loop.vertex_index]
        for face in ob.data.polygons:
            face.use_smooth = True
        ob.data.normals_split_custom_set_from_vertices(self.normals)
        return ob


def ramps():
    """The texture's path: the reds in its lower half, the greens in its upper."""
    rows = []
    for ramp in (REDS, GREENS):
        stops = np.linspace(0, 1, len(ramp))
        channels = [[int(h[1 + 2 * c : 3 + 2 * c], 16) / 255 for h in ramp] for c in range(3)]
        rows += [
            np.stack([np.interp(np.linspace(0, 1, RAMP), stops, c) for c in channels], -1)
        ] * 128  # high, or they run together from afar
    pixels = np.concatenate([np.array(rows), np.ones((len(rows), RAMP, 1))], -1).astype(np.float32)
    image = bpy.data.images.new(NAME, RAMP, len(rows))
    image.pixels.foreach_set(pixels.ravel())
    image.filepath_raw = path = os.path.join(kit._TMP, NAME + ".png")
    image.save()
    bpy.data.images.remove(image)
    return path


def build():
    kit.reset()
    leaves, stem = [*crown(), *buds()], trunk()
    mesh = Mesh()
    for clump in leaves:
        mesh.add(clump, [*leaves, stem], 0.75)
    mesh.add(stem, [*leaves, stem], 0.25)
    return mesh.object(kit.material(NAME, tex=ramps(), rough=0.95))


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.export([build()], NAME, out, blend)
