"""Small evergreen for the one-tile rows of trees along the routes.

blender -b --factory-startup -P tools/blender/overworld/evergreen.py [-- OUTDIR --blend FILE]

One mesh and one opaque surface for instancing. Each storey has a shaded skirt
under a ring of arching cedar sprays. The lobes are geometry so their silhouette
survives mipmapping. The whole tree can turn freely about its trunk.
"""

import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

# Height of branch centre, radius, drop to tip, number of sprays, light at tip.
TIERS = (
    (0.88, 0.548, 0.53, 10, 0.51),
    (1.18, 0.535, 0.52, 10, 0.68),
    (1.46, 0.505, 0.49, 9, 0.81),
    (1.66, 0.440, 0.36, 8, 0.98),
)


LEAVES = ("#103f26", "#166329", "#318b29", "#63b42a", "#9edb38", "#d0f464")
BARK = ("#402619", "#6e4024", "#a36735", "#cb894c")


def material(name="evergreen", leaves=LEAVES, bark=BARK):
    # A continuous colour ramp for UV interpolation along the branches, and
    # another for bark. Keep the two rows well apart even in lower mip levels.
    ramps = [leaves, bark]
    pixels = np.ones((64, 128, 4), dtype=np.float32)
    for row, colours in enumerate(ramps):
        for c in range(3):
            values = [int(h[1 + 2 * c : 3 + 2 * c], 16) / 255 for h in colours]
            pixels[32 * row : 32 * (row + 1), :, c] = np.interp(
                np.arange(128), np.linspace(8, 120, len(values)), values
            )
    image = bpy.data.images.new(name, 128, 64)
    image.pixels.foreach_set(pixels.ravel())
    image.filepath_raw = os.path.join(kit._TMP, name + ".png")
    image.save()
    path = image.filepath_raw
    bpy.data.images.remove(image)
    return kit.material(name, tex=path, rough=0.85, double_sided=True)


def radial(angle):
    return Vector((math.cos(angle), math.sin(angle), 0))


UP = Vector((0, 0, 1))


def round_trunk(angle, radius, height):
    """Where the leaves at an angle grow from, and which way: out from a trunk."""
    return Vector(), radial(angle)


def build(name="evergreen", tiers=TIERS, place=round_trunk, blunt=0.17, trunk=1.0, mat=None):
    """A tree of leaves in storeys, or another plant with them (secret_base.py). `place` says where the leaves
    at an angle grow from, `blunt` how much shorter a spray's outer fingers are than its middle one, and `trunk`
    how thick it is (0 for none)."""
    rng = random.Random(31)
    verts, faces, uvs, normals = [], [], [], []
    undersides = set()

    def vertex(pos, normal, light, bark=False):
        verts.append(pos)
        normals.append(normal.normalized())
        uvs.append(((8 + 112 * light) / 128, 0.75 if bark else 0.25))
        return len(verts) - 1

    # A short trunk with five roots that flare out and sink into the ground.
    previous = []
    rings = [(-0.06, 0.15, 0.09, 0.49), (0.09, 0.14, 0.03, 0.78), (0.57, 0.13, 0, 0.16)] if trunk else []
    for z, radius, flare, light in rings:
        ring = []
        for i in range(15):
            direction = radial(i * math.tau / 15)
            root = i % 3 == 0
            pos = direction * ((radius + flare * root) * trunk) + UP * z
            ring.append(vertex(pos, direction + UP * (flare * 4), light + (0.19 if root else -0.07), True))
        if previous:
            for i in range(15):
                faces.append((previous[i - 1], previous[i], ring[i], ring[i - 1]))
        previous = ring

    for level, (height, radius, drop, count, light) in enumerate(tiers):
        step = math.tau / count
        phase = level * 1.65
        # The dark, scalloped underskirt peeks through between the sprays.
        bottom = vertex(UP * (height - drop + 0.06), -UP, 0)
        shoulder, rim = [], []
        for i in range(2 * count):
            start, direction = place(phase + step * i / 2, radius, height)
            pos = start + direction * (radius * 0.64) + UP * (height - drop * 0.39)
            shoulder.append(vertex(pos, direction + UP * 0.7, light * 0.26))
        for i in range(6 * count):
            start, direction = place(phase + step * i / 6, radius, height)
            depth = (0.94, 1.02, 1.035, 1.065, 1.035, 1.02)[i % 6]
            pos = start + direction * (radius * 0.90 * depth) + UP * (height - drop * depth)
            rim.append(vertex(pos, direction + UP * 0.36, light * (0.52 if i % 2 else 0.37)))
        for i, a in enumerate(shoulder):
            b = shoulder[i - 1]
            j = 3 * i
            faces.extend(
                [(b, rim[j - 3], rim[j - 2]), (b, rim[j - 2], a), (a, rim[j - 2], rim[j - 1]), (a, rim[j - 1], rim[j])]
            )
        for i in range(len(rim)):
            undersides.add(len(faces))
            faces.append((bottom, rim[i], rim[i - 1]))

        for i in range(count):
            angle = phase + step * (i + rng.uniform(-0.045, 0.045))
            reach = radius * rng.uniform(0.98, 1.025)
            fall = drop * rng.uniform(0.95, 1.05)
            tint = light * rng.uniform(0.86, 1.02)

            def spray(x, t, shade):
                # x spans the spray, t runs down its spine. Roll both sides
                # down and fan the outer fingers out over the adjoining sprays.
                start, direction = place(angle + step * 0.65 * x, radius, height)
                across = UP.cross(direction)
                pos = start + direction * (reach * t) + UP * (height - fall * t**2.75 - 0.026 * x**2)
                normal = UP + direction * (1.28 * t**2) + across * (0.72 * x)
                return vertex(pos, normal, tint * shade)

            base = spray(0, 0, 1 if level == len(tiers) - 1 else 0.22)
            ridge = spray(0, 0.56, 1 if level == len(tiers) - 1 else 0.57)
            left, right = spray(-0.84, 0.51, 0.45), spray(0.84, 0.51, 0.45)
            faces.extend([(base, left, ridge), (base, ridge, right)])
            edge = [left]
            for j in range(-2, 3):
                x = j / 2.5
                t = 1 - blunt * abs(x)
                for dx in (-0.13, 0, 0.13):
                    edge.append(spray(x + dx, t - 0.014 * bool(dx), 1 - 0.24 * abs(x) - 0.08 * bool(dx)))
                if j < 2:
                    valley = (j + 0.5) / 2.5
                    edge.append(spray(valley, 0.932 - blunt * abs(valley), 0.62))
            edge.append(right)
            for a, b in zip(edge, edge[1:]):
                faces.append((ridge, a, b))

    tree = kit.from_pydata(name, verts, faces, mat or material())
    mesh = tree.data
    uv = mesh.uv_layers.new()
    for loop in mesh.loops:
        uv.data[loop.index].uv = uvs[loop.vertex_index]
    # Split the normals at each skirt's rim so its lit sides don't bleed
    # onto the underside when the player looks up from a lower path.
    corners = []
    for poly in mesh.polygons:
        poly.use_smooth = True
        corners.extend(-UP if poly.index in undersides else normals[v] for v in poly.vertices)
    mesh.normals_split_custom_set(corners)
    return tree


if __name__ == "__main__":
    kit.reset()
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    tree = build()
    if blend:
        bpy.ops.file.pack_all()
    kit.export([tree], "evergreen", out=out, blend=blend)
