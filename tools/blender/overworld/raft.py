"""Pacifidlog's rafts of reed, a tile of raft for every way it can stop, and the steps down from them.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/raft.py

The `raft` object type (native/data/object_types.json) draws the floating ground of Pacifidlog Town:
0x210 to 0x224 of its tileset, and what the houses and the Pokemon Center stand on. The tiles are drawn
as water, and WorldView3D lays one of these meshes on each, at the water's surface:

- `reeds`, and `reeds_<edges>` for each set of the tile's edges (`n`, `e`, `s`, `w`, in that order) where
  the raft stops. They are never turned: the reeds lie east to west on every raft.
- `reeds_under_<edges>`: the row at the back of the Pokemon Center (0x050 to 0x053), which the game draws
  over water: the Center's model is a row deeper than its drawing, so the raft carries on under it.
- `steps`: the two steps from a raft's south side down to the logs (0x22a), on the water tile there.

Read off the tileset, 16 px a tile. The deck is bundles of reeds, half a tile each: a dark groove every
8 px, and between two grooves pale reeds with a darker line between them. That is one straw colour and
its own shade. Every reed runs all the way out to the raft's edge, where its round end shows (Isak's wish:
the drawing has a line of shade there, which is no frame). Under the deck lies a darker, thick layer down
to the water. The corners are round. Foam lies along the waterline. The steps are two boards of the same
pale wood, each dark along its back and its right side, on two legs.

DECK is how high people stand on it: the raft type's stand_height.
"""

import itertools
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

DECK = 0.40  # the reeds' top over the water
FOOT = -0.12  # how far the roll reaches under water
EDGE = {"n": 0.4375, "e": 0.45, "s": 0.6875, "w": 0.45}  # how far out the raft reaches from the tile's middle
CORNER = 0.50  # the corners' radius
ARC = 7  # steps round a corner
REED, FIRST = 0.125, 0.0625  # a reed's width, four to a bundle, and where one starts: whole reeds at both edges
DIP, GROOVE = 0.034, 0.060  # how deep it is between two reeds, and between two bundles
THICK = 0.12  # a reed's thickness, seen at its end
# the layer under the deck: how far in from the outermost line, and how high
ROLL = [(0.07, DECK - 0.07), (0.035, DECK - 0.12), (0.02, DECK - 0.20), (0.03, 0.03), (0.08, FOOT)]
STEPS = ((0.27, 0.22, -0.05), (0.13, -0.07, -0.34))  # each board's top, back and front

COLOURS = {
    "reed": "#efd084",
    "groove": "#c99a45",
    "cut": "#d9a94e",
    "roll": "#b98636",
    "board": "#eec566",
    "timber": "#94692c",
    "foam": "#dee6ee",
}


def outline(edges, inset):
    """The raft's outline over the tile, drawn in by `inset`: for each open edge and corner a run of
    (x, y, out), counter-clockwise, `out` the way it faces."""
    reach = {side: EDGE[side] - inset if side in edges else 0.5 for side in "nesw"}
    r = CORNER - inset
    runs = []
    around = (("s", "e", 0, -1), ("e", "n", 1, 0), ("n", "w", 0, 1), ("w", "s", -1, 0))
    for side, turn, ox, oy in around:
        if side not in edges:
            continue
        before = {"s": "w", "e": "s", "n": "e", "w": "n"}[side]
        ax, ay = -oy, ox  # the way it runs
        a = -reach[before] + (r if before in edges else 0)
        b = reach[turn] - (r if turn in edges else 0)
        run = [(ox * reach[side] + ax * t, oy * reach[side] + ay * t, (ox, oy)) for t in (a, b)]
        if turn in edges:
            cx, cy = ox * (reach[side] - r) + ax * b, oy * (reach[side] - r) + ay * b
            for k in range(1, ARC + 1):
                t = math.pi / 2 * k / ARC
                out = (ox * math.cos(t) + ax * math.sin(t), oy * math.cos(t) + ay * math.sin(t))
                run.append((cx + r * out[0], cy + r * out[1], out))
        runs.append(run)
    return runs


def joined(runs):
    """Runs that end where the next begins, as one."""
    out = []
    for run in runs:
        if out and math.dist(out[-1][-1][:2], run[0][:2]) < 1e-6:
            out[-1] += run[1:]
        else:
            out.append(list(run))
    if len(out) > 1 and math.dist(out[-1][-1][:2], out[0][0][:2]) < 1e-6:
        out[0] = out.pop() + out[0][1:]
    return out


def roll(p, runs):
    """What the deck lies on: ROLL carried along the outline."""
    for run in runs:
        verts = [(x - o[0] * d, y - o[1] * d, z) for x, y, o in run for d, z in ROLL]
        n = len(ROLL)
        faces = []
        for i in range(len(run) - 1):
            a, b = i * n, (i + 1) * n
            faces += [(a + k, a + k + 1, b + k + 1, b + k) for k in range(n - 1)]
        p.add(kit.from_pydata("roll", verts, faces, p.mat("roll")), 60)


def reeds(p, edges):
    """The deck: reeds running east to west, out to the raft's outline, and their cut ends."""
    north = EDGE["n"] if "n" in edges else 0.5
    south = -EDGE["s"] if "s" in edges else -0.5
    lines = []
    for i in range(math.floor((south - FIRST) / REED), math.ceil((north - FIRST) / REED) + 1):
        y = FIRST + i * REED
        lines.append((y, GROOVE if i % 4 == 0 else DIP))
        lines += [(y + REED * 0.2, 0.006), (y + REED * 0.5, 0), (y + REED * 0.8, 0.006)]
    # and right at the edge, for the round corners
    lines += [(south + 0.008, DIP * 0.7)] * ("s" in edges) + [(north - 0.008, DIP * 0.7)] * ("n" in edges)
    kept = [(y, low) for y, low in sorted(lines) if south + 1e-6 < y < north - 1e-6]
    # half a reed's height where the tiles meet in the middle of one, a rounded shoulder at the raft's edge
    kept = [(south, DIP if "s" in edges else 0), *kept, (north, DIP if "n" in edges else 0)]

    def end(side, y):
        """How far the reeds at y reach that way."""
        if side not in edges:
            return 0.5
        for across, limit in (("n", north), ("s", -south)):
            into = (y if across == "n" else -y) - (limit - CORNER)
            if across in edges and into > 0:
                return EDGE[side] - CORNER + math.sqrt(max(CORNER * CORNER - into * into, 0))
        return EDGE[side]

    verts = [(s * end(side, y), y, DECK - low) for y, low in kept for s, side in ((-1, "w"), (1, "e"))]
    strips = {"reed": [], "groove": []}
    for i in range(len(kept) - 1):
        deep = max(kept[i][1], kept[i + 1][1]) > DIP + 1e-6
        strips["groove" if deep else "reed"].append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    for colour, faces in strips.items():
        p.add(kit.from_pydata("reeds", verts, faces, p.mat(colour)))
    # the reeds' ends: round above and below
    n = len(kept)
    under = [(x, y, 2 * DECK - THICK - z) for x, y, z in verts]
    for side, k in (("w", 0), ("e", 1)):
        if side in edges:
            quads = [(2 * i + k, 2 * n + 2 * i + k, 2 * n + 2 * i + 2 + k, 2 * i + 2 + k) for i in range(n - 1)]
            p.add(kit.from_pydata("ends", verts + under, quads if k == 0 else [q[::-1] for q in quads], p.mat("cut")))
    for side, i in (("s", 0), ("n", n - 1)):
        if side in edges:  # the outermost reed's side
            quad = (2 * i, 2 * n + 2 * i, 2 * n + 2 * i + 1, 2 * i + 1)
            p.add(kit.from_pydata("side", verts + under, [quad if side == "s" else quad[::-1]], p.mat("cut")))


def raft(p, edges):
    reeds(p, edges)
    roll(p, joined(outline(edges, 0)))
    for run in joined(outline(edges, 0.02)):
        p.add(kit.foam_line([(x, y) for x, y, _ in run], p.mat("foam"), seed=len(edges) + ord((edges + "x")[0])))
    mesh = kit.join(p.take(), "reeds_" + edges if edges else "reeds")
    kit.apply_transforms(mesh)
    return mesh


def under(p, edges):
    """The raft's back edge where the Pokemon Center stands across it: it reaches half a tile further
    north there, to the Center's back wall, and no further out at the sides than the wall."""
    back, side = 0.0, 0.25
    x0, x1 = -side if "w" in edges else -0.5, side if "e" in edges else 0.5
    p.plan("reed", [(x0, -0.5), (x1, -0.5), (x1, back), (x0, back)], DECK - THICK, DECK - 0.01)
    north = (0, 1)
    notch = EDGE["n"] - 1  # the edge of the tiles beside it
    slant = math.sqrt(0.5)
    run = [(x1, back, north), (x0, back, north)]
    if "e" in edges:
        run[:1] = [(0.5, notch, north), (x1, notch, (slant, slant)), (x1, back, (slant, slant))]
    if "w" in edges:
        run[-1:] = [(x0, back, (-slant, slant)), (x0, notch, (-slant, slant)), (-0.5, notch, north)]
    roll(p, [run])
    mesh = kit.join(p.take(), "reeds_under_" + edges)
    kit.apply_transforms(mesh)
    return mesh


def steps(p):
    for top, back, front in STEPS:
        p.box("board", (-0.43, front, top - 0.055), (0.43, back, top), 0.012)
        p.box("timber", (-0.36, front + 0.03, -0.1), (0.36, front + 0.07, top - 0.05))
    for s in (-1, 1):
        x0, x1 = sorted((s * 0.36, s * 0.44))
        first, second = STEPS
        side = [(second[2] + 0.03, -0.1), (0.3, -0.1), (0.3, first[0] - 0.05), (first[2] + 0.02, first[0] - 0.05)]
        side += [(first[2] + 0.02, second[0] - 0.05), (second[2] + 0.03, second[0] - 0.05)]
        p.side("timber", side, x0, x1, 0.008)
        p.add(kit.cylinder("leg", 0.045, 0.24, (s * 0.24, second[2] + 0.07, -0.07), p.mat("timber"), 8))
    line = [(-0.47, 0.25), (-0.47, STEPS[1][2]), (0.47, STEPS[1][2]), (0.47, 0.25)]
    p.add(kit.foam_line(line, p.mat("foam"), seed=5, width=0.03))
    mesh = kit.join(p.take(), "steps")
    kit.apply_transforms(mesh)
    return mesh


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(kit.Palette("raft", COLOURS, rough=0.85))
    # Blender +X is east and +Y is north. Every set of open edges, named in the order n, e, s, w.
    sets = ["".join(c for c in "nesw" if c in combo) for r in range(5) for combo in itertools.combinations("nesw", r)]
    meshes = [raft(p, edges) for edges in sets] + [under(p, edges) for edges in ("n", "ne", "nw")]
    kit.export([*meshes, steps(p)], "raft", out, blend)
