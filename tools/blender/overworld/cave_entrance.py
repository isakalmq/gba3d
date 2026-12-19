"""Northward cave warps. A single tile, centred on its walkable floor, facing -Y.

The mouth follows the slope across the missing tile of cliff. All depth
goes north into the wall, leaving the player on the approach in front of it.
One named mesh per tileset finish, as for the ledge kit.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

# Back and inner wall. Follow the terrain palettes, with a
# cooler interior like the aubergine and blue openings in the two tilesets.
STONE = {
    "rock": ("#cd8366", "#67424a"),
    "ash": ("#91834f", "#50483b"),
    "volcanic": ("#ac6550", "#592e32"),
    "limestone": ("#aaa994", "#5b5660"),
    "underwater": ("#6555ab", "#39346c"),
}

# From the left foot to the right, seen from the south. The outer edge
# fills the gap between the two exposed cliff sides. Heights in tile units.
#    opening x, z,   wall x, z
PROFILE = [
    (-0.42, 0.00, -0.51, -0.04),
    (-0.43, 0.22, -0.51, 0.22),
    (-0.45, 0.44, -0.51, 0.46),
    (-0.40, 0.56, -0.49, 0.60),
    (-0.30, 0.69, -0.37, 0.74),
    (-0.12, 0.78, -0.17, 0.82),
    (0.13, 0.78, 0.18, 0.82),
    (0.31, 0.69, 0.37, 0.74),
    (0.41, 0.56, 0.49, 0.60),
    (0.44, 0.41, 0.51, 0.44),
    (0.42, 0.20, 0.51, 0.22),
    (0.43, 0.00, 0.51, -0.04),
]


def entrance(name, colours, deep, throat):
    rings = [[] for _ in range(6)]
    for x, z, ox, oz in PROFILE:
        # The warp is flat. Lean the arch back with the one-tile climb
        # on either side, then taper the passage into shadow.
        y = z * 0.55 - 0.33
        back = 0.115 + z * 0.09
        rings[0].append((0.79 * x, back, 0.88 * z))
        rings[1].append((0.92 * x, y + (back - y) * 0.24, 0.96 * z))
        rings[2].append((x, y, z))
        rings[3].append(((x + ox) / 2, y + 0.055, (z + oz) / 2))
        rings[4].append((ox, y + 0.14, oz))
        rings[5].append((ox, 0.55, oz))
    n = len(PROFILE)
    faces = [tuple(reversed(range(n)))]
    for row in range(len(rings) - 1):
        for i in range(row * n, (row + 1) * n - 1):
            faces.append((i, i + 1, i + n + 1, i + n))
    # Close the passage floor just above the ground at the mouth.
    verts = [point for ring in rings for point in ring]
    for i in range(3):
        for j in (0, n - 1):
            k = i * n + j
            verts[k] = (verts[k][0], verts[k][1], 0.012)
        if i:
            faces.append(((i - 1) * n, i * n, (i + 1) * n - 1, i * n - 1))
    # Close the rear and underside inside the cliff.
    faces.append(tuple(range(5 * n, 6 * n)))
    faces.append((5 * n, 6 * n - 1, 3 * n - 1, 2 * n))
    for j in (0, n - 1):
        side = [j + i * n for i in range(2, 6)]
        faces.append(tuple(side if j == 0 else reversed(side)))
    ob = kit.from_pydata(name, verts, faces, deep)
    face, inside = [kit.material(name + suffix, c, rough=0.88) for suffix, c in zip(("_face", "_inside"), colours)]
    for mat in (throat, inside, face):
        ob.data.materials.append(mat)
    for p in ob.data.polygons[1:]:
        row = (p.index - 1) // (n - 1)
        if p.index > 5 * (n - 1) + 2:
            p.material_index = 3  # exposed back on a level map
        elif row == 0 or row == 5:
            p.material_index = 1
        else:
            p.material_index = 2  # shaded stone all the way around the cut
    kit.smooth(ob, angle=70)
    kit.add_bevel(ob, 0.018, segments=1, angle=64, harden=False)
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
