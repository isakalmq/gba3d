# The kitchen counter in the Littleroot houses (LittlerootTown_BrendansHouse_1F columns 1-2,
# May's columns 8-9, against the back wall): a sink on the left, a hotplate on the right,
# wooden cupboards under it. Built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/kitchen_counter.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/kitchen_counter.glb. Tested with Blender 4.5 LTS.
#
# The sprite (32 px wide): a pale worktop (#d6d6b5) with a slate edge; on its left half a
# sunken basin (slate rim, a white lip at the front) with a white-and-slate swan-neck tap
# rising behind it; on the right a round hotplate (slate ring, grey plate with white
# glints); a grey front edge; under it olive wooden cupboards (#ad8c39, lit edges #cec65a):
# two narrow doors under the sink with their knobs at the meeting edges and a wide door
# under the hotplate with a bar pull; a slate plinth. Here: a laminate worktop with a
# stainless basin set into it, a chrome tap, a cast-iron hotplate, and wood-grain doors
# (desk_wood.jpg tinted to the sprite's olive).
#
# Units are tiles. Origin: middle of the footprint at floor level, the back towards +Y.
# 2.0 wide, 0.62 deep, worktop at 0.92.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

W, D = 2.0, 0.62
TOP = 0.92  # worktop surface
SLAB = 0.05  # worktop thickness
PLINTH = 0.08
FRONT = -D / 2  # the worktop's front edge
DOORS_Y = FRONT + 0.035  # the door fronts, set back under the worktop's overhang
SINK = (-0.86, -0.12, -0.2, 0.13, 0.17)  # basin: x0, x1, y0, y1, depth
HOB = (0.5, -0.02)  # hotplate centre

WOOD = "desk_wood.jpg"
wood_m = kit.material("counter_wood", tex=WOOD, tint=kit.matched_tint(WOOD, "#ad8c39"), rough=0.5, bump=1.5)
carcass_m = kit.material("counter_carcass", tex=WOOD, tint=kit.matched_tint(WOOD, "#8a6c2c"), rough=0.6)
top_m = kit.material("counter_top", "#dcdcc4", rough=0.35)
edge_m = kit.material("counter_edge", "#b5b5a5", rough=0.35)
steel_m = kit.material("counter_steel", "#c8ccd4", rough=0.22, metal=0.85)
basin_m = kit.material("counter_basin", "#9a9eaa", rough=0.3, metal=0.8)
chrome_m = kit.material("counter_chrome", "#eef0f4", rough=0.12, metal=1.0)
slate_m = kit.material("counter_slate", "#52526b", rough=0.4)
iron_m = kit.material("counter_iron", "#3c3c48", rough=0.55, metal=0.3)
plate_m = kit.material("counter_plate", "#9c9ca8", rough=0.4, metal=0.5)
brass_m = kit.material("counter_knob", "#cec65a", rough=0.3, metal=0.7)

parts = []


def wood(ob, rep=0.9, mat=None):
    kit.uv_box(ob, scale=rep)
    parts.append(ob)
    return ob


# -- the cupboards ---------------------------------------------------------------------------
parts.append(kit.box_minmax("plinth", (-W / 2 + 0.02, DOORS_Y + 0.05, 0), (W / 2 - 0.02, D / 2, PLINTH), slate_m))
# the carcass stops under the basin; side panels close the ends up to the worktop
BASIN_BOTTOM = TOP - SINK[4] - 0.015
# (no two faces in one plane: Cycles renders overlapping faces dark)
wood(
    kit.box_minmax(
        "carcass", (-W / 2 + 0.02, DOORS_Y + 0.02, PLINTH), (W / 2 - 0.02, D / 2 - 0.02, BASIN_BOTTOM), carcass_m
    )
)
for sxn in (-1, 1):
    x0, x1 = sorted((sxn * W / 2, sxn * (W / 2 - 0.02)))
    wood(kit.box_minmax(f"side{sxn}", (x0, DOORS_Y + 0.02, PLINTH), (x1, D / 2, TOP - SLAB), carcass_m))
wood(kit.box_minmax("back_panel", (-W / 2 + 0.02, D / 2 - 0.02, PLINTH), (W / 2 - 0.02, D / 2, TOP - SLAB), carcass_m))
GAPW = 0.012
doors = [
    (-W / 2 + 0.01, -W / 2 + 0.01 + (W / 2 - 0.02) / 2 - GAPW / 2),
    (-W / 2 + 0.01 + (W / 2 - 0.02) / 2 + GAPW / 2, -GAPW / 2),
    (GAPW / 2, W / 2 - 0.01),
]
z0, z1 = PLINTH + 0.012, TOP - SLAB - 0.012
for i, (a, b) in enumerate(doors):
    wood(kit.box_minmax(f"door{i}", (a, DOORS_Y, z0), (b, DOORS_Y + 0.025, z1), wood_m, bevel=0.008, segments=2))
    # a fielded panel: a shallow raised field inside a border
    wood(
        kit.box_minmax(
            f"field{i}",
            (a + 0.06, DOORS_Y - 0.008, z0 + 0.07),
            (b - 0.06, DOORS_Y + 0.002, z1 - 0.07),
            wood_m,
            bevel=0.006,
            segments=2,
        )
    )
# knobs at the meeting edges of the sink doors, a bar pull at the top of the wide door
for x in (doors[0][1] - 0.05, doors[1][0] + 0.05):
    parts.append(kit.sphere(f"knob{x:.2f}", 0.022, (x, DOORS_Y - 0.022, z1 - 0.09), brass_m, segments=12, rings=6))
parts.append(
    kit.box_minmax(
        "pull", (0.36, DOORS_Y - 0.03, z1 - 0.1), (0.64, DOORS_Y - 0.012, z1 - 0.075), slate_m, bevel=0.006, segments=2
    )
)
for x in (0.38, 0.62):
    parts.append(
        kit.cylinder(f"pull_post{x}", 0.007, 0.02, (x, DOORS_Y - 0.012, z1 - 0.0875), slate_m, segments=8, axis="Y")
    )

# -- the worktop, in pieces round the sink's hole, with a grey front edge -----------------------
sx0, sx1, sy0, sy1, sd = SINK
zt0 = TOP - SLAB
for name, lo, hi in [
    ("top_l", (-W / 2, FRONT, zt0), (sx0, D / 2, TOP)),
    ("top_r", (sx1, FRONT, zt0), (W / 2, D / 2, TOP)),
    ("top_f", (sx0, FRONT, zt0), (sx1, sy0, TOP)),
    ("top_b", (sx0, sy1, zt0), (sx1, D / 2, TOP)),
]:
    parts.append(kit.box_minmax(name, lo, hi, top_m))
parts.append(
    kit.box_minmax(
        "edge",
        (-W / 2 - 0.004, FRONT - 0.012, zt0 - 0.004),
        (W / 2 + 0.004, FRONT + 0.01, TOP + 0.004),
        edge_m,
        bevel=0.01,
        segments=3,
    )
)
# the basin: a stainless rim on the worktop and an open box sunk into it
RIM = 0.025
for name, lo, hi in [
    ("rim_f", (sx0 - RIM, sy0 - RIM, TOP), (sx1 + RIM, sy0, TOP + 0.008)),
    ("rim_b", (sx0 - RIM, sy1, TOP), (sx1 + RIM, sy1 + RIM, TOP + 0.008)),
    ("rim_l", (sx0 - RIM, sy0, TOP), (sx0, sy1, TOP + 0.008)),
    ("rim_r", (sx1, sy0, TOP), (sx1 + RIM, sy1, TOP + 0.008)),
]:
    parts.append(kit.box_minmax(name, lo, hi, steel_m, bevel=0.003, segments=1))
t = 0.01
for name, lo, hi in [
    ("basin_floor", (sx0, sy0, TOP - sd - t), (sx1, sy1, TOP - sd)),
    ("basin_f", (sx0, sy0, TOP - sd), (sx1, sy0 + t, TOP)),
    ("basin_b", (sx0, sy1 - t, TOP - sd), (sx1, sy1, TOP)),
    ("basin_l", (sx0, sy0, TOP - sd), (sx0 + t, sy1, TOP)),
    ("basin_r", (sx1 - t, sy0, TOP - sd), (sx1, sy1, TOP)),
]:
    parts.append(kit.box_minmax(name, lo, hi, basin_m))
parts.append(
    kit.cylinder("drain", 0.03, 0.004, ((sx0 + sx1) / 2, (sy0 + sy1) / 2, TOP - sd + 0.002), iron_m, segments=16)
)

# the swan-neck tap behind the basin, with a lever on top
TX, TY = (sx0 + sx1) / 2, sy1 + 0.075
parts.append(kit.cylinder("tap_base", 0.032, 0.03, (TX, TY, TOP + 0.015), chrome_m, segments=20, bevel=0.006))
neck = [(TX, TY, TOP + 0.02), (TX, TY, TOP + 0.24)] + kit.arc(
    (TX, TY - 0.09, TOP + 0.24), 0.09, 0, 180, 10, plane="YZ"
)[1:]
neck.append((TX, TY - 0.18, TOP + 0.19))
parts.append(kit.tube("tap_neck", neck, 0.016, chrome_m, segments=12))
parts.append(
    kit.box_minmax(
        "tap_lever",
        (TX - 0.012, TY - 0.01, TOP + 0.1),
        (TX + 0.012, TY + 0.09, TOP + 0.115),
        chrome_m,
        bevel=0.005,
        segments=1,
    )
)

# the hotplate: a cast-iron ring with a grey plate in it, concentric grooves on the plate
hx, hy = HOB
parts.append(
    kit.lathe(
        "hob_ring",
        [
            (0, TOP),
            (0.2, TOP),
            (0.205, TOP + 0.012),
            (0.19, TOP + 0.02),
            (0.16, TOP + 0.02),
            (0.155, TOP + 0.012),
            (0, TOP + 0.012),
        ],
        (hx, hy, 0),
        iron_m,
        segments=40,
    )
)
prof = [(0, TOP + 0.024)]
for r in (0.04, 0.075, 0.11, 0.145):
    prof += [(r - 0.006, TOP + 0.024), (r - 0.003, TOP + 0.02), (r, TOP + 0.024)]
prof += [(0.152, TOP + 0.024), (0.155, TOP + 0.012), (0, TOP + 0.012)]
plate = kit.lathe("hob_plate", prof, (hx, hy, 0), plate_m, segments=40)
kit.smooth(plate, 50)
parts.append(plate)
# a control knob on the worktop's front right
parts.append(
    kit.cylinder("hob_knob", 0.03, 0.025, (hx + 0.3, FRONT + 0.08, TOP + 0.0125), iron_m, segments=16, bevel=0.006)
)

counter = kit.join(parts, "kitchen_counter")
sunlit.export([counter], "kitchen_counter", OUT, BLEND)
