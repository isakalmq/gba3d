"""The two gates on the way to the Pokémon League, wide and narrow.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/league_gate.py [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/league_gate.glb with a mesh for each, `wide` (seven tiles) and `narrow`
(five). Read off the Ever Grande tileset (0x248-0x26c), 16 px a tile. The drawing covers five rows, but the
pillars' feet are in the last two, and a roof as deep as those two rows and two tiles up is drawn just
where the drawing has it. So that is where the gate stands, and the rows behind it are what its roof hides.

From the drawing's light: the roof is all one orange. Its wings are low and flat, slopes rise from them (the
west one lit, the east one in shade) to a crown with a beam along each side, and between the beams lies
a lower panel, whose shade side is by the west beam. The wings and slopes are boards with grooves between
them, and the ground shows through the panel's three slots. Under the crown its front end is open, with a
row of studs in the dark. The pillars are three blocks each, with a pale rim round a sunk face. Made up:
the back, which is like the front.

Units are tiles, the front faces -Y, and the origin is on the ground in the middle of the pillars' two rows.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "orange": "#ef9c5a",
    "groove": "#b9642a",
    "brown": "#a5633a",
    "navy": "#424a6b",
    "steel": "#6b6b84",
    "rivet": "#8c8c98",
    "face": "#84848e",
    "slate": "#63637b",
    "pale": "#dedec6",
    "olive": "#b4b88c",
}
DEEP = 0.98  # half the roof's depth
BEAM, EAVE, WING, CROWN = 2.06, 2.20, 2.36, 2.80  # heights: the steel beam, the roof on it, its wings, its crown
WING_WIDE, SLOPE_WIDE, RAIL = 0.45, 0.38, 0.32  # the wing's width, the slope's, the crown's side beams'
GROOVES = (0.31, 0.81, 1.31, 1.81)  # their middles, from the roof's back edge, and half their width
GROOVE = 0.055
SLOTS = ((0.40, 0.68), (0.90, 1.18), (1.40, 1.68))  # from the back edge
PANEL = 0.08  # how far the panel lies below the beams beside it


def gate(name, tiles, slot, palette):
    p = kit.Parts(palette)
    half = tiles / 2 - 0.08
    wing, crown = half - WING_WIDE, half - WING_WIDE - SLOPE_WIDE
    roof(p, half, wing, crown, slot)
    for y in (-1, 1):
        end(p, half, wing, crown, y)
    steel(p, half)
    for s in (-1, 1):
        pillar(p, s * (tiles / 2 - 0.52))
    ob = kit.join(p.take(), name)
    kit.apply_transforms(ob)
    return ob


def roof(p, half, wing, crown, slot):
    # the boards of the wings and slopes, over a darker layer that shows in the grooves
    cuts = [0.0] + [v for g in GROOVES for v in (g - GROOVE, g + GROOVE)] + [2 * DEEP]
    for s in (-1, 1):

        def ends(lift, over=0.0):
            line = [(s * (half + over), WING + lift), (s * wing, WING + lift), (s * crown, CROWN + lift)]
            under = [(s * crown, CROWN - 0.16), (s * wing, WING - 0.12), (s * (half + over), WING - 0.12)]
            return (line + under)[::-s]

        y0, y1 = -DEEP + 0.02, DEEP - 0.02
        p.front("groove", ends(-0.06, -0.05), (0, y0, 0), y1 - y0)
        for a, b in zip(cuts[::2], cuts[1::2]):
            p.front("orange", ends(0), (0, DEEP - b, 0), b - a, 0.012)
        # the beam along the crown's side
        x0, x1 = sorted((s * crown, s * (crown - RAIL)))
        p.box("orange", (x0, -DEEP - 0.02, CROWN - 0.16), (x1, DEEP + 0.02, CROWN + 0.04), 0.02)
    inner, top = crown - RAIL, CROWN + 0.04 - PANEL
    edges = [0.03] + [v for pair in SLOTS for v in pair] + [2 * DEEP - 0.03]
    for a, b in zip(edges[::2], edges[1::2]):
        p.box("orange", (-inner, DEEP - b, top - 0.13), (inner, DEEP - a, top), 0.012)
    for s in (-1, 1):  # beside the slots
        x0, x1 = sorted((s * slot, s * inner))
        for a, b in SLOTS:
            p.box("orange", (x0, DEEP - b - 0.02, top - 0.125), (x1, DEEP - a + 0.02, top - 0.003))


def end(p, half, wing, crown, y):
    """The roof's front (y = -1) or back end: a frame that follows its outline, open under the crown."""
    thick = 0.1
    at = -DEEP if y < 0 else DEEP - thick
    low, high = EAVE + 0.09, CROWN - 0.24
    inside = crown - 0.42 + (high - low)  # the opening's half width at its foot, and it narrows upwards
    top = inside - (high - low) * 0.7
    for s in (-1, 1):
        side = [(s * inside, low), (s * half, low), (s * half, WING - 0.03), (s * wing, WING - 0.03)]
        side += [(s * crown, CROWN - 0.03), (s * top, CROWN - 0.03), (s * top, high)]
        p.front("brown", side[::s], (0, at, 0), thick)
    p.front("brown", [(-top, high), (top, high), (top, CROWN - 0.03), (-top, CROWN - 0.03)], (0, at, 0), thick)
    p.box("brown", (-half, at, EAVE - 0.01), (half, at + thick, low))
    back = at + thick * (0.9 if y < 0 else 0.1)
    p.box("navy", (-inside, back - 0.01, low - 0.02), (inside, back + 0.01, high + 0.02))
    count = round(2 * (inside - 0.1) / 0.25)
    for i in range(count):
        x = (i - (count - 1) / 2) * 0.25
        stud = kit.box("stud", (0.11, 0.06, 0.05), (x, at + 0.05, (low + high) / 2), p.mat("orange"))
        stud.rotation_euler.y = math.radians(45)
        p.add(stud)


def steel(p, half):
    """The beam under the roof: one along each end and one over each pillar, with rivets on the front."""
    x = half - 0.06
    for y0, y1 in ((-DEEP + 0.04, -DEEP + 0.32), (DEEP - 0.32, DEEP - 0.04)):
        p.box("steel", (-x, y0, BEAM), (x, y1, EAVE), 0.01)
    for s in (-1, 1):
        x0, x1 = sorted((s * x, s * (x - 0.75)))
        p.box("steel", (x0 + 0.005, -DEEP + 0.3, BEAM + 0.005), (x1 - 0.005, DEEP - 0.3, EAVE))
    count = int(2 * x / 0.2)
    for i in range(count):
        u = (i - (count - 1) / 2) * 0.2
        p.box("rivet", (u - 0.045, -DEEP + 0.02, BEAM + 0.02), (u + 0.045, -DEEP + 0.05, BEAM + 0.075))


def pillar(p, x):
    """Three blocks one on the other, the lowest broader and on a plinth. Each has a pale ledge at its foot
    and pale edges up its corners, round faces that lie deeper."""
    for z0, z1, w, d, foot in (
        (0.16, 0.90, 0.46, 0.92, 0.15),
        (0.93, 1.43, 0.40, 0.84, 0.09),
        (1.46, 1.96, 0.40, 0.84, 0.09),
    ):
        p.box("face", (x - w + 0.05, -d + 0.05, z0), (x + w - 0.05, d - 0.05, z1))
        p.box("olive" if foot > 0.1 else "pale", (x - w, -d, z0), (x + w, d, z0 + foot), 0.015)
        if foot > 0.1:
            p.box("pale", (x - w + 0.02, -d + 0.02, z0 + foot), (x + w - 0.02, d - 0.02, z0 + foot + 0.05), 0.01)
        for sx in (-1, 1):
            for sy in (-1, 1):
                a, b = sorted((x + sx * (w - 0.005), x + sx * (w - 0.075)))
                c, e = sorted((sy * (d - 0.005), sy * (d - 0.075)))
                p.box("pale", (a, c, z0 + foot - 0.01), (b, e, z1), 0.01)
        p.box("navy", (x - w + 0.06, -d + 0.06, z1 - 0.01), (x + w - 0.06, d - 0.06, z1 + 0.04))
    p.box("slate", (x - 0.46, -0.92, 0), (x + 0.46, 0.92, 0.17), 0.015)
    p.box("slate", (x - 0.37, -0.81, 1.95), (x + 0.37, 0.81, BEAM + 0.01), 0.01)


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    palette = kit.Palette("league_gate", COLOURS, rough=0.6)
    kit.export([gate("wide", 7, 1.98, palette), gate("narrow", 5, 1.0, palette)], "league_gate", out, blend)


main()
