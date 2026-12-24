"""Mossdeep's Space Center, with the rocket on its pad behind it.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/space_center.py \
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/space_center.glb. Read off the Mossdeep tileset (0x3a0-0x3c5 and
0x2c7-0x2ef for the building, 0x371-0x39d for the rocket and its towers, 16 px a tile): nine tiles
wide and eight deep, with the door in the middle column of the bottom row.

The front takes five of the eight rows in the drawing and the roof three. Seen from the game's camera
that is a building three and a half tiles deep, so the rows behind it are the launch pad, where the
drawing has the rocket rising from behind the roof. People walk past north of the pad.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge at ground level.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import bmesh  # noqa: E402
import kit  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

COLOURS = {
    "navy": "#474f6e",
    "slate": "#70707f",
    "grey": "#aaa9a8",
    "pale": "#d6d5cb",
    "stone": "#cfccba",
    "white": "#f6f6f6",
    "olive": "#b0ad55",
    "dark": "#857c2f",
    "lime": "#d5dc86",
    "lamp": "#f79a2c",
    "gold": "#cfc25c",
    "red": "#dc5a55",
    "blue": "#94a4ee",
    "glint": "#bcdcff",
    "concrete": "#b9b9b4",
}
HALF = 4.44  # half the building's width
WALL, BACK, HIGH = -1.06, 2.12, 5.0  # the wall's face, the back wall's, the roof
FACE = -1.42  # how far forward the lobby, the slabs and the tower come
LOBBY, LOBBY_TOP = 0.97, 1.76
DOOR, DOOR_TOP = 0.47, 1.68  # the width of each of the door's two panes, and their height
INSIDE = 1.0
SET = 0.12  # how far behind the wall its windows are
DOME = (-2.25, 0.5, 1.14)  # the observatory's middle and radius
DISH = (2.0, 0.56, 1.14)
SMALL_DISH = (3.86, -0.52, 0.42)
PAD_Y = 5.2  # the row the rocket and its towers stand in
ROCKET_X, ROCKET_FOOT, PIXEL = -0.5, 0.95, 0.073  # and how tall one of the drawing's pixels is there


class Builder:
    def __init__(self):
        kit.reset()
        self.palette = kit.Palette("space_center", COLOURS, rough=0.7)
        self.glass = kit.material("glass", base="#8fa6ee", rough=0.15)
        self.paint = kit.Palette("space_center_paint", {k: COLOURS[k] for k in ("white", "pale", "blue")}, rough=0.35)
        self.inside = kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9)
        self.parts = []

    def mat(self, colour):
        """A colour, "glass", or a colour of the glossy paint ("paint:white")."""
        if colour == "glass":
            return self.glass
        return self.paint[colour[6:]] if colour.startswith("paint:") else self.palette[colour]

    def add(self, ob, angle=None):
        if angle:
            kit.smooth(ob, angle)
        self.parts.append(ob)
        return ob

    def box(self, colour, lo, hi, bevel=0.0):
        return self.add(kit.box_minmax("box", lo, hi, self.mat(colour), bevel, 1))

    def shape(self, colour, outline, y0, y1, bevel=0.0):
        """An (x, z) outline from y0 back to y1."""
        loc = (0, (y0 + y1) / 2, 0)
        ob = kit.extrude("shape", outline, y1 - y0, loc=loc, mat=self.mat(colour), bevel=bevel, segments=1)
        return self.add(ob)

    def profile(self, colour, outline, x0, x1, bevel=0.0):
        """A (y, z) outline from x0 to x1."""
        loc = ((x0 + x1) / 2, 0, 0)
        ob = kit.extrude("profile", outline, x1 - x0, loc=loc, mat=self.mat(colour), bevel=bevel, segments=1)
        ob.rotation_euler.z = math.pi / 2
        return self.add(ob)

    def round(self, colour, radius, a, b, radius2=None, segments=14, bevel=0.0, angle=40):
        """A cylinder or cone from a to b."""
        a, b = Vector(a), Vector(b)
        ob = kit.cylinder(
            "round", radius, (b - a).length, (0, 0, 0), self.mat(colour), segments, radius2, "Z", bevel, 1
        )
        ob.matrix_basis = Matrix.Translation((a + b) / 2) @ (b - a).to_track_quat("Z", "Y").to_matrix().to_4x4()
        return self.add(ob, angle)

    def bar(self, colour, a, b, thick):
        """A square bar from a to b."""
        a, b = Vector(a), Vector(b)
        ob = kit.box("bar", (thick, thick, (b - a).length), (0, 0, 0), self.mat(colour))
        ob.matrix_basis = Matrix.Translation((a + b) / 2) @ (b - a).to_track_quat("Z", "Y").to_matrix().to_4x4()
        return self.add(ob)

    def lathe(self, colour, outline, loc, segments=32, tilt=0.0, angle=40):
        ob = kit.lathe("lathe", outline, loc, self.mat(colour), segments)
        ob.rotation_euler.x = tilt
        return self.add(ob, angle)


def column(pixel):
    """x of a pixel column of the building's drawing."""
    return pixel / 16 - 4.5


# -- the building ----------------------------------------------------------------------------------
def body(b):
    for s in (-1, 1):
        x0, x1 = sorted((s * (LOBBY - 0.1), s * (HALF - 0.05)))
        b.box("dark", (x0, WALL - 0.02, 0.0), (x1, BACK, 0.2))
    shell = b.box("olive", (-HALF + 0.04, WALL, 0.05), (HALF - 0.04, BACK - 0.03, HIGH - 0.06))
    kit.cut(shell, (-LOBBY + 0.1, WALL - 0.5, -0.2), (LOBBY - 0.1, FACE + 0.04 + INSIDE, DOOR_TOP), b.inside)
    # buttresses, each a slab with one flat facet sloping back at the top and one at the foot, and the
    # windows between them
    low, high = 2.64, HIGH + 0.02
    for x0, x1 in ((1, 8.4), (15, 24), (31, 40), (47, 56), (87, 96), (103, 112), (119, 128), (134.6, 142)):
        outline = [(WALL + 0.02, low), (WALL - 0.14, low), (FACE, low + 0.34), (FACE, high - 0.42)]
        outline += [(WALL, high), (WALL + 0.02, high)]
        b.profile("grey", outline, column(x0), column(x1))
    for x0, x1 in ((8.4, 15), (24, 31), (40, 47), (96, 103), (112, 119), (128, 134.6)):
        x0, x1 = column(x0), column(x1)
        for z in (3.02, 4.0):
            kit.cut(shell, (x0 + 0.01, WALL - 0.1, z), (x1 - 0.01, WALL + SET, z + 0.62), b.mat("navy"))
            b.box("glass", (x0 + 0.04, WALL + SET - 0.02, z + 0.03), (x1 - 0.04, WALL + SET + 0.02, z + 0.58))
            glints(b, pane(x0 + 0.04, x1 - 0.04, z + 0.03, z + 0.58), WALL + SET - 0.023, ((0.32, 0.13), (0.62, 0.05)))
            b.box("lime", (x0, WALL - 0.07, z - 0.09), (x1, WALL + 0.02, z), 0.012)
    for s in (-1, 1):  # the ledges beside the tower
        x0, x1 = sorted((s * 0.46, s * 0.94))
        for z in (3.06, 4.04):
            b.box("lime", (x0, WALL - 0.13, z), (x1, WALL + 0.02, z + 0.13), 0.015)
    slabs(b)
    # the ground floor: flat rectangles on the wall, which hardly stand out from it: a plinth, tall
    # strips and low blocks
    for s in (-1, 1):
        x0, x1 = sorted((s * (LOBBY - 0.05), s * HALF))
        b.box("grey", (x0, WALL - 0.03, 0), (x1, WALL + 0.02, 0.46), 0.01)
        b.box("dark", (x0, WALL - 0.012, 0.46), (x1, WALL + 0.02, 0.51))
        b.box("dark", (x0, WALL - 0.02, 1.2), (x1, WALL + 0.02, 1.3))
    for p in (11.5, 19.5, 35.5, 108.5, 124, 132):
        b.box("stone", (column(p) - 0.15, WALL - 0.06, 0), (column(p) + 0.15, WALL, 1.14), 0.012)
    for p in (28, 44, 52, 91.5, 100.5, 116):
        b.box("stone", (column(p) - 0.17, WALL - 0.06, 0), (column(p) + 0.17, WALL, 0.34), 0.012)
    # the ends and the back carry the same buttresses and slabs' line, plainer
    for s in (-1, 1):
        for y in (-0.55, 0.45, 1.45):
            x0, x1 = sorted((s * (HALF - 0.1), s * (HALF + 0.05)))
            b.box("grey", (x0, y - 0.27, low), (x1, y + 0.27, HIGH - 0.12), 0.04)
            b.box("stone", (x0, y - 0.13, 0), (x1, y + 0.13, 1.14), 0.012)
        x0, x1 = sorted((s * (HALF - 0.1), s * (HALF + 0.02)))
        b.box("grey", (x0, WALL - 0.03, 0), (x1, BACK, 0.46), 0.01)
        for y in (-0.05, 0.95):
            for z in (3.02, 4.0):
                x0, x1 = sorted((s * (HALF - 0.04 - SET), s * (HALF + 0.1)))
                kit.cut(shell, (x0, y - 0.21, z), (x1, y + 0.21, z + 0.62), b.mat("navy"))
                x0, x1 = sorted((s * (HALF - 0.06 - SET), s * (HALF - 0.02 - SET)))
                b.box("glass", (x0, y - 0.18, z + 0.03), (x1, y + 0.18, z + 0.58))
    for i in range(8):
        x = (i - 3.5) * 1.12
        b.box("grey", (x - 0.28, BACK - 0.1, low), (x + 0.28, BACK + 0.06, HIGH - 0.12), 0.04)
    b.box("grey", (-HALF, BACK - 0.1, 1.86), (HALF, BACK + 0.08, 2.4), 0.04)
    kit.cut(shell, (-0.55, BACK - 0.03 - SET, 0.02), (0.55, BACK + 0.2, 1.7), b.mat("slate"))  # the way out to the pad


def glints(b, outline, y, places, slant=0.55):
    """Slanting streaks of light on a pane, as the drawing has on all its glass. `outline` is the
    pane's convex (x, z) outline, counter-clockwise; each of `places` is (where a streak crosses the
    pane, 0 to 1 from the left, and how wide it is in tiles)."""
    xs, zs = [p[0] for p in outline], [p[1] for p in outline]
    reach = (max(zs) - min(zs)) * slant
    for where, wide in places:
        x = min(xs) - reach + where * (max(xs) - min(xs) + reach)
        streak = [(x, min(zs)), (x + wide, min(zs)), (x + wide + reach, max(zs)), (x + reach, max(zs))]
        for (ax, az), (bx, bz) in zip(outline, outline[1:] + outline[:1]):  # keep what is on the pane
            inside = [(bx - ax) * (z - az) - (bz - az) * (px - ax) for px, z in streak]
            kept = []
            for i, (p, side) in enumerate(zip(streak, inside)):
                q, other = streak[(i + 1) % len(streak)], inside[(i + 1) % len(streak)]
                if side >= 0:
                    kept.append(p)
                if side * other < 0:
                    cut = side / (side - other)
                    kept.append((p[0] + (q[0] - p[0]) * cut, p[1] + (q[1] - p[1]) * cut))
            streak = kept
            if len(streak) < 3:
                break
        if len(streak) >= 3:
            bm = bmesh.new()
            bm.faces.new([bm.verts.new((px, y, z)) for px, z in streak])
            b.add(kit.from_bmesh("glint", bm, b.mat("glint")))


def pane(x0, x1, z0, z1):
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def slabs(b):
    """Two long flat bands one over the other either side of the tower, cut off at a slant by it."""
    for z0, z1, y in ((2.2, 2.58, WALL - 0.06), (1.76, 2.14, WALL - 0.06)):
        for s in (-1, 1):
            a, inner = s * (HALF + 0.03), s * 0.78
            outline = [(a, z0), (inner + s * 0.24, z0), (inner, z0 + 0.2), (inner, z1), (a, z1)]
            b.shape("grey", outline[::-s], y, WALL + 0.05, 0.012)
            x0, x1 = sorted((s * (HALF - 0.12), s * (HALF + 0.03)))
            b.box("grey", (x0, WALL, z0), (x1, BACK - 0.02, z1), 0.025)
    for s in (-1, 1):
        x0, x1 = sorted((s * 0.8, s * (HALF - 0.02)))
        for z in (1.7, 2.14):  # the shade under each
            b.box("dark", (x0, WALL - 0.015, z), (x1, WALL + 0.05, z + 0.07))


def octagon(cx, z0, z1, half, cut):
    return [
        (cx - half + cut, z0),
        (cx + half - cut, z0),
        (cx + half, z0 + cut),
        (cx + half, z1 - cut),
        (cx + half - cut, z1),
        (cx - half + cut, z1),
        (cx - half, z1 - cut),
        (cx - half, z0 + cut),
    ]


def tower(b):
    """The glass shaft up the middle of the front, its panes with their corners cut off, and the
    ribbed roof that runs back from it."""
    half, y = 0.48, FACE + 0.06
    shaft = b.box("stone", (-half, y, LOBBY_TOP + 0.2), (half, WALL + 0.1, HIGH + 0.1), 0.03)
    tall = 0.86
    for i in range(3):
        z1 = HIGH + 0.02 - i * (tall + 0.06)
        opening = octagon(0, z1 - tall, z1, half - 0.04, 0.2)
        depth = 0.3 + SET
        kit.carve(shaft, kit.extrude("hole", opening, depth, loc=(0, y - 0.3 + depth / 2, 0), mat=b.mat("navy")))
        glass = octagon(0, z1 - tall + 0.03, z1 - 0.03, half - 0.07, 0.19)
        b.shape("glass", glass, y + SET - 0.02, y + SET + 0.02)
        glints(b, glass, y + SET - 0.023, ((0.36, 0.2), (0.62, 0.07)))
    # its gabled end, over the edge of the roof
    b.shape("grey", [(-half, HIGH), (half, HIGH), (half, HIGH + 0.14), (0, HIGH + 0.4), (-half, HIGH + 0.14)], y, 0.0)
    b.shape("glass", [(-0.2, HIGH + 0.1), (0.2, HIGH + 0.1), (0, HIGH + 0.29)], y - 0.012, y + 0.05)
    count = 15
    start, step = 0.0, (BACK - 0.02) / count
    for i in range(count):  # overlapping sheets, each a shallow gable
        y0 = start + i * step
        lift = 0.0 if i % 2 else 0.05
        gable = [(-half, HIGH), (half, HIGH), (half, HIGH + 0.09 + lift), (0, HIGH + 0.35 + lift)]
        b.shape("grey", [*gable, (-half, HIGH + 0.09 + lift)], y0, y0 + step)


def lobby(b):
    """The glass porch: two fixed panes, the two between them that part, and the lit board over it."""
    y = FACE - 0.02
    slope = [
        (-LOBBY, DOOR_TOP),
        (LOBBY, DOOR_TOP),
        (LOBBY, LOBBY_TOP),
        (0.62, 2.08),
        (-0.62, 2.08),
        (-LOBBY, LOBBY_TOP),
    ]
    b.shape("slate", slope, y, WALL + 0.05, 0.02)
    b.box("grey", (-0.64, y - 0.05, 1.9), (0.64, WALL, 2.16), 0.025)
    for i in range(7):
        x = (i - 3) * 0.155
        b.box("pale" if i == 3 else "lamp", (x - 0.05, y - 0.062, 1.98), (x + 0.05, y, 2.07))
    for s in (-1, 1):
        # each fixed pane stands back in its frame: two posts and a rail at its foot
        for a, c, back in ((DOOR + 0.03, DOOR + 0.08, y + 0.1), (LOBBY - 0.07, LOBBY, y + 0.1)):
            x0, x1 = sorted((s * a, s * c))
            b.box("slate", (x0, y, 0), (x1, back, DOOR_TOP + 0.02))
        x0, x1 = sorted((s * (DOOR + 0.05), s * (LOBBY - 0.02)))
        b.box("slate", (x0, y, 0), (x1, y + 0.1, 0.1))
        b.box("glass", (x0, y + 0.07, 0.05), (x1, y + 0.1, DOOR_TOP + 0.02))
        x0, x1 = sorted((s * (DOOR + 0.08), s * (LOBBY - 0.07)))
        glints(b, pane(x0, x1, 0.1, DOOR_TOP), y + 0.067, ((0.5, 0.14), (0.72, 0.05)))
        # and the porch's side, the same
        x0, x1 = sorted((s * (LOBBY - 0.07), s * LOBBY))
        b.box("slate", (x0, y + 0.05, 0), (x1, WALL + 0.05, 0.1))
        x0, x1 = sorted((s * (LOBBY - 0.09), s * (LOBBY - 0.06)))
        b.box("glass", (x0, y + 0.08, 0.05), (x1, WALL + 0.05, DOOR_TOP + 0.02))
    b.box("grey", (-LOBBY, y - 0.03, 0), (LOBBY, FACE + 0.03 + INSIDE, 0.03))
    lo, hi = (-LOBBY + 0.05, y + 0.1, DOOR_TOP - 0.01), (LOBBY - 0.05, WALL + 0.02, DOOR_TOP + 0.01)
    b.parts.append(kit.box_minmax("ceiling", lo, hi, b.inside))
    leaves = []
    fixed = b.parts
    for s, motion in ((-1, "slide_left"), (1, "slide_right")):
        b.parts = []
        x0, x1 = sorted((s * 0.012, s * (DOOR + 0.03)))
        b.box("navy", (x0, y + 0.125, 0.035), (x1, y + 0.165, DOOR_TOP - 0.01))
        x0, x1 = sorted((s * 0.045, s * DOOR))
        b.box("glass", (x0, y + 0.112, 0.1), (x1, y + 0.155, DOOR_TOP - 0.06))
        glints(b, pane(x0, x1, 0.1, DOOR_TOP - 0.06), y + 0.109, ((0.5, 0.14), (0.72, 0.05)))
        leaves.append(kit.door_leaf(b.parts, motion, (s * (DOOR + 0.03), y + 0.125, 0)))
    b.parts = fixed
    return leaves


# -- the roof --------------------------------------------------------------------------------------
def roof(b):
    cut = 0.42  # the back corners are cut off
    front = WALL - 0.01
    outline = [(-HALF, front), (HALF, front), (HALF, BACK - cut), (HALF - cut, BACK)]
    outline += [(-HALF + cut, BACK), (-HALF, BACK - cut)]
    ob = kit.extrude("roof", outline, 0.12, "XY", (0, 0, HIGH - 0.12), b.mat("lime"), 0.0)
    b.add(ob)
    n = len(outline)
    for i in range(n):  # a low rim, but for the front, which the buttresses end
        (x0, y0), (x1, y1) = outline[i], outline[(i + 1) % n]
        if i:
            b.bar("stone", (x0 * 0.993, y0, HIGH), (x1 * 0.993, y1, HIGH), 0.12)
    x, y, r = DOME
    for i in range(8):  # the marks painted round the observatory
        turn = math.tau * i / 8
        ob = kit.box("mark", (0.42, 0.14, 0.012), (0, 0, 0), b.mat("white"))
        far = 1.42 if i % 4 != 0 else 1.44
        ob.location = (x + far * math.sin(turn), y - far * math.cos(turn), HIGH + 0.006)
        ob.rotation_euler.z = turn
        b.add(ob)
    observatory(b, x, y, r)
    dish(b, *DISH, tilt=0.5, rich=True)
    dish(b, *SMALL_DISH, tilt=0.62, rich=False)


def observatory(b, x, y, r):
    """A dome open along a slot from front to back between two rails, with the telescope in it."""
    slot, base = 0.27, HIGH + 0.2
    b.lathe("slate", [(0, 0), (r * 1.02, 0), (r * 1.02, 0.2), (0, 0.2)], (x, y, HIGH), 36)
    rows, cols = 9, 18
    for s in (-1, 1):  # half a dome each, from the slot outwards
        bm = bmesh.new()
        start = math.asin(slot / r)
        grid = []
        for i in range(rows + 1):  # about the x axis from the slot to the side
            off = start + (math.pi / 2 - start) * i / rows
            ring = []
            for k in range(cols + 1):  # front to back over the top
                turn = math.pi * k / cols
                ring.append(
                    bm.verts.new(
                        (s * r * math.sin(off), -r * math.cos(off) * math.cos(turn), r * math.cos(off) * math.sin(turn))
                    )
                )
            grid.append(ring)
        for p, q in zip(grid, grid[1:]):
            for k in range(cols):
                bm.faces.new((p[k], p[k + 1], q[k + 1], q[k]))
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-5)
        bm.normal_update()
        if sum(f.calc_center_median().dot(f.normal) for f in bm.faces) < 0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
        b.add(kit.from_bmesh("dome", bm, b.mat("grey"), (x, y, base)), 60)
    steps = 16
    for s in (-1, 1):  # the rails, which stand off the dome along the slot
        turns = [math.pi * k / steps for k in range(steps + 1)]
        outer = [(y - (r + 0.12) * math.cos(t), base - 0.12 + (r + 0.12) * math.sin(t)) for t in turns]
        inner = [(y - (r - 0.3) * math.cos(t), base - 0.12 + (r - 0.3) * math.sin(t)) for t in turns]
        x0, x1 = sorted((x + s * slot, x + s * (slot + 0.24)))
        ob = b.profile("pale", outer + inner[::-1], x0, x1, 0.02)
        ob.modifiers[-1].angle_limit = math.radians(50)
    # what is seen in the slot: a dark drum and the telescope looking out over the front
    turns = [math.pi * k / 12 for k in range(13)]
    b.profile(
        "navy", [(y - (r - 0.24) * math.cos(t), base + (r - 0.24) * math.sin(t)) for t in turns], x - slot, x + slot
    )
    a, c = Vector((x, y + 0.02, base + 0.62)), Vector((x, y - 0.5, base + 1.2))
    b.round("gold", 0.2, a, c, segments=16, bevel=0.02)
    b.round("pale", 0.14, c, c + (c - a).normalized() * 0.012, segments=16)
    b.box("dark", (x - 0.2, y - r + 0.16, base + 0.3), (x + 0.2, y - r + 0.4, base + 0.42))


def dish(b, x, y, r, tilt, rich):
    """A bowl on its stand, tipped towards the front, with a feed in the middle."""
    deep, thick = 0.42 * r, 0.05 * r + 0.02
    steps = 8
    bowl = lambda k: (r * k / steps, deep * (k / steps) ** 2)  # noqa: E731
    under = [(p, z - thick) for p, z in map(bowl, range(steps + 1))]
    over = [bowl(k) for k in range(steps, -1, -1)]
    outline = [*under, (r + 0.03, deep - thick), (r + 0.03, deep + 0.03), (r - 0.02, deep + 0.03), *over[1:]]
    foot = HIGH + 0.42 * r + 0.06
    b.lathe("white", outline, (x, y, foot), 36 if rich else 18, tilt)
    lean = Matrix.Rotation(tilt, 4, "X")
    at = lambda p: Vector((x, y, foot)) + lean @ Vector(p)  # noqa: E731
    tip = 0.62 * r
    b.round("grey", 0.1 * r, at((0, 0, tip - 0.12 * r)), at((0, 0, tip + 0.1 * r)), 0.05 * r, 12)
    b.round("grey", 0.04 * r, at((0, 0, 0)), at((0, 0, tip)), 0.04 * r, 8)
    if rich:
        for i in range(3):
            turn = math.tau * (i + 0.25) / 3
            rim = 0.72 * r
            b.bar("grey", at((rim * math.cos(turn), rim * math.sin(turn), deep * 0.52)), at((0, 0, tip)), 0.045)
        for sx in (-1, 1):  # the stand: two cheeks and four feet
            x0, x1 = sorted((x + sx * 0.5, x + sx * 0.66))
            b.profile(
                "slate",
                [(y - 0.5, HIGH), (y + 0.5, HIGH), (y + 0.3, foot + 0.02), (y - 0.3, foot - 0.12)],
                x0,
                x1,
                0.02,
            )
            for sy in (-1, 1):
                b.box(
                    "grey",
                    (x + sx * 0.78 - 0.17, y + sy * 0.66 - 0.17, HIGH),
                    (x + sx * 0.78 + 0.17, y + sy * 0.66 + 0.17, HIGH + 0.12),
                    0.02,
                )
    b.round("slate", 0.34 * r, (x, y, HIGH), (x, y, foot + 0.05), 0.22 * r, 14)


# -- the launch pad --------------------------------------------------------------------------------
def height(pixel):
    """How high a pixel row of the drawing stands, the rocket's foot being row 96."""
    return ROCKET_FOOT + (96 - pixel) * PIXEL


def rocket(b):
    x, y = ROCKET_X, PAD_Y
    b.lathe(
        "slate",
        [
            (0, 0),
            (0.95, 0),
            (0.95, 0.1),
            (0.8, 0.2),
            (0.8, 0.72),
            (0.9, 0.82),
            (0.9, ROCKET_FOOT - 0.04),
            (0, ROCKET_FOOT - 0.04),
        ],
        (x, y, 0),
        24,
    )
    body, wide = 0.42, 0.5
    # (colour, radius at the foot, at the top, first and last pixel row)
    tiers = (
        ("slate", 0.34, 0.3, 96.4, 93),
        ("white", body, body, 93, 81),
        ("blue", body, body, 81, 74),
        ("white", body, body, 74, 71),
        ("blue", body, body, 71, 66),
        ("white", body, body, 66, 65),
        ("pale", body + 0.03, body + 0.03, 65, 61),
        ("white", body, body, 61, 46.5),
        ("pale", body + 0.025, body + 0.025, 46.5, 44),
        ("white", body, wide, 44, 41),
        ("white", wide, wide, 41, 32),
        ("white", wide, 0.3, 32, 25),
        ("pale", 0.32, 0.32, 25, 24),
        ("white", 0.28, 0.1, 24, 21),
        ("white", 0.085, 0.06, 21, 11.5),
    )
    for colour, low, high, first, last in tiers:
        paint = colour if colour == "slate" else "paint:" + colour
        b.round(paint, low, (x, y, height(first)), (x, y, height(last)), high, 24)
    b.round("paint:white", 0.06, (x, y, height(11.5)), (x, y, height(10.5)), 0.0, 12)
    b.box("slate", (x - 0.1, y - body - 0.012, height(57)), (x + 0.1, y, height(53)), 0.02)
    b.box("paint:pale", (x - 0.06, y - body - 0.022, height(56.2)), (x + 0.06, y, height(53.8)))
    for i in range(4):  # the boosters, each with a fin
        turn = math.tau * i / 4
        d = Vector((math.cos(turn), math.sin(turn), 0))
        at = Vector((x, y, 0)) + d * 0.54
        up = lambda p: Vector((0, 0, height(p)))  # noqa: E731
        b.round("slate", 0.16, at + up(96.4), at + up(94), 0.13, 14)
        b.round("paint:white", 0.23, at + up(94.5), at + up(88), segments=16)
        b.round("paint:white", 0.23, at + up(88), at + up(83.5), 0.07, 16)
        ob = kit.extrude(
            "fin",
            [(0.1, height(96)), (0.36, height(96)), (0.36, height(91.5)), (0.1, height(87))],
            0.06,
            mat=b.mat("paint:white"),
        )
        ob.rotation_euler.z = turn
        ob.location = at
        b.add(ob)


def gantry(b, first, last, top, arms):
    """A lattice tower, all in one red, between two pixel columns, up to pixel row `top`, with arms at
    the given pixel rows reaching towards the rocket."""
    x = (column(first) + column(last)) / 2
    half, y = 0.4, PAD_Y
    high, rim = height(top), 0.18
    b.box("red", (x - half - 0.1, y - half - 0.1, 0), (x + half + 0.1, y + half + 0.1, 0.14), 0.02)
    for sx in (-1, 1):
        for sy in (-1, 1):
            b.box(
                "red",
                (x + sx * half - 0.065, y + sy * half - 0.065, 0.1),
                (x + sx * half + 0.065, y + sy * half + 0.065, high - 0.05),
            )
    # crossed bars on all four sides, the whole way up
    cells = max(1, round((high - rim) / 1.0))
    tall = (high - rim) / cells
    for i in range(cells):
        z0, z1 = i * tall + 0.1 * (i == 0), (i + 1) * tall
        for side in range(4):
            turn = Matrix.Translation((x, y, 0)) @ Matrix.Rotation(side * math.pi / 2, 4, "Z")
            for s in (-1, 1):
                b.bar("red", turn @ Vector((-s * half, -half, z0)), turn @ Vector((s * half, -half, z1)), 0.07)
    # the tower is hollow: its top is a broad rim round a hole
    top_rim = b.box(
        "red", (x - half - 0.09, y - half - 0.09, high - rim), (x + half + 0.09, y + half + 0.09, high), 0.03
    )
    kit.cut(top_rim, (x - 0.27, y - 0.27, high - 1), (x + 0.27, y + 0.27, high + 1), b.mat("red"))
    side = 1 if x < ROCKET_X else -1
    for row in arms:
        z = height(row + 2.5)
        a = x + side * (half + 0.02)
        x0, x1 = sorted((a, a + side * 0.2))
        b.box("red", (x0, y - 0.18, z - 0.28), (x1, y + 0.18, z + 0.22), 0.02)
        x0, x1 = sorted((a + side * 0.12, a + side * 0.98))
        b.box("red", (x0, y - 0.13, z - 0.16), (x1, y + 0.13, z + 0.18), 0.035)


def pad(b):
    b.box("concrete", (-3.9, BACK - 0.02, -0.02), (2.9, 6.2, 0.05), 0.02)
    x, y = ROCKET_X, PAD_Y
    b.lathe("lime", [(1.28, 0.05), (1.4, 0.05), (1.4, 0.062), (1.28, 0.062), (1.28, 0.05)], (x, y, 0), 32)
    rocket(b)
    gantry(b, 16, 31, 1, (9, 41))
    gantry(b, 97, 112, 1, (9, 41))
    gantry(b, 33, 47, 65, ())


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    b = Builder()
    body(b)
    tower(b)
    leaves = lobby(b)
    roof(b)
    pad(b)
    model = kit.join(b.parts, "space_center")
    kit.apply_transforms(model)
    kit.export([model, *leaves], "space_center", out, blend)


main()
