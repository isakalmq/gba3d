# The Poké Mart's shelves (LAYOUT_MART, the same in every town), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/mart_shelf.py -- --variant mart_shelf_gondola
#
#   mart_shelf_wall     the low units against the back wall (columns 6-7 and 8-9, row 1)
#   mart_shelf_gondola  the free-standing units (columns 6, 7 and 10, rows 4-6), goods on
#                       their south end and both sides
#
# writes godot/assets/interior/<variant>.glb. Flat colours.
#
# Read off the sprite: lavender-grey steel (#acacbd, shaded #8b8b9c) in a dark outline
# (#52526a), a white top, a pale blue back to each tier (#8bcde6) and the goods in rows:
# yellow and red boxes, white packs with a red band (potions), purple bottles, light blue
# tins. Here the goods are small boxes and bottles in those colours, a few to a tier,
# seeded so the shelves differ a little but always rebuild the same.
#
# Origin: the middle of the base at floor level, the front (goods) towards -Y.
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

NAME, V = kit.variant(
    {
        "mart_shelf_wall": dict(size=(1.9, 0.62, 1.35), tiers=2, sides=False, seed=1),
        "mart_shelf_gondola": dict(size=(0.92, 1.6, 1.7), tiers=3, sides=True, seed=2),
    }
)
OUT, BLEND = kit.cli()
kit.reset()
M = {
    k: kit.material(k, base=c, rough=r, metal=m)
    for k, (c, r, m) in {
        "steel": ("#acacbd", 0.4, 0.2),
        "dark": ("#52526a", 0.5, 0.0),
        "top": ("#f6f6fa", 0.35, 0.0),
        "back": ("#8bcde6", 0.5, 0.0),
        "yellow": ("#f0d020", 0.5, 0.0),
        "red": ("#e04838", 0.5, 0.0),
        "white": ("#f4f4f4", 0.4, 0.0),
        "purple": ("#8c6ae0", 0.3, 0.0),
        "blue": ("#9ad8f0", 0.3, 0.0),
    }.items()
}
GOODS = ["yellow", "red", "white", "purple", "blue"]
W, D, H = V["size"]
B = kit.box_minmax
rng = random.Random(V["seed"])
parts = [
    B("plinth", (-W / 2 + 0.03, -D / 2 + 0.03, 0), (W / 2 - 0.03, D / 2 - 0.03, 0.12), M["dark"]),
    B("top", (-W / 2, -D / 2, H - 0.06), (W / 2, D / 2, H), M["top"], bevel=0.015, segments=2),
]
# the posts at the corners and the core between the faces
for sx in (-1, 1):
    for sy in (-1, 1):
        parts.append(
            B(
                f"post{sx}{sy}",
                (sx * W / 2 - (0.05 if sx > 0 else 0), sy * D / 2 - (0.05 if sy > 0 else 0), 0.0),
                (sx * W / 2 + (0 if sx > 0 else 0.05), sy * D / 2 + (0 if sy > 0 else 0.05), H - 0.06),
                M["steel"],
            )
        )
inset = 0.28 if V["sides"] else 0.4
parts.append(
    B(
        "core",
        (-W / 2 + (inset if V["sides"] else 0.05), -D / 2 + 0.3, 0.12),
        (W / 2 - (inset if V["sides"] else 0.05), D / 2 - 0.05, H - 0.06),
        M["back"],
    )
)
if not V["sides"]:
    parts.append(B("sides", (-W / 2, -D / 2 + 0.3, 0.12), (W / 2, D / 2, H - 0.06), M["steel"]))
    parts[-1], parts[-2] = parts[-2], parts[-1]


def tier_faces():
    """(name, x range, y range, outward direction) of each face that carries goods."""
    faces = [("front", (-W / 2 + 0.06, W / 2 - 0.06), (-D / 2 + 0.02, -D / 2 + 0.3), "y")]
    if V["sides"]:
        faces += [
            ("west", (-W / 2 + 0.02, -W / 2 + inset), (-D / 2 + 0.36, D / 2 - 0.06), "x"),
            ("east", (W / 2 - inset, W / 2 - 0.02), (-D / 2 + 0.36, D / 2 - 0.06), "x"),
        ]
    return faces


tier_h = (H - 0.18) / V["tiers"]
for t in range(V["tiers"]):
    z = 0.12 + t * tier_h
    for name, (x0, x1), (y0, y1), axis in tier_faces():
        parts.append(B(f"board_{name}{t}", (x0, y0, z), (x1, y1, z + 0.04), M["steel"]))
        # the goods: a row along the face
        length = (x1 - x0) if axis == "y" else (y1 - y0)
        n = max(2, int(length / 0.2))
        for i in range(n):
            a = (i + 0.5) / n
            kind = (
                GOODS[(t * 2 + i // 2 + (name != "front")) % len(GOODS)] if rng.random() > 0.15 else rng.choice(GOODS)
            )
            w = length / n * 0.78
            h = tier_h * rng.uniform(0.45, 0.68)
            if axis == "y":
                cx, cy = x0 + (x1 - x0) * a, (y0 + y1) / 2
                lo, hi = (cx - w / 2, cy - 0.1, z + 0.04), (cx + w / 2, cy + 0.1, z + 0.04 + h)
            else:
                cx, cy = (x0 + x1) / 2, y0 + (y1 - y0) * a
                lo, hi = (cx - 0.1, cy - w / 2, z + 0.04), (cx + 0.1, cy + w / 2, z + 0.04 + h)
            if kind in ("purple", "blue"):
                parts.append(
                    kit.cylinder(
                        f"bottle_{name}{t}{i}", min(w, 0.2) / 2, h, (cx, cy, z + 0.04 + h / 2), M[kind], segments=10
                    )
                )
            else:
                g = B(f"box_{name}{t}{i}", lo, hi, M[kind])
                parts.append(g)
                if kind == "white":  # the potion packs' red band
                    parts.append(
                        B(
                            f"band_{name}{t}{i}",
                            (lo[0] - 0.005, lo[1] - 0.005, lo[2] + h * 0.45),
                            (hi[0] + 0.005, hi[1] + 0.005, lo[2] + h * 0.6),
                            M["red"],
                        )
                    )
ob = kit.join(parts, NAME)
sunlit.export([ob], NAME, OUT, BLEND)
