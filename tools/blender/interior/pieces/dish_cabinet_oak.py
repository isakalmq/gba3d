# The dish cabinet of the sunlit rooms: an oak hutch, bowls and cups on the shelves behind its
# two doors and a pair of drawers under them. Built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/dish_cabinet_oak.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/dish_cabinet_oak.glb. The doors have no glass (the renderer has no
# cheap one): the china is modelled, against a pale blue back that reads as it. Units are tiles.
# Origin: middle of the footprint at floor level, the back towards +Y. 1.4 wide, 0.56 deep, 1.62
# high, as dish_cabinet.py.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

W, D, H = 1.4, 0.56, 1.62
F = -D / 2
POST = 0.09
DRAWERS, DOORS = (0.17, 0.42), (0.47, 1.46)
SHELF = 0.95
RAIL = 0.075

oak_m = sunlit.wood("cabinet_oak", sunlit.OAK)
dark_m = sunlit.wood("cabinet_dark", sunlit.OAK_DARK)
china = kit.Palette(
    "cabinet_china",
    {
        "back": "#dbe9f5",
        "white": "#ffffff",
        "blue": "#dbe8f8",
        "pink": "#fbe6e2",
        "shelf": "#c6d6e4",
        "grip": "#e8cf9f",
    },
    rough=0.35,
)
parts = []


def oak(name, lo, hi, mat=oak_m, bevel=0.016):
    ob = kit.box_minmax(name, lo, hi, mat, bevel=bevel, segments=3)
    kit.uv_grain(ob)
    parts.append(ob)


# -- the case --------------------------------------------------------------------------------------
for sx in (-1, 1):
    a, b = sorted((sx * W / 2, sx * (W / 2 - POST)))
    oak(f"post{sx}", (a, F, 0), (b, F + POST, H - 0.06))
    a, b = sorted((sx * (W / 2 - 0.012), sx * (W / 2 - 0.05)))
    oak(f"side{sx}", (a, F + 0.04, 0.08), (b, D / 2, H - 0.06), bevel=0)
    a, b = sorted((sx * W / 2, sx * (W / 2 - POST)))
    oak(f"foot{sx}", (a, D / 2 - POST, 0), (b, D / 2, 0.2))
x = W / 2 - POST + 0.005
oak("rail_low", (-x, F + 0.02, 0.1), (x, F + 0.08, DRAWERS[0]), dark_m)
oak("rail_mid", (-x, F + 0.012, DRAWERS[1]), (x, F + 0.08, DOORS[0]))
oak("rail_top", (-x, F + 0.012, DOORS[1]), (x, F + 0.08, H - 0.06), dark_m)
oak("floor", (-x, F + 0.05, DOORS[0] - 0.03), (x, D / 2 - 0.02, DOORS[0]), dark_m, 0)
oak("chest", (-x, F + 0.06, 0.1), (x, D / 2 - 0.02, DRAWERS[1]), dark_m, 0)
# the top: a rounded slab, overhanging
oak("top", (-W / 2 - 0.035, F - 0.035, H - 0.075), (W / 2 + 0.035, D / 2, H), bevel=0.028)

# -- the drawers and doors -----------------------------------------------------------------------------
for i, (a, b) in enumerate(((-x + 0.012, -0.012), (0.012, x - 0.012))):
    z0, z1 = DRAWERS
    oak(f"drawer{i}", (a, F + 0.008, z0 + 0.01), (b, F + 0.06, z1 - 0.01), bevel=0.018)
    c, z = (a + b) / 2, (z0 + z1) / 2
    parts.append(kit.box("pull", (0.15, 0.03, 0.03), (c, F - 0.004, z), china["grip"], bevel=0.012))
    z0, z1 = DOORS
    a, b = a - 0.006, b + 0.006
    oak(f"stile_l{i}", (a, F + 0.004, z0 + 0.006), (a + RAIL, F + 0.05, z1 - 0.006))
    oak(f"stile_r{i}", (b - RAIL, F + 0.004, z0 + 0.006), (b, F + 0.05, z1 - 0.006))
    oak(f"door_low{i}", (a + RAIL - 0.01, F + 0.01, z0 + 0.006), (b - RAIL + 0.01, F + 0.05, z0 + RAIL))
    oak(f"door_top{i}", (a + RAIL - 0.01, F + 0.01, z1 - RAIL), (b - RAIL + 0.01, F + 0.05, z1 - 0.006))
    gx = b - RAIL / 2 if i == 0 else a + RAIL / 2
    parts.append(kit.box("grip", (0.026, 0.03, 0.15), (gx, F - 0.008, (z0 + z1) / 2), china["grip"], bevel=0.011))

# -- the china: seen from above, so it stands near the front of its shelves -------------------------------
parts.append(kit.box_minmax("back", (-x, F + 0.36, DOORS[0]), (x, F + 0.37, DOORS[1]), china["back"]))
parts.append(kit.box_minmax("shelf", (-x, F + 0.06, SHELF - 0.02), (x, F + 0.36, SHELF), china["shelf"]))


def bowl(px, z, r, h, colour):
    prof = [
        (0, z),
        (r * 0.5, z),
        (r * 0.85, z + h * 0.45),
        (r, z + h),
        (r - 0.012, z + h),
        (r * 0.6, z + h * 0.4),
        (0, z + h * 0.3),
    ]
    ob = kit.lathe("bowl", prof, (px, F + 0.2, 0), china[colour], segments=22)
    kit.smooth(ob, 50)
    parts.append(ob)


def cup(px, z, colour):
    prof = [
        (0, z),
        (0.055, z),
        (0.07, z + 0.05),
        (0.075, z + 0.17),
        (0.064, z + 0.17),
        (0.055, z + 0.04),
        (0, z + 0.04),
    ]
    ob = kit.lathe("cup", prof, (px, F + 0.18, 0), china[colour], segments=18)
    kit.smooth(ob, 50)
    parts.append(ob)


for k in range(4):
    bowl(-0.31, DOORS[0] + 0.045 * k, 0.17, 0.09, "white" if k % 2 else "pink")
    bowl(-0.31, SHELF + 0.04 * k, 0.15, 0.08, "blue" if k % 2 else "white")
for px in (0.22, 0.4):
    cup(px, DOORS[0], "pink")
    cup(px, DOORS[0] + 0.15, "white")
    bowl(px, SHELF, 0.09, 0.09, "blue")
    bowl(px, SHELF + 0.07, 0.09, 0.09, "white")

sunlit.export([kit.join(parts, "dish_cabinet_oak")], "dish_cabinet_oak", OUT, BLEND)
