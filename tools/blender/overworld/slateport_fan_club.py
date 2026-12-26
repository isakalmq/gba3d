"""The Pokémon Fan Club of Slateport: a wooden clubhouse under a broad green roof, with a porch.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/slateport_fan_club.py \
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/slateport_fan_club.glb

Read off the Slateport tileset (0x240-0x262, five tiles by five), whose sun stands in the north west.
The roof is one green: its left side is pale and its front and right ones dark for the way they face.
The brown line under every course is the shadow of the one above, so the courses overlap. The top
is flat, laid in level boards, and slopes down to the eaves on all four sides. The
porch is a little roof of its own, as its pale left and dark right slope show, laid the same way,
and hollow: the dark under it is the way in, on two pale posts. The posts at the wall's corners are
round. The wall's corners are cut off, with a window in each. The game never opens a door here.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge; the porch's posts reach a little into the row in front.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402
from mathutils import Vector  # noqa: E402

NAME = "slateport_fan_club"
COLOURS = {
    "roof": "#93b650",
    "under": "#5f6a38",
    "ridge": "#b9c480",
    "wood": kit.wood("#a9822e"),
    "wall": "#cdb765",
    "stone": "#a2a2aa",
    "sill": "#e6d6a2",
    "slate": "#5c6080",
    "porch": kit.wood("#d2b76e"),
    "post": kit.wood("#d6d4ba"),
}
FRONT, BACK = -1.3, 1.64  # the walls' faces
CUT, END = 0.52, 2.3  # how far the corners are cut, and the end walls' faces
EAVE = 2.42
LOW = (2.47, -1.46, 1.8)  # the roof's lower edge: half its width, front, back
HIGH = (1.78, -0.86, 1.2)  # and the edge of its flat top
TOP = 3.1  # the height of the top
BOARDS, GAP, LEDGE = 7, 0.1, 0.05  # the top's boards, the dark gaps between them, and their thickness
COURSES, SHORT = 4, 0.32  # the slopes' courses, and the share of each left open below it
DOORWAY = (0.44, 1.62)
PORCH = (0.76, -1.86, 1.70, 2.24)  # half its width, its front, and the heights of its eaves and its ridge
PAINT = 0.008


def walls(p):
    c = CUT
    outline = [(c - END, FRONT), (END - c, FRONT), (END, FRONT + c), (END, BACK), (-END, BACK), (-END, FRONT + c)]
    shell = p.plan("wall", outline, 0, EAVE + 0.1)
    w, top = DOORWAY
    for x in (-1.12, 1.12):  # a row of three panes on either side of the porch
        window(p, shell, x, 0.92, 3)
    kit.cut(shell, (-w, FRONT - 0.5, -0.2), (w, FRONT + 1.0, top), p.mat("inside"))
    for s in (-1, 1):  # the cut corners: a pane in each, set back
        a, b = (s * (END - c), FRONT), (s * END, FRONT + c)
        turn = s * math.pi / 4
        x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        hole = kit.box("hole", (0.4, 0.2, 0.46), (0, 0, 0), p.mat("slate"))
        hole.rotation_euler.z, hole.location = turn, (x, y, 1.62)
        kit.carve(shell, hole)
        pane = kit.box("pane", (0.38, 0.03, 0.44), (0, 0, 0), p.mat("glass"))
        out = (s * math.sin(math.pi / 4), -math.cos(math.pi / 4))
        pane.rotation_euler.z, pane.location = turn, (x - out[0] * 0.08, y - out[1] * 0.08, 1.62)
        p.add(pane)
    # the stone foot is flush with the wall in the drawing: a skin over it
    n = len(outline)
    for i in range(n):
        a, b = outline[i], outline[(i + 1) % n]
        spans = [(a, (-w - 0.04, FRONT)), ((w + 0.04, FRONT), b)] if i == 0 else [(a, b)]
        for q0, q1 in spans:
            p.plate("stone", [(*q0, 0), (*q1, 0), (*q1, 0.58), (*q0, 0.58)], PAINT, 0)
    p.box("inside", (-w, FRONT - 0.03, 0), (w, FRONT + 1.0, 0.025))
    for s in (-1, 1):
        for x, y in ((END - c, FRONT + 0.02), (END - 0.02, FRONT + c)):
            p.lathe("wood", [(0, 0), (0.15, 0), (0.15, EAVE - 0.05), (0, EAVE - 0.05)], (s * x, y, 0), 14)
            p.lathe("slate", [(0, 0), (0.165, 0), (0.165, 0.07), (0, 0.07)], (s * x, y, 0), 14)


def window(p, shell, x, w, panes):
    z0, z1 = 1.38, 1.88
    p.recess([shell], "slate", kit.rounded_rect(w, z1 - z0, 0.01, 1), (x, FRONT, (z0 + z1) / 2), 0.1)
    p.box("glass", (x - w / 2, FRONT + 0.092, z0), (x + w / 2, FRONT + 0.12, z1))
    for i in range(panes + 1):
        u = x - w / 2 + w * i / panes
        p.box("slate", (u - 0.03, FRONT + 0.05, z0), (u + 0.03, FRONT + 0.1, z1))
    p.box("sill", (x - w / 2 - 0.05, FRONT - 0.05, z0 - 0.08), (x + w / 2 + 0.05, FRONT + 0.06, z0), 0.012)


def roof(p):
    """Flat on top, with a slope down to the eaves on every side, the same at the front and the back."""

    def ring(box, z):
        half, y0, y1 = box
        return [(-half, y0, z), (half, y0, z), (half, y1, z), (-half, y1, z)]

    low, high = ring(LOW, EAVE), ring(HIGH, TOP)
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), *((i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4))]
    bed = [(x, y, z - 0.03) for x, y, z in low + high]  # a little under the courses
    p.add(kit.from_pydata("roof", bed, faces, p.mat("under")))
    for i in range(4):
        j = (i + 1) % 4
        a, b, c, d = (Vector(q) for q in (high[i], high[j], low[j], low[i]))
        for k in range(COURSES):  # each stops short of the next, so that the dark between them shows from above
            s, t = k / COURSES, (k + 1 - (SHORT if k < COURSES - 1 else 0)) / COURSES
            p.courses("roof", (a.lerp(d, s), b.lerp(c, s), b.lerp(c, t), a.lerp(d, t)), 1, 0.1)
    # the top is level: boards along it, each with a dark gap in front, since a level lap throws no shadow
    half, y0, y1 = HIGH
    pitch = (y1 - y0) / BOARDS
    for i in range(BOARDS):
        y = y0 + pitch * i
        p.box("roof", (-half, y + GAP / 2, TOP - 0.06), (half, y + pitch - GAP / 2, TOP + LEDGE), 0.015)
    lift = (0, 0, 0.07)
    half, y0, y1 = LOW
    p.box("under", (-half, y0, EAVE - 0.14), (half, y1, EAVE - 0.01), 0.02)
    for i in range(4):  # caps along the hips and round the top
        for a, b in ((low[i], high[i]), (high[i], high[(i + 1) % 4])):
            p.add(kit.tube("hip", [tuple(u + v for u, v in zip(q, lift)) for q in (a, b)], 0.05, p.mat("roof"), 8))


def porch(p):
    half, front, eave, ridge = PORCH
    back = FRONT + 0.05
    thick = 0.09
    for s in (-1, 1):
        a = [(0, back, ridge), (0, front, ridge), (s * half, front, eave), (s * half, back, eave)]
        quad = (a[0], a[1], a[2], a[3]) if s > 0 else (a[1], a[0], a[3], a[2])
        p.courses("porch", quad, 4, 0.05)
        # the boards' underside, so that it is a roof with nothing below it
        verts = [(x, y, z) for x, y, z in a] + [(x, y, z - thick) for x, y, z in a]
        faces = [(0, 1, 2, 3), (7, 6, 5, 4), *((i, 4 + i, 4 + (i + 1) % 4, (i + 1) % 4) for i in range(4))]
        ob = kit.from_pydata("boards", verts, faces, p.mat("wood"))
        kit._fix_normals(ob)
        p.add(ob)
        x = s * (half - 0.2)
        p.box("post", (x - 0.075, front + 0.08, 0), (x + 0.075, front + 0.23, eave + 0.08), 0.02)
        x0, x1 = sorted((s * (half - 0.26), s * (half - 0.14)))
        p.box("wood", (x0, front + 0.05, eave - 0.02), (x1, back, eave + 0.09))
    p.box("porch", (-0.05, front - 0.02, ridge - 0.02), (0.05, back, ridge + 0.055), 0.02)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(
        kit.Palette(NAME, COLOURS, rough=0.75),
        glass=kit.glass("#8fc9fb"),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )
    walls(p)
    porch(p)
    roof(p)
    kit.export([kit.join(p.take(), NAME)], NAME, out, blend)
