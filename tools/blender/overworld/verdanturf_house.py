"""Verdanturf Town's log houses: yellow boards, two round posts and a roof of green half-round tiles.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/verdanturf_house.py \
        [-- OUTDIR] [--variant verdanturf_house|verdanturf_house_wide] [--blend FILE]

writes both sizes to godot/assets/overworld, or only --variant's. Read off the Mauville
tileset (0x388-0x3a1, 16 px a tile): four tiles wide with the door in the second column and
a window right of it, or five with the door in the middle between two windows. The roof is
columns of wide tiles with a narrow one between each pair, two pairs to a map tile, under a
yellow log along the ridge. Units are tiles and the front faces -Y. The origin is the middle
of the footprint's width, 1.5 tiles north of its south edge, as for the Petalburg houses,
whose depth, pitch and door height these share. The footprint's top row is roof the player
walks behind.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

# width, the door's middle, the windows' middles
HOUSES = {
    "verdanturf_house": (4, -0.5, (0.5,)),
    "verdanturf_house_wide": (5, 0.0, (-1.0, 1.0)),
}
COLOURS = {
    "navy": "#474f6e",
    "slate": "#6b6b80",
    "board": "#ecd68a",
    "seam": "#cb9450",
    "log": "#f4e19a",
    "log_end": "#c08f50",
    "trim": "#f8ecb4",
    "frame": "#dcb068",
    "plinth": "#cad8ee",
    "plinth_top": "#a9bce4",
    "tile": "#48aa66",
    "tile_low": "#3a9559",
    "deck": "#2f4a5c",
    "steel": "#9aa3bd",
}
# the wall's face, the back wall's, the ridge, the eaves' reach from it and their height
FRONT, BACK, RIDGE, RUN, EAVE, RISE = -1.36, 1.0, -0.2, 1.42, 2.6, 0.82
PITCH = math.atan2(RISE, RUN)
LENGTH = math.hypot(RUN, RISE)
TOP = EAVE + RISE
POST_IN = 0.72  # posts stand this far inside the footprint's ends
DOOR = (0.86, 2.0)  # the opening
INSIDE = 1.0  # how far the dark behind the door goes in


class House:
    def __init__(self, name):
        self.name = name
        self.width, self.door_x, self.windows = HOUSES[name]
        self.end = self.width / 2 - 0.13  # the end walls' faces
        kit.reset()
        self.palette = kit.Palette("verdanturf_house", COLOURS, rough=0.75)
        self.glass = {
            "glass": kit.material("glass", base="#6db4f0", rough=0.25),
            "glass_low": kit.material("glass_low", base="#a9bbe6", rough=0.25),
        }
        self.inside = kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9)
        self.parts = []

    def mat(self, colour):
        return self.glass.get(colour) or self.palette[colour]

    def box(self, colour, lo, hi, bevel=0.0, segments=1):
        self.parts.append(kit.box_minmax("box", lo, hi, self.mat(colour), bevel, segments))
        return self.parts[-1]

    def profile(self, colour, outline, x, depth, bevel=0.0):
        """A (y, z) outline extruded along x, centred on x."""
        ob = kit.extrude("profile", outline, depth, loc=(x, 0, 0), mat=self.mat(colour), bevel=bevel, segments=1)
        ob.rotation_euler.z = math.pi / 2
        self.parts.append(ob)
        return ob


def underside(y):
    return TOP - abs(y - RIDGE) * RISE / RUN - 0.06


def walls(h):
    end, d0, d1 = h.end, h.door_x - DOOR[0] / 2, h.door_x + DOOR[0] / 2
    gable = [(FRONT, 0.02), (BACK, 0.02), (BACK, underside(BACK)), (RIDGE, underside(RIDGE)), (FRONT, underside(FRONT))]
    shell = h.profile("seam", gable, 0, 2 * end - 0.06)
    kit.cut(shell, (d0, FRONT - 0.5, -0.2), (d1, FRONT + INSIDE, DOOR[1]), h.inside)
    # the pale footing, in front of the lowest board, with a gap for the door
    for x0, x1 in ((-end - 0.02, d0 - 0.07), (d1 + 0.07, end + 0.02)):
        h.box("plinth", (x0, FRONT - 0.05, 0), (x1, FRONT + 0.1, 0.4), 0.012)
        h.box("plinth_top", (x0, FRONT - 0.045, 0.4), (x1, FRONT + 0.1, 0.5), 0.012)
    for s in (-1, 1):
        x0, x1 = sorted((s * (end - 0.1), s * (end + 0.016)))
        h.box("plinth", (x0, FRONT + 0.05, 0), (x1, BACK + 0.05, 0.4), 0.012)
        h.box("plinth_top", (x0, FRONT + 0.05, 0.4), (x1, BACK + 0.045, 0.5), 0.012)
    h.box("plinth", (-end, BACK - 0.1, 0), (end, BACK + 0.05, 0.4), 0.012)
    # round-edged boards, with the darker wall showing in the seams
    n, z0 = 7, 0.5
    step = (2.72 - z0) / n
    for i in range(n):
        lo, hi = z0 + i * step + 0.012, z0 + (i + 1) * step - 0.022
        for x0, x1 in ((-end, d0 - 0.07), (d1 + 0.07, end)) if lo < DOOR[1] else ((-end, end),):
            h.box("board", (x0, FRONT - 0.035, lo), (x1, FRONT + 0.05, min(hi, 2.66)), 0.022)
        h.box("board", (-end, BACK - 0.05, lo), (end, BACK + 0.035, min(hi, 2.66)), 0.022)
    # the gable ends' boards run on up under the roof, cut to its slope
    zs = [z0 + i * step for i in range(20)]
    for a, b in zip(zs, zs[1:]):
        lo, hi = a + 0.012, b - 0.022
        reach = lambda z: (TOP - 0.08 - z) * RUN / RISE  # noqa: E731 - half the gable's width at z
        y = [(max(FRONT, RIDGE - reach(z)), min(BACK, RIDGE + reach(z))) for z in (lo, hi)]
        if y[0][1] - y[0][0] < 0.2:
            break
        outline = [(y[0][0], lo), (y[0][1], lo), (y[1][1], hi), (y[1][0], hi)]
        if y[1][1] - y[1][0] < 0.1:  # the last one is a triangle under the ridge
            outline[2:] = [(RIDGE, TOP - 0.1)]
        for s in (-1, 1):
            h.profile("board", outline, s * (end - 0.03), 0.1, 0.015)
    # posts stand in front of the wall and carry the eaves
    for s in (-1, 1):
        x = s * (h.width / 2 - POST_IN)
        h.parts.append(
            kit.cylinder("post", 0.17, 2.72, (x, FRONT - 0.07, 1.36), h.mat("log"), 18, bevel=0.02, bevel_segments=1)
        )
        kit.smooth(h.parts[-1], 40)
        h.parts.append(kit.cylinder("foot", 0.2, 0.09, (x, FRONT - 0.07, 0.045), h.mat("slate"), 18))
    h.box("frame", (-end, FRONT - 0.08, 2.5), (end, FRONT, 2.64), 0.012)


def window(h, x):
    y, z0, z1, w = FRONT - 0.035, 1.12, 2.2, 0.38
    h.box("slate", (x - w, y - 0.02, z0), (x + w, y + 0.03, z1), 0.01)
    h.box("frame", (x - w + 0.04, y - 0.045, z0 + 0.04), (x + w - 0.04, y + 0.03, z1 - 0.04), 0.012)
    h.box("trim", (x - w + 0.09, y - 0.055, z0 + 0.1), (x + w - 0.09, y + 0.03, z1 - 0.1), 0.008)
    mid = (z0 + z1) / 2 + 0.01
    for colour, lo, hi in (("glass_low", z0 + 0.17, mid - 0.04), ("glass", mid + 0.04, z1 - 0.17)):
        h.box("slate", (x - w + 0.14, y - 0.06, lo - 0.02), (x + w - 0.14, y, hi + 0.02))
        h.box(colour, (x - w + 0.16, y - 0.066, lo), (x + w - 0.16, y, hi))
    h.box("frame", (x - w + 0.09, y - 0.075, mid - 0.025), (x + w - 0.09, y, mid + 0.025), 0.008)
    h.box("trim", (x - w - 0.02, y - 0.085, z0 - 0.02), (x + w + 0.02, y + 0.02, z0 + 0.06), 0.012)


def door(h):
    """A yellow door round one big pane, hinged on the right as in the game's own frames."""
    x, w, top = h.door_x, DOOR[0] / 2, DOOR[1]
    y = FRONT
    for x0, x1 in ((x - w - 0.08, x - w), (x + w, x + w + 0.08)):
        h.box("navy", (x0, y - 0.06, 0), (x1, y + 0.1, top + 0.08), 0.01)
    h.box("navy", (x - w, y - 0.06, top), (x + w, y + 0.1, top + 0.08), 0.01)
    h.box("steel", (x - w, y - 0.05, 0), (x + w, y + INSIDE, 0.03))
    fixed, h.parts = h.parts, []
    h.box("log", (x - w + 0.005, y, 0.035), (x + w - 0.005, y + 0.05, top - 0.005), 0.01)
    h.box("frame", (x - w + 0.1, y - 0.01, 0.3), (x + w - 0.1, y + 0.02, top - 0.13), 0.008)
    h.box("slate", (x - w + 0.13, y - 0.014, 0.36), (x + w - 0.13, y + 0.02, top - 0.16))
    h.box("glass", (x - w + 0.17, y - 0.02, 0.6), (x + w - 0.17, y + 0.02, top - 0.2))
    h.box("glass_low", (x - w + 0.17, y - 0.02, 0.42), (x + w - 0.17, y + 0.02, 0.6))
    h.parts.append(kit.sphere("knob", 0.05, (x - w + 0.065, y - 0.03, 0.93), h.mat("steel"), segments=10, rings=6))
    leaf = kit.door_leaf(h.parts, "swing_right", (x + w - 0.005, y, 0))
    h.parts = fixed
    return leaf


def roof(h):
    half = h.width / 2 - 0.02
    t = 0.07 / math.cos(PITCH)
    a, b = RIDGE - RUN, RIDGE + RUN
    deck = [(a, EAVE - t), (RIDGE, TOP - t), (b, EAVE - t), (b, EAVE + t), (RIDGE, TOP + t), (a, EAVE + t)]
    h.profile("deck", deck, 0, 2 * half)

    def tile(colour, side, x, d0, d1, w, height):
        """A half-round tile on one slope, from d0 to d1 down from the ridge."""
        n = 6
        arc = [(w * math.cos(math.pi * i / n), height * math.sin(math.pi * i / n) ** 0.6) for i in range(n + 1)]
        ob = kit.extrude("tile", arc, d1 - d0, mat=h.mat(colour), bevel=0.01, segments=1)
        kit.smooth(ob, 35)
        d = (d0 + d1) / 2
        ob.rotation_euler.x = -side * PITCH
        nz, ny = math.cos(PITCH), side * math.sin(PITCH)
        ob.location = (x, RIDGE + side * d * math.cos(PITCH) + ny * 0.065, TOP - d * math.sin(PITCH) + nz * 0.065)
        h.parts.append(ob)

    count = h.width * 2
    pitch = 2 * half / count
    for side in (-1, 1):
        start, stop = 0.1, LENGTH + 0.04
        for col in range(count):
            x = (col + 0.5) * pitch - half
            step = (stop - start) / 3
            for row in range(3):
                tile("tile", side, x, start + row * step, start + (row + 1) * step - 0.022, 0.175, 0.1)
            if col + 1 < count:
                short = (stop - 0.05 - start) / 4
                for row in range(4):
                    d = start + row * short
                    tile("tile_low", side, x + pitch / 2, d, d + short - 0.022, 0.065, 0.045)
    # the log along the ridge, its ends showing past the tiles
    log = kit.cylinder(
        "ridge", 0.15, 2 * half + 0.1, (0, RIDGE, TOP + 0.13), h.mat("log"), 16, axis="X", bevel=0.02, bevel_segments=1
    )
    kit.smooth(log, 40)
    h.parts.append(log)
    for s in (-1, 1):
        x = s * (half + 0.055)
        h.parts.append(kit.cylinder("end", 0.1, 0.02, (x, RIDGE, TOP + 0.13), h.mat("log_end"), 16, axis="X"))


def build(name, out, blend):
    h = House(name)
    walls(h)
    for x in h.windows:
        window(h, x)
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
