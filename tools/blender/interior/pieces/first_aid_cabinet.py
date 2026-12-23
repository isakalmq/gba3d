# The white cabinet with an orange cross beside the healing machine, behind the Pokémon
# Center's counter (LAYOUT_POKEMON_CENTER_1F, column 8, rows 1-2), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/first_aid_cabinet.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/first_aid_cabinet.glb. Flat colours.
#
# The sprite (14 x 18 px): a white box (#ffffff, shaded #cdcdc5) with an orange cross
# (#f6a060) on its face, standing on a grey unit with a panel of buttons on its left. What
# it is isn't certain; modelled as a medicine cabinet on a grey base with a keypad.
#
# Origin: the middle of the base at floor level, its back to the wall; 0.8 wide, 0.5 deep,
# 1.45 tall, so its top shows over the counter (0.95) as in the sprite.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()
M = {
    k: kit.material(k, base=c, rough=r)
    for k, (c, r) in {
        "white": ("#f6f6f2", 0.3),
        "grey": ("#a4a4b0", 0.45),
        "slate": ("#52526a", 0.5),
        "cross": ("#f08a40", 0.4),
        "key": ("#e8e8ee", 0.4),
    }.items()
}
B = kit.box_minmax
W, D = 0.8, 0.5
parts = [
    B("base", (-W / 2, -D / 2, 0), (W / 2, D / 2, 0.85), M["grey"], bevel=0.03, segments=2),
    B("kick", (-W / 2 + 0.03, -D / 2 - 0.005, 0), (W / 2 - 0.03, D / 2, 0.08), M["slate"]),
    B("box", (-W / 2 + 0.05, -D / 2 + 0.05, 0.85), (W / 2 - 0.02, D / 2, 1.45), M["white"], bevel=0.04, segments=2),
    B("cross_h", (-0.12, -D / 2 + 0.035, 1.11), (0.18, -D / 2 + 0.06, 1.19), M["cross"]),
    B("cross_v", (-0.01, -D / 2 + 0.035, 1.0), (0.07, -D / 2 + 0.06, 1.3), M["cross"]),
]
for i in range(3):
    for j in range(2):
        parts.append(
            B(
                f"key{i}{j}",
                (-0.33 + j * 0.1, -D / 2 - 0.02, 0.5 + i * 0.1),
                (-0.26 + j * 0.1, -D / 2 + 0.01, 0.56 + i * 0.1),
                M["key"],
            )
        )
ob = kit.join(parts, "first_aid_cabinet")
sunlit.export([ob], "first_aid_cabinet", OUT, BLEND)
