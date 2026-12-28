"""The Abandoned Ship on Route 108, an old liner lying in the shallows with its bow to the west, and the
ramp at its side where the player goes aboard.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/abandoned_ship.py \\
        [-- OUTDIR] [--blend FILE]

Two meshes: `ship`, 0x358-0x365, six tiles by two with its roofs drawn on the row behind (0x351-0x354), and
`ramp`, 0x36a, whose sides are drawn on the tiles beside it.

Read off the Slateport tileset, whose sun stands in the north west. The hull is one dull colour with a green
band at the water, and a solid bulwark with a pale cap stands round the low decks at the bow and the stern.
Between them the sides carry on up as the walls of a flat-roofed cabin, with a lower roof of ribbed sheet
behind it. The cabin roof is boarded, sunk inside a pale rim, and broken in two places. The olive marks down
the sides have no shadow: they are dirt, painted on.

Units are tiles. The ship's origin is the water's surface amidships, on the line between its two rows of
tiles, that of the ramp the middle of its tile's far edge.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "hull": "#a89f86",
    "green": "#6aa888",
    "pale": "#eae8d2",
    "dim": "#c2bf9f",
    "olive": "#84845a",
    "board": kit.wood("#ab9f84"),
    "dark": kit.DOOR_INSIDE,
    "slat": "#dedcea",
    "bed": "#63637b",
    "navy": "#424a6b",
}
BOW, STERN, HALF = -2.72, 2.70, 0.77  # the ends at the bulwark, and half the beam
BAND, DECK, RIM = 0.28, 0.53, 0.66  # the top of the green band, the low decks, the bulwark's cap
WALL = 0.13
CABIN, SHEET, AFT = -1.34, 1.02, 1.82  # where the cabin, the ribbed roof and the after deck begin
ROOF, LOW_ROOF = 1.26, 1.13
FACE = -HALF - 0.003  # the cabin's south wall


def outline(bow, stern, half, long=0.95):
    """The hull seen from above, counter-clockwise from the stern's north side: a blunt, round bow."""
    r, ends = 0.10, []
    for a in (0, 30, 60, 90):  # the round corner at the stern
        a = math.radians(a)
        ends.append((stern - r + r * math.cos(a), half - r + r * math.sin(a)))
    side = []
    for i in range(1, 13):
        a = math.pi / 2 * i / 12
        side.append((bow + long * (1 - math.sin(a)) ** 1.15, half * math.cos(a) ** 0.62 if i < 12 else 0.0))
    north = [*ends, (bow + long, half), *side]
    return north + [(x, -y) for x, y in reversed(north[:-1])]


def hull(p):
    """One solid: the sides up to the bulwark, over its top and down to the decks."""
    rings = []
    for z in (-0.3, 0.0, BAND, BAND + 0.001, 0.45, RIM):
        up = max(z, 0) / RIM
        bow = BOW + 0.62 * (1 - up) ** 0.9
        rings.append([(x, y, z) for x, y in outline(bow, STERN - 0.04 * (1 - up), HALF - 0.03 * (1 - up) ** 2)])
    inside = outline(BOW + WALL, STERN - WALL, HALF - WALL, 0.88)
    rings += [[(x, y, z) for x, y in inside] for z in (RIM, DECK)]
    ob = p.loft("hull", rings, 40)
    p.repaint(ob, "green", lambda c, n: c.z < BAND)
    p.repaint(ob, "olive", lambda c, n: n.z > 0.9 and c.z < DECK + 0.01)


def rail(p, x0, x1, out=0.025):
    """The bulwark's pale cap between x0 and x1, round the end of the ship if it lies between them."""
    outer = outline(BOW - out, STERN + out, HALF + out)
    inner = outline(BOW + WALL + 0.02, STERN - WALL - 0.02, HALF - WALL - 0.01, 0.88)
    n = len(outer)

    def cut_at(points, x):
        """The outline's crossings of `x`, north and south, as places along it."""
        at = []
        for i in range(n):
            (xa, ya), (xb, yb) = points[i], points[(i + 1) % n]
            if (xa - x) * (xb - x) < 0:
                at.append((i, (x, ya + (yb - ya) * (x - xa) / (xb - xa))))
        return at

    def strip(points):
        """The outline's points between x0 and x1, in runs, with their ends on the cuts."""
        runs, now = [], None
        ends = {i: q for x in (x0, x1) for i, q in cut_at(points, x)}
        for k in range(2 * n):
            i = k % n
            if now is not None and x0 < points[i][0] < x1:
                now.append(points[i])
            if i in ends:
                if now is None:
                    now = [ends[i]] if x0 < points[(i + 1) % n][0] < x1 or (i + 1) % n in ends else None
                else:
                    runs.append([*now, ends[i]])
                    now = None
                    if len(runs) == len(ends) // 2:
                        break
        return runs

    for a, b in zip(strip(outer), strip(inner)):
        sections = [(q, w) for q, w in zip(resample(a, 28), resample(b, 28))]
        verts, faces = [], []
        for (ox, oy), (ix, iy) in sections:
            verts += [(ox, oy, RIM - 0.03), (ox, oy, RIM + 0.035), (ix, iy, RIM + 0.035), (ix, iy, RIM - 0.03)]
        for s in range(len(sections) - 1):
            for j in range(4):
                k = (j + 1) % 4
                faces.append((4 * s + j, 4 * s + k, 4 * s + 4 + k, 4 * s + 4 + j))
        last = 4 * (len(sections) - 1)
        faces += [(3, 2, 1, 0), (last, last + 1, last + 2, last + 3)]
        ob = kit.from_pydata("rail", verts, faces, p.mat("pale"))
        kit._fix_normals(ob)
        kit.add_bevel(ob, 0.014, 2, 50)
        p.add(ob)


def resample(points, count):
    """As many points along the line, evenly spread."""
    long = [0.0]
    for a, b in zip(points, points[1:]):
        long.append(long[-1] + math.dist(a, b))
    made, k = [], 0
    for i in range(count):
        at = long[-1] * i / (count - 1)
        while k < len(points) - 2 and long[k + 1] < at:
            k += 1
        t = (at - long[k]) / max(long[k + 1] - long[k], 1e-9)
        made.append(tuple(a + (b - a) * t for a, b in zip(points[k], points[k + 1])))
    return made


def boards(p, x0, x1, half, z, holes=(), count=9):
    """Boards along the ship on a dark floor at `z`. A hole breaks each board it reaches at its own place."""
    wide = 2 * half / count
    for i in range(count):
        y = -half + wide * (i + 0.5)
        runs = [(x0, x1)]
        for hole in holes:
            gap = hole(y, i)
            if gap:
                runs = [r for a, b in runs for r in ((a, min(b, gap[0])), (max(a, gap[1]), b)) if r[1] - r[0] > 0.02]
        for a, b in runs:
            p.box("board", (a, y - wide * 0.36, z - 0.02), (b, y + wide * 0.36, z + 0.018), 0.006)


def cabin(p):
    half = HALF + 0.003
    rings = []
    for z, lean in ((BAND + 0.015, 0.0), (ROOF, 0.09)):
        rings.append([(AFT, -half, z), (AFT, half, z), (CABIN - 0.06 + lean, half, z), (CABIN - 0.06 + lean, -half, z)])
    # the part under the ribbed roof is lower
    body = p.loft("hull", rings)
    kit.carve(body, kit.box_minmax("over", (SHEET, -1, LOW_ROOF - 0.04), (AFT + 0.1, 1, 2), p.mat("hull")))
    windows(p, body)
    # the roof: a pale rim standing round the sunken boards, wider over the bridge, with a groove in it
    lo, hi, r = CABIN + 0.02, SHEET, half + 0.025
    floor, top = ROOF - 0.05, ROOF + 0.045
    left, right, front = lo + 0.25, hi - 0.08, half - 0.075
    for a, b in (
        ((lo, -r, ROOF - 0.03), (hi, -front, top)),
        ((lo, front, ROOF - 0.03), (hi, r, top)),
        ((lo, -front, ROOF - 0.03), (lo + 0.09, front, top)),
        ((lo + 0.12, -front, ROOF - 0.03), (left, front, top)),
        ((right, -front, ROOF - 0.03), (hi, front, top)),
    ):
        p.box("pale", a, b, 0.014)
    p.box("dim", (lo + 0.05, -front, ROOF - 0.03), (left, front, top - 0.02))
    kit.carve(
        body,
        kit.box_minmax("sunk", (left - 0.02, -front - 0.02, floor), (right + 0.02, front + 0.02, 2), p.mat("olive")),
    )
    step = 0.27  # the boards aft of here lie a little lower
    corner = [
        (left - 0.01, 0.10),
        (left + 0.14, 0.22),
        (left + 0.16, 0.38),
        (left + 0.36, 0.52),
        (left + 0.40, 0.70),
        (left - 0.01, 0.70),
    ]
    edge = [
        (step, -0.70),
        (step, -0.20),
        (step - 0.12, -0.26),
        (step - 0.18, -0.40),
        (step - 0.36, -0.48),
        (step - 0.33, -0.70),
    ]
    for shape in (corner, edge):
        kit.carve(body, kit.extrude("broken", shape, 0.32, "XY", (0, 0, floor - 0.30), p.mat("dark")))

    def broken(shape, jag):
        def gap(y, i):
            xs = []
            for (xa, ya), (xb, yb) in zip(shape, shape[1:] + shape[:1]):
                if (ya - y) * (yb - y) < 0:
                    xs.append(xa + (xb - xa) * (y - ya) / (yb - ya))
            return (min(xs) - jag[i % len(jag)], max(xs) + jag[(i + 1) % len(jag)]) if xs else None

        return gap

    holes = [broken(corner, (0.01, -0.035, 0.03)), broken(edge, (-0.03, 0.03, 0.0))]
    boards(p, left, step - 0.02, front, floor + 0.035, holes)
    boards(p, step + 0.02, right, front, floor + 0.01)
    p.box("dim", (step - 0.02, -front, floor - 0.02), (step + 0.02, front, floor + 0.05), 0.006)
    kit.carve(p.made[-1], kit.box_minmax("gap", (step - 0.1, -0.72, 0), (step + 0.1, -0.21, 2), p.mat("dark")))
    for y in (0.40, -0.30):
        for k in range(3):
            x = step + 0.27 + 0.13 * k
            p.box("pale", (x - 0.032, y - 0.032, floor), (x + 0.032, y + 0.032, floor + 0.06), 0.012)


def windows(p, body):
    """Two rows in the south side and one across the front, all set back in the wall."""

    def pane(x0, x1, z0, z1):
        shape = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
        p.recess([body], "olive", shape, (0, FACE, 0), 0.09)
        p.box("glass", (x0, FACE + 0.075, z0), (x1, FACE + 0.10, z1))
        p.box("pale", (x0 - 0.012, FACE - 0.022, z0 - 0.045), (x1 + 0.012, FACE + 0.08, z0 + 0.012), 0.008)

    for x0, count, wide, pitch, low, high in ((-1.0, 5, 0.19, 0.25, 0.60, 0.84), (0.62, 3, 0.13, 0.19, 0.60, 0.78)):
        a, b = x0 - 0.05, x0 + pitch * (count - 1) + wide + 0.05
        for lo, hi in (((a, high), (b, high + 0.05)), ((a, low - 0.09), (b, low - 0.045))):
            p.box("olive", (lo[0], FACE - 0.012, lo[1]), (hi[0], FACE + 0.02, hi[1]), 0.005)
        for k in range(count + 1):
            left = a if k == 0 else x0 + pitch * (k - 1) + wide
            right = b if k == count else x0 + pitch * k
            p.box("olive", (left, FACE - 0.012, low - 0.05), (right, FACE + 0.02, high + 0.005), 0.005)
        for k in range(count):
            pane(x0 + pitch * k, x0 + pitch * k + wide, low, high)
    for k in range(4):  # the bridge's, in the wall that leans back over the bow deck
        y = -0.51 + 0.34 * k
        x = CABIN + 0.02
        kit.carve(body, kit.box_minmax("hole", (x - 0.2, y - 0.12, 0.90), (x + 0.07, y + 0.12, 1.13), p.mat("olive")))
        p.box("glass", (x + 0.05, y - 0.12, 0.90), (x + 0.075, y + 0.12, 1.13))


def ribbed_roof(p):
    half = HALF + 0.035
    # down from the cabin's roof, then level ribs across the ship
    slope = [
        (SHEET - 0.01, ROOF - 0.08),
        (SHEET + 0.17, LOW_ROOF - 0.05),
        (SHEET + 0.17, LOW_ROOF + 0.01),
        (SHEET - 0.01, ROOF + 0.025),
    ]
    p.front("dim", slope, (0, -half, 0), 2 * half, 0.006)
    p.box("dim", (SHEET + 0.15, -half, LOW_ROOF - 0.05), (AFT + 0.03, half, LOW_ROOF), 0.006)
    count = 5
    wide = (AFT + 0.02 - SHEET - 0.19) / count
    for k in range(count):
        x = SHEET + 0.20 + wide * k
        arch = [
            (x, LOW_ROOF - 0.01),
            (x + wide * 0.6, LOW_ROOF - 0.01),
            (x + wide * 0.5, LOW_ROOF + 0.035),
            (x + wide * 0.1, LOW_ROOF + 0.035),
        ]
        p.front("pale", arch, (0, -half - 0.006, 0), 2 * half + 0.012, 0.008)
    # the wide doorway onto the after deck
    p.box("dark", (AFT - 0.02, -0.5, DECK), (AFT + 0.006, 0.5, LOW_ROOF - 0.12))


def dirt(p):
    """Streaks running down the south side: (x, from, to, half their width)."""

    def streak(x, top, low, half, y=FACE):
        shape = [(x - half, top), (x - half * 0.8, (top + low) / 2), (x - half * 0.5, low + half), (x, low)]
        shape += [(2 * x - a, z) for a, z in reversed(shape[:-1])]
        return [(a, y - 0.004, z) for a, z in shape]

    marks = [(0.45, 1.22, 0.72, 0.035), (0.36, 1.22, 1.12, 0.03), (0.54, 1.22, 1.08, 0.03), (0.45, 0.62, 0.48, 0.03)]
    marks += [(1.28, 1.07, 0.66, 0.035), (1.50, 1.07, 0.84, 0.03), (1.76, 1.07, 0.74, 0.03), (1.37, 1.07, 0.98, 0.03)]
    marks += [(-0.90, 1.22, 1.02, 0.03), (-0.42, 1.22, 1.10, 0.025), (0.08, 1.22, 1.04, 0.03)]
    marks += [(-0.90, 0.51, 0.36, 0.028), (0.08, 0.51, 0.34, 0.028)]
    p.paint("olive", [streak(*m) for m in marks])
    p.paint("olive", [streak(x, 0.63, low, 0.028, -HALF - 0.002) for x, low in ((2.0, 0.50), (2.18, 0.42))])


def decks(p):
    boards(p, -2.08, CABIN - 0.02, HALF - WALL - 0.08, DECK, count=7)
    boards(p, AFT + 0.02, STERN - WALL - 0.10, HALF - WALL - 0.04, DECK, count=7)
    for y in (0.15, -0.15):  # bollards
        p.box("pale", (-2.45, y - 0.06, DECK - 0.01), (-2.33, y + 0.06, DECK + 0.10), 0.02)


def ramp(p):
    """A short, low ramp out of the shallows to the ship's side: pale slats across a dark bed, between two
    thin sides."""
    half, near, far = 0.5, -0.60, 1 + FACE + 0.02

    def up(y):
        return 0.03 + 0.10 * (y - near) / (far - near)

    p.side("bed", [(near, -0.1), (far, -0.1), (far, up(far)), (near, up(near))], -half, half)
    count = 3
    pitch = (far - near) / count
    for k in range(count):
        a = near + pitch * (k + 0.42)
        b = a + pitch * 0.5
        p.side(
            "slat", [(a, up(a) - 0.02), (b, up(b) - 0.02), (b, up(b) + 0.022), (a, up(a) + 0.022)], -half, half, 0.008
        )
    for s in (-1, 1):
        for colour, x0, x1, top in (("pale", 0.0, 0.07, 0.045), ("navy", 0.065, 0.10, 0.03)):
            a, b = sorted((s * (half + x0), s * (half + x1)))
            p.side(colour, [(near, -0.1), (far, -0.1), (far, up(far) + top), (near, up(near) + top)], a, b, 0.01)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    parts = kit.Parts(kit.Palette("abandoned_ship", COLOURS, rough=0.8), glass=kit.glass("#424a6b"))
    hull(parts)
    rail(parts, -9, CABIN - 0.40)
    for side in (-1, 1):  # a short, slightly wider piece of it before the cabin
        y0, y1 = sorted((side * (HALF + 0.04), side * (HALF - WALL - 0.02)))
        parts.box("pale", (CABIN - 0.36, y0, RIM - 0.05), (CABIN - 0.055, y1, RIM + 0.045), 0.014)
    rail(parts, AFT, 9)
    cabin(parts)
    ribbed_roof(parts)
    dirt(parts)
    decks(parts)
    models = [kit.join(parts.take(), "ship")]
    ramp(parts)
    models.append(kit.join(parts.take(), "ramp"))
    for ob in models:
        kit.apply_transforms(ob)
    kit.export(models, "abandoned_ship", out, blend)
