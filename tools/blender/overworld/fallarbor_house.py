"""Fallarbor's houses: green boards under a roof of orange barrel tiles.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/fallarbor_house.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all three to godot/assets/overworld, or only --variant's:

  fallarbor_house            the Move Relearner's, and the Fossil Maniac's on Route 114
  fallarbor_house_telescope  Professor Cozmo's, with his twin telescope on the ridge
  fallarbor_house_ash        the Glass Workshop on Route 113, its roof grey with ash

Read off the Fallarbor tileset (0x27d-0x2a6, 0x2de-0x30f, 0x320-0x329, 16 px a tile): one drawing,
four tiles wide, with the door in the second column and a window under a striped awning right of
it. The yellow stripes down the roof are the light on it, not strips of their own: a slope is three
courses of tiles, each a shallow pan between round rolls half a tile apart, all in one colour and a
little glossy so that the rolls catch the sun. The awning is the same in small. Units are tiles and the front faces -Y. The origin is the middle of the footprint's
width, 1.5 tiles north of its south edge, as for the Verdanturf and Petalburg houses, whose depth,
pitch and door height these share. The footprint's top row is roof the player walks behind.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import bmesh  # noqa: E402
import kit  # noqa: E402
from mathutils import Vector  # noqa: E402

COLOURS = {
    "navy": "#474f6e",
    "slate": "#6b6b80",
    "board": "#abb558",
    "corner": "#b8c462",
    "seam": "#606c47",
    "mark": "#8e9947",
    "door": "#abb558",
    "inlay": "#cddd88",
    "knob": "#ffb42c",
    "fascia": "#474f6e",
    "steel": "#9aa3bd",
    # the telescope
    "mount": "#6cbcc2",
    "plate": "#84848f",
    "tube": "#b9c97a",
    "lip": "#e2ecab",
    "lens": "#474f6e",
}
TILE, AWNING = "#ec8a30", "#ec8a30"
HOUSES = {  # the roof's colour, and whether the telescope stands on it
    "fallarbor_house": (TILE, False),
    "fallarbor_house_telescope": (TILE, True),
    "fallarbor_house_ash": ("#9c9b76", False),
}
WIDTH = 4.0
END = WIDTH / 2 - 0.13  # the end walls' faces
# the wall's face, the back wall's, the ridge, the eaves' reach from it and their height
FRONT, BACK, RIDGE, RUN, EAVE, RISE = -1.36, 1.0, -0.2, 1.42, 2.6, 0.82
PITCH = math.atan2(RISE, RUN)
LENGTH = math.hypot(RUN, RISE)
TOP = EAVE + RISE
DOOR_X, DOOR = -0.5, (0.86, 2.0)  # the opening's middle and size
WINDOW_X = 0.5
INSIDE = 1.0  # how far the dark behind the door goes in
# the boards' edges on the front: a corner post and two boards on either side
BOARDS = (-END, -END + 0.27, -END + 0.58, -1.0, 0.0, 1.0, END - 0.58, END - 0.27, END)
SCOPE_X = 0.731  # the middle of the third roll from the right


class House:
    def __init__(self, name):
        kit.reset()
        tile, self.telescope = HOUSES[name]
        self.name = name
        self.palette = kit.Palette("fallarbor_house", COLOURS, rough=0.75)
        self.own = {
            "tile": kit.material("tile", base=tile, rough=0.3),
            "awning": kit.material("awning", base=AWNING, rough=0.3),
            "glass": kit.material("glass", base="#84c6e0", rough=0.25),
            "glass_low": kit.material("glass_low", base="#62aeb0", rough=0.25),
        }
        self.inside = kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9)
        self.parts = []

    def mat(self, colour):
        return self.own.get(colour) or self.palette[colour]

    def box(self, colour, lo, hi, bevel=0.0):
        self.parts.append(kit.box_minmax("box", lo, hi, self.mat(colour), bevel, 1))
        return self.parts[-1]

    def profile(self, colour, outline, x, depth, bevel=0.0):
        """A (y, z) outline extruded along x, centred on x."""
        ob = kit.extrude("profile", outline, depth, loc=(x, 0, 0), mat=self.mat(colour), bevel=bevel, segments=1)
        ob.rotation_euler.z = math.pi / 2
        self.parts.append(ob)
        return ob

    def cylinder(self, colour, radius, height, loc, axis="Z", segments=20, bevel=0.02):
        ob = kit.cylinder(
            "round", radius, height, loc, self.mat(colour), segments, axis=axis, bevel=bevel, bevel_segments=1
        )
        kit.smooth(ob, 40)
        self.parts.append(ob)
        return ob

    def tiles(self, colour, width, rolls, courses, height, place):
        """Barrel tiles over a slope `width` wide: a roll `height` high in the middle of each of
        `rolls` columns, with a shallow pan either side of it. `courses` are the (upper, lower) ends
        of each course down the slope, and each laps over the next. `place` puts (across, down,
        off the deck) in the house."""
        pitch, steps, lap = width / rolls, 6, 0.45 * height
        profile = []  # (across, how much of a roll's height)
        for i in range(rolls):
            middle = (i + 0.5) * pitch - width / 2
            profile.append((middle - pitch / 2, -0.12))
            for k in range(steps + 1):
                turn = math.pi * k / steps
                profile.append((middle - 0.23 * pitch * math.cos(turn), math.sin(turn)))
        profile.append((width / 2, -0.12))

        def row(bm, down, lift, size):
            return [bm.verts.new(place(x, down, lift + height * size * z)) for x, z in profile]

        def strip(bm, a, b):
            for i in range(len(a) - 1):
                bm.faces.new((a[i], a[i + 1], b[i + 1], b[i]))

        bm, dark = bmesh.new(), bmesh.new()
        for k, (upper, lower) in enumerate(courses):
            strip(bm, row(bm, upper, 0.0, 0.8), row(bm, lower, lap, 1.0))
            last = k == len(courses) - 1
            # the lower edge's thickness, down to the course below, or at the eaves the edge
            # itself and the dark under the rolls
            strip(bm, row(bm, lower, lap, 1.0), row(bm, lower - 0.01, 0.0, 0.72 if last else 0.78))
        lower = courses[-1][1] - 0.02
        strip(dark, row(dark, lower, 0.0, 0.9), [dark.verts.new(place(x, lower, -0.3 * height)) for x, _ in profile])
        out = place(0, 0, 1) - place(0, 0, 0)
        for mesh, own in ((bm, colour), (dark, "navy")):
            mesh.normal_update()
            if next(iter(mesh.faces)).normal.dot(out + place(0, 1, 0) - place(0, 0, 0)) < 0:
                bmesh.ops.reverse_faces(mesh, faces=mesh.faces)
            self.parts.append(kit.from_bmesh("tiles", mesh, self.mat(own)))
            kit.smooth(self.parts[-1], 40)


def underside(y):
    return TOP - abs(y - RIDGE) * RISE / RUN - 0.06


def walls(h):
    d0, d1 = DOOR_X - DOOR[0] / 2, DOOR_X + DOOR[0] / 2
    gable = [(FRONT, 0.02), (BACK, 0.02), (BACK, underside(BACK)), (RIDGE, underside(RIDGE)), (FRONT, underside(FRONT))]
    shell = h.profile("seam", gable, 0, 2 * END - 0.06)
    kit.cut(shell, (d0, FRONT - 0.5, -0.2), (d1, FRONT + INSIDE, DOOR[1]), h.inside)
    top = 2.62
    for i, (x0, x1) in enumerate(zip(BOARDS, BOARDS[1:])):
        if i == 3:  # the door's
            h.box("board", (x0 + 0.016, FRONT - 0.035, DOOR[1] + 0.1), (x1 - 0.016, FRONT + 0.05, top), 0.03)
            continue
        if i in (0, len(BOARDS) - 2):  # the corner posts stand out
            h.box("corner", (x0 - 0.03 * (i == 0), FRONT - 0.1, 0.1), (x1 + 0.03 * (i > 0), FRONT + 0.05, top), 0.035)
            continue
        h.box("board", (x0 + 0.016, FRONT - 0.035, 0.1), (x1 - 0.016, FRONT + 0.05, top), 0.03)
        if i in (1, 2, 5, 6):  # the grain, a few slits down the board
            for k in range(3):
                x = (x0 + x1) / 2 + (0.05 if k % 2 else -0.05)
                z = 0.42 + 0.66 * k + (0.16 if i % 2 else 0)
                h.box("mark", (x - 0.013, FRONT - 0.039, z), (x + 0.013, FRONT - 0.02, z + 0.42))
    h.box("slate", (-END + 0.2, FRONT - 0.075, top - 0.16), (END - 0.2, FRONT + 0.02, top), 0.02)  # the wall plate
    # the back and the gable ends, whose boards run up under the roof
    n = 8
    step = 2 * END / n
    for i in range(n):
        x = -END + i * step
        h.box("board", (x + 0.016, BACK - 0.05, 0.1), (x + step - 0.016, BACK + 0.035, top), 0.03)
    edges = [FRONT - 0.03, FRONT + 0.24]
    n = 6
    edges += [edges[1] + (BACK - 0.21 - edges[1]) * (i + 1) / n for i in range(n)] + [BACK + 0.03]
    for y0, y1 in zip(edges, edges[1:]):
        y0, y1 = y0 + 0.016, y1 - 0.016
        ys = [y0, RIDGE, y1] if y0 < RIDGE < y1 else [y0, y1]
        outline = [(y0, 0.1), (y1, 0.1)] + [(y, underside(max(FRONT, min(BACK, y))) - 0.02) for y in ys[::-1]]
        colour = "corner" if y0 < FRONT + 0.1 or y1 > BACK - 0.1 else "board"
        for s in (-1, 1):
            h.profile(colour, outline, s * (END - 0.03), 0.09, 0.026)
    # the sill the boards stand on, with a gap for the door
    for x0, x1 in ((-END - 0.03, d0 - 0.07), (d1 + 0.07, END + 0.03)):
        h.box("slate", (x0 - 0.03, FRONT - 0.13, 0), (x1 + 0.03, FRONT + 0.1, 0.15), 0.03)
    for s in (-1, 1):
        x0, x1 = sorted((s * (END - 0.1), s * (END + 0.06)))
        h.box("slate", (x0, FRONT, 0), (x1, BACK + 0.06, 0.15), 0.03)
    h.box("slate", (-END, BACK - 0.1, 0), (END, BACK + 0.065, 0.15), 0.03)


def window(h):
    """Two panes in a navy frame, over a pale sill and under a tiled awning."""
    x, y, z0, z1, w = WINDOW_X, FRONT - 0.035, 0.86, 1.98, 0.42
    h.box("navy", (x - w, y - 0.045, z0), (x + w, y + 0.03, z1), 0.012)
    low = z0 + 0.36
    for s in (-1, 1):
        a, b = sorted((x + s * 0.05, x + s * (w - 0.055)))
        h.box("glass_low", (a, y - 0.052, z0 + 0.13), (b, y, low))
        h.box("glass", (a, y - 0.052, low), (b, y, z1 - 0.06))
    for s in (-1, 1):  # the seams between the boards under it
        h.box("seam", (x + s * 0.17 - 0.014, y - 0.004, 0.12), (x + s * 0.17 + 0.014, y + 0.02, z0))
    h.box("inlay", (x - w - 0.02, y - 0.09, z0 - 0.02), (x + w + 0.02, y + 0.02, z0 + 0.09), 0.014)
    reach, drop, top = 0.32, 0.24, 2.36
    slope, long = math.atan2(drop, reach), math.hypot(reach, drop)

    def place(across, down, off):
        y = FRONT - down * math.cos(slope) - off * math.sin(slope)
        return Vector((x + across, y, top - down * math.sin(slope) + off * math.cos(slope)))

    h.tiles("awning", 1.0, 5, ((0.0, long),), 0.055, place)
    for s in (-1, 1):  # its brackets
        h.profile(
            "navy",
            [(FRONT, top - 0.03), (FRONT, top - drop - 0.07), (FRONT - reach, top - drop - 0.035)],
            x + s * 0.46,
            0.035,
        )


def door(h):
    """A green door with a pale inlay, hinged on the right as in the game's own frames."""
    x, w, top = DOOR_X, DOOR[0] / 2, DOOR[1]
    y = FRONT
    for x0, x1 in ((x - w - 0.07, x - w), (x + w, x + w + 0.07)):
        h.box("navy", (x0, y - 0.06, 0), (x1, y + 0.1, top + 0.08), 0.01)
    h.box("navy", (x - w, y - 0.06, top), (x + w, y + 0.1, top + 0.08), 0.01)
    h.box("steel", (x - w, y - 0.05, 0), (x + w, y + INSIDE, 0.03))
    fixed, h.parts = h.parts, []
    h.box("door", (x - w + 0.005, y, 0.035), (x + w - 0.005, y + 0.05, top - 0.005), 0.01)
    a, b, lo, hi, bar = x - w + 0.17, x + w - 0.1, 0.24, top - 0.2, 0.055
    for x0, x1, z0, z1 in (
        (a, a + bar, lo, hi),
        (b - bar, b, lo, hi),
        (a + bar, b - bar, lo, lo + bar),
        (a + bar, b - bar, hi - bar, hi),
    ):
        h.box("inlay", (x0, y - 0.014, z0), (x1, y + 0.02, z1))
    h.box("navy", (x - w + 0.03, y - 0.012, 0.84), (x - w + 0.13, y + 0.02, 1.04))
    h.parts.append(kit.sphere("knob", 0.055, (x - w + 0.08, y - 0.035, 0.94), h.mat("knob"), segments=10, rings=6))
    leaf = kit.door_leaf(h.parts, "swing_right", (x + w - 0.005, y, 0))
    h.parts = fixed
    return leaf


def roof(h):
    half = WIDTH / 2 - 0.02
    t = 0.07 / math.cos(PITCH)
    a, b = RIDGE - RUN, RIDGE + RUN
    deck = [(a, EAVE - t), (RIDGE, TOP - t), (b, EAVE - t), (b, EAVE + t), (RIDGE, TOP + t), (a, EAVE + t)]
    h.profile("fascia", deck, 0, 2 * half)
    for x in (-half, half):  # the boards along the gables' edges
        under, over = 0.17 / math.cos(PITCH), 0.13 / math.cos(PITCH)
        edge = [(a, EAVE - under), (RIDGE, TOP - under), (b, EAVE - under)]
        edge += [(b, EAVE + over), (RIDGE, TOP + over), (a, EAVE + over)]
        h.profile("fascia", edge, x, 0.09, 0.02)
    long = (LENGTH + 0.07) / 3
    for side in (-1, 1):

        def place(across, down, off, side=side):
            off += 0.1
            y = RIDGE + side * (down * math.cos(PITCH) + off * math.sin(PITCH))
            return Vector((across, y, TOP - down * math.sin(PITCH) + off * math.cos(PITCH)))

        h.tiles("tile", 2 * half - 0.06, 8, [(k * long, (k + 1) * long) for k in range(3)], 0.15, place)
    # round tiles along the ridge, with a collar where two meet
    z = TOP + 0.12
    h.cylinder("tile", 0.17, 2 * half + 0.04, (0, RIDGE, z), axis="X", segments=16)
    for i in range(9):
        h.cylinder("tile", 0.2, 0.09, ((i - 4) * (half - 0.02) / 4, RIDGE, z), axis="X", segments=16)


def saddle(low, high, reach, flat):
    """The (y, z) outline of a slab bent over the ridge: from `low` to `high` off the slopes,
    `reach` down each of them, and level on top at `flat` above the ridge."""

    def at(side, down, off):
        y = RIDGE + side * (down * math.cos(PITCH) + off * math.sin(PITCH))
        return (y, TOP - down * math.sin(PITCH) + off * math.cos(PITCH))

    level = (high / math.cos(PITCH) - flat) / math.tan(PITCH)
    under = [at(-1, reach, low), (RIDGE, TOP + low / math.cos(PITCH)), at(1, reach, low)]
    return under + [at(1, reach, high), (RIDGE + level, TOP + flat), (RIDGE - level, TOP + flat), at(-1, reach, high)]


def telescope(h):
    """Two upright tubes, hollow and open at the top, on a crossbar over a round stepped mount.
    The mount stands on a saddle over the ridge, higher than the tiles' rolls and three of them
    wide, so that its sides come down in the pans and every roll ends against it."""
    x, y = SCOPE_X, RIDGE
    h.profile("plate", saddle(0.0, 0.4, 0.64, 0.44), x, 1.46, 0.03)
    h.profile("mount", saddle(0.3, 0.47, 0.5, 0.5), x, 1.26, 0.03)
    for s in (-1, 1):  # the clamps over its front edge, clear of the rolls
        clamp = [q for q in saddle(0.345, 0.45, 0.68, 0.45) if q[0] < RIDGE - 0.6]
        clamp += [q for q in saddle(0.345, 0.45, 0.48, 0.45) if q[0] < RIDGE - 0.4][::-1]
        h.profile("mount", clamp, x + s * 0.44, 0.15, 0.02)
    # round steps, one closed outline from the top down
    steps, bevel = ((0.36, 0.76), (0.47, 0.67), (0.58, 0.58)), 0.035
    outline = [(0.0, TOP + steps[0][1])]
    for i, (radius, top) in enumerate(steps):
        outline += [(radius - bevel, TOP + top), (radius, TOP + top - bevel)]
        outline.append((radius, TOP + (steps[i + 1][1] if i < 2 else 0.1)))
    outline.append((0.0, TOP + 0.1))
    ob = kit.lathe("mount", outline[::-1], (x, y, 0), h.mat("mount"), 36)
    kit.smooth(ob, 40)
    h.parts.append(ob)
    z = TOP + steps[0][1]
    bar = z + 0.45
    h.cylinder("tube", 0.19, 0.3, (x, y, z + 0.13))
    h.cylinder("plate", 0.15, 0.2, (x, y, z + 0.32), bevel=0.0)
    # its ends stop inside the tubes' walls: the round walls curve away from it at the sides, so shorter
    # ones would show there, and longer ones would come out in the hollow
    h.cylinder("tube", 0.16, 0.59, (x, y, bar), axis="X", bevel=0.0)
    for s in (-1, 1):
        outside, inside = 0.26, 0.19
        foot, top = bar - 0.37, bar + 0.4
        # one closed outline, up the outside, over the lip and down the inside to a floor: an open
        # one leaves it to chance which way a wall faces, and those facing away aren't drawn
        lip, floor = top - 0.13, foot + 0.1
        outline = [(0.0, foot), (outside - 0.04, foot), (outside, foot + 0.04), (outside, lip)]
        outline += [(outside + 0.035, lip + 0.03), (outside + 0.035, top - 0.02), (outside, top), (inside, top)]
        outline += [(inside, floor), (0.0, floor)]
        ob = kit.lathe("tube", outline, (x + s * 0.49, y, 0), h.mat("tube"), 24)
        uv = ob.data.uv_layers.active.data
        for face in ob.data.polygons:
            middle = face.center
            away = math.hypot(middle.x, middle.y)
            if away < inside and middle.z > floor - 0.01:
                colour = "lens" if middle.z < floor + 0.01 else "plate"
            elif middle.z > lip:
                colour = "lip"
            else:
                continue
            for k in face.loop_indices:
                uv[k].uv = ((h.palette.keys.index(colour) + 0.5) / len(h.palette.keys), 0.5)
        kit.smooth(ob, 40)
        h.parts.append(ob)


def build(name, out, blend):
    h = House(name)
    walls(h)
    window(h)
    leaf = door(h)
    roof(h)
    if h.telescope:
        telescope(h)
    model = kit.join(h.parts, name)
    kit.apply_transforms(model)
    kit.export([model, leaf], name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    names = [kit.variant(HOUSES)[0]] if "--variant" in sys.argv else list(HOUSES)
    for name in names:
        build(name, out, blend)
