"""Slateport's market: the blue stalls, the orange canopies over its ways in, and the goods.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/market.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes both to godot/assets/overworld, or only --variant's:

  market_stall  `wide` (0x205-0x22f over 0x23d and 0x26c), `narrow` (0x225-0x237 over 0x26b and 0x23f)
                and `gate` (0x270-0x27a over 0x263 and 0x264), four, three and four tiles wide
  market_goods  a mesh for each thing on sale, a tile each: `crate` (0x33f) and `crate_marked`
                (0x33e), `stack` (0x336 under 0x32e) and `stack_marked` (0x337 under 0x32f), three high,
                `tub_green`, `tub_orange` and `tub_red` (0x21b, 0x22b, 0x223), `jar` (0x20c), `flowers`
                (0x213), `bottles` (0x20b), `balloons` (0x344) and `board` (0x366)

Read off the Slateport tileset, whose sun stands in the north west. A stall's four slopes are one
blue, and the gate's cloth one orange with its hanging edge in shade; the cream lattice on it and the green labels
on the crates throw no shadow, so they are painted on. The dark gaps between a crate's boards and
between the flaps of the blue cloth are real ones.

Units are tiles and the front faces -Y. A stall's origin is on the ground midway between its front
posts, a thing's is the middle of its tile.
"""

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "interior")]
import bmesh  # noqa: E402
import kit  # noqa: E402
from flowers import blossom  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

PAINT = 0.006
STALL_COLOURS = {
    "blue": "#7f97f2",
    "orange": "#f0a472",
    "cream": "#f7e6ae",
    "post": "#a8713c",
    "foot": "#c58748",
}
GOODS_COLOURS = {
    "board": "#d9c58c",
    "crate": "#a3875a",
    "dark": "#5a4c3a",
    "label": "#3fa479",
    "letters": "#1fd8a4",
    "hoop": "#e0cd98",
    "green": "#19cf9c",
    "orange": "#fb9a1a",
    "red": "#ec4430",
    "clay": "#97804f",
    "hole": "#343a54",
    "leaf": "#35a274",
    "yellow": "#ecd93c",
    "white": "#f6f6ea",
    "frame": "#f27b52",
    "paper": "#dfe9ef",
    "ink": "#5fa6b0",
    "leg": "#8a8a92",
}


# -- stalls -------------------------------------------------------------------------------
def post(p, x, y, top):
    p.lathe("post", [(0, 0), (0.075, 0), (0.075, top), (0, top)], (x, y, 0), 10)
    p.lathe("foot", [(0, 0), (0.14, 0), (0.14, 0.05), (0.1, 0.12), (0, 0.12)], (x, y, 0), 10)


def stall(p, width):
    """A hipped cloth on four posts, its edge cut into flaps half a tile wide."""
    half, front, back = width / 2 - 0.03, -0.18, 1.22
    eave, top = 1.72, 2.28
    middle, ridge = (front + back) / 2, half - 0.95
    low = [(-half, front, eave), (half, front, eave), (half, back, eave), (-half, back, eave)]
    verts = [*low, (-ridge, middle, top), (ridge, middle, top)]
    faces = [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)]
    n = len(verts)
    under = [(x * 0.985, middle + (y - middle) * 0.97, z - 0.05) for x, y, z in verts]
    faces += [tuple(n + i for i in reversed(f)) for f in faces]
    faces += [(i + n, (i + 1) % 4 + n, (i + 1) % 4, i) for i in range(4)]
    p.add(kit.from_pydata("cloth", [*verts, *under], faces, p.mat("blue")))
    flaps(p, half, front, back, eave)
    for x in (-half + 0.13, half - 0.13):
        post(p, x, 0, eave)
        post(p, x, back - 0.3, eave)
        s = 1 if x < 0 else -1  # a brace under the cloth
        p.add(kit.tube("brace", [(x, 0, eave - 0.32), (x + s * 0.28, 0, eave - 0.03)], 0.035, p.mat("post"), 8))


def flaps(p, half, front, back, eave):
    for y in (front, back):
        count = round(2 * half / 0.5)
        for i in range(count):
            x0, x1 = -half + 2 * half * i / count, -half + 2 * half * (i + 1) / count
            p.box("blue", (x0 + 0.03, y - 0.015, eave - 0.2), (x1 - 0.03, y + 0.015, eave - 0.012), 0.012)
    count = round((back - front) / 0.5)
    for x in (-half, half):
        for i in range(count):
            y0, y1 = (front + (back - front) * k / count for k in (i, i + 1))
            p.box("blue", (x - 0.015, y0 + 0.03, eave - 0.2), (x + 0.015, y1 - 0.03, eave - 0.012), 0.012)


def gate(p):
    """A flat cloth, a little higher at the back, with a scalloped edge hanging down all round."""
    half, front, back = 1.98, -0.2, 1.25
    low, high = 2.2, 2.36

    def z(y):
        return low + (high - low) * (y - front) / (back - front)

    p.side("orange", [(front, low - 0.05), (back, high - 0.05), (back, high), (front, low)], -half, half)
    # the lattice: cream, but for diamonds half a tile apart and smaller ones between them

    def patch(colour, points, lift):
        verts = [(x, y, z(y) + lift) for x, y in points]
        p.add(kit.from_pydata("patch", verts, [tuple(range(len(verts)))], p.mat(colour)))

    def diamond(colour, x, y, u, v, lift):
        patch(colour, [(x, y - v), (x + u, y), (x, y + v), (x - u, y)], lift)

    m = 0.07
    patch("cream", [(m - half, front + m), (half - m, front + m), (half - m, back - m), (m - half, back - m)], PAINT)
    rows, columns = 3, 7
    dy = (back - front) / rows
    for j in range(rows):
        y = front + dy * (j + 0.5)
        for i in range(columns):
            diamond("orange", (i - 3) * 0.5, y, 0.19, 0.17, 2 * PAINT)
        if j < rows - 1:
            for i in range(columns + 1):
                x, u = (i - 3.5) * 0.5, 0.12
                diamond("orange", x, y + dy / 2, u, 0.12, 2 * PAINT)
                diamond("cream", x, y + dy / 2, u * 0.55, 0.066, 3 * PAINT)

    def scallops(long):
        count = round(long / 0.5)
        step, edge = long / count, []
        for i in range(count):
            for k in range(5):
                t = math.pi * k / 4
                edge.append((-long / 2 + step * (i + 0.5 - 0.5 * math.cos(t)), -0.2 - 0.13 * math.sin(t)))
        return [*[q for i, q in enumerate(edge) if i % 5 or i == 0], (long / 2, 0), (-long / 2, 0)]

    for y in (front, back):
        p.front("orange", scallops(2 * half), (0, y - 0.02, z(y)), 0.04)
    for x in (-half, half):
        ob = p.front("orange", scallops(back - front), (0, -0.02, 0), 0.04)
        ob.matrix_world = Matrix.Translation((x, (front + back) / 2, low)) @ Matrix.Rotation(math.pi / 2, 4, "Z")
    for x in (-half + 0.18, half - 0.18):
        post(p, x, 0, low - 0.03)
        post(p, x, back - 0.32, low + 0.04)


# -- goods --------------------------------------------------------------------------------
def crate(p, z=0.0, marked=False, tall=0.46):
    """Boards over a box, with gaps between them; `marked` with a label and marks burnt into its lid."""
    x, y = 0.42, 0.36
    p.box("crate", (-x, -y, z), (x, y, z + tall - 0.05), 0.015)
    if marked:
        p.box("board", (-x - 0.02, -y - 0.02, z + tall - 0.07), (x + 0.02, y + 0.02, z + tall), 0.015)
        lid = z + tall
        for x0, y0, x1, y1 in ((-0.31, 0.2, 0.31, 0.25), (-0.31, -0.25, 0.31, -0.2), (-0.31, -0.2, -0.26, 0.2)):
            flat(p, "crate", x0, y0, x1, y1, lid)
        for x0, y0, x1, y1 in ((0.26, -0.2, 0.31, 0.2), (-0.18, 0.05, 0.02, 0.1), (0.0, -0.09, 0.2, -0.04)):
            flat(p, "crate", x0, y0, x1, y1, lid)
        upright(p, "label", -0.29, 0.08, 0.29, 0.33, -y, z, 1)
        for x0, x1 in ((-0.2, -0.08), (-0.02, 0.06), (0.12, 0.22)):
            upright(p, "letters", x0, 0.14, x1, 0.27, -y, z, 2)
    else:
        for i in range(3):
            y0 = -y - 0.02 + i * (2 * y + 0.04) / 3
            y1 = y0 + (2 * y + 0.04) / 3 - 0.035
            p.box("board", (-x - 0.02, y0, z + tall - 0.06), (x + 0.02, y1, z + tall), 0.015)


def flat(p, colour, x0, y0, x1, y1, z):
    p.plate(colour, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], PAINT, 0)


def upright(p, colour, x0, z0, x1, z1, y, z, layers):
    p.plate(colour, [(x0, y, z + z0), (x1, y, z + z0), (x1, y, z + z1), (x0, y, z + z1)], layers * PAINT, 0)


def stack(p, marked=False):
    for i in range(3):
        crate(p, 0.47 * i, marked)


def tub(p, colour):
    """A round wooden tub heaped with small round things."""
    r = 0.43
    p.lathe("crate", [(0, 0), (0.33, 0), (r, 0.3), (r, 0.36), (0, 0.36)], segments=20)
    rim = [(r - 0.06, 0.33), (r + 0.015, 0.33), (r + 0.025, 0.37), (r + 0.01, 0.41), (r - 0.06, 0.41)]
    ring = kit.lathe("rim", [*rim, rim[0]], mat=p.mat("hoop"), segments=20)
    p.add(ring, 40)
    p.lathe(colour, [(0, 0.35), (0.38, 0.35), (0.36, 0.41), (0.2, 0.5), (0, 0.53)], segments=16)
    for count, radius, z in ((1, 0, 0.53), (6, 0.15, 0.50), (12, 0.29, 0.44)):
        for i in range(count):
            t = 2 * math.pi * (i + 0.5 * (count == 12)) / count
            ball(p, colour, (radius * math.cos(t), radius * math.sin(t), z), 0.082)


def ball(p, colour, at, r, sides=8, rings=5):
    p.add(kit.sphere("ball", r, at, p.mat(colour), sides, rings))


def jar(p):
    outline = [(0, 0), (0.24, 0), (0.36, 0.1), (0.43, 0.26), (0.41, 0.42), (0.3, 0.55), (0.23, 0.58)]
    outline += [(0.23, 0.63), (0.28, 0.67), (0.25, 0.7), (0.19, 0.67), (0.18, 0.5), (0, 0.5)]
    p.lathe("clay", outline, segments=24)
    p.lathe("hole", [(0, 0.48), (0.183, 0.48), (0.183, 0.52), (0, 0.52)], segments=16)
    rim = [(0.19, 0.655), (0.285, 0.655), (0.29, 0.685), (0.25, 0.715), (0.19, 0.69), (0.19, 0.655)]
    p.add(kit.lathe("rim", rim, mat=p.mat("hoop"), segments=24), 40)


def flowers(p):
    """A pot with a round bunch of red and orange flowers."""
    p.lathe("board", [(0, 0), (0.22, 0), (0.3, 0.2), (0.32, 0.26), (0, 0.26)], segments=16)
    p.lathe("leaf", [(0, 0.22), (0.3, 0.22), (0.4, 0.36), (0.36, 0.5), (0.2, 0.62), (0, 0.65)], segments=11)
    spots = [(0, 0.05, 0.69, "white", "orange")]
    for i in range(5):
        t = 2 * math.pi * (i + 0.25) / 5
        spots.append(
            (0.26 * math.cos(t), 0.26 * math.sin(t), 0.6, *(("red", "yellow") if i % 2 else ("orange", "white")))
        )
    for i in range(8):
        t = 2 * math.pi * i / 8
        colours = ("orange", "white") if i % 4 == 0 else ("red", "yellow")
        spots.append((0.4 * math.cos(t), 0.4 * math.sin(t), 0.45, *colours))
    for i, (x, y, z, petal, centre) in enumerate(spots):
        petals, middle = bmesh.new(), bmesh.new()
        out = Vector((x, y - 0.12))
        blossom(
            petals,
            middle,
            Vector((x, y, z)),
            i * 1.3,
            out.normalized(),
            per=3,
            size=0.95,
            tilt=0.35 + 1.1 * math.hypot(x, y),
        )
        p.add(kit.from_bmesh("petals", petals, p.mat(petal)), 50)
        p.add(kit.from_bmesh("centre", middle, p.mat(centre)), 50)


def bottles(p):
    """A shallow box with white bottles and jars, one with a red band, among leaves."""
    p.box("board", (-0.42, -0.36, 0), (0.42, 0.36, 0.2), 0.02)
    p.box("dark", (-0.36, -0.3, 0.19), (0.36, 0.3, 0.206))
    short = [(0, 0.2), (0.14, 0.2), (0.17, 0.28), (0.17, 0.36), (0, 0.36)]
    for x, y in ((-0.04, -0.17), (0.22, -0.19)):
        p.lathe("yellow", short, (x, y, 0), 14)
        p.lathe("red", [(0, 0.35), (0.172, 0.35), (0.165, 0.42), (0, 0.42)], (x, y, 0), 14)
        p.lathe("white", [(0, 0.41), (0.16, 0.41), (0.15, 0.5), (0.09, 0.57), (0, 0.59)], (x, y, 0), 14)
    for x, y in ((-0.26, 0.0), (-0.06, 0.17)):
        ball(p, "leaf", (x, y + 0.02, 0.32), 0.15, 9, 6)
        ball(p, "white", (x, y, 0.46), 0.13, 10, 7)
    tall = [(0, 0.2), (0.1, 0.2), (0.11, 0.44), (0.06, 0.55), (0.05, 0.65), (0, 0.66)]
    for x, y in ((0.13, 0.15), (0.31, 0.12)):
        p.lathe("white", tall, (x, y, 0), 12)
    ball(p, "leaf", (-0.28, -0.22, 0.27), 0.1, 8, 5)


def balloons(p):
    """A bunch of balloons on strings tied to a small weight."""
    p.lathe("board", [(0, 0), (0.15, 0), (0.17, 0.08), (0.12, 0.16), (0, 0.17)], segments=14)
    bunch = (
        ("yellow", -0.17, -0.13, 0.66, 0.2),
        ("orange", 0.19, -0.11, 0.62, 0.21),
        ("red", -0.24, 0.13, 0.86, 0.17),
        ("green", 0.22, 0.16, 0.92, 0.17),
        ("orange", 0.0, 0.13, 1.04, 0.18),
    )
    for colour, x, y, z, r in bunch:
        profile = [(0, z - 1.18 * r), (0.03, z - 1.18 * r), (0.015, z - 1.08 * r)]
        turns = [math.radians(a) for a in (-70, -45, -20, 5, 30, 55, 75)]
        profile += [(r * math.cos(t), z + r * math.sin(t) * (1.08 if t < 0 else 1.0)) for t in turns] + [(0, z + r)]
        p.lathe(colour, profile, (x, y, 0), 14, 60)
        p.add(kit.tube("string", [(0, 0, 0.15), (x, y, z - 1.15 * r)], 0.008, p.mat("white"), 4))


def board(p):
    """The notice of Berry Crush rankings: a sheet in an orange frame, leaning back on two legs."""
    lean = Matrix.Rotation(math.radians(-24), 4, "X")
    made, p.made = p.made, []
    p.box("frame", (-0.44, -0.03, 0.12), (0.44, 0.03, 0.88), 0.02)
    p.box("board", (-0.44, -0.04, 0.9), (0.44, 0.05, 0.98), 0.02)
    upright(p, "paper", -0.36, 0.2, 0.36, 0.82, -0.03, 0, 1)
    for i in range(3):
        for x0, x1 in ((-0.3, -0.17), (-0.13, 0.0), (0.06, 0.15), (0.2, 0.3)):
            upright(p, "ink", x0, 0.3 + 0.15 * i, x1, 0.36 + 0.15 * i, -0.03, 0, 2)
    for ob in p.made:
        ob.matrix_world = Matrix.Translation((0, -0.12, 0)) @ lean @ ob.matrix_basis
    p.made = made + p.made
    for x in (-0.38, 0.38):
        p.box("leg", (x - 0.035, -0.17, 0), (x + 0.035, -0.1, 0.22), 0.01)
        p.add(kit.tube("leg", [(x, 0.3, 0), (x, 0.12, 0.72)], 0.03, p.mat("leg"), 6))


STALLS = {"wide": lambda p: stall(p, 4), "narrow": lambda p: stall(p, 3), "gate": gate}
GOODS = {
    "crate": crate,
    "crate_marked": lambda p: crate(p, marked=True),
    "stack": stack,
    "stack_marked": lambda p: stack(p, True),
    "tub_green": lambda p: tub(p, "green"),
    "tub_orange": lambda p: tub(p, "orange"),
    "tub_red": lambda p: tub(p, "red"),
    "jar": jar,
    "flowers": flowers,
    "bottles": bottles,
    "balloons": balloons,
    "board": board,
}
MODELS = {"market_stall": (STALLS, STALL_COLOURS, 0.75), "market_goods": (GOODS, GOODS_COLOURS, 0.45)}


def build(name, out, blend):
    kit.reset()
    meshes, colours, rough = MODELS[name]
    p = kit.Parts(kit.Palette(name, colours, rough=rough))
    done = []
    for piece, make in meshes.items():
        make(p)
        ob = kit.join(p.take(), piece)
        kit.apply_transforms(ob)
        done.append(ob)
        print(piece, sum(len(f.vertices) - 2 for f in ob.data.polygons), "triangles")
    kit.export(done, name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS):
        build(name, out, blend)
