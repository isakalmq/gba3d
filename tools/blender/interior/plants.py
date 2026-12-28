"""What the berry trees (overworld/berry_trees.py) are made of: thick smooth leaves, balls, stems and flowers.

A `Plant` collects them as one mesh. The colour of every spot is a place on a ramp from dark to light, so
that leaves are darker where they meet and paler at their tips, as the sprites draw them.

Units are tiles, the front faces -Y, and the origin is the plant's foot, in the middle of its tile.
"""

import math
import os
import random
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kit  # noqa: E402
from clump import Clump  # noqa: E402

UP = np.array([0.0, 0.0, 1.0])
# the outline of a leaf: how wide it is at its stalk, how far along it is widest, and where it is cut across
SHAPES = {
    "pointed": (0.45, 0.42, (0, 0.14, 0.30, 0.47, 0.64, 0.79, 0.91, 1)),
    "round": (0.40, 0.55, (0, 0.17, 0.37, 0.58, 0.77, 0.90, 0.975, 1)),
    "blade": (0.70, 0.40, (0, 0.14, 0.30, 0.47, 0.64, 0.79, 0.91, 1)),
}
# round a leaf's cross-section: across (-1 to 1) and through (1 its upper side)
RING = [(-1, 0), (-0.55, 0.8), (0, 1), (0.55, 0.8), (1, 0), (0, -0.8)]
# the same for a leaf with a narrow edge of another colour
RIMMED = [(-1, 0), (-0.58, 0.75), (0, 1), (0.58, 0.75), (1, 0), (0.58, -0.6), (0, -0.8), (-0.58, -0.6)]


def outline(shape, s):
    """How wide a leaf is at `s` of its length, 1 at its widest."""
    stalk, widest, _ = SHAPES[shape]
    if s <= widest:
        return stalk + (1 - stalk) * math.sin(math.pi / 2 * s / widest)
    beyond = min((s - widest) / (1 - widest), 1)
    return max(math.sqrt(1 - beyond**2.2) if shape == "round" else math.cos(math.pi / 2 * beyond), 0)


def way(azimuth, lift=0.0):
    """The direction `azimuth` degrees round from the right (-90 is the front) and `lift` degrees up."""
    a, e = math.radians(azimuth), math.radians(lift)
    return np.array([math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)])


def unit(v):
    return v / np.linalg.norm(v)


class Paint:
    """The ramps a file's plants use, a row each in one texture."""

    WIDE, ROW = 64, 32  # high rows, or they run together from afar

    def __init__(self, name, colours):
        self.name, self.colours, self.rows = name, colours, []

    def row(self, ramp, edge=None):
        """The row of a ramp. The ramp of a leaf's edge is the next row, so nothing lies between them."""
        wanted = [ramp, edge] if edge else [ramp]
        for i in range(len(self.rows)):
            if self.rows[i : i + len(wanted)] == wanted:
                return i
        self.rows += wanted
        return len(self.rows) - len(wanted)

    def material(self):
        pixels = np.ones((len(self.rows) * self.ROW, self.WIDE, 4), np.float32)
        for i, ramp in enumerate(self.rows):
            stops = [[int(c[1 + 2 * k : 3 + 2 * k], 16) / 255 for k in range(3)] for c in self.colours[ramp]]
            for k in range(3):
                line = np.interp(np.linspace(0, 1, self.WIDE), np.linspace(0, 1, len(stops)), [s[k] for s in stops])
                pixels[i * self.ROW : (i + 1) * self.ROW, :, k] = line
        image = bpy.data.images.new(self.name, self.WIDE, len(pixels))
        image.pixels.foreach_set(pixels.ravel())
        image.filepath_raw = path = os.path.join(kit._TMP, self.name + ".png")
        image.save()
        bpy.data.images.remove(image)
        return kit.material(self.name, tex=path, rough=0.95)


class Plant:
    def __init__(self, paint, seed):
        self.paint, self.rng = paint, random.Random(seed)
        self.verts, self.places, self.faces = [], [], []

    # -- the parts -------------------------------------------------------------------------------

    def grid(self, rings, places, row):
        """Skin over rings of points, closed at both ends (each a point if its ring has one)."""
        ids, first = [], len(self.faces)
        for ring, us in zip(rings, places, strict=True):
            ids.append(range(len(self.verts), len(self.verts) + len(ring)))
            self.verts += [np.asarray(p, float) for p in ring]
            self.places += [(min(max(u[0], 0), 1), row + u[1]) for u in us]
        for a, b in zip(ids, ids[1:]):
            n = max(len(a), len(b))
            for k in range(n):
                corners = [a[k % len(a)], a[(k + 1) % len(a)], b[(k + 1) % len(b)], b[k % len(b)]]
                self.faces.append(tuple(dict.fromkeys(corners)))
        for end, turned in ((ids[0], True), (ids[-1], False)):
            if len(end) > 2:
                self.faces.append(tuple(reversed(end)) if turned else tuple(end))
        if self._volume(first) < 0:  # wound inside out: the game draws a face from its front only
            self.faces[first:] = [face[::-1] for face in self.faces[first:]]

    def leaf(
        self,
        at,
        azimuth,
        length,
        width,
        ramp,
        *,
        lift=0.0,
        droop=0.0,
        shape="pointed",
        edge=None,
        shade=(0.15, 0.95),
        thick=0.32,
        cup=0.0,
        roll=0.0,
        cuts=None,
    ):
        """A thick leaf from `at`: `lift` degrees up at its stalk and bending `droop` degrees down on its way
        to the tip. `cup` raises its long sides, `edge` is the ramp of a rim, `roll` turns it about itself,
        and `cuts` are the places it is cut across, fewer for a small one."""
        row = self.paint.row(ramp, edge)
        level = way(azimuth)
        side = np.cross(UP, level)
        spot, last, rings, places = np.array(at, float), 0.0, [], []
        for s in cuts or SHAPES[shape][2]:
            wide = outline(shape, s) if s < 1 else 0
            angle = math.radians(lift - droop * (s + last) / 2)
            spot = spot + (s - last) * length * (level * math.cos(angle) + UP * math.sin(angle))
            last = s
            here = math.radians(lift - droop * s)
            normal = UP * math.cos(here) - level * math.sin(here)
            turned = math.radians(roll)
            across = side * math.cos(turned) + normal * math.sin(turned)
            through = normal * math.cos(turned) - side * math.sin(turned)
            half = width * wide / 2
            base = shade[0] + (shade[1] - shade[0]) * s**0.8
            if not wide:
                rings.append([spot])
                places.append([(base, 1 if edge else 0)])
                continue
            ring, us = [], []
            for x, y in RIMMED if edge else RING:
                ring.append(spot + across * (x * half) + through * (y * half * thick + cup * half * x * x))
                us.append(
                    (base + (0.05 * y if y > 0 else 0.22 * y) - 0.10 * (x == 0), 1 if edge and abs(x) == 1 else 0)
                )
            rings.append(ring)
            places.append(us)
        self.grid(rings, places, row)

    def whorl(self, count, z, length, width, ramp, *, r=0.0, turn=0.0, uneven=1.0, at=(0, 0), **leaf):
        """Leaves all round, from a ring `r` wide at height z. The first one faces the front, `turn` degrees on."""
        for k in range(count):
            azimuth = -90 + turn + 360 * k / count + uneven * self.rng.uniform(-5, 5)
            foot = np.array([at[0], at[1], z]) + way(azimuth) * r
            grown = 1 + uneven * self.rng.uniform(-0.06, 0.06)
            self.leaf(foot, azimuth, length * grown, width * grown, ramp, **leaf)

    def ball(self, at, size, ramp, *, shade=(0.25, 0.95), turns=14, rows=9, facing=UP):
        """A ball, or an egg with a size across, deep and up; `facing` is where its own up points."""
        size = np.array([size] * 3 if np.isscalar(size) else size, float)
        up = unit(np.asarray(facing, float))
        right = unit(np.cross((0, 1, 0) if abs(up[1]) < 0.9 else (0, 0, 1), up))
        deep = np.cross(up, right)
        rings, places = [], []
        for j in range(rows + 1):
            polar = math.pi * (1 - j / rows)
            ring, us = [], []
            for i in range(turns if 0 < j < rows else 1):
                a = math.tau * i / turns
                n = np.array([math.sin(polar) * math.cos(a), math.sin(polar) * math.sin(a), math.cos(polar)])
                p = n * size
                out = right * n[0] + deep * n[1] + up * n[2]
                ring.append(np.asarray(at, float) + right * p[0] + deep * p[1] + up * p[2])
                us.append((shade[0] + (shade[1] - shade[0]) * (0.5 + 0.5 * out[2]), 0))
            rings.append(ring)
            places.append(us)
        self.grid(rings, places, self.paint.row(ramp))

    def clump(self, balls, ramp, *, melt=0.03, shade=(0.15, 0.95), turns=28, rows=16):
        """Balls that melt into each other (clump.Clump): (middle, size) each."""
        made = Clump(balls, melt, shade, turns, rows)
        points = made.surface()
        normals = made.normals(points)
        tall = points[..., 2]
        tall = (tall - tall.min()) / (tall.max() - tall.min())
        shut = np.zeros(tall.shape)  # in the creases between the balls
        for far, weight in ((0.04, 0.5), (0.09, 0.5)):
            shut += weight * np.clip(1 - made.outside(points + normals * far) / far, 0, 1)
        light = np.clip(0.2 + 0.3 * normals[..., 2] + 0.5 * tall, 0, 1) * (1 - 0.8 * shut)
        light = shade[0] + (shade[1] - shade[0]) * light
        rings, places = [], []
        for j in reversed(range(rows + 1)):
            n = turns if 0 < j < rows else 1
            rings.append([points[j, i] for i in range(n)])
            places.append([(light[j, i], 0) for i in range(n)])
        self.grid(rings, places, self.paint.row(ramp))

    def stem(self, points, radii, ramp, *, shade=(0.35, 0.8), turns=10, steps=3):
        """A round stem through points, as wide at each as `radii` says."""
        points, radii = np.array(points, float), np.array(radii, float)
        t = np.arange(len(points))
        fine = np.linspace(0, len(points) - 1, (len(points) - 1) * steps + 1)
        # a curve through the points, straight on at its ends
        bent = np.stack([_spline(t, points[:, k], fine) for k in range(3)], -1)
        wide = np.maximum(_spline(t, radii, fine), 0.005)
        ways = np.gradient(bent, axis=0)
        rings, places = [], []
        for i, (p, d, r) in enumerate(zip(bent, ways, wide, strict=True)):
            d = unit(d)
            right = unit(np.cross((0, 1, 0) if abs(d[1]) < 0.9 else (1, 0, 0), d))
            deep = np.cross(d, right)
            turn = [math.tau * k / turns for k in range(turns)]
            rings.append([p + (right * math.cos(a) + deep * math.sin(a)) * r for a in turn])
            places.append([(shade[0] + (shade[1] - shade[0]) * i / (len(bent) - 1), 0)] * turns)
        self.grid(rings, places, self.paint.row(ramp))

    def flower(self, at, facing, size, petals, heart, *, count=5, heart_size=0.34, turn=0.0, deep=0.30):
        """A flat open flower `size` across: round petals and a ball in the middle."""
        up = unit(np.asarray(facing, float))
        right = unit(np.cross(UP, up) if abs(up[2]) < 0.95 else np.array([1.0, 0, 0]))
        over = np.cross(up, right)
        r = size / 2
        lobe = r * min(0.56, 2.5 / count)
        for k in range(count):
            a = math.radians(turn + 90) + math.tau * k / count
            out = right * math.cos(a) + over * math.sin(a)
            self._petal(np.asarray(at) + out * (r - lobe), out, up, lobe, r, deep, petals)
        self.ball(np.asarray(at) + up * r * 0.18, r * heart_size, heart, turns=8, rows=6, shade=(0.5, 0.95))

    def _petal(self, at, out, up, lobe, r, deep, ramp):
        across = np.cross(up, out)
        rings, places = [], []
        for j in range(6):
            polar = math.pi * (1 - j / 5)
            ring = []
            for i in range(8 if 0 < j < 5 else 1):
                a = math.tau * i / 8
                n = (math.sin(polar) * math.cos(a), math.sin(polar) * math.sin(a), math.cos(polar))
                ring.append(at + out * (n[0] * lobe * 1.15) + across * (n[1] * lobe) + up * (n[2] * r * deep))
            rings.append(ring)
            places.append([(0.35 + 0.6 * j / 5, 0)] * len(ring))
        self.grid(rings, places, self.paint.row(ramp))

    def bowl(self, profile, ramp, *, at=(0, 0, 0), shade=(0.1, 0.95), turns=28):
        """A round shape standing at `at`: (radius, height) from its foot, up over the rim and in."""
        at = np.asarray(at, float)
        lows, highs = min(z for _, z in profile), max(z for _, z in profile)
        rings, places = [], []
        for r, z in profile:
            rings.append([at + UP * z + way(360 * k / turns) * r for k in range(turns)] if r else [at + UP * z])
            light = shade[0] + (shade[1] - shade[0]) * (z - lows) / (highs - lows)
            places.append([(light, 0)] * len(rings[-1]))
        self.grid(rings, places, self.paint.row(ramp))

    def skirt(self, top, hem, wide, ramp, edge, *, narrow=0.02, lobes=7, turn=0.0, shade=(0.15, 1), flare=1.3):
        """A tier of a fir tree in one piece: from a point (or `narrow`) at `top` out to `wide` at `hem`, ending
        in soft round lobes with a rim of the ramp `edge`. A higher `flare` keeps it narrow for longer."""
        row, each = self.paint.row(ramp, edge), 8
        turns = lobes * each
        # how far down the tier, how far in from its outside, how light, and whether it is the rim
        cuts = [(0, 0, 0.95, 0), (0.3, 0, 1, 0), (0.55, 0, 0.92, 0), (0.75, 0, 0.8, 0), (0.86, 0, 0.75, 0)]
        cuts += [(0.89, 0, 0.8, 1), (0.97, 0, 0.7, 1), (1, 0.03, 0.4, 1), (0.95, 0.10, 0.2, 1), (0.80, 0.24, 0, 1)]
        rings, places = [], []
        for down, inside, light, rim in cuts:
            ring, us = [], []
            for k in range(turns):
                lobe = abs(math.cos(math.pi * k / each)) ** 0.6  # 0 between two lobes, 1 on one
                r = narrow + (wide - narrow) * math.sin(math.pi / 2 * down) ** flare
                r = max(r * (1 - 0.13 * (1 - lobe) * down**4) - inside, 0.01)
                z = top - (top - hem) * down + 0.22 * (top - hem) * (1 - lobe) * down**3
                ring.append(UP * z + way(turn + 360 * k / turns) * r)
                us.append((shade[0] + (shade[1] - shade[0]) * light * (1 - 0.28 * (1 - lobe) * down**3), rim))
            rings.append(ring)
            places.append(us)
        self.grid(rings, places, row)

    # -- placing and finishing -------------------------------------------------------------------

    def spot(self, x, z, sink=0.0):
        """The place on what is there already that covers (x, z) for someone in front and above, and which
        way a flower there would look."""
        look = np.array([0, math.cos(math.radians(35)), -math.sin(math.radians(35))])
        start = np.array([x, 0, z]) - look * 5
        points = np.array(self.verts)
        a, b, c = (points[[f[i] for f in self._triangles()]] for i in range(3))
        e1, e2 = b - a, c - a
        p = np.cross(look, e2)
        det = (e1 * p).sum(-1)
        det = np.where(abs(det) < 1e-12, 1e-12, det)
        s = start - a
        u = (s * p).sum(-1) / det
        q = np.cross(s, e1)
        v = (q @ look) / det
        far = (e2 * q).sum(-1) / det
        hit = (u >= 0) & (v >= 0) & (u + v <= 1)
        if not hit.any():
            raise ValueError(f"nothing at {x}, {z}")
        away = start + look * far[hit].min()
        return away + look * sink, unit(0.5 * unit(away - np.array([0, 0.1, z - 0.15])) - 0.8 * look)

    def flowers(self, spots, size, petals, heart, **flower):
        """Flowers on what is there already, at (x, z) seen from the front."""
        for at, facing in [self.spot(x, z, -0.08) for x, z in spots]:
            self.flower(at, facing, size, petals, heart, **flower)

    def berries(self, spots, size, ramp, **ball):
        """Berries on what is there already, a little way in."""
        wide = size if np.isscalar(size) else size[0]
        for at, _ in [self.spot(x, z, -0.85 * wide) for x, z in spots]:
            self.ball(at, size, ramp, **ball)

    def tilt(self, first, pivot, degrees):
        """Tips what was added since there were `first` vertices over towards the front, about `pivot`."""
        a, pivot = math.radians(degrees), np.asarray(pivot, float)
        turned = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
        self.verts[first:] = [pivot + turned @ (v - pivot) for v in self.verts[first:]]

    def scale(self, by):
        self.verts = [v * by for v in self.verts]

    def _triangles(self, first=0):
        return [(f[0], f[i], f[i + 1]) for f in self.faces[first:] for i in range(1, len(f) - 1)]

    def _volume(self, first):
        """What the faces from `first` on enclose, below 0 if they face inwards."""
        a, b, c = np.array([[self.verts[i] for i in t] for t in self._triangles(first)]).transpose(1, 0, 2)
        return (a * np.cross(b, c)).sum() / 6

    def object(self, name, material):
        ob = kit.from_pydata(name, [tuple(v) for v in self.verts], self.faces, material)
        layer = ob.data.uv_layers.new()
        rows = len(self.paint.rows)
        for loop, uv in zip(ob.data.loops, layer.data, strict=True):
            u, row = self.places[loop.vertex_index]
            uv.uv = (0.02 + 0.96 * u, (row + 0.5) / rows)
        for face in ob.data.polygons:
            face.use_smooth = True
        return ob


def _spline(t, values, fine):
    """A smooth curve through values at t (Catmull-Rom)."""
    slope = np.gradient(values, t) if len(t) > 1 else np.zeros(1)
    i = np.clip(np.searchsorted(t, fine, side="right") - 1, 0, len(t) - 2)
    s = fine - t[i]
    a, b, da, db = values[i], values[i + 1], slope[i], slope[i + 1]
    return a * (2 * s**3 - 3 * s**2 + 1) + da * (s**3 - 2 * s**2 + s) + b * (3 * s**2 - 2 * s**3) + db * (s**3 - s**2)
