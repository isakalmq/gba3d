"""Route 104's two buildings (Rustboro tileset): the Pretty Petal flower shop and Mr. Briney's
cottage.

    blender -b --factory-startup -P tools/blender/overworld/route104_building.py \
        [-- OUTDIR] [--variant flower_shop|briney_cottage] [--blend FILE]

  flower_shop     (0x248-0x265, 6x4) a corrugated orange roof over a red fascia, pale green
                  boards, a striped awning over the door and flower boxes along the front
  briney_cottage  (0x268-0x284, 5x4) a weathered plank roof in two steps, a blue striped
                  valance, walls of bamboo and two oars leaning beside the open door

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5
tiles north of its south edge at ground level, as for the Petalburg houses. The back row is roof
the player walks behind, so no wall reaches into it.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

FRONT = -1.34  # the front wall's face, just inside the footprint's south edge
BACK = 1.25
RECESS = 0.2  # how far a door stands behind the wall's face

SHOP = {
    "navy": "#474f6e",
    "steel": "#83838f",
    "wall": "#a9d3b0",
    "board": "#8cc094",
    "leaf": "#7da84e",
    "box": "#8fc48b",
    "post": "#c2c084",
    "cream": "#eceacb",
    "cream_shade": "#cfcda3",
    "roof": "#ef9270",
    "rib": "#ffbd84",
    "groove": "#df6d62",
    "fascia": "#cd4052",
    "white": "#fdfaf6",
    "pink": "#eebfb4",
    "petal": "#fffbe4",
    "heart": "#f2c86a",
    "step": "#b2b392",
}
COTTAGE = {
    "navy": "#474f6e",
    "steel": "#6a6a80",
    "plank": "#b59c62",
    "plank_light": "#c9b077",
    "plank_dark": "#a18a55",
    "worn": "#a4805a",
    "edge": "#eccb92",
    "blue": "#7aaed0",
    "lilac": "#b8bcec",
    "bamboo": "#bcbc4e",
    "bamboo_dark": "#a09c38",
    "tie": "#a87848",
    "post": "#c4a76a",
    "oar": "#d9d27c",
    "blade": "#efe9a6",
    "sill": "#83838f",
}


class Builder:
    def __init__(self, name, colours):
        kit.reset()
        self.palette = kit.Palette(name, colours, rough=0.8)
        self.glass = kit.material("glass", base="#9cc8ec", rough=0.25)
        self.parts = []

    def mat(self, colour):
        return self.glass if colour == "glass" else self.palette[colour]

    def box(self, colour, lo, hi, bevel=0.0):
        ob = kit.box_minmax("box", lo, hi, self.mat(colour), bevel, 1)
        self.parts.append(ob)
        return ob

    def side(self, colour, outline, x0, x1, bevel=0.0):
        """A side profile (y, z) carried across from x0 to x1."""
        ob = kit.extrude("side", outline, x1 - x0, mat=self.mat(colour), bevel=bevel)
        if bevel:
            ob.modifiers[-1].segments = 1
        ob.rotation_euler.z = math.pi / 2
        ob.location = ((x0 + x1) / 2, 0, 0)
        self.parts.append(ob)

    def front(self, colour, outline, y, depth):
        """An upright slab (x, z) whose front face stands at y."""
        self.parts.append(kit.extrude("front", outline, depth, loc=(0, y + depth / 2, 0), mat=self.mat(colour)))

    def rod(self, colour, a, b, radius, segments=8):
        self.parts.append(kit.tube("rod", [a, b], radius, self.mat(colour), segments))

    def export(self, name, out, blend):
        model = kit.join(self.parts, name)
        kit.apply_transforms(model)
        kit.export([model], name, out, blend)


def along(a, b, t):
    return tuple(p + (q - p) * t for p, q in zip(a, b, strict=True))


def slab(a, b, thick, t0=0.0, t1=1.0, lift=0.0):
    """The side outline of a board from t0 to t1 of the slope a-b (y, z), `lift` above it."""
    run, rise = b[0] - a[0], b[1] - a[1]
    length = math.hypot(run, rise)
    up = (-rise / length, run / length) if run > 0 else (rise / length, -run / length)
    p, q = along(a, b, t0), along(a, b, t1)
    return [
        (e[0] + up[0] * h, e[1] + up[1] * h) for e, h in ((p, lift), (q, lift), (q, lift + thick), (p, lift + thick))
    ]


def shell(b, colour, x0, x1, height, door, top):
    """Walls up to `height` with a doorway `door` (x0, x1) wide and `top` high in the front."""
    d0, d1 = door
    outline = [(x1, 0), (x1, height), (x0, height), (x0, 0), (d0, 0), (d0, top), (d1, top), (d1, 0)]
    b.front(colour, outline, FRONT, RECESS)
    b.box(colour, (x0, FRONT + RECESS, 0), (x1, BACK, height))


def flower_shop():
    b = Builder("flower_shop", SHOP)
    x0, x1, eave = -2.86, 2.86, 2.3
    door = (-0.86, -0.1)  # its middle is the third column's
    middle = sum(door) / 2
    shell(b, "wall", x0, x1, eave, door, 1.42)
    b.box("navy", (x0 - 0.03, FRONT + 0.02, 0), (door[0], BACK + 0.03, 0.08))
    b.box("navy", (door[1], FRONT + 0.02, 0), (x1 + 0.03, BACK + 0.03, 0.08))
    # weatherboards on every wall: a thin darker lap each
    for i in range(6):
        z = 0.72 + i * 0.27
        b.box("board", (x0 + 0.1, FRONT - 0.014, z), (-1.3, FRONT, z + 0.07))
        b.box("board", (0.4, FRONT - 0.014, z), (x1 - 0.1, FRONT, z + 0.07))
        for x in (x0, x1):
            b.box("board", (x - 0.014, FRONT + 0.2, z), (x + 0.014, BACK - 0.1, z + 0.07))
        b.box("board", (x0 + 0.1, BACK, z), (x1 - 0.1, BACK + 0.014, z + 0.07))
    # corner posts with a green foot
    for sx in (-1, 1):
        for y, sy in ((FRONT, -1), (BACK, 1)):
            xs = sorted((sx * (x1 + 0.05), sx * (x1 - 0.2)))
            ys = sorted((y + sy * 0.05, y - sy * 0.2))
            b.box("post", (xs[0], ys[0], 0), (xs[1], ys[1], eave), 0.02)
            b.box("leaf", (xs[0] - 0.015, ys[0] - 0.015, 0), (xs[1] + 0.015, ys[1] + 0.015, 0.4), 0.02)
    # windows: navy frame, pane over a lower light with its bar
    for x in (-2.24, 1.26, 2.24):
        z0, z1, w = 0.86, 1.9, 0.3
        b.box("steel", (x - w - 0.05, FRONT - 0.03, z0 - 0.05), (x + w + 0.05, FRONT, z1 + 0.05), 0.01)
        b.box("navy", (x - w, FRONT - 0.045, z0), (x + w, FRONT, z1))
        b.box("glass", (x - w + 0.05, FRONT - 0.055, z0 + 0.4), (x + w - 0.05, FRONT, z1 - 0.05))
        b.box("glass", (x - w + 0.05, FRONT - 0.055, z0 + 0.09), (x + w - 0.05, FRONT, z0 + 0.34))
        shine = [(x - 0.2, z0 + 0.5), (x - 0.1, z0 + 0.5), (x + 0.16, z1 - 0.12), (x + 0.06, z1 - 0.12)]
        b.front("white", shine, FRONT - 0.058, 0.01)
    # flower boxes along the front, either side of the door
    for a0, a1 in ((x0 + 0.24, -1.32), (0.36, x1 - 0.24)):
        b.box("leaf", (a0, FRONT - 0.13, 0), (a1, FRONT, 0.2), 0.015)
        b.box("box", (a0 + 0.01, FRONT - 0.12, 0.18), (a1 - 0.01, FRONT, 0.5))
        b.box("leaf", (a0, FRONT - 0.14, 0.48), (a1, FRONT, 0.58), 0.02)
        n = round((a1 - a0) / 0.27)
        for i in range(n):
            x, z = a0 + (i + 0.5) * (a1 - a0) / n, 0.37 if i % 2 else 0.31
            y = FRONT - 0.12
            for k in range(4):
                a = math.pi / 2 * k
                at = (x + 0.052 * math.cos(a), y, z + 0.052 * math.sin(a))
                b.parts.append(kit.sphere("petal", 0.045, at, b.mat("petal"), 7, 5, (1, 0.45, 1)))
            b.parts.append(kit.sphere("heart", 0.03, (x, y - 0.012, z), b.mat("heart"), 6, 4, (1, 0.6, 1)))
    # the entrance: glass doors at the back of the opening, between two cream pillars
    back = FRONT + RECESS
    b.box("navy", (door[0], back - 0.02, 0), (door[1], back + 0.02, 1.42))
    for lo, hi in ((door[0] + 0.06, middle - 0.03), (middle + 0.03, door[1] - 0.06)):
        b.box("glass", (lo, back - 0.03, 0.14), (hi, back, 1.34))
    b.box("step", (door[0], FRONT - 0.1, 0), (door[1], back, 0.045), 0.01)
    for lo, hi in ((door[0] - 0.29, door[0] - 0.01), (door[1] + 0.01, door[1] + 0.29)):
        b.box("cream", (lo, FRONT - 0.13, 0), (hi, FRONT + 0.02, 1.4), 0.025)
        b.box("cream_shade", (lo - 0.02, FRONT - 0.15, 0), (hi + 0.02, FRONT + 0.02, 0.14), 0.02)
    # the striped awning, with a scalloped edge
    a0, a1, stripes = -1.93, 0.93, 16
    top, low = (FRONT + 0.01, 2.06), (FRONT - 0.42, 1.62)
    w = (a1 - a0) / stripes
    for i in range(stripes):
        colour = "pink" if i % 2 else "white"
        b.side(colour, slab(low, top, 0.035), a0 + i * w, a0 + (i + 1) * w)
        lap = [(a0 + i * w, 1.64), (a0 + i * w, 1.52), (a0 + (i + 0.25) * w, 1.47)]
        lap += [(a0 + (i + 0.75) * w, 1.47), (a0 + (i + 1) * w, 1.52), (a0 + (i + 1) * w, 1.64)]
        b.front(colour, lap, low[0] - 0.015, 0.03)
    # the roof: a corrugated slope each side of the ridge, and the red fascia under the front
    r0, r1 = x0 - 0.12, x1 + 0.12
    ridge = (0.35, 3.62)
    south, north = (FRONT - 0.12, 2.74), (BACK + 0.12, 2.74)
    gable = [(south[0] + 0.06, eave - 0.02), (north[0] - 0.06, eave - 0.02), (north[0] - 0.06, north[1]), ridge]
    b.side("steel", [*gable, (south[0] + 0.06, south[1])], r0 + 0.05, r1 - 0.05)
    for foot in (south, north):
        b.side("roof", slab(foot, ridge, 0.07), r0, r1, 0.01)
        n = 21
        for i in range(n):
            x = r0 + 0.3 + (i + 0.5) * (r1 - r0 - 0.6) / n
            b.side("rib", slab(foot, ridge, 0.035, 0.02, 0.9, 0.065), x - 0.062, x + 0.03)
            b.side("groove", slab(foot, ridge, 0.012, 0.02, 0.9, 0.065), x + 0.03, x + 0.085)
        face = sorted((foot[0], foot[0] + (0.08 if foot is south else -0.08)))
        b.box("fascia", (r0, face[0], eave - 0.02), (r1, face[1], south[1] + 0.07), 0.012)
        b.box("navy", (r0 - 0.012, face[0] - 0.012, eave - 0.07), (r1 + 0.012, face[1] + 0.012, eave - 0.01))
    b.box("rib", (r0 - 0.01, ridge[0] - 0.13, ridge[1] + 0.0), (r1 + 0.01, ridge[0] + 0.13, ridge[1] + 0.13), 0.04)
    b.export("flower_shop", *OUT)


def briney_cottage():
    b = Builder("briney_cottage", COTTAGE)
    x0, x1, eave = -2.36, 2.36, 1.98
    door = (-0.55, 0.4)
    top = 1.42
    shell(b, "steel", x0, x1, eave, door, top)

    # walls of upright bamboo, tied with a cord
    def bamboo(a0, a1, y, height):
        n = round((a1 - a0) / 0.125)
        w = (a1 - a0) / n
        for i in range(n):
            x = a0 + (i + 0.5) * w
            tall = height - 0.05 * (i % 3 == 1) - 0.03 * (i % 2)
            colour = "bamboo_dark" if i % 4 == 2 else "bamboo"
            b.parts.append(kit.cylinder("cane", w * 0.49, tall, (x, y, 0.06 + tall / 2), b.mat(colour), 7))
        b.box("tie", (a0, y - 0.075, height * 0.66), (a1, y, height * 0.66 + 0.05))

    bamboo(-1.92, door[0] - 0.04, FRONT - 0.02, 1.24)
    bamboo(door[1] + 0.04, 1.92, FRONT - 0.02, 1.24)
    for x, s in ((x0, -1), (x1, 1)):
        n = 17
        for i in range(n):
            y = FRONT + 0.3 + i * (BACK - FRONT - 0.5) / (n - 1)
            colour = "bamboo_dark" if i % 4 == 2 else "bamboo"
            b.parts.append(kit.cylinder("cane", 0.066, 1.5, (x + s * 0.01, y, 0.81), b.mat(colour), 7))
        b.box("tie", (x + s * 0.05 - 0.035, FRONT + 0.25, 0.9), (x + s * 0.05 + 0.035, BACK - 0.15, 0.95))
    # square corner posts on a worn foot
    for sx in (-1, 1):
        for y, sy in ((FRONT, -1), (BACK, 1)):
            xs = sorted((sx * (x1 + 0.06), sx * (x1 - 0.32)))
            ys = sorted((y + sy * 0.09, y - sy * 0.24))
            b.box("navy", (xs[0], ys[0], 0), (xs[1], ys[1], eave))
            b.box("post", (xs[0] - 0.02, ys[0] - 0.02, 0.38), (xs[1] + 0.02, ys[1] + 0.02, 1.4), 0.02)
            for k in range(2):
                z = 0.03 + k * 0.17
                b.box("worn", (xs[0] - 0.03, ys[0] - 0.03, z), (xs[1] + 0.03, ys[1] + 0.03, z + 0.13), 0.02)
    # the open door: a dark room behind the wall's face, and its sill
    b.box("navy", (door[0], FRONT + RECESS - 0.02, 0), (door[1], FRONT + RECESS + 0.02, top))
    for x in (door[0], door[1]):
        b.box("navy", (x - 0.05, FRONT - 0.05, 0), (x + 0.05, FRONT + 0.03, top))
    b.box("sill", (door[0] - 0.04, FRONT - 0.1, 0), (door[1] + 0.04, FRONT + RECESS, 0.045), 0.01)
    # two oars leaning on the wall, blades down
    for x in (-1.24, -0.76):
        foot, head = (x, FRONT - 0.3, 0.04), (x, FRONT - 0.1, 1.5)
        b.rod("oar", along(foot, head, 0.2), head, 0.032)
        blade = kit.box("blade", (0.2, 0.045, 0.44), along(foot, head, 0.16), b.mat("blade"), 0.02, 2)
        blade.rotation_euler.x = -math.atan2(0.2, 1.46)
        b.parts.append(blade)
    # the blue striped valance under the eave
    n = 20
    w = (x1 - x0 - 0.1) / n
    for i in range(n):
        x = x0 + 0.05 + i * w
        b.side("lilac" if i % 2 else "blue", slab((FRONT - 0.3, 1.5), (FRONT, 1.86), 0.03), x, x + w)
        b.box("lilac" if i % 2 else "blue", (x, FRONT - 0.315, 1.4), (x + w, FRONT - 0.285, 1.52))
    # the plank roof: a long front slope, and a cap raised over the ridge at the back
    r0, r1 = x0 - 0.14, x1 + 0.14
    ridge = (0.55, 3.1)
    south, north = (FRONT - 0.2, 2.02), (BACK + 0.16, 2.3)
    body = [(south[0] + 0.05, eave - 0.06), (north[0] - 0.05, eave - 0.06), (north[0] - 0.05, north[1]), ridge]
    b.side("steel", [*body, (south[0] + 0.05, south[1])], r0 + 0.05, r1 - 0.05)
    shades = ("plank", "plank_light", "plank", "plank_dark")

    def planks(a, c, count, thick, lift, t0, t1, shift):
        w = (r1 - r0) / count
        for i in range(count):
            colour = shades[(i * 3 + shift) % 4]
            ragged = 0.012 * ((i * 7 + shift) % 3)
            x = r0 + i * w
            b.side(colour, slab(a, c, thick, t0 - ragged, t1, lift), x + 0.018, x + w - 0.018, 0.01)
            if (i + shift) % 3 == 0:  # a worn end
                b.side("worn", slab(a, c, 0.012, t0 - ragged, t0 + 0.07, lift + thick), x + 0.03, x + w * 0.6)

    planks(south, ridge, 10, 0.07, 0.0, 0.0, 0.74, 0)
    planks(north, ridge, 10, 0.07, 0.0, 0.0, 0.9, 1)
    b.side("navy", slab(south, ridge, 0.1, 0.7, 1.0), r0 + 0.02, r1 - 0.02)
    planks(south, ridge, 8, 0.07, 0.09, 0.68, 1.0, 2)
    b.side("edge", slab(south, ridge, 0.03, 0.765, 0.79, 0.16), r0, r1)
    b.box("navy", (r0 + 0.03, ridge[0] - 0.12, ridge[1]), (r1 - 0.03, ridge[0] + 0.16, ridge[1] + 0.17))
    b.box("edge", (r0, ridge[0] - 0.15, ridge[1] + 0.15), (r1, ridge[0] + 0.19, ridge[1] + 0.21), 0.02)
    b.box("navy", (r0 + 0.02, south[0] - 0.01, south[1] - 0.12), (r1 - 0.02, south[0] + 0.06, south[1] + 0.0))
    b.export("briney_cottage", *OUT)


OUT = kit.cli(kit.OVERWORLD_OUT)
MODELS = {"flower_shop": flower_shop, "briney_cottage": briney_cottage}
# both unless --variant names one: CI's export check runs the script with no options
for build in [kit.variant(MODELS)[1]] if "--variant" in sys.argv else MODELS.values():
    build()
