# The white pillars behind the Pokémon Center's first-floor desks (LAYOUT_POKEMON_CENTER_2F
# columns 3, 8 and 12, rows 1-2), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/white_pillar.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/white_pillar.glb. Flat colours.
#
# The sprite (14 x 30 px): a white column (#ffffff, shaded #d5d5cd) with rounded edges in a
# slate outline, and an orange collar near its foot (#f6a060, a darker line under it).
# Here a rounded square column 0.8 across, as tall as the wall, with an orange collar.
#
# Origin: the middle of the base at floor level.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()
white = kit.material("white", base="#f6f6f2", rough=0.3)
orange = kit.material("orange", base="#f6a060", rough=0.4)
dark = kit.material("dark", base="#c86a38", rough=0.5)
S, H = 0.8, 2.5
col = kit.extrude("column", kit.rounded_rect(S, S, 0.22, segments=5), H, plane="XY", mat=white)
kit.smooth(col, angle=50)
collar = kit.extrude(
    "collar", kit.rounded_rect(S + 0.06, S + 0.06, 0.25, segments=5), 0.22, plane="XY", loc=(0, 0, 0.95), mat=orange
)
kit.smooth(collar, angle=50)
line = kit.extrude(
    "line", kit.rounded_rect(S + 0.04, S + 0.04, 0.24, segments=5), 0.05, plane="XY", loc=(0, 0, 0.9), mat=dark
)
ob = kit.join([col, collar, line], "white_pillar")
sunlit.export([ob], "white_pillar", OUT, BLEND)
