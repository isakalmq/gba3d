"""The Battle Tent of Verdanturf, Slateport and Fallarbor: a round hall under an orange canopy.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/battle_tent.py \
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/battle_tent.glb. What the sprite shows (5x5 tiles; Mauville
0x3b2-0x3d6 and the same drawing in the Slateport and Fallarbor tilesets):

  the hall    a squat dome with broad shoulders in three puffed bands, pale, blue and white,
              on a grey eight-sided plinth, and a wide blue top with a flat white cap
  the canopy  one orange shell round the dome with openings cut out of it, all of one colour: the
              sprite's other shades are light and shadow. The shell is the side view of a beam
              spun round the hall (a revolve): a thick foot, a step, and one thickness from there
              to its flat end at the blue top. The openings leave three pairs of legs, left, right
              and behind, each joined beside the blue top, and two short legs in front, joined to
              nothing, that end on the porch. A leg has flat sides and sharp edges; at the top the
              edges are round, so that a beam is a D on its back there
  the porch   a grey slab with a white edge on two red pillars, striped white, whose inner
              sides slant in to the doors, and the tents' crest in front of the slab

Units are tiles and the front faces -Y. The origin is the middle of the 5x5 footprint at ground
level, with the door in the third column of the bottom row.
"""

import math
import sys
from pathlib import Path

import bmesh
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "navy": "#474f6e",
    "slate": "#6b6b80",
    "steel": "#94949e",
    "white": "#f8f9fb",
    "pale": "#bccbe8",
    "blue": "#5caaf0",
    "coral": "#e2705f",
    "red": "#cc4152",
    "amber": "#f0946c",
    "cloth": "#ee9473",  # the middle one of the sprite's shades, which are its light and shadow
}
CENTRE = -0.08  # the hall stands a little south of the footprint's middle, close to the porch
RADIUS = 1.95
WHITE = (1.42, 2.74)  # where the dome's white band starts, and where it would close
FRONT, DOOR_Y, WALL_TOP, ROOF_TOP = -2.42, -2.08, 1.86, 2.16
DOORWAY = (0.5, 1.7)  # half its width, and its height
CREST = 0.92  # the crest's size
INSIDE = 1.0  # how far the dark behind the doors goes in

parts = []
palette = None


def box(colour, lo, hi, bevel=0.012, segments=1):
    parts.append(kit.box_minmax("box", lo, hi, palette[colour], bevel, segments))
    return parts[-1]


def lerp(a, b, t):
    return a + (b - a) * t


# -- the hall ------------------------------------------------------------------------------
def radius_at(z):
    """The white band's radius at height z: full at the shoulder, closing fast near the top."""
    t = min(1.0, max(0.0, (z - WHITE[0]) / (WHITE[1] - WHITE[0])))
    return RADIUS * (1 - t**2.8) ** 0.46


def puff(r, z0, z1, bulge, n=5):
    """A band's profile, swelling by `bulge` between its two seams."""
    return [(r - bulge + bulge * math.sin(math.pi * i / n) ** 0.6, lerp(z0, z1, i / n)) for i in range(n + 1)]


def hall(inside):
    solids = []

    def lathe(colour, profile, segments=48, angle=40):
        ob = kit.lathe("hall", profile, loc=(0, CENTRE, 0), mat=palette[colour], segments=segments)
        kit.smooth(ob, angle)
        solids.append(ob)
        return ob

    plinth = lathe("slate", [(0, 0), (2.42, 0), (2.42, 0.1), (0, 0.1)], 8, 1)
    top = lathe("steel", [(0, 0.05), (2.38, 0.05), (2.38, 0.17), (0, 0.17)], 8, 1)
    for ob in (plinth, top):  # a flat side to the front, not a corner
        ob.rotation_euler.z = math.pi / 8
    # a dark core shows in the seams between the bands
    core = [(1.88, 0.1), (1.88, 1.42), *((radius_at(z) - 0.08, z) for z in (1.6, 1.9, 2.2, 2.45))]
    lathe("navy", [(0, 0.1), *core, (0, 2.45)])
    lathe("pale", [(0, 0.12), *puff(1.99, 0.12, 0.68, 0.07), (0, 0.68)])
    lathe("blue", [(0, 0.73), *puff(2.01, 0.73, 1.4, 0.08), (0, 1.4)])
    zs = [WHITE[0] + 0.03 + i * 1.13 / 12 for i in range(13)]
    lathe("white", [(0, zs[0]), (RADIUS - 0.09, zs[0]), *((radius_at(z), z) for z in zs[1:]), (0, zs[-1])])
    # The doorway goes through all of them. Their own cut faces would lie on top of each other,
    # so they are dropped for one lining: the sides, the back and the ceiling, facing in.
    w, y0, y1, height = 0.47, DOOR_Y, DOOR_Y + INSIDE, DOORWAY[1]
    for ob in solids:
        kit.apply_transforms(ob)
        half = 0.9 if ob in (plinth, top) else w  # the plinth also stops short of the pillars
        kit.cut(ob, (-half, FRONT, -0.2), (half, y1, height), inside)
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        slot = ob.data.materials.find(inside.name)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index == slot], context="FACES")
        bm.to_mesh(ob.data)
        bm.free()
    parts.extend(solids)
    corners = [(x, y, z) for x in (-w, w) for y in (y0, y1) for z in (0, height)]
    parts.append(kit.from_pydata("lining", corners, [(0, 2, 3, 1), (2, 6, 7, 3), (6, 4, 5, 7), (1, 3, 7, 5)], inside))
    # the wide blue top: a rolled edge, a pale ring round it, and the flat white cap
    ring = [(0, 2.4), (1.2, 2.4), (1.27, 2.47), (1.24, 2.56), (1.1, 2.6), (0, 2.6)]
    disc = [(0, 2.45), (1.1, 2.45), (1.17, 2.54), (1.17, 2.62), (1.1, 2.72), (0.9, 2.81), (0.62, 2.87), (0, 2.88)]
    rim = [(0, 2.8), (0.55, 2.8), (0.55, 2.92), (0.52, 2.94), (0, 2.94)]
    cap = [(0, 2.85), (0.49, 2.85), (0.49, 2.95), (0.4, 2.985), (0.2, 3.005), (0, 3.01)]
    for colour, profile in (("pale", ring), ("blue", disc), ("steel", rim), ("white", cap)):
        # squeezed front to back, as the sprite draws it, so the dome shows before and behind it
        ob = kit.lathe("top", profile, loc=(0, CENTRE + 0.12, 0), mat=palette[colour], segments=48)
        ob.scale.y = 0.78
        kit.smooth(ob, 50)
        parts.append(ob)


# -- the canopy ----------------------------------------------------------------------------
# The side view of a beam, (radius, height) from the ground to the top. The shell is this line
# spun round the hall.
SIDE_VIEW = [(2.6, 0), (2.6, 1.2), (2.47, 1.33), (2.38, 1.49), (2.33, 1.7), (2.31, 1.92), (2.25, 2.17)]
SIDE_VIEW += [(2.13, 2.42), (1.95, 2.62), (1.72, 2.77), (1.45, 2.88), (1.2, 2.93), (0.8, 2.94)]
HALF = 0.25  # half a leg's width
TOP = 1.04  # the shell's edge at the blue top
OPENING = 1.55  # how near the axis an opening between two legs comes
ROUND = (2.3, 2.75, 0.18)  # the heights between which the edges turn round, and how tall the D is
ACROSS = [math.pi * i / 8 for i in range(9)]  # the points across a beam, as angles of the D


def curve(points, n):
    """A smooth line through the points (Catmull-Rom), `n` steps to a stretch."""
    points = [np.array(p, float) for p in points]
    points = [2 * points[0] - points[1], *points, 2 * points[-1] - points[-2]]
    line = []
    for a, b, c, d in zip(points, points[1:], points[2:], points[3:], strict=False):
        for t in (i / n for i in range(n)):
            line.append(b + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a))))
    return [*line, points[-2]]


LINE = [SIDE_VIEW[0], *curve(SIDE_VIEW[1:], 3)]


def shell(r):
    """The shell's height at radius r, above the foot's upright side."""
    return float(np.interp(-r, [-p[0] for p in LINE[1:]], [p[1] for p in LINE[1:]]))


def inside(z):
    """Where a beam ends out of sight in the hall, below height z on the shell."""
    return float(np.interp(z, [0, 1.92, 2.94], [0, 1.6, 2.16]))


# Below, a point in plan is (ahead, sideways) from the hall's axis, and a row is the points across
# a beam from its outer side, which ends by the blue top, to its inner one, by the opening.
def rounded(row):
    """The row's points, (ahead, sideways, height) on the shell, with its edges taken down to a D
    lying on its back near the top."""
    made = []
    for (u, v, z), a in zip(row, ACROSS, strict=True):
        r = math.hypot(u, v)
        t = min(1, max(0, (z - ROUND[0]) / (ROUND[1] - ROUND[0])))
        drop = t * t * (3 - 2 * t) * ROUND[2] * (1 - math.sin(a))
        slope = (shell(r - 0.02) - shell(r + 0.02)) / 0.04
        flat = math.hypot(slope, 1)  # the drop goes straight into the shell
        made.append((u - drop * slope / flat * u / r, v - drop * slope / flat * v / r, z - drop / flat))
    return made


def leg_row(r, z, angle, middle=0.0):
    """The row where a leg crosses radius r. The leg runs out at `angle`, with flat sides, along
    a line that passes the axis at `middle`."""
    out, side = (math.cos(angle), math.sin(angle)), (-math.sin(angle), math.cos(angle))

    def at(radius, w, height):
        far = math.sqrt(radius**2 - w**2)
        return (out[0] * far + side[0] * w, out[1] * far + side[1] * w, height)

    ways = [middle + HALF * math.cos(a) for a in ACROSS]
    deep = min(1.75, r)
    return [at(deep, ways[0], inside(z)), *rounded([at(r, w, z) for w in ways]), at(deep, ways[-1], inside(z))]


def outline(angle, start, line, r, corner, n=13):
    """One side of a beam in plan, `n` points: from radius `start` in along a leg's side, `line`
    beside the leg's middle, round a corner, and at radius r round the axis to straight ahead."""
    out, side = np.array([math.cos(angle), math.sin(angle)]), np.array([-math.sin(angle), math.cos(angle)])
    w = line - corner
    centre = out * math.sqrt((r + corner) ** 2 - w**2) + side * w
    bend = math.atan2(centre[1], centre[0])
    path = [out * math.sqrt(start**2 - line**2) + side * line]
    for a in np.linspace(angle + math.pi / 2, bend + math.pi, 7):
        path.append(centre + corner * np.array([math.cos(a), math.sin(a)]))
    path += [r * np.array([math.cos(a), math.sin(a)]) for a in np.linspace(bend, 0, 9)[1:]]
    way = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    return [[float(np.interp(w, way, [p[k] for p in path])) for k in (0, 1)] for w in np.linspace(0, way[-1], n)]


def mirrored(rows):
    return [[(u, -v, z) for u, v, z in row] for row in rows]


def beam(rows, middle):
    """The solid through rows, with `middle` degrees round from the front straight ahead."""
    a = math.radians(middle)
    verts = [
        (u * math.sin(a) + v * math.cos(a), CENTRE - u * math.cos(a) + v * math.sin(a), z)
        for row in rows
        for u, v, z in row
    ]
    n, k = len(rows), len(rows[0])
    faces = [tuple(range(k)), tuple(range((n - 1) * k, n * k))]
    for i in range(n - 1):
        faces += [(i * k + j, i * k + (j + 1) % k, (i + 1) * k + (j + 1) % k, (i + 1) * k + j) for j in range(k)]
    ob = kit.from_pydata("beam", verts, faces, palette["cloth"])
    kit._fix_normals(ob)
    kit.smooth(ob, 30)
    parts.append(ob)


def pair(middle, spread):
    """Two legs, `spread` degrees to either side of `middle`, joined beside the blue top."""
    angle, start = math.radians(spread), 1.72  # the radius where the legs' sides start to turn
    rows = [leg_row(r, z, angle) for r, z in LINE if r > start + 0.03]
    by_top = outline(angle, start, HALF, TOP, 0.2)
    by_opening = outline(angle, start, -HALF, OPENING, 0.2)
    for p, q in zip(by_top, by_opening, strict=True):
        points = [[lerp(p[k], q[k], (1 - math.cos(a)) / 2) for k in (0, 1)] for a in ACROSS]
        row = [(u, v, shell(math.hypot(u, v))) for u, v in points]
        rows.append([(*p, inside(row[0][2])), *rounded(row), (*q, inside(row[-1][2]))])
    beam([*rows, *mirrored(rows[-2::-1])], middle)


def front():
    """The two in front, cut off by the porch and at the edge of the blue top, where they end
    round."""
    angle, middle, end, nose = math.radians(13), 0.21, 0.88, 0.14
    line = [(r, z) for r, z in LINE if z > 2 and r > end + nose]
    for a in (0.4, 0.8, 1.2, math.pi / 2):
        r = end + nose * (1 - math.sin(a))
        line.append((r, shell(r) - nose * (1 - math.cos(a))))
    rows = [leg_row(r, z, angle, middle) for r, z in line]
    beam(rows, 0)
    beam(mirrored(rows), 0)


def canopy():
    pair(88, 26)
    pair(-88, 26)
    pair(180, 30)
    front()


# -- the porch -----------------------------------------------------------------------------
def porch():
    w, top = DOORWAY
    stripes = (  # each pillar's bands from the ground: red, amber, white, amber, white, amber, coral, red
        ("red", 0.0, 0.07),
        ("amber", 0.07, 0.22),
        ("white", 0.22, 0.5),
        ("amber", 0.5, 0.66),
        ("white", 0.66, 0.94),
        ("amber", 0.94, 1.24),
        ("coral", 1.24, 1.64),
        ("red", 1.64, WALL_TOP),
    )
    for s in (-1, 1):
        # seen from above: the front, the outer side, and an inner side that slants to the doors
        plan = [(0.77, FRONT), (1.11, FRONT), (1.11, -1.2), (0.6, -1.2), (0.6, DOOR_Y - 0.04)]
        plan = [(s * x, y) for x, y in (plan if s > 0 else reversed(plan))]
        for colour, z0, z1 in stripes:
            parts.append(kit.extrude("pillar", plan, z1 - z0, plane="XY", loc=(0, 0, z0), mat=palette[colour]))
        for x0, x1 in ((0.73, 0.8), (1.07, 1.14)):  # the red edges of its front
            a, b = sorted((s * x0, s * x1))
            box("red", (a, FRONT - 0.03, 0), (b, FRONT + 0.05, WALL_TOP), 0.01)
        a, b = sorted((s * 0.62, s * w))
        box("slate", (a, DOOR_Y - 0.03, 0), (b, -1.2, WALL_TOP), 0)
        a, b = sorted((s * w, s * 0.455))
        box("red", (a, DOOR_Y - 0.015, 0), (b, DOOR_Y + 0.06, top), 0)
    box("red", (-0.64, DOOR_Y - 0.05, top + 0.05), (0.64, -1.2, WALL_TOP), 0)
    box("navy", (-0.6, DOOR_Y - 0.035, top - 0.005), (0.6, DOOR_Y + 0.1, top + 0.055), 0)
    box("white", (-0.72, FRONT - 0.04, 0), (0.72, DOOR_Y - 0.03, 0.05), 0.015)
    box("slate", (-0.6, DOOR_Y - 0.03, 0), (0.6, DOOR_Y + INSIDE, 0.035), 0)
    # the slab over it: grey, with a white edge along its top
    box("steel", (-1.17, FRONT - 0.03, WALL_TOP), (1.17, -1.3, ROOF_TOP), 0.02)
    box("pale", (-1.12, FRONT, ROOF_TOP - 0.02), (1.12, -1.3, ROOF_TOP + 0.015), 0)
    box("navy", (-1.12, FRONT - 0.035, WALL_TOP - 0.05), (1.12, -1.3, WALL_TOP + 0.01), 0)
    box("white", (-1.19, FRONT - 0.05, ROOF_TOP - 0.05), (1.19, FRONT + 0.04, ROOF_TOP + 0.04), 0.012)
    for s in (-1, 1):
        a, b = sorted((s * 1.08, s * 1.185))
        box("white", (a, FRONT, ROOF_TOP - 0.04), (b, -1.3, ROOF_TOP + 0.036), 0.012)


def doors(glass):
    """Two glass panes that part, each sliding its own width into the pillar beside it."""
    global parts
    leaves, fixed = [], parts
    for s in (-1, 1):
        parts = []
        x0, x1 = sorted((s * 0.002, s * 0.46))
        y, z0, z1 = DOOR_Y, 0.04, DOORWAY[1] - 0.005
        parts.append(kit.box_minmax("pane", (x0, y, z0), (x1, y + 0.05, z1), glass))
        a, b = sorted((s * 0.002, s * 0.06))
        box("slate", (a, y - 0.012, z0), (b, y + 0.05, z1), 0)
        for lo, hi in ((z0, z0 + 0.07), (z1 - 0.07, z1)):
            box("slate", (x0, y - 0.008, lo), (x1, y + 0.05, hi), 0)
        # the red mark ends in a half circle towards the middle
        bow = [math.radians(-90 + 180 * i / 10) for i in range(11)]
        mark = [
            (s * 0.46, -0.13),
            *((s * (0.24 - 0.13 * math.cos(t)), 0.13 * math.sin(t)) for t in bow),
            (s * 0.46, 0.13),
        ]
        parts.append(kit.extrude("mark", mark, 0.064, loc=(0, y + 0.018, 0.85), mat=palette["coral"]))
        a, b = sorted((s * 0.15, s * 0.28))
        box("white", (a, y - 0.024, 0.78), (b, y + 0.05, 0.92), 0)
        leaves.append(kit.door_leaf(parts, "slide_right" if s > 0 else "slide_left", (x1 if s > 0 else x0, y, 0)))
    parts = fixed
    return leaves


# -- the crest -----------------------------------------------------------------------------
def crest():
    """The tents' crest, 25 by 23 px in the sprite: its foot covers the slab's front and it
    stands well above it. Here it leans back, so the camera sees it whole."""
    first = len(parts)

    def slab(colour, outline, x, z, front, depth, bevel=0.0):
        ob = kit.extrude("crest", outline, depth, loc=(x, front + depth / 2, z), mat=palette[colour], bevel=bevel)
        if bevel:
            ob.modifiers[-1].segments = 2
        parts.append(ob)

    def ring(inner, outer, a0, a1, steps=14):
        """A band between two ellipses (their half axes), from a0 to a1 degrees."""
        angles = [math.radians(a0 + (a1 - a0) * i / steps) for i in range(steps + 1)]
        band = [(outer[0] * math.cos(a), outer[1] * math.sin(a)) for a in angles]
        return band + [(inner[0] * math.cos(a), inner[1] * math.sin(a)) for a in reversed(angles)]

    def disc(rx, rz=None, turn=360, steps=20):
        angles = [math.radians(turn * i / steps) for i in range(steps + (turn < 360))]
        return [(rx * math.cos(a), (rz or rx) * math.sin(a)) for a in angles]

    # the white plate: a round-topped middle between two round lobes
    r, z0, z1 = 0.5, 0.1, 1.46
    slab("white", [(-r, z0), (r, z0), *((x, z1 - 0.46 + z) for x, z in disc(r, 0.46, 180))], 0, 0, 0, 0.16, 0.03)
    for s in (-1, 1):
        slab("white", disc(0.41), s * 0.4, 0.4, 0.006, 0.15, 0.03)
    # two arches, one over the other, each round a dot; the lower one has the stouter feet
    for z, inner, outer, foot in ((1.06, (0.3, 0.2), (0.43, 0.33), 0.1), (0.72, (0.25, 0.23), (0.43, 0.35), 0.08)):
        slab("blue", ring(inner, outer, 0, 180), 0, z, -0.02, 0.1)
        for s in (-1, 1):
            a, b = sorted((s * inner[0], s * outer[0]))
            slab("blue", [(a, -foot), (b, -foot), (b, 0), (a, 0)], 0, z, -0.02, 0.1)
    slab("blue", disc(0.15, 0.11, 180, 10), 0, 1.13, -0.02, 0.1)
    slab("blue", disc(0.13, steps=16), 0, 0.78, -0.02, 0.1)
    # a hook round a dot on each lobe: over the outside and along the foot
    for s in (-1, 1):
        a0, a1 = (-130, 72) if s > 0 else (108, 310)
        slab("blue", ring((0.23, 0.23), (0.35, 0.35), a0, a1), s * 0.4, 0.4, -0.014, 0.1)
        slab("blue", disc(0.125, steps=16), s * 0.42, 0.4, -0.014, 0.1)
    lean = math.radians(28)
    for ob in parts[first:]:
        y, z = ob.location.y, ob.location.z
        ob.scale = (CREST, 1, CREST)
        ob.location.x *= CREST
        ob.location.y = FRONT - 0.23 + y * math.cos(lean) + CREST * z * math.sin(lean)
        ob.location.z = WALL_TOP + 0.13 - y * math.sin(lean) + CREST * z * math.cos(lean)
        ob.rotation_euler.x = -lean


def main():
    global palette
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    palette = kit.Palette("battle_tent", COLOURS, rough=0.7)
    inside = kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9)
    hall(inside)
    canopy()
    porch()
    leaves = doors(kit.material("glass", base="#6db4f0", rough=0.25))
    crest()
    model = kit.join(parts, "battle_tent")
    kit.apply_transforms(model)
    kit.export([model, *leaves], "battle_tent", out, blend)


if __name__ == "__main__":
    main()
