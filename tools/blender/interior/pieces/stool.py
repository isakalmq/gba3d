# The round-cornered pouf stools in the Pokémon Center (LAYOUT_POKEMON_CENTER_1F: pink and
# yellow, by the shelf and round the glass table), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/stool.py -- --variant stool_yellow
#
# writes godot/assets/interior/<variant>.glb (stool_pink by default). Flat colours.
#
# The sprite (13 x 12 px): a soft square cushion with rounded corners, the top lighter
# (pink #ffac7b / yellow #ffde41) than the sides (#d57362 / #c5a418), a small button in the
# middle and a dark outline. Here an upholstered pouf 0.8 across and 0.48 tall on a dark
# plinth, its top domed a little, with a button.
#
# Origin: the middle of the base at floor level.
import os
import sys


sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

NAME, V = kit.variant(
    {
        "stool_pink": dict(top="#ffac7b", side="#e07c66", button="#c55a48"),
        "stool_yellow": dict(top="#ffde41", side="#d8b020", button="#b08a10"),
    }
)
OUT, BLEND = kit.cli()
kit.reset()

top = kit.material("cushion", base=V["top"], rough=0.8)
side = kit.material("cushion_side", base=V["side"], rough=0.8)
button = kit.material("button", base=V["button"], rough=0.5)
plinth = kit.material("plinth", base="#52526a", rough=0.6)

S, H = 0.8, 0.48
body = kit.extrude("pouf", kit.rounded_rect(S, S, 0.16, segments=5), H - 0.06, plane="XY", loc=(0, 0, 0.06), mat=side)
kit.add_bevel(body, 0.09, segments=4)
kit.set_material(body, top, kit.faces_where(body, lambda c, n: n.z > 0.6))
kit.smooth(body, angle=50)
base = kit.extrude("plinth", kit.rounded_rect(S - 0.12, S - 0.12, 0.12, segments=4), 0.07, plane="XY", mat=plinth)
btn = kit.cylinder("button", 0.045, 0.03, (0, 0, H + 0.005), button, segments=12)
ob = kit.join([body, base, btn], NAME)
sunlit.export([ob], NAME, OUT, BLEND)
