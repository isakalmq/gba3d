"""Northward cave warps. A single tile, centred on its walkable floor, facing -Y.

The dark passage narrows behind a chipped lip. The rock shoulders tuck into the
neighbouring slopes and the crown runs back into the cliff one level above.
One named mesh per tileset finish, as for the ledge kit.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

# Face, upper planes and inner wall. Follow the terrain palettes, with a
# cooler interior like the aubergine and blue openings in the two tilesets.
STONE = {
    "rock": ("#cd8366", "#ed9e7a", "#67424a"),
    "ash": ("#91834f", "#a99c60", "#50483b"),
    "volcanic": ("#ac6550", "#d68d6e", "#592e32"),
    "limestone": ("#aaa994", "#d5d3b9", "#5b5660"),
    "underwater": ("#6555ab", "#9884d4", "#39346c"),
}

# Follow the opening from the left foot to the right, seen from the south.
# Each row gives the lip (x, height), its depth and the outer shoulder.
PROFILE = [
    (-0.44, -0.05, 0.44, -0.91, -0.06),
    (-0.42, 0.26, 0.46, -0.86, 0.33),
    (-0.49, 0.63, 0.40, -0.97, 0.71),
    (-0.46, 0.96, 0.38, -0.78, 1.15),
    (-0.35, 1.16, 0.35, -0.59, 1.44),
    (-0.17, 1.27, 0.36, -0.21, 1.57),
    (0.13, 1.28, 0.34, 0.18, 1.61),
    (0.34, 1.17, 0.38, 0.55, 1.40),
    (0.47, 0.92, 0.39, 0.88, 1.16),
    (0.48, 0.54, 0.45, 0.83, 0.65),
    (0.40, 0.28, 0.43, 0.93, 0.36),
    (0.43, -0.05, 0.46, 0.87, -0.06),
]


def entrance(name, colours, deep, throat):
    rings = [[] for _ in range(6)]
    # Shift the break in the stone across the brow and down the cheeks.
    breaks = (0.66, 0.34, 0.52, 0.25, 0.62, 0.43, 0.27, 0.58, 0.28, 0.61, 0.39, 0.56)
    for (x, z, depth, ox, oz), split in zip(PROFILE, breaks):
        z *= 1.31
        oz *= 1.24
        depth -= 0.06
        rings[0].append((0.82 * x, 0.30, 0.94 * z))
        rings[1].append((0.94 * x, -0.17, z))
        rings[2].append((x, -depth, z))
        rings[3].append((x + split * (ox - x), -depth - 0.1 * split, z + split * (oz - z)))
        rings[4].append((ox, 0.25 - split * 0.52, oz))
        rings[5].append((ox * 1.18, 0.78, oz * 0.72))
    n = len(PROFILE)
    faces = [tuple(reversed(range(n)))]
    for row in range(len(rings) - 1):
        for i in range(row * n, (row + 1) * n - 1):
            faces.append((i, i + 1, i + n + 1, i + n))
    # Close the passage floor just above the ground at the mouth.
    verts = [point for ring in rings for point in ring]
    for i, y in enumerate((0.30, -0.17, -0.39)):
        for j in (0, n - 1):
            k = i * n + j
            verts[k] = (verts[k][0], y, 0.012)
        if i:
            faces.append(((i - 1) * n, i * n, (i + 1) * n - 1, i * n - 1))
    # Close the rear and underside where the shoulders enter the terrain.
    faces.append(tuple(range(5 * n, 6 * n)))
    faces.append((5 * n, 6 * n - 1, 3 * n - 1, 2 * n))
    for j in (0, n - 1):
        side = [j + i * n for i in range(2, 6)]
        faces.append(tuple(side if j == 0 else reversed(side)))
    ob = kit.from_pydata(name, verts, faces, deep)
    face, cap, inside = [
        kit.material(name + suffix, c, rough=0.88) for suffix, c in zip(("_face", "_cap", "_inside"), colours)
    ]
    for mat in (throat, inside, face, cap):
        ob.data.materials.append(mat)
    for p in ob.data.polygons[1:]:
        row = (p.index - 1) // (n - 1)
        if p.index > 5 * (n - 1) + 2:
            p.material_index = 3  # exposed back on a level map
        elif row == 0 or row == 5:
            p.material_index = 1
        elif row == 1:
            p.material_index = 2
        else:
            p.material_index = 4 if p.normal.z > 0.48 else 3
    kit.smooth(ob, angle=70)
    kit.add_bevel(ob, 0.045, segments=1, angle=64, harden=False)
    kit.subsurf(ob, levels=1)
    return ob


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    deep = kit.material("depth", "#23192c", rough=1)
    throat = kit.material("passage", "#30233b", rough=1)
    pieces = [entrance(name, colours, deep, throat) for name, colours in STONE.items()]
    kit.export(pieces, "cave_entrance", out, blend)


main()
