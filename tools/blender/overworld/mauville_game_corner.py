"""Mauville City's Game Corner: a shop front in a frame of light bulbs, an arched entrance before it
and a violet roof with tall windows.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/mauville_game_corner.py \
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/mauville_game_corner.glb.

Read off the Mauville tileset (0x2d1-0x2ec, 0x320 and 0x321, 16 px a tile), whose sun stands in the
north west:

  the frame   one brown band up both sides and across, its upper corners cut off. Every bulb has a
              shadow to its right and below, so they stand out. It has a dark edge on its inner side,
              where the shop front lies further back.
  the arch    the same again, half a tile further out (its feet are drawn 8 px lower). The two globes
              have a shadow below them and stand out, and so do the lamps over the arch.
  the front   mint glass with a white blind. The darker squares behind the orange stripe are what stands
              inside, seen through the glass, so they are painted on it. The pillars at the ends are
              pink with darker sides: round. The grilles on the blue board have no shadow: painted.
  the roof    one violet, darker at the ends for the light. Its windows are flat, and the ridge is
              notched above each of them but the outer two.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge. The footprint's top row is roof the player walks behind, and the arch stands
half a tile out onto the row before it.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "roof": "#dc9ee4",
    "brown": "#a06c74",
    "wall": "#d07eb0",
    "navy": "#414a6a",
    "slate": "#62627b",
    "grey": "#9c9ca4",
    "board": "#94b4de",
    "mint": "#aaf2de",
    "machine": "#84c4ba",
    "blind": "#f4f6f8",
    "stripe": "#ffd070",
    "border": "#d58bde",
    "sign": "#eebcf4",
}
HALF = 3.47  # half the frame's width
FRAME, FACE, BACK = -1.5, -1.28, 0.6  # the frame's face, the shop front's and the back wall's
LEG, TOP, BAND = 0.44, 3.9, 0.55  # the frame's width at the sides, its height and that of its top band
EAVE, RIDGE, PEAK, LEAN = 3.85, -0.38, 4.74, 0.45  # the roof; LEAN is how far its ends lean in
ARCH, ARCH_HALF, DOOR = -2.0, 0.98, 0.52  # the arch's face, half its width and half the opening's
INSIDE = -0.2  # how far back the dark in the entrance reaches
PAINT = 0.008


def build(name, out, blend):
    kit.reset()
    p = kit.Parts(
        kit.Palette("mauville_game_corner", COLOURS, rough=0.65),
        glass=kit.material("glass", base="#86c8f0", rough=0.25),
        bulb=kit.material("bulb", base="#a8e0ff", rough=0.2, emission="#94deff", emission_strength=0.2),
        lamp=kit.material("lamp", base="#ffd878", rough=0.2, emission="#f6c562", emission_strength=0.45),
        inside=kit.material("inside", base="#413141", rough=0.9),
    )
    body = p.box("wall", (-HALF + 0.17, FACE, 0), (HALF - 0.17, BACK, EAVE - 0.2))
    kit.cut(body, (-DOOR, FACE - 0.5, -0.2), (DOOR, INSIDE, 2.4), p.mat("inside"))
    shop_front(p, body)
    frame(p)
    entrance(p)
    roof(p)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model], name, out, blend)


def bulb(p, x, y, z, r=0.068):
    p.add(kit.sphere("bulb", r, (x, y, z), p.mat("bulb"), segments=8, rings=5))


def frame(p):
    """The band of bulbs, its corners cut off inside and out, on two blue-grey feet."""
    inner, cut = HALF - LEG, 0.25
    low = TOP - BAND
    outline = [(-HALF, 0), (-inner, 0), (-inner, low - cut), (-inner + cut, low)]
    outline += [(inner - cut, low), (inner, low - cut), (inner, 0), (HALF, 0)]
    outline += [(HALF, TOP - 0.42), (HALF - 0.42, TOP), (0.42 - HALF, TOP), (-HALF, TOP - 0.42)]
    p.front("brown", outline, (0, FRAME, 0), FACE - FRAME + 0.1, 0.02)
    y = FRAME - 0.015
    for k in range(24):
        bulb(p, (k - 11.5) * 0.25, y, TOP - 0.25)
    for s in (-1, 1):
        x = s * (HALF - LEG / 2)
        for k in range(7):
            bulb(p, x, y, 0.42 + 0.43 * k)
        bulb(p, s * (HALF - 0.33), y, TOP - 0.47)
        p.box("board", (x - LEG / 2 - 0.03, FRAME - 0.04, 0), (x + LEG / 2 + 0.03, FACE, 0.14), 0.015)
        p.box("navy", (x - LEG / 2 - 0.035, FRAME - 0.045, 0), (x + LEG / 2 + 0.035, FACE, 0.04))


def shop_front(p, body):
    """Glass, pillars and the board over them, between the frame's sides and the arch."""
    z0, z1 = 0.2, 2.22
    for s in (-1, 1):
        middle, half = s * 1.75, 0.76
        p.recess([body], "wall", kit.rounded_rect(2 * half, z1 - z0, 0.01, 1), (middle, FACE, (z0 + z1) / 2), 0.1)
        x0, x1, y = middle - half, middle + half, FACE + 0.08
        p.box("mint", (x0, y, z0 - 0.01), (x1, y + 0.05, z1 + 0.01))

        def mark(colour, a, b, c, d, off, x0=x0, y=y):
            p.paint(colour, [[(x0 + a, y - off, c), (x0 + b, y - off, c), (x0 + b, y - off, d), (x0 + a, y - off, d)]])

        for k in range(3):
            mark("machine", 0.16 + 0.48 * k, 0.4 + 0.48 * k, z0, 1.36, PAINT)
        mark("stripe", 0, 2 * half, 0.72, 0.88, 2 * PAINT)
        p.box("blind", (x0, y - 0.04, z1 - 0.26), (x1, y + 0.01, z1))
        p.box("grey", (x0 - 0.02, FACE - 0.08, 0), (x1 + 0.02, FACE + 0.05, z0 - 0.02), 0.015)
        # the round pillar beside the frame, on its base
        x, at, r = s * 2.77, FACE - 0.02, 0.2
        p.lathe("wall", [(0, 0.3), (r, 0.3), (r, 2.4), (0, 2.4)], (x, at, 0), 18)
        p.lathe("navy", [(0, 0.24), (r + 0.03, 0.24), (r + 0.03, 0.31), (0, 0.31)], (x, at, 0), 18)
        p.lathe("wall", [(0, 0), (r + 0.02, 0), (r + 0.02, 0.24), (0, 0.24)], (x, at, 0), 18)
    # the board: a grey border round blue fields with three grilles each
    inner, low, high = HALF - LEG, 2.3, TOP - BAND + 0.05
    face = FACE - 0.08
    p.box("grey", (-inner - 0.05, face, low), (inner + 0.05, FACE + 0.05, high), 0.01)
    p.box("navy", (-inner - 0.05, face + 0.02, low - 0.06), (inner + 0.05, FACE + 0.05, low))
    y = face - PAINT
    a, b, c, d = inner - 0.07, 0.9, low + 0.09, high - 0.22

    def quad(x0, x1, z0, z1, off=0.0):
        return [(x0, y - off, z0), (x1, y - off, z0), (x1, y - off, z1), (x0, y - off, z1)]

    fields = [
        [(-a, y, c), (-b, y, c), (-b, y, d), (-a + 0.35, y, d), (-a, y, d - 0.35)],
        [(b, y, c), (a, y, c), (a, y, d - 0.35), (a - 0.35, y, d), (b, y, d)],
    ]
    p.paint("board", fields)
    grilles, bars = [], []
    for s in (-1, 1):
        for x in (1.24, 1.74, 2.24):
            u = s * x
            grilles.append(quad(u - 0.19, u + 0.19, c + 0.06, d - 0.06, 0.005))
            for z in (c + 0.17, c + 0.39):
                bars.append(quad(u - 0.12, u + 0.12, z, z + 0.12, 0.01))
    p.paint("grey", grilles)
    p.paint("board", bars)


def entrance(p):
    """The arch with its own bulbs, the lit sign and the two globes over it."""
    top, spring, rise = 2.92, 2.02, 0.42
    arch = [(DOOR * math.cos(t), spring + rise * math.sin(t)) for t in (math.pi * (1 - i / 10) for i in range(11))]
    outline = [(-ARCH_HALF, 0), (-DOOR, 0), *arch, (DOOR, 0), (ARCH_HALF, 0)]
    outline += [(ARCH_HALF, top - 0.42), (ARCH_HALF - 0.4, top), (0.4 - ARCH_HALF, top), (-ARCH_HALF, top - 0.42)]
    p.front("brown", outline, (0, ARCH, 0), 0.24, 0.02)
    hall = p.box("wall", (-ARCH_HALF + 0.07, ARCH + 0.2, 0), (ARCH_HALF - 0.07, FACE + 0.05, top - 0.46))
    kit.cut(hall, (-DOOR, ARCH - 0.5, -0.2), (DOOR, FACE + 0.5, 2.4), p.mat("inside"))
    p.box("inside", (-DOOR, FRAME, 0), (DOOR, INSIDE, 0.03))
    # its roof slopes in like the arch's shoulders
    roof = [(-ARCH_HALF + 0.05, top - 0.46), (ARCH_HALF - 0.05, top - 0.46), (ARCH_HALF - 0.43, top - 0.03)]
    p.front("wall", [*roof, (0.43 - ARCH_HALF, top - 0.03)], (0, ARCH + 0.2, 0), FACE - ARCH - 0.2)
    y = ARCH - 0.015
    for s in (-1, 1):
        x = s * (DOOR + ARCH_HALF) / 2
        for k in range(5):
            bulb(p, x, y, 0.38 + 0.43 * k)
        bulb(p, s * 0.645, y, 2.5)
        p.box("board", (x - 0.26, ARCH - 0.04, 0), (x + 0.26, ARCH + 0.28, 0.14), 0.015)
        p.box("navy", (x - 0.265, ARCH - 0.045, 0), (x + 0.265, ARCH + 0.285, 0.04))
        # a globe on its bracket
        g = s * 0.74
        p.lathe("slate", [(0, 2.6), (0.1, 2.62), (0.15, 2.92), (0, 2.94)], (g, ARCH + 0.12, 0), 14)
        p.add(kit.sphere("globe", 0.235, (g, ARCH + 0.12, 3.12), p.mat("lamp"), segments=16, rings=10))
    # the sign between the globes, and the three lamps under it
    z0, z1, slant = top - 0.05, top + 0.64, 0.4  # it leans back, to be read from above
    wedge = [(ARCH + 0.03, z0), (FACE, z0), (FACE, z1), (ARCH + 0.03 + slant, z1)]
    p.side("brown", wedge, -0.56, 0.56, 0.02)

    def panel(colour, x, a, b, off):
        """A plate on the leaning face, from a to b of the way up it, `off` in front of it."""
        n = math.hypot(slant, z1 - z0)
        dy, dz = -off * (z1 - z0) / n, off * slant / n
        low, high = ((ARCH + 0.03 + slant * t + dy, z0 + (z1 - z0) * t + dz) for t in (a, b))
        p.plate(colour, [(-x, *low), (x, *low), (x, *high), (-x, *high)], 0.02, 0.008)

    panel("border", 0.47, 0.14, 0.9, 0.0)
    panel("sign", 0.39, 0.25, 0.79, 0.012)
    for x, w in ((-0.32, 0.12), (0, 0.27), (0.32, 0.12)):
        p.box("lamp", (x - w / 2, ARCH - 0.07, 2.56), (x + w / 2, ARCH + 0.05, 2.68), 0.025)


def roof(p):
    """Both long sides and the ends lean in to a notched ridge, windows on the front and the back."""
    front, back = FRAME + 0.08, 2 * RIDGE - FRAME - 0.08
    low, wide, ridge = EAVE - 0.4, HALF - 0.05, 0.14

    def end(z):
        """Half the roof's length at a height."""
        return wide - LEAN * (z - low) / (PEAK - low)

    verts, rings = [], ((low, front, back), (EAVE, front, back), (PEAK, RIDGE - ridge, RIDGE + ridge))
    for z, y0, y1 in rings:
        verts += [(-end(z), y0, z), (end(z), y0, z), (end(z), y1, z), (-end(z), y1, z)]
    faces = [(3, 2, 1, 0), (0, 1, 5, 4), (4, 5, 9, 8), (2, 3, 7, 6), (6, 7, 11, 10), (8, 9, 10, 11)]
    faces += [(1, 2, 6, 10, 9, 5), (3, 0, 4, 8, 11, 7)]
    p.add(kit.from_pydata("roof", verts, faces, p.mat("roof")))
    # a board under the eaves where the frame isn't: the ends and the back
    p.box("brown", (-wide - 0.03, back - 0.1, low - 0.12), (wide + 0.03, back + 0.04, low + 0.03), 0.015)
    for s in (-1, 1):
        a, b = sorted((s * (wide - 0.2), s * (wide + 0.03)))
        p.box("brown", (a, FACE + 0.1, low - 0.12), (b, back - 0.1, low + 0.03), 0.015)

    run, rise = RIDGE - ridge - front, PEAK - EAVE
    long = math.hypot(run, rise)

    def slab(colour, side, x0, x1, t0, t1, off, thick):
        """A flat piece on a long side (-1 the front), from t0 to t1 of the way up."""
        points = []
        for x, t in ((x0, t0), (x1, t0), (x1, t1), (x0, t1)):
            y = front + run * t - off * rise / long
            points.append((x, y if side < 0 else 2 * RIDGE - y, EAVE + rise * t + off * run / long))
        p.plate(colour, points if side < 0 else points[::-1], thick, 0.0)

    f = 0.055
    for side in (-1, 1):
        for k in range(12):
            x, w, t0, t1 = (k - 5.5) * 0.5, 0.135, 0.12, 0.9
            slab("glass", side, x - w + 0.02, x + w - 0.02, t0 + 0.02, t1 - 0.02, 0.0, 0.012)
            for a, b in ((x - w, x - w + f), (x + w - f, x + w)):
                slab("brown", side, a, b, t0, t1, 0.0, 0.05)
            for t in (t0, (t0 + t1) / 2, t1):
                slab("brown", side, x - w + f / 2, x + w - f / 2, t - 0.022, t + 0.022, 0.0, 0.046)
    # the vents in the ends
    for s in (-1, 1):
        shapes = []
        for k in range(6):
            y, z0, z1 = RIDGE + (k - 2.5) * 0.25, 3.62, 4.08
            x0, x1 = (s * (end(z) + PAINT) for z in (z0, z1))
            shape = [(x0, y - 0.045, z0), (x0, y + 0.045, z0), (x1, y + 0.045, z1), (x1, y - 0.045, z1)]
            shapes.append(shape if s > 0 else shape[::-1])
        p.paint("navy", shapes)
    # the ridge: dark in its notches, which lie over all windows but the outer two
    z, half = PEAK - 0.01, end(PEAK)
    p.box("slate", (-half + 0.03, RIDGE - ridge + 0.02, z), (half - 0.03, RIDGE + ridge - 0.02, z + 0.04))
    edges = [-half - 0.01, *(u for k in range(10) for u in ((k - 4.5) * 0.5 - 0.125, (k - 4.5) * 0.5 + 0.125))]
    edges.append(half + 0.01)
    for x0, x1 in zip(edges[::2], edges[1::2]):
        p.box("roof", (x0, RIDGE - ridge - 0.02, z), (x1, RIDGE + ridge + 0.02, z + 0.14), 0.02)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    build("mauville_game_corner", out, blend)
