# The link machines at the Pokémon Center's first-floor desks (LAYOUT_POKEMON_CENTER_2F
# columns 8 and 12, rows 3-4: the Union Room's and the Trade Center's), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/link_machine.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/link_machine.glb. Flat colours.
#
# The sprite (14 x 24 px): a pale grey console (#d5d5dd) whose sloping top carries a dark
# panel with a grid of coloured lamps (orange, yellow, red, blue), on a grey stand
# (#8b8b9c) with two feet. Here a pedestal console 0.8 wide, 1.1 tall.
#
# Origin: the middle of the base at floor level, facing -Y.
import math
import os
import sys

from mathutils import Matrix

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()
M = {
    k: kit.material(k, base=c, rough=r)
    for k, (c, r) in {
        "case": ("#d5d5dd", 0.35),
        "stand": ("#8b8b9c", 0.4),
        "panel": ("#3c3c50", 0.3),
        "orange": ("#f6a040", 0.2),
        "yellow": ("#f6e040", 0.2),
        "red": ("#e84838", 0.2),
        "blue": ("#58a0f0", 0.2),
    }.items()
}
B = kit.box_minmax
parts = [
    B("foot_l", (-0.35, -0.3, 0), (-0.15, 0.3, 0.06), M["stand"]),
    B("foot_r", (0.15, -0.3, 0), (0.35, 0.3, 0.06), M["stand"]),
    B("stand", (-0.22, -0.18, 0.06), (0.22, 0.18, 0.6), M["stand"], bevel=0.03, segments=2),
    B("head", (-0.4, -0.35, 0.6), (0.4, 0.35, 0.95), M["case"], bevel=0.04, segments=2),
]
# the sloping panel of lamps on top
tilt = math.radians(-22)
pan = B("panel", (-0.34, -0.28, -0.02), (0.34, 0.28, 0.02), M["panel"])
pan.data.transform(Matrix.Rotation(tilt, 4, "X"))
pan.location = (0, 0, 1.02)
kit.apply_transforms(pan)
parts.append(pan)
cols = ["orange", "yellow", "red", "blue", "orange"]
for i in range(3):
    for j in range(5):
        l = B(f"lamp{i}{j}", (-0.035, -0.03, 0.0), (0.035, 0.03, 0.03), M[cols[(i + j) % 5]])
        l.data.transform(Matrix.Translation((-0.24 + j * 0.12, -0.14 + i * 0.13, 0.02)))
        l.data.transform(Matrix.Rotation(tilt, 4, "X"))
        l.location = (0, 0, 1.02)
        kit.apply_transforms(l)
        parts.append(l)
# a wedge under the panel so the head slopes up to it at the back
parts.append(B("riser", (-0.38, -0.1, 0.95), (0.38, 0.33, 1.1), M["case"], bevel=0.02, segments=2))
ob = kit.join(parts, "link_machine")
sunlit.export([ob], "link_machine", OUT, BLEND)
