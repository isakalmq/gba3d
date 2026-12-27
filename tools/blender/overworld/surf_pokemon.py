# The Pokémon the player surfs on (Emerald draws one round, dark blue one whichever Pokémon knows
# Surf), for the 3D layer: it waits on the water while the player jumps on, and swims with them
# seated on its back. Built from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/surf_pokemon.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/surf_pokemon.glb (then run `make godot` to import it);
# tools/blender/interior/preview.py renders it for review (use --outdoor). Conventions are
# in tools/blender/interior/README.md.
#
# Read off the GBA's sprite (graphics/field_effects/pics/surf_blob.png, in the player's palette):
# a round body, 20 pixels across, with a broad flat back in blue (#394a7b), a darker edge (#293962)
# and near-black sides, and a short pointed fin on each side, a little forward of the middle. The
# sprite shows no face from any side, so there is none here. Seen from behind it narrows a little.
#
# The client seats the rider with these marks, so the GLB holds:
#   body                     the whole Pokémon: one mesh
#   saddle                   an empty on its back, where the rider's hips go
#   foot_left, foot_right    where the rider's ankles go
#   hand_left, hand_right    and their wrists
#
# Units are tiles. Origin: the middle of the tile at the water's surface; the front faces -Y (+Z in
# glTF, the way the characters face). About 1.3 long, 1.65 across the fins; its back is 0.39 above
# the water and its belly deep enough that it stays in the water as it bobs.
import math
import os
import sys

import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)

back = kit.material("surf_back", "#4a5f9c", rough=0.6)
edge = kit.material("surf_edge", "#34467a", rough=0.6)
side = kit.material("surf_side", "#222f59", rough=0.65)

BACK_Z = 0.39  # the middle of its back
BACK_R = 0.42  # how far the back reaches, and the edge round it
EDGE_R = 0.49


def shaped(x, y, z):
    """The round body's point (x, y, z) in its own shape: longer than wide, narrower behind and a
    little higher in front."""
    behind = max(0.0, y / 0.6)
    ahead = max(0.0, -y / 0.6)
    lift = 0.05 * ahead**2 if z > 0 else 0.0
    return (x * (1 - 0.2 * behind**2), y * (1.03 + 0.08 * behind), z + lift)


# the outline from the belly up: (radius, height), round sides that turn over into the back
SIDE = [(0.0, -0.4), (0.2, -0.385), (0.38, -0.32), (0.51, -0.2), (0.585, -0.07), (0.6, 0.04), (0.585, 0.13)]
SIDE += [(0.545, 0.21), (EDGE_R, 0.27)]
EDGE = [(EDGE_R, 0.27), (0.457, 0.297), (BACK_R, 0.319)]
BACK = [(BACK_R, 0.319), (0.31, 0.359), (0.16, 0.384), (0.0, BACK_Z)]


def smooth_profile(points, steps=3):
    """More points along the outline, on a curve through the given ones (Catmull-Rom)."""
    dense = []
    for i in range(len(points) - 1):
        p0, p1 = points[max(0, i - 1)], points[i]
        p2, p3 = points[i + 1], points[min(len(points) - 1, i + 2)]
        for k in range(steps):
            t = k / steps
            dense.append(
                tuple(
                    0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3)
                    for a, b, c, d in zip(p0, p1, p2, p3)
                )
            )
    return dense + [points[-1]]


def ring_body(segments=48):
    """The body as rings round the vertical axis, painted in its three blues."""
    outline = smooth_profile(SIDE + EDGE[1:] + BACK[1:])
    verts, faces = [shaped(0, 0, outline[0][1])], []
    for r, z in outline[1:-1]:
        for i in range(segments):
            a = 2 * math.pi * i / segments
            verts.append(shaped(r * math.sin(a), -r * math.cos(a), z))
    verts.append(shaped(0, 0, outline[-1][1]))
    rings = len(outline) - 2
    for i in range(segments):
        j = (i + 1) % segments
        faces.append((0, 1 + j, 1 + i))
        for k in range(rings - 1):
            a, b = 1 + k * segments, 1 + (k + 1) * segments
            faces.append((a + i, a + j, b + j, b + i))
        last = 1 + (rings - 1) * segments
        faces.append((last + i, last + j, len(verts) - 1))
    ob = kit.from_pydata("torso", verts, faces, side)
    kit._fix_normals(ob)
    kit.smooth(ob, angle=180)
    # the rings of each part: the outline's points are three to a step
    edge_from, back_from = 3 * (len(SIDE) - 1), 3 * (len(SIDE) + len(EDGE) - 2)
    ring = [k for _ in range(segments) for k in range(rings + 1)]
    kit.set_material(ob, edge, {f for f, k in enumerate(ring) if edge_from <= k < back_from})
    kit.set_material(ob, back, {f for f, k in enumerate(ring) if k >= back_from})
    return ob


def fin(sx, rings=14, segments=16):
    """A short pointed fin, flat and swept back a little, held just above the water."""
    verts, faces = [], []
    for k in range(rings):
        t = k / (rings - 1)  # 0 at its root, inside the body, 1 at its tip
        half = 0.012 + 0.2 * (1 - t) ** 0.8  # its half width, front to back
        thick = 0.01 + 0.06 * (1 - t) ** 0.6
        middle = (sx * (0.44 + 0.4 * t), -0.09 + 0.1 * t**2, 0.13 - 0.05 * t**2)
        for i in range(segments):
            a = 2 * math.pi * i / segments
            verts.append((middle[0], middle[1] + half * math.cos(a), middle[2] + thick * math.sin(a)))
    for k in range(rings - 1):
        for i in range(segments):
            j = (i + 1) % segments
            faces.append((k * segments + i, k * segments + j, (k + 1) * segments + j, (k + 1) * segments + i))
    faces += [tuple(range(segments)), tuple(range((rings - 1) * segments, rings * segments))]
    ob = kit.from_pydata("fin", verts, faces, side)
    kit._fix_normals(ob)
    kit.smooth(ob, angle=60)
    return ob


body = kit.join([ring_body(), fin(-1), fin(1)], "body")
kit.apply_transforms(body)


def mark(name, at):
    ob = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = at
    return ob


# the front faces -Y, so the rider's left is +X
marks = [mark("saddle", (0, 0.14, BACK_Z + 0.09))]
for name, sx in (("left", 1), ("right", -1)):
    marks.append(mark(f"foot_{name}", (sx * 0.15, -0.3, BACK_Z + 0.06)))
    marks.append(mark(f"hand_{name}", (sx * 0.3, 0.08, BACK_Z + 0.05)))
kit.export([body, *marks], "surf_pokemon", out, blend)
