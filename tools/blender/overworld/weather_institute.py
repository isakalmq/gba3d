"""The Weather Institute on Route 119: a hall between two round towers of glass, with radomes on them.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/weather_institute.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/weather_institute.glb.

Read off Fortree's tileset (0x2a0-0x30a, 16 px a tile): ten tiles wide and two storeys high, the same
from the front and the back. Four pillars stand before the hall, with a balcony and a railing of glass
between them on each floor and the way in between the middle two. Its flat roof has rows of coffers, dark along
their upper edges and pale along the lower: they are sunk in. Slanting walls lead from the pillars to the
towers, whose glass runs round the outer side in two bands. On each tower's low dome stand a big white
radome, its panels marked off in yellow, and two small plain ones.

The drawing's streaks on the glass are reflections, which the glass's own shader adds. The game never opens
a door here: the way in is an open, dark doorway.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "wall": "#c4ab89",
    "roof": "#e6d5ac",
    "coffer": "#a8906f",
    "dome": "#dbc79b",
    "ball": "#f1e5b8",
    "radome": "#ffffff",
    "seam": "#7f7770",
    "panel": "#e3d3a2",
    "blind": "#ead9b0",
    "pane": "#8b8c96",
    "step": "#acb4c5",
    "riser": "#7b7b85",
    "lamp": "#e6ffff",
    "navy": kit.painted_metal("#414a6a"),
    "frame": kit.painted_metal("#6a6ac5"),
}
HIGH = 3.5  # the roof
FRONT, BACK = -1.1, 2.75  # the hall's faces, between the pillars
WINDOWS = -0.72  # the wall with the windows, behind the balconies
SLANT_X, TOWER_X, SLANT_Y = 2.49, 3.52, 0.45  # where the slanting walls start and end, and how far they lead back
TOWER_Y, TOWER = (FRONT + BACK) / 2, 1.44  # the towers' middles, north to south, and their radius
ROUND = 48  # what a tower's circle is made of: enough that its glass reads as one bent pane
PILLARS, PILLAR = (-2.26, -0.76, 0.76, 2.26), 0.225  # their middles and half their width
BAYS = ((-2.035, -0.985), (-0.535, 0.535), (0.985, 2.035))
BELTS = ((0.0, 0.3), (1.72, 1.98))  # at the foot and between the storeys
DOOR_TOP = 1.15
COFFER = (0.44, 0.34)  # a coffer's width and depth


def outline(inset=0.0):
    """The hall from above, counter-clockwise, without its towers."""
    a, b, y0, y1 = SLANT_X, TOWER_X, FRONT + inset, BACK - inset
    return [(-a, y0), (a, y0), (b, y0 + SLANT_Y), (b, y1 - SLANT_Y), (a, y1), (-a, y1), (-b, y1 - SLANT_Y)] + [
        (-b, y0 + SLANT_Y)
    ]


def hall(p):
    """The walls, open at the front where the balconies are."""
    a, b, y0, y1 = SLANT_X, TOWER_X, FRONT, BACK
    walls = [(-a, y0), (-a, WINDOWS), (a, WINDOWS), (a, y0), (b, y0 + SLANT_Y), (b, y1 - SLANT_Y), (a, y1), (-a, y1)]
    core = p.plan("wall", [*walls, (-b, y1 - SLANT_Y), (-b, y0 + SLANT_Y)], 0, HIGH - 0.09)
    x0, x1 = BAYS[1]
    kit.cut(core, (x0 + 0.05, WINDOWS - 0.5, -0.1), (x1 - 0.05, WINDOWS + 0.7, DOOR_TOP), p.mat("inside"))
    p.box("riser", (x0, FRONT, 0), (x1, WINDOWS - 0.02, 0.07))
    p.box("inside", (x0, WINDOWS - 0.021, 0), (x1, WINDOWS + 0.7, 0.069))
    for s in (-1, 1):
        for back in (False, True):
            slant(p, s, back)


def slant(p, s, back):
    """What stands on a slanting wall: the belts, and the joints of its panels."""

    def at(t, out):
        """`t` of the way from the pillar to the tower, `out` from the wall."""
        length = math.hypot(TOWER_X - SLANT_X, SLANT_Y)
        nx, ny = -SLANT_Y / length, (TOWER_X - SLANT_X) / length  # into the wall, for the south east one
        x, y = SLANT_X + t * (TOWER_X - SLANT_X) - nx * out, FRONT + t * SLANT_Y - ny * out
        return s * x, (FRONT + BACK - y) if back else y

    def ccw(points):
        return points if (s > 0) != back else points[::-1]

    for z0, z1 in BELTS:
        p.plan("wall", ccw([at(0, 0.05), at(1, 0.05), at(1, -0.05), at(0, -0.05)]), z0, z1, 0.012)

    def joint(t0, t1, z0, z1):
        (ax, ay), (bx, by) = at(t0, 0.004), at(t1, 0.004)
        return ccw([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)])

    marks = [joint(0, 1, z - 0.012, z + 0.012) for z in (1.01, 2.55, 3.1)]
    p.paint("seam", marks + [joint(0.49, 0.515, z0, z1) for z0, z1 in ((0.3, 1.72), (1.98, HIGH - 0.09))])


def roof(p):
    """A plate over the coffers' floors, laid in strips round them."""
    p.plan("coffer", outline(0.02), HIGH - 0.09, HIGH - 0.075)
    a, b = SLANT_X, TOWER_X

    def half(y):
        """Half the roof's width at y."""
        edge = min(y - FRONT, BACK - y)
        return a + (b - a) * min(edge / SLANT_Y, 1)

    def strip(y0, y1, x0=None, x1=None):
        """A piece of the plate from y0 to y1, out to the roof's edge where no x is given."""
        cuts = [y0, *(y for y in (FRONT + SLANT_Y, BACK - SLANT_Y) if y0 < y < y1), y1]
        right = [(half(y) if x1 is None else x1, y) for y in cuts]
        left = [(-half(y) if x0 is None else x0, y) for y in reversed(cuts)]
        p.plan("roof", right + left, HIGH - 0.09, HIGH)

    middles = [FRONT + 0.38 + i * (BACK - FRONT - 0.76) / 5 for i in range(6)]
    edge = FRONT
    for i, y in enumerate(middles):
        y0, y1 = y - COFFER[1] / 2, y + COFFER[1] / 2
        strip(edge, y0)
        n = 10 if i in (0, 5) else 8  # the towers' domes stand on the ends of the middle rows
        walls = [
            ((k - n / 2) * 0.5 - (0.5 - COFFER[0]) / 2, (k - n / 2) * 0.5 + (0.5 - COFFER[0]) / 2) for k in range(n + 1)
        ]
        strip(y0, y1, None, walls[0][1])
        strip(y0, y1, walls[-1][0], None)
        for x0, x1 in walls[1:-1]:
            strip(y0, y1, x0, x1)
        edge = y1
    strip(edge, BACK)


def pillars(p):
    for x in PILLARS:
        for south in (True, False):

            def y(out, inner=0.3):
                return (FRONT - out, FRONT + inner) if south else (BACK - inner, BACK + out)

            for z0, z1, wide, out, bevel in ((0, 0.24, 0.02, 0.4, 0.015), (0.2, 3.24, 0, 0.37, 0.02)):
                (y0, y1), w = y(out, 0.39 if south else 0.1), PILLAR + wide
                p.box("wall", (x - w, y0, z0), (x + w, y1, z1), bevel)
            y0, y1 = y(0.4)
            p.box("wall", (x - PILLAR - 0.02, y0, 3.2), (x + PILLAR + 0.02, y1, HIGH - 0.03), 0.02)
            y0, y1 = y(0.36, 0.26)
            p.box("roof", (x - PILLAR + 0.02, y0, HIGH - 0.04), (x + PILLAR - 0.02, y1, HIGH - 0.02))


def bays(p):
    """The front between the pillars: windows, balconies, and in the middle the way in."""
    for i, (x0, x1) in enumerate(BAYS):
        p.box("wall", (x0, FRONT, 3.06), (x1, WINDOWS + 0.02, HIGH - 0.09))
        p.box("wall", (x0, FRONT, 1.72), (x1, WINDOWS + 0.02, 1.92), 0.012)
        windows(p, x0, x1, 2.0, 3.06)
        railing(p, x0, x1, 1.92, 2.32)
        if i == 1:
            windows(p, x0, x1, DOOR_TOP + 0.2, 1.72)
            continue
        p.box("wall", (x0, FRONT, 0.02), (x1, WINDOWS + 0.02, 0.22), 0.012)
        windows(p, x0, x1, 0.3, 1.72)
        railing(p, x0, x1, 0.22, 0.75)
    x0, x1 = BAYS[1]
    y = WINDOWS - 0.2
    p.box("step", (x0, y, DOOR_TOP), (x1, WINDOWS + 0.02, DOOR_TOP + 0.28), 0.015)
    for s in (-1, 1):
        x = s * 0.25
        p.box("lamp", (x - 0.19, y - 0.012, DOOR_TOP + 0.09), (x + 0.19, y + 0.05, DOOR_TOP + 0.21))
    for k in range(3):  # low, since the player walks in over them
        y = FRONT - 0.42 + k * 0.14
        p.box("step", (x0, y, 0), (x1, FRONT + 0.05, 0.028 * (k + 1)), 0.006)
        p.box("riser", (x0, y - 0.002, 0), (x1, y + 0.02, 0.028 * (k + 1) - 0.012))


def windows(p, x0, x1, z0, z1):
    """Five panes between dark posts, with a blind half down in the second and the fourth."""
    y = WINDOWS
    p.box("pane", (x0, y - 0.01, z0), (x1, y + 0.02, z1))
    for z in (z0 + 0.02, z1 - 0.02):
        p.box("navy", (x0, y - 0.06, z - 0.03), (x1, y, z + 0.03))
    edges = (0.16, 0.40, 0.60, 0.84)
    for t in edges:
        x = x0 + t * (x1 - x0)
        p.box("navy", (x - 0.03, y - 0.06, z0), (x + 0.03, y, z1))
    down = 0.55 * (z1 - z0)
    for a, b in (edges[:2], edges[2:]):
        xa, xb = x0 + a * (x1 - x0) + 0.03, x0 + b * (x1 - x0) - 0.03
        p.box("blind", (xa, y - 0.025, z1 - down), (xb, y, z1))


def railing(p, x0, x1, z0, z1):
    y = FRONT + 0.05
    p.box("frame", (x0, y - 0.03, z0), (x1, y + 0.03, z0 + 0.07))
    p.box("glass", (x0, y - 0.015, z0 + 0.06), (x1, y + 0.015, z1))
    p.box("navy", (x0, y - 0.025, z1 - 0.02), (x1, y + 0.025, z1 + 0.02))


def tower(p, s):
    at = (s * TOWER_X, TOWER_Y, 0)

    def ring(colour, r, z0, z1, lip=0.0):
        edge = [(r, z1 - lip), (r - lip, z1)] if lip else [(r, z1)]
        p.lathe(colour, [(0, z0), (r, z0), *edge, (0, z1)], at, ROUND)

    storeys = ((BELTS[0][1], BELTS[1][0]), (BELTS[1][1], 3.1))
    ring("glass", TOWER - 0.07, 0.1, 3.2)
    for z0, z1 in BELTS:
        ring("wall", TOWER + 0.05, z0, z1, 0.015)
    ring("wall", TOWER, storeys[1][1], HIGH + 0.04)
    for z0, z1 in storeys:
        ring("frame", TOWER - 0.01, z0 - 0.02, z0 + 0.1)
        ring("frame", TOWER - 0.01, z1 - 0.05, z1 + 0.02)
        ring("navy", TOWER - 0.045, (z0 + z1) / 2 - 0.018, (z0 + z1) / 2 + 0.018)
        for y in (-1, 1):  # where the glass meets the slanting walls, front and back
            y0 = TOWER_Y + y * (TOWER - 0.05)
            p.box("frame", (at[0] - 0.04, y0 - 0.05, z0), (at[0] + 0.04, y0 + 0.05, z1))
    # the low dome, and what stands on it
    dome = [
        (TOWER * math.cos(t), HIGH + 0.02 + 0.26 * math.sin(t)) for t in (math.radians(a) for a in range(0, 90, 15))
    ]
    p.lathe("dome", [(0, HIGH), *dome, (0, HIGH + 0.28)], at, ROUND)
    radome(p, (at[0], at[1] + 0.05, HIGH + 0.92), 0.84)
    for x, y, r in ((0.82, -0.72, 0.37), (0.0, -1.0, 0.28)):
        p.add(kit.sphere("ball", r, (at[0] + s * x, at[1] + y, HIGH + 0.12 + r * 0.72), p.mat("ball"), 16, 10), 40)


def radome(p, at, r):
    """A ball of panels: a cap of six sides, and joints from its corners down."""
    p.add(kit.sphere("radome", r, at, p.mat("radome"), 28, 16), 40)

    def on(turn, up):
        turn, up, out = math.radians(turn), math.radians(up), r
        return tuple(
            c + out * v
            for c, v in zip(at, (math.sin(turn) * math.cos(up), -math.cos(turn) * math.cos(up), math.sin(up)))
        )

    def line(points):
        p.add(kit.tube("joint", points, 0.016, p.mat("panel"), 4), 60)

    turns = range(0, 360, 60)
    for a in turns:
        line([on(a + 60 * k / 4, 58 - 4 * math.sin(math.pi * k / 4)) for k in range(5)])
        line([on(a, 58 - 15 * k) for k in range(7)])


def build(name, out, blend):
    kit.reset()
    p = kit.Parts(
        kit.Palette(name, COLOURS, rough=0.7),
        glass=kit.glass("#7bc5de"),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    hall(p)
    roof(p)
    pillars(p)
    bays(p)
    for s in (-1, 1):
        tower(p, s)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model], name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    build("weather_institute", out, blend)
