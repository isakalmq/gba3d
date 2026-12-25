"""Ever Grande City's low cobblestone wall, one centred mesh per connection shape.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/cobble_wall.py [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/cobble_wall.glb: `single`, `end`, `straight`, `corner`, `tee` and `cross`, as
fence.py's kit. The Ever Grande tileset draws it as 0x232-0x237, 0x23a, 0x263 and 0x273: from above a bed of
pale cobbles 14 px wide, and to the south a face 11 px tall of dark stones with some pale ones among them.

The stones are the cells round a few points on each face, each its own block standing out of a dark
core. A cell that reaches over an open edge of the tile is cut there. The points beside the edge
are the same on every piece and mirrored across it, so the cut stones of two tiles make one.

Units are tiles, and the origin is the middle of the tile on the ground.
"""

import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "core": "#3d4463",
    "pale": "#dcdcbc",
    "cream": "#c4c59c",
    "moss": "#a5ad7b",
    "slate": "#74758f",
    "dusk": "#585d7c",
}
HALF, HIGH = 0.43, 0.68  # half the wall's width, and its height
PROUD = 0.04  # how far the stones stand out of the core
GAP = 0.011  # half the joint between two of them
EDGE = (-0.29, 0.0, 0.29)  # the cobbles that lie across an open edge
TOP = (
    (-0.33, -0.31), (-0.09, -0.35), (0.15, -0.30), (0.35, -0.35),
    (-0.22, -0.09), (0.03, -0.11), (0.27, -0.07),
    (-0.34, 0.13), (-0.10, 0.12), (0.14, 0.14), (0.33, 0.17),
    (-0.23, 0.35), (0.02, 0.34), (0.25, 0.37),
)  # fmt: skip
# the stones of an upright face, (along, up): the bottom and top rows have one across each edge
FACE = (
    (-0.18, 0.09), (0.16, 0.11),
    (-0.34, 0.33), (0.02, 0.32), (0.33, 0.35),
    (-0.17, 0.57), (0.19, 0.56),
)  # fmt: skip
FACE_EDGE = (0.10, 0.57)


def clip(polygon, point, normal):
    """The part of a convex polygon behind the line through `point` with the `normal`."""
    out = []
    side = [(x - point[0]) * normal[0] + (y - point[1]) * normal[1] for x, y in polygon]
    for i, (p, d) in enumerate(zip(polygon, side)):
        q, e = polygon[(i + 1) % len(polygon)], side[(i + 1) % len(polygon)]
        if d <= 0:
            out.append(p)
        if d * e < 0:
            t = d / (d - e)
            out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out


def rectangle(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def area(polygon):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(polygon, polygon[1:] + polygon[:1])) / 2


def cell(seed, seeds, regions, inset):
    """What is nearer to `seed` than to the others, drawn in by `inset` from them and cut to the one of
    `regions` that leaves most of it."""
    polygon = rectangle(-1, -1, 1, 1.5)
    for other in seeds:
        dx, dy = other[0] - seed[0], other[1] - seed[1]
        long = math.hypot(dx, dy)
        if long < 1e-6:
            continue
        n = (dx / long, dy / long)
        polygon = clip(polygon, (seed[0] + n[0] * (long / 2 - inset), seed[1] + n[1] * (long / 2 - inset)), n)
    best = []
    for x0, y0, x1, y1, open_sides in regions:
        cut = polygon
        # an open side is the tile's edge, where the stone carries on; the others are the wall's rim
        for at, n in ((x0, (-1, 0)), (x1, (1, 0)), (y0, (0, -1)), (y1, (0, 1))):
            edge = at if n in open_sides else at - (n[0] + n[1]) * inset
            cut = clip(cut, (edge if n[0] else 0, edge if n[1] else 0), n) if len(cut) > 2 else cut
        if len(cut) > 2 and (not best or area(cut) > area(best)):
            best = cut
    return best if best and area(best) > 0.0015 else []


class Wall:
    def __init__(self, palette):
        self.palette, self.parts = palette, {}

    def add(self, colour, verts, faces):
        have, made = self.parts.setdefault(colour, ([], []))
        made += [tuple(len(have) + i for i in f) for f in faces]
        have += verts

    def stone(self, colour, rings, place):
        """A block from its outlines, outermost and lowest first: each (outline, how far out)."""
        verts, faces, n = [], [], len(rings[0][0])
        for outline, out in rings:
            verts += [place(u, v, out) for u, v in outline]
        for k in range(len(rings) - 1):
            faces += [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for i in range(n)]
        faces.append(tuple((len(rings) - 1) * n + i for i in range(n)))
        self.add(colour, verts, faces)

    def bed(self, seeds, count, regions, steps, colour_of, place, rng):
        """The stones of one face: the first `count` of `seeds`, the others only bound them."""
        for i, seed in enumerate(seeds[:count]):
            across = i >= colour_of.own  # it lies across the tile's edge: the same on every piece
            lift = 0 if across else rng.uniform(-0.012, 0.014)
            full = cell(seed, seeds, regions, GAP)
            if not full:
                continue
            middle = [sum(p[k] for p in full) / len(full) for k in (0, 1)]
            rings = []
            for inset, out in steps:
                ring = []
                for u, v in full:  # towards the middle, but along the tile's edge where it is cut there
                    du, dv = middle[0] - u, middle[1] - v
                    long = math.hypot(du, dv) or 1
                    k = min(inset * 1.25 / long, 0.8)
                    if abs(abs(u) - 0.5) < 1e-6:
                        du = 0
                    if place.flat and abs(abs(v) - 0.5) < 1e-6:
                        dv = 0
                    ring.append((u + du * k, v + dv * k))
                rings.append((ring, out + (lift if out > 0 else 0)))
            self.stone(colour_of(i, rng), rings, place)

    def finish(self, name):
        made = []
        for colour, (verts, faces) in self.parts.items():
            made.append(kit.from_pydata(colour, verts, faces, self.palette[colour]))
            kit.smooth(made[-1], 28)
        return kit.join(made, name)


class Place:
    """Where a face's (along, up, out) lies in the tile."""

    def __init__(self, turn=None):
        self.flat, self.turn = turn is None, turn

    def __call__(self, u, v, out):
        if self.flat:
            return (u, v, HIGH - PROUD + out)
        x, y = u, -(HALF - PROUD + out)  # the south face, turned
        c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[self.turn]
        return (x * c - y * s, x * s + y * c, v)


class Colours:
    def __init__(self, own, pick):
        self.own, self.pick = own, pick

    def __call__(self, i, rng):
        return self.pick(i, rng)


def piece(name, arms, palette):
    wall, rng = Wall(palette), random.Random("wall" + name)
    reach = {k: 0.5 if k in arms else HALF for k in "ENWS"}
    # the core
    c = HALF - PROUD
    boxes = [(-(0.5 if "W" in arms else c), -c, 0.5 if "E" in arms else c, c)]
    if "N" in arms or "S" in arms:
        boxes.append((-c, -(0.5 if "S" in arms else c), c, 0.5 if "N" in arms else c))
    for x0, y0, x1, y1 in boxes:
        verts = [(x, y, z) for z in (0, HIGH - PROUD) for x, y in rectangle(x0, y0, x1, y1)]
        sides = {(0, -1): (0, 1, 5, 4), (1, 0): (1, 2, 6, 5), (0, 1): (2, 3, 7, 6), (-1, 0): (3, 0, 4, 7)}
        kept = [f for n, f in sides.items() if max(abs(verts[i][0] * n[0] + verts[i][1] * n[1]) for i in f) < 0.5]
        wall.add("core", verts, [(4, 5, 6, 7), *kept])
    # the cobbles on top
    way = {"E": (1, 0), "N": (0, 1), "W": (-1, 0), "S": (0, -1)}
    across = [(0.5 * way[k][0] + e * way[k][1], 0.5 * way[k][1] + e * way[k][0]) for k in arms for e in EDGE]
    seeds = [*TOP, *across]
    mirrored = []
    for k in arms:
        n = way[k]
        for x, y in TOP:
            d = 2 * (0.5 - (x * n[0] + y * n[1]))
            mirrored.append((x + d * n[0], y + d * n[1]))
    regions = []
    if "E" in arms or "W" in arms or not arms:
        regions.append((-reach["W"], -HALF, reach["E"], HALF, [way[k] for k in "EW" if k in arms]))
    if "N" in arms or "S" in arms:
        regions.append((-HALF, -reach["S"], HALF, reach["N"], [way[k] for k in "NS" if k in arms]))

    def cobble(i, r):
        return (
            ("cream", "pale", "cream")[(i - len(TOP)) % 3]
            if i >= len(TOP)
            else r.choice("pale pale cream cream moss".split())
        )

    steps = ((0, 0), (0.012, PROUD * 0.65), (0.05, PROUD))
    wall.bed(seeds + mirrored, len(seeds), regions, steps, Colours(len(TOP), cobble), Place(), rng)
    # the upright faces: where there is no arm a whole one, and beside an arm the bit between it and the edge
    edge = [(s * 0.5, up) for s in (-1, 1) for up in FACE_EDGE]
    beyond = [(s - x, up) for s in (-1, 1) for x, up in FACE]
    all_seeds = [*FACE, *edge, *beyond]

    def ashlar(i, r):
        if i >= len(FACE):
            return ("slate", "moss")[(i - len(FACE)) % 2]
        return (
            r.choice("moss moss slate cream".split()) if FACE[i][1] > 0.5 else r.choice("slate dusk dusk moss".split())
        )

    steps = ((0, 0), (0.03, PROUD))
    for turn, (facing, left, right) in enumerate((("S", "W", "E"), ("E", "S", "N"), ("N", "E", "W"), ("W", "N", "S"))):
        if facing not in arms:
            spans = [(-reach[left], reach[right])]
        else:
            continue
        for a, b in spans:
            sides = [n for n, at in (((-1, 0), a), ((1, 0), b)) if abs(at) == 0.5]
            region = [(a, -0.03, b, HIGH - 0.03, sides)]
            wall.bed(all_seeds, len(FACE) + 4, region, steps, Colours(len(FACE), ashlar), Place(turn), rng)
    for turn, (facing, left, right) in enumerate((("S", "W", "E"), ("E", "S", "N"), ("N", "E", "W"), ("W", "N", "S"))):
        if facing not in arms:
            continue
        for side, s in ((left, -1), (right, 1)):  # the inside of a bend: a strip on the arm to that side
            if side in arms:
                a, b = sorted((s * HALF, s * 0.5))
                region = [(a, -0.03, b, HIGH - 0.03, [(s, 0)])]
                wall.bed(all_seeds, len(FACE) + 4, region, steps, Colours(len(FACE), ashlar), Place(turn), rng)
    return wall.finish(name)


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    palette = kit.Palette("cobble_wall", COLOURS, rough=0.85)
    shapes = {"single": "", "end": "E", "straight": "EW", "corner": "EN", "tee": "ENW", "cross": "ENWS"}
    kit.export([piece(name, arms, palette) for name, arms in shapes.items()], "cobble_wall", out, blend)


main()
