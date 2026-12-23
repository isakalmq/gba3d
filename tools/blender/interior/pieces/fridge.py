# The fridge in the Littleroot houses' kitchens (LittlerootTown_BrendansHouse_1F column 0,
# May's column 10, against the back wall), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/fridge.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/fridge.glb. Tested with Blender 4.5 LTS.
#
# The sprite (16 x 28 px): a white top, a light grey-beige (#b5b5a5) front split into a
# short freezer door over a tall fridge door by a slate line, a slate bar handle near the
# left edge of each door with a white highlight at its top, and a dark plinth. Here: a
# two-door fridge with softly rounded edges in satin greige, a white top, recessed door
# gaps, slate bar handles on stand-offs and a dark kick plate. Plain colours, no textures.
#
# Variant fridge_silver (--variant): the sunlit rooms' (sunlit.py), silver all over, with
# rounder edges and pale handles.
#
# Units are tiles. Origin: middle of the footprint at floor level, the back towards +Y.
# 0.86 wide, 0.66 deep, 1.74 high.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

NAME, V = kit.variant(
    {
        "fridge": dict(body="#c2c2b2", door="#bdbdad", top="#f4f4ee", handle="#52526b", metal=0.4, bevel=0.016),
        "fridge_silver": dict(
            body=sunlit.SILVER, door=sunlit.SILVER, top="#d5d5dc", handle="#dcdde4", metal=0.3, bevel=0.035, sunlit=True
        ),
    }
)
OUT, BLEND = kit.cli()
kit.reset()

W, D, H = 0.86, 0.66, 1.74
KICK = 0.07  # the plinth under the doors
SPLIT = 1.0  # the gap between the freezer (above) and the fridge door
GAP = 0.012
DOOR_T = 0.05  # the doors' thickness, in front of the cabinet

body_m = kit.material("fridge_body", V["body"], rough=0.38)
door_m = kit.material("fridge_door", V["door"], rough=0.32)
top_m = kit.material("fridge_top", V["top"], rough=0.4)
slate_m = kit.material("fridge_slate", V["handle"], rough=0.3, metal=V["metal"])
dark_m = kit.material("fridge_dark", "#2e2e3a", rough=0.7)
light_m = kit.material("fridge_light", "#e8e8f0", rough=0.25, metal=0.6)

front = -D / 2 + DOOR_T  # the cabinet's front face; the doors stand in front of it
parts = []
# the cabinet, its top a white lid with a rounded edge
parts.append(
    kit.box_minmax("cabinet", (-W / 2, front, KICK * 0.5), (W / 2, D / 2, H - 0.04), body_m, bevel=0.02, segments=3)
)
parts.append(
    kit.box_minmax(
        "lid", (-W / 2 - 0.004, -D / 2 - 0.004, H - 0.045), (W / 2 + 0.004, D / 2, H), top_m, bevel=0.018, segments=3
    )
)
# the kick plate, set back
parts.append(
    kit.box_minmax(
        "kick", (-W / 2 + 0.03, -D / 2 + 0.04, 0), (W / 2 - 0.03, D / 2 - 0.02, KICK), dark_m, bevel=0.006, segments=1
    )
)
# the doors: freezer above SPLIT, fridge below, with a dark gap between them (the
# sprite's slate line)
doors = [("freezer", SPLIT + GAP / 2, H - 0.05), ("fridge", KICK + 0.01, SPLIT - GAP / 2)]
for name, z0, z1 in doors:
    parts.append(
        kit.box_minmax(
            name, (-W / 2 + 0.006, -D / 2, z0), (W / 2 - 0.006, front + 0.001, z1), door_m, bevel=V["bevel"], segments=3
        )
    )
parts.append(
    kit.box_minmax(
        "split", (-W / 2 + 0.02, -D / 2 + 0.01, SPLIT - GAP / 2), (W / 2 - 0.02, front, SPLIT + GAP / 2), dark_m
    )
)
# bar handles near the left edge: a slate bar on two stand-offs, the top end caught by the
# light (the sprite's white pixel)
HX = -W / 2 + 0.085
for name, z0, z1 in (("h_freezer", SPLIT + 0.08, SPLIT + 0.36), ("h_fridge", SPLIT - 0.40, SPLIT - 0.08)):
    y = -D / 2 - 0.035
    parts.append(
        kit.box_minmax(name, (HX - 0.017, y - 0.014, z0), (HX + 0.017, y + 0.014, z1), slate_m, bevel=0.008, segments=2)
    )
    for z in (z0 + 0.03, z1 - 0.03):
        parts.append(
            kit.cylinder(name + f"_post{z:.2f}", 0.01, 0.03, (HX, -D / 2 - 0.012, z), slate_m, segments=8, axis="Y")
        )
    parts.append(
        kit.box_minmax(
            name + "_cap",
            (HX - 0.017, y - 0.015, z1 - 0.025),
            (HX + 0.017, y + 0.006, z1 + 0.002),
            light_m,
            bevel=0.006,
            segments=1,
        )
    )

fridge = kit.join(parts, NAME)
(sunlit if V.get("sunlit") else kit).export([fridge], NAME, OUT, BLEND)
