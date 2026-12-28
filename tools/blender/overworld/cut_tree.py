"""The small tree that Cut fells (misc/cuttable_tree.png), wherever the game has one.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/cut_tree.py \\
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/cut_tree.glb

Read off the sprite, a tile across: a round crown of bulges, one big one on top, pale in the middle, and a
ring of smaller ones that stand out at the sides with pale tops of their own; dark underneath, on a short
thick trunk with its roots spread. The dark green round its foot is its shadow.

Every bulge is a ball covered in small broad leaves that lie over each other like shingles from its top down, as
on the big round trees (tools/blender/nature/tree.py). The leaves take most of their shading from the ball, so the
bulges stay round. The colours are one ramp: pale at the top of a bulge and at a leaf's tip, dark in the
gaps.

Units are tiles. The origin is the trunk's foot, in the middle of the tile.
"""

import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "interior")]
import evergreen  # noqa: E402
import kit  # noqa: E402
from mathutils import Vector  # noqa: E402

NAME = "cut_tree"
LEAVES = ("#103900", "#285a00", "#417b00", "#5a9c00", "#73bd00", "#8ad01c")
BARK = ("#521000", "#6a2a20", "#7b4141", "#945a50")
# the bulges: middle, radius, how tall for their width, and the light on their tops
TOP = (Vector((0, 0, 0.90)), 0.29, 0.92, 1.0)
SIDES, SIDE_OUT, SIDE_UP, SIDE_SIZE, SIDE_LIGHT = 5, 0.275, 0.63, 0.225, 0.86
LEAF, WIDE = 0.135, 0.88  # a leaf's length, and its width for its length
APART = 0.075  # how far the leaves on a bulge are from each other
LIFT = math.radians(20)  # how far their tips stand off it
AS_ONE = 0.72  # how much of a leaf's shading is its bulge's
# the trunk: height, radius, how far its roots reach out, light
TRUNK = ((-0.05, 0.155, 0.13, 0.45), (0.05, 0.145, 0.06, 0.75), (0.16, 0.125, 0.015, 0.65), (0.55, 0.12, 0.0, 0.1))
ROOTS = 5
SIZE = 0.9  # and then the whole tree, to stand within its tile
UP = Vector((0, 0, 1))


class Mesh:
    """Faces with a colour (a place on the leaves' ramp or the bark's) and a normal for every vertex."""

    def __init__(self):
        self.verts, self.faces, self.uvs, self.normals = [], [], [], []

    def vertex(self, at, normal, light, bark=False):
        self.verts.append(at)
        self.normals.append(normal.normalized())
        self.uvs.append(((8 + 112 * min(max(light, 0.0), 1.0)) / 128, 0.75 if bark else 0.25))
        return len(self.verts) - 1

    def object(self, material):
        ob = kit.from_pydata(NAME, self.verts, self.faces, material)
        uv = ob.data.uv_layers.new()
        for loop in ob.data.loops:
            uv.data[loop.index].uv = self.uvs[loop.vertex_index]
        for face in ob.data.polygons:
            face.use_smooth = True
        ob.data.normals_split_custom_set_from_vertices(self.normals)
        return ob


def ball(mesh, middle, size, tall, light):
    """The dark inside of a bulge, which shows between its leaves."""
    across, down = 14, 7
    rings = []
    for j in range(down + 1):
        polar = math.pi * j / down
        ring = []
        for i in range(across if 0 < j < down else 1):
            turn = math.tau * i / across
            out = Vector((math.sin(polar) * math.cos(turn), math.sin(polar) * math.sin(turn), math.cos(polar)))
            at = middle + Vector((out.x, out.y, out.z * tall)) * size * 0.93
            ring.append(mesh.vertex(at, out, light * 0.30 * (0.5 + 0.5 * out.z)))
        rings.append(ring)
    for upper, lower in zip(rings, rings[1:]):
        for i in range(across):
            corners = [upper[i % len(upper)], lower[i % len(lower)]]
            corners += [lower[(i + 1) % len(lower)], upper[(i + 1) % len(upper)]]
            mesh.faces.append(tuple(dict.fromkeys(corners)))


def leaf(mesh, rng, at, out, down, size, light):
    """A broad leaf from `at` on a bulge, growing `down` its side: a rounded blade folded along its middle."""
    lift = LIFT + rng.uniform(-0.12, 0.12)
    along = (down * math.cos(lift) + out * math.sin(lift)).normalized()
    across = out.cross(along).normalized()
    face = along.cross(across)
    if face.dot(out) < 0:
        face = -face
    points = []
    for t, side in ((0, 0), (0.30, -0.86), (0.30, 0.86), (0.74, -0.84), (0.74, 0.84), (1, 0), (0.5, 0)):
        bend = -0.30 * t * t + 0.10 * abs(side)
        place = at + (along * t + across * (side * WIDE / 2) + face * bend) * size
        own = (face + along * 0.7 * t + across * 0.5 * side).normalized()
        shade = light * (0.52 + 0.48 * t) * (0.9 if side else 1.0)
        points.append(mesh.vertex(place, own.lerp(out, AS_ONE), shade))
    edge = [points[k] for k in (0, 1, 3, 5, 4, 2)]
    turned = (Vector(mesh.verts[edge[1]]) - at).cross(Vector(mesh.verts[edge[2]]) - at).dot(out) > 0
    for a, b in zip(edge, edge[1:] + edge[:1]):
        mesh.faces.append((points[6], a, b) if turned else (points[6], b, a))


def bulge(mesh, rng, middle, size, tall, light, others):
    """A ball of leaves in rings from its top down, but for those that would lie inside another one."""
    ball(mesh, middle, size, tall, light)
    rings = round(math.radians(125) * size / APART)
    for j in range(rings + 1):
        polar = math.radians(125) * j / rings
        count = max(5 if j == 0 else 6, round(math.tau * math.sin(polar) * size / APART * 0.8))
        for i in range(count):
            turn = math.tau * (i + 0.5 * (j % 2) + rng.uniform(-0.18, 0.18)) / count
            p = max(0.12, polar + rng.uniform(-0.06, 0.06))
            flat = Vector((math.cos(turn), math.sin(turn), 0))
            out = (flat * math.sin(p) + UP * (math.cos(p) / tall)).normalized()
            at = middle + (flat * math.sin(p) + UP * (math.cos(p) * tall)) * size
            if any(((at - m) * (1 / s)).length < 0.94 for m, s in others):
                continue
            down = flat * math.cos(p) - UP * math.sin(p)
            # darker down its side, and in the creases between the bulges
            crease = min((((at - m).length / s for m, s in others)), default=2) - 1
            shade = light * (0.52 + 0.48 * math.cos(p)) * (0.45 + 0.55 * min(1.0, max(0.0, crease) / 0.45))
            shade *= rng.uniform(0.9, 1.06)
            leaf(mesh, rng, at, out, down, LEAF * rng.uniform(0.9, 1.1), shade)


def trunk(mesh):
    around, last = 20, []
    for z, radius, root, light in TRUNK:
        ring = []
        for i in range(around):
            turn = math.tau * i / around
            lobe = (0.5 + 0.5 * math.cos(ROOTS * turn)) ** 2
            out = Vector((math.cos(turn), math.sin(turn), 0))
            ring.append(
                mesh.vertex(
                    out * (radius + root * lobe) + UP * z, out + UP * root * 5, light * (0.8 + 0.3 * lobe), True
                )
            )
        for i in range(around if last else 0):
            j = (i + 1) % around
            mesh.faces.append((last[i], last[j], ring[j], ring[i]))
        last = ring


def build():
    kit.reset()
    rng, mesh = random.Random(12), Mesh()
    bulges = [TOP]
    for k in range(SIDES):
        turn = math.tau * (k + 0.25) / SIDES
        size = SIDE_SIZE * (1 + 0.07 * math.cos(2.0 * k + 1))
        middle = Vector((math.cos(turn), math.sin(turn), 0)) * SIDE_OUT + UP * (SIDE_UP + 0.03 * math.sin(2.6 * k))
        bulges.append((middle, size, 0.95, SIDE_LIGHT))
    for shape in bulges:
        others = [(m, s) for m, s, _, _ in bulges if m is not shape[0]]
        bulge(mesh, rng, *shape, others)
    trunk(mesh)
    tree = mesh.object(evergreen.material(NAME, LEAVES, BARK))
    tree.scale = (SIZE, SIZE, SIZE)
    kit.apply_transforms(tree)
    return tree


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.export([build()], NAME, out, blend)
