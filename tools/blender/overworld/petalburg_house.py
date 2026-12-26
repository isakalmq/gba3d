"""Petalburg houses. Run blender -b --factory-startup -P tools/blender/overworld/petalburg_house.py
Append -- --variant petalburg_house_wide for Wally's 5x4 house. The origin is at
(width / 2, 2.5) from the top left of either footprint, front facing -Y.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

out, blend = kit.cli(kit.OVERWORLD_OUT)
model, width = kit.variant({"petalburg_house": 4, "petalburg_house_wide": 5})
# Keep each bay one tile wide. The extra window moves both gables out half a tile.
extension = (width - 4) / 2
door_x = -0.5 + extension
windows = (0.54,) if width == 4 else (-1.04, 1.04)
kit.reset()
palette = {
    "slate": "#43435e",
    "stone": "#88859a",
    "gold": "#deb361",
    "sun": "#f8d98b",
    "oak": "#ad7145",
    "door": "#cf4452",
    "glass": "#a0c9ee",
    "sky": "#70ade0",
    "clay": "#ad3449",
    "coral": "#cf4357",
    "cap": "#f38a63",
    "brass": "#ffe294",
    "inside": kit.DOOR_INSIDE,
}
mat = {
    n: kit.glass(c) if n in ("glass", "sky") else kit.material(n, base=c, rough=0.25 if n == "brass" else 0.78)
    for n, c in palette.items()
}
parts = []


def box(name, colour, xyz, size, bevel=0.012, segments=2):
    parts.append(kit.box(name, size, xyz, mat[colour], bevel, segments=segments))


# Oldale-style vertical boards, cut to the underside of the gable.
centre, run, eave, rise = -0.2, 1.47, 2.64, 0.79
ridge = eave + rise
pitch = math.atan2(rise, run)
length = math.hypot(run, rise)


def underside(y):
    return ridge - abs(y - centre) * rise / run - 0.11


def end_profile(name, x, width, outline, colour, segments=2):
    ob = kit.extrude(name, outline, width, loc=(x, 0, 0), mat=mat[colour], bevel=0.009, segments=segments)
    ob.rotation_euler.z = math.pi / 2
    parts.append(ob)


box("foundation", "slate", (0, centre, 0.07), (width - 0.14, 2.56, 0.14))
front, back = -1.43, 1.03
end_profile(
    "shell",
    0,
    width - 0.29,
    [(front, 0.12), (back, 0.12), (back, underside(back)), (centre, underside(centre)), (front, underside(front))],
    "oak",
)
for side in (-1, 1):
    for i in range(8):
        a = front + i * (back - front) / 8 + 0.009
        b = front + (i + 1) * (back - front) / 8 - 0.009
        end_profile(
            "side board",
            side * (1.885 + extension),
            0.083,
            [(a, 0.12), (b, 0.12), (b, underside(b)), (a, underside(a))],
            "gold",
        )
    for x in (1.24, 1.61):
        box("front board", "gold", (side * (x + extension), -1.466, 1.38), (0.35, 0.09, 2.52), 0.018)
    box("corner", "slate", (side * (1.855 + extension), -1.466, 1.38), (0.116, 0.09, 2.52))
    box("trim", "sun", (side * (1.075 + extension), -1.502, 1.38), (0.052, 0.03, 2.52))
back_boards = width * 3 - 1
for i in range(back_boards):
    box("back board", "gold", ((i - (back_boards - 1) / 2) * 0.34, 1.06, 1.38), (0.322, 0.08, 2.52), segments=1)


# Thin inlays within the front boards' depth.
def inset(name, colour, x, z, w, h, layer, back=0.0):
    box(name, colour, (x, -1.435 - layer * 0.011 + back, z), (w, 0.012, h), 0.003, segments=1)


inset("recess", "stone", 0, 1.38, width - 1.86, 2.56, 0)
inset("lintel", "slate", 0, 2.52, width - 1.84, 0.23, 1)
inset("jamb", "slate", door_x, 1.11, 1.05, 2.13, 1)
# The door opens inwards, hinged on the right, into a dark doorway the player walks into.
for solid in [p for p in parts if p.name.startswith(("foundation", "shell", "recess", "jamb"))]:
    # each is cut in its own space, where the shell lies turned a quarter
    lo, hi = (door_x - 0.445, -1.7, -0.2), (door_x + 0.445, front + 1.05, 2.08)
    kit.cut(solid, lo, hi, mat["inside"])
parts.append(
    kit.box_minmax("doorway floor", (door_x - 0.445, -1.48, 0), (door_x + 0.445, front + 1.05, 0.03), mat["stone"])
)
house_parts, parts = parts, []
SET_BACK = 0.05
box("door", "door", (door_x, front + 0.02, 1.055), (0.89, 0.04, 2.05), 0.003, segments=1)
inset("light frame", "oak", door_x, 1.55, 0.69, 0.62, 3, SET_BACK - 0.015)
inset("glass", "sky", door_x, 1.55, 0.56, 0.46, 4, SET_BACK - 0.015)
for i in range(5):
    inset("lozenge", "cap", door_x - 0.32 + i * 0.16, 1.10, 0.088, 0.088, 3, SET_BACK - 0.015)
    parts[-1].rotation_euler.y = math.pi / 4
parts.append(kit.sphere("knob", 0.059, (door_x - 0.36, -1.46, 0.91), mat["brass"], segments=12, rings=8))
leaf = kit.door_leaf(parts, "swing_right", (door_x + 0.445, front, 0))
parts = house_parts

for x in windows:
    inset("apron", "gold", x, 0.44, 1.02, 0.61, 1)
    inset("window casing", "oak", x, 1.56, 1.01, 1.53, 1)
    inset("mullions", "slate", x, 1.56, 0.92, 1.39, 2)
    for dx in (-0.21, 0.21):
        for row in range(3):
            inset("pane", "glass" if row else "sky", x + dx, 1.13 + row * 0.43, 0.345, 0.346, 3)
    inset("sill", "sun", x, 0.77, 1.02, 0.085, 2)

# A continuous pitched deck supports three courses of clipped-corner tiles.
# Diamond inserts fill their junctions, echoing the General tileset's roof motif.
# One six-sided cross-section closes the ridge without intersecting fascia ends.
lip = 0.1 / math.cos(pitch)
a, b = centre - run, centre + run
end_profile(
    "deck",
    0,
    width + 0.08,
    [(a, eave - lip), (centre, ridge - lip), (b, eave - lip), (b, eave + lip), (centre, ridge + lip), (a, eave + lip)],
    "slate",
)
for side in (-1, 1):
    angle = -side * pitch

    def shingle(name, colour, x, distance, outline, thickness):
        y = centre + side * distance * math.cos(pitch) - 0.095 * math.sin(angle)
        z = ridge - distance * math.sin(pitch) + 0.095 * math.cos(angle)
        ob = kit.extrude(name, outline, thickness, plane="XY", loc=(x, y, z), mat=mat[colour], bevel=0.012, segments=1)
        ob.rotation_euler.x = angle
        parts.append(ob)

    step = (length - 0.08) / 3
    w, h, cut = 0.237, step / 2 - 0.012, 0.113
    tile = [
        (-w + cut, -h),
        (w - cut, -h),
        (w, -h + cut),
        (w, h - cut),
        (w - cut, h),
        (-w + cut, h),
        (-w, h - cut),
        (-w, -h + cut),
    ]
    for row in range(3):
        for col in range(width * 2):
            shingle("tile", "coral", (col + 0.5 - width) * 0.5, 0.04 + (row + 0.5) * step, tile, 0.065)
    diamond = [(0, -0.12), (0.12, 0), (0, 0.12), (-0.12, 0)]
    for row in (1, 2):
        for col in range(1 - width, width):
            shingle("diamond", "clay", col * 0.5, 0.04 + row * step, diamond, 0.09)

# Only the upper arch of each cap is exposed. Its flat base stays above the deck joint.
arch = [
    (centre + 0.19 * math.cos(i * math.pi / 12), ridge + 0.069 + 0.17 * math.sin(i * math.pi / 12)) for i in range(13)
]
for i in range(width * 2):
    end_profile("ridge cap", (i + 0.5 - width) * 0.5, 0.492, arch, "cap", segments=1)

house = kit.join(parts, model)
kit.apply_transforms(house)
kit.export([house, leaf], model, out, blend)
