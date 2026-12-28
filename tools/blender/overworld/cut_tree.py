"""The small tree that Cut fells (misc/cuttable_tree.png), wherever the game has one.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/cut_tree.py \\
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/cut_tree.glb

Drawn after the sprite, a tile across, and after a painted turnaround of it. The crown is three
storeys of smooth round bulges that run into each other, each storey a green of its own:

  - the cap, a pale dome that widens into the next storey, and whose edge hangs down over the skirt
    in tongues, two of them side by side at the front
  - the skirt, two rings of wide drooping bulges with paler patches on the shoulders at both sides
  - the cushion underneath, darker and narrower

It stands on a stout trunk with flat sides, with a few leaves of its own sprouting at the foot.

The bulges are shape, the tongues and the patches are paint. The texture is painted here too (`painting`): a
band for the skirt and one for the cushion, going round the tree and up it, and under them a ramp of greens for
the top of the cap and the sprouts and one of browns for the trunk.

Units are tiles, the front faces -Y. The origin is the trunk's foot, in the middle of the tile.
"""

import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector, noise

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

NAME = "cut_tree"
GREENS = ("#17480f", "#1f6416", "#368412", "#4f9c14", "#78bd18", "#a8dc24")
BROWNS = ("#5a2416", "#7a3620", "#9c4a2e", "#b05a38")
# the bell, the cap and the middle of the skirt in one: radius and height, from the top down
BELL = ((0.0, 0.945), (0.110, 0.928), (0.200, 0.875), (0.252, 0.800), (0.272, 0.725), (0.285, 0.672), (0.325, 0.630))
BELL += ((0.368, 0.570), (0.398, 0.495), (0.415, 0.420), (0.408, 0.345), (0.350, 0.280), (0.0, 0.250))
CAP = 0.90  # above this the bell is plain, below it the cap is painted
WIDE, ROWS = 1024, 192  # the texture's width, and the rows of a band
BANDS = {"skirt": (0.22, 0.92), "cushion": (0.14, 0.48)}  # from which height to which
# the rings, a bulge each: angle (0 is east, -90 the front), size, and how much lower than the others it hangs
SHOULDERS = ((-90, 1.05, 0.01), (-38, 0.98, 0.0), (12, 1.0, 0.01), (62, 1.0, 0.0), (115, 1.03, 0.01))
SHOULDERS += ((166, 0.98, 0.0), (218, 1.0, 0.01))
SKIRT = ((-90, 1.10, 0.02), (-45, 0.94, 0.0), (0, 1.06, 0.01), (46, 0.95, -0.02), (91, 1.03, 0.0))
SKIRT += ((136, 0.95, 0.01), (180, 1.06, 0.01), (225, 0.94, 0.0))
CUSHION = ((-67, 1.0, 0.0), (-20, 1.0, 0.01), (25, 0.96, 0.0), (70, 1.0, 0.01))
CUSHION += ((114, 0.98, 0.0), (158, 1.0, 0.01), (202, 0.98, 0.01), (247, 1.0, 0.0))
# the paint: angle, height, half its width and half its height, and its green on the ramp
HEM = 0.665  # how low the cap's green reaches between its tongues
CROWN = 0.855  # how low the palest leaves at the top of the cap reach
# the cap's leaves, from one angle to the next, and how much paler or darker than the cap each is
LEAVES = ((-122, 0.02), (-58, -0.07), (-8, -0.02), (40, -0.08), (92, 0.01), (140, -0.07), (188, -0.02), (238, 0.02))
TONGUES = ((-110, 0.615, 0.050, 0.085), (-70, 0.620, 0.046, 0.080))
TONGUES += ((-31, 0.625, 0.090, 0.055),)
TONGUES += ((14, 0.605, 0.055, 0.070), (52, 0.635, 0.095, 0.045), (97, 0.605, 0.050, 0.075))
TONGUES += ((134, 0.635, 0.095, 0.045), (178, 0.610, 0.055, 0.070), (217, 0.635, 0.090, 0.050))
PATCHES = ((-60, 0.47, 0.13, 0.075, 0.50), (-122, 0.47, 0.12, 0.080, 0.50), (-92, 0.41, 0.15, 0.090, 0.50))
PATCHES += ((30, 0.45, 0.12, 0.080, 0.49), (92, 0.42, 0.14, 0.090, 0.50), (150, 0.46, 0.12, 0.075, 0.49))
PATCHES += ((-20, 0.42, 0.075, 0.095, 0.64), (6, 0.43, 0.065, 0.075, 0.62), (-10, 0.49, 0.085, 0.050, 0.75))
PATCHES += ((8, 0.51, 0.055, 0.040, 0.73), (200, 0.42, 0.070, 0.095, 0.64), (190, 0.49, 0.085, 0.050, 0.75))
PATCHES += ((172, 0.50, 0.055, 0.045, 0.72), (62, 0.44, 0.075, 0.085, 0.63), (74, 0.49, 0.085, 0.045, 0.74))
TRUNK = ((-0.05, 0.215, 0.60), (0.03, 0.175, 0.95), (0.13, 0.135, 0.80), (0.42, 0.125, 0.10))  # height, radius, light
SPROUTS = ((-36, 0.230, 0.72), (-62, 0.190, 0.87), (4, 0.180, 0.62), (214, 0.230, 0.67), (240, 0.200, 0.87))
SPROUTS += ((178, 0.180, 0.77), (75, 0.160, 0.77), (112, 0.150, 0.67))  # angle, length, green
RAISED = 0.12  # how much higher the crown stands than its measures here say
UP = Vector((0, 0, 1))


def flat(angle):
    return Vector((math.cos(math.radians(angle)), math.sin(math.radians(angle)), 0))


# -- the paint ---------------------------------------------------------------------------------
def cap_green(height):
    """Where on the ramp the cap's green lies, paler towards its top."""
    return 0.75 + 0.23 * np.clip((height - 0.64) / 0.30, 0, 1)


def shade(ramp, light):
    """The ramp's colour for each light, 0 to 1."""
    channels = [[int(h[1 + 2 * c : 3 + 2 * c], 16) / 255 for h in ramp] for c in range(3)]
    return np.stack([np.interp(light, np.linspace(0, 1, len(ramp)), c) for c in channels], -1)


def painting():
    """The texture's path."""
    turn = (np.arange(WIDE) + 0.5) / WIDE * 360

    def grid(band):
        low, high = BANDS[band]
        return np.meshgrid(turn, low + (np.arange(ROWS) + 0.5) / ROWS * (high - low))

    def away(angles, angle):
        return (angles - angle + 180) % 360 - 180

    def inside(angles, heights, spot, radius):
        """1 inside an oval painted on a bulge, 0 outside, with a narrow soft edge."""
        angle, height, wide, tall = spot
        d = np.hypot(np.radians(away(angles, angle)) * radius / wide, (heights - height) / tall)
        return np.clip((1 - d) * min(wide, tall) / 0.010 + 0.5, 0, 1)

    def bulges(angles, heights, ring, middle, tall):
        """How high each spot is on the bulge it belongs to, from -1 to 1."""
        apart = np.stack([np.abs(away(angles, angle)) for angle, _, _ in ring])
        low = np.array([low for _, _, low in ring])[apart.argmin(0)]
        return np.clip((heights - middle + low) / tall, -1, 1)

    a, z = grid("skirt")
    light = np.where(
        z > 0.50, 0.43 + 0.04 * bulges(a, z, SHOULDERS, 0.53, 0.13), 0.35 + 0.17 * bulges(a, z, SKIRT, 0.40, 0.17)
    )
    for *spot, green in PATCHES:
        cover = inside(a, z, spot, 0.46)
        light = light * (1 - cover) + (green + 0.4 * (z - spot[1])) * cover
    cap = cap_green(z) - 0.5 * np.clip(HEM - z, 0, 1)
    for (start, tone), (end, _) in zip(LEAVES, LEAVES[1:]):
        half = (end - start) / 2
        across = (half - np.abs(away(a, start + half))) * math.radians(1) * 0.26
        cap = cap + tone * np.clip(across / 0.010 + 0.5, 0, 1)
    top = CROWN - 0.020 * np.abs(np.sin(np.radians(3.5 * away(a, -90))))
    cap = cap + 0.05 * np.clip((z - top) / 0.010 + 0.5, 0, 1)
    waves = 0.010 * np.sin(np.radians(3 * a + 20)) + 0.008 * np.sin(np.radians(7 * a))
    hem = np.clip((z - HEM - waves) / 0.010 + 0.5, 0, 1)
    for spot in TONGUES:
        hem = np.maximum(hem, inside(a, z, spot, 0.36))
    bands = [light * (1 - hem) + cap * hem]

    a, z = grid("cushion")
    bands.append(0.13 + 0.09 * bulges(a, z, CUSHION, 0.32, 0.15))

    ramp = np.tile((np.arange(WIDE) + 0.5) / WIDE, (ROWS // 2, 1))
    rows = [shade(BROWNS, ramp), shade(GREENS, ramp)] + [shade(GREENS, band) for band in reversed(bands)]
    pixels = np.concatenate(rows)
    pixels = np.concatenate([pixels, np.ones((*pixels.shape[:2], 1))], -1).astype(np.float32)
    image = bpy.data.images.new(NAME, WIDE, len(pixels))
    image.pixels.foreach_set(pixels.ravel())
    image.filepath_raw = os.path.join(kit._TMP, NAME + ".png")
    image.save()
    path = image.filepath_raw
    bpy.data.images.remove(image)
    return path


def on_band(band, angle, height):
    """Where on the texture a spot of a storey is. The texture repeats round the tree."""
    low, high = BANDS[band]
    row = 1 + (len(BANDS) - 1 - list(BANDS).index(band))  # from the bottom, after the ramps
    along = min(max((height - low) / (high - low), 0.02), 0.98)
    return angle / 360, (row + along) / (1 + len(BANDS))


def on_ramp(light, bark=False):
    return 0.02 + 0.96 * min(max(light, 0.0), 1.0), (0.25 if bark else 0.75) / (1 + len(BANDS))


# -- the shape ---------------------------------------------------------------------------------
class Ball:
    """A ball drawn out along three ways of its own: across, out from the trunk, and up."""

    def __init__(self, band, angle, out, height, size, segments):
        self.band, self.size, self.segments = band, size, segments
        self.ways = (UP.cross(flat(angle)), flat(angle), UP)
        self.middle = flat(angle) * out + UP * height

    def at(self, direction):
        return self.middle + sum((w * (direction.dot(w) * s) for w, s in zip(self.ways, self.size)), Vector())

    @property
    def rows(self):
        return range(self.segments * 5 // 9 + 1)

    def spot(self, j, turn):
        """A point of its surface and its normal, in rows from its top down."""
        polar = math.pi * j / (len(self.rows) - 1)
        way = Vector((math.sin(polar) * math.cos(turn), math.sin(polar) * math.sin(turn), math.cos(polar)))
        return self.at(way), self.normal(way)

    def normal(self, direction):
        return sum((w * (direction.dot(w) / s) for w, s in zip(self.ways, self.size)), Vector()).normalized()

    def depth(self, point):
        """Below 1 inside it."""
        d = point - self.middle
        return math.sqrt(sum((d.dot(w) / s) ** 2 for w, s in zip(self.ways, self.size)))


class Bell:
    """The outline BELL spun round the trunk, with a Ball's ways to ask about it."""

    band, segments = "skirt", 36

    def __init__(self):
        self.rows = []
        spots = [Vector(spot) for spot in BELL]
        ends = [Vector((-spots[1].x, spots[1].y)), *spots, Vector((-spots[-2].x, spots[-2].y))]
        for a, b, c, d in zip(ends, ends[1:], ends[2:], ends[3:]):
            two, three = 2 * a - 5 * b + 4 * c - d, 3 * b - a - 3 * c + d
            for t in (0.0, 0.5):  # a smooth curve through the outline, and the way it goes
                at = b + ((c - a) * t + two * t * t + three * t**3) / 2
                self.rows.append((at, (c - a) + 2 * two * t + 3 * three * t * t))
        self.rows.append((spots[-1], Vector((-1, 0))))
        self.heights = [at.y for at, _ in self.rows[::-1]]
        self.radii = [at.x for at, _ in self.rows[::-1]]

    def spot(self, j, turn):
        at, along = self.rows[j]
        out = Vector((math.cos(turn), math.sin(turn), 0))
        return out * at.x + UP * at.y, (out * -along.y + UP * along.x).normalized()

    def depth(self, point):
        if not self.heights[0] < point.z < self.heights[-1]:
            return 2.0
        return point.xy.length / max(1e-6, float(np.interp(point.z, self.heights, self.radii)))


def balls():
    """The crown's. A ball's size is (across, out, up)."""
    made = [Bell()]
    for angle, size, low in SHOULDERS:
        made.append(Ball("skirt", angle, 0.250, 0.530 - low, (0.180 * size, 0.150 * size, 0.120 * size), 18))
    for angle, size, low in SKIRT:
        made.append(Ball("skirt", angle, 0.312, 0.395 - low, (0.182 * size, 0.178 * size, 0.165 * size), 20))
    made.append(Ball("cushion", 0, 0, 0.32, (0.30, 0.30, 0.155), 20))
    for angle, size, low in CUSHION:
        made.append(Ball("cushion", angle, 0.225, 0.315 - low, (0.150 * size, 0.140 * size, 0.140 * size), 16))
    return made


class Mesh:
    """Faces with a normal for every vertex and a spot on the texture for every corner."""

    def __init__(self):
        self.verts, self.normals, self.faces, self.uvs = [], [], [], []

    def vertex(self, at, normal):
        self.verts.append(at)
        self.normals.append(normal.normalized())
        return len(self.verts) - 1

    def face(self, corners, uvs):
        self.faces.append(tuple(corners))
        self.uvs.extend(uvs)

    def object(self, material):
        ob = kit.from_pydata(NAME, self.verts, self.faces, material)
        layer = ob.data.uv_layers.new()
        for loop, uv in zip(layer.data, self.uvs, strict=True):
            loop.uv = uv
        for face in ob.data.polygons:
            face.use_smooth = True
        ob.data.normals_split_custom_set_from_vertices(self.normals)
        return ob


def crown(mesh):
    made = balls()
    for ball in made:
        others = [o for o in made if o is not ball]
        across, down = ball.segments, len(ball.rows) - 1
        grid = []
        for j in range(down + 1):
            row = []
            for i in range(across if 0 < j < down else 1):
                at, normal = ball.spot(j, math.tau * i / across)
                row.append((at + normal * (0.010 * noise.noise(at * 9)), normal))  # not a perfect ball
            grid.append(row)
        kept = {}
        for j in range(down):
            for i in range(across):
                around = ((j, i), (j + 1, i), (j + 1, i + 1), (j, i + 1))
                spots = list(dict.fromkeys((k, n % len(grid[k])) for k, n in around))
                points = [grid[k][n][0] for k, n in spots]
                if any(all(o.depth(at) < 0.97 for at in points) for o in others):
                    continue
                for spot in spots:
                    if spot not in kept:
                        kept[spot] = mesh.vertex(grid[spot[0]][spot[1]][0] + UP * RAISED, grid[spot[0]][spot[1]][1])
                # round the tree without a jump, also over the seam and at a ball's poles on the trunk's line
                middle = sum(points, Vector())
                about = math.degrees(math.atan2(middle.y, middle.x))
                uvs = []
                for at in points:
                    if min(p.z for p in points) > CAP:
                        uvs.append(on_ramp(float(cap_green(at.z)) + 0.05))
                        continue
                    angle = math.degrees(math.atan2(at.y, at.x)) if at.xy.length > 0.02 else about
                    uvs.append(on_band(ball.band, about + (angle - about + 180) % 360 - 180, at.z))
                mesh.face((kept[spot] for spot in spots), uvs)


def trunk(mesh):
    """Ten flat sides, each a little paler or darker than the next."""
    sides = 10
    for i in range(sides):
        ends = math.tau * i / sides, math.tau * (i + 1) / sides
        out = flat(360 * (i + 0.5) / sides)
        tone = 0.10 * (i % 2) + 0.05 * (i % 3)
        rows = [
            [mesh.vertex(Vector((radius * math.cos(t), radius * math.sin(t), z)), out) for t in ends]
            for z, radius, _ in TRUNK
        ]
        for low, high, (_, _, below), (_, _, above) in zip(rows, rows[1:], TRUNK, TRUNK[1:]):
            uvs = [on_ramp(light + tone, True) for light in (below, below, above, above)]
            mesh.face((low[0], low[1], high[1], high[0]), uvs)


def sprout(mesh, angle, length, green):
    """A leaf from the trunk's foot: pointed, folded along its middle, arching out over the ground."""
    out, across = flat(angle), UP.cross(flat(angle))
    rows = []
    for t, wide in ((0.0, 0.15), (0.25, 0.80), (0.55, 1.0), (0.82, 0.62), (1.0, 0.0)):
        middle = out * (0.135 + length * t) + UP * (0.01 + length * (0.95 * t - 0.65 * t * t))
        half = 0.28 * length * wide
        row = []
        for side in (-1, 0, 1) if wide else (0,):
            normal = UP + out * (0.9 * t - 0.2) + across * (0.5 * side)
            at = middle + across * (half * side) + UP * (0.25 * half * abs(side))
            row.append((mesh.vertex(at, normal), on_ramp(green + 0.12 * t - 0.10 * (side == 0))))
        rows.append(row)
    for a, b in zip(rows, rows[1:]):
        for k in (0, 1):
            corners = (a[k], b[k], b[k + 1], a[k + 1]) if len(b) > 1 else (a[k], b[0], a[k + 1])
            mesh.face([v for v, _ in corners], [uv for _, uv in corners])


def build():
    kit.reset()
    mesh = Mesh()
    crown(mesh)
    trunk(mesh)
    for spec in SPROUTS:
        sprout(mesh, *spec)
    return mesh.object(kit.material(NAME, tex=painting(), rough=0.9, double_sided=True))


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.export([build()], NAME, out, blend)
