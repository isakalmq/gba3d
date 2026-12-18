"""Petalburg's clipped garden hedge, one centred mesh per connection shape.

blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/hedge.py
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)
materials = [
    kit.material(name, colour, rough=0.86)
    for name, colour in (
        ("hedge_base", "#316428"),
        ("hedge_leaf", "#48963e"),
        ("hedge_crown", "#81c659"),
        ("hedge_tip", "#9cd362"),
    )
]


def outline(arms, width):
    """Trace one horizontal ring CCW. +X is east and +Y is north.
    Round the closed ends and hollow out the inside of a bend. Open edges
    end at exactly half a tile with the same profile on every piece.
    """
    for k, side in enumerate("ENWS"):
        a, b = side in arms, "NWSE"[k] in arms
        points = []
        if a:
            points.extend([(0.5, 0), (0.5, width)])
        if a == b:
            # At a turn the arc is concave, centred on the tile corner.
            radius = width - 0.5 if a else width
            origin = 0.5 if a else 0
            for i in range(1 if a else 0, 7):
                angle = math.pi / 2 * (1 - i / 7 if a else i / 7)
                points.append((origin + radius * math.cos(angle), origin + radius * math.sin(angle)))
        elif a:
            points.extend((0.5 - i / 16, width) for i in range(1, 8))
        else:
            points.extend((width, i / 16) for i in range(8))
        if b:
            points.append((width, 0.5))
        for x, y in points:
            yield ((x, y), (-y, x), (-x, -y), (y, -x))[k]


def piece(name, arms):
    verts, faces, colours = [], [], []

    def face(indices, colour):
        faces.append(indices)
        colours.append(colour)

    # A recessed foot, full sides and a broad, softly rolled sunlit crown.
    for z, width, colour, ripple in (
        (-0.035, 0.305, 0, 0),
        (0.095, 0.34, 0, 0),
        (0.16, 0.402, 0, 0.018),
        (0.25, 0.42, 1, 0.012),
        (0.54, 0.416, 1, 0.025),
        (0.66, 0.394, 1, 0.052),
        (0.755, 0.345, 2, 0.022),
        (0.805, 0.275, 2, 0.009),
        (0.825, 0.18, 2, 0),
    ):
        ring = list(outline(arms, width))
        start, n = len(verts), len(ring)
        for x, y in ring:
            # Small scallops where the lighter tips meet the shady sides.
            # Fade them to zero at the joints so every rotation fits.
            fade = min(1, 12 * (0.5 - max(abs(x), abs(y))))
            wave = math.sin(27 * x + 19 * y) * 0.7 + math.cos(15 * x - 33 * y) * 0.5
            verts.append((x, y, z + ripple * fade * wave))
        if not start:
            continue
        for i, (x, y) in enumerate(ring):
            j = (i + 1) % n
            u, v = ring[j]
            if (abs(x) == 0.5 and x == u) or (abs(y) == 0.5 and y == v):
                continue  # open seam
            face((start - n + i, start - n + j, start + j, start + i), colour)

    # The crown is flat along the seams, even at a junction.
    centre = len(verts)
    verts.append((0, 0, z))
    for i in range(n):
        face((centre, start + i, start + (i + 1) % n), 2)

    # A few paired, folded leaves break up the clipped top at gameplay scale.
    def leaf(x, y, angle, length, colour):
        first = len(verts)
        for u, v, dz in (
            (0, 0, -0.003),
            (0.45, -0.31, 0.009),
            (0.77, -0.22, 0.014),
            (1, 0, 0.028),
            (0.77, 0.22, 0.014),
            (0.45, 0.31, 0.009),
            (0.56, 0, 0.035),
        ):
            verts.append(
                (
                    x + length * (u * math.cos(angle) - v * math.sin(angle)),
                    y + length * (u * math.sin(angle) + v * math.cos(angle)),
                    z + dz,
                )
            )
        for i in range(6):
            face((first + i, first + (i + 1) % 6, first + 6), colour)

    if name == "straight":
        leaf(-0.235, -0.12, 0.72, 0.17, 3)
        leaf(-0.235, -0.12, 2.03, 0.12, 3)
        leaf(0.32, 0.145, -2.47, 0.105, 3)
    else:
        leaf(-0.055, 0.055, -0.38, 0.175, 3)
        leaf(-0.055, 0.055, -1.65, 0.125, 3)

    obj = kit.from_pydata(name, verts, faces)
    mesh = obj.data
    for mat in materials:
        mesh.materials.append(mat)
    for poly, colour in zip(mesh.polygons, colours):
        poly.material_index = colour
        poly.use_smooth = True

    # Cancel the component normal to a tile boundary to match the next
    # piece's shading, including where a straight meets a corner.
    normals = []
    for v in mesh.vertices:
        normal = v.normal.copy()
        for axis in (0, 1):
            if abs(v.co[axis]) == 0.5:
                normal[axis] = 0
        normals.append(normal.normalized())
    mesh.normals_split_custom_set_from_vertices(normals)
    return obj


kit.export(
    [
        piece(name, arms)
        for name, arms in (
            ("single", ""),
            ("end", "E"),
            ("straight", "EW"),
            ("corner", "EN"),
            ("tee", "ENW"),
            ("cross", "ENWS"),
        )
    ],
    "hedge",
    out,
    blend,
)
