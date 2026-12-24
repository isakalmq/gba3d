# The Pokémon Storage System PC in the Pokémon Center (LAYOUT_POKEMON_CENTER_1F, column 10,
# rows 1-2, the same in every town), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/pc_terminal.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/pc_terminal.glb. Flat colours.
#
# The sprite (16 x 32 px): a tall white cabinet (#ffffff, shaded #cdcdc5) in a dark outline:
# a hood over a green screen (#9cc54a, a darker frame), a sloping keyboard of grey keys
# under it, a panel with vents and a grey plinth. Here a floor-standing terminal 0.85 wide,
# 0.6 deep and 1.75 tall.
#
# Origin: the middle of the base at floor level, its back to the wall.
import math
import os
import sys

from mathutils import Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()
M = {
    k: kit.material(k, base=c, rough=r)
    for k, (c, r) in {
        "case": ("#f4f4f0", 0.35),
        "shade": ("#cdcdc5", 0.4),
        "slate": ("#52526a", 0.5),
        "screen": ("#9cc54a", 0.15),
        "bezel": ("#62627b", 0.4),
        "key": ("#9a9aa8", 0.5),
        "vent": ("#7a7a88", 0.5),
    }.items()
}
W, D, H = 0.85, 0.6, 1.75
B = kit.box_minmax
parts = [
    B("plinth", (-W / 2 + 0.03, -D / 2 + 0.03, 0), (W / 2 - 0.03, D / 2, 0.1), M["slate"]),
    B("body", (-W / 2, -D / 2 + 0.12, 0.1), (W / 2, D / 2, H), M["case"], bevel=0.04, segments=2),
    B("lower", (-W / 2, -D / 2, 0.1), (W / 2, D / 2, 0.85), M["case"], bevel=0.04, segments=2),
]
# vents on the lower panel
for i in range(4):
    z = 0.3 + i * 0.1
    parts.append(B(f"vent{i}", (-0.25, -D / 2 - 0.01, z), (0.25, -D / 2 + 0.01, z + 0.035), M["vent"]))
# the sloping keyboard on top of the lower part
kb = B("keyboard", (-W / 2 + 0.06, -0.12, -0.03), (W / 2 - 0.06, 0.12, 0.03), M["shade"])
kb.data.transform(Matrix.Rotation(math.radians(20), 4, "X"))
kb.location = (0, -D / 2 + 0.12, 0.9)
kit.apply_transforms(kb)
parts.append(kb)
for i in range(3):
    for j in range(5):
        k = B(f"key{i}{j}", (-0.04, -0.03, 0), (0.04, 0.03, 0.02), M["key"])
        k.data.transform(Matrix.Translation(Vector((-0.28 + j * 0.14, -0.07 + i * 0.07, 0.03))))
        k.data.transform(Matrix.Rotation(math.radians(20), 4, "X"))
        k.location = (0, -D / 2 + 0.12, 0.9)
        kit.apply_transforms(k)
        parts.append(k)
# the screen under a hood
parts.append(B("bezel", (-W / 2 + 0.07, -D / 2 + 0.1, 1.05), (W / 2 - 0.07, -D / 2 + 0.13, 1.55), M["bezel"]))
parts.append(B("screen", (-W / 2 + 0.12, -D / 2 + 0.09, 1.1), (W / 2 - 0.12, -D / 2 + 0.11, 1.5), M["screen"]))
parts.append(B("hood", (-W / 2, -D / 2 + 0.02, 1.58), (W / 2, D / 2, H), M["case"], bevel=0.03, segments=2))
ob = kit.join(parts, "pc_terminal")
sunlit.export([ob], "pc_terminal", OUT, BLEND)
