"""The Battle Tent of Verdanturf, Slateport and Fallarbor: a round hall under an orange canopy.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/battle_tent.py \
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/battle_tent.glb. What the sprite shows (5x5 tiles; Mauville
0x3b2-0x3d6 and the same drawing in the Slateport and Fallarbor tilesets):

  the hall    three bands round one axis, on a grey eight-sided plinth: a straight pale one, a tall
              blue one that is straight and then leans in, and a white one that turns over a round
              shoulder into a wide, nearly flat top; on it a blue top with a flat white cap
  the canopy  orange beams that lie on the white of the dome, all of one colour: the sprite's
              other shades are light and shadow. They are two revolves round the hall's axis. The
              first is the side view of a pillar, cut into eight with flat sides; the two in
              front end on the porch. A pillar has one thickness over the dome, measured square
              to it, and from the shoulder down it widens to a thick foot. The second is a D
              lying on its back, which runs round the blue top and joins the pillars in pairs,
              left, right and behind. A pillar runs into the D's curve without a bend and
              follows it over the top to the blue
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
WALL = 2.0  # the radius of the two bands below the white one
# The white band: the radius of its side, the height where that starts and how high the top would
# close above it, and how square its shoulder is (2 is an ellipse)
RADIUS, WHITE, RISE, SQUARE = 1.88, 1.6, 0.94, 3.6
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
def shoulder(angle):
    """The point (radius, height) of the white band that faces `angle` up from level."""
    r, z = ((size * f(angle)) ** (1 / (SQUARE - 1)) for size, f in ((RADIUS, math.cos), (RISE, math.sin)))
    whole = (r**SQUARE + z**SQUARE) ** (1 / SQUARE)
    return np.array([RADIUS * r / whole, WHITE + RISE * z / whole])


def shoulders(last, n):
    """`n` angles from level to `last` for `shoulder`, closer together at both ends, where the
    line is almost straight and a small turn is a long way."""
    return [last * t * t * (3 - 2 * t) for t in (i / (n - 1) for i in range(n))]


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
    lathe(
        "navy", [(0, 0.1), (WALL - 0.12, 0.1), (WALL - 0.12, 1.3), (RADIUS - 0.08, 1.5), (RADIUS - 0.08, 1.9), (0, 1.9)]
    )
    lathe("pale", [(0, 0.12), (WALL, 0.12), (WALL, 0.6), (WALL - 0.02, 0.62), (0, 0.62)])
    lean = [(WALL - 0.11 * t**2, lerp(1.08, WHITE - 0.06, t)) for t in (i / 6 for i in range(7))]
    lathe(
        "blue",
        [(0, 0.66), (WALL - 0.02, 0.66), (WALL, 0.68), *lean, (lean[-1][0] - 0.02, WHITE - 0.04), (0, WHITE - 0.04)],
    )
    white = [shoulder(a) for a in shoulders(math.radians(84), 14)]
    lathe("white", [(0, WHITE), (RADIUS - 0.02, WHITE), (RADIUS, WHITE + 0.02), *white[1:], (0, white[-1][1])])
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
    # the wide blue top: a rolled edge, and the flat white cap in its rim
    disc = [(0, 2.45), (1.1, 2.45), (1.17, 2.54), (1.17, 2.62), (1.1, 2.72), (0.9, 2.81), (0.62, 2.87), (0, 2.88)]
    rim = [(0, 2.8), (0.55, 2.8), (0.55, 2.92), (0.52, 2.94), (0, 2.94)]
    cap = [(0, 2.85), (0.49, 2.85), (0.49, 2.95), (0.4, 2.985), (0.2, 3.005), (0, 3.01)]
    for colour, profile in (("blue", disc), ("steel", rim), ("white", cap)):
        # a little squeezed front to back, as the sprite draws it, but wide enough to meet the canopy
        ob = kit.lathe("top", profile, loc=(0, CENTRE, 0), mat=palette[colour], segments=48)
        ob.scale.y = 0.9
        kit.smooth(ob, 50)
        parts.append(ob)


# -- the canopy ----------------------------------------------------------------------------
THICK = 0.37  # how far a pillar stands out from the dome, square to it, from the height WIDEN up
WIDEN = 2.05  # below this height of the dome a pillar gets thicker, ever faster, down to its foot
# The D that joins two pillars: the radius of its side by the blue top, half its width, its height
RING_INNER, RING_HALF, RING_HEIGHT = 1.02, 0.3, 0.4
FOOT = (2.6, 1.0)  # the radius of a pillar's upright foot, and its height
HALF = 0.25  # half a pillar's width
FRONT_PILLAR = 21  # degrees to either side of the door
PAIRS = ((62, 114), (150, 210), (246, 298))  # the pillars that are joined, in degrees from the front


def above(angle):
    """The point (radius, height) on a pillar's outer line over the dome's `shoulder(angle)`."""
    return thicken(shoulder(angle), angle)


def thicken(point, angle):
    """The point on a pillar's outer line square out from a point of the wall that faces `angle`."""
    more = FOOT[0] - RADIUS - THICK  # how much thicker the foot is
    thick = THICK + more * (max(0, WIDEN - point[1]) / (WIDEN - FOOT[1])) ** 1.35
    return point + thick * np.array([math.cos(angle), math.sin(angle)])


def touch(angle):
    """The D that a pillar's outer line runs into without a bend over `shoulder(angle)`: the middle
    of its flat side, and the angle on it where they touch."""
    a = math.atan2(math.sin(angle) * RING_HEIGHT, math.cos(angle) * RING_HALF)
    return above(angle) - (RING_HALF * math.cos(a), RING_HEIGHT * math.sin(a)), a


def fit():
    """The angle of the dome where that D ends at RING_INNER."""
    low, high = 0.5, math.radians(89)
    for _ in range(40):
        angle = (low + high) / 2
        low, high = (angle, high) if touch(angle)[0][0] - RING_HALF > RING_INNER else (low, angle)
    return low


def ring(first, last, n):
    """`n` points on the D, (radius, height), between two angles: 0 is its outer side, a half turn
    the one by the blue top."""
    (r, z), _ = touch(fit())
    return [(r + RING_HALF * math.cos(a), z + RING_HEIGHT * math.sin(a)) for a in np.linspace(first, last, n)]


def side_view():
    """A pillar from the ground up: the foot, the part that narrows, one thickness over the dome,
    and the D."""
    end = fit()
    wall = [thicken(np.array([RADIUS, z]), 0) for z in np.linspace(FOOT[1], WHITE, 9)[:-1]]
    over = [*wall, *(above(a) for a in shoulders(end, 18))]
    return [(FOOT[0], 0), *over, *ring(touch(end)[1], math.pi, 10)[1:]]


def solid(rows):
    """A closed solid through rows of (x, y, z) from the hall's axis, each row a ring of points."""
    n, k = len(rows), len(rows[0])
    faces = [tuple(range(k)), tuple(range((n - 1) * k, n * k))]
    for i in range(n - 1):
        faces += [(i * k + j, i * k + (j + 1) % k, (i + 1) * k + (j + 1) % k, (i + 1) * k + j) for j in range(k)]
    ob = kit.from_pydata("canopy", [p for row in rows for p in row], faces, palette["cloth"], (0, CENTRE, 0))
    kit._fix_normals(ob)
    kit.smooth(ob, 30)
    parts.append(ob)


def pillar(deg, bottom=0.0):
    """The part of the first revolve between two upright planes, `deg` round from the front, from
    the height `bottom` up."""
    a = math.radians(deg)

    def at(r, w, z):
        far = math.sqrt(r**2 - w**2)
        return (far * math.sin(a) + w * math.cos(a), w * math.sin(a) - far * math.cos(a), z)

    rows = []
    for r, z in side_view():
        if z >= bottom:
            deep, low = min(1.75, r), float(np.interp(z, [0, 1.92, 2.94], [0, 1.6, 2.16]))  # out of sight in the hall
            rows.append([at(deep, HALF, low), *(at(r, w, z) for w in (HALF, 0, -HALF)), at(deep, -HALF, low)])
    solid(rows)


def join(first, last):
    """The part of the second revolve between two pillars, from the side of one to the side of the
    other."""
    arc = ring(0, math.pi, 13)
    profile = [(arc[0][0], 2.2), *arc, (arc[-1][0], 2.2)]
    rows = []
    for t in np.linspace(0, 1, 13):
        row = []
        for r, z in profile:
            side = math.asin((HALF - 0.01) / r)  # just inside the pillar
            a = lerp(math.radians(first) + side, math.radians(last) - side, t)
            row.append((r * math.sin(a), -r * math.cos(a), z))
        rows.append(row)
    solid(rows)


def canopy():
    for first, last in PAIRS:
        pillar(first)
        pillar(last)
        join(first, last)
    for deg in (-FRONT_PILLAR, FRONT_PILLAR):
        pillar(deg, bottom=2.0)  # it stands in the porch's slab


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
