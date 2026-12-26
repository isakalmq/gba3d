"""What stands between the Battle Frontier's buildings: the arches over its road, the flags on its walls
and the troughs of red flowers.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/frontier_props.py \\
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all three to godot/assets/overworld, or only --variant's. Read off the Battle Frontier's tilesets,
16 px a tile:

  frontier_arch   five tiles wide (0x20b-0x226). Its top is one smooth curve over the opening, with two level
                  shoulders at each end; the front is one blue. The lines over the top have no shadow: they
                  are the joints of its stones, painted. The columns are drawn with dark lines
                  down them: flutes. They stand on a pedestal with a sunk panel, under a bowl. The emblem
                  hangs in front.
  frontier_flag   a tile of the low white wall (quay.py) with a flag on it: `n` and `n_east` on the north
                  edge with the pole in the west or east half (0x3d6, 0x3f9), `s` on the south edge
                  (0x3fd) and `w` on the west edge (0x3f5).
  flower_trough   the nine tiles of a trough of any size, `nw` to `se` like a bed of soil's (0x208-0x21a
                  and 0x2c8-0x307). It has cut corners, an orange coping, and a front with a blue and a
                  red band, which are level and without a shadow: paint.

The flag's cloth is the material `flag` (flag.gdshader), which waves it and paints the emblem on it. Its
UV is the place on the cloth in tiles, from the pole and from its middle up.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge, for the arch, and the middle of the tile, on the ground, for the others.
"""

import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "interior")]
import bmesh  # noqa: E402
import kit  # noqa: E402
import quay  # noqa: E402
from flowers import leaf  # noqa: E402
from frontier_building import EMBLEM, emblem  # noqa: E402
from mathutils import Vector  # noqa: E402

# -- the arch ------------------------------------------------------------------------------------
STONE = {"pale": "#dee6ee", "light": "#bdcde6", "blue": "#9cacdd", "groove": "#6d7396", "panel": "#7f8fc4"}
SPAN, SPRING, CROWN = 1.48, 2.36, 3.0  # half the opening, where its curve begins and the opening's top
FEET = 2.03  # where the arch rests on its columns
CURVE = (3.13, 3.56)  # the height of the curved top at its ends and in the middle
# the level shoulders beyond the curve: how far they reach, and how high they are
SHOULDERS = [(1.98, 2.94), (2.46, 2.5)]
JOINTS = (0.5, 1.0)  # the joints between the curve's stones
DEEP = 0.46  # half its depth
MIDDLE = -1.0  # y, the middle of the row its feet stand on


def arch(name, out, blend):
    p = kit.Parts(kit.Palette(name, STONE | EMBLEM, rough=0.65))
    y0, y1 = MIDDLE - DEEP, MIDDLE + DEEP

    def under(x):
        return SPRING + (CROWN - SPRING) * math.sqrt(max(0.0, 1 - (x / SPAN) ** 2))

    def over(x):
        wide = 1.1 * SPAN  # an ellipse a little wider than the opening, so its ends don't drop straight down
        bend = (1 - math.sqrt(1 - (x / wide) ** 2)) / (1 - math.sqrt(1 - (SPAN / wide) ** 2))
        return CURVE[1] - (CURVE[1] - CURVE[0]) * bend

    # across it: x, the height of its underside and of its top
    profile = [(x, under(x), over(x)) for x in (SPAN * math.sin(math.pi / 2 * k / 20) for k in range(21))]
    inner = SPAN
    for reach, high in SHOULDERS:
        profile += [(inner, FEET, high), (reach, FEET, high)]
        inner = reach
    profile = [(-x, low, high) for x, low, high in reversed(profile[1:])] + profile
    span(p, profile, y0, y1)
    joints = []
    for x in (s * x for x in JOINTS for s in (-1, 1)):
        a, b = ((x + d, over(x + d) + 0.004) for d in (-0.014, 0.014))
        joints.append([(a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1])])
    p.paint("groove", joints)
    for s in (-1, 1):
        column(p, s * 1.98)
    emblem(p, (0, y0 - 0.02, 3.02), 1.24, 0.0, 0.09)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model], name, out, blend)


def span(p, profile, y0, y1):
    """The arch itself: `profile` gives (x, underside, top) from left to right, the same x twice at a step.
    Its top is pale with a lighter edge to the front and the back."""
    rows = (y0, y0 + 0.2, y1 - 0.2, y1)
    verts, faces, colours = [], [], []
    for x, low, high in profile:
        verts += [(x, y0, low), *((x, y, high) for y in rows), (x, y1, low)]
    n = len(verts) // len(profile)

    def face(colour, *corners):
        faces.append(corners)
        colours.append(colour)

    for k, ((x0, low0, high0), (x1, low1, high1)) in enumerate(zip(profile, profile[1:])):
        a, b = k * n, (k + 1) * n
        if x1 > x0:
            face("blue", a, b, b + 1, a + 1)
            face("blue", b + 5, a + 5, a + 4, b + 4)
        if (x0, high0) != (x1, high1):
            for i, colour in ((1, "light"), (2, "pale"), (3, "light")):
                face(colour if x1 > x0 else "blue", a + i, b + i, b + i + 1, a + i + 1)
        if (x0, low0) != (x1, low1):
            face("blue", a, a + 5, b + 5, b)
    last = len(verts) - n
    face("blue", 0, 1, 2, 3, 4, 5)
    face("blue", *(last + i for i in reversed(range(6))))
    ob = p.add(kit.from_pydata("span", verts, faces, p.mat("blue")), 30)
    for colour in ("light", "pale"):
        p.repaint(ob, colour, {i for i, c in enumerate(colours) if c == colour})


def column(p, x):
    y = MIDDLE
    p.box("blue", (x - 0.48, y - 0.46, 0), (x + 0.48, y + 0.46, 0.44), 0.02)
    p.box("light", (x - 0.45, y - 0.43, 0.42), (x + 0.45, y + 0.43, 0.74), 0.02)
    p.box("panel", (x - 0.3, y - 0.445, 0.5), (x + 0.3, y - 0.4, 0.67))
    p.box("pale", (x - 0.47, y - 0.45, 0.72), (x + 0.47, y + 0.45, 0.8), 0.02)
    # the shaft with its flutes, and the bowl it carries
    n, rings = 40, []
    for z in (0.78, 1.36):
        rings.append([])
        for k in range(n):
            r = 0.27 if k % 4 in (0, 1) else 0.215
            t = math.tau * k / n
            rings[-1].append((x + r * math.cos(t), y + r * math.sin(t), z))
    shaft = p.loft("light", rings)
    p.repaint(shaft, "groove", {2 + k for k in range(n) if k % 4 == 2})
    p.lathe("light", [(0, 0.78), (0.33, 0.78), (0.33, 0.85), (0.27, 0.9), (0, 0.9)], (x, y, 0), 24)
    bowl = [(0, 1.32), (0.25, 1.32), (0.36, 1.42), (0.42, 1.56), (0.44, 1.7), (0, 1.7)]
    p.lathe("light", bowl, (x, y, 0), 24, 50)
    p.lathe("groove", [(0, 1.3), (0.285, 1.3), (0.285, 1.345), (0, 1.345)], (x, y, 0), 24)
    p.box("blue", (x - 0.48, y - DEEP - 0.02, 1.69), (x + 0.48, y + DEEP + 0.02, FEET), 0.015)


# -- the flags -----------------------------------------------------------------------------------
POLE = {"pole": "#8a8a96", "cap": "#a89536"}
TALL, CLOTH_LONG, CLOTH_TALL = 2.3, 1.02, 0.78
FLAGS = {"n": (-0.25, 0.25), "n_east": (0.25, 0.25), "s": (-0.25, -0.25), "w": (-0.25, 0.0)}


def flag(name, out, blend):
    p = kit.Parts(kit.Palette(name, quay.WALL | POLE, rough=0.7), flag=kit.material("flag", base="#ffd22e", rough=0.8))
    p.materials["flag"].use_backface_culling = False
    pieces = []
    for piece, (x, y) in FLAGS.items():
        quay.wall_piece(p, piece[0])
        p.lathe("pole", [(0, 0.3), (0.085, 0.3), (0.085, 0.42), (0.04, 0.46), (0, 0.46)], (x, y, 0), 12)
        p.lathe("pole", [(0, 0.4), (0.036, 0.4), (0.036, TALL), (0, TALL)], (x, y, 0), 10)
        p.lathe("cap", [(0, TALL - 0.02), (0.05, TALL), (0.05, TALL + 0.05), (0, TALL + 0.09)], (x, y, 0), 10)
        verts, faces, uvs, n, m = [], [], [], 16, 4
        for i in range(n + 1):
            for k in range(m + 1):
                u, v = CLOTH_LONG * i / n, CLOTH_TALL * (k / m - 0.5)
                uvs.append((u, v))
                verts.append((x + 0.03 + u, y, TALL - 0.03 - CLOTH_TALL / 2 + v))
        for i in range(n):
            for k in range(m):
                a = i * (m + 1) + k
                faces.append((a, a + m + 1, a + m + 2, a + 1))
        cloth = kit.from_pydata("cloth", verts, faces, p.mat("flag"))
        layer = kit.uv_layer(cloth.data)
        for loop in cloth.data.loops:
            layer.data[loop.index].uv = uvs[loop.vertex_index]
        p.add(cloth, 180)
        pieces.append(kit.join(p.take(), piece))
        kit.apply_transforms(pieces[-1])
    kit.export(pieces, name, out, blend)


# -- the flower troughs --------------------------------------------------------------------------
TROUGH = {
    "coping": "#fcb680",
    "edge": "#ee9473",
    "red": "#cd4a55",
    "band": "#9cacdd",
    "slate": "#4c5478",
    "soil": "#2f5a30",
    "leaf": "#3d8f34",
    "young": "#7cc65a",
    "rose": "#d2414f",
    "rose_in": "#f58d78",
}
OUT, WIDE, CUT = 0.45, 0.3, 0.4  # its outer face from the tile's middle, the coping's width, the cut corner's
HIGH = 0.52
FLOWERS = 0.42  # how high the bed of flowers starts


def trough(name, out, blend):
    p = kit.Parts(kit.Palette(name, TROUGH, rough=0.75))
    pieces = []
    for piece in ("nw", "n", "ne", "w", "middle", "e", "sw", "s", "se"):
        edges = "" if piece == "middle" else piece
        rim(p, edges)
        flowers(p, edges)
        pieces.append(kit.join(p.take(), piece))
        kit.apply_transforms(pieces[-1])
    kit.export(pieces, name, out, blend)


def line(edges, inset):
    """The outline of a tile of the trough, `inset` in from its outer face, counter-clockwise, as
    (x, y, whether the side that starts here is on the outside)."""
    o = OUT - inset
    east, west = (o if "e" in edges else 0.5), (-o if "w" in edges else -0.5)
    north, south = (o if "n" in edges else 0.5), (-o if "s" in edges else -0.5)
    cut = CUT - inset * 0.42
    points = []
    corners = (("s", "w", west, south), ("s", "e", east, south), ("n", "e", east, north), ("n", "w", west, north))
    for k, (a, b, x, y) in enumerate(corners):
        after = "sen"[k] if k < 3 else "w"
        if a in edges and b in edges:
            sx, sy = math.copysign(cut, x), math.copysign(cut, y)
            pair = [(x - sx, y), (x, y - sy)]
            if k in (0, 2):
                pair.reverse()
            points += [(*pair[0], True), (*pair[1], after in edges)]
        else:
            points.append((x, y, after in edges))
    return points


def rim(p, edges):
    """The sides, with their painted bands, and the coping on them."""
    # height, inset, and the colour of the band up to there
    bands = [(0.0, 0.0, None), (0.13, 0.0, "red"), (0.17, 0.0, "slate"), (0.31, 0.0, "band"), (0.36, 0.0, "slate")]
    bands += [
        (HIGH - 0.1, 0.0, "edge"),
        (HIGH - 0.1, -0.03, "coping"),
        (HIGH - 0.02, -0.03, "coping"),
        (HIGH, -0.01, "coping"),
    ]
    bands += [(HIGH, WIDE - 0.02, "coping"), (HIGH - 0.02, WIDE, "coping"), (FLOWERS - 0.1, WIDE, "slate")]
    loops = [line(edges, inset) for _, inset, _ in bands]
    for k in range(1, len(bands)):
        (z0, _, _), (z1, _, colour) = bands[k - 1], bands[k]
        verts, faces = [], []
        for i, (x, y, outside) in enumerate(loops[k]):
            if not outside:
                continue
            j = (i + 1) % len(loops[k])
            a, b, c, d = loops[k - 1][i], loops[k - 1][j], loops[k][j], (x, y)
            faces.append(tuple(range(len(verts), len(verts) + 4)))
            verts += [(a[0], a[1], z0), (b[0], b[1], z0), (c[0], c[1], z1), (d[0], d[1], z1)]
        if faces:
            p.add(kit.from_pydata("band", verts, faces, p.mat(colour)))
    soil = [(x, y, FLOWERS - 0.08) for x, y, _ in line(edges, WIDE - 0.03)]
    p.paint("soil", [soil])


def flowers(p, edges):
    """Red blossoms close together, each of one round of petals about a paler heart, over leaves."""
    rng = random.Random("trough" + edges)
    x0, x1 = (-OUT + WIDE if "w" in edges else -0.5), (OUT - WIDE if "e" in edges else 0.5)
    y0, y1 = (-OUT + WIDE if "s" in edges else -0.5), (OUT - WIDE if "n" in edges else 0.5)
    nx, ny = max(1, round((x1 - x0) / 0.25)), max(1, round((y1 - y0) / 0.25))
    rose, heart = bmesh.new(), bmesh.new()
    leaves = {"leaf": bmesh.new(), "young": bmesh.new()}
    for i in range(nx):
        for k in range(ny):
            x = x0 + (i + (0.36 if k % 2 else 0.64)) * (x1 - x0) / nx + rng.uniform(-0.02, 0.02)
            y = y0 + (k + 0.5) * (y1 - y0) / ny + rng.uniform(-0.02, 0.02)
            if len(edges) == 2:  # not in the cut corner
                reach = (x if "e" in edges else -x) + (y if "n" in edges else -y)
                if reach > 2 * (OUT - WIDE) - (CUT - WIDE * 0.42) - 0.08:
                    continue
            z, spin = FLOWERS + 0.1 + rng.uniform(-0.025, 0.035), rng.uniform(0, math.tau)
            bloom(rose, (x, y, z), 0.128, 0.055, spin)
            bloom(heart, (x, y, z + 0.032), 0.062, 0.03, spin + 0.4)
            for t in range(2):
                bm = leaves["young" if (i + k + t) % 3 == 0 else "leaf"]
                yaw = spin + t * 2.6 + rng.uniform(-0.4, 0.4)
                leaf(bm, (x, y, FLOWERS - 0.06), yaw, 0.24, 0.15, 1.0, 0.9, fold=0.3, stations=(0.45,))
    for bm, colour in ((rose, "rose"), (heart, "rose_in"), *((bm, c) for c, bm in leaves.items())):
        p.add(kit.from_bmesh(colour, bm, p.mat(colour)), 50)


def bloom(bm, at, r, dome, spin):
    """A low dome with five lobes."""
    n = 10
    top = bm.verts.new((at[0], at[1], at[2] + dome))
    ring = []
    for k in range(n):
        t = spin + math.tau * k / n
        q = r if k % 2 else r * 0.84
        ring.append(bm.verts.new(Vector(at) + Vector((q * math.cos(t), q * math.sin(t), -dome * 0.5))))
    for k in range(n):
        bm.faces.new((top, ring[k], ring[(k + 1) % n]))


MODELS = {"frontier_arch": arch, "frontier_flag": flag, "flower_trough": trough}


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS):
        kit.reset()
        MODELS[name](name, out, blend)
