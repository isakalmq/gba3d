# The bright window of the sunlit rooms: an oak frame round two tall panes, each with a glazing
# bar, white with the light outside and a hint of garden low down. Built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/window_sunlit.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/window_sunlit.glb. The panes are emissive: they are the light, and
# room.py's bake shines from them into the room. Units are tiles. Origin: on the wall's surface
# (it stands out towards -Y), at floor level, under the middle. 1.0 wide, so two side by side
# make one double window.
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

W, H, ZC = 1.0, 0.98, 1.6
F, D = 0.085, 0.07  # the frame's width and how far it stands out
BAR = 0.06


def garden():
    """White light, a little warm at the edges, with soft green low in the left corner."""
    n = 128
    v, u = np.mgrid[0:n, 0:n] / (n - 1)
    img = np.ones((n, n, 3)) * np.array(kit.rgb("#fffdf4"))
    green = np.clip(1.15 - np.hypot((u - 0.2) / 0.75, v / 0.42), 0, 1)[..., None] * 0.65
    img = img * (1 - green) + np.array(kit.rgb("#c9e8a8")) * green
    return sunlit.save_image(img, "window_light")


frame_m = sunlit.wood("window_frame", sunlit.OAK_PALE)
pane_m = kit.material("window_pane", "#000000", rough=0.9, emission_tex=garden(), emission_strength=1.8)

x0, x1, z0, z1 = -W / 2, W / 2, ZC - H / 2, ZC + H / 2
parts = []


def oak(name, lo, hi, bevel=0.014):
    ob = kit.box_minmax(name, lo, hi, frame_m, bevel=bevel, segments=3)
    kit.uv_grain(ob)
    parts.append(ob)


oak("left", (x0, -D, z0), (x0 + F, 0.01, z1))
oak("right", (x1 - F, -D, z0), (x1, 0.01, z1))
oak("top", (x0 + F, -D + 0.006, z1 - F), (x1 - F, 0.01, z1))
oak("bottom", (x0 + F, -D + 0.006, z0), (x1 - F, 0.01, z0 + F))
oak("bar", (-BAR / 2, -D + 0.02, z0 + F), (BAR / 2, 0.01, z1 - F), bevel=0.01)
pane = kit.box_minmax("pane", (x0 + F - 0.01, -0.012, z0 + F - 0.01), (x1 - F + 0.01, 0.0, z1 - F + 0.01), pane_m)
kit.apply_transforms(pane)
kit.uv_fit(pane, "-Y")
parts.append(pane)

sunlit.export([kit.join(parts, "window_sunlit")], "window_sunlit", OUT, BLEND)
