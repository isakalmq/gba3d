"""Mossdeep City's houses: plaster and stone under a red roof with grey cover tiles.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/mossdeep_house.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes both to godot/assets/overworld, or only --variant's:

  mossdeep_house       the town's five small houses
  mossdeep_house_wide  the Game Corner's old house, a column wider

Read off the Mossdeep tileset (0x290-0x2a7 and 0x358-0x36e, 16 px a tile). Cover tiles run down a
red roof, half a tile apart: round ones on the small house, which the drawing shades, and flat ones
like the ribs of a corrugated sheet on the wide one, which it doesn't. A smaller roof of the same
tiles stands over its ridge on low upright walls. The covers and the red are two materials, not light and shade: beyond the
ridge, where the sun is stronger, the game draws the one white and the other orange. The house's
corners are rough grey stones with bits of moss, and the footing has vents in the shape of a plus.
Doors, windows and vents are all set back into the wall.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge, as for the Fallarbor and Petalburg houses. The footprint's top row is roof
the player walks behind.
"""

import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import bmesh  # noqa: E402
import kit  # noqa: E402
from mathutils import Vector  # noqa: E402

COLOURS = {
    "navy": "#474f6e",
    "slate": "#666680",
    "seam": "#8a8aa2",
    "plaster": "#d2cfca",
    "timber": kit.wood("#d69673"),
    "stone": "#b0afa6",
    "mortar": "#85847f",
    "moss": "#4f8a63",
    "sill": "#f4f4f4",
    "frame": "#a9a998",
    "door": "#de6e5c",
    "panel": "#f09672",
    "kick": "#cf4654",
    "inlay": "#ffc07c",
    "knob": "#dfe7f4",
    "board": "#a23f45",
    "eave": "#cf5650",
}
HOUSES = {  # width in tiles, the smaller roof's half width, and the roof's colours
    "mossdeep_house": (
        4,
        1.5,
        {
            "cover": "#b2b3b8",
            "pan": "#c44f4f",
            "cap": kit.painted_metal("#d8d8da"),
            "end": kit.painted_metal("#f7942f"),
        },
    ),
    "mossdeep_house_wide": (
        5,
        2.0,
        {
            "cover": "#bccde6",
            "pan": "#cb4253",
            "cap": kit.painted_metal("#eef1f7"),
            "end": kit.painted_metal("#eef1f7"),
        },
    ),
}
# the wall's face, the back wall's, the ridge, the eaves' reach from it and their height
FRONT, BACK, RIDGE, RUN, EAVE, RISE = -1.36, 1.0, -0.2, 1.42, 2.5, 0.8
PITCH = math.atan2(RISE, RUN)
TOP = EAVE + RISE
LIFT, REACH = 0.66, 0.92  # the smaller roof: its ridge over the main one, and its eaves' reach
DECK = 0.44  # half the depth of the flat top the wide house's main roof has instead of a ridge
WALL = 0.86  # how far from the ridge the upright walls it stands on are
DOOR = (0.88, 1.92)
FOOTING, PLATE = 0.42, 2.34  # the footing's top, and the underside of the plate under the eaves
INSIDE = 1.0  # how far the dark behind the door goes in
ROLL = 0.095  # a round cover tile's radius
RIB = (0.115, 0.075, 0.07)  # half a flat rib's width at its foot and on top, and its height
SET = 0.05, 0.13  # how far behind the wall a window's frame and its glass are
DOOR_SET = 0.1  # and the door
PAINT = 0.01  # the timber is painted on: just clear of the wall, so that the two don't flicker


class House:
    def __init__(self, name):
        kit.reset()
        self.name = name
        self.width, self.upper, roof = HOUSES[name]
        self.deck = DECK if self.width == 5 else 0.0
        self.flat = self.width == 5  # flat tiles, like a corrugated sheet's ribs, not round ones
        self.end = self.width / 2 - 0.13  # the end walls' faces
        self.door_x = 1.5 - self.width / 2  # over the footprint's second column
        self.palette = kit.Palette("mossdeep_house", COLOURS, rough=0.75)
        self.glaze = kit.Palette(name + "_roof", roof, rough=0.4)
        self.glass = kit.glass("#3f4868")
        self.inside = kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9)
        self.parts = []

    def mat(self, colour):
        if colour == "glass":
            return self.glass
        return self.glaze[colour] if colour in self.glaze.keys else self.palette[colour]

    def box(self, colour, lo, hi, bevel=0.0):
        self.parts.append(kit.box_minmax("box", lo, hi, self.mat(colour), bevel, 1))

    def shape(self, colour, outline, x, y, z, depth, bevel=0.0):
        """An upright slab whose front face stands at y, `depth` deep."""
        loc = (x, y + depth / 2, z)
        self.parts.append(kit.extrude("shape", outline, depth, loc=loc, mat=self.mat(colour), bevel=bevel, segments=1))

    def recess(self, solids, colour, outline, x, z, depth):
        """Carve an upright (x, z) outline into the front of `solids`, to `depth` behind the wall."""
        for ob in solids:
            y0, y1 = FRONT - 0.3, FRONT + depth
            kit.carve(ob, kit.extrude("hole", outline, y1 - y0, loc=(x, (y0 + y1) / 2, z), mat=self.mat(colour)))

    def profile(self, colour, outline, x0, x1, bevel=0.0):
        """A (y, z) outline extruded along x."""
        loc = ((x0 + x1) / 2, 0, 0)
        ob = kit.extrude("profile", outline, x1 - x0, loc=loc, mat=self.mat(colour), bevel=bevel, segments=1)
        ob.rotation_euler.z = math.pi / 2
        self.parts.append(ob)
        return ob

    def rod(self, colour, a, b, out, radius, joints, start=-0.25, turn=math.pi + 0.5, sides=8, squash=1.0):
        """Round tiles laid end to end from a to b: `joints` of them, each a little narrower at
        its ends. `out` is the way their backs face; only the part of the round from `start`,
        `turn` round, is made, the rest being in the roof."""
        a, b, out = Vector(a), Vector(b), Vector(out).normalized()
        along = (b - a).normalized()
        side = along.cross(out)
        long = (b - a).length / joints
        edge = 0.022
        bm = bmesh.new()

        def ring(at, r):
            turns = [start + turn * k / sides for k in range(sides + 1)]
            return [bm.verts.new(a + along * at + (side * math.cos(t) + out * math.sin(t) * squash) * r) for t in turns]

        rings = []
        for i in range(joints):
            for at, r in ((0, 0.84), (edge, 1), (long - edge, 1), (long, 0.84)):
                rings.append(ring(i * long + at, r * radius))
        for p, q in zip(rings, rings[1:]):
            for k in range(sides):
                bm.faces.new((p[k], p[k + 1], q[k + 1], q[k]))
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bm.verts.ensure_lookup_table()
        bm.normal_update()
        middle = (a + b) / 2
        if sum((f.calc_center_median() - middle).dot(out) * f.normal.dot(out) for f in bm.faces) < 0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
        ob = kit.from_bmesh("rod", bm, self.mat(colour))
        kit.smooth(ob, 35)
        self.parts.append(ob)

    def disc(self, colour, radius, x, y, z, thick, axis="X", segments=14):
        ob = kit.cylinder(
            "disc", radius, thick, (x, y, z), self.mat(colour), segments, axis=axis, bevel=0.018, bevel_segments=1
        )
        kit.smooth(ob, 40)
        self.parts.append(ob)


def underside(h, y):
    return TOP - max(abs(y - RIDGE), h.deck) * RISE / RUN - 0.06


# the moss on each of a corner's stones, from the foot up: from where to where it grows along the
# stone's lower edge (-1 to 1, from the outer end) and how tall it is
MOSS = (((0.35, 1.0, 0.13),), ((-0.7, 0.1, 0.08),), (), ((0.1, 0.95, 0.12),), ((-0.2, 0.4, 0.07),))


def corner(h, side):
    """A column of rough grey stones, wide and narrow in turn, with bits of moss under some."""
    x = side * (h.end - 0.17)
    h.box("mortar", (x - 0.19, FRONT - 0.05, FOOTING - 0.02), (x + 0.19, FRONT + 0.2, PLATE), 0.02)
    count = 5
    step = (PLATE - FOOTING) / count
    for i in range(count):
        wide = 0.24 if i % 2 else 0.18
        off = side * (0.02 if i % 2 else 0.05)
        z = FOOTING + i * step
        lo = (x + off - wide, FRONT - 0.12, z + 0.035)
        hi = (x + off + wide, FRONT + 0.24, z + step - 0.055)
        h.box("stone", lo, hi, 0.045)
        for a, b, tall in MOSS[i] if side < 0 else MOSS[-1 - i]:  # hangs from the stone's lower edge
            m0, m1 = sorted((x + off - side * a * wide, x + off - side * b * wide))
            h.box("moss", (m0, FRONT - 0.135, z + 0.02), (m1, FRONT, z + 0.02 + tall), 0.02)


def walls(h):
    end, d0, d1 = h.end, h.door_x - DOOR[0] / 2, h.door_x + DOOR[0] / 2
    peak = (RIDGE + h.deck, RIDGE - h.deck) if h.deck else (RIDGE,)
    gable = [(FRONT, 0.02), (BACK, 0.02), *((y, underside(h, y)) for y in (BACK, *peak, FRONT))]
    shell = h.profile("plaster", gable, -end + 0.03, end - 0.03)
    kit.cut(shell, (d0, FRONT - 0.5, -0.2), (d1, FRONT + INSIDE, DOOR[1]), h.inside)
    h.shell = shell
    # the footing, with a gap for the door, and its vents
    footing = []
    for x0, x1 in ((-end - 0.04, d0 - 0.07), (d1 + 0.07, end + 0.04)):
        h.box("plaster", (x0, FRONT - 0.12, 0), (x1, FRONT + 0.1, FOOTING), 0.03)
        footing.append(h.parts[-1])
    for s in (-1, 1):
        x0, x1 = sorted((s * (end - 0.1), s * (end + 0.04)))
        h.box("plaster", (x0, FRONT + 0.02, 0), (x1, BACK + 0.07, FOOTING), 0.03)
        x = s * (end - 0.36)
        h.box("seam", (x - 0.018, FRONT - 0.126, 0.02), (x + 0.018, FRONT, FOOTING - 0.02))
    h.box("plaster", (-end, BACK - 0.1, 0), (end, BACK + 0.07, FOOTING), 0.03)
    vents = [-1.25, 0.25, 0.75, 1.25] if h.width == 4 else [-1.75, -0.25, 0.25, 0.75, 1.25, 1.75]
    for x in vents:
        a, b, c, d = 0.048, 0.13, 0.042, 0.115
        plus = [
            (a, c),
            (a, d),
            (-a, d),
            (-a, c),
            (-b, c),
            (-b, -c),
            (-a, -c),
            (-a, -d),
            (a, -d),
            (a, -c),
            (b, -c),
            (b, c),
        ]
        h.recess([footing[x > h.door_x]], "navy", plus, x, 0.22, -0.07)
    h.box("slate", (-end + 0.02, FRONT - 0.07, PLATE), (end - 0.02, FRONT + 0.05, EAVE), 0.02)  # the plate
    for s in (-1, 1):
        corner(h, s)
    # the ends and the back: painted posts, and a beam across the gable
    for s in (-1, 1):
        x0, x1 = sorted((s * (end - 0.05), s * (end - 0.03 + PAINT)))
        for y in (-0.72, RIDGE, 0.32, 0.86):
            h.box("timber", (x0, y - 0.06, FOOTING), (x1, y + 0.06, underside(h, y) - 0.02))
        x0, x1 = sorted((s * (end - 0.05), s * (end - 0.03 + 2 * PAINT)))
        h.box("timber", (x0, FRONT + 0.26, PLATE - 0.1), (x1, BACK, PLATE + 0.02))
    for i in range(6):
        x = (i - 2.5) * (2 * end - 0.3) / 5
        h.box("timber", (x - 0.06, BACK - 0.05, FOOTING), (x + 0.06, BACK + PAINT, PLATE + 0.1))


def post(h, x, width, z0=FOOTING, z1=PLATE):
    h.box("timber", (x - width / 2, FRONT - PAINT, z0), (x + width / 2, FRONT + 0.03, z1))


def small_front(h):
    """The small house's: thin and broad posts by turns, and one window with rounded corners."""
    for x, width in ((-1.34, 0.07), (-1.12, 0.13), (0.16, 0.07), (0.38, 0.13)):
        post(h, x, width)
    x, w, z0, z1 = 1.0, 0.86, 0.96, 1.98
    for off in (-0.25, 0.25):
        post(h, x + off, 0.13, z1)
    y = FRONT - 0.03
    h.recess([h.shell], "frame", kit.rounded_rect(w, z1 - z0, 0.13, 3), x, (z0 + z1) / 2, SET[0])
    pane = kit.rounded_rect(w - 0.15, z1 - z0 - 0.15, 0.09, 3)
    h.recess([h.shell], "frame", pane, x, (z0 + z1) / 2, SET[1])
    h.shape("glass", pane, x, FRONT + SET[1] - 0.01, (z0 + z1) / 2, 0.03)
    h.box("sill", (x - w / 2 + 0.02, y - 0.03, z0 - 0.02), (x + w / 2 - 0.02, FRONT + SET[1], z0 + 0.12), 0.02)
    post(h, x, 0.2, z0 - 0.2, z0)
    for off in (-0.42, 0.42):
        post(h, x + off, 0.08, z0 - 0.24, z0)


def arch(w, height, steps=10):
    r = w / 2
    turns = [math.pi * i / steps for i in range(steps + 1)]
    return [(-r, 0), (r, 0)] + [(r * math.cos(t), height - r + r * math.sin(t)) for t in turns]


def wide_front(h):
    """The wide house's: rubble either side of the door, and two arched windows in timber."""
    rng = random.Random(3)
    for x0, x1 in ((-2.0, -1.52), (-0.48, 0.0)):
        h.box("seam", (x0, FRONT - 0.03, FOOTING), (x1, FRONT + 0.05, PLATE))
        z = FOOTING + 0.02
        for i, tall in enumerate((0.32, 0.5, 0.3, 0.44, 0.32)):
            split = x0 + (x1 - x0) * rng.uniform(0.35, 0.65)
            for a, b in ((x0, split), (split, x1)) if i % 2 else ((x0, x1),):
                low = z + (rng.uniform(0, 0.05) if i % 2 else 0)
                lo, hi = (a + 0.018, FRONT - rng.uniform(0.07, 0.1), low), (b - 0.018, FRONT + 0.05, z + tall - 0.035)
                h.box("stone" if i % 2 else "plaster", lo, hi, 0.035)
            z += tall
    y = FRONT - 0.03
    for x in (0.52, 1.5):
        h.shape("timber", arch(0.98, PLATE - FOOTING - 0.02), x, FRONT - PAINT, FOOTING, 0.04)
        h.shape("plaster", arch(0.8, PLATE - FOOTING - 0.11), x, FRONT - 2 * PAINT, FOOTING, 0.04)
        z0, tall = 1.02, 1.04
        wall = [*h.parts[-2:], h.shell]
        h.recess(wall, "frame", arch(0.70, tall), x, z0, SET[0])
        h.recess([h.shell], "frame", arch(0.56, tall - 0.07), x, z0, SET[1])
        h.shape("glass", arch(0.56, tall - 0.07), x, FRONT + SET[1] - 0.01, z0, 0.03)
        h.box("sill", (x - 0.34, y - 0.07, z0 - 0.02), (x + 0.34, FRONT + SET[1], z0 + 0.11), 0.02)
        h.box("timber", (x - 0.1, FRONT - 3 * PAINT, z0 - 0.22), (x + 0.1, FRONT, z0))


def door(h):
    """The red door with a diamond of glass, hinged on the right as in the game's own frames."""
    x, w, top = h.door_x, DOOR[0] / 2, DOOR[1]
    y = FRONT
    for x0, x1 in ((x - w - 0.08, x - w), (x + w, x + w + 0.08)):
        h.box("navy", (x0, y - 0.05, 0), (x1, y + 0.1, PLATE), 0.012)
    h.box("navy", (x - w, y - 0.05, top), (x + w, y + 0.1, top + 0.08), 0.012)
    h.box("seam", (x - w, y - 0.035, top + 0.08), (x + w, y + 0.1, PLATE))
    h.box("seam", (x - w, y - 0.06, 0), (x + w, y + INSIDE, 0.03))
    fixed, h.parts = h.parts, []
    y += DOOR_SET
    h.box("door", (x - w + 0.005, y, 0.035), (x + w - 0.005, y + 0.06, top - 0.005), 0.01)
    h.box("panel", (x - w + 0.17, y - 0.016, 0.62), (x + w - 0.17, y + 0.02, top - 0.12), 0.012)
    h.box("kick", (x - w + 0.17, y - 0.016, 0.14), (x + w - 0.17, y + 0.02, 0.5), 0.012)
    z = 1.28
    for colour, r, tall, off in (("inlay", 0.27, 0.42, 0.028), ("navy", 0.2, 0.33, 0.036)):
        h.shape(colour, [(-r, 0), (0, -tall), (r, 0), (0, tall)], x, y - off, z, 0.05)
    h.box("navy", (x - w + 0.03, y - 0.014, 0.84), (x - w + 0.14, y + 0.02, 1.08))
    h.parts.append(kit.sphere("knob", 0.06, (x - w + 0.085, y - 0.045, 0.96), h.mat("knob"), segments=10, rings=6))
    leaf = kit.door_leaf(h.parts, "swing_right", (x + w - 0.005, y, 0))
    h.parts = fixed
    return leaf


def slope(h, side, top, run, half, courses, columns, start=0.0, board=False, deck=0.0):
    """One side of a roof: the red tiles in courses that step down it, and a row of cover tiles over
    each of `columns`. `deck` is how far from the ridge line it begins, below a flat top."""
    sin, cos = math.sin(PITCH), math.cos(PITCH)

    def at(down, off, x=None):
        y, z = RIDGE + side * (down * cos + off * sin), top - down * sin + off * cos
        return (y, z) if x is None else (x, y, z)

    long, head = run / cos, deck / cos
    step = (long - head) / courses
    saw = []
    for i in range(courses):
        saw += [at(head + i * step, 0.05), at(head + (i + 1) * step, 0.095)]
    h.profile("pan", [at(head, -0.05), *saw, at(long, -0.05)], -half, half)
    # the lower edge: on the main roof a deep board in two reds, which the cover tiles run into
    low = top - long * sin
    y0, y1 = sorted((RIDGE + side * (run - 0.09), RIDGE + side * (run - 0.005)))
    h.box("board", (-half - 0.01, y0, low - 0.17), (half + 0.01, y1, low + 0.03), 0.018)
    if board:
        y0, y1 = sorted((RIDGE + side * (run - 0.12), RIDGE + side * (run + 0.045)))
        h.box("eave", (-half - 0.03, y0, low - 0.05), (half + 0.03, y1, low + 0.17), 0.035)
    out = Vector(at(0, 1, 0)) - Vector(at(0, 0, 0))
    for x in columns:
        first = start if abs(x) < h.upper else head
        a, b = at(first, 0.085, x), at(long + (-0.06 if board else 0.05), 0.085, x)
        if h.flat:
            for i in range(courses):
                begin, end = head + i * step, head + (i + 1) * step
                last = long - 0.06 if board else long + 0.04
                if end - first > 0.05:
                    rib(h, x, at, max(first, begin), min(end + 0.02, last), begin, step)
            continue
        h.rod("cover", a, b, out, ROLL, max(1, round((long - first) / step)))
        if board or h.flat:
            continue
        # the last tile's round end
        end = Vector(b) - Vector(at(0.03, 0, 0)) + Vector(at(0, 0, 0))
        ob = kit.cylinder("end", ROLL * 0.93, 0.05, (0, 0, 0), h.mat("cover"), 12)
        ob.rotation_euler.x = side * (math.pi / 2 - PITCH)
        ob.location = end
        h.parts.append(ob)


def rib(h, x, at, a, b, start, step):
    """One flat tile of a corrugated roof, from `a` to `b` down the slope: a rib with a level top and
    slanting sides, a little higher at its lower end, where it lies over the next."""
    foot, top, tall = RIB
    ends = []
    for down in (a, b):
        off = 0.05 + 0.045 * (down - start) / step
        ends.append([at(down, u, x + v) for v, u in ((-foot, 0.0), (foot, 0.0), (top, off + tall), (-top, off + tall))])
    bm = bmesh.new()
    p, q = ([bm.verts.new(v) for v in end] for end in ends)
    for face in (p, q[::-1], *((p[i], q[i], q[(i + 1) % 4], p[(i + 1) % 4]) for i in range(4))):
        bm.faces.new(face)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    h.parts.append(kit.from_bmesh("rib", bm, h.mat("cover")))


def ridge(h, x0, x1, y, z, radius, ends):
    """Round tiles along a ridge on a flat bed, with a round plate where it ends in the open."""
    h.box("cap", (x0, y - radius * 0.8, z - 0.12), (x1, y + radius * 0.8, z + 0.05), 0.02)
    h.rod(
        "cap",
        (x0, y, z + 0.04),
        (x1, y, z + 0.04),
        (0, 0, 1),
        radius,
        max(1, round((x1 - x0) / 0.5)),
        -0.1,
        math.pi + 0.2,
    )
    for x, s in ends:
        h.disc("end", radius * 1.18, x + s * 0.01, y, z + 0.06, 0.07)


def roof(h):
    half = h.width / 2 - 0.02
    columns = [0.25 + 0.5 * i - h.width / 2 for i in range(2 * h.width)]
    a, b = RIDGE - RUN, RIDGE + RUN
    level = TOP - h.deck * RISE / RUN  # of the ridge, or of the flat top
    for side in (-1, 1):
        start = WALL / math.cos(PITCH) - 0.05
        slope(h, side, TOP, RUN, half - 0.02, 3, columns, start=start, board=True, deck=h.deck)
    if h.deck:
        h.box("pan", (-half + 0.02, RIDGE - h.deck, level - 0.05), (half - 0.02, RIDGE + h.deck, level + 0.07))
        for x in columns:
            if abs(x) > h.upper:
                rib(h, x, lambda y, up, x: (x, RIDGE + y, level + up), -h.deck, h.deck, -h.deck, 2 * h.deck)
    peak = (-h.deck, h.deck) if h.deck else (0.0,)
    under, over = 0.17, 0.12
    for s in (-1, 1):  # the boards along the gables' edges
        edge = [(a, EAVE - under), *((RIDGE + y, level - under) for y in peak), (b, EAVE - under)]
        edge += [(b, EAVE + over), *((RIDGE + y, level + over) for y in peak[::-1]), (a, EAVE + over)]
        x0, x1 = sorted((s * half, s * (half - 0.07)))
        h.profile("board", edge, x0, x1, 0.015)
        x0, x1 = sorted((s * (h.upper - 0.12), s * (half + 0.01)))
        for y in peak:  # a pipe along the ridge, or along each edge of the flat top
            ridge(h, x0, x1, RIDGE + y, level + 0.17, 0.13, ((s * (half + 0.01), s),))
    # the smaller roof on the ridge, on upright walls that rise from the main one. The pale line along
    # their foot in the drawing is light
    top, w = TOP + LIFT, h.upper
    foot = TOP - WALL * RISE / RUN
    eave = top - REACH * RISE / RUN
    under_eave = top - WALL * RISE / RUN - 0.02
    outline = [(RIDGE - WALL, foot - 0.1), (RIDGE + WALL, foot - 0.1), (RIDGE + WALL, under_eave), (RIDGE, top - 0.08)]
    h.profile("slate", [*outline, (RIDGE - WALL, under_eave)], -w + 0.08, w - 0.08)
    inner = [x for x in columns if abs(x) < w]
    for side in (-1, 1):
        slope(h, side, top, REACH, w - 0.02, 2, inner)
    for s in (-1, 1):
        u, v = RIDGE - REACH, RIDGE + REACH
        edge = [(u, eave - 0.13), (RIDGE, top - 0.13), (v, eave - 0.13)]
        edge += [(v, eave + over), (RIDGE, top + over), (u, eave + over)]
        x0, x1 = sorted((s * w, s * (w - 0.07)))
        h.profile("board", edge, x0, x1, 0.015)
    if h.width == 4:
        ridge(h, -w - 0.01, w + 0.01, RIDGE, top + 0.17, 0.14, ((-w - 0.01, -1), (w + 0.01, 1)))
    else:  # the ball at either end
        ridge(h, -w - 0.01, w + 0.01, RIDGE, top + 0.17, 0.14, ())
        for s in (-1, 1):
            ball = kit.sphere("ball", 0.175, (s * (w - 0.1), RIDGE, top + 0.24), h.mat("cap"), segments=16, rings=10)
            h.parts.append(ball)


def build(name, out, blend):
    h = House(name)
    walls(h)
    (small_front if h.width == 4 else wide_front)(h)
    leaf = door(h)
    roof(h)
    model = kit.join(h.parts, name)
    kit.apply_transforms(model)
    kit.export([model, leaf], name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    names = [kit.variant(HOUSES)[0]] if "--variant" in sys.argv else list(HOUSES)
    for name in names:
        build(name, out, blend)
