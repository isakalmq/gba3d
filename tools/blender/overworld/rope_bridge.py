"""Fortree's rope bridges: pale slats on two ropes, between the platforms of the tree houses.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/rope_bridge.py

The `bridge.rope` object type (native/data/object_types.json) draws Fortree's 0x256 and 0x24e, the
bridges over the wood and over the path. The view lays one of these meshes on each tile, two
tiles up: `slats_ns`, and with an `e` or a `w` where the bridge ends on that side. The sprites
of the platforms' edges (0x23b, 0x23f) are half bridge, since the platforms stand half a tile off
the map's columns, so an end reaches half a tile further, with one more slat, up to the platform.

As in the sprite there are two slats a tile, a third of a tile wide with a gap between them,
rounded at the ends, and two dark ropes below them; no handrail. The slats' top is z = 0. The game
draws the tile a person is on a pixel lower (0x24f, 0x257): the pieces `slats_low_...` hang down in
the middle, and meet their neighbours level.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

SLATS = (-0.25, 0.25)
END = 0.75  # the slat over the platform's tile
REACH = 1.02  # how far the ropes go at an end: to the platform's boards
WIDE = 0.33
SOUTH, NORTH = -0.41, 0.42
THICK = 0.1
ROPES = (0.2, -0.17)
ROPE = 0.036
SAG = 0.07  # how far a tile hangs down under somebody

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)
palette = kit.Palette("rope_bridge", {"slat": kit.wood("#d2d9ac"), "rope": "#5a5c70"}, rough=0.8)


def sag(x):
    """How far a tile somebody stands on hangs down at x, and its slope there."""
    if abs(x) >= 0.5:
        return 0.0, 0.0
    return -SAG * math.cos(math.pi * x), SAG * math.pi * math.sin(math.pi * x)


def slat(x, low):
    z, slope = sag(x) if low else (0.0, 0.0)
    outline = kit.rounded_rect(WIDE, NORTH - SOUTH, 0.07, segments=2)
    board = kit.extrude("slat", outline, THICK, "XY", (x, (NORTH + SOUTH) / 2, z - THICK), palette["slat"], 0.02, 1)
    board.rotation_euler.y = -math.atan(slope)
    return board


def tile(edges, low):
    ends = {-1: "w" in edges, 1: "e" in edges}
    parts = [slat(x, low) for x in SLATS] + [slat(s * END, low) for s, open_ in ends.items() if open_]
    west, east = (-REACH if ends[-1] else -0.5), (REACH if ends[1] else 0.5)
    along = [west, *(k / 4 for k in range(-2, 3) if low and west < k / 4 < east), east]
    for y in ROPES:
        points = [(x, y, (sag(x)[0] if low else 0.0) - THICK - ROPE * 0.6) for x in along]
        parts.append(kit.tube("rope", points, ROPE, palette["rope"], segments=8))
    mesh = kit.join(parts, ("slats_low_" if low else "slats_") + edges)
    kit.apply_transforms(mesh)
    return mesh


kit.export(
    [tile(edges, low) for low in (False, True) for edges in ("ns", "nes", "nsw", "nesw")], "rope_bridge", out, blend
)
