# The notes pinned to the back wall over Professor Birch's desks
# (LittlerootTown_ProfessorBirchsLab, columns 7-8), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/wall_notes.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/wall_notes.glb. Tested with Blender 4.5 LTS.
#
# The sprite: two pairs of white sheets high on the wall, each a wider sheet with three
# short rows of grey-green (#adcec6) marks and a narrower slip beside it, each held by a grey
# strip of tape. Here:
# four sheets of paper pinned to the wall, a little askew, with rows of pale writing
# (raised strips) and a strip of tape over the top of each. Plain colours, no textures.
#
# Units are tiles. Origin: on the wall surface, at the middle of the group, at floor level
# (the notes hang between 1.3 and 1.8). 1.8 wide.
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

PAL = kit.Palette(
    "wall_notes", {"paper": "#fafaf6", "ink": "#8fb8ae", "tape": "#c4c4b4", "tape_end": "#9a9aa0"}, rough=0.85
)
paper_m, ink_m, tape_m, tape_end_m = (PAL[k] for k in ("paper", "ink", "tape", "tape_end"))

parts = []


def sheet(i, cx, cz, w, h, rows, tilt):
    p = [kit.box_minmax(f"sheet{i}", (-w / 2, -0.004, -h / 2), (w / 2, 0.0, h / 2), paper_m)]
    # rows of writing: short dashes, as the sprite's dotted marks
    for r in range(rows):
        z = h / 2 - 0.09 - r * 0.065
        x = -w / 2 + 0.04
        k = 0
        while x + 0.03 < w / 2 - 0.03:
            dw = 0.03 + 0.02 * ((i + r + k) % 3)
            dw = min(dw, w / 2 - 0.03 - x)
            p.append(kit.box_minmax(f"ink{i}{r}{k}", (x, -0.0055, z - 0.011), (x + dw, -0.0035, z + 0.011), ink_m))
            x += dw + 0.018
            k += 1
    # a strip of tape over the top edge, its ends darker (the sprite's grey bar)
    tw = min(0.2, w * 0.6)
    p.append(
        kit.box_minmax(
            f"tape{i}", (-tw / 2 + 0.025, -0.007, h / 2 - 0.05), (tw / 2 - 0.025, -0.004, h / 2 + 0.02), tape_m
        )
    )
    for sx in (-1, 1):
        a, b = sorted((sx * tw / 2, sx * (tw / 2 - 0.025)))
        p.append(kit.box_minmax(f"tape_end{i}{sx}", (a, -0.007, h / 2 - 0.05), (b, -0.004, h / 2 + 0.02), tape_end_m))
    for o in p:
        o.rotation_euler.y = math.radians(tilt)
        kit.apply_transforms(o)
        o.location = (cx, 0, cz)
        kit.apply_transforms(o)
    return p


Z = 1.55
parts += sheet(0, -0.62, Z, 0.4, 0.44, 4, -2)
parts += sheet(1, -0.21, Z + 0.06, 0.22, 0.32, 2, 2)
parts += sheet(2, 0.38, Z, 0.4, 0.44, 4, 1.5)
parts += sheet(3, 0.79, Z + 0.06, 0.22, 0.32, 2, -3)

notes = kit.join(parts, "wall_notes")
kit.export([notes], "wall_notes", OUT, BLEND)
