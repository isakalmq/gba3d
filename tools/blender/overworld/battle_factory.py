"""The Battle Factory: octagonal blocks of three and two storeys, banded in yellow glass, grey and brown.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/battle_factory.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/battle_factory.glb.

Read off the Battle Frontier's western tileset (0x230-0x357, 16 px a tile): fourteen tiles wide. The
drawing's bands change colour at every corner, grey to lilac and brown to orange: light on the cut
corners, so they are the same bands, a little paler there. The glass has a white sill, with short dark
dashes under it: vents. The roofs are plain white with a lilac rim, and the wings' run into one another.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "band": "#a2a1ae",
    "band_lit": "#cfc8da",
    "stripe": "#b65a3c",
    "stripe_lit": "#ea9430",
    "white": "#ffffff",
    "rim": "#d5cdde",
    "navy": "#414a6a",
    "foot": "#83838f",
    "slate": "#8b8b96",
}
CUT = 0.48  # the corners cut off
STOREY, FOOT = 1.7, 0.36  # a storey's height, and that of the grey foot
GLASS = 0.86  # the glass's share of a storey, in tiles
BACK_IN = 0.1  # how far the glass stands back from the bands
# the blocks: middle, half the width, the front, the back, the storeys. The wings' share one roof
BLOCKS = [(0.0, 2.0, -1.46, 3.3, 3)]
for side in (-1, 1):
    BLOCKS += [(side * 2.0, 1.51, -0.98, 3.6, 2), (side * 5.0, 1.5, -0.98, 3.6, 2), (side * 5.5, 1.5, 0.35, 2.9, 2)]
DOOR, DOOR_TOP, INSIDE = 0.4, 1.6, 1.0


def octagon(block, z, inset=0.0):
    """A block's outline at height z, counter-clockwise from above, moved in by `inset`."""
    middle, half, y0, y1, _ = block
    x0, x1, y0, y1 = middle - half + inset, middle + half - inset, y0 + inset, y1 - inset
    c = CUT - inset * (2 - math.sqrt(2))
    points = [(x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c)]
    return [(x, y, z) for x, y in [*points, (x0, y0 + c)]]


def corner(c, n):
    return abs(n.x) > 0.4 and abs(n.z) < 0.5


def tower(p, block, sunk):
    """One block, storey by storey, `sunk` a hair so that no two share a plane. Returns the solids that a
    doorway passes through."""
    storeys, solids = block[4], []

    def slab(colour, z0, z1, inset=0.0, lit=None):
        ob = p.loft(
            colour, [octagon(block, max(z0 - sunk, 0), inset + sunk / 3), octagon(block, z1 - sunk, inset + sunk / 3)]
        )
        if lit:
            p.repaint(ob, lit, corner)
        solids.append(ob)
        return ob

    slab("foot", 0, 0.05, -0.02)
    slab("band", 0.05, FOOT, lit="band_lit")
    for k in range(storeys):
        z = FOOT + k * STOREY
        slab("white", z, z + 0.1, -0.025)
        slab("glass", z + 0.09, z + 0.1 + GLASS, BACK_IN)
        top = z + 0.1 + GLASS
        slab("band", top, z + STOREY, lit="band_lit")
        for a, b in ((0.06, 0.17), (0.25, 0.43)):  # the thin stripe and the broad one
            slab("stripe", top + a, top + b, -0.012, "stripe_lit")
        # the vents under the sill
        vents(p, block, z)
        # a post at each corner of the glass
        for x, y, _ in octagon(block, 0, BACK_IN - 0.02)[:4] + octagon(block, 0, BACK_IN - 0.02)[7:]:
            p.box("slate", (x - 0.025, y - 0.025, z + 0.1), (x + 0.025, y + 0.025, top))
    high = FOOT + storeys * STOREY
    slab("rim", high, high + 0.1, -0.03)
    p.loft("white", [octagon(block, high + 0.09, 0.13), octagon(block, high + 0.115 - sunk, 0.13)])
    return solids


def join_roofs(p):
    """The wings' roofs are one: white over the rims between their blocks."""
    z = FOOT + 2 * STOREY + 0.09
    front, back = BLOCKS[1][2], BLOCKS[1][3]
    for s in (-1, 1):
        p.box("white", (s * 3.5 - 0.25, front + CUT + 0.06, z), (s * 3.5 + 0.25, back - CUT - 0.06, z + 0.027))
        front2, back2 = BLOCKS[3][2:4]
        p.box("white", (s * 6.45 - 0.25, front2 + 0.13, z), (s * 6.45 + 0.09, back2 - 0.13, z + 0.029))


def vents(p, block, z):
    middle, half, y0, _, _ = block
    wide, y = half - CUT, y0 - 0.004
    n = round(wide * 2 / 0.98)
    shapes = []
    for i in range(n):
        x = middle + (i - (n - 1) / 2) * 0.98
        shapes.append(
            [(x - 0.24, y, z - 0.085), (x + 0.24, y, z - 0.085), (x + 0.24, y, z - 0.03), (x - 0.24, y, z - 0.03)]
        )
    p.paint("navy", shapes)


def door(p, solids):
    """The shutter over the way in, which the game draws up into the wall."""
    y = BLOCKS[0][2]
    for solid in solids:
        kit.cut(solid, (-DOOR, y - 0.5, 0.05), (DOOR, y + INSIDE, DOOR_TOP), p.mat("inside"))
    for s in (-1, 1):
        a, b = sorted((s * DOOR, s * (DOOR + 0.1)))
        p.box("navy", (a, y - 0.05, 0), (b, y + 0.12, DOOR_TOP + 0.12))
        a, b = sorted((s * (DOOR + 0.012), s * (DOOR + 0.07)))
        p.box("rim", (a, y - 0.065, 0.05), (b, y + 0.1, DOOR_TOP + 0.07))
    p.box("navy", (-DOOR - 0.1, y - 0.05, DOOR_TOP), (DOOR + 0.1, y + 0.12, DOOR_TOP + 0.13))
    p.box("rim", (-DOOR - 0.07, y - 0.065, DOOR_TOP + 0.02), (DOOR + 0.07, y + 0.1, DOOR_TOP + 0.08))
    kept, p.made = p.made, []
    y += 0.18  # behind the windows upstairs, which it is drawn up past
    p.box("slate", (-DOOR, y, 0.06), (DOOR, y + 0.05, DOOR_TOP))
    p.box("glass", (-DOOR + 0.07, y - 0.02, 0.17), (DOOR - 0.07, y + 0.03, DOOR_TOP - 0.1), 0.01)
    leaf = kit.door_leaf(p.take(), "slide_up", (0, y, 0))
    p.made = kept
    return leaf


def build(name, out, blend):
    kit.reset()
    p = kit.Parts(
        kit.Palette(name, COLOURS, rough=0.65),
        glass=kit.material("glass_yellow", base="#ffe23a", rough=0.25, emission="#ffd820", emission_strength=0.12),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    solids = [tower(p, block, 0.006 * (i % 4)) for i, block in enumerate(BLOCKS)][0]
    join_roofs(p)
    leaf = door(p, solids)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model, leaf], name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    build("battle_factory", out, blend)
