"""Verdanturf Town's white garden fence, one mesh per connection shape.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/fence.py

Mauville 0x34d has two four-pixel posts spaced eight pixels apart and a
single broad rail. Keep the end faces square so neighbouring rails meet.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)
white = kit.material("porcelain", "#faf9f2", rough=0.65)
paint = kit.material("cool_white", "#dce5f2", rough=0.68)
trim = kit.material("blue_grey", "#98abc5", rough=0.72)


def post(x, y):
    for name, width, bottom, top, mat, radius in (
        ("foot", 0.246, 0, 0.095, trim, 0.016),
        ("post", 0.220, 0.072, 0.668, paint, 0.018),
        ("collar", 0.244, 0.607, 0.665, trim, 0.011),
        ("cap", 0.268, 0.655, 0.758, white, 0.035),
    ):
        yield kit.box(
            name,
            (width, width, top - bottom),
            (x, y, (bottom + top) / 2),
            mat,
            bevel=radius,
            segments=2 if mat == white else 1,
        )


def rail(start, end, vertical=False):
    # Soften the long edges only. The cross section is identical at every seam.
    profile = [
        (-0.070, 0.309),
        (-0.053, 0.292),
        (0.053, 0.292),
        (0.070, 0.309),
        (0.070, 0.491),
        (0.053, 0.508),
        (-0.053, 0.508),
        (-0.070, 0.491),
    ]
    mid = (start + end) / 2
    ob = kit.extrude("rail", profile, end - start, plane="XZ", mat=white)
    if vertical:
        ob.location.y = mid
    else:
        ob.location.x = mid
        ob.rotation_euler.z = math.pi / 2
    return ob


def piece(name, parts):
    mesh = kit.join(parts, name)
    kit.apply_transforms(mesh)
    return mesh


# Blender +X is east and +Y is north. WorldView3D rotates these shapes for the
# other directions. Stop unconnected ends inside the last post, never in midair.
pieces = []
for name, left, right in (("straight", -0.5, 0.5), ("end", -0.25, 0.5), ("single", -0.25, 0.25)):
    pieces.append(piece(name, [*post(-0.25, 0), *post(0.25, 0), rail(left, right)]))

# Share a single central post at turns and junctions. The rails meet inside it.
for name, west, south in (("corner", False, False), ("tee", True, False), ("cross", True, True)):
    parts = [*post(0, 0), rail(-0.5 if west else 0, 0.5), rail(-0.5 if south else 0, 0.5, True)]
    for offset in (-0.36, 0.36):
        if west or offset > 0:
            parts.extend(post(offset, 0))
        if south or offset > 0:
            parts.extend(post(0, offset))
    pieces.append(piece(name, parts))

kit.export(pieces, "fence", out, blend)
