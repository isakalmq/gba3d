"""The Battle Pyramid: thirteen steps of orange stone, with a colonnade and a porch along the front.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/battle_pyramid.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/battle_pyramid.glb.

Read off the Battle Frontier's eastern tileset (0x24b-0x342, 16 px a tile): thirteen tiles wide. The
steps are one orange: their tops are drawn pale, and the sides that face the south darker, away from the
sun. The columns are ringed at the foot. The bands on the way up to the door are low steps.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "stone": "#fcb680",
    "riser": "#e8846e",
    "peach": "#f0a07c",
    "red": "#cd4a55",
    "coral": "#e06a62",
    "navy": "#414a6a",
    "slate": "#62627b",
}
STEPS, RISE = 13, 0.36
HALF, FRONT, BACK = 6.46, -1.46, 7.4
SIDE_IN, END_IN = 0.46, 0.33  # how much smaller each step is at the sides, and at the front and back
FLOOR = 0.36  # the first step's top, which the columns stand on
HALL, HALL_FRONT, HALL_TOP = 4.95, -1.34, 2.1  # the colonnade
PORCH, PORCH_FRONT, PORCH_TOP = 0.98, -1.78, 2.5
WAY, WAY_TOP = 0.46, 1.62


def stone(p, lo, hi, bevel=0.03):
    """A block whose top is pale and whose front and back are in the darker tone."""
    ob = p.box("stone", lo, hi, bevel)
    return p.repaint(ob, "riser", lambda c, n: abs(n.y) > 0.7)


def column(p, x, y, z0, z1, r=0.13):
    rings = [(0, z0), (r * 1.55, z0), (r * 1.55, z0 + 0.07)]
    for k in range(3):
        z = z0 + 0.07 + 0.12 * k
        rings += [(r * 1.32, z + 0.015), (r * 1.42, z + 0.06), (r * 1.32, z + 0.105)]
    rings += [(r, z0 + 0.46), (r * 0.94, z1 - 0.24), (0, z1 - 0.24)]
    p.lathe("stone", rings, (x, y, 0), 14, 50)
    p.lathe("coral", [(0, z1 - 0.26), (r * 1.1, z1 - 0.26), (r * 1.35, z1), (0, z1)], (x, y, 0), 14)


def build(name, out, blend):
    kit.reset()
    p = kit.Parts(kit.Palette(name, COLOURS, rough=0.75), inside=kit.material("inside", base="#3b4058", rough=0.9))
    solids = []
    for k in range(STEPS):
        lo = (-HALF + k * SIDE_IN, FRONT + k * END_IN, max(0, k * RISE - 0.05))
        solids.append(stone(p, lo, (HALF - k * SIDE_IN, BACK - k * END_IN, (k + 1) * RISE)))
    # the colonnade: dark behind its columns, under a slab that runs back into the pyramid
    hall = p.box("inside", (-HALL + 0.06, HALL_FRONT + 0.52, FLOOR - 0.02), (HALL - 0.06, 0.6, HALL_TOP - 0.3))
    solids.append(hall)
    p.box("coral", (-HALL, HALL_FRONT, HALL_TOP - 0.36), (HALL, 0.4, HALL_TOP - 0.2), 0.02)
    p.box("red", (-HALL + 0.03, HALL_FRONT + 0.05, HALL_TOP - 0.42), (HALL - 0.03, 0.4, HALL_TOP - 0.34))
    p.box("stone", (-HALL, HALL_FRONT, HALL_TOP - 0.21), (HALL, 0.75, HALL_TOP), 0.035)
    for s in (-1, 1):
        for x in (4.77, 3.52, 2.52, 1.52):
            column(p, s * x, HALL_FRONT + 0.22, FLOOR, HALL_TOP - 0.4)
    # the porch, with a block on its roof
    p.box("slate", (-PORCH + 0.04, PORCH_FRONT + 0.06, PORCH_TOP - 0.62), (PORCH - 0.04, 0, PORCH_TOP - 0.5))
    p.box("coral", (-PORCH, PORCH_FRONT, PORCH_TOP - 0.52), (PORCH, 0.3, PORCH_TOP - 0.2), 0.025)
    p.box("stone", (-PORCH, PORCH_FRONT, PORCH_TOP - 0.21), (PORCH, 1.2, PORCH_TOP), 0.035)
    stone(p, (-0.47, PORCH_FRONT + 0.25, PORCH_TOP - 0.02), (0.47, 1.5, PORCH_TOP + 0.36), 0.03)
    solids.append(p.box("inside", (-0.7, HALL_FRONT + 0.4, 0), (0.7, 0.6, PORCH_TOP - 0.55)))
    for s in (-1, 1):
        a, b = sorted((s * (WAY + 0.03), s * PORCH))
        solids.append(stone(p, (a, PORCH_FRONT + 0.02, 0), (b, FRONT + 0.2, FLOOR - 0.03), 0.02))
        column(p, s * 0.74, PORCH_FRONT + 0.24, FLOOR - 0.04, PORCH_TOP - 0.56)
    for solid in solids:
        kit.cut(solid, (-WAY, -2.2, -0.2), (WAY, 0.1, WAY_TOP), p.mat("inside"))
    # low steps up to the door, red under the porch; people walk over them
    for k in range(5):
        y, z = PORCH_FRONT - 0.42 + 0.17 * k, 0.018 + 0.014 * k
        p.box("stone" if k % 2 else "peach", (-WAY - 0.02, y, 0), (WAY + 0.02, y + 0.19, z))
    p.box("coral", (-WAY, PORCH_FRONT + 0.42, 0), (WAY, FRONT + 0.7, 0.085))
    p.box("red", (-WAY, PORCH_FRONT + 0.6, 0), (WAY, FRONT + 1.0, 0.09))
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model], name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    build("battle_pyramid", out, blend)
