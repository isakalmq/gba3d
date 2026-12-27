"""The rails over the river on Route 119, which the Acro Bike balances and hops along.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/acro_rail.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/acro_rail.glb: a tile of rail each way, `east` (General 0x0ed, 0x0f0-0x0f2,
0x0fb, 0x0fd) and `north` (0x0ec, 0x0f3, 0x0f4, 0x0f7).

The drawing is a row of white boards, one to a tile, with a pale blue frame round each and a darker front:
the beam's own side, in shade. Two thin dark legs a tile carry it, down into the water. Where a rail runs on
over the bank its legs end in the rock.

Units are tiles, the front faces -Y, and the origin is the middle of the tile, as high as the land the rails
start from. The boards' top is DECK above it, the object type's stand_height.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "board": "#fbfcff",
    "beam": kit.painted_metal("#9cb4de"),
    "leg": kit.painted_metal("#414a6a"),
}
DECK = 0.06
WIDE, TALL = 0.21, 0.17  # half the beam's width, and its height
RIM = 0.045  # what shows of the frame round a board
LEGS, LEG, DOWN = (-0.25, 0.25), 0.045, 2.1  # where they stand, half their width and how far down they reach


def rail(p, name):
    """A tile of it, along x or y."""

    def box(colour, along, across, z0, z1, bevel=0.0):
        lo, hi = ((along[0], across[0]), (along[1], across[1]))
        if name == "north":
            lo, hi = lo[::-1], hi[::-1]
        p.box(colour, (*lo, z0), (*hi, z1), bevel)

    top = DECK - 0.012
    box("beam", (-0.498, 0.498), (-WIDE, WIDE), top - TALL, top, 0.012)
    box("board", (-0.5 + RIM, 0.5 - RIM), (RIM - WIDE, WIDE - RIM), top - 0.01, DECK, 0.006)
    for x in LEGS:
        box("leg", (x - LEG, x + LEG), (-LEG, LEG), -DOWN, top - TALL + 0.01)
    mesh = kit.join(p.take(), name)
    kit.apply_transforms(mesh)
    return mesh


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    parts = kit.Parts(kit.Palette("acro_rail", COLOURS, rough=0.5))
    kit.export([rail(parts, name) for name in ("east", "north")], "acro_rail", out, blend)
