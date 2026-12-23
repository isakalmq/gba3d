# The closed sliding doors in the Pokémon Center's first-floor back wall (LAYOUT_POKEMON_
# CENTER_2F columns 5 and 9: to the Union Room and the Trade Center), set into an opening the
# room shell leaves (house_shell.py's openings, 1.4 x 2.0), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/glass_doorway.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/glass_doorway.glb. Flat colours.
#
# The sprite (14 x 20 px): a slate frame round a pale blue door (#8bb4de, lighter at the top)
# with a white kick strip at its foot. Here a frame lining the opening and two pale blue
# sliding leaves meeting in the middle, set back 0.1 in the wall.
#
# Origin: on the wall's surface at floor level, centred on the opening (a wall piece).
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()
frame = kit.material("frame", base="#52526a", rough=0.45)
door = kit.material("door", base="#8bb4de", rough=0.15)
kick = kit.material("kick", base="#f4f4f4", rough=0.4)
W, H, T = 1.4, 2.0, 0.2
B = kit.box_minmax
parts = [
    B("jamb_l", (-W / 2 - 0.06, -0.03, 0), (-W / 2 + 0.06, T, H + 0.06), frame),
    B("jamb_r", (W / 2 - 0.06, -0.03, 0), (W / 2 + 0.06, T, H + 0.06), frame),
    B("head", (-W / 2 - 0.06, -0.03, H - 0.06), (W / 2 + 0.06, T, H + 0.06), frame),
]
for sx in (-1, 1):
    a, b = (-W / 2 + 0.06, -0.01) if sx < 0 else (0.01, W / 2 - 0.06)
    parts.append(B(f"leaf{sx}", (a, 0.08, 0.18), (b, 0.12, H - 0.06), door))
    parts.append(B(f"kick{sx}", (a, 0.08, 0.0), (b, 0.12, 0.18), kick))
parts.append(B("back", (-W / 2, 0.12, 0), (W / 2, T, H), frame))
ob = kit.join(parts, "glass_doorway")
sunlit.export([ob], "glass_doorway", OUT, BLEND)
