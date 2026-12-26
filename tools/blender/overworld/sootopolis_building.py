"""Sootopolis City's houses and towers: pale limestone, slate roofs, on the crater's terraces.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/sootopolis_building.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all six to godot/assets/overworld, or only --variant's: `sootopolis_house` and
`sootopolis_tower`, each with a door, and each again as `_shutters` (a pointed window with shutters)
and `_diamond` (a small window standing on its point).

Read off the Sootopolis tileset (0x201-0x25a, 16 px a tile), whose sun stands in the north west:

- The house's flat roof carries a low slab with eight square blocks on it. All have a pale upper and
  left edge and a dark lower and right one, so they stand up. Its front has a pilaster at each corner,
  and the door a stepped stone surround.
- The tower is eight-sided. Its walls are one colour, white on the left and dark on the right for the
  sun. They end in a parapet, and inside that stand the roof's three tiers, each with a shadow under its
  edge: a skirt, a second one and a spire. The door stands between two slate pillars.
- The small hood over the doors has a shadow, so it stands out. The dashes beside the pointed window
  have none: they are painted on. The four squares round the diamond are dark above and pale below: they
  are sunk into the wall.
- Made up: the sides and backs, plain walls. The tower is a little lower than drawn.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "wall": "#dedeb4",
    "cream": "#eeeed5",
    "shade": "#b4b494",
    "white": "#fbfbf4",
    "slate": "#747d75",
    "plank": kit.wood("#7b857c"),
    "rail": kit.wood("#99a39a"),
    "cap": "#99a39a",
    "gap": "#454d47",
    "navy": "#414a6a",
    "hood": "#83838b",
}
FRONT, BACK = -1.35, 0.95  # the walls' faces
SET = 0.1  # how far doors and windows stand back
PAINT = 0.01
DOOR = (0.86, 1.72)
INSIDE = 1.0  # how far the dark behind the door goes in
HOUSE = (1.42, 2.8)  # half its width, and its height
TOWER = (1.44, 2.5, 0.44)  # half its width, its walls' height, and how much is cut off its corners
PARAPET = 0.16
# The roof's tiers, as (share of the parapet's inside, height) at their foot and top
TIERS = [((1.0, 2.5), (0.66, 3.16)), ((0.75, 3.1), (0.42, 3.78)), ((0.5, 3.7), (0.0, 5.15))]
EAVE = 0.07  # the tiers' thickness at the edge


def build(name, out, blend):
    kit.reset()
    palette = kit.Palette("sootopolis", COLOURS, rough=0.75)
    p = kit.Parts(
        palette,
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
        glass=kit.glass("#8c8c9a"),
        glass_dark=kit.glass("#414a6a"),
    )
    _, kind, *opening = name.split("_")
    opening = opening[0] if opening else "door"
    if kind == "house":
        house(p, opening)
    else:
        tower(p, opening)
    parts = []
    if opening == "door":
        parts = [door(p)]
    elif opening == "shutters":
        shutters(p)
    else:
        diamond(p)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model, *parts], name, out, blend)


# -- the house ------------------------------------------------------------------------------
def house(p, opening):
    half, top = HOUSE
    p.shell = p.box("wall", (-half + 0.03, FRONT, 0), (half - 0.03, BACK, top - 0.1))
    for x in (-half, half - 0.24):
        for y0, y1 in ((FRONT - 0.045, FRONT + 0.2), (BACK - 0.2, BACK + 0.045)):
            p.box("wall", (x, y0, 0), (x + 0.24, y1, top - 0.1), 0.015)
    p.box(
        "shade",
        (-half + 0.23, FRONT - 0.03, 0),
        (-0.84 if opening == "door" else half - 0.23, FRONT + 0.1, 0.09),
        0.012,
    )
    if opening == "door":
        p.box("shade", (0.84, FRONT - 0.03, 0), (half - 0.23, FRONT + 0.1, 0.09), 0.012)
        surround(p)
    # the flat roof: a slab, a lower one on it and eight blocks
    y0, y1 = FRONT - 0.07, BACK + 0.07
    p.box("cream", (-half - 0.025, y0, top - 0.13), (half + 0.025, y1, top), 0.03)
    mid = (y0 + y1) / 2
    p.box("cream", (-1.17, mid - 0.76, top - 0.02), (1.17, mid + 0.76, top + 0.09), 0.035)
    for i in range(4):
        for j in (-1, 1):
            x, y = (i - 1.5) * 0.5, mid + j * 0.29
            p.box("cream", (x - 0.195, y - 0.225, top + 0.07), (x + 0.195, y + 0.225, top + 0.19), 0.03)


def surround(p):
    """The stepped stone front round the door, with the doorway through it and the wall."""
    outline = [(-0.84, 0), (0.84, 0), (0.84, 2.0), (0.54, 2.0), (0.54, 2.4), (-0.54, 2.4), (-0.54, 2.0), (-0.84, 2.0)]
    y = FRONT - 0.12
    front = p.front("wall", outline, (0, y, 0), 0.2, 0.02)
    ledges = [((-0.54, 0.54), 2.4), ((-0.84, -0.54), 2.0), ((0.54, 0.84), 2.0)]
    for (x0, x1), z in ledges:
        p.box("white", (x0 - 0.02, y - 0.025, z - 0.015), (x1 + 0.02, FRONT + 0.05, z + 0.045), 0.012)
    doorway(p, [p.shell, front], y)
    hood(p, y, 1.98)


# -- the tower ------------------------------------------------------------------------------
def octagon(share=1.0, grow=0.0):
    """The tower's outline from above, grown sideways by `grow` or drawn in to `share` of it."""
    half, _, cut = TOWER
    mid, deep = (FRONT + BACK) / 2, (BACK - FRONT) / 2
    w, d, c = half + grow, deep + grow, cut + grow * (2 - math.sqrt(2))
    corners = [(w - c, -d), (w, -d + c), (w, d - c), (w - c, d), (-w + c, d), (-w, d - c), (-w, -d + c), (-w + c, -d)]
    return [(x * share, mid + y * share) for x, y in corners]


def tower(p, opening):
    _, top, _ = TOWER
    p.shell = p.plan("wall", octagon(), 0, top - 0.1)
    foot = p.plan("shade", octagon(grow=0.03), 0, 0.09, 0.012)
    rim = p.plan("cream", octagon(grow=0.035), top - 0.14, top + 0.12, 0.03)
    kit.carve(rim, kit.extrude("hole", octagon(grow=-PARAPET), 0.5, "XY", (0, 0, top - 0.02), p.mat("shade")))
    for i, tier in enumerate(TIERS):
        roof(p, tier, last=i == len(TIERS) - 1)
    if opening == "door":
        doorway(p, [p.shell, foot], FRONT)
        for s in (-1, 1):
            x0, x1 = sorted((s * 0.58, s * 0.97))
            p.box("slate", (x0, FRONT - 0.13, 0), (x1, FRONT + 0.05, 2.22), 0.03)
            p.box("cap", (x0 - 0.025, FRONT - 0.155, 2.2), (x1 + 0.025, FRONT + 0.05, 2.3), 0.02)
        hood(p, FRONT, 1.98)


def roof(p, tier, last):
    """One tier of slate: eight flat faces from a thick lower edge up to the next tier, or to a point."""
    (share, z0), (up, z1) = tier
    inner = octagon(grow=-PARAPET - 0.01)
    mid = (FRONT + BACK) / 2

    def ring(s, z):
        return [(x * s, mid + (y - mid) * s, z) for x, y in inner]

    rings = [ring(share * 0.9, z0 - 0.02), ring(share, z0), ring(share, z0 + EAVE)]
    if not last:
        rings.append(ring(up, z1))
    verts = [v for r in rings for v in r]
    n, faces = 8, []
    for k in range(len(rings) - 1):
        faces += [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for i in range(n)]
    faces.append(tuple(range(n))[::-1])
    k = (len(rings) - 1) * n
    if last:
        verts.append((0, mid, z1))
        faces += [(k + i, k + (i + 1) % n, len(verts) - 1) for i in range(n)]
    else:
        faces.append(tuple(range(k, k + n)))
    p.add(kit.from_pydata("tier", verts, faces, p.mat("slate")))
    # the edge, dark as its line in the drawing
    band = [ring(share + 0.006, z0 - 0.02), ring(share + 0.006, z0 + EAVE * 0.75)]
    faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    p.add(kit.from_pydata("edge", band[0] + band[1], faces, p.mat("gap")))


# -- doors and windows ----------------------------------------------------------------------
def doorway(p, solids, face):
    """The hole for the door through `solids`, whose front is at y = `face`, and its frame."""
    w, top = DOOR[0] / 2, DOOR[1]
    for ob in solids:
        kit.cut(ob, (-w, face - 0.5, -0.2), (w, FRONT + INSIDE, top), p.mat("inside"))
    y = face + 0.03
    for s in (-1, 1):
        x0, x1 = sorted((s * w, s * (w - 0.05)))
        p.box("navy", (x0, y, 0), (x1, face + SET + 0.08, top))
    p.box("navy", (-w, y, top - 0.05), (w, face + SET + 0.08, top))
    p.box("shade", (-w, face - 0.02, 0), (w, FRONT + INSIDE, 0.03))
    p.door_face = face


def hood(p, face, z):
    """The little half-round hood over the door, on its dark ledge."""
    p.box("navy", (-0.19, face - 0.12, z - 0.05), (0.19, face + 0.05, z + 0.015), 0.012)
    arch = [(0.14 * math.cos(math.pi * k / 8), 0.14 * math.sin(math.pi * k / 8)) for k in range(9)]
    p.front("hood", arch, (0, face - 0.09, z + 0.01), 0.14, 0.015)


def door(p):
    """The plank door under two small panes, hinged on the right as in the game's own frames."""
    w, top = DOOR[0] / 2 - 0.055, DOOR[1] - 0.055
    fixed = p.take()
    y, foot = p.door_face + SET, 0.035
    p.box("gap", (-w, y + 0.03, foot), (w, y + 0.08, top))
    for z0, z1 in ((top - 0.09, top), (top - 0.42, top - 0.34)):
        p.box("rail", (-w, y - 0.012, z0), (w, y + 0.05, z1), 0.01)
    for x0, x1 in ((-w, -w + 0.07), (-0.04, 0.04), (w - 0.07, w)):
        p.box("rail", (x0, y - 0.008, top - 0.36), (x1, y + 0.05, top - 0.07), 0.01)
    p.box("glass_dark", (-w + 0.05, y + 0.02, top - 0.36), (w - 0.05, y + 0.06, top - 0.07))
    wide = 2 * w / 6
    for i in range(6):
        p.box("plank", (-w + i * wide + 0.008, y, foot), (-w + (i + 1) * wide - 0.008, y + 0.05, top - 0.41), 0.01)
    p.box("navy", (-w + 0.02, y - 0.02, 0.74), (-w + 0.17, y + 0.02, 0.96), 0.01)
    p.box("cream", (-w + 0.05, y - 0.05, 0.79), (-w + 0.14, y, 0.91), 0.015)
    leaf = kit.door_leaf(p.take(), "swing_right", (w, y, 0))
    p.made = fixed
    return leaf


def shutters(p):
    """Two louvred shutters in a pointed opening, over a white sill."""
    w, z0, side, peak = 0.41, 0.72, 0.72, 1.32  # half its width, its sill, where its sides end, its height
    arch = [(-w, 0), (w, 0), (w, side), (0, peak), (-w, side)]
    p.recess([p.shell], "navy", arch, (0, FRONT, z0), SET + 0.05)
    y = FRONT + SET
    for s in (-1, 1):
        a, b = 0.035, w - 0.045
        slope = (peak - side) / w

        def top(x):
            return side + (w - x) * slope - 0.07

        leaf = [(a, 0.03), (b, 0.03), (b, top(b)), (a, top(a))]
        p.front("rail", [(s * x, z) for x, z in leaf][::s], (0, y, z0), 0.06, 0.012)
        for i in range(5):
            z = 0.14 + i * 0.15
            x1 = min(b - 0.05, w - max(0, z + 0.17 - side) / slope)
            x = sorted((s * (a + 0.09), s * x1))
            p.box("gap", (x[0], y - 0.012, z0 + z), (x[1], y + 0.02, z0 + z + 0.07))
        p.box("white", (min(s * 0.055, s * 0.1), y - 0.035, z0 + 0.42), (max(s * 0.055, s * 0.1), y, z0 + 0.58), 0.01)
    p.box("white", (-w - 0.05, FRONT - 0.06, z0 - 0.06), (w + 0.05, y + 0.05, z0 + 0.01), 0.015)
    marks = []
    for s in (-1, 1):
        for i, (x0, x1) in enumerate(((0.12, 0.42), (0.24, 0.42), (0.36, 0.42))):
            x = sorted((s * x0, s * x1))
            z = z0 + peak + 0.05 - i * 0.17
            at = FRONT - PAINT
            marks.append([(x[0], at, z), (x[1], at, z), (x[1], at, z + 0.06), (x[0], at, z + 0.06)])
    p.paint("slate", marks)


def diamond(p):
    """The small window on its point: two panes and a bar, and four squares sunk round it."""
    w, h, z = 0.36, 0.52, 1.42

    def shape(k):
        return [(0, -h * k), (w * k, 0), (0, h * k), (-w * k, 0)]

    p.recess([p.shell], "navy", shape(1), (0, FRONT, z), SET + 0.05)
    p.front("glass", shape(0.84), (0, FRONT + SET, z), 0.06)
    p.box("gap", (-0.035, FRONT + SET - 0.03, z - 0.44), (0.035, FRONT + SET + 0.03, z + 0.44), 0.01)
    for s in (-1, 1):
        x = sorted((s * 0.12, s * 0.17))
        p.box("cap", (x[0], FRONT + SET - 0.02, z - 0.03), (x[1], FRONT + SET + 0.03, z + 0.04), 0.008)
        # the lower edge of the opening is a white sill
        sill = [(0, -h - 0.075), (s * (w + 0.045), -0.01), (s * w, 0.02), (0, -h + 0.02)]
        p.front("white", sill[::s], (0, FRONT - 0.035, z), 0.12, 0.01)
        for up in (-1, 1):
            square = [(-0.06, -0.07), (0.06, -0.07), (0.06, 0.07), (-0.06, 0.07)]
            p.recess([p.shell], "shade", square, (s * 0.34, FRONT, z + up * 0.56), 0.06)


VARIANTS = [f"sootopolis_{kind}{opening}" for kind in ("house", "tower") for opening in ("", "_shutters", "_diamond")]

if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(VARIANTS)[0]] if "--variant" in sys.argv else VARIANTS:
        build(name, out, blend)
