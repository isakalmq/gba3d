"""The Battle Palace: four pavilions under stepped straw-gold roofs, red walls between ringed columns.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/battle_palace.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/battle_palace.glb.

Read off the Battle Frontier's eastern tileset (0x208-0x262, 16 px a tile): eleven tiles wide. The gold
lines run level across a roof's front and up and down its sides, so each is the edge of a course that goes
all the way round, and the sides are drawn paler because they face the sun. The columns are drawn pale to
dark across: round. They stand before the walls on stone feet, which reach further down than the walls'.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "roof": "#a67d64",
    "roof_side": "#c3a290",
    "gold": "#d8b83a",
    "ridge": "#ffee94",
    "under": "#73523a",
    "wall": "#c5523a",
    "trim": "#a4231c",
    "stone": "#c8aa9a",
    "pale": "#e6d5c5",
    "column": "#ee8a62",
    "ring": "#f0cc34",
    "dark": "#1f2a52",
}
WAY, WAY_TOP = 0.43, 1.62


def hip(p, x, half, y0, y1, eave, rise, courses, top):
    """A hipped roof in courses, with a level ridge `top` tiles half as wide."""
    middle, deep = (y0 + y1) / 2, (y1 - y0) / 2
    flat = 0.12  # half the ridge's depth

    def ring(t, z, grow=0.0):
        w, d = half + (top - half) * t + grow, deep + (flat - deep) * t + grow
        return [(x - w, middle - d, z), (x + w, middle - d, z), (x + w, middle + d, z), (x - w, middle + d, z)]

    p.loft("under", [ring(0.1, eave - 0.1), ring(0.0, eave, -0.02)])
    for k in range(courses):
        a, b = k / courses, (k + 1) / courses
        z0, z1 = eave + rise * a, eave + rise * b
        ob = p.loft("roof", [ring(a, z0, 0.035), ring(a, z0 + 0.05, 0.035), ring(b, z1 + 0.05, 0.0)])
        p.repaint(ob, "roof_side", lambda c, n: abs(n.x) > 0.3)
        p.loft("gold", [ring(a, z0 - 0.012, 0.055), ring(a, z0 + 0.04, 0.055)])
    z = eave + rise + 0.05
    p.loft("ridge", [ring(1, z - 0.02, 0.05), ring(1, z + 0.07, 0.03)])
    # the gold ribs down the hips
    lift = 0.06
    for sx in (-1, 1):
        for sy in (-1, 1):
            a = (x + sx * (half + 0.02), middle + sy * (deep + 0.02), eave + lift)
            b = (x + sx * top, middle + sy * flat, eave + rise + lift)
            p.add(kit.tube("rib", [a, b], 0.035, p.mat("gold"), 6))


def lean_to(p, x0, x1, y0, y1, eave, rise, courses):
    """The roof between two others: the same courses, on a front and a back slope."""
    middle, deep = (y0 + y1) / 2, (y1 - y0) / 2
    for k in range(courses):
        d, z = deep * (1 - k / courses), eave + rise * k / courses
        up = rise / courses + 0.02
        p.box("roof", (x0, middle - d, z), (x1, middle + d, z + up))
        for y in (middle - d - 0.015, middle + d - 0.08):
            p.box("gold", (x0, y, z - 0.01), (x1, y + 0.095, z + 0.04))


def column(p, x, y, high):
    """On its stone foot, with a gold ring near each end and a stone block under the roof."""
    p.box("stone", (x - 0.2, y - 0.2, 0), (x + 0.2, y + 0.2, 0.34), 0.025)
    p.box("pale", (x - 0.21, y - 0.21, 0.3), (x + 0.21, y + 0.21, 0.38), 0.02)
    p.lathe("column", [(0, 0.36), (0.15, 0.36), (0.15, high - 0.4), (0, high - 0.4)], (x, y, 0), 16)
    for z in (0.44, high - 0.6):
        p.lathe("ring", [(0, z), (0.18, z), (0.195, z + 0.04), (0.18, z + 0.08), (0, z + 0.08)], (x, y, 0), 16)
    p.box("stone", (x - 0.18, y - 0.18, high - 0.42), (x + 0.18, y + 0.18, high), 0.02)


def wall(p, x0, x1, y0, y1, high):
    """A red wall on a stone foot, with a dark red frieze and its brackets under the roof."""
    body = p.box("wall", (x0, y0, 0), (x1, y1, high))
    p.box("stone", (x0 - 0.05, y0 - 0.07, 0), (x1 + 0.05, y1, 0.22), 0.015)
    p.box("pale", (x0 - 0.04, y0 - 0.06, 0.21), (x1 + 0.04, y1, 0.36), 0.015)
    p.box("trim", (x0 - 0.02, y0 - 0.03, high - 0.42), (x1 + 0.02, y1, high))
    p.box("stone", (x0 - 0.02, y0 - 0.045, high - 0.26), (x1 + 0.02, y1, high - 0.2))
    return body


def bracket(p, x, y, high):
    p.box("trim", (x - 0.11, y - 0.05, high - 0.56), (x + 0.11, y + 0.1, high - 0.4), 0.01)
    p.box("stone", (x - 0.07, y - 0.1, high - 0.42), (x + 0.07, y + 0.1, high), 0.012)


def arch(half, foot, spring, steps=10):
    top = [
        (half * math.cos(math.pi * k / steps), spring + half * math.sin(math.pi * k / steps)) for k in range(steps + 1)
    ]
    return [(-half, foot), (half, foot), *top]


def window(p, body, x, y):
    p.front("stone", arch(0.27, 0.62, 1.18), (x, y - 0.045, 0), 0.08, 0.01)
    for solid in (body, p.made[-1]):
        hole = kit.extrude("hole", arch(0.18, 0.74, 1.18), 0.6, loc=(x, y + 0.2 - 0.3 + 0.02, 0), mat=p.mat("dark"))
        kit.carve(solid, hole)
    p.box("trim", (x - 0.18, y + 0.02, 0.72), (x + 0.18, y + 0.14, 0.86))
    p.box("pale", (x - 0.31, y - 0.09, 0.56), (x + 0.31, y + 0.02, 0.65), 0.015)


def build(name, out, blend):
    kit.reset()
    p = kit.Parts(kit.Palette(name, COLOURS, rough=0.7), inside=kit.material("inside", base=COLOURS["dark"], rough=0.9))
    # the great hall in the middle, and the wings joined to it
    high, face = 2.4, 0.78
    middle = wall(p, -2.2, 2.2, face, 4.0, high + 0.2)
    hip(p, 0, 2.45, 0.1, 4.45, high + 0.35, 1.75, 6, 1.0)
    for s in (-1, 1):
        x0, x1 = sorted((s * 2.1, s * 3.3))
        wall(p, x0, x1, face + 0.04, 2.6, high - 0.1)
        lean_to(p, x0, x1, 0.42, 2.9, high - 0.04, 0.8, 4)
        x0, x1 = sorted((s * 3.12, s * 5.38))
        wing = wall(p, x0, x1, face, 2.75, high)
        hip(p, s * 4.25, 1.22, 0.42, 3.0, high + 0.06, 1.3, 4, 0.26)
        window(p, wing, s * 4.25, face)
        for x in (5.22, 3.28, 1.74):
            column(p, s * x, 0.52, high)
        for x in (4.75, 3.78, 2.75):
            bracket(p, s * x, face, high - 0.04)
    # the porch before it
    high, face = 2.3, -1.2
    porch = wall(p, -1.42, 1.42, face, 1.0, high)
    hip(p, 0, 1.5, -1.62, 1.2, high + 0.06, 1.35, 4, 0.52)
    for s in (-1, 1):
        column(p, s * 0.76, face - 0.05, high)
        bracket(p, s * 1.24, face, high - 0.04)
        p.box("column", *zip(*(sorted((s * 1.36, s * 1.45)), (face - 0.025, 0.5), (0.36, high - 0.42))))
    # the way in: an arch in a gold band, and a red carpet with gold edges
    p.front("gold", arch(WAY + 0.1, 0, 1.18), (0, face - 0.09, 0), 0.2, 0.015)
    for solid in list(p.made):
        if solid in (porch, middle, p.made[-1]) or solid.name.startswith("box"):
            box = [solid.matrix_basis @ v.co for v in solid.data.vertices]
            lo, hi = [[f(v[i] for v in box) for i in range(3)] for f in (min, max)]
            if lo[0] < WAY and hi[0] > -WAY and lo[1] < 0.2 and hi[1] > face - 0.2 and lo[2] < WAY_TOP:
                kit.carve(
                    solid, kit.extrude("hole", arch(WAY, -0.2, 1.18), 1.6, loc=(0, face + 0.5, 0), mat=p.mat("inside"))
                )
    p.box("trim", (-0.38, -1.95, 0), (0.38, face + 0.5, 0.022))
    for s in (-1, 1):
        a, b = sorted((s * 0.3, s * 0.36))
        p.box("ring", (a, -1.93, 0), (b, face + 0.5, 0.03))
    p.box("wall", (-0.3, -1.6, 0), (0.3, -1.3, 0.027))
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model], name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    build("battle_palace", out, blend)
