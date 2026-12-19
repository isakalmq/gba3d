# The pointed 2x2 land boulders, centred where their four tiles meet.
# blender -b --factory-startup -P tools/blender/overworld/boulder.py -- --variant boulder_olive
from pathlib import Path
import sys

import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sea_rock import chisel, kit, lump  # noqa: E402


VARIANTS = {
    "boulder": ("#9b7876", "#c5a499", "#765653"),
    "boulder_olive": ("#888562", "#bcb794", "#646447"),
    "boulder_volcanic": ("#9f6553", "#ca8d74", "#783e2f"),
}


def main():
    name, (stone, light, dark) = kit.variant(VARIANTS)
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    bm = bmesh.new()
    lump(
        bm,
        (0, 0, 0.13),
        (0.73, 0.66, 0.93),
        chisel(12, top=(0.19, -0.07, 1, 0.88), seed=12, lo=0.78, hi=0.94),
        3,
        seed=7,
        lean=(0.18, 0.10),
        bumps=0.06,
    )
    lump(bm, (-0.37, -0.19, 0.01), (0.34, 0.35, 0.46), chisel(7, seed=3), 2, seed=4)
    lump(bm, (0.33, 0.22, 0.02), (0.32, 0.32, 0.42), chisel(7, seed=5), 2, seed=9)

    # Bury the base slightly so it meets the terrain at the tile seams.
    cut = bmesh.ops.bisect_plane(
        bm,
        geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
        plane_co=(0, 0, -0.13),
        plane_no=(0, 0, 1),
        clear_inner=True,
    )
    rim = [edge for edge in cut["geom_cut"] if isinstance(edge, bmesh.types.BMEdge)]
    bmesh.ops.holes_fill(bm, edges=rim, sides=0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    rock = kit.from_bmesh(name, bm, kit.material(name, stone, rough=0.9))
    top = kit.material(name + "_top", light, rough=0.9)
    foot = kit.material(name + "_foot", dark, rough=0.9)
    kit.set_material(rock, top, kit.faces_where(rock, lambda c, n: c.z > 0.36 and n.z > 0.52))
    kit.set_material(rock, foot, kit.faces_where(rock, lambda c, n: c.z < 0.14 or n.z < -0.18))
    kit.smooth(rock, angle=22)
    kit.export([rock], name, out, blend)


if __name__ == "__main__":
    main()
