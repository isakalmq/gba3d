"""A raised cycling road: a tile of its deck for every way it can stop, and its pillars.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/cycling_road.py

The `bridge.cycling` object types (native/data/object_types.json) draw Route 110's Cycling Road
(Mauville's tileset, 0x2c5 to 0x3ed). The game's ground carries on under it, and the view stands
one of these meshes on each tile people ride on, at the height of the deck: `deck`, and
`deck_<edges>` for each set of the tile's edges (`n`, `e`, `s`, `w`, in that order) where the road
stops. Its lines run north to south; `deck_east` is the same with lines east to west (0x302),
since the tileset draws the way the road goes.

An open edge has the GBA's rail, a grey kerb, a white panel (#ffffff) and a blue bar (#62a4de),
over the deck's blue side (#4a73ac with bands of #9cb4de). Two open edges that meet are cut off
at 45 degrees, as the game draws its corners. The deck is #dee6ee with lines of #bdcde6.

`deck_ramp` is a tile of a ramp (0x2d4), its lines across the slope, which the view slants: its
sides go down into the ground. `pillar_w`, `pillar_e` and `pillar_s` stand on the tile where
the game draws the blue head of a pillar, beside the road (west or east of it) or two tiles
south of it, and reach back to the deck's edge from there; their origin is at the deck's height.
"""

import itertools
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

CUT = 0.34  # how far from the corner two open edges are cut off
SIDE = 0.44  # how deep the deck is
INSET = 0.05  # the rail's middle, in from the edge
DOWN = 2.4  # how far pillars and ramps reach below the deck: into the ground, two tiles down
LINES = (-0.375, -0.125, 0.125, 0.375)
LINE = 0.045

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)
deck = kit.material("cycling_deck", "#dee6ee", rough=0.8)
line = kit.material("cycling_line", "#bdcde6", rough=0.8)
kerb = kit.material("cycling_kerb", "#83838b", rough=0.8)
panel = kit.material("cycling_panel", "#ffffff", rough=0.7)
bar = kit.material("cycling_bar", "#62a4de", rough=0.5)
side = kit.material("cycling_side", "#4a73ac", rough=0.7)
band = kit.material("cycling_band", "#9cb4de", rough=0.7)
leg = kit.material("cycling_leg", "#835a5a", rough=0.8)
brace = kit.material("cycling_brace", "#624152", rough=0.8)

# the corners clockwise from the north-west, and the edge that runs on from each
CORNERS = (((-0.5, 0.5), "w", "n"), ((0.5, 0.5), "n", "e"), ((0.5, -0.5), "e", "s"), ((-0.5, -0.5), "s", "w"))
ALONG = {"n": (1, 0), "e": (0, -1), "s": (-1, 0), "w": (0, 1)}


def outline(edges):
    """The deck's outline clockwise, each point with whether the edge from it on is open."""
    points = []
    for (x, y), before, after in CORNERS:
        if before in edges and after in edges:
            (bx, by), (ax, ay) = ALONG[before], ALONG[after]
            points.append((x - bx * CUT, y - by * CUT, True))
            points.append((x + ax * CUT, y + ay * CUT, True))
        else:
            points.append((x, y, after in edges))
    return points


def strip(name, a, b, wide, low, high, mat, inset=INSET):
    """A box along the edge from a to b (clockwise), its middle `inset` in from the edge."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = (dx * dx + dy * dy) ** 0.5
    dx, dy = dx / length, dy / length
    nx, ny = dy, -dx  # to the right of the way: inside
    verts = []
    for z in (low, high):
        for (px, py), n in ((a, inset - wide / 2), (b, inset - wide / 2), (b, inset + wide / 2), (a, inset + wide / 2)):
            verts.append((px + nx * n, py + ny * n, z))
    faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    return kit.from_pydata(name, verts, faces, mat)


def post(x, y, a, b):
    """A rail's post at (x, y) of the edge from a to b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = (dx * dx + dy * dy) ** 0.5
    nx, ny = dy / length, -dx / length
    return kit.box("post", (0.11, 0.11, 0.38), (x + nx * INSET, y + ny * INSET, 0.19), band)


def tile(edges, piece=""):
    points = outline(edges)
    n = len(points)
    parts = [kit.from_pydata("deck", [(x, y, 0) for x, y, _ in points], [tuple(reversed(range(n)))], deck)]
    under = [(x, y, -SIDE) for x, y, _ in points]
    parts.append(kit.from_pydata("under", under, [tuple(range(n))], side))
    # as long as the outline is there: u across the lines, v along them
    side_of = {(0, 1): "n", (0, -1): "s", (1, 0): "e", (-1, 0): "w"}
    for u in LINES:
        ends = {}
        for v in (1, -1):
            along, beside = (0, v), (1 if u > 0 else -1, 0)
            if piece:
                along, beside = along[::-1], beside[::-1]
            cut = side_of[along] in edges and side_of[beside] in edges
            ends[v] = v * (min(0.5, 1.0 - CUT - abs(u) - LINE / 2) if cut else 0.5)
        w = LINE / 2
        quad = [(u - w, ends[-1], 0.004), (u + w, ends[-1], 0.004), (u + w, ends[1], 0.004), (u - w, ends[1], 0.004)]
        if piece:
            quad = [(x, y, z) for y, x, z in reversed(quad)]
        parts.append(kit.from_pydata("line", quad, [(0, 1, 2, 3)], line))
    for i, (x, y, open_) in enumerate(points):
        if not open_:
            continue
        a, b = (x, y), points[(i + 1) % n][:2]
        parts += [
            strip("side", a, b, 0.1, -SIDE, 0.0, side),
            strip("band", a, b, 0.13, -0.15, -0.09, band),
            strip("band", a, b, 0.13, -0.37, -0.31, band),
            strip("kerb", a, b, 0.14, 0.0, 0.08, kerb),
            strip("panel", a, b, 0.05, 0.08, 0.28, panel),
            strip("bar", a, b, 0.12, 0.28, 0.36, bar),
            post(*a, a, b),
            post(*b, a, b),
        ]
        if piece == "ramp":
            parts.append(strip("wall", a, b, 0.1, -DOWN, -SIDE, band))
    name = f"deck_{piece}" if piece else "deck"
    mesh = kit.join(parts, f"{name}_{edges}" if edges else name)
    kit.apply_transforms(mesh)
    return mesh


def pillar(name, x, y, along_x):
    """A pillar under the deck's edge, its middle at (x, y), wide along that edge."""

    def at(u, v, z):
        return (x + u, y + v, z) if along_x else (x + v, y + u, z)

    def size(u, v, z):
        return (u, v, z) if along_x else (v, u, z)

    parts = [
        kit.box("head", size(0.9, 0.36, 0.5), at(0, 0, -0.31), bar),
        kit.box("rim", size(0.94, 0.4, 0.07), at(0, 0, -0.56), side),
    ]
    for u in (-0.29, 0.29):
        parts.append(kit.box("leg", size(0.18, 0.2, DOWN - 0.55), at(u, 0, -(DOWN + 0.55) / 2), leg))
    for z in (-1.0, -1.6):
        parts.append(kit.box("brace", size(0.5, 0.1, 0.1), at(0, 0, z), brace))
    mesh = kit.join(parts, name)
    kit.apply_transforms(mesh)
    return mesh


# Blender +X is east and +Y is north. Every set of open edges, named in the order n, e, s, w.
sets = ["".join(c for c in "nesw" if c in combo) for r in range(5) for combo in itertools.combinations("nesw", r)]
meshes = [tile(edges, piece) for piece in ("", "east", "ramp") for edges in sets]
meshes += [pillar("pillar_w", 0.5, 0, False), pillar("pillar_e", -0.5, 0, False), pillar("pillar_s", 0, 1.5, True)]
kit.export(meshes, "cycling_road", out, blend)
