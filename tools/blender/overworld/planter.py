"""General 0x007: two terracotta planters of leafy rosettes, one mesh per tile. And one of them beside a
low white block, the Battle Frontier's 0x005 and 0x006: `planter_block`, whose piece `n` has the
block in the tile's north half and `s` in its south half.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/planter.py [-- OUTDIR]

The tile centre is the ground origin. Each trough runs east-west, with a
quarter tile between its centre and the nearest north or south seam.
"""

import math
import os
import sys

import bmesh

here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.join(here, "..", "interior")]
import kit  # noqa: E402
from flowers import leaf  # noqa: E402


def trough(y, clay, lip, soil):
    # Sweep a rounded rectangle from the narrow foot, over the rolled rim
    # and down into the soil. The straight sides keep the long box silhouette.
    verts, faces = [], []
    profile = (  # half-depth, height
        (0.142, 0),
        (0.155, 0.015),
        (0.182, 0.193),
        (0.203, 0.204),
        (0.207, 0.251),
        (0.195, 0.265),
        (0.164, 0.265),
        (0.156, 0.252),
        (0.154, 0.223),
    )
    for half, z in profile:
        radius = min(0.048, half - 0.098)
        for corner, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
            for i in range(4):
                angle = math.pi / 2 * (corner + i / 3)
                verts.append(
                    (
                        sx * (half + 0.235 - radius) + radius * math.cos(angle),
                        y + sy * (half - radius) + radius * math.sin(angle),
                        z,
                    )
                )

    n = 16
    for start in range(0, len(verts) - n, n):
        for i in range(n):
            a, b = start + i, start + (i + 1) % n
            faces.append((a, b, b + n, a + n))
    faces.append(tuple(reversed(range(n))))
    faces.append(tuple(range(len(verts) - n, len(verts))))
    ob = kit.from_pydata("trough", verts, faces, clay)
    kit.set_material(ob, lip, range(3 * n, 7 * n))
    kit.set_material(ob, soil, [len(faces) - 1])
    kit.smooth(ob, angle=38)
    return ob


FANS = ((-0.186, -0.25, 0.15), (0.186, -0.25, 0.85), (-0.186, 0.25, 0.52), (0.186, 0.25, 0.02))


def planters(rows):
    """The parts of the troughs at `rows` (y), with their plants."""
    clay = kit.material("planter_clay", "#ab6050", rough=0.82)
    lip = kit.material("planter_rim", "#e79a70", rough=0.75)
    soil = kit.material("planter_soil", "#543b32", rough=0.92)
    parts = [trough(y, clay, lip, soil) for y in rows]

    # Use the flower bed's folded leaves, with an outer skirt and lighter
    # upright shoots. Offset the four fans to keep the rows from lining up.
    outer, young = bmesh.new(), bmesh.new()
    for x, y, angle in FANS:
        if y not in rows:
            continue
        for i in range(6):
            yaw = angle + math.tau * i / 6
            leaf(
                outer,
                (x, y, 0.221),
                yaw,
                0.255,
                0.163,
                1.18,
                1.83,
                side=0.15,
                fold=0.36,
                stations=(0.24, 0.52, 0.79),
                tip=0.58,
            )
        for i in range(3):
            yaw = angle + math.pi / 6 + math.tau * i / 3
            leaf(
                young,
                (x, y, 0.265),
                yaw,
                0.202,
                0.129,
                1.39,
                1.19,
                side=-0.14,
                fold=0.42,
                stations=(0.25, 0.56, 0.8),
                tip=0.64,
            )
    for bm, name, colour in ((outer, "leaves", "#428e36"), (young, "shoots", "#a0db52")):
        ob = kit.from_bmesh(name, bm, kit.material("planter_" + name, colour, rough=0.68))
        kit.smooth(ob, angle=70)
        parts.append(ob)

    return parts


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    kit.export([kit.join(planters((-0.25, 0.25)), "planter")], "planter", out, blend)
    kit.reset()
    white = kit.material("planter_block", "#f2f2f4", rough=0.7)
    pieces = []
    for piece, y in (("n", 0.25), ("s", -0.25)):
        block = kit.box_minmax("block", (-0.48, y - 0.23, 0), (0.48, y + 0.23, 0.34), white, 0.035, 1)
        pieces.append(kit.join([*planters((-y,)), block], piece))
        kit.apply_transforms(pieces[-1])
    kit.export(pieces, "planter_block", out, blend)


if __name__ == "__main__":
    main()
