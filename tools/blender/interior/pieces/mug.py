# A mug of coffee on the side desks in Professor Birch's lab
# (LittlerootTown_ProfessorBirchsLab, columns 1 and 11, row 11), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/mug.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/mug.glb. Tested with Blender 4.5 LTS.
#
# The sprite: a white mug outlined in slate with its handle to the right, on the desk's
# gingham. Here: a white glazed mug with a rolled lip, a loop handle and coffee inside.
#
# Units are tiles. Origin: middle of the foot (it stands on the desk top, z = 0.75).
# 0.17 high; the handle points +X.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

R, H = 0.075, 0.17
white_m = kit.material("mug", "#f8f8f4", rough=0.18)
coffee_m = kit.material("coffee", "#4a2e1e", rough=0.1)

body = kit.lathe(
    "mug",
    [
        (0, 0.004),
        (R * 0.85, 0),
        (R, 0.012),
        (R, H - 0.006),
        (R - 0.003, H),
        (R - 0.009, H),
        (R - 0.01, H - 0.01),
        (R - 0.01, 0.02),
        (0, 0.02),
    ],
    (0, 0, 0),
    white_m,
    segments=32,
)
kit.smooth(body, 50)
coffee = kit.cylinder("coffee", R - 0.01, 0.004, (0, 0, H - 0.03), coffee_m, segments=32)
handle = kit.tube(
    "handle", kit.arc((R + 0.005, 0, H * 0.5), 0.042, -75, 75, 10, plane="XZ"), 0.01, white_m, segments=10
)
kit.smooth(handle, 60)
mug = kit.join([body, coffee, handle], "mug")
sunlit.export([mug], "mug", OUT, BLEND)
