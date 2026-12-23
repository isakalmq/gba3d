# The TV of the sunlit rooms: a silver-grey CRT with soft corners on a matching stand. Built from
# code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/tv_silver.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/tv_silver.glb. Units are tiles. Origin: middle of the footprint at
# floor level, the front towards -Y. 0.96 wide, 0.8 deep, 1.36 high.
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

F = -0.4
STAND = 0.5

body_m = kit.material("tv_body", "#adb1cb", rough=0.4)
stand_m = kit.material("tv_stand", "#b3b7cd", rough=0.45)
trim = kit.Palette("tv_trim", {"dark": "#3f4250", "bezel": "#6d7084", "key": "#d5d6de", "slot": "#8b8da0"}, rough=0.5)


def screen():
    """The dark glass: slate blue, a little lighter towards the top left."""
    v, u = np.mgrid[0:64, 0:64] / 63
    k = np.clip(0.55 * v + 0.45 * (1 - u), 0, 1)[..., None] ** 1.5
    img = np.array(kit.rgb("#2a3242")) * (1 - k) + np.array(kit.rgb("#56657d")) * k
    return sunlit.save_image(img, "tv_screen")


glass_m = kit.material("tv_glass", tex=screen(), rough=0.12)
parts = []


def box(name, lo, hi, mat, bevel=0.0, segments=3):
    parts.append(kit.box_minmax(name, lo, hi, mat, bevel=bevel, segments=segments))
    return parts[-1]


# -- the stand: a slab on two blocks with a dark slot between them, and a foot --------------------
box("shelf", (-0.48, F, STAND - 0.13), (0.48, 0.4, STAND), stand_m, 0.028, 4)
for sx in (-1, 1):
    a, b = sorted((sx * 0.43, sx * 0.075))
    box(f"block{sx}", (a, F + 0.05, 0.03), (b, 0.34, STAND - 0.12), stand_m, 0.022)
    box(f"foot{sx}", (a + 0.03, F + 0.09, 0), (b - 0.03, 0.3, 0.04), trim["dark"])
box("slot", (-0.08, F + 0.1, 0.0), (0.08, 0.3, STAND - 0.1), trim["dark"])

# -- the set: a deep cabinet with a round-cornered front, the tube's housing behind it -------------
Z0, Z1 = STAND + 0.01, STAND + 0.84
box("front", (-0.45, F + 0.03, Z0), (0.45, F + 0.42, Z1), body_m, 0.06, 5)
box("tube", (-0.34, F + 0.3, Z0 + 0.08), (0.34, 0.38, Z1 - 0.04), body_m, 0.07, 4)
for k in range(9):  # the vents over the tube
    x = -0.24 + 0.06 * k
    box("vent", (x - 0.014, F + 0.5, Z1 - 0.045), (x + 0.014, F + 0.7, Z1 - 0.035), trim["slot"])
S0, S1 = Z0 + 0.2, Z1 - 0.09
box("bezel", (-0.37, F + 0.012, S0 - 0.03), (0.37, F + 0.05, S1 + 0.03), trim["bezel"], 0.02, 3)
glass = box("glass", (-0.335, F + 0.0, S0), (0.335, F + 0.04, S1), glass_m, 0.03, 5)
kit.apply_transforms(glass)
kit.uv_fit(glass, "-Y")
box("controls", (0.08, F + 0.02, Z0 + 0.06), (0.36, F + 0.04, Z0 + 0.125), trim["bezel"], 0.008, 2)
for x in (0.16, 0.22, 0.28):
    parts.append(kit.cylinder("key", 0.017, 0.03, (x, F + 0.02, Z0 + 0.092), trim["key"], segments=14, axis="Y"))

sunlit.export([kit.join(parts, "tv_silver")], "tv_silver", OUT, BLEND)
