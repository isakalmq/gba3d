# The Pokémon Center's healing machine, behind the counter (LAYOUT_POKEMON_CENTER_1F,
# columns 5-6, rows 1-2, the same in every town), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/healing_machine.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/healing_machine.glb. Flat colours, no textures.
#
# Read off the sprite (32 x 30 px): an arch of white casing (#ffffff, shaded #c5c5bd) in a
# dark slate outline (#52526a): two rounded pillars with an orange stripe (#f6b473) down
# their inner edge, a crown across the top with two round yellow-green lamps (#c5c56a), a
# dark recess in the middle (where the nurse sets the Poké Balls) and a white base in front
# with an orange cross. Here the recess holds a tray of six ball cups.
#
# Origin: the middle of the footprint at floor level; 1.7 wide, 0.7 deep, 1.75 tall, its
# back to the wall.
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
        "casing": ("#f4f4f0", 0.3),
        "shade": ("#c5c5bd", 0.4),
        "slate": ("#52526a", 0.5),
        "recess": ("#3c3c50", 0.6),
        "orange": ("#f6a060", 0.4),
        "lamp": ("#d8d878", 0.2),
        "cross": ("#e8702a", 0.4),
        "cup": ("#6a6a80", 0.4),
    }.items()
}

W, D, H = 1.7, 0.7, 1.75
B = kit.box_minmax
parts = []
PW = 0.36  # pillar width
for sx in (-1, 1):
    x0, x1 = (sx * W / 2, sx * (W / 2 - PW))
    lo, hi = min(x0, x1), max(x0, x1)
    parts.append(B(f"pillar{sx}", (lo, -D / 2, 0), (hi, D / 2, H - 0.1), M["casing"], bevel=0.06, segments=3))
    # the orange stripe down the inner edge, the slate outline at the outer edge
    xi = sx * (W / 2 - PW)
    parts.append(
        B(
            f"stripe{sx}",
            (min(xi, xi + sx * 0.07), -D / 2 - 0.012, 0.5),
            (max(xi, xi + sx * 0.07), -D / 2 + 0.05, H - 0.4),
            M["orange"],
        )
    )
    parts.append(B(f"foot{sx}", (lo - 0.02, -D / 2 - 0.02, 0), (hi + 0.02, D / 2, 0.08), M["slate"]))
# the crown across the top, with two lamps
parts.append(
    B("crown", (-W / 2 + 0.05, -D / 2 + 0.02, H - 0.42), (W / 2 - 0.05, D / 2, H), M["casing"], bevel=0.06, segments=3)
)
parts.append(
    B("crown_band", (-W / 2 + 0.2, -D / 2 + 0.005, H - 0.42), (W / 2 - 0.2, -D / 2 + 0.04, H - 0.36), M["slate"])
)
for sx in (-1, 1):
    parts.append(
        kit.cylinder(f"lamp{sx}", 0.12, 0.05, (sx * 0.3, -D / 2 + 0.0, H - 0.2), M["lamp"], segments=20, axis="Y")
    )
    parts.append(
        kit.cylinder(
            f"lamp_rim{sx}", 0.15, 0.03, (sx * 0.3, -D / 2 + 0.025, H - 0.2), M["slate"], segments=20, axis="Y"
        )
    )
# the recess between the pillars and the tray of ball cups in it
parts.append(B("back", (-W / 2 + PW, D / 2 - 0.12, 0.3), (W / 2 - PW, D / 2, H - 0.42), M["recess"]))
parts.append(
    B("tray", (-W / 2 + PW, -D / 2 + 0.05, 0.3), (W / 2 - PW, D / 2 - 0.12, 0.42), M["shade"], bevel=0.02, segments=2)
)
for i in range(6):
    cx = -0.36 + (i % 3) * 0.36
    cy = -0.1 + (i // 3) * 0.24
    parts.append(kit.cylinder(f"cup{i}", 0.09, 0.03, (cx, cy, 0.43), M["cup"], segments=14))
# the base in front, white with an orange cross
parts.append(
    B(
        "base",
        (-W / 2 + PW - 0.02, -D / 2 - 0.05, 0),
        (W / 2 - PW + 0.02, D / 2 - 0.12, 0.3),
        M["casing"],
        bevel=0.03,
        segments=2,
    )
)
parts.append(B("cross_h", (-0.16, -D / 2 - 0.065, 0.12), (0.16, -D / 2 - 0.04, 0.19), M["cross"]))
parts.append(B("cross_v", (-0.035, -D / 2 - 0.065, 0.04), (0.035, -D / 2 - 0.04, 0.27), M["cross"]))

ob = kit.join(parts, "healing_machine")
sunlit.export([ob], "healing_machine", OUT, BLEND)
