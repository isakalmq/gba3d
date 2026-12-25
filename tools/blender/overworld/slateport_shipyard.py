"""Stern's Shipyard in Slateport: a big shed of grey planks under a ribbed roof with two skylights.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/slateport_shipyard.py \
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/slateport_shipyard.glb

Read off the Slateport tileset (0x290-0x2b4 and 0x298-0x302, eight tiles by seven), whose sun stands in
the north west. The roof is one grey, pale beyond the ridge where the sun is on it. The planks have a
pale upper edge and a shadow under the lower one, so each laps over the next, and the corner posts
are pale on the left and dark on the right, so they stand out. The skylights have no such edges
but the roof's shadow along their top: they are sunk in, dark glass with the roof's timbers behind
it. The doorway and the two slits under the eaves are dark holes. The game never opens a door here.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

NAME = "slateport_shipyard"
COLOURS = {
    "sheet": "#a9a3b0",
    "groove": "#62627c",
    "cap": "#c9c2d2",
    "ochre": "#c0a55e",
    "beam": "#8a6cae",
    "plank": "#b8aeb9",
    "post": "#cdbcc4",
    "slate": "#5c6080",
    "timber": "#62719c",
    "mat": "#7cc0a4",
}
END, FRONT, BACK = 3.8, -1.32, 3.34  # the walls' faces
RIDGE, EAVE, PITCH = 1.01, 3.0, 0.6
REACH = 2.44  # from the ridge to the eaves, the same on both sides
HALF = 3.97
TOP = EAVE + REACH * PITCH
SKYLIGHTS = ((-3.0, -2.0), (2.0, 3.0))
SKY_Y = (RIDGE - 1.2, RIDGE + 0.32)  # they reach over the ridge
DOOR_X, DOORWAY = -1.5, (0.48, 1.78)
GAP = 0.14  # between two planks
SLITS = ((0.02, 0.98), (2.02, 2.98))


def roof_z(y):
    return TOP - abs(y - RIDGE) * PITCH


def walls(p):
    gable = [(FRONT, 0), (BACK, 0), (BACK, roof_z(BACK) - 0.12), (RIDGE, TOP - 0.12), (FRONT, roof_z(FRONT) - 0.12)]
    shell = p.side("plank", gable, -END + 0.04, END - 0.04)
    w, top = DOORWAY
    x = DOOR_X
    # planks lapped over each other, broken by the doorway
    count, z1 = 5, EAVE - 0.12
    tall = z1 / count
    planks = []
    for i in range(count):
        z = i * tall
        profile = [
            (FRONT - 0.05, z),
            (FRONT + 0.02, z),
            (FRONT + 0.02, z + tall - GAP),
            (FRONT - 0.045, z + tall - GAP),
        ]
        planks.append(p.side("plank", profile, -END + 0.1, END - 0.1))
    # the dark gaps between them: the game's camera looks down past a lap's own shadow
    gaps = p.box("groove", (-END + 0.1, FRONT - 0.025, 0.05), (END - 0.1, FRONT + 0.02, (count - 1) * tall))
    for ob in [shell, gaps, *planks[:4]]:
        kit.cut(ob, (x - w, FRONT - 0.5, -0.2), (x + w, FRONT + 1.0, top), p.mat("inside"))
    for x0, x1 in SLITS:
        z = z1 - 0.52
        for ob in (shell, planks[-1]):
            hole = kit.box_minmax("hole", (x0, FRONT - 0.4, z), (x1, FRONT + 0.14, z + 0.2), p.mat("inside"))
            kit.carve(ob, hole)
        p.box("post", (x0 - 0.03, FRONT - 0.11, z - 0.07), (x1 + 0.03, FRONT + 0.03, z), 0.012)
    p.box("post", (x - w, FRONT - 0.07, top), (x + w, FRONT + 0.04, top + 0.09), 0.012)
    p.box("inside", (x - w, FRONT, 0), (x + w, FRONT + 1.0, 0.02))
    p.box("mat", (x - w + 0.1, FRONT - 0.05, 0), (x + w - 0.08, FRONT + 0.2, 0.03))
    for s in (-1, 1):
        x0, x1 = sorted((s * (END - 0.26), s * (END + 0.02)))
        p.box("post", (x0, FRONT - 0.13, 0), (x1, FRONT + 0.15, EAVE - 0.05), 0.025)
        p.box("post", (x0, BACK - 0.15, 0), (x1, BACK + 0.06, roof_z(BACK) - 0.15), 0.025)
        for i in range(6):  # the end walls' planks
            z = i * tall
            y0, y1 = FRONT + 0.1, BACK - 0.1
            face = s * (END - 0.04)
            outline = [(face, z), (face + s * 0.06, z), (face + s * 0.03, z + tall - GAP), (face, z + tall - GAP)]
            if i < 5:
                ob = p.front("plank", outline if s > 0 else outline[::-1], (0, y0, 0), y1 - y0)
                kit._fix_normals(ob)


def roof(p):
    front, back = RIDGE - REACH, RIDGE + REACH
    t = 0.12
    outline = [(front, EAVE - t), (RIDGE, TOP - t), (back, EAVE - t), (back, EAVE), (RIDGE, TOP), (front, EAVE)]
    bed = p.side("groove", outline, -HALF + 0.05, HALF - 0.05)
    y0, y1 = SKY_Y
    for x0, x1 in SKYLIGHTS:
        kit.carve(bed, kit.box_minmax("hole", (x0, y0, 2.0), (x1, y1, 6.0), p.mat("slate")))
        skylight(p, x0, x1)
    # sheets a quarter tile wide with a groove between, cut short at the skylights
    pitch, gap = 0.25, 0.026
    count = 30
    left = -count * pitch / 2
    for i in range(count):
        a, b = left + i * pitch + gap, left + (i + 1) * pitch - gap
        sky = any(x0 - 0.05 < (a + b) / 2 < x1 + 0.05 for x0, x1 in SKYLIGHTS)
        runs = [(front - 0.03, y0), (y1, back + 0.03)] if sky else [(front - 0.03, RIDGE), (RIDGE, back + 0.03)]
        for u, v in runs:
            quad = [(a, u, roof_z(u)), (b, u, roof_z(u)), (b, v, roof_z(v)), (a, v, roof_z(v))]
            p.plate("sheet", quad, 0.055, 0.016)
    # the ridge: caps over the sheets' ends
    edges = [-HALF + 0.19, *[0.5 * i - 3.5 for i in range(15)], HALF - 0.19]
    for x, to in zip(edges, edges[1:]):
        if any(x0 <= x < x1 for x0, x1 in SKYLIGHTS):
            continue
        shape = [(RIDGE - 0.17, roof_z(RIDGE - 0.17) + 0.03), (RIDGE + 0.17, roof_z(RIDGE + 0.17) + 0.03)]
        shape += [
            (RIDGE + 0.17, roof_z(RIDGE + 0.17) + 0.1),
            (RIDGE, TOP + 0.13),
            (RIDGE - 0.17, roof_z(RIDGE - 0.17) + 0.1),
        ]
        p.side("cap", shape, x + 0.015, to - 0.015)
    for s in (-1, 1):  # ochre boards along the gables' edges
        edge = [
            (front - 0.04, EAVE - 0.24),
            (RIDGE, TOP - 0.24),
            (back + 0.04, EAVE - 0.24),
            (back + 0.04, EAVE + 0.11),
        ]
        edge += [(RIDGE, TOP + 0.11), (front - 0.04, EAVE + 0.11)]
        x0, x1 = sorted((s * HALF, s * (HALF - 0.2)))
        p.side("ochre", edge, x0, x1, 0.02)
    # under the eave: the board the sheets end on, with its lower edge
    p.box("ochre", (-HALF + 0.03, front - 0.02, EAVE - 0.15), (HALF - 0.03, front + 0.1, EAVE - 0.01), 0.012)
    p.box("beam", (-HALF + 0.03, front + 0.01, EAVE - 0.22), (HALF - 0.03, front + 0.11, EAVE - 0.15), 0.012)
    p.box("ochre", (-HALF + 0.03, back - 0.1, EAVE - 0.2), (HALF - 0.03, back + 0.02, EAVE - 0.01), 0.012)


def skylight(p, x0, x1):
    """Dark glass a little below the roof's face, with the timbers of the roof seen in it."""
    y0, y1 = SKY_Y

    def quad(colour, a, b, u, v, sink, thick):
        if u < RIDGE < v:  # bent over the ridge
            quad(colour, a, b, u, RIDGE, sink, thick)
            u = RIDGE
        points = [
            (a, u, roof_z(u) - sink),
            (b, u, roof_z(u) - sink),
            (b, v, roof_z(v) - sink),
            (a, v, roof_z(v) - sink),
        ]
        p.plate(colour, points, thick, 0)

    quad("glass", x0, x1, y0, y1, 0.13, 0.02)
    for x in (x0 + 0.2, x0 + 0.7):  # two trusses, each two rails with rungs between
        for off in (0.0, 0.13):
            quad("timber", x + off - 0.018, x + off + 0.018, y0 + 0.03, y1 - 0.03, 0.105, 0.006)
        for k in range(5):
            y = y0 + 0.16 + 0.24 * k
            quad("timber", x, x + 0.13, y - 0.02, y + 0.02, 0.105, 0.005)
    for x in (x0 + 0.02, x1 - 0.02):
        quad("groove", x - 0.03, x + 0.03, y0, y1, 0.1, 0.12)
    quad("cap", x0 - 0.04, x1 + 0.04, y1 - 0.02, y1 + 0.07, 0, 0.085)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(
        kit.Palette(NAME, COLOURS, rough=0.7),
        glass=kit.material("glass", base="#343f74", rough=0.2),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    walls(p)
    roof(p)
    kit.export([kit.join(p.take(), NAME)], NAME, out, blend)
