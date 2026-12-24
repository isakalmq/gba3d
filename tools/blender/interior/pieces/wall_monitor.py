# The flat monitor on the Pokémon Center's back wall (LAYOUT_POKEMON_CENTER_1F, over
# column 7), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/wall_monitor.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/wall_monitor.glb. Flat colours.
#
# The sprite (22 x 14 px): a dark slate frame with rounded corners (#52526a, a lighter rim
# #94949c) round a lavender-grey screen (#9494b4, a white glint top left). Here a slim wall
# screen 1.15 x 0.72 hung at 1.95 (its middle).
#
# Origin: on the wall's surface at floor level (a wall piece).
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()
frame = kit.material("frame", base="#52526a", rough=0.4)
rim = kit.material("rim", base="#94949c", rough=0.4)
screen = kit.material("screen", base="#9494b4", rough=0.1)
W, H, Z = 1.15, 0.72, 1.95
f = kit.extrude("frame", kit.rounded_rect(W, H, 0.1, segments=4), 0.06, plane="XZ", loc=(0, -0.03, Z), mat=frame)
kit.add_bevel(f, 0.015, segments=2)
r = kit.extrude(
    "rim", kit.rounded_rect(W - 0.08, H - 0.08, 0.07, segments=4), 0.01, plane="XZ", loc=(0, -0.065, Z), mat=rim
)
s = kit.extrude(
    "screen", kit.rounded_rect(W - 0.14, H - 0.14, 0.05, segments=4), 0.01, plane="XZ", loc=(0, -0.072, Z), mat=screen
)
ob = kit.join([f, r, s], "wall_monitor")
sunlit.export([ob], "wall_monitor", OUT, BLEND)
