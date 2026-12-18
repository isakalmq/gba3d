# The low white cabinet beside the TV in the Littleroot houses' living rooms
# (LittlerootTown_BrendansHouse_1F columns 2-3, rows 4-5; May's columns 7-8), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/low_cabinet.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/low_cabinet.glb. Tested with Blender 4.5 LTS.
#
# The sprite (30 x 23 px): a large white top seen from above, a pale (#d6d6b5) line along
# its front edge, and a light grey (#b5b5a5) front with two wide, shallow drawer panels
# outlined in grey (#848494), all outlined in slate. Read as a low sideboard: a white
# lacquered top with a rounded edge over a grey body with two flush drawers and finger
# grooves along their top edges, on a slate plinth. Plain colours, no textures.
#
# Units are tiles. Origin: middle of the footprint at floor level, the back towards +Y.
# 1.9 wide, 0.72 deep, 0.62 high.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

W, D, H = 1.9, 0.72, 0.62
TOP_T = 0.045
PLINTH = 0.05

top_m = kit.material("low_cabinet_top", "#ffffff", rough=0.22)
lip_m = kit.material("low_cabinet_lip", "#d6d6b5", rough=0.3)
body_m = kit.material("low_cabinet_body", "#b5b5a5", rough=0.35)
line_m = kit.material("low_cabinet_line", "#848494", rough=0.5)
slate_m = kit.material("low_cabinet_slate", "#52526b", rough=0.5)

parts = []
F = -D / 2
parts.append(kit.box_minmax("plinth", (-W / 2 + 0.04, F + 0.04, 0), (W / 2 - 0.04, D / 2 - 0.02, PLINTH), slate_m))
parts.append(
    kit.box_minmax("body", (-W / 2, F + 0.02, PLINTH), (W / 2, D / 2, H - TOP_T), body_m, bevel=0.01, segments=2)
)
# the top: white, overhanging a touch, with a pale lip along its front edge
parts.append(
    kit.box_minmax(
        "top", (-W / 2 - 0.015, F - 0.005, H - TOP_T), (W / 2 + 0.015, D / 2, H), top_m, bevel=0.016, segments=3
    )
)
parts.append(
    kit.box_minmax("lip", (-W / 2 + 0.01, F + 0.004, H - TOP_T - 0.018), (W / 2 - 0.01, F + 0.022, H - TOP_T), lip_m)
)
# two flush drawers, a dark gap round each and a finger groove along the top
GAP = 0.012
z0, z1 = PLINTH + 0.03, H - TOP_T - 0.03
for i, (a, b) in enumerate(((-W / 2 + 0.05, -GAP / 2), (GAP / 2, W / 2 - 0.05))):
    parts.append(kit.box_minmax(f"gap{i}", (a - GAP, F + 0.012, z0 - GAP), (b + GAP, F + 0.021, z1 + GAP), line_m))
    parts.append(kit.box_minmax(f"drawer{i}", (a, F, z0), (b, F + 0.02, z1), body_m, bevel=0.008, segments=2))
    parts.append(
        kit.box_minmax(
            f"groove{i}",
            (a + 0.06, F - 0.002, z1 - 0.045),
            (b - 0.06, F + 0.006, z1 - 0.03),
            line_m,
            bevel=0.004,
            segments=1,
        )
    )

cabinet = kit.join(parts, "low_cabinet")
kit.export([cabinet], "low_cabinet", OUT, BLEND)
