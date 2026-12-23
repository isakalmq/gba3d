"""The Battle Tent of Verdanturf, Slateport and Fallarbor: a round hall under an orange canopy.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/battle_tent.py \
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/battle_tent.glb. What the sprite shows (5x5 tiles; Mauville
0x3b2-0x3d6 and the same drawing in the Slateport and Fallarbor tilesets):

  the hall    a squat dome with broad shoulders in three puffed bands, pale, blue and white,
              on a grey eight-sided plinth, and a wide blue top with a flat white cap
  the canopy  orange beams that lie on the white of the dome, all of one colour: the sprite's
              other shades are light and shadow. A leg rises from the ground as a rectangle in
              cross-section, with flat side panels: a thick foot, a step, and a thinner part that
              bends in over the dome. On top it lies flat, a D on its back. On each side the front
              and the rear leg are one beam that bends beside the blue top, and the two legs behind
              the top are one as well, with two humps and a dip between them. Two short straps,
              joined to nothing, come out from under the blue top and end on the porch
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
# The angles of the points round a beam's cross-section: a corner is the two points beside 45
# degrees, close enough together to be a narrow bevel.
ROUND = [math.radians(a) for a in (0, 22, 42, 48, 66, 90, 114, 132, 138, 158, 180)]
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


# -- the beams -----------------------------------------------------------------------------
# A leg's side panel: (radius, height) of its inner line, which lies in the hall's wall, and of
# its outer line, half the leg's width there, and how round the top of its cross-section is. A
# thick foot, a sloped step, and a thinner part that leans in with the dome.
FOOT = [(1.9, 0, 2.68, 0, 0.33, 0), (1.9, 1.05, 2.66, 1.2, 0.32, 0)]
LEG = [
    (1.9, 1.2, 2.53, 1.33, 0.3, 0),
    (1.89, 1.4, 2.43, 1.5, 0.29, 0),
    (1.87, 1.62, 2.38, 1.76, 0.28, 0),
    (1.82, 1.8, 2.31, 2.06, 0.28, 0),
    (1.74, 1.9, 2.16, 2.38, 0.3, 0),
]


def leg(deg, turn, reach):
    """A leg's stations from the ground up, on the hall `deg` round from the front. `turn` is the
    direction of the beam's width, in degrees from +X, and `reach` how far it stands out."""
    a = math.radians(deg)

    def at(r, z):
        return r * math.sin(a), CENTRE - r * math.cos(a), z

    return [
        [(*at(r0, z0), *at(RADIUS + (r1 - RADIUS) * reach, z1), turn, half, d) for r0, z0, r1, z1, half, d in part]
        for part in (FOOT, LEG)
    ]


def over(x, y, z, turn, d=1.0):
    """A station on top of the dome, where a beam lies flat: its cross-section is a D on its back."""
    return (x, y, z - 0.85, x, y, z, turn, 0.32, d)


def curve(points, n=4):
    """A smooth line through the points (Catmull-Rom), `n` steps to a stretch."""
    points = [np.array(p, float) for p in points]
    points = [2 * points[0] - points[1], *points, 2 * points[-1] - points[-2]]
    line = []
    for a, b, c, d in zip(points, points[1:], points[2:], points[3:], strict=False):
        for t in (i / n for i in range(n)):
            line.append(b + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a))))
    return [*line, points[-2]]


def beam(stations):
    """A beam through its cross-sections. Each is (underside, x y z; top, x y z; direction of its
    width; half width; how round it is): a rectangle at 0, a D on its back at 1."""
    verts = []
    for s in stations:
        under, top, (turn, half, d) = s[:3], s[3:6], s[6:]
        across = half * np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn)), 0])
        start = 1 - min(0.9, 0.36 / np.linalg.norm(top - under))  # where its sides end and the arc starts
        ring = [(1, 0)]
        for a in ROUND:
            c, v = math.cos(a), math.sin(a)
            square = max(abs(c), v)
            ring.append((lerp(c / square, c, d), lerp(start, 1, lerp(v / square, v, d))))
        ring.append((-1, 0))
        verts += [tuple(under + (top - under) * v + across * u) for u, v in ring]
    n, k = len(stations), len(ROUND) + 2
    faces = [tuple(range(k)), tuple(range((n - 1) * k, n * k))]
    for i in range(n - 1):
        for j in range(k):
            m = (j + 1) % k
            faces.append((i * k + j, i * k + m, (i + 1) * k + m, (i + 1) * k + j))
    ob = kit.from_pydata("beam", verts, faces, palette["cloth"])
    kit._fix_normals(ob)
    kit.smooth(ob, 30)
    parts.append(ob)


def arch(first, top, last):
    """Two legs, (degrees round, direction of the width, reach), that are one beam over the dome."""
    (foot, up), (end, down) = leg(*first), leg(*last)
    line = curve([foot[1], *up, *top, *down[::-1], end[1]])
    beam([np.array(foot[0], float), *line, np.array(end[0], float)])


def mirrored(station):
    x0, y0, z0, x1, y1, z1, turn, half, d = station
    return (-x0, y0, z0, -x1, y1, z1, 180 - turn, half, d)


def canopy():
    """Three arches and two straps, all lying on the dome: on each side the front and the rear
    leg are one beam that bends beside the blue top, and so are the two behind it. The two in
    front stand alone."""
    side = [over(1.4, -0.81, 2.7, 42, 0.25), over(1.27, -0.53, 2.9, 12), over(1.31, -0.22, 2.95, -14)]
    side += [over(1.4, 0.12, 2.96, -34), over(1.55, 0.41, 2.82, -56, 0.4)]
    arch((62, 62, 0.97), side, (112, -68, 0.74))
    arch((-62, 118, 0.97), [mirrored(s) for s in side], (-112, 248, 0.74))
    rear = [over(0.86, 1.3, 2.9, 134, 0.4), over(0.68, 1.18, 3.06, 114), over(0.4, 1.1, 3.03, 100)]
    top = [*rear, over(0, 1.08, 2.95, 90), *[mirrored(s) for s in rear[::-1]]]
    arch((147, 147, 0.8), top, (213, 33, 0.8))
    # the straps come out from under the blue top, down the dome and over the porch to its front
    for s in (-1, 1):
        run = [
            (0.8, 2.4, 0.8, 2.78, 24),
            (1.3, 2.3, 1.36, 2.7, 22),
            (1.6, 2.0, 1.75, 2.42, 20),
            (2.28, 2.1, 2.28, 2.37, 18),
        ]
        line = []
        for r0, z0, r1, z1, deg in run:
            x, y = math.sin(math.radians(deg)), math.cos(math.radians(deg))
            line.append((s * r0 * x, CENTRE - r0 * y, z0, s * r1 * x, CENTRE - r1 * y, z1, s * deg, 0.25, 0))
        beam(curve(line))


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
