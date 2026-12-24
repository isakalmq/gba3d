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
post whose head leans over to one side, also all white. The bush is one green: pale on top and
dark below for the light.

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


def sea_wall(out, blend):
    p = kit.Parts(kit.Palette("sea_wall", {"white": "#f2f2f4", "joint": "#bcbcc4"}, rough=0.7))
    e = 0.5 - 0.02  # the wall's outer face, just inside the tile's edge
    i = e - WIDE

    def block(x0, y0, x1, y1, core):
        """A block of the wall, and the narrower core that shows in the joint at its ends."""
        p.box("white", (x0, y0, 0), (x1, y1, HEIGHT), 0.035)
        p.box("joint", core[:2] + (0,), core[2:] + (HEIGHT - 0.05,))

    def piece(edge):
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

    pieces = []
    for edge in ("n", "e", "s", "w", "nw", "ne", "sw", "se"):
        piece(edge)
        pieces.append(kit.join(p.take(), edge))
        kit.apply_transforms(pieces[-1])
    kit.export(pieces, "sea_wall", out, blend)


def bollard(out, blend):
    p = kit.Parts(kit.Palette("bollard", {"white": "#eef1f8", "foot": "#b9c4da"}, rough=0.45))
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
    """A ball clipped in soft clumps: the surface swells round points spread evenly over it."""
    p = kit.Parts(kit.Palette("round_bush", {"leaf": "#86cc58", "under": "#4f9440"}, rough=0.8))
    count = 46
    clumps = []
    for i in range(count):
        z = 1 - 2 * (i + 0.5) / count
        t = i * math.pi * (3 - math.sqrt(5))
        r = math.sqrt(1 - z * z)
        clumps.append(Vector((r * math.cos(t), r * math.sin(t), z)))
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1)
    for v in bm.verts:
        d = v.co.normalized()
        near = sorted((d - c).length for c in clumps)[:2]
        gap = min((near[1] - near[0]) / 0.16, 1.0)  # 0 in the crease between two clumps
        r = 0.445 * (0.905 + 0.095 * math.sqrt(gap))
        v.co = Vector((d.x * r, d.y * r, 0.40 + d.z * r * 0.92))
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(4), verts=bm.verts, edges=bm.edges)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.faces.index_update()
    dark = {f.index for f in bm.faces if f.calc_center_median().z < 0.27}
    ob = kit.from_bmesh("bush", bm, p.mat("leaf"))
    uv = ob.data.uv_layers.active.data
    for f in ob.data.polygons:
        if f.index in dark:
            for loop in f.loop_indices:
                uv[loop].uv = (0.75, 0.5)
    p.add(ob, 70)
    kit.export([kit.join(p.take(), "round_bush")], "round_bush", out, blend)


MODELS = {"sea_wall": sea_wall, "bollard": bollard, "round_bush": round_bush}


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS):
        kit.reset()
        MODELS[name](out, blend)
