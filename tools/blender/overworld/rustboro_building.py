"""Rustboro City's stone buildings: the brick blocks, Devon's headquarters and the fountain.

    blender -b --factory-startup -P tools/blender/overworld/rustboro_building.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes every model below to godot/assets/overworld, or only --variant's. The seven brick
blocks are one kit in two finishes, read off the Rustboro tileset (16 px a tile):

  sand   (metatiles 0x220-0x243) flat roof behind a parapet, a dentil band under it, arched
         windows, and on some a square ventilation shaft at the roof's right end
  slate  (metatiles 0x214-0x23e) flat slated roof inside a low rim, cross windows under a
         stone hood

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width,
1.5 tiles north of its south edge at ground level, as for the Petalburg houses. Heights are
the sprite's wall heights scaled to stand beside those houses; the rest of the footprint's
rows is roof. The back row is roof the player walks behind, so no wall reaches into it.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

FRONT = -1.44  # the front wall's face: just inside the footprint's south edge
DOORWAY = (1.0, 2.0)  # width and height of the opening a door is set in
RECESS = 0.16  # and how far its back stands behind the wall's face

# width, depth and wall height; the door's column; windows as (column, height of the middle);
# window height; whether the roof has the shaft
BLOCKS = {
    "rustboro_house": ("sand", 5, 3.3, 2.75, 2, [(1, 1.72), (3, 1.72)], 1.12, True),
    "rustboro_house_wide": ("sand", 6, 3.3, 2.75, 2, [(1, 1.72), (3, 1.72), (4, 1.72)], 1.12, False),
    "rustboro_school": ("sand", 7, 3.3, 2.75, 3, [(1, 1.72), (2, 1.72), (4, 1.72), (5, 1.72)], 1.12, True),
    "rustboro_flats": (
        "sand",
        9,
        3.7,
        3.8,
        4,
        [(1, 1.5), (7, 1.5), (1, 2.86), (3, 2.86), (5, 2.86), (7, 2.86)],
        1.02,
        True,
    ),
    "rustboro_cottage": ("slate", 5, 3.3, 2.75, 2, [(1, 1.66), (3, 1.66)], 1.0, False),
    "rustboro_tower": ("slate", 4, 4.7, 5.0, None, [(c, z) for z in (1.4, 3.3) for c in (1, 2)], 1.0, False),
    "rustboro_apartments": (
        "slate",
        7,
        5.2,
        5.7,
        2,
        [(c, z) for z in (1.22, 2.3, 3.72, 4.8) for c in (1, 3, 5)],
        0.86,
        False,
    ),
}
COLOURS = {
    "navy": "#474f6e",
    "steel": "#83838f",
    "white": "#f4f4ee",
    "sand_wall": "#c0be94",
    "sand_brick": "#aeac83",
    "sand_trim": "#dcdac0",
    "sand_base": "#a3a17a",
    "sand_roof": "#d6d5ba",
    "sand_line": "#c3c2a2",
    "slate_wall": "#b9bdc2",
    "slate_brick": "#a5aab1",
    "slate_trim": "#d3d8dd",
    "slate_base": "#959ba3",
    "slate_roof": "#d3d4d3",
    "slate_line": "#bbc0c4",
    "gold": "#c8b36a",
    "gold_brick": "#b89e60",
    "bronze": "#b08d58",
    "blue": "#86aed6",
}


class Builder:
    """One building's parts: plain colours from one palette, and the glass."""

    def __init__(self):
        kit.reset()
        self.palette = kit.Palette("rustboro", COLOURS, rough=0.8)
        self.glass = kit.material("glass", base="#8ec0e8", rough=0.25)
        self.parts = []

    def mat(self, colour):
        return self.glass if colour == "glass" else self.palette[colour]

    def box(self, colour, lo, hi, bevel=0.0, segments=1):
        self.parts.append(kit.box_minmax("box", lo, hi, self.mat(colour), bevel, segments))

    def shape(self, colour, outline, x, y, z, depth, bevel=0.0):
        """An upright slab whose front face stands at y, `depth` deep."""
        ob = kit.extrude("shape", outline, depth, loc=(x, y + depth / 2, z), mat=self.mat(colour), bevel=bevel)
        if bevel:
            ob.modifiers[-1].segments = 1
        self.parts.append(ob)

    def quads(self, colour, quads):
        """Flat marks a hair off a surface, each four points counter-clockwise from outside."""
        verts = [p for quad in quads for p in quad]
        faces = [tuple(range(i, i + 4)) for i in range(0, len(verts), 4)]
        self.parts.append(kit.from_pydata("marks", verts, faces, self.mat(colour)))

    def bricks(self, colour, a0, a1, z0, z1, face, plane, skip=()):
        """Scattered brick marks on a wall from a0 to a1, z0 to z1. `face` is south, north,
        east or west, `plane` where the wall stands, `skip` the (a0, z0, a1, z1) of openings."""
        w, h, dx, dz = 0.25, 0.12, 0.5, 0.25
        quads = []
        rows = int((z1 - z0) / dz)
        cols = int((a1 - a0) / dx) + 1
        # centre the pattern so both ends of the wall look alike
        start = (a0 + a1 - (cols - 1) * dx) / 2
        for row in range(rows):
            z = z0 + (row + 0.5) * (z1 - z0) / rows
            for col in range(cols):
                a = start + col * dx + (dx / 4 if row % 2 else -dx / 4)
                lo, hi = max(a - w / 2, a0 + 0.02), min(a + w / 2, a1 - 0.02)
                if hi - lo < w / 2 or any(
                    hi > s[0] and lo < s[2] and z + h / 2 > s[1] and z - h / 2 < s[3] for s in skip
                ):
                    continue
                corners = [(lo, z - h / 2), (hi, z - h / 2), (hi, z + h / 2), (lo, z + h / 2)]
                if face in ("north", "west"):
                    corners.reverse()
                off = -0.006 if face in ("south", "west") else 0.006
                quads.append(
                    [(u, plane + off, v) if face in ("south", "north") else (plane + off, u, v) for u, v in corners]
                )
        if quads:
            self.quads(colour, quads)

    def export(self, name, out, blend):
        model = kit.join(self.parts, name)
        kit.apply_transforms(model)
        kit.export([model], name, out, blend)


def arch(w, h, steps=8):
    """A round-headed opening w wide and h tall, its sill at 0."""
    r = w / 2
    top = [(r * math.cos(math.pi * i / steps), h - r + r * math.sin(math.pi * i / steps)) for i in range(steps + 1)]
    return [(-r, 0), (r, 0), *top]


def sand_window(b, x, z, h, y):
    w, z0 = 0.72, z - h / 2
    b.shape("steel", arch(w, h), x, y - 0.03, z0, 0.05)
    b.shape("sand_trim", arch(w - 0.08, h - 0.08), x, y - 0.055, z0 + 0.04, 0.05)
    b.shape("navy", arch(w - 0.24, h - 0.27), x, y - 0.065, z0 + 0.17, 0.03)
    b.shape("glass", arch(w - 0.32, h - 0.35), x, y - 0.075, z0 + 0.21, 0.03)
    b.box("navy", (x - w / 2 + 0.14, y - 0.085, z + 0.05), (x + w / 2 - 0.14, y - 0.04, z + 0.1))
    b.box("sand_trim", (x - w / 2 - 0.03, y - 0.12, z0), (x + w / 2 + 0.03, y, z0 + 0.11), 0.012)


def slate_window(b, x, z, h, y):
    w, z0, z1 = 0.7, z - h / 2, z + h / 2
    b.box("slate_trim", (x - w / 2, y - 0.04, z0), (x + w / 2, y, z1 - 0.06))
    b.box("navy", (x - w / 2 + 0.06, y - 0.055, z0 + 0.09), (x + w / 2 - 0.06, y, z1 - 0.1))
    mid = (z0 + z1) / 2 + 0.03
    for sx in (-1, 1):
        for lo, hi in ((z0 + 0.14, mid - 0.025), (mid + 0.025, z1 - 0.14)):
            x0, x1 = sorted((x + sx * 0.03, x + sx * (w / 2 - 0.11)))
            b.box("glass", (x0, y - 0.065, lo), (x1, y, hi))
    # the stone hood throws its own shadow on the panes
    hood = [(-w / 2 - 0.05, 0), (w / 2 + 0.05, 0), (w / 2 + 0.05, 0.07), (w / 2 - 0.1, 0.17), (-w / 2 + 0.1, 0.17)]
    b.shape("white", [*hood, (-w / 2 - 0.05, 0.07)], x, y - 0.13, z1 - 0.13, 0.13, 0.012)
    b.box("slate_trim", (x - w / 2 - 0.03, y - 0.1, z0), (x + w / 2 + 0.03, y, z0 + 0.08), 0.012)


def door(b, finish, x, y):
    """The iron door with a crossed grille, in a stone frame, set into the wall's doorway
    (see walls): the frame is flush with the wall and the leaf stands back from it."""
    w, h = DOORWAY[0] / 2, DOORWAY[1]
    back = y + RECESS
    b.box("steel", (x - w, back - 0.03, 0), (x + w, back + 0.02, h))
    i, top = w - 0.1, h - 0.1
    frame = [(w, 0), (w, h), (-w, h), (-w, 0), (-i, 0), (-i, top), (i, top), (i, 0)]
    b.shape(finish + "_trim", frame, x, y + 0.01, 0, RECESS)
    b.box(finish + "_base", (x - i, y + 0.01, 0), (x + i, back, 0.05))
    b.box("navy", (x - 0.36, back - 0.05, 0.05), (x + 0.36, back, 1.84))
    b.box("steel", (x - 0.3, back - 0.06, 0.13), (x + 0.3, back, 1.78))
    b.box("navy", (x - 0.25, back - 0.067, 0.18), (x + 0.25, back, 1.73))
    cx, cz, t = 0.25, 0.775, 0.055
    for s in (-1, 1):
        bar = [(-s * cx - t, -cz), (-s * cx + t, -cz), (s * cx + t, cz), (s * cx - t, cz)]
        bar = [(max(-0.25, min(0.25, u)), v) for u, v in bar]
        b.shape(finish + "_trim", bar, x, back - 0.085, 0.955, 0.03)
    b.shape(finish + "_trim", [(0, -0.17), (0.13, 0), (0, 0.17), (-0.13, 0)], x, back - 0.095, 0.955, 0.03)


def walls(b, finish, x0, x1, y0, y1, height, openings, door_x=None):
    """Brick walls with corner piers and a plinth, and a doorway RECESS deep at door_x."""
    outline = [(x1, 0), (x1, height), (x0, height), (x0, 0)]
    base = finish + "_base"
    if door_x is None:
        b.box(base, (x0 - 0.09, y0 - 0.09, 0), (x1 + 0.09, y1 + 0.09, 0.34), 0.03, 2)
    else:
        left, right, top = door_x - DOORWAY[0] / 2, door_x + DOORWAY[0] / 2, DOORWAY[1]
        outline += [(left, 0), (left, top), (right, top), (right, 0)]
        b.box(base, (x0 - 0.086, y0 + RECESS, 0), (x1 + 0.086, y1 + 0.09, 0.336), 0.03, 2)
        b.box(base, (x0 - 0.09, y0 - 0.09, 0), (left, y0 + RECESS + 0.1, 0.34), 0.03, 2)
        b.box(base, (right, y0 - 0.09, 0), (x1 + 0.09, y0 + RECESS + 0.1, 0.34), 0.03, 2)
    b.shape(finish + "_wall", outline, 0, y0, 0, RECESS)
    b.box(finish + "_wall", (x0, y0 + RECESS, 0), (x1, y1, height))
    for face, a0, a1, plane in (
        ("south", x0, x1, y0),
        ("north", x0, x1, y1),
        ("west", y0, y1, x0),
        ("east", y0, y1, x1),
    ):
        skip = openings if face == "south" else ()
        b.bricks(finish + "_brick", a0 + 0.42, a1 - 0.42, 0.42, height - 0.06, face, plane, skip)
    for x in (x0, x1):
        for y in (y0, y1):
            sx, sy = (1 if x == x1 else -1), (1 if y == y1 else -1)
            xs, ys = sorted((x + sx * 0.05, x - sx * 0.34)), sorted((y + sy * 0.05, y - sy * 0.34))
            b.box(finish + "_trim", (xs[0], ys[0], 0), (xs[1], ys[1], height), 0.025, 2)


def parapet(b, colour, x0, x1, y0, y1, z0, z1, thick, bevel=0.03):
    """Four walls round a flat roof. The side walls are a hair smaller, so no faces coincide."""
    b.box(colour, (x0, y0, z0), (x1, y0 + thick, z1), bevel, 2)
    b.box(colour, (x0, y1 - thick, z0), (x1, y1, z1), bevel, 2)
    b.box(colour, (x0 + 0.004, y0 + thick / 2, z0), (x0 + thick, y1 - thick / 2, z1 - 0.004), bevel, 2)
    b.box(colour, (x1 - thick, y0 + thick / 2, z0), (x1 - 0.004, y1 - thick / 2, z1 - 0.004), bevel, 2)


def sand_roof(b, x0, x1, y0, y1, height, shaft):
    x0, x1, y0, y1 = x0 - 0.1, x1 + 0.1, y0 - 0.1, y1 + 0.1
    b.box("sand_base", (x0, y0, height - 0.12), (x1, y1, height), 0.015)
    b.box("navy", (x0 + 0.05, y0 + 0.05, height), (x1 - 0.05, y1 - 0.05, height + 0.13))
    n = round((x1 - x0) / 0.36)
    for i in range(n):
        x = x0 + (i + 0.5) * (x1 - x0) / n
        for ya, yb in ((y0 + 0.01, y0 + 0.08), (y1 - 0.08, y1 - 0.01)):
            b.box("sand_base", (x - 0.11, ya, height + 0.02), (x + 0.11, yb, height + 0.13))
    top = height + 0.13
    b.box("sand_base", (x0, y0, top), (x1, y1, top + 0.1), 0.015)
    deck = top + 0.12
    b.box("sand_roof", (x0 + 0.1, y0 + 0.1, top), (x1 - 0.1, y1 - 0.1, deck))
    parapet(b, "sand_trim", x0, x1, y0, y1, top + 0.08, top + 0.4, 0.24)
    parapet(b, "white", x0 + 0.05, x1 - 0.05, y0 + 0.05, y1 - 0.05, top + 0.38, top + 0.44, 0.14, 0.012)
    # the lattice of the roofing: diamonds of a third of a tile
    ix0, ix1, iy0, iy1 = x0 + 0.3, x1 - 0.3, y0 + 0.3, y1 - 0.3
    nx, ny = round((ix1 - ix0) / 0.42), round((iy1 - iy0) / 0.42)
    r, quads = 0.1, []
    for i in range(2 * nx - 1):
        for j in range(2 * ny - 1):
            if (i + j) % 2 == 0:
                x, y = ix0 + (i + 1) * (ix1 - ix0) / (2 * nx), iy0 + (j + 1) * (iy1 - iy0) / (2 * ny)
                quads.append(
                    [
                        (x, y - r, deck + 0.006),
                        (x + r, y, deck + 0.006),
                        (x, y + r, deck + 0.006),
                        (x - r, y, deck + 0.006),
                    ]
                )
    b.quads("sand_line", quads)
    if shaft:
        sx, sy, s = x1 - 0.96, y1 - 0.86, 0.56
        b.box("steel", (sx - s + 0.05, sy - s + 0.05, deck), (sx + s - 0.05, sy + s - 0.05, top + 0.75))
        b.box("sand_trim", (sx - s, sy - s, top + 0.42), (sx + s, sy + s, top + 0.86), 0.03, 2)
        parapet(
            b, "white", sx - s + 0.05, sx + s - 0.05, sy - s + 0.05, sy + s - 0.05, top + 0.84, top + 0.95, 0.15, 0.012
        )
        b.box("steel", (sx - 0.36, sy - 0.36, top + 0.8), (sx + 0.36, sy + 0.36, top + 0.868))
        b.box("navy", (sx - 0.28, sy - 0.28, top + 0.8), (sx + 0.28, sy + 0.2, top + 0.875))


def slate_roof(b, x0, x1, y0, y1, height):
    """A flat slated roof inside a low white rim, over a row of tile ends front and back."""
    x0, x1, y0, y1 = x0 - 0.1, x1 + 0.1, y0 - 0.1, y1 + 0.1
    b.box("navy", (x0 + 0.04, y0 + 0.04, height - 0.06), (x1 - 0.04, y1 - 0.04, height + 0.02))
    b.box("slate_base", (x0, y0, height), (x1, y1, height + 0.26), 0.015)
    n = round((x1 - x0 - 0.3) / 0.5)
    for i in range(n):
        x = x0 + 0.15 + (i + 0.5) * (x1 - x0 - 0.3) / n
        for ya, yb in ((y0 - 0.05, y0 + 0.05), (y1 - 0.05, y1 + 0.05)):
            b.box("slate_trim", (x - 0.14, ya, height + 0.03), (x + 0.14, yb, height + 0.24), 0.025)
    deck = height + 0.28
    b.box("slate_roof", (x0 + 0.1, y0 + 0.1, height + 0.2), (x1 - 0.1, y1 - 0.1, deck))
    parapet(b, "white", x0 - 0.02, x1 + 0.02, y0 - 0.06, y1 + 0.06, height + 0.24, height + 0.42, 0.24)
    # short dashes in staggered courses
    ix0, ix1, iy0, iy1 = x0 + 0.34, x1 - 0.34, y0 + 0.3, y1 - 0.3
    rows, cols = round((iy1 - iy0) / 0.3), round((ix1 - ix0) / 0.5)
    quads = []
    for row in range(rows):
        y = iy0 + (row + 0.5) * (iy1 - iy0) / rows
        for col in range(cols):
            x = ix0 + (col + (0.3 if row % 2 else 0.7)) * (ix1 - ix0) / cols
            corners = ((-0.13, -0.05), (0.13, -0.05), (0.13, 0.05), (-0.13, 0.05))
            quads.append([(x + u, y + v, deck + 0.006) for u, v in corners])
    b.quads("slate_line", quads)


def block(b, finish, width, depth, height, door_column, windows, window_height, shaft):
    x0, x1 = -width / 2 + 0.14, width / 2 - 0.14
    y0, y1 = FRONT + 0.1, FRONT + depth
    column = [i + 0.5 - width / 2 for i in range(width)]
    openings = [
        (column[c] - 0.42, z - window_height / 2 - 0.03, column[c] + 0.42, z + window_height / 2 + 0.05)
        for c, z in windows
    ]
    if door_column is not None:
        openings.append((column[door_column] - 0.52, 0, column[door_column] + 0.52, 2.02))
    door_x = None if door_column is None else column[door_column]
    walls(b, finish, x0, x1, y0, y1, height, openings, door_x)
    window = {"sand": sand_window, "slate": slate_window}[finish]
    for c, z in windows:
        window(b, column[c], z, window_height, y0)
    if door_column is not None:
        door(b, finish, door_x, y0)
    if finish == "sand":
        sand_roof(b, x0, x1, y0, y1, height, shaft)
    else:
        slate_roof(b, x0, x1, y0, y1, height)


def cornice(b, x0, x1, y0, y1, z):
    """The stone string course between two storeys."""
    b.box("steel", (x0 - 0.05, y0 - 0.05, z - 0.09), (x1 + 0.05, y1 + 0.05, z + 0.09))
    b.box("sand_trim", (x0 - 0.12, y0 - 0.12, z - 0.02), (x1 + 0.12, y1 + 0.12, z + 0.13), 0.025, 2)


def devon():
    """Devon Corporation (0x288-0x2b6): two wings, and the hall with the entrance standing one
    row in front of them and higher."""
    b = Builder()
    # -- wings: the front of the footprint's eighth row
    x1, y0, y1, height = 4.86, FRONT + 1.08, FRONT + 5.7, 4.9
    b.box("gold", (-x1, y0, 0), (x1, y1, height))
    arches, holes = [-0.92, -0.46, 0, 0.46, 0.92], [-0.92, 0, 0.92]
    for s in (-1, 1):
        cx = s * 3.42
        skip = [(cx + a - 0.24, z - 0.5, cx + a + 0.24, z + 0.5) for z in (2.52, 4.1) for a in (-0.5, 0.5)]
        skip += [(cx - 1.2, 0, cx + 1.2, 1.78)]
        b.bricks("gold_brick", cx - 1.1, cx + 1.1, 2.12, 3.02, "south", y0, skip)
        b.bricks("gold_brick", cx - 1.1, cx + 1.1, 3.66, 4.62, "south", y0, skip)
        for z in (2.52, 4.1):
            for a in (-0.5, 0.5):
                b.shape("white", arch(0.4, 0.96), cx + a, y0 - 0.04, z - 0.46, 0.05)
                b.shape("navy", arch(0.27, 0.83), cx + a, y0 - 0.055, z - 0.4, 0.05)
        for z in (1.96, 3.46):
            b.box("sand_trim", (cx - 1.12, y0 - 0.07, z - 0.1), (cx + 1.12, y0, z + 0.08), 0.015)
        for a in arches:
            b.shape("white", arch(0.34, 0.44), cx + a, y0 - 0.04, 0.66, 0.05)
            b.shape("navy", arch(0.22, 0.34), cx + a, y0 - 0.055, 0.69, 0.05)
        for a in holes:
            for r, colour, y in ((0.18, "white", 0.03), (0.12, "navy", 0.045)):
                b.parts.append(kit.cylinder("porthole", r, 0.03, (cx + a, y0 - y, 1.35), b.mat(colour), 16, axis="Y"))
        px = sorted((s * (x1 - 0.2), s * (x1 + 0.08)))
        for y in (y0, y1):
            b.box("sand_trim", (px[0], y - 0.2, 0), (px[1], y + 0.2, height), 0.03, 2)
        side = "east" if s > 0 else "west"
        for z0, z1 in ((0.6, 1.6), (2.1, 3.1), (3.6, 4.6)):
            b.bricks("gold_brick", y0 + 0.3, y1 - 0.3, z0, z1, side, s * x1)
    b.box("sand_base", (-x1 - 0.07, y0 - 0.07, 0), (x1 + 0.07, y1 + 0.07, 0.3), 0.03, 2)
    b.box("sand_trim", (-x1 - 0.03, y0 - 0.04, 0.28), (x1 + 0.03, y1 + 0.04, 0.5), 0.02)
    for z in (1.76, 3.24, height):
        cornice(b, -x1, x1, y0, y1, z)
    deck = height + 0.18
    b.box("sand_roof", (-x1, y0, height), (x1, y1, deck))
    parapet(b, "white", -x1 - 0.12, x1 + 0.12, y0 - 0.12, y1 + 0.12, height + 0.1, height + 0.5, 0.3, 0.08)
    for s in (-1, 1):
        roof_marks(b, s * 3.4, 1.15, y0 + 0.35, y1 - 0.35, deck)

    # -- the hall
    x1, y0, y1, height = 1.86, FRONT + 0.1, FRONT + 5.8, 5.7
    # the pair of open archways is cut into the front wall
    front = [(x1, 0), (x1, height), (-x1, height), (-x1, 0)]
    for x in (-0.5, 0.5):
        opening = [(x + u, v) for u, v in arch(0.92, 1.94)]
        front += [opening[0], *reversed(opening[2:]), opening[1]]
        inner = arch(0.76, 1.86)
        rim = [*opening[1:], opening[0], *[(x + u, v) for u, v in (inner[0], *reversed(inner[2:]), inner[1])]]
        b.shape("sand_trim", rim, 0, y0 + 0.01, 0, RECESS)
    b.shape("gold", front, 0, y0, 0, RECESS)
    b.box("gold", (-x1, y0 + RECESS, 0), (x1, y1, height))
    b.box("navy", (-0.97, y0 + RECESS - 0.02, 0), (0.97, y0 + RECESS + 0.05, 1.96))
    for s in (-1, 1):
        b.bricks("sand_brick", y0 + 0.2, y0 + 0.9, 0.5, height - 0.3, "east" if s > 0 else "west", s * x1)
        b.box(
            "sand_trim",
            (min(s * x1, s * 1.52) - 0.05, y0 - 0.1, 0),
            (max(s * x1, s * 1.52) + 0.05, y0 + 0.3, height),
            0.03,
            2,
        )
        b.box("sand_base", (min(s * 1.94, s * 0.98), y0 - 0.17, 0), (max(s * 1.94, s * 0.98), y0 + 0.3, 0.42), 0.03, 2)
    b.bricks("gold_brick", -1.4, 1.4, 0.5, 2.0, "south", y0, [(-1.0, 0, 1.0, 1.98)])
    b.box("bronze", (-1.5, y0 - 0.09, 2.12), (1.5, y0, 2.3), 0.015)
    for x in (-1, 0, 1):
        b.box("steel", (x - 0.12, y0 - 0.14, 2.0), (x + 0.12, y0, 2.14), 0.02)
    for z in (2.42, 4.02):
        cornice(b, -x1, x1, y0, y1, z)
        b.box("sand_base", (-1.52, y0 - 0.05, z + 0.12), (1.52, y0, z + 0.3), 0.015)
        for x in (-1, 0, 1):
            b.box("sand_trim", (x - 0.1, y0 - 0.12, z + 0.12), (x + 0.1, y0, z + 1.5), 0.025, 2)
            b.box("white", (x - 0.16, y0 - 0.15, z + 0.12), (x + 0.16, y0, z + 0.3), 0.02)
        for x, w in ((-0.5, 0.62), (0.5, 0.62), (-1.31, 0.3), (1.31, 0.3)):
            b.box("bronze", (x - w / 2, y0 - 0.035, z + 0.34), (x + w / 2, y0, z + 1.44), 0.01)
            for lo in (0.42, 0.95):
                b.box("steel", (x - w / 2 + 0.1, y0 - 0.05, z + lo), (x + w / 2 - 0.1, y0, z + lo + 0.42))
                if w > 0.5:
                    b.box("navy", (x - 0.11, y0 - 0.06, z + lo + 0.06), (x + 0.11, y0, z + lo + 0.36))
    cornice(b, -x1, x1, y0, y1, height)
    deck = height + 0.2
    b.box("sand_roof", (-x1, y0, height), (x1, y1, deck))
    roof_marks(b, 0, 1.45, y0 + 0.35, y1 - 0.35, deck)
    parapet(b, "steel", -x1 - 0.1, x1 + 0.1, y0 - 0.1, y1 + 0.1, height + 0.1, height + 0.42, 0.26, 0.03)
    parapet(b, "blue", -x1 - 0.13, x1 + 0.13, y0 - 0.13, y1 + 0.13, height + 0.4, height + 0.54, 0.2, 0.03)
    crest(b, y0 - 0.16, height + 0.42)
    b.export("devon", *OUT)


def roof_marks(b, cx, half, y0, y1, z):
    rows = round((y1 - y0) / 0.42)
    quads = []
    for row in range(rows):
        y = y0 + (row + 0.5) * (y1 - y0) / rows
        for i in range(4):
            x = cx - half + (i + (0.3 if row % 2 else 0.7)) * half / 2
            quads.append(
                [
                    (x - 0.14, y - 0.06, z + 0.006),
                    (x + 0.14, y - 0.06, z + 0.006),
                    (x + 0.14, y + 0.06, z + 0.006),
                    (x - 0.14, y + 0.06, z + 0.006),
                ]
            )
    b.quads("sand_line", quads)


def crest(b, y, z):
    """The winged crest over the entrance."""
    for s in (-1, 1):
        wing = [
            (0.05, -0.2),
            (0.34, -0.06),
            (0.47, 0.18),
            (0.4, 0.4),
            (0.24, 0.42),
            (0.3, 0.22),
            (0.16, 0.12),
            (0.05, 0.16),
        ]
        if s < 0:
            wing = [(-u, v) for u, v in reversed(wing)]
        b.shape("sand_trim", wing, 0, y - 0.03, z, 0.16, 0.015)
    b.shape("steel", [(0, -0.36), (0.2, -0.1), (0.16, 0.14), (-0.16, 0.14), (-0.2, -0.1)], 0, y - 0.08, z, 0.2, 0.02)
    b.parts.append(kit.sphere("jewel", 0.13, (0, y - 0.09, z + 0.03), b.mat("white"), 14, 8))


def fountain():
    """The octagonal fountain (0x338-0x34a). Its origin is the middle of its 3x3 tiles."""
    b = Builder()
    water = kit.material("water", base="#7fbcc0", rough=0.15)
    foam = kit.material("foam", base="#f2fbff", rough=0.4)

    def ring(colour, r_out, r_in, z0, z1, bevel):
        profile = [(r_in, z0), (r_out, z0), (r_out, z1), (r_in, z1), (r_in, z0)]
        ob = kit.lathe("ring", profile, mat=b.mat(colour), segments=8)
        # a flat side to the south, as on the sprite
        ob.rotation_euler.z = math.pi / 8
        kit.add_bevel(ob, bevel, 2)
        b.parts.append(ob)

    ring("slate_base", 1.46, 1.1, 0, 0.12, 0.02)
    ring("slate_wall", 1.4, 1.12, 0.1, 0.46, 0.02)
    ring("slate_roof", 1.48, 1.08, 0.44, 0.6, 0.04)
    pool = kit.lathe("pool", [(0, 0.1), (1.14, 0.1), (1.14, 0.42), (0, 0.42)], mat=water, segments=8)
    pool.rotation_euler.z = math.pi / 8
    b.parts.append(pool)
    bowl = [
        (0, 0.1),
        (0.24, 0.1),
        (0.2, 0.5),
        (0.3, 0.62),
        (0.52, 0.74),
        (0.55, 0.84),
        (0.47, 0.86),
        (0.4, 0.8),
        (0, 0.78),
    ]
    b.parts.append(kit.lathe("bowl", bowl, mat=b.mat("slate_trim"), segments=20))
    kit.smooth(b.parts[-1], 40)
    b.parts.append(kit.cylinder("bowl water", 0.45, 0.03, (0, 0, 0.82), water, 20))
    jet = [(0, 0.8), (0.19, 0.82), (0.1, 0.92), (0.06, 1.12), (0.09, 1.26), (0.07, 1.36), (0, 1.42)]
    b.parts.append(kit.lathe("jet", jet, mat=foam, segments=12))
    kit.smooth(b.parts[-1], 60)
    # where the bowl's overflow meets the pool
    b.parts.append(
        kit.lathe("foam", [(0.5, 0.415), (0.62, 0.415), (0.6, 0.44), (0.52, 0.44), (0.5, 0.415)], mat=foam, segments=24)
    )
    for i in range(8):
        a = (i + 0.5) * math.pi / 4
        x, y = 0.56 * math.cos(a), 0.56 * math.sin(a)
        b.parts.append(
            kit.tube(
                "fall",
                [(x * 0.95, y * 0.95, 0.85), (x * 1.02, y * 1.02, 0.72), (x * 1.03, y * 1.03, 0.42)],
                0.022,
                foam,
                6,
            )
        )
    b.export("rustboro_fountain", *OUT)


OUT = kit.cli(kit.OVERWORLD_OUT)
MODELS = {name: (lambda n=name: build_block(n)) for name in BLOCKS} | {"devon": devon, "rustboro_fountain": fountain}


def build_block(name):
    b = Builder()
    block(b, *BLOCKS[name])
    b.export(name, *OUT)


# all of them unless --variant names one: CI's export check runs the script with no options
for build in [kit.variant(MODELS)[1]] if "--variant" in sys.argv else MODELS.values():
    build()
