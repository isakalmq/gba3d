# The stairs up in the sunlit rooms: a plain oak door frame in the back wall and oak steps
# climbing into the dark behind it. Built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/stairs_oak.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/stairs_oak.glb. The stairwell is a closed box, so the baked light
# reaches only the first steps by itself. Units are tiles. Origin: on the wall's room side, at
# floor level, in the middle of the 1.2 x 1.85 hole that sunlit_shell.py leaves.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

HW, OH = 0.6, 1.85  # half the hole's width, its height
CASE, PROUD = 0.13, 0.075  # the frame's width and how far it stands out of the wall
DEPTH = 0.2  # of the frame's lining
RISE, RUN, STEPS = 0.2, 0.25, 8
END = 2.3

frame_m = sunlit.wood("stairs_frame", sunlit.OAK_PALE)
step_m = sunlit.wood("stairs_step", "#c39468")
side_m = kit.material("stairs_side", "#8f6f58", rough=0.9)
dark_m = kit.material("stairs_dark", "#000000", rough=1.0)
parts = []


def oak(name, lo, hi, mat=frame_m, bevel=0.016):
    ob = kit.box_minmax(name, lo, hi, mat, bevel=bevel, segments=3)
    kit.uv_grain(ob)
    parts.append(ob)


for sx in (-1, 1):
    a, b = sorted((sx * (HW - 0.03), sx * (HW + CASE - 0.03)))
    oak(f"post{sx}", (a, -PROUD, 0), (b, DEPTH, OH + 0.001))
oak("head", (-HW - CASE + 0.03, -PROUD - 0.006, OH - 0.03), (HW + CASE - 0.03, DEPTH, OH + CASE - 0.03))
for k in range(STEPS):
    y = 0.12 + RUN * k
    oak(f"tread{k}", (-HW, y - 0.03, RISE * (k + 1) - 0.045), (HW, y + RUN + 0.02, RISE * (k + 1)), step_m, 0.014)
    oak(f"riser{k}", (-HW, y, RISE * k), (HW, y + 0.03, RISE * (k + 1) - 0.04), step_m, 0)
# the well round them, seen from inside only; black outside, where the camera looks over the wall
for name, lo, hi in (
    ("west", (-HW - 0.05, DEPTH - 0.05, 0), (-HW, END, OH)),
    ("east", (HW, DEPTH - 0.05, 0), (HW + 0.05, END, OH)),
    ("north", (-HW, END, 0), (HW, END + 0.05, OH)),
    ("ceiling", (-HW - 0.05, DEPTH - 0.05, OH), (HW + 0.05, END + 0.05, OH + 0.05)),
):
    wall = kit.box_minmax(name, lo, hi, dark_m)
    kit.apply_transforms(wall)
    kit.set_material(
        wall,
        side_m,
        kit.faces_where(wall, lambda c, n: abs(n.x) > 0.5 and c.x * n.x < 0 and c.z < OH and abs(c.x) > 0.5),
    )
    parts.append(wall)

sunlit.export([kit.join(parts, "stairs_oak")], "stairs_oak", OUT, BLEND)
