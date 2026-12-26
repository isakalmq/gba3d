"""The Battle Tower: a folded front of blue glass and stone between two red brick piers, and the paved
court with the Poké Ball before its door.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/battle_tower.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/battle_tower.glb.

Read off the Battle Frontier's eastern tileset (0x2d3-0x329, 16 px a tile): seventeen tiles wide. The
foot of the front steps up and down across the drawing, which is how far each part stands out: the red
piers furthest, then the way in, and the stone columns lie back, with slanting glass between them. The
slanted lines of the floors on those panes say the same. The tower runs off the map's edge in the
drawing, so its roof is made up and it is lower than drawn. The dots on the bricks have no shadow: they
are the brick's texture, left out. The light bands on the glass are painted on it.

Units are tiles and the front faces -Y. The origin is the middle of the door tile, 1.5 tiles north of
its south edge.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "brick": "#b0543f",
    "joint": "#8a4a40",
    "stone": "#cdcdc5",
    "shade": "#aeae9f",
    "grey": "#83838b",
    "slate": "#62627b",
    "navy": "#414a6a",
    "sky": "#74bcf4",
    "glint": "#eef4ff",
    "roof": "#a3a3ac",
    "white": "#ffffff",
    "mist": "#bcd0f0",
    "paving": "#cdcdc5",
    "paving_edge": "#b4b0a0",
    "mint": "#7bd5a4",
    "red": "#d5734a",
    "blue": "#94a4ee",
    "yellow": "#ffd531",
}
HIGH, FLOORS = 9.4, 10
LOW = 2.05  # the canopy's top, where the storeys of the tower begin
PIER, WAY_IN, COLUMN, SIDE, BACK = -1.5, -1.24, -0.72, -1.12, 5.6  # how far south each part's face stands
X = dict(side=8.4, pier=7.5, glass=5.5, column=3.55, out=2.45, middle=1.5)
CANOPY = (1.78, 2.02)
DOOR, DOOR_TOP = 0.47, 1.6
INSIDE = 1.0
PAINT = 0.006


def curtain(p, a, b, z0, z1, floors, glass="glass", lines="slate", thick=0.09, sill=True):
    """A wall of glass from a to b (x, y), left to right as seen from outside: a pane per floor, with a bar
    between them, a post at each end and a light band painted along each pane's foot."""
    (ax, ay), (bx, by) = a, b
    size = math.dist(a, b)
    ux, uy = (bx - ax) / size, (by - ay) / size
    nx, ny = uy, -ux  # out of the wall

    def slab(colour, s0, s1, low, high, out, back):
        outline = [(s0, out), (s1, out), (s1, -back), (s0, -back)]
        base = [(ax + ux * s + nx * o, ay + uy * s + ny * o) for s, o in outline]
        return p.loft(colour, [[(x, y, z) for x, y in base] for z in (low, high)])

    slab(glass, 0, size, z0, z1, 0, thick)
    step = (z1 - z0) / floors
    for k in range(floors + 1):
        slab(lines, 0, size, z0 + k * step - 0.035, z0 + k * step + 0.035, 0.045, 0.02)
    for s0, s1 in ((0, 0.06), (size - 0.06, size)):
        slab(lines, s0, s1, z0, z1, 0.05, 0.02)
    if not sill:
        return
    shapes = []
    for k in range(floors):
        low = z0 + k * step + 0.06
        for s0, s1, h0, h1 in ((0.1, size - 0.1, 0.03, 0.13),):
            quad = [(s0, h0), (s1, h0), (s1, h1), (s0, h1)]
            shapes.append([(ax + ux * s + nx * PAINT, ay + uy * s + ny * PAINT, low + h) for s, h in quad])
    p.paint("sky", shapes)


def shaft(p):
    """The tower over the canopy, and its back, sides and roof."""
    half = X["side"]
    core = [(-half, SIDE), (-X["pier"], PIER + 0.3), (-X["glass"], PIER + 0.3), (-X["column"], COLUMN + 0.1)]
    core += [(-X["out"], COLUMN + 0.1), (-X["middle"], WAY_IN + 0.1)]
    core += [(-x, y) for x, y in reversed(core)]
    core += [(half, BACK), (-half, BACK)]
    p.loft("grey", [[(x, y + 0.02, z) for x, y in core] for z in (LOW - 0.2, HIGH)])
    for s in (-1, 1):

        def wall(a, b, *more, s=s, **kw):
            if s > 0:
                a, b = (-b[0], b[1]), (-a[0], a[1])
            curtain(p, a, b, *more, **kw)

        wall((-X["glass"], PIER + 0.06), (-4.52, (PIER + COLUMN) / 2), LOW, HIGH, FLOORS)
        wall((-4.52, (PIER + COLUMN) / 2), (-X["column"], COLUMN), LOW, HIGH, FLOORS)
        wall((-X["out"], COLUMN), (-X["middle"], WAY_IN), LOW, HIGH, FLOORS)
        wall((-half, SIDE), (-X["pier"], PIER + 0.1), 0.05, HIGH, FLOORS + 2, glass="pale", sill=False)
        # the brick pier, and the narrow grey posts beside it
        x0, x1 = sorted((s * X["glass"], s * X["pier"]))
        p.box("brick", (x0, PIER, 0), (x1, PIER + 1, HIGH + 0.12), 0.02)
        step = HIGH / 21
        for k in range(1, 21):
            p.box("joint", (x0 - 0.002, PIER - 0.004, k * step - 0.016), (x1 + 0.002, PIER + 0.5, k * step + 0.016))
        for x in (x0, x1):
            p.box("grey", (x - 0.06, PIER - 0.03, 0), (x + 0.06, PIER + 0.3, HIGH + 0.05))
        # the stone column, block on block
        x0, x1 = sorted((s * X["out"], s * X["column"]))
        p.box("shade", (x0, COLUMN - 0.06, 0), (x1, COLUMN + 0.5, HIGH + 0.05))
        step = (HIGH - LOW) / (2 * FLOORS)
        for k in range(2 * FLOORS):
            z = LOW + k * step
            p.box("stone", (x0 + 0.1, COLUMN - 0.12, z + 0.03), (x1 - 0.1, COLUMN + 0.1, z + step - 0.02), 0.015)
        glints(p, s)
    curtain(p, (-X["middle"], WAY_IN), (X["middle"], WAY_IN), LOW, HIGH, FLOORS)
    # the windows of the sides and the roof, which the drawing doesn't show
    for s in (-1, 1):
        a, b = (s * half, SIDE), (s * half, BACK)
        curtain(p, *((b, a) if s < 0 else (a, b)), 0.05, HIGH, FLOORS + 2, glass="pale", sill=False)
    p.box("slate", (-half - 0.04, SIDE + 0.5, HIGH - 0.02), (half + 0.04, BACK + 0.04, HIGH + 0.12), 0.02)
    p.loft("slate", [[(x * 1.004, y - 0.03, z) for x, y in core] for z in (HIGH - 0.05, HIGH + 0.1)])
    p.loft("roof", [[(x * 0.975, y * 0.96 + 0.14, z) for x, y in core] for z in (HIGH, HIGH + 0.125)])
    p.box("shade", (-3.2, 1.8, HIGH), (3.2, 5.4, HIGH + 0.5), 0.04)
    p.box("roof", (-3.0, 2.0, HIGH + 0.4), (3.0, 5.2, HIGH + 0.53), 0.03)


def glints(p, s):
    """The slanting glints on the pale glass beside the piers."""
    a, b = (-X["side"], SIDE), (-X["pier"], PIER + 0.1)
    floors = FLOORS + 2
    step = (HIGH - 0.05) / floors
    size = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / size, (b[1] - a[1]) / size
    shapes = []
    for k in range(1, floors):
        z = 0.05 + k * step
        points = [(0.12, z + step - 0.06), (0.12, z + step - 0.2), (size - 0.1, z + 0.22), (size - 0.1, z + 0.42)]
        shape = [(a[0] + ux * u + uy * PAINT, a[1] + uy * u - ux * PAINT, h) for u, h in points]
        shapes.append(shape if s < 0 else [(-x, y, h) for x, y, h in reversed(shape)])
    p.paint("glint", shapes)


def ground_floor(p):
    """Under the canopy: glass, the columns' feet, and the way in between fluted stone."""
    z0, z1 = CANOPY
    front = PIER - 0.06
    roof = [(-X["glass"], front), (X["glass"], front), (X["glass"], 0), (-X["glass"], 0)]
    p.loft("slate", [[(x, y, z) for x, y in roof] for z in (z0 + 0.04, z1)])
    p.box("navy", (-X["glass"], front - 0.03, z0 - 0.06), (X["glass"], front + 0.12, z0 + 0.16), 0.012)
    p.box("grey", (-X["glass"], front - 0.036, z0 + 0.12), (X["glass"], front + 0.05, z0 + 0.17))
    core = [(-X["glass"], PIER + 0.3), (-X["column"], COLUMN + 0.1), (-X["out"], COLUMN + 0.1)]
    core.append((-X["middle"], WAY_IN + 0.1))
    core += [(-x, y) for x, y in reversed(core)] + [(X["glass"], 1), (-X["glass"], 1)]
    solid = p.loft("grey", [[(x, y + 0.02, z) for x, y in core] for z in (0, z0 + 0.05)])
    kit.cut(solid, (-DOOR, -2, 0.03), (DOOR, WAY_IN + 0.2 + INSIDE, DOOR_TOP), p.mat("inside"))
    for s in (-1, 1):
        for a, b in (
            ((-X["glass"], PIER + 0.08), (-4.52, (PIER + COLUMN) / 2)),
            ((-4.52, (PIER + COLUMN) / 2), (-X["column"], COLUMN)),
            ((-X["out"], COLUMN), (-X["middle"], WAY_IN)),
        ):
            if s > 0:
                a, b = (-b[0], b[1]), (-a[0], a[1])
            curtain(p, a, b, 0.05, z0, 1, glass="bright", sill=False)
        x0, x1 = sorted((s * X["out"], s * X["column"]))
        for k in range(3):
            z = 0.04 + k * 0.58
            p.box("stone", (x0 + 0.1, COLUMN - 0.12, z), (x1 - 0.1, COLUMN + 0.1, z + 0.54), 0.015)
        # fluted stone beside the door
        x0, x1 = sorted((s * (DOOR + 0.04), s * X["middle"]))
        p.box("shade", (x0, WAY_IN - 0.02, 0), (x1, WAY_IN + 0.12, z0))
        p.box("stone", (x0, WAY_IN - 0.17, 0), (x1, WAY_IN + 0.1, 0.12), 0.015)
        for k in range(4):
            x = x0 + (x1 - x0) * (k + 0.5) / 4
            p.lathe("stone", [(0, 0.1), (0.105, 0.1), (0.105, z0), (0, z0)], (x, WAY_IN - 0.03, 0), 10)
    p.box("navy", (-DOOR - 0.05, WAY_IN - 0.05, DOOR_TOP), (DOOR + 0.05, WAY_IN + 0.14, z0))
    p.box("shade", (-DOOR, WAY_IN - 0.1, 0), (DOOR, WAY_IN + 0.3, 0.035))


def door(p):
    """Two panes that part, each with half of the Poké Ball."""
    leaves, y = [], WAY_IN + 0.1
    kept, p.made = p.made, []
    for s, motion in ((-1, "slide_left"), (1, "slide_right")):
        a, b = sorted((0.004 * s, s * DOOR))
        p.box("navy", (a, y, 0.04), (b, y + 0.05, DOOR_TOP))
        p.box("glass", (a + 0.04, y - 0.012, 0.09), (b - 0.04, y + 0.03, DOOR_TOP - 0.05))
        p.box("mist", (a + 0.04, y - 0.018, 0.09), (b - 0.04, y, 0.42))

        def half(r, off, s=s):
            points = [(r * math.sin(t) * s, r * math.cos(t)) for t in (math.pi * k / 12 for k in range(13))]
            points = [(x + 0.006 * s, y - off, 0.86 + z) for x, z in points]
            return points[::-1] if s > 0 else points

        p.paint("white", [half(0.36, 0.024)])
        p.paint("blue", [half(0.3, 0.028)])
        bar = [(0.006 * s, 0.83), (0.34 * s, 0.83), (0.34 * s, 0.89), (0.006 * s, 0.89)]
        bar = [(x, y - 0.032, z) for x, z in bar]
        p.paint("white", [bar if s > 0 else bar[::-1], half(0.12, 0.034)])
        leaves.append(kit.door_leaf(p.take(), motion, (0, y, 0)))
    p.made = kept
    return leaves


def court(p):
    """The paving before the door, with a Poké Ball between four coloured stones. People walk on it."""
    y1, y0 = PIER + 0.06, -4.0
    p.box("paving_edge", (-2, y0, -0.05), (2, WAY_IN, 0.008))
    p.paint("paving", [[(-1.92, y0 + 0.08, 0.011), (1.92, y0 + 0.08, 0.011), (1.92, y1, 0.011), (-1.92, y1, 0.011)]])
    cx, cy, r = 0.0, -2.66, 0.8

    def disc(radius, z, a0=0.0, a1=math.tau, steps=32):
        return [
            (cx + radius * math.cos(a0 + (a1 - a0) * k / steps), cy + radius * math.sin(a0 + (a1 - a0) * k / steps), z)
            for k in range(steps + 1)
        ]

    p.paint("paving_edge", [disc(r + 0.05, 0.014)[:-1]])
    p.paint("mint", [disc(r, 0.017)[:-1]])
    p.paint("mist", [disc(r, 0.02, -math.pi * 0.86, -math.pi * 0.14, 16)])
    p.paint(
        "paving",
        [
            [
                (-r - 0.03, cy - 0.05, 0.023),
                (r + 0.03, cy - 0.05, 0.023),
                (r + 0.03, cy + 0.05, 0.023),
                (-r - 0.03, cy + 0.05, 0.023),
            ]
        ],
    )
    p.paint("paving", [disc(0.19, 0.026)[:-1]])
    for colour, sx, sy in (("red", -1, 1), ("blue", 1, 1), ("yellow", -1, -1), ("mint", 1, -1)):
        u, v = sx * math.sqrt(0.5), sy * math.sqrt(0.5)
        points = []
        for along, across in ((0.88, -0.14), (1.14, -0.14), (1.14, 0.14), (0.88, 0.14)):
            points.append((cx + u * along - v * across, cy + v * along + u * across, 0.014))
        p.paint(colour, [points])


def build(name, out, blend):
    kit.reset()
    p = kit.Parts(
        kit.Palette(name, COLOURS, rough=0.7),
        glass=kit.material("glass", base="#4b7cc0", rough=0.2),
        bright=kit.material("glass_bright", base="#6cb6f4", rough=0.2),
        pale=kit.material("glass_pale", base="#a9c0e6", rough=0.2),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    shaft(p)
    ground_floor(p)
    leaves = door(p)
    court(p)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model, *leaves], name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    build("battle_tower", out, blend)
