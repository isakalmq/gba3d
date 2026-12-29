"""Mr. Briney's boat, which waits at Routes 104 and 109 and in Dewford, and carries the player between them.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/briney_boat.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/briney_boat.glb. Read off its sprite (misc/mr_brineys_boat.png, drawn from
ahead, astern and the side): a stout little fishing boat, 20 pixels across and 31 long. Its white hull has
a blunt bow with a high side round a planked foredeck, a rust red line along each side that sinks towards
the stern, three scuppers aft of it and a dark red bottom. A white cabin stands forward of the middle, with
windows along its sides, a door and two windows ahead and a small wheelhouse on top; behind it are the mast,
with a pennant, and a rust red seat across the stern. The white streaks on the windows are light.

Units are tiles, the bow faces -Y, and the origin is the water's surface in the middle of the tile it
stands on. The bow reaches 0.8 ahead of that: in Dewford a dock begins there, and it only just touches it.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "white": "#f4f5fb",
    "grey": "#a3a4c4",
    "floor": "#c6c7d9",
    "navy": "#4a4a7b",
    "rust": "#a8412f",
    "bottom": "#5e1a12",
    "deck": kit.wood("#efc08c"),
    "seam": "#b07a55",
    "black": "#20202c",
}
BOW, STERN, BEAM = -0.90, 1.05, 0.60  # along y, and half its width
DECK, STATIONS = 0.20, 22
ASTERN = 0.15  # how far behind its tile's middle its own middle lies


def half(u):
    """Half the hull's width at its edge, `u` from 0 at the bow to 1 at the stern: blunt ahead, a little
    narrower astern."""
    ahead = min(1.0, u / 0.42)
    return BEAM * (1 - (1 - ahead) ** 2.6) ** 0.5 * (1 - 0.10 * max(0.0, u - 0.55) / 0.45)


def sheer(u):
    """How high the hull's edge is: up at the bow, level from the middle aft."""
    k = max(0.0, 1 - u / 0.50)
    return 0.40 + 0.26 * k * k * (3 - 2 * k)


def raked(u, z):
    """How far aft of the hull's edge its side is at height `z`: the stem leans out over the water."""
    return 0.20 * (1 - u) ** 2 * max(0.0, min(1.0, 1 - (z + 0.22) / (sheer(u) + 0.22)))


def hull(p):
    """The hull, open on top down to its deck, its colours in level bands."""
    rings, bands = [], ["bottom", "bottom", "bottom", "white", "rust"]  # of its strips, from the keel up
    for i in range(STATIONS):
        u = 0.0004 + 0.9996 * (i / (STATIONS - 1)) ** 2
        y, b, top = BOW + (STERN - BOW) * u, half(u), sheer(u)
        inner = max(b - 0.06, 0.0004)
        line = 0.24 + (top - 0.40) * 0.9  # the middle of the rust red line
        side = [
            (b * 0.30, -0.22),
            (b * 0.72, -0.17),
            (b * 0.88, -0.04),
            (b * 0.92, 0.065),
            (b * 0.96, line - 0.032),
            (b * 0.98, line + 0.032),
            (b, top),
            (inner, top),
            (inner * 0.98, DECK + 0.05),
            (inner * 0.97, DECK),
        ]
        row = [(x, y + raked(u, z), z) for x, z in side]
        rings.append([(-x, y, z) for x, y, z in row] + [(x, y, z) for x, y, z in reversed(row)])
    n = len(rings[0])
    verts = [v for ring in rings for v in ring]
    faces = [
        (i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
        for i in range(STATIONS - 1)
        for j in range(n)
    ]
    # the ends, in strips from side to side up to the edge
    outer = 6
    for i in (0, STATIONS - 1):
        faces += [tuple(i * n + v for v in (j, j + 1, n - 2 - j, n - 1 - j)) for j in range(outer)]
    ob = kit.from_pydata("hull", verts, faces, p.mat("white"))
    kit._fix_normals(ob)
    p.add(ob, 50)

    for colour in ("bottom", "rust"):
        strips = {j for j in range(n) if j == n - 1 or min(j, n - 2 - j) < len(bands)}
        strips = {j for j in strips if (bands[0] if j == n - 1 else bands[min(j, n - 2 - j)]) == colour}
        ends = {(STATIONS - 1) * n + end * outer + j for end in (0, 1) for j in strips if j < outer}
        p.repaint(ob, colour, {i * n + j for i in range(STATIONS - 1) for j in strips} | ends)
    return ob


def outline(from_y, to_y, inset, steps=14):
    """The deck's outline between two places along it, `inset` in from the hull's edge, drawn as (x, y)."""
    edge = []
    for i in range(steps + 1):
        y = from_y + (to_y - from_y) * (i / steps) ** 1.5
        u = (y - BOW) / (STERN - BOW)
        edge.append((max(0.02, half(u) - inset), y + raked(u, DECK)))
    return [(-x, y) for x, y in edge] + [(x, y) for x, y in reversed(edge)]


def window(p, wall, middle, size, face):
    """A pane set back into `wall`, on a side ("x") or ahead ("y"): `middle` is on its face."""
    (w, h), (x, y, z), back = size, middle, 0.035
    shape = [(a * w / 2, b * h / 2) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    turn = math.copysign(math.pi / 2, x) if face == "x" else 0.0
    hole = kit.extrude("hole", shape, 2 * back, mat=p.mat("grey"), bevel=0.012, segments=1)
    pane = kit.extrude("pane", shape, 0.01, mat=p.mat("glass"))
    for ob, deep in ((hole, 0.0), (pane, back - 0.006)):
        ob.rotation_euler.z = turn
        ob.location = (x - math.copysign(deep, x), y, z) if face == "x" else (x, y + deep, z)
        kit.apply_transforms(ob)
    kit.carve(wall, hole)
    p.add(pane)


def boat(p):
    body = hull(p)
    # a rounded edge all along the hull's top
    edge = []
    for i in range(24):
        u = 0.0004 + 0.9996 * (i / 23) ** 2
        edge.append((max(0.0, half(u) - 0.03), BOW + (STERN - BOW) * u, sheer(u)))
    rail = [(-x, y, z) for x, y, z in reversed(edge)] + edge[1:]
    p.add(kit.tube("rail", rail, 0.042, p.mat("white"), 10, closed=True), 60)
    for s in (-1, 1):  # the scuppers, in the sides near the stern
        for y in (0.45, 0.62, 0.79):
            x = s * half((y - BOW) / (STERN - BOW))
            p.box("black", (min(x * 0.9, x), y - 0.045, 0.125), (max(x * 0.9, x), y + 0.045, 0.16), 0.01)
    for x in (-0.24, 0.0, 0.24):
        p.box("black", (x - 0.05, STERN - 0.03, 0.125), (x + 0.05, STERN + 0.008, 0.16), 0.01)

    after = half(1) - 0.05  # and the inside of the stern
    p.box("white", (-after, STERN - 0.06, DECK - 0.02), (after, STERN - 0.004, sheer(1)))

    # the deck, planked ahead of the cabin
    p.plan("floor", outline(-0.30, STERN - 0.04, 0.04), DECK - 0.04, DECK + 0.004)
    p.plan("deck", outline(BOW + 0.07, -0.28, 0.05), DECK - 0.04, DECK + 0.03)
    for k in range(-4, 5):
        x = 0.115 * k
        ahead = next(
            y
            for y in (BOW + 0.16 + 0.01 * i for i in range(60))
            if half((y - BOW - 0.12) / (STERN - BOW)) > abs(x) + 0.07
        )
        p.box("seam", (x - 0.007, ahead, DECK), (x + 0.007, -0.30, DECK + 0.033))

    # the cabin, with a door ahead on the port side, and the wheelhouse on it
    cabin = p.box("white", (-0.40, -0.36, DECK - 0.02), (0.40, 0.42, 0.72), 0.045)
    house = p.box("white", (-0.29, -0.24, 0.70), (0.29, 0.17, 1.03), 0.035)
    for s in (-1, 1):
        for y in (-0.16, 0.20):
            window(p, cabin, (s * 0.40, y, 0.55), (0.24, 0.15), "x")
        window(p, house, (s * 0.29, -0.04, 0.90), (0.22, 0.13), "x")
        window(p, house, (s * 0.135, -0.24, 0.90), (0.19, 0.13), "y")
    p.recess([cabin], "navy", [(-0.085, -0.2), (0.085, -0.2), (0.085, 0.2), (-0.085, 0.2)], (0.17, -0.36, 0.44), 0.035)
    window(p, cabin, (-0.14, -0.36, 0.54), (0.22, 0.13), "y")
    for x, y0, y1, z in ((0.45, -0.41, 0.47, 0.70), (0.335, -0.29, 0.22, 1.02)):  # their roofs, on grey eaves
        p.box("grey", (-x, y0, z), (x, y1, z + 0.04), 0.012)
        p.box("white", (-x + 0.035, y0 + 0.035, z + 0.02), (x - 0.035, y1 - 0.035, z + 0.075), 0.03)

    # the mast, with its pennant blown astern
    p.lathe("navy", [(0, 0.70), (0.026, 0.70), (0.018, 1.62), (0, 1.635)], (0, 0.33, 0), 10)
    p.side("navy", [(0.335, 1.46), (0.335, 1.60), (0.54, 1.53)], -0.010, 0.010, 0.004)

    # the seat across the stern
    p.box("rust", (-0.36, 0.68, DECK - 0.02), (0.36, 0.95, 0.35), 0.03)
    p.box("rust", (-0.36, 0.86, DECK - 0.02), (0.36, 0.97, 0.52), 0.03)
    return body


def main():
    kit.reset()
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    p = kit.Parts(kit.Palette("briney_boat", COLOURS, rough=0.6), glass=kit.glass("#5a5f94"))
    boat(p)
    model = kit.join(p.take(), "briney_boat")
    model.location.y = ASTERN
    kit.apply_transforms(model)
    kit.export([model], "briney_boat", out, blend)


if __name__ == "__main__":
    main()
