"""Lilycove's harbor: the ferry terminal, white boards under a corrugated orange roof.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/lilycove_harbor.py \
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/lilycove_harbor.glb

Read off the Lilycove tileset (0x348-0x35e, seven tiles by six), whose sun stands in the north west. The
roof is one orange: across it, each half tile goes from pale through orange to red, so it is a sheet
in round waves, and its front turns red where it bends down to the eaves, along a wavy line. The windows have a
pale edge on their right and lower side, so they are sunk in, like the way in. The entrance, its life
ring and the wall's foot stand out; the red stripe over the way in and the blue waves along the wall
have no shadow, so they are painted on. The game never opens a door here.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge.
"""

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "interior"), str(HERE)]
import kit  # noqa: E402
from slateport_harbor import life_ring  # noqa: E402

NAME = "lilycove_harbor"
COLOURS = {
    "roof": "#f29a6c",
    "eave": "#cd4152",
    "slate": "#5c6080",
    "wall": "#c3d1ea",
    "board": "#a3b8de",
    "band": "#eef3f6",
    "wave": "#74bdf4",
    "base": "#a3b8de",
    "portal": "#b4c4e6",
    "pale": "#eef3f6",
    "grey": "#8a8a92",
    "red": "#e2685e",
    "white": "#f4f6fa",
    "navy": "#414a6a",
}
END, FRONT, BACK = 3.36, -1.3, 2.4  # the walls' faces
EAVE = 2.95
MIDDLE = 0.55  # the ridge's y
SLOPE = [(2.02, 2.95), (1.66, 3.55), (1.54, 3.68), (1.38, 3.76), (0.7, 3.84), (0, 3.87)]  # from the ridge, and height
WAVE = (0.5, 0.085)  # how far apart the roof's waves are, and half their height
HALF = 3.47  # half the roof's length
PORTAL = (0.98, 2.1)  # half its width, and its height
DOORWAY = (0.55, 1.62)
BASE = 0.55
BAND = (0.78, 1.22)
WINDOW = (0.62, 1.55, 2.55)
PAINT = 0.008


def roof(p):
    """A corrugated sheet over the ridge from eave to eave, the same at the front and the back."""
    line = [(MIDDLE - y, z) for y, z in SLOPE] + [(MIDDLE + y, z) for y, z in SLOPE[-2::-1]]
    pitch, tall = WAVE
    steps = 8
    count = round(2 * HALF / pitch * steps)
    xs = [-HALF + 2 * HALF * i / count for i in range(count + 1)]
    normals = []
    for i in range(len(line)):
        (y0, z0), (y1, z1) = line[max(i - 1, 0)], line[min(i + 1, len(line) - 1)]
        n = math.hypot(y1 - y0, z1 - z0)
        normals.append((-(z1 - z0) / n, (y1 - y0) / n))
    verts = []
    for sheet in (0, -0.16):  # the sheet, and its flat underside
        for (y, z), (ny, nz) in zip(line, normals):
            for x in xs:
                off = sheet if sheet else tall * math.cos(2 * math.pi * x / pitch)
                verts.append((x, y + ny * off, z + nz * off))
    w, rows = len(xs), len(line)
    faces = []
    for r in range(rows - 1):
        for i in range(w - 1):
            a = r * w + i
            faces.append((a, a + 1, a + w + 1, a + w))
    under = rows * w
    faces += [(under + b, under + a, a, b) for a, b in zip(range(w - 1), range(1, w))]
    last = (rows - 1) * w
    faces += [(under + last + a, under + last + b, last + b, last + a) for a, b in zip(range(w - 1), range(1, w))]
    for r in range(rows - 1):
        a, b = r * w, (r + 1) * w
        faces += [(a, b, under + b, under + a), (b + w - 1, a + w - 1, under + a + w - 1, under + b + w - 1)]
        faces.append((under + a, under + b, under + b + w - 1, under + a + w - 1))
    p.add(kit.from_pydata("sheet", verts, faces, p.mat("roof")), 50)
    # the gable ends, and the board under the eaves
    gable = [(y * 0.96 + MIDDLE * 0.04, z - 0.14) for y, z in line]
    p.side("wall", [(gable[0][0], EAVE - 0.16), (gable[-1][0], EAVE - 0.16), *gable[::-1]], -END, END)
    y0, y1 = line[0][0], line[-1][0]
    p.box("slate", (-HALF + 0.03, y0 + 0.05, EAVE - 0.17), (HALF - 0.03, y1 - 0.05, EAVE - 0.05), 0.015)
    p.box("eave", (-HALF - 0.02, y0 + 0.02, EAVE - 0.25), (HALF + 0.02, y1 - 0.02, EAVE - 0.16), 0.02)


def walls(p):
    shell = p.box("wall", (-END, FRONT, 0), (END, BACK, EAVE - 0.16))
    w, z0, z1 = WINDOW
    for x in (-1.5, 1.5):
        p.recess([shell], "navy", kit.rounded_rect(w, z1 - z0, 0.01, 1), (x, FRONT, (z0 + z1) / 2), 0.15)
        p.box("glass", (x - w / 2, FRONT + 0.11, z0), (x + w / 2, FRONT + 0.16, z1))
        for a, b in ((z0, z0 + 0.06), (z0 + 0.42, z0 + 0.49), (z1 - 0.06, z1)):
            p.box("navy", (x - w / 2, FRONT + 0.05, a), (x + w / 2, FRONT + 0.12, b))
        for s in (-1, 1):
            u0, u1 = sorted((x + s * w / 2, x + s * (w / 2 - 0.07)))
            p.box("navy", (u0, FRONT + 0.046, z0), (u1, FRONT + 0.12, z1))
        p.box("pale", (x - w / 2 - 0.06, FRONT - 0.045, z0 - 0.09), (x + w / 2 + 0.06, FRONT + 0.05, z0), 0.012)
    d, top = DOORWAY
    kit.cut(shell, (-d, FRONT - 0.5, -0.2), (d, FRONT + 1.0, top), p.mat("inside"))
    for z, ends in ((1.72, (-END, -1.95, 1.95, END)), (2.36, (-END, -1.95, -1.05, 1.05, 1.95, END))):
        for x0, x1 in zip(ends[::2], ends[1::2]):  # the lines between the boards are painted
            q = [(x0, FRONT, z - 0.06), (x1, FRONT, z - 0.06), (x1, FRONT, z + 0.06), (x0, FRONT, z + 0.06)]
            p.plate("board", q, PAINT, 0)
    for x0, x1 in ((-END, -PORTAL[0]), (PORTAL[0], END)):
        waves(p, x0, x1)
        p.box("base", (x0, FRONT - 0.06, 0), (x1, FRONT + 0.05, BASE), 0.015)
    for s in (-1, 1):
        x0, x1 = sorted((s * (END - 0.05), s * (END + 0.05)))
        p.box("base", (x0, FRONT, 0), (x1, BACK, BASE), 0.015)
        x0, x1 = sorted((s * (END - 0.05), s * (END + PAINT)))
        p.box("band", (x0, FRONT, BAND[0]), (x1, BACK, BAND[1]))
    p.box("base", (-END, BACK - 0.05, 0), (END, BACK + 0.05, BASE), 0.015)


def waves(p, x0, x1):
    """The painted white band, with leaning blue dabs a quarter tile apart."""
    y, (z0, z1) = FRONT, BAND
    p.plate("band", [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], PAINT, 0)
    y -= PAINT
    count = round((x1 - x0) / 0.26)
    for i in range(count):
        x, m = x0 + (x1 - x0) * (i + 0.5) / count, (z0 + z1) / 2
        dab = [(-0.10, -0.12), (0.03, -0.12), (0.03, -0.03), (0.10, -0.03), (0.10, 0.12), (-0.03, 0.12), (-0.03, 0.04)]
        dab.append((-0.10, 0.04))
        p.front("wave", [(x + u, m + v) for u, v in dab], (0, y - PAINT, 0), PAINT * 1.5)


def entrance(p):
    half, tall = PORTAL
    w, top = DOORWAY
    y = FRONT - 0.17
    frame = p.front("portal", [(-half, 0), (half, 0), (half, tall), (-half, tall)], (0, y, 0), 0.4, 0.03)
    kit.cut(frame, (-w, y - 0.3, -0.2), (w, y + 0.6, top), p.mat("inside"))
    p.box("pale", (-half - 0.03, y - 0.03, tall - 0.02), (half + 0.03, FRONT + 0.05, tall + 0.07), 0.02)
    p.box("inside", (-w, y + 0.2, 0), (w, FRONT + 1.0, 0.02))
    p.box("grey", (-w + 0.1, y + 0.02, 0), (w - 0.1, y + 0.3, 0.03))
    z0, z1 = top + 0.12, tall - 0.12
    p.plate("red", [(-0.70, y, z0), (0.70, y, z0), (0.78, y, z1), (-0.78, y, z1)], PAINT, 0)
    life_ring(p, y, (z0 + z1) / 2)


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
