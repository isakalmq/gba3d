# The Poké Mart's counter (LAYOUT_MART, the same in every town): an L of glass display
# cases, along row 4 over columns 0-1 and up column 2 to the back wall, with the till at
# its north end, built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/mart_counter.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/mart_counter.glb. Flat colours.
#
# Read off the sprite (48 x 56 px): pale blue glass cases (#8bcde6, white glints) in a
# grey frame (#acacbd) with a dark outline (#52526a), green goods on the shelf inside
# (#83bda4), a white top; a notepad on the short arm, a yellow sticker on the long one, and
# at the back a till: a grey and white box with a green keypad.
#
# Origin: the room's north-west corner of its footprint is not used: the origin is the
# corner of the L, the middle of tile (2, 4) at floor level, so the long arm runs north
# (+Y) to the wall and the short arm west (-X).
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
        "glass": ("#a8daf0", 0.05),
        "frame": ("#acacbd", 0.35),
        "dark": ("#52526a", 0.5),
        "top": ("#f6f6fa", 0.3),
        "goods": ("#83bda4", 0.5),
        "glint": ("#ffffff", 0.1),
        "paper": ("#f4f4f8", 0.6),
        "ink": ("#9a9ab0", 0.6),
        "sticker": ("#f8e020", 0.4),
        "till": ("#d8d8e2", 0.35),
        "keys": ("#6ab090", 0.4),
    }.items()
}
H = 0.95
B = kit.box_minmax
parts = []


def case(name, x0, y0, x1, y1, front):
    """A glass case: dark base, glass sides, a shelf of goods, a white top. `front` is the
    side towards the camera, -Y, or -X for... the glass shows on every outer face."""
    out = [
        B(name + "_base", (x0, y0, 0), (x1, y1, 0.12), M["dark"]),
        B(name + "_glass", (x0 + 0.03, y0 + 0.03, 0.12), (x1 - 0.03, y1 - 0.03, H - 0.06), M["glass"]),
        B(name + "_top", (x0 - 0.02, y0 - 0.02, H - 0.06), (x1 + 0.02, y1 + 0.02, H), M["top"], bevel=0.01, segments=2),
    ]
    for i, (a, b) in enumerate(((x0, y0), (x1, y0), (x0, y1), (x1, y1))):
        out.append(B(f"{name}_post{i}", (a - 0.03, b - 0.03, 0.12), (a + 0.03, b + 0.03, H - 0.06), M["frame"]))
    # a frame rail at mid height and a row of goods showing through the glass on it
    out.append(B(name + "_rail", (x0 + 0.02, y0 + 0.02, 0.5), (x1 - 0.02, y1 - 0.02, 0.53), M["frame"]))
    # glints: two thin white diagonals on the front face
    if front == "y":
        for k, (u, w) in enumerate(((0.25, 0.04), (0.6, 0.025))):
            g = kit.box(f"{name}_glint{k}", (w, 0.004, 0.5), mat=M["glint"])
            g.data.transform(Matrix.Rotation(-0.7, 4, "Y"))
            g.location = (x0 + (x1 - x0) * u, y0 + 0.025, 0.55)
            kit.apply_transforms(g)
            out.append(g)
    return out


# the short arm (columns 0-1, row 4) and the long arm (column 2, rows 1-4); origin at (2.5, -4.5)
parts += case("short", -2.5, -0.42, -0.45, 0.42, "y")
parts += case("long", -0.45, -0.42, 0.42, 2.95, "y")
parts.append(B("goods_short", (-2.4, -0.3, 0.53), (-0.55, 0.3, 0.72), M["goods"]))
parts.append(B("goods_long", (-0.35, -0.3, 0.53), (0.32, 2.8, 0.72), M["goods"]))
# the notepad on the short arm, the sticker on the long one
parts.append(B("pad", (-2.25, -0.25, H), (-1.85, 0.2, H + 0.02), M["paper"]))
for i in range(3):
    parts.append(B(f"line{i}", (-2.18, -0.12 + i * 0.1, H + 0.02), (-1.92, -0.09 + i * 0.1, H + 0.024), M["ink"]))
parts.append(B("sticker", (-0.15, 1.2, H), (0.15, 1.5, H + 0.012), M["sticker"]))
# the till at the north end
parts.append(B("till", (-0.38, 2.15, H), (0.38, 2.85, H + 0.32), M["till"], bevel=0.03, segments=2))
parts.append(B("till_screen", (-0.3, 2.5, H + 0.32), (0.3, 2.8, H + 0.52), M["dark"], bevel=0.02, segments=2))
kp = B("keypad", (-0.32, 2.2, H + 0.32), (0.05, 2.48, H + 0.34), M["keys"])
parts.append(kp)
ob = kit.join(parts, "mart_counter")
sunlit.export([ob], "mart_counter", OUT, BLEND)
