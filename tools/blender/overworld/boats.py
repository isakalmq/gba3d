"""Slateport's boats: the small sailing boats at its quays, and the rowing boat on trestles by the
shipyard.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/boats.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes both to godot/assets/overworld, or only --variant's:

  sailboat  `one`, 0x338-0x34a, three tiles by three, and `pair`, two side by side, 0x346-0x380
  rowboat   0x220-0x22a, three tiles by two

Read off the Slateport tileset, whose sun stands in the north west. Both lie with the bow to the west.
A hull is pale along the edge that catches the light and darker below, one colour throughout. The
sailing boat has a striped teal and cream jib before the mast (the stripe has no shadow: it is the
cloth's colour) and a plain cream mainsail behind it, a planked foredeck, a low cabin and an open
well at the stern. The rowing boat is hollow, with a gap for the oars in either side, a bench at the
stern, and stands clear of the ground on four legs.

Units are tiles. The origin of the sailing boat is the middle of its hull at the water's surface,
that of the rowing boat the ground under its middle.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "hull": "#eae6cc",
    "strake": "#5c6080",
    "deck": kit.wood("#d3cba2"),
    "seam": "#a29c7c",
    "well": "#a3987a",
    "teal": "#86d2c2",
    "cream": "#f1eed8",
    "mast": kit.wood("#d6cfa8"),
    "wood": kit.wood("#c4bc92"),
    "inner": "#8f8874",
}
BOW, STERN = -1.38, 1.32
STATIONS = 13


def half_beam(u, beam):
    """Half the hull's width at `u`, 0 at the bow and 1 at the stern: round at the bow, square aft."""
    return beam * min(1.0, math.sin(min(u / 0.55, 1.0) * math.pi / 2) ** 0.62) * (1 - 0.16 * max(0.0, u - 0.6) / 0.4)


def hull(p, beam, sheer, keel, wall=0.07, floor=None, gaps=()):
    """A hull lofted from bow to stern, open on top with walls `wall` thick down to `floor`."""
    rings = []
    for i in range(STATIONS):
        u = 0.02 + 0.98 * (i / (STATIONS - 1)) ** 1.35
        x = BOW + (STERN - BOW) * u
        b = half_beam(u, beam)
        top = sheer + 0.12 * (1 - u) ** 2
        inner = max(b - wall, 0.012)
        low = keel + (top - keel) * 0.55 * max(0.0, 1 - u / 0.3) ** 2
        deep = floor if floor is not None else top - 0.06
        deep = max(deep, low + 0.05)
        side = [
            (b * 0.42, low),
            (b * 0.80, low + (top - low) * 0.32),
            (b * 0.96, low + (top - low) * 0.68),
            (b, top - 0.02),
            (b, top),
            (inner, top),
            (inner * 0.94, deep + (top - deep) * 0.4),
            (inner * 0.7, deep),
        ]
        rings.append([(x, -y, z) for y, z in side] + [(x, y, z) for y, z in reversed(side)])
    n = len(rings[0])
    verts = [v for ring in rings for v in ring]
    faces = [
        (i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
        for i in range(STATIONS - 1)
        for j in range(n)
    ]
    # the ends: each ring is a U, closed across its thickness, and a board across the stern
    k = n // 2
    for i, turn in ((0, 1), (STATIONS - 1, -1)):
        for j in range(3):
            a = [i * n + v for v in (j, j + 1, 6 - j, 7 - j)]
            c = [i * n + n - 1 - v for v in (j, j + 1, 6 - j, 7 - j)]
            faces += [tuple(a[::turn]), tuple(c[::-turn])]
        faces.append(tuple([i * n + v for v in (0, 7, k, n - 1)][::turn]))
    ob = kit.from_pydata("hull", verts, faces, p.mat("hull"))
    kit._fix_normals(ob)
    p.add(ob, 50)
    b = half_beam(1, beam)
    outline = [
        (-b * 0.9, sheer),
        (-b * 0.8, keel + 0.12),
        (-b * 0.42, keel),
        (b * 0.42, keel),
        (b * 0.8, keel + 0.12),
        (b * 0.9, sheer),
    ]
    ob = p.side("hull", outline, STERN - 0.09, STERN + 0.012, 0.012)
    for x0, x1 in gaps:
        for s in (-1, 1):
            hole = kit.box_minmax(
                "gap",
                (x0, min(s * beam * 0.7, s * beam * 1.2), sheer - 0.1),
                (x1, max(s * beam * 0.7, s * beam * 1.2), sheer + 0.3),
                p.mat("hull"),
            )
            kit.carve(p.made[-2], hole)


def strakes(p, beam, z, r):
    """A dark line along the hull's sides, a rubbing strip that stands out."""
    for s in (-1, 1):
        points = []
        for i in range(12):
            u = 0.03 + 0.97 * i / 11
            points.append((BOW + (STERN - BOW) * u, s * (half_beam(u, beam) * 0.985 + 0.004), z + 0.1 * (1 - u) ** 2))
        p.add(kit.tube("strake", points, r, p.mat("strake"), 6))


def sail(p, corners, colours, belly, thick=0.018):
    """A sail between three corners (head, tack, clew), bulging to the north: cloth in level bands of
    `colours`, from the head down as (share of the height, colour)."""
    head, tack, clew = corners
    rows, columns = 9, 6

    def at(v, u, off):
        a = [h + (t - h) * v for h, t in zip(head, tack)]
        b = [h + (c - h) * v for h, c in zip(head, clew)]
        q = [m + (k - m) * u for m, k in zip(a, b)]
        q[1] += belly * math.sin(math.pi * u) * math.sin(math.pi * (0.15 + 0.7 * v)) + off
        return tuple(q)

    cuts = sorted({*[i / rows for i in range(rows + 1)], *[c for c, _ in colours]})
    start = 0.0
    for end, colour in colours:
        vs = [v for v in cuts if start <= v <= end]
        vs = [max(v, 0.012) for v in vs]
        w = columns + 1
        verts = [at(v, i / columns, off) for off in (-thick / 2, thick / 2) for v in vs for i in range(w)]
        n = len(vs) * w
        faces = []
        for r in range(len(vs) - 1):
            for i in range(columns):
                a, b, c, d = r * w + i, r * w + i + 1, (r + 1) * w + i + 1, (r + 1) * w + i
                faces += [(a, b, c, d), (n + d, n + c, n + b, n + a)]
        border = [r * w for r in range(len(vs))] + [(len(vs) - 1) * w + i for i in range(1, w)]
        border += [r * w + columns for r in range(len(vs) - 2, -1, -1)] + [i for i in range(columns - 1, 0, -1)]
        faces += [(a, b, n + b, n + a) for a, b in zip(border, border[1:] + border[:1])]
        ob = kit.from_pydata("sail", verts, faces, p.mat(colour))
        kit._fix_normals(ob)
        p.add(ob, 50)
        start = end


def sailboat(p):
    beam, sheer = 0.52, 0.34
    hull(p, beam, sheer, -0.14, floor=0.12)
    strakes(p, beam, 0.2, 0.02)
    # the foredeck, in planks along the boat, up to the mast, and side decks round the well
    deck = []
    for i in range(9):
        u = 0.05 + 0.5 * i / 8
        deck.append((BOW + (STERN - BOW) * u, half_beam(u, beam) - 0.05))
    outline = [(x, -b) for x, b in deck] + [(x, b) for x, b in reversed(deck)]
    p.plan("deck", outline, 0.2, sheer - 0.02)
    for j in range(-2, 3):
        y = 0.16 * j
        xs = [x for x, b in deck if b > abs(y) + 0.03]
        if len(xs) > 1:
            a, b = min(xs), max(xs)
            p.plate(
                "seam",
                [
                    (a, y - 0.012, sheer - 0.02),
                    (b, y - 0.012, sheer - 0.02),
                    (b, y + 0.012, sheer - 0.02),
                    (a, y + 0.012, sheer - 0.02),
                ],
                0.004,
                0,
            )
    # the cabin: a low pale house with a pointed after end, and a well behind it with a bench
    house = [(-0.5, -0.27), (-0.02, -0.27), (0.2, 0.0), (-0.02, 0.27), (-0.5, 0.27)]
    p.plan("cream", house, sheer - 0.04, sheer + 0.13, 0.03)
    p.box("well", (0.05, -0.4, 0.1), (STERN - 0.08, 0.4, 0.14))
    p.box("deck", (STERN - 0.36, -0.42, 0.12), (STERN - 0.07, 0.42, 0.28), 0.015)
    p.box("wood", (0.55, -0.42, 0.22), (0.67, 0.42, 0.27), 0.01)
    # mast, boom and sails
    mast = 0.2
    p.lathe("mast", [(0, 0.15), (0.05, 0.15), (0.034, 2.3), (0, 2.32)], (mast, 0, 0), 10)
    p.add(kit.tube("boom", [(mast, 0, 0.72), (1.1, 0.1, 0.70)], 0.024, p.mat("mast"), 8))
    jib = ((mast - 0.07, 0, 2.2), (-1.12, 0, 0.56), (mast - 0.12, 0.05, 0.68))
    sail(p, jib, ((0.42, "teal"), (0.66, "cream"), (1.0, "teal")), 0.16)
    main = ((mast + 0.07, 0, 2.18), (mast + 0.07, 0, 0.78), (1.06, 0.1, 0.76))
    sail(p, main, ((1.0, "cream"),), 0.12)


def rowboat(p):
    beam, foot = 0.62, 0.3
    hull(p, beam, 0.4, 0.0, wall=0.08, floor=0.09, gaps=((-0.22, 0.12),))
    strakes(p, beam, 0.24, 0.022)
    p.box("inner", (-0.75, -0.36, 0.06), (STERN - 0.08, 0.36, 0.1))
    p.box("wood", (0.72, -0.55, 0.27), (0.88, 0.55, 0.33), 0.012)
    p.box("wood", (-0.5, -0.5, 0.2), (-0.36, 0.5, 0.25), 0.012)
    for ob in p.made:
        ob.location.z += foot
    for x in (-0.82, 0.78):
        for s in (-1, 1):
            p.box("wood", (x - 0.055, s * 0.6 - 0.05, 0), (x + 0.055, s * 0.6 + 0.05, foot + 0.24), 0.012)
        p.box("wood", (x - 0.045, -0.6, foot - 0.1), (x + 0.045, 0.6, foot + 0.02), 0.012)


BOATS = {"sailboat": sailboat, "rowboat": rowboat}


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(BOATS)[0]] if "--variant" in sys.argv else list(BOATS):
        kit.reset()
        p = kit.Parts(kit.Palette("boats", COLOURS, rough=0.7))
        BOATS[name](p)
        models = [kit.join(p.take(), "one" if name == "sailboat" else name)]
        kit.apply_transforms(models[0])
        if name == "sailboat":  # and a second one at its far side
            BOATS[name](p)
            far = p.take()
            for ob in far:
                ob.location.y += 1.08
            BOATS[name](p)
            models.append(kit.join(far + p.take(), "pair"))
            kit.apply_transforms(models[1])
        kit.export(models, name, out, blend)
