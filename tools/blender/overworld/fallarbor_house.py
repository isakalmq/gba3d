"""Fallarbor's houses: green boards under a roof of orange sheets held down by yellow battens.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/fallarbor_house.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all three to godot/assets/overworld, or only --variant's:

  fallarbor_house            the Move Relearner's, and the Fossil Maniac's on Route 114
  fallarbor_house_telescope  Professor Cozmo's, with his twin telescope on the ridge
  fallarbor_house_ash        the Glass Workshop on Route 113, its roof grey with ash

Read off the Fallarbor tileset (0x27d-0x2a6, 0x2de-0x30f, 0x320-0x329, 16 px a tile): one drawing,
four tiles wide, with the door in the second column and a window under a striped awning right of
it. A roof slope is three courses of sheets with a batten every half tile, under a smooth cap along
the ridge. Units are tiles and the front faces -Y. The origin is the middle of the footprint's
width, 1.5 tiles north of its south edge, as for the Verdanturf and Petalburg houses, whose depth,
pitch and door height these share. The footprint's top row is roof the player walks behind.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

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
    "sheet": "#e4812c",
    "lap": "#a9632c",
    "batten": "#ffcf58",
    "fascia": "#474f6e",
    "awning": "#e4812c",
    "awning_low": "#a9632c",
    "steel": "#9aa3bd",
    # the telescope
    "mount": "#5fb0b0",
    "ring": "#8cc9e4",
    "plate": "#84848f",
    "tube": "#b9c97a",
    "lip": "#e2ecab",
    "lens": "#474f6e",
}
ASH = {"sheet": "#81815a", "lap": "#5d5d3e", "batten": "#b3b394"}
HOUSES = {
    "fallarbor_house": ({}, False),
    "fallarbor_house_telescope": ({}, True),
    "fallarbor_house_ash": (ASH, False),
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
SCOPE_X = 0.72


class House:
    def __init__(self, name):
        kit.reset()
        colours, self.telescope = HOUSES[name]
        self.name = name
        self.palette = kit.Palette("fallarbor_house", COLOURS | colours, rough=0.75)
        self.glass = {
            "glass": kit.material("glass", base="#84c6e0", rough=0.25),
            "glass_low": kit.material("glass_low", base="#62aeb0", rough=0.25),
        }
        self.inside = kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9)
        self.parts = []

    def mat(self, colour):
        return self.glass.get(colour) or self.palette[colour]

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

    def on_slope(self, colour, side, x, down, size, lift, bevel=0.012):
        """A box lying on a slope of the roof: `side` -1 is the front, `down` its span from the
        ridge, `size` its width and thickness, `lift` how far its underside is off the deck."""
        width, thick = size
        middle, away = (down[0] + down[1]) / 2, lift + thick / 2
        y = RIDGE + side * (middle * math.cos(PITCH) + away * math.sin(PITCH))
        z = TOP - middle * math.sin(PITCH) + away * math.cos(PITCH)
        ob = kit.box("sheet", (width, down[1] - down[0], thick), mat=self.mat(colour), bevel=bevel, segments=1)
        ob.rotation_euler.x = -side * PITCH
        ob.location = (x, y, z)
        self.parts.append(ob)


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
            h.box("mark", (x0 + 0.012, FRONT - 0.03, DOOR[1] + 0.1), (x1 - 0.012, FRONT + 0.05, top), 0.012)
            continue
        colour = "corner" if i in (0, len(BOARDS) - 2) else "board"
        h.box(colour, (x0 + 0.014, FRONT - 0.035, 0.1), (x1 - 0.014, FRONT + 0.05, top), 0.018)
        if i in (1, 2, 5, 6):  # short marks of the grain, zigzag down the board
            for k in range(5):
                x = (x0 + x1) / 2 + (0.045 if k % 2 else -0.045)
                z = 0.62 + 0.37 * k + (0.08 if i % 2 else 0)
                h.box("mark", (x - 0.03, FRONT - 0.039, z), (x + 0.03, FRONT - 0.02, z + 0.2))
    # the back and the gable ends, whose boards run up under the roof
    n = 8
    step = 2 * END / n
    for i in range(n):
        x = -END + i * step
        h.box("board", (x + 0.014, BACK - 0.05, 0.1), (x + step - 0.014, BACK + 0.035, top), 0.018)
    edges = [FRONT - 0.03, FRONT + 0.24]
    n = 6
    edges += [edges[1] + (BACK - 0.21 - edges[1]) * (i + 1) / n for i in range(n)] + [BACK + 0.03]
    for y0, y1 in zip(edges, edges[1:]):
        y0, y1 = y0 + 0.014, y1 - 0.014
        ys = [y0, RIDGE, y1] if y0 < RIDGE < y1 else [y0, y1]
        outline = [(y0, 0.1), (y1, 0.1)] + [(y, underside(max(FRONT, min(BACK, y))) - 0.02) for y in ys[::-1]]
        colour = "corner" if y0 < FRONT + 0.1 or y1 > BACK - 0.1 else "board"
        for s in (-1, 1):
            h.profile(colour, outline, s * (END - 0.03), 0.09, 0.015)
    # the sill the boards stand on, with a gap for the door
    for x0, x1 in ((-END - 0.03, d0 - 0.07), (d1 + 0.07, END + 0.03)):
        h.box("slate", (x0, FRONT - 0.065, 0), (x1, FRONT + 0.1, 0.12), 0.012)
    for s in (-1, 1):
        x0, x1 = sorted((s * (END - 0.1), s * (END + 0.03)))
        h.box("slate", (x0, FRONT, 0), (x1, BACK + 0.06, 0.12), 0.012)
    h.box("slate", (-END, BACK - 0.1, 0), (END, BACK + 0.065, 0.12), 0.012)


def window(h):
    """Two panes in a navy frame, over a pale sill and under an awning of striped sheet."""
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
    reach, drop, top = 0.3, 0.24, 2.36
    slope = math.atan2(drop, reach)
    n = 5
    for i in range(2 * n + 1):
        wide = 0.98 / (2 * n + 1)
        cx = x - 0.49 + (i + 0.5) * wide
        thick = 0.05 if i % 2 else 0.032
        ob = kit.box("awning", (wide, math.hypot(reach, drop), thick), mat=h.mat("awning" if i % 2 else "awning_low"))
        ob.rotation_euler.x = slope
        ob.location = (cx, FRONT - reach / 2 - 0.02, top - drop / 2)
        h.parts.append(ob)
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
    battens = 8
    pitch = 2 * half / battens
    for side in (-1, 1):
        start, stop = 0.0, LENGTH + 0.05
        step = (stop - start) / 3
        for row in range(3):  # each course laps over the one below it
            d0, d1 = start + row * step, start + (row + 1) * step
            h.on_slope("lap", side, 0, (max(0.0, d0 - 0.02), d1), (2 * half - 0.02, 0.03), 0.045, 0.0)
            h.on_slope("sheet", side, 0, (d0, d1 - 0.045), (2 * half - 0.02, 0.03), 0.07)
        for i in range(battens):
            h.on_slope("batten", side, (i + 0.5) * pitch - half, (0.05, stop + 0.025), (0.13, 0.085), 0.07, 0.025)
    # the smooth cap along the ridge, a flat bar with its edges rounded off
    lap = 0.2
    z = TOP + 0.1
    cap = [(RIDGE - lap, z - 0.09), (RIDGE + lap, z - 0.09), (RIDGE + lap, z + 0.0), (RIDGE + 0.09, z + 0.075)]
    cap += [(RIDGE - 0.09, z + 0.075), (RIDGE - lap, z + 0.0)]
    h.profile("batten", cap, 0, 2 * half + 0.05, 0.025)


def telescope(h):
    """Two upright tubes, open at the top, on a crossbar over a round stepped mount."""
    x, y, z = SCOPE_X, RIDGE - 0.08, TOP + 0.12
    h.box("plate", (x - 0.7, y - 0.55, z - 0.42), (x + 0.7, y + 0.55, z - 0.04), 0.02)
    h.box("mount", (x - 0.75, y - 0.62, z - 0.06), (x + 0.75, y + 0.62, z + 0.12), 0.04)
    for s in (-1, 1):  # the bolts on its front
        h.box("ring", (x + s * 0.45 - 0.07, y - 0.66, z - 0.12), (x + s * 0.45 + 0.07, y - 0.5, z + 0.04), 0.02)
    z += 0.12
    for colour, radius, height in (("ring", 0.6, 0.12), ("mount", 0.47, 0.12), ("ring", 0.35, 0.1)):
        h.cylinder(colour, radius, height, (x, y, z + height / 2), segments=28, bevel=0.03)
        z += height
    h.cylinder("tube", 0.22, 0.4, (x, y, z + 0.2))
    bar = z + 0.46
    h.cylinder("tube", 0.19, 1.0, (x, y, bar), axis="X", bevel=0.0)
    for s in (-1, 1):
        outside, inside = 0.26, 0.19
        foot, top = bar - 0.42, bar + 0.6
        rim = [(0.0, foot), (outside - 0.04, foot), (outside, foot + 0.04), (outside, top - 0.12)]
        parts = (
            ("tube", rim + [(outside, top - 0.13)]),
            (
                "lip",
                [
                    (outside, top - 0.13),
                    (outside + 0.035, top - 0.1),
                    (outside + 0.035, top - 0.02),
                    (outside, top),
                    (inside, top),
                    (inside, top - 0.1),
                ],
            ),
            ("lens", [(inside, top - 0.1), (0.0, top - 0.06)]),
        )
        for colour, outline in parts:
            ob = kit.lathe("tube", outline, (x + s * 0.49, y, 0), h.mat(colour), 20)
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
