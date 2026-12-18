# The two white equipment cabinets beside the machine in Professor Birch's lab
# (LittlerootTown_ProfessorBirchsLab column 12, row 7), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/lab_equipment.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/lab_equipment.glb. Tested with Blender 4.5 LTS.
#
# The sprite (14 x 17 px): two narrow units side by side, outlined in slate, each with a
# white top and a light grey (#b5b5a5) front crossed by grey lines over a dark notched foot
# with a red light in it. Read as lab instruments (a pair of analysers): grey cabinets
# with white lids, ribbed vents across the front and a red status lamp in a recess.
# Plain colours, no textures.
#
# Units are tiles. Origin: middle of the footprint at floor level, the front towards -Y.
# 0.9 wide (two units), 0.55 deep, 0.78 high.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

UW, D, H = 0.43, 0.55, 0.78
LID = 0.05

PAL = kit.Palette(
    "lab_equipment", {"white": "#f8f8f6", "grey": "#bcbcac", "line": "#8c8c94", "slate": "#424252"}, rough=0.35
)
white_m, grey_m, line_m, slate_m = (PAL[k] for k in ("white", "grey", "line", "slate"))
lamp_m = kit.material("equip_lamp", "#e04a3a", rough=0.3, emission="#ff5040", emission_strength=1.5)

parts = []
F = -D / 2
for i, cx in enumerate((-UW / 2 - 0.01, UW / 2 + 0.01)):
    x0, x1 = cx - UW / 2, cx + UW / 2
    parts.append(kit.box_minmax(f"body{i}", (x0, F, 0.0), (x1, D / 2, H - LID), grey_m, bevel=0.012, segments=2))
    parts.append(
        kit.box_minmax(
            f"lid{i}", (x0 - 0.005, F - 0.005, H - LID), (x1 + 0.005, D / 2, H), white_m, bevel=0.015, segments=3
        )
    )
    # ribbed vents across the upper front
    for k in range(4):
        z = H - LID - 0.07 - k * 0.075
        parts.append(
            kit.box_minmax(
                f"rib{i}{k}",
                (x0 + 0.03, F - 0.004, z - 0.014),
                (x1 - 0.03, F + 0.002, z + 0.014),
                line_m,
                bevel=0.004,
                segments=1,
            )
        )
    # a dark recess at the foot with the grey front stepping in round it, the lamp in it
    parts.append(kit.box_minmax(f"recess{i}", (x0 + 0.04, F - 0.003, 0.03), (x1 - 0.04, F + 0.03, 0.2), slate_m))
    parts.append(
        kit.box_minmax(
            f"step{i}", (x0 + 0.11, F - 0.006, 0.05), (x1 - 0.11, F + 0.03, 0.17), grey_m, bevel=0.006, segments=1
        )
    )
    parts.append(kit.sphere(f"lamp{i}", 0.02, (cx, F - 0.008, 0.1), lamp_m, segments=12, rings=6))

eq = kit.join(parts, "lab_equipment")
kit.export([eq], "lab_equipment", OUT, BLEND)
