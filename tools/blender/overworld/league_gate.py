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
row of studs in the dark. The pillars are three blocks each, and each block has a ledge at its foot and an edge
up each corner round a sunk face. They are all of one stone (the greys and pale tones in the drawing are its
light and shade), whose faint mottling and pits the script draws. Made up: the back, which is like the front.

Units are tiles, the front faces -Y, and the origin is on the ground in the middle of the pillars' two rows.
"""

import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import numpy as np  # noqa: E402

import bpy  # noqa: E402
import kit  # noqa: E402

COLOURS = {
    "orange": "#ef9c5a",
    "groove": "#b9642a",
    "brown": "#a5633a",
    "navy": "#424a6b",
    "steel": "#6b6b84",
    "rivet": "#8c8c98",
}
DEEP = 0.98  # half the roof's depth
BEAM, EAVE, WING, CROWN = 2.06, 2.20, 2.36, 2.80  # heights: the steel beam, the roof on it, its wings, its crown
WING_WIDE, SLOPE_WIDE, RAIL = 0.45, 0.38, 0.32  # the wing's width, the slope's, the crown's side beams'
GROOVES = (0.31, 0.81, 1.31, 1.81)  # their middles, from the roof's back edge, and half their width
GROOVE = 0.055
SLOTS = ((0.40, 0.68), (0.90, 1.18), (1.40, 1.68))  # from the back edge
STONE = "#cac9ba"
SUNK = 0.17  # how far the pillars' ledges and edges stand out of their faces
PANEL = 0.08  # how far the panel lies below the beams beside it


def gate(name, tiles, slot, palette, rock):
    p = kit.Parts(palette, stone=rock)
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


def stone():
    """The pillars' stone, a tile of it: broad soft mottling and a few pits, the same on every side."""
    size, rng = 256, np.random.default_rng(7)
    at = (np.arange(size) + 0.5) / size

    def clouds(cells):  # smooth noise that repeats from tile to tile
        grid = rng.uniform(-1, 1, (cells, cells))
        i = np.floor(at * cells).astype(int)
        f = at * cells - i
        f, j = f * f * (3 - 2 * f), (i + 1) % cells
        rows = grid[i] * (1 - f)[:, None] + grid[j] * f[:, None]
        return rows[:, i] * (1 - f) + rows[:, j] * f

    broad, grain = 0.6 * clouds(5) + 0.4 * clouds(11), clouds(48)
    pits = np.zeros((size, size))
    for u, v, r in zip(rng.uniform(0, 1, 26), rng.uniform(0, 1, 26), rng.uniform(0.008, 0.022, 26)):
        du, dv = np.abs(at - u), np.abs(at - v)
        far = np.hypot(np.minimum(du, 1 - du)[None, :], 1.4 * np.minimum(dv, 1 - dv)[:, None])
        pits = np.maximum(pits, np.clip(1.4 - far / r, 0, 1))
    tone = 1 + 0.07 * broad + 0.025 * grain - 0.16 * pits
    relief = 0.6 + 0.12 * broad + 0.05 * grain - 0.3 * pits
    base = np.array([int(STONE[k : k + 2], 16) / 255 for k in (1, 3, 5)])
    paths = []
    for name, picture in (("pillar_stone", tone[..., None] * base), ("pillar_relief", relief[..., None] * np.ones(3))):
        pixels = np.ones((size, size, 4), np.float32)
        pixels[..., :3] = np.clip(picture, 0, 1)
        image = bpy.data.images.new(name, size, size)
        image.pixels = pixels.ravel()
        image.filepath_raw = os.path.join(kit._TMP, name + ".png")
        image.file_format = "PNG"
        image.save()
        paths.append(image.filepath_raw)
    normal = kit.derived_normal(paths[1], 5.0)
    return kit.material("pillar_stone", tex=paths[0], normal=normal.filepath_raw, rough=0.95)


def pillar(p, x):
    """Three blocks one on the other, the lowest broader and on a plinth. Each has a ledge at its foot
    and an edge up each corner, round faces that lie deep between them."""

    def block(w, d, z0, z1, bevel=0.0):
        ob = p.box("stone", (x - w, -d, z0), (x + w, d, z1), bevel)
        kit.uv_box(ob)

    block(0.50, 0.98, 0, 0.13, 0.03)
    blocks = ((0.13, 0.88, 0.48, 0.96, 0.24), (0.96, 1.42, 0.45, 0.91, 0.16), (1.50, 1.94, 0.45, 0.91, 0.16))
    for z0, z1, w, d, foot in blocks:
        block(w - SUNK, d - SUNK, z0, z1 + 0.09)  # the sunk faces, and the joint over the block
        block(w, d, z0, z0 + foot, 0.045)
        for sx in (-1, 1):
            for sy in (-1, 1):
                a, b = sorted((x + sx * (w - 0.025), x + sx * (w - SUNK - 0.02)))
                c, e = sorted((sy * (d - 0.025), sy * (d - SUNK - 0.02)))
                kit.uv_box(p.box("stone", (a, c, z0 + foot - 0.05), (b, e, z1), 0.03))
    block(0.41, 0.86, 1.98, BEAM + 0.01, 0.015)


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    palette = kit.Palette("league_gate", COLOURS, rough=0.6)
    rock = stone()
    kit.export([gate("wide", 7, 1.98, palette, rock), gate("narrow", 5, 1.0, palette, rock)], "league_gate", out, blend)


main()
