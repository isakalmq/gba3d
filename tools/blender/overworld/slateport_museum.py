"""The Oceanic Museum of Slateport: a hall of green stone under a heavy flat roof on eight pillars.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/slateport_museum.py \
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/slateport_museum.glb

Read off the Slateport tileset (0x308-0x32c, six tiles by five, and the steps and the pillars' feet in
the row below), whose sun stands in the north west. The roof is one colour, its front edge drawn dark
for being in shade. The twelve balls on it and the pillars' bands over its rim throw shadows to
the right and down, so they stand out; the small marks between them don't, so they are painted. The
wall's corners are cut off, as the slanted foot of the outer panels shows. The windows and the wide way in
are set back. The game never opens a door here.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of the wall's south edge; the steps and the pillars' feet reach into the row in front.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

NAME = "slateport_museum"
COLOURS = {
    "roof": "#92d3c2",
    "mark": "#68aebb",
    "ball": "#dfe6cd",
    "pillar": "#7dbfb4",
    "stripe": "#66aebb",
    "wall": "#69a083",
    "cornice": "#c6c09c",
    "base": "#ada488",
    "block": "#87875c",
    "navy": "#343a5c",
    "step": "#d4d2e0",
    "tread": "#eeeef4",
}
FRONT, BACK, END, CUT = -1.2, 1.55, 2.86, 0.55  # the wall's faces, and how far its corners are cut
TOP = 2.75  # the wall's height, where the roof's slab begins
RIM, FIELD = 3.32, 3.18  # the heights of the roof's rim and of the sunk field inside it
ROOF = (3.0, -1.5, 1.85)  # half its width, its front and its back
EDGE = 0.26  # the rim's width
PILLARS = (-2.25, -1.25, 1.25, 2.25)
WAY_IN = (0.98, 1.56)
INSIDE = 1.0
PAINT = 0.008


def cut_corners(half, y0, y1, c):
    return [
        (-half + c, y0),
        (half - c, y0),
        (half, y0 + c),
        (half, y1 - c),
        (half - c, y1),
        (c - half, y1),
        (-half, y1 - c),
        (-half, y0 + c),
    ]


def arched(w, tall, steps=6):
    r = w / 2
    turns = [math.pi * i / steps for i in range(steps + 1)]
    return [(-r, 0), (r, 0)] + [(r * math.cos(t), tall - r + r * math.sin(t)) for t in turns]


def walls(p):
    shell = p.plan("wall", cut_corners(END, FRONT, BACK, CUT), 0, TOP + 0.05)
    w, top = WAY_IN
    kit.cut(shell, (-w, FRONT - 0.5, -0.2), (w, FRONT + INSIDE, top), p.mat("inside"))
    for x in (-0.75, -0.25, 0.25, 0.75):  # over the way in
        window(p, shell, x, 1.72, 0.27, 0.37)
    for x in (-1.75, 1.75):  # between the pillars
        window(p, shell, x, 1.05, 0.30, 0.46)
    # the cornice and the foot run along each side of the wall but the way in
    corners = cut_corners(END, FRONT, BACK, CUT)
    sides = [((-w - 0.02, FRONT), corners[0], True), (corners[1], (w + 0.02, FRONT), True)]
    sides += [(a, b, False) for a, b in zip(corners[1:], corners[2:] + corners[:1])]
    for a, b, in_front in sides:
        if in_front:
            a, b = sorted((a, b))
        panel(p, "cornice", a, b, 2.24, 2.46, 0.05)
        panel(p, "cornice", a, b, 2.18, 2.26, 0.08)
        panel(p, "base", a, b, 0, 0.62, 0.05)
        long = math.dist(a, b)
        count = max(1, round(long / 0.34))
        for i in range(count):  # the darker blocks in the foot are painted on
            s, t = (i + 0.24) / count, (i + 0.76) / count
            q0, q1 = ([a[k] + (b[k] - a[k]) * u for k in (0, 1)] for u in (s, t))
            panel(p, "block", q0, q1, 0.14, 0.5, 0.05 + PAINT)
    p.box("navy", (-w, FRONT - 0.02, top), (w, FRONT + 0.03, top + 0.05))


def panel(p, colour, a, b, z0, z1, out):
    """A slab standing `out` off the wall from a to b, which run counter-clockwise from above."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy)
    ox, oy = dy / n, -dx / n
    outline = [
        (a[0] - ox * 0.03, a[1] - oy * 0.03),
        (a[0] + ox * out, a[1] + oy * out),
        (b[0] + ox * out, b[1] + oy * out),
        (b[0] - ox * 0.03, b[1] - oy * 0.03),
    ]
    p.plan(colour, outline, z0, z1)


def window(p, shell, x, z, w, tall):
    p.recess([shell], "navy", arched(w, tall), (x, FRONT, z), 0.12)
    p.box("cornice", (x - w / 2 - 0.03, FRONT - 0.05, z - 0.07), (x + w / 2 + 0.03, FRONT + 0.05, z), 0.012)


def steps(p):
    w = WAY_IN[0]
    p.box("inside", (-w, FRONT + 0.1, 0), (w, FRONT + INSIDE, 0.09))
    for y, z in ((-1.76, 0.05), (-1.46, 0.10)):
        p.box("step", (-w, y, 0), (w, FRONT + 0.12, z))
        p.box("tread", (-w, y, z - 0.035), (w, y + 0.07, z + 0.004))


def pillars(p):
    for x in PILLARS:
        for y, s in ((-1.42, -1), (1.77, 1)):
            p.box("pillar", (x - 0.21, y - 0.2, 0.16), (x + 0.21, y + 0.2, TOP + 0.02), 0.03)
            p.box("pillar", (x - 0.25, y - 0.24, 0), (x + 0.25, y + 0.24, 0.2), 0.03)
            face = y + s * 0.2  # a raised strip up the middle of the face
            y0, y1 = sorted((face - s * 0.05, face + s * 0.045))
            p.box("stripe", (x - 0.09, y0, 0.2), (x + 0.09, y1, TOP), 0.02)


def roof(p):
    half, y0, y1 = ROOF
    p.plan("roof", cut_corners(half, y0, y1, 0.2), TOP, FIELD, 0.03)
    # the rim, in one piece round the sunk field
    outer, inner = cut_corners(half, y0, y1, 0.2), cut_corners(half - EDGE, y0 + EDGE, y1 - EDGE, 0.1)
    n = len(outer)
    verts = [
        (*q, z) for z, ring in ((FIELD - 0.02, outer), (RIM, outer), (RIM, inner), (FIELD - 0.02, inner)) for q in ring
    ]
    faces = [
        (k * n + i, k * n + (i + 1) % n, (k + 1) % 4 * n + (i + 1) % n, (k + 1) % 4 * n + i)
        for k in range(4)
        for i in range(n)
    ]
    rim = kit.from_pydata("rim", verts, faces, p.mat("roof"))
    kit._fix_normals(rim)
    kit.add_bevel(rim, 0.05, 2)
    p.add(rim)
    for x in PILLARS:  # each pillar goes on as a band over the rim
        for a, b in ((y0 - 0.05, y0 + EDGE + 0.03), (y1 - EDGE - 0.03, y1 + 0.05)):
            p.box("roof", (x - 0.24, a, TOP - 0.04), (x + 0.24, b, RIM + 0.05), 0.04)
    middle = (y0 + y1) / 2
    far = (y1 - y0) / 2 - EDGE - 0.36
    balls = [(x, middle + s * far) for x in PILLARS for s in (-1, 1)]
    balls += [(sx * 0.27, middle + sy * 0.27) for sx in (-1, 1) for sy in (-1, 1)]
    for x, y in balls:
        profile = [(0, -0.02), (0.22, -0.02), (0.235, 0.05), (0.2, 0.15), (0.12, 0.22), (0, 0.245)]
        p.lathe("ball", profile, (x, y, FIELD), 14, 60)
    rows, columns = 10, 20
    for j in range(rows):
        for i in range(columns):
            x = (i - (columns - 1) / 2) * 0.265
            y = middle + (j - (rows - 1) / 2) * 0.265
            if any(math.dist((x, y), b) < 0.3 for b in balls):
                continue
            u, v = 0.07, 0.03
            quad = [(x - u, y - v, FIELD), (x + u, y - v, FIELD), (x + u, y + v, FIELD), (x - u, y + v, FIELD)]
            ob = kit.from_pydata("mark", [(a, b, c + PAINT) for a, b, c in quad], [(0, 1, 2, 3)], p.mat("mark"))
            p.add(ob)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(
        kit.Palette(NAME, COLOURS, rough=0.65), inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9)
    )
    walls(p)
    steps(p)
    pillars(p)
    roof(p)
    kit.export([kit.join(p.take(), NAME)], NAME, out, blend)
