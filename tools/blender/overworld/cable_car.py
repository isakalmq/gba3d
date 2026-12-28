"""The cable car up Mt. Chimney: its stations on Route 112 and on the mountain, the pylons and the cable.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/cable_car.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/cable_car_station.glb and cable_car.glb, a kit of a `pylon` and a `cable`.

Read off the Lavaridge tileset (0x220-0x265), 16 px a tile, whose sun stands in the north west:

- The station is one shape run north to south: a roof with a short slope on the west, a level top, and
  a long slope on the east that comes down to the ground. Its three oranges are the light, and the dark lines
  half a tile apart are the seams of its sheets. The front is the end of that shape, under the roof's edge.
- The two dark panes in the long slope have their lit side on the lower right: they are sunk into the roof.
- The way in is open, two tiles wide, in a frame that stands out of the wall. The plate over it is blank.
  The pale band at the foot of the windows is a reflection.
- A pylon is a wide tube with a narrower one in it and a rounded head across the cable's way.

Heights are drawn as deep as the ground is, which the other buildings are taller than: UP makes up for it.

Units are tiles and the front faces -Y. The station's origin is on the ground in the middle of its six
columns, one and a half tiles north of its southern edge, and a pylon's in the middle of its foot. The
cable lies along x from 0 to 1, and is drawn out from one end to the other. Where it is fastened (CABLE,
and SLEEVE on the station) is in object_types.json too.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "roof": "#e69452",
    "seam": "#cd8145",
    "edge": "#4a5478",
    "wall": "#efe9e8",
    "siding": "#cbcb9b",
    "groove": "#b4ac73",
    "plinth": "#b4ac73",
    "frame": "#62667f",
    "plate": "#f6f3f3",
}
PYLON = {
    "tube": kit.painted_metal("#73bdee"),
    "head": kit.painted_metal("#8bcdf6"),
    "joint": kit.painted_metal("#4f7fae"),
    "cable": "#b9b9a2",
}
UP = 1.5 / 16  # a pixel of height, in tiles
CABLE = 3.05  # how high over a pylon's foot the cable hangs
SLEEVE = (-2.8, -0.3)  # where it goes into the station, at the same height
# The roof's outline (x, z), and where it starts and ends
ROOF = [(-3.0, 28 * UP), (-2.56, 36 * UP), (0.56, 36 * UP), (2.5, 4 * UP)]
FRONT, BACK, THICK = -1.5, 1.35, 0.15
WALL = -1.36  # the front wall, behind the roof's edge
DOOR, DOOR_TOP = (-2.0, 0.0), 1.62
PORTAL, PORTAL_TOP = (-2.31, 0.31), 23 * UP
WINDOWS, WINDOW = ((-1.84, -1.05), (-0.95, -0.16)), (2.31, 2.86)
PANES = ((-0.94, -0.375), (0.06, 0.625))  # the skylights, from y to y


def inner(line, by):
    """The roof's outline moved in by `by`, square to each of its slopes."""
    moved = []
    for (ax, az), (bx, bz) in zip(line, line[1:]):
        size = math.hypot(bx - ax, bz - az)
        nx, nz = (bz - az) / size * by, -(bx - ax) / size * by
        moved.append(((ax + nx, az + nz), (bx + nx, bz + nz)))
    out = [moved[0][0]]
    for (a, b), (c, d) in zip(moved, moved[1:]):
        ux, uz, vx, vz = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
        t = ((c[0] - a[0]) * vz - (c[1] - a[1]) * vx) / (ux * vz - uz * vx)
        out.append((a[0] + ux * t, a[1] + uz * t))
    return [*out, moved[-1][1]]


def on_roof(x, out):
    """The point (x, z) of the roof's outline at `x`, moved `out` of it."""
    for (ax, az), (bx, bz) in zip(ROOF, ROOF[1:]):
        if x <= bx:
            size, t = math.hypot(bx - ax, bz - az), (x - ax) / (bx - ax)
            return (x - (bz - az) / size * out, az + (bz - az) * t + (bx - ax) / size * out)
    raise ValueError(x)


def across(p, colour, x0, x1, y0, y1, low, high, bevel=0.0):
    """A slab on the roof from x0 to x1, its faces `low` and `high` over the roof's."""
    outline = [on_roof(x0, low), on_roof(x1, low), on_roof(x1, high), on_roof(x0, high)]
    return p.front(colour, outline, (0, y0, 0), y1 - y0, bevel)


def roof(p):
    under = inner(ROOF, THICK)
    sheet = p.front("roof", [*ROOF[::-1], *under], (0, FRONT, 0), BACK - FRONT)
    edge = inner(ROOF, -0.02)
    for y0, y1 in ((FRONT - 0.03, FRONT + 0.05), (BACK - 0.05, BACK + 0.03)):
        p.front("edge", [*edge[::-1], *inner(ROOF, THICK + 0.03)], (0, y0, 0), y1 - y0, 0.012)
    hole = kit.Parts(p.palette)
    for y0, y1 in PANES:
        kit.carve(sheet, across(hole, "edge", 1.06, 1.44, y0, y1, -0.1, 0.2))
        across(p, "dark_glass", 1.05, 1.45, y0 - 0.01, y1 + 0.01, -0.13, -0.09)
        rim, high = 0.05, 0.03
        across(p, "edge", 1.06 - rim, 1.06, y0 - rim, y1 + rim, -0.05, high)
        across(p, "edge", 1.44, 1.44 + rim, y0 - rim, y1 + rim, -0.05, high)
        for y in (y0 - rim, y1):
            across(p, "edge", 1.06, 1.44, y, y + rim, -0.05, high)
    for k in range(10):
        x = -2.5 + 0.5 * k
        if x in (-2.5, 0.5):  # where the roof folds
            continue
        across(p, "seam", x - 0.022, x + 0.022, FRONT + 0.05, BACK - 0.05, -0.02, 0.028)
    # what the cable goes through, in the short slope
    x, y = SLEEVE
    p.box("edge", (x - 0.12, y - 0.15, CABLE - 0.13), (x + 0.4, y + 0.15, CABLE + 0.13), 0.03)


def front(p):
    under = inner(ROOF, THICK - 0.03)
    left, right = -2.86, 2.42
    body = p.front(
        "wall",
        [(left, -0.1), (right, -0.1), (right, under[3][1]), *under[2:0:-1], (left, under[0][1])],
        (0, WALL, 0),
        BACK - 0.08 - WALL,
    )

    def edge_at(z):
        """How far east the wall is seen at height z: up to the roof's slope."""
        (ax, az), (bx, bz) = under[2], under[3]
        return ax + (az - z) / (az - bz) * (bx - ax)

    # the boards over the way in, a line between two
    band, top = PORTAL_TOP, under[1][1]
    rows = [band + (top - band) * k / 4 for k in range(5)]
    west = [left if z <= under[0][1] else left + (z - under[0][1]) * 0.56 for z in rows]
    siding = []
    for z0, z1, w0, w1 in zip(rows, rows[1:], west, west[1:]):
        shape = [(w0, z0), (edge_at(z0), z0), (edge_at(z1 - 0.02), z1 - 0.02), (w1, z1 - 0.02)]
        siding.append(p.front("siding", shape, (0, WALL - 0.035, 0), 0.05, 0.006))
    p.front(
        "groove",
        [(left, band), (edge_at(band), band), (edge_at(top), top), (west[-1], top)],
        (0, WALL - 0.015, 0),
        0.03,
    )
    grooves = p.made[-1]
    p.box("frame", (left, WALL - 0.06, band - 0.05), (edge_at(band), WALL + 0.02, band + 0.015), 0.01)
    low, high = WINDOW
    for x0, x1 in WINDOWS:
        for solid in (*siding, grooves, body):
            kit.cut(solid, (x0, WALL - 0.2, low), (x1, WALL + 0.09, high), p.mat("frame"))
        p.box("glass", (x0 - 0.01, WALL + 0.07, low - 0.01), (x1 + 0.01, WALL + 0.1, high + 0.01))
        rim = 0.045
        for a, b, c, d in (
            (x0 - rim, x0, low - rim, high + rim),
            (x1, x1 + rim, low - rim, high + rim),
            (x0, x1, low - rim, low),
            (x0, x1, high, high + rim),
        ):
            p.box("frame", (a, WALL - 0.06, c), (b, WALL + 0.02, d), 0.008)
    # the foot of the wall
    foot = 7 * UP
    p.front(
        "plinth",
        [(left - 0.03, -0.1), (right, -0.1), (edge_at(foot), foot), (left - 0.03, foot)],
        (0, WALL - 0.04, 0),
        0.08,
        0.012,
    )
    p.front(
        "edge",
        [(left - 0.05, -0.1), (right, -0.1), (edge_at(0.14), 0.14), (left - 0.05, 0.14)],
        (0, WALL - 0.07, 0),
        0.08,
        0.012,
    )
    # the way in
    (x0, x1), (a, b) = DOOR, PORTAL
    out = WALL - 0.12
    portal = p.box("siding", (a, out, -0.1), (b, WALL + 0.1, PORTAL_TOP + 0.03))
    for solid in (portal, body, *p.made[-3:-1]):
        kit.cut(solid, (x0, out - 0.2, 0.02), (x1, WALL + 1.1, DOOR_TOP), p.mat("inside"))
    kit.add_bevel(portal, 0.018, 1)
    for s0, s1 in ((x0 - 0.05, x0), (x1, x1 + 0.05)):
        p.box("frame", (s0, out - 0.02, 0), (s1, out + 0.1, DOOR_TOP + 0.05), 0.008)
    p.box("frame", (x0, out - 0.02, DOOR_TOP), (x1, out + 0.1, DOOR_TOP + 0.05), 0.008)
    p.box("plate", (-1.5, out - 0.025, 18.9 * UP), (-0.5, out + 0.05, 22 * UP), 0.012)


def pylon(p):
    p.lathe("tube", [(0, -0.3), (0.235, -0.3), (0.235, 1.15), (0.2, 1.21), (0.165, 1.22), (0.165, CABLE), (0, CABLE)])
    for z, r in ((0.06, 0.25), (1.14, 0.25), (1.75, 0.18), (2.35, 0.18)):
        p.lathe("joint", [(0, z), (r, z), (r, z + 0.05), (0, z + 0.05)])
    # the head: a round bar across, its ends rounded, with a flat plate under it
    half, r = 0.44, 0.17
    bends = [(half - r + r * math.sin(a), r * math.cos(a)) for a in (math.pi / 2 * k / 5 for k in range(6))]
    profile = [(0, -half), *[(x, -z) for z, x in bends[::-1][1:]], *[(x, z) for z, x in bends[:-1]], (0, half)]
    head = p.lathe("head", profile, (0, 0, 0), 20, 60)
    head.rotation_euler.y = math.pi / 2
    head.location.z = CABLE + 0.02
    kit.apply_transforms(head)
    mesh = kit.join(p.take(), "pylon")
    kit.apply_transforms(mesh)
    return mesh


def cable(p):
    ring = [(0.055 * math.cos(a), 0.055 * math.sin(a)) for a in (math.tau * k / 8 for k in range(8))]
    verts = [(x, y, z) for x in (0, 1) for y, z in ring]
    sides = [(i, (i + 1) % 8, 8 + (i + 1) % 8, 8 + i) for i in range(8)]
    ends = [tuple(range(7, -1, -1)), tuple(range(8, 16))]
    mesh = kit.from_pydata("cable", verts, sides + ends, p.mat("cable"))
    kit.smooth(mesh, 60)
    return mesh


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(
        kit.Palette("cable_car_station", COLOURS, rough=0.75),
        glass=kit.glass("#94b4de"),
        dark_glass=kit.glass("#46557f"),
        inside=kit.material("inside", kit.DOOR_INSIDE, 0.9),
    )
    front(p)
    roof(p)
    station = kit.join(p.take(), "cable_car_station")
    kit.apply_transforms(station)
    kit.export([station], "cable_car_station", out, blend)
    kit.reset()
    p = kit.Parts(kit.Palette("cable_car", PYLON, rough=0.6))
    kit.export([pylon(p), cable(p)], "cable_car", out, blend)


main()
