"""Slateport Harbor: the ferry terminal, white boards and portholes under a ribbed orange roof.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/slateport_harbor.py \
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/slateport_harbor.glb

Read off the Slateport tileset (0x295-0x2d7, seven tiles by six), whose sun stands in the north west:
the roof is one orange, drawn red on its front slope and dull on its right one because they face away
from the sun, and the lines across it are grooves. The entrance, its life ring and the band along
the wall's foot throw shadows, so they stand out; the blue spots on the band and the red stripe
over the door have none, so they are painted on. The portholes and the doorway are set back. The game never
opens a door here: it is a dark way in.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

NAME = "slateport_harbor"
COLOURS = {
    "roof": "#fab883",
    "groove": "#c5464f",
    "slate": "#5c6080",
    "eave": "#cc4a50",
    "wall": "#c3d1ea",
    "band": "#eef3f6",
    "spot": "#74bdf4",
    "base": "#a3b8de",
    "portal": "#b4c4e6",
    "grey": "#8a8a92",
    "red": "#e2685e",
    "white": "#f4f6fa",
    "navy": "#474f6e",
}
END, FRONT, BACK = 3.32, -1.3, 2.46  # the walls' faces
EAVE, DECK = 3.0, 3.8  # the heights of the roof's lower edge and of its flat top
LOW = (-3.47, 3.47, -1.44, 2.6)  # the roof's lower edge: x, x, front, back
HIGH = (-3.02, 3.02, -0.92, 2.08)  # and the flat top's
PORTAL = (0.98, 2.18)  # half its width, and its height
DOORWAY = (0.56, 1.72)
BAND = (0.62, 1.12)
PAINT = 0.008


def circle(r, n=20):
    return [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def roof(p):
    def ring(box, z):
        x0, x1, y0, y1 = box
        return [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]

    low, high = ring(LOW, EAVE), ring(HIGH, DECK)
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), *((i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4))]
    p.add(kit.from_pydata("roof", low + high, faces, p.mat("groove")))
    # sheets between the grooves, half a tile apart, running over the top and down the front and back
    thick, gap = 0.055, 0.045
    lines = [-3.5, *[-3 + 0.5 * i for i in range(13)], 3.5]
    for a, b in zip(lines, lines[1:]):
        a, b = a + gap, b - gap
        x0, x1 = max(a, HIGH[0]), min(b, HIGH[1])
        if x1 - x0 > 0.05:
            y0, y1 = HIGH[2], HIGH[3]
            p.plate("roof", [(x0, y0, DECK), (x1, y0, DECK), (x1, y1, DECK), (x0, y1, DECK)], thick, 0.015)
        for y_low, y_high in ((LOW[2], HIGH[2]), (LOW[3], HIGH[3])):

            def on(x, t):  # t: 0 at the lower edge, 1 at the top
                return (x, y_low + (y_high - y_low) * t, EAVE + (DECK - EAVE) * t)

            lean = LOW[1] - HIGH[1]
            low0, low1 = max(a, LOW[0] + 0.02), min(b, LOW[1] - 0.02)
            shape = [on(low0, 0), on(low1, 0)]

            def meets(x):  # how far up the hip the sheet's edge at x comes
                return min(1.0, (LOW[1] - abs(x)) / lean)

            right, left = meets(b), meets(a)
            if right > 0.02:
                shape.append(on(b, right) if right < 1 else on(b, 1))
            if right < 1 and left >= 1:
                shape.append(on(HIGH[1], 1))
            if left < 1 and right >= 1:
                shape.append(on(HIGH[0], 1))
            if left > 0.02:
                shape.append(on(a, left) if left < 1 else on(a, 1))
            if len(shape) > 2:
                p.plate("roof", shape if y_low < 0 else shape[::-1], thick, 0.015)
    for i, j in ((1, 2), (3, 0)):  # the two ends, a sheet each
        p.plate("roof", [low[i], low[j], high[j], high[i]], thick, 0.015)
    x0, x1, y0, y1 = LOW
    p.box("slate", (x0, y0, EAVE - 0.1), (x1, y1, EAVE + 0.035), 0.02)
    p.box("eave", (x0 - 0.03, y0 - 0.03, EAVE - 0.19), (x1 + 0.03, y1 + 0.03, EAVE - 0.09), 0.02)


def walls(p):
    shell = p.box("wall", (-END, FRONT, 0), (END, BACK, EAVE - 0.1))
    for x in (-1.5, 1.5):  # the portholes
        at = (x, FRONT, 1.84)
        p.recess([shell], "navy", circle(0.40), at, 0.06)
        p.recess([shell], "navy", circle(0.32), at, 0.12)
        p.front("glass", circle(0.325), (x, FRONT + 0.105, 1.84), 0.03)
    w, top = DOORWAY
    kit.cut(shell, (-w, FRONT - 0.5, -0.2), (w, FRONT + 1.0, top), p.mat("inside"))
    # boards: each stands out a little at its lower edge
    for x0, x1 in ((-END, -PORTAL[0]), (PORTAL[0], END)):
        for z0, z1 in ((1.12, 1.4), (2.3, 2.6), (2.6, EAVE - 0.12)):
            p.side("wall", [(FRONT - 0.035, z0), (FRONT + 0.02, z0), (FRONT + 0.02, z1), (FRONT - 0.005, z1)], x0, x1)
        band(p, x0, x1)
        p.box("base", (x0, FRONT - 0.04, 0), (x1, FRONT + 0.05, BAND[0] + 0.05), 0.015)
    for s in (-1, 1):
        x0, x1 = sorted((s * (END - 0.05), s * (END + 0.035)))
        p.box("base", (x0, FRONT, 0), (x1, BACK, BAND[0]), 0.015)
        p.box("band", (x0, FRONT, BAND[0]), (x1, BACK, BAND[1]), 0.015)
    p.box("base", (-END, BACK - 0.05, 0), (END, BACK + 0.035, BAND[0]), 0.015)
    p.box("band", (-END, BACK - 0.05, BAND[0]), (END, BACK + 0.035, BAND[1]), 0.015)


def band(p, x0, x1):
    """The white band with its stepped lower edge, over the blue foot of the wall, and its spots."""
    y, step, z0, z1 = FRONT - 0.075, 0.29, *BAND
    edge, x, low = [], x0, x0 > 0
    while x < x1 - 1e-6:
        to = min(x + step, x1)
        edge += [(x, z0 - 0.07 * low), (to, z0 - 0.07 * low)]
        x, low = to, not low
    p.front("band", [*edge, (x1, z1), (x0, z1)], (0, y, 0), 0.1)
    count = 9
    for i in range(count):
        x = x0 + (x1 - x0) * (i + 0.5) / count
        r, z = (0.055, 0.8) if i % 2 else (0.10, 0.93)
        p.plate("spot", [(x + u, y, z + v) for u, v in circle(r, 8)], PAINT, 0)


def entrance(p):
    half, tall = PORTAL
    w, top = DOORWAY
    y = FRONT - 0.17
    shape = [(-half, 0), (half, 0), (half, tall - 0.3), (half - 0.27, tall), (0.27 - half, tall), (-half, tall - 0.3)]
    frame = p.front("portal", shape, (0, y, 0), 0.4, 0.03)
    kit.cut(frame, (-w, y - 0.3, -0.2), (w, y + 0.6, top), p.mat("inside"))
    p.box("inside", (-w, y + 0.2, 0), (w, FRONT + 1.0, 0.02))
    p.box("grey", (-w + 0.1, y + 0.02, 0), (w - 0.1, y + 0.3, 0.03))
    p.plate(
        "red", [(-0.74, y, top + 0.1), (0.74, y, top + 0.1), (0.74, y, tall - 0.12), (-0.74, y, tall - 0.12)], PAINT, 0
    )
    for s in (-1, 1):
        for z in (0.55, 1.15):  # bolts
            for u, v in ((0.085, 0.03), (0.03, 0.085)):
                x = s * (half + w) / 2
                p.plate("grey", [(x - u, y, z - v), (x + u, y, z - v), (x + u, y, z + v), (x - u, y, z + v)], PAINT, 0)
    life_ring(p, y, top + 0.2)


def life_ring(p, y, z):
    """The life ring over the door, its middle at (y, z), in four red and four white parts."""
    n, big, thin = 24, 0.225, 0.085
    for k in range(8):
        verts, faces = [], []
        for i in range(4):
            a = 2 * math.pi * (k * 3 + i + 1.5) / n
            for j in range(8):
                b = 2 * math.pi * j / 8
                r = big + thin * math.cos(b)
                verts.append((r * math.cos(a), y - 0.05 + thin * math.sin(b), z + r * math.sin(a)))
        for i in range(3):
            faces += [(i * 8 + j, i * 8 + 8 + j, i * 8 + 8 + (j + 1) % 8, i * 8 + (j + 1) % 8) for j in range(8)]
        faces += [tuple(range(8)), tuple(range(31, 23, -1))]
        ob = kit.from_pydata("ring", verts, faces, p.mat("white" if k % 2 else "red"))
        kit._fix_normals(ob)
        p.add(ob, 50)
    p.front("grey", circle(0.1, 10), (0, y - 0.03, z), 0.05)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(
        kit.Palette(NAME, COLOURS, rough=0.65),
        glass=kit.material("glass", base="#6fb6ee", rough=0.2),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    walls(p)
    entrance(p)
    roof(p)
    kit.export([kit.join(p.take(), NAME)], NAME, out, blend)
