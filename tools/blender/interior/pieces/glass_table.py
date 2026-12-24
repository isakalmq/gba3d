# The glass-topped low table in the Pokémon Center (LAYOUT_POKEMON_CENTER_1F, columns
# 11-12, rows 6-7), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/glass_table.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/glass_table.glb. Flat colours.
#
# The sprite (28 x 30 px): a thick sheet of pale green glass (#c5decd, its edge #8bb4ac)
# with rounded corners and two white glints, on short dark feet. Here a 1.75 x 1.6 slab of
# green-tinted glass, 0.08 thick, with rounded corners, on a slim metal frame and four
# feet, 0.5 high. The glass is opaque and glossy (no transparency, for the Compatibility
# renderer); the glints come from the lights.
#
# Origin: the middle of the base at floor level.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()
glass = kit.material("glass", base="#d2e8dc", rough=0.05)
glint = kit.material("glint", base="#ffffff", rough=0.1)
edge = kit.material("glass_edge", base="#8bb4ac", rough=0.05)
metal = kit.material("frame", base="#8c8ca0", rough=0.3, metal=0.6)
feet = kit.material("feet", base="#52526a", rough=0.5)

W, D, H = 1.75, 1.6, 0.5
slab = kit.extrude("glass", kit.rounded_rect(W, D, 0.25, segments=6), 0.08, plane="XY", loc=(0, 0, H - 0.08), mat=edge)
kit.add_bevel(slab, 0.02, segments=2)
kit.set_material(slab, glass, kit.faces_where(slab, lambda c, n: n.z > 0.9))
frame = kit.extrude(
    "frame", kit.rounded_rect(W - 0.3, D - 0.3, 0.15, segments=4), 0.05, plane="XY", loc=(0, 0, H - 0.13), mat=metal
)
parts = [slab, frame]
# the sprite's two white glints, as thin bright strips across a corner of the glass
from mathutils import Matrix  # noqa: E402

for i, (off, w) in enumerate(((0.35, 0.05), (0.5, 0.025))):
    g = kit.box("glint", (0.55, w, 0.004), mat=glint)
    g.data.transform(Matrix.Rotation(0.8, 4, "Z"))
    g.location = (W / 2 - off, -D / 2 + off, H + 0.002)
    kit.apply_transforms(g)
    parts.append(g)
for sx in (-1, 1):
    for sy in (-1, 1):
        parts.append(
            kit.cylinder(
                f"leg{sx}{sy}",
                0.04,
                H - 0.13,
                (sx * (W / 2 - 0.25), sy * (D / 2 - 0.25), (H - 0.13) / 2),
                metal,
                segments=10,
            )
        )
        parts.append(
            kit.cylinder(
                f"foot{sx}{sy}", 0.07, 0.04, (sx * (W / 2 - 0.25), sy * (D / 2 - 0.25), 0.02), feet, segments=12
            )
        )
ob = kit.join(parts, "glass_table")
sunlit.export([ob], "glass_table", OUT, BLEND)
