# The white sideboard beside the TV in the sunlit rooms: a thick, glossy, round-edged top on two
# side panels with a plain front set back between them. Built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/sideboard_white.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/sideboard_white.glb. Units are tiles. Origin: middle of the
# footprint at floor level, the back towards +Y. 1.96 wide, 0.9 deep, 0.66 high.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

W, D, H = 1.96, 0.9, 0.66
TOP_T, SIDE = 0.12, 0.15

top_m = kit.material("sideboard_top", sunlit.WHITE, rough=0.2)
body_m = kit.material("sideboard_body", "#e9e2da", rough=0.5)

parts = [
    kit.box_minmax("top", (-W / 2, -D / 2, H - TOP_T), (W / 2, D / 2, H), top_m, bevel=0.03, segments=4),
    kit.box_minmax("front", (-W / 2 + SIDE, -D / 2 + 0.1, 0), (W / 2 - SIDE, D / 2 - 0.05, H - TOP_T), body_m),
]
for sx in (-1, 1):
    a, b = sorted((sx * (W / 2 - 0.04), sx * (W / 2 - SIDE - 0.02)))
    parts.append(
        kit.box_minmax(f"side{sx}", (a, -D / 2 + 0.05, 0), (b, D / 2 - 0.03, H - TOP_T + 0.01), body_m, 0.018, 3)
    )

sunlit.export([kit.join(parts, "sideboard_white")], "sideboard_white", OUT, BLEND)
