# The Poké Mart's glass-doored drinks fridge along the back wall (LAYOUT_MART, columns 3-5,
# rows 0-1, the same in every town), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/drinks_fridge.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/drinks_fridge.glb. Flat colours.
#
# Read off the sprite (48 x 28 px): three glass doors (#8bcde6 with white diagonal glints)
# in a navy frame (#52526a), green shelves of drinks behind them (#83bda4 / #9cd57b). Here a
# built-in cooler 2.95 wide, 0.55 deep and 2.15 tall with three doors, four shelves of
# bottles in greens showing through.
#
# Origin: the middle of the base at floor level, its back to the wall.
import os
import sys

from mathutils import Matrix

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()
M = {
    k: kit.material(k, base=c, rough=r)
    for k, (c, r) in {
        "frame": ("#52526a", 0.45),
        "glass": ("#a8daf0", 0.04),
        "glint": ("#ffffff", 0.1),
        "inside": ("#d8f0f0", 0.4),
        "drink_a": ("#83bda4", 0.3),
        "drink_b": ("#9cd57b", 0.3),
        "shelf": ("#c8c8d4", 0.4),
    }.items()
}
W, D, H = 2.95, 0.55, 2.15
B = kit.box_minmax
parts = [
    B("body", (-W / 2, -D / 2 + 0.1, 0), (W / 2, D / 2, H), M["frame"]),
    B("inside", (-W / 2 + 0.08, -D / 2 + 0.06, 0.12), (W / 2 - 0.08, -D / 2 + 0.12, H - 0.1), M["glass"]),
]
# shelves of bottles, seen through the glass
for s in range(4):
    z = 0.18 + s * 0.48
    parts.append(B(f"shelf{s}", (-W / 2 + 0.08, -D / 2 + 0.04, z), (W / 2 - 0.08, -D / 2 + 0.12, z + 0.03), M["shelf"]))
    n = 12
    for i in range(n):
        x = -W / 2 + 0.2 + (W - 0.4) * i / (n - 1)
        parts.append(
            kit.cylinder(
                f"drink{s}_{i}",
                0.06,
                0.3,
                (x, -D / 2 + 0.07, z + 0.18),
                M["drink_a" if (i + s) % 3 else "drink_b"],
                segments=8,
            )
        )
# the doors: open glass (the Compatibility renderer gets no transparency): the cabinet's
# back is the glass's pale blue, the bottles stand in front of it; mullions and glints
for k in range(4):
    x = -W / 2 + 0.03 + (W - 0.06) * k / 3
    parts.append(B(f"mullion{k}", (x - 0.04, -D / 2 - 0.02, 0.0), (x + 0.04, -D / 2 + 0.1, H), M["frame"]))
parts.append(B("rail_lo", (-W / 2, -D / 2 - 0.02, 0.0), (W / 2, -D / 2 + 0.1, 0.13), M["frame"]))
parts.append(B("rail_hi", (-W / 2, -D / 2 - 0.02, H - 0.11), (W / 2, -D / 2 + 0.1, H), M["frame"]))
for k in range(3):
    cx = -W / 2 + (W) * (k + 0.5) / 3
    for j, (off, w) in enumerate(((-0.15, 0.05), (0.1, 0.03))):
        g = kit.box(f"glint{k}{j}", (w, 0.004, 0.9), mat=M["glint"])
        g.data.transform(Matrix.Rotation(-0.6, 4, "Y"))
        g.location = (cx + off, -D / 2 - 0.004, 1.2)
        kit.apply_transforms(g)
        parts.append(g)
ob = kit.join(parts, "drinks_fridge")
sunlit.export([ob], "drinks_fridge", OUT, BLEND)
