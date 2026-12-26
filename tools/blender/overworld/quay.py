"""What stands along the quays of Slateport, Route 110 and the Battle Frontier: the low white wall and
the mooring bollards, and the clipped round bush beside Slateport's museum and tent.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/quay.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all three to godot/assets/overworld, or only --variant's:

  sea_wall    a tile of wall along one edge of its tile, `n`, `e`, `s` or `w`, or round a corner, `nw`,
              `ne`, `sw` or `se` (General 0x03d-0x04f, Slateport 0x234-0x2ff)
  bollard     Slateport 0x32d
  round_bush  Slateport 0x243

The wall is a row of white blocks half a tile wide, one to a tile, with a joint between: its south and
east sides are drawn grey because they face away from the sun in the north west. The bollard is a
post whose head leans over to one side, also all white. The bush is a ball of leaf clumps in rows:
the drawing's dark checks are the shade under each clump.

Units are tiles, the front faces -Y, and the origin is the middle of the tile, on the ground.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import bmesh  # noqa: E402
import kit  # noqa: E402
from mathutils import Vector  # noqa: E402

HEIGHT, WIDE = 0.34, 0.46  # the wall's
JOINT = 0.022
# the bush's rows of leaf clumps from the top down: how far up the ball (radians), how many, their turn
# in clumps, and their size
CLUMPS = (
    (math.pi / 2, 1, 0.0, 0.16),
    (0.95, 6, 0.25, 0.155),
    (0.42, 9, 0.25, 0.15),
    (-0.10, 10, 0.75, 0.15),
    (-0.62, 8, 0.0, 0.15),
)
DOME = 0.7  # how tall a clump is, against its width


WALL = {"white": "#f2f2f4", "joint": "#bcbcc4"}


def wall_piece(p, edge):
    """A tile of the wall along `edge` (n, e, s or w) or round a corner (nw, ne, sw or se)."""
    e = 0.5 - 0.02  # the wall's outer face, just inside the tile's edge
    i = e - WIDE

    def block(x0, y0, x1, y1, core):
        """A block of the wall, and the narrower core that shows in the joint at its ends."""
        p.box("white", (x0, y0, 0), (x1, y1, HEIGHT), 0.035)
        p.box("joint", core[:2] + (0,), core[2:] + (HEIGHT - 0.05,))

    j, c = 0.5 - JOINT, 0.05
    spans = {  # an edge's block, end to end, and its core
        "n": ((-j, i, j, e), (-0.5, i + c, 0.5, e - c)),
        "s": ((-j, -e, j, -i), (-0.5, c - e, 0.5, -i - c)),
        "e": ((i, -j, e, j), (i + c, -0.5, e - c, 0.5)),
        "w": ((-e, -j, -i, j), (c - e, -0.5, -i - c, 0.5)),
    }
    if len(edge) == 1:
        block(*spans[edge][0], spans[edge][1])
        return
    # a corner: the block along the north or south edge runs through, the other ends at it
    block(*spans[edge[0]][0], spans[edge[0]][1])
    (x0, y0, x1, y1), core = spans[edge[1]]
    if edge[0] == "n":
        y1, core = i - 2 * JOINT, (*core[:3], i)
    else:
        y0, core = 2 * JOINT - i, (core[0], -i, *core[2:])
    block(x0, y0, x1, y1, core)


def sea_wall(out, blend):
    p = kit.Parts(kit.Palette("sea_wall", WALL, rough=0.7))
    pieces = []
    for edge in ("n", "e", "s", "w", "nw", "ne", "sw", "se"):
        wall_piece(p, edge)
        pieces.append(kit.join(p.take(), edge))
        kit.apply_transforms(pieces[-1])
    kit.export(pieces, "sea_wall", out, blend)


def bollard(out, blend):
    p = kit.Parts(kit.Palette("bollard", {"white": kit.painted_metal("#eef1f8"), "foot": "#b9c4da"}, rough=0.45))
    p.lathe("foot", [(0, 0), (0.29, 0), (0.29, 0.04), (0.25, 0.07), (0, 0.07)], segments=20)
    # the post and its head as one round body, swept along a line that bends over to the east
    line = [(0, 0.02, 0.21), (0, 0.18, 0.19), (0.0, 0.36, 0.18), (0.015, 0.48, 0.195), (0.04, 0.58, 0.235)]
    line += [(0.07, 0.67, 0.275), (0.1, 0.75, 0.285), (0.125, 0.82, 0.25), (0.14, 0.87, 0.17), (0.145, 0.89, 0.07)]
    n = 20
    verts, faces = [], []
    for k, (x, z, r) in enumerate(line):
        head = max(0.0, (z - 0.4) / 0.5)
        for a in range(n):
            t = 2 * math.pi * a / n
            u = r * math.cos(t) * (1 + 0.35 * min(head * 1.6, 1) * (math.cos(t) > 0))
            verts.append((x + u - 0.03, 0.9 * r * math.sin(t), z - 0.16 * head * (u + 0.1)))
        if k:
            faces += [((k - 1) * n + a, (k - 1) * n + (a + 1) % n, k * n + (a + 1) % n, k * n + a) for a in range(n)]
    faces += [tuple(range(n - 1, -1, -1)), tuple((len(line) - 1) * n + a for a in range(n))]
    p.add(kit.from_pydata("post", verts, faces, p.mat("white")), 60)
    model = kit.join(p.take(), "bollard")
    kit.apply_transforms(model)
    kit.export([model], "bollard", out, blend)


def round_bush(out, blend):
    """A ball of round leaf clumps in rows, each clump's lower lip dark, which draws the scallops."""
    p = kit.Parts(kit.Palette("round_bush", {"leaf": "#92d863", "lip": "#4b9a40", "under": "#2f6f30"}, rough=0.8))
    middle, radius, squash = 0.40, 0.33, 0.92
    core = [(math.sin(t) * radius, middle - math.cos(t) * radius * squash) for t in (k * math.pi / 8 for k in range(9))]
    core[0], core[-1] = (0, core[0][1]), (0, core[-1][1])
    p.lathe("under", core, segments=16, angle=80)
    clumps = []
    for up, count, turn, size in CLUMPS:
        for i in range(count):
            t = math.tau * (i + turn) / count
            out_of = Vector((math.cos(up) * math.cos(t), math.cos(up) * math.sin(t), math.sin(up)))
            clumps.append((up, t, size, out_of, Vector((0, 0, 1)).rotation_difference(out_of).to_matrix()))

    def within(co, clump):
        _, _, size, out_of, spin = clump
        q = spin.transposed() @ (co - out_of * radius)
        return Vector((q.x, q.y, q.z / DOME)).length < size

    for clump in clumps:
        up, t, size, out_of, spin = clump
        down = Vector((math.sin(up) * math.cos(t), math.sin(up) * math.sin(t), -math.cos(up)))
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=size)
        for v in bm.verts:
            v.co = spin @ Vector((v.co.x, v.co.y, v.co.z * DOME)) + out_of * radius
        others = [c for c in clumps if c is not clump]
        hidden = [
            f
            for f in bm.faces
            if f.calc_center_median().length < radius or any(all(within(v.co, c) for v in f.verts) for c in others)
        ]
        bmesh.ops.delete(bm, geom=hidden, context="FACES")
        edge = out_of * radius + down * size * 0.3  # where the clump's lip begins
        if up < 1.5:
            bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces], plane_co=edge, plane_no=down)
        bm.faces.index_update()
        lips = {f.index for f in bm.faces if up < 1.5 and (f.calc_center_median() - edge).dot(down) > 0}
        for v in bm.verts:
            v.co.z = middle + v.co.z * squash
        ob = kit.from_bmesh("clump", bm, p.mat("leaf"))
        uv = ob.data.uv_layers.active.data
        for f in ob.data.polygons:
            if f.index in lips:
                for loop in f.loop_indices:
                    uv[loop].uv = (0.5, 0.5)  # the palette's middle cell, the lip
        p.add(ob, 80)
    kit.export([kit.join(p.take(), "round_bush")], "round_bush", out, blend)


MODELS = {"sea_wall": sea_wall, "bollard": bollard, "round_bush": round_bush}


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS):
        kit.reset()
        MODELS[name](out, blend)
