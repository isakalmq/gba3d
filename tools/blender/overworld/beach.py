"""What people lie on and under on Route 109's beach: parasols, sun loungers and air mats.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/beach.py \\
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all three to godot/assets/overworld, or only --variant's:

  parasol      `blue` 0x2e2-0x2f3, `red` 0x2e4-0x2f5 and `green` 0x2e6-0x2f7, two tiles by three
  sun_lounger  0x2e1, 0x2e9, 0x2f1, a tile by three with its head to the north
  air_mat      0x2e0, 0x2e8, 0x2f0, the same

Read off the Slateport tileset. A parasol is a round dome of coloured and white panels with a hanging edge:
eight panels on the blue one, ten on the others. The darker band round it is that edge in the shade, and
the brown round on the sand is its shadow, which the game view casts by itself. A lounger is one striped
cloth, paler where it lies flat, in three parts on a dark frame. An air mat is three blown-up tubes with a
pillow across their end.

Units are tiles. A parasol's origin is the foot of its pole, the others' the middle of the second tile.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "white": "#f4f5f8",
    "red": "#f4724a",
    "blue": "#5cc3ec",
    "green": "#90e472",
    "pole": "#6aa9b2",
    "frame": "#434c6d",
    "stripe": "#8fabdc",
    "pale": "#e2e9f0",
    "tube": "#58c2ea",
    "seam": "#12904a",
    "pillow": "#9db4e0",
}
PANELS = {"blue": 8, "red": 10, "green": 10}
RIM, TOP, REACH, FLAP = 1.44, 1.86, 0.97, 0.15  # a dome's lower edge, its top, its radius, how far its edge hangs


def dome(p, colour):
    """The cloth: from the top down over the dome, down the hanging edge, and up again inside."""
    count, each = PANELS[colour], 6
    turns, thick = count * each, 0.025
    # half a panel's turn, so that one faces the front: a white one where there are eight, else a coloured one
    start = -90 - 180 / count
    profile = []
    for i in range(1, 9):
        profile.append((REACH * i / 8, RIM + (TOP - RIM) * (1 - (i / 8) ** 2.1)))
    outside = [*profile, (REACH + 0.004, RIM - FLAP * 0.5), (REACH - 0.006, RIM - FLAP)]
    inside = [(r - thick, z - thick * 0.6) for r, z in reversed(profile)]
    rings = [*outside, (REACH - thick, RIM - FLAP), *inside]
    verts, faces, coloured = [(0, 0, TOP)], [], set()
    for k, (r, z) in enumerate(rings):
        for j in range(turns):
            a = math.radians(start + 360 * j / turns)
            bulge = math.sin(math.pi * (j % each) / each)  # 0 at a rib, 1 between two
            low = 0.035 * bulge if k in (len(outside) - 1, len(outside)) else 0.0
            pull = 1 - 0.018 * (1 - bulge) * (r / REACH)
            verts.append((r * pull * math.cos(a), r * pull * math.sin(a), z - low))
    verts.append((0, 0, TOP - 0.05))
    end = len(verts) - 1

    def face(j, *corners):
        if (j // each) % 2 == (1 if colour == "blue" else 0):
            coloured.add(len(faces))
        faces.append(corners)

    for j in range(turns):
        n = (j + 1) % turns
        face(j, 0, 1 + j, 1 + n)
        for k in range(len(rings) - 1):
            a = 1 + k * turns
            face(j, a + j, a + turns + j, a + turns + n, a + n)
        a = 1 + (len(rings) - 1) * turns
        face(j, a + j, end, a + n)
    ob = kit.from_pydata("dome", verts, faces, p.mat("white"))
    p.add(ob, 32)
    p.repaint(ob, colour, coloured)


def parasol(p, colour):
    dome(p, colour)
    p.lathe("pole", [(0, 0), (0.055, 0), (0.05, TOP - 0.06), (0, TOP - 0.06)], segments=14)
    p.lathe("white", [(0, TOP - 0.03), (0.075, TOP - 0.03), (0.07, TOP + 0.05), (0.03, TOP + 0.085), (0, TOP + 0.09)])
    p.lathe("pole", [(0, TOP - 0.04), (0.095, TOP - 0.04), (0.09, TOP + 0.008), (0, TOP + 0.012)])
    for k in range(PANELS[colour]):  # the ribs under the cloth
        a = math.radians(-90 - 180 / PANELS[colour] + 360 * k / PANELS[colour])
        r = REACH * 0.80
        ends = [(0.03, 0, RIM - 0.08), (r, 0, RIM + (TOP - RIM) * 0.32)]
        points = [(x * math.cos(a), x * math.sin(a), z) for x, _, z in ends]
        p.add(kit.tube("rib", points, 0.012, p.mat("pole"), 5))


def cloth(p, a, b, half, count=9):
    """A striped panel from `a` to `b`, both (y, z), sagging a little between them."""
    steps, thick = 6, 0.035
    wide = 2 * half / count
    long = math.dist(a, b)
    ny, nz = (b[1] - a[1]) / long, (a[0] - b[0]) / long
    if nz < 0:
        ny, nz = -ny, -nz
    line = []
    for i in range(steps + 1):
        t = i / steps
        sag = -0.022 * math.sin(math.pi * t)
        line.append((a[0] + (b[0] - a[0]) * t + ny * sag, a[1] + (b[1] - a[1]) * t + nz * sag))
    shape = line + [(y - ny * thick, z - nz * thick) for y, z in reversed(line)]
    for k in range(count):
        x = -half + wide * k
        kit.smooth(p.side("stripe" if k % 2 else "pale", shape, x, x + wide), 40)


def lounger(p):
    half, rail = 0.33, 0.035
    # back rest, seat and foot, as (y, z) from the head down
    knots = [(0.86, 0.60), (0.40, 0.25), (-0.17, 0.25), (-0.72, 0.19)]
    for (ay, az), (by, bz) in zip(knots, knots[1:]):
        t = 0.05 / math.dist((ay, az), (by, bz))
        a, b = (ay + (by - ay) * t, az + (bz - az) * t), (by - (by - ay) * t, bz - (bz - az) * t)
        cloth(p, a, b, half)
    for s in (-1, 1):
        x = s * (half + 0.045)
        p.add(kit.tube("rail", [(x, y, z) for y, z in knots], rail, p.mat("frame"), 8))
        for y, z in ((0.44, 0.24), (-0.68, 0.18)):
            p.add(kit.tube("leg", [(x, y, z), (x, y - 0.03, 0.06)], 0.032, p.mat("frame"), 8))
            p.lathe("white", [(0, 0), (0.05, 0), (0.05, 0.06), (0.03, 0.085), (0, 0.085)], (x, y - 0.03, 0), 10)
        # the strut that holds up the back rest
        p.add(kit.tube("strut", [(x, 0.70, 0.46), (x, 0.52, 0.03)], 0.022, p.mat("frame"), 6))
    for y, z in knots:
        p.add(kit.tube("bar", [(-half - 0.045, y, z), (half + 0.045, y, z)], rail, p.mat("frame"), 8))


def pillowy(p, colour, lo, hi, z, height, steps=10):
    """A blown-up cushion over the rectangle lo-hi, round over its short side and at its ends."""
    across = 0 if hi[0] - lo[0] < hi[1] - lo[1] else 1
    along = 1 - across
    half, long = (hi[across] - lo[across]) / 2, hi[along] - lo[along]
    middle = (hi[across] + lo[across]) / 2
    rings, turns = [], 16
    for i in range(steps + 1):
        t = i / steps
        end = min(t, 1 - t) * long / (half * 1.1)  # 0 at an end, 1 where the end's rounding is over
        size = math.sqrt(max(1 - (1 - min(end, 1)) ** 2, 0.02))
        ring = []
        for k in range(turns):
            a = 2 * math.pi * k / turns
            at = [0, 0, z + height / 2 + height / 2 * math.sin(a) * size]
            at[across] = middle + half * (0.35 + 0.65 * size) * math.copysign(abs(math.cos(a)) ** 0.75, math.cos(a))
            at[along] = lo[along] + long * t
            ring.append(tuple(at))
        rings.append(ring)
    verts = [v for ring in rings for v in ring]
    faces = [tuple(range(turns)), tuple(range(len(verts) - turns, len(verts)))]
    for i in range(steps):
        for k in range(turns):
            n = (k + 1) % turns
            faces.append((i * turns + k, i * turns + n, (i + 1) * turns + n, (i + 1) * turns + k))
    ob = kit.from_pydata("cushion", verts, faces, p.mat(colour))
    kit._fix_normals(ob)
    p.add(ob, 60)


def air_mat(p):
    wide, far, near = 0.29, 0.62, -0.72
    for k in range(3):
        x = -1.5 * wide + wide * k
        pillowy(p, "tube", (x + 0.004, near), (x + wide - 0.004, far), 0, 0.15, 14)
    for k in (1, 2):  # where the tubes are welded together
        x = -1.5 * wide + wide * k
        p.box("seam", (x - 0.022, near + 0.07, 0.02), (x + 0.022, far - 0.03, 0.095), 0.01)
    pillowy(p, "pillow", (-0.45, 0.60), (0.45, 0.93), 0, 0.24, 14)


KINDS = {
    "parasol": [(c, lambda p, c=c: parasol(p, c)) for c in PANELS],
    "sun_lounger": [("sun_lounger", lounger)],
    "air_mat": [("air_mat", air_mat)],
}

if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(KINDS)[0]] if "--variant" in sys.argv else list(KINDS):
        kit.reset()
        parts = kit.Parts(kit.Palette("beach", COLOURS, rough=0.75))
        models = []
        for mesh, make in KINDS[name]:
            make(parts)
            models.append(kit.join(parts.take(), mesh))
            kit.apply_transforms(models[-1])
        kit.export(models, name, out, blend)
