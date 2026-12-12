"""Small Petalburg house. Run blender -b --factory-startup -P tools/blender/overworld/petalburg_house.py
The 4x4 General block has a walk-behind roof row. Origin at (2, 2.5), front -Y.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

out, blend = kit.cli(kit.OVERWORLD_OUT)
kit.reset()
palette = {
    "slate": "#43435e", "stone": "#88859a", "gold": "#deb361", "sun": "#f8d98b",
    "oak": "#ad7145", "door": "#cf4452", "glass": "#a0c9ee", "sky": "#70ade0",
    "clay": "#ad3449", "coral": "#cf4357", "cap": "#f38a63", "brass": "#ffe294",
}
mat = {n: kit.material(n, base=c, rough=0.25 if n in ("brass", "glass", "sky") else 0.78)
       for n, c in palette.items()}
parts = []


def box(name, colour, xyz, size, bevel=0.012, tilt=0):
    ob = kit.box(name, size, xyz, mat[colour], bevel, segments=2)
    ob.rotation_euler.x = tilt
    parts.append(ob)



# Oldale-style vertical boards, cut to the underside of the gable.
centre, run, eave, rise = -0.2, 1.47, 2.64, 0.79
ridge = eave + rise
pitch = math.atan2(rise, run)
length = math.hypot(run, rise)


def underside(y):
    return ridge - abs(y - centre) * rise / run - 0.11


def end_profile(name, x, width, outline, colour):
    ob = kit.extrude(name, outline, width, loc=(x, 0, 0), mat=mat[colour], bevel=0.009, segments=2)
    ob.rotation_euler.z = math.pi / 2
    parts.append(ob)


box("foundation", "slate", (0, centre, 0.07), (3.86, 2.56, 0.14))
front, back = -1.43, 1.03
end_profile("shell", 0, 3.71, [(front, 0.12), (back, 0.12), (back, underside(back)),
                                (centre, underside(centre)), (front, underside(front))], "oak")
for side in (-1, 1):
    for i in range(8):
        a = front + i * (back - front) / 8 + 0.009
        b = front + (i + 1) * (back - front) / 8 - 0.009
        end_profile("side board", side * 1.885, 0.083,
                    [(a, 0.12), (b, 0.12), (b, underside(b)), (a, underside(a))], "gold")
    for x in (1.24, 1.61):
        box("front board", "gold", (side * x, -1.466, 1.38), (0.35, 0.09, 2.52), 0.018)
    box("corner", "slate", (side * 1.855, -1.466, 1.38), (0.116, 0.09, 2.52))
    box("trim", "sun", (side * 1.075, -1.502, 1.38), (0.052, 0.03, 2.52))
for i in range(11):
    box("back board", "gold", ((i - 5) * 0.34, 1.06, 1.38), (0.322, 0.08, 2.52))

# Thin inlays within the front boards' depth. Door centre is the second tile.
def inset(name, colour, x, z, w, h, layer):
    box(name, colour, (x, -1.435 - layer * 0.011, z), (w, 0.012, h), 0.003)


inset("recess", "stone", 0, 1.38, 2.14, 2.56, 0)
inset("apron", "gold", 0.54, 0.44, 1.02, 0.61, 1)
inset("lintel", "slate", 0, 2.52, 2.16, 0.23, 1)
inset("jamb", "slate", -0.50, 1.11, 1.05, 2.13, 1)
inset("door", "door", -0.50, 1.10, 0.89, 1.96, 2)
inset("light frame", "oak", -0.50, 1.55, 0.69, 0.62, 3)
inset("glass", "sky", -0.50, 1.55, 0.56, 0.46, 4)
for i in range(5):
    inset("lozenge", "cap", -0.82 + i * 0.16, 1.10, 0.088, 0.088, 3)
    parts[-1].rotation_euler.y = math.pi / 4
parts.append(kit.sphere("knob", 0.059, (-0.86, -1.50, 0.91), mat["brass"], segments=12, rings=8))
inset("window casing", "oak", 0.54, 1.56, 1.01, 1.53, 1)
inset("mullions", "slate", 0.54, 1.56, 0.92, 1.39, 2)
for x in (0.33, 0.75):
    for row in range(3):
        inset("pane", "glass" if row else "sky", x, 1.13 + row * 0.43, 0.345, 0.346, 3)
inset("sill", "sun", 0.54, 0.77, 1.02, 0.085, 2)

# A continuous pitched deck supports three courses of clipped-corner tiles.
# Diamond inserts fill their junctions, echoing the General tileset's roof motif.
# One six-sided cross-section closes the ridge without intersecting fascia ends.
lip = 0.1 / math.cos(pitch)
a, b = centre - run, centre + run
end_profile("deck", 0, 4.08, [(a, eave - lip), (centre, ridge - lip), (b, eave - lip),
                              (b, eave + lip), (centre, ridge + lip), (a, eave + lip)], "slate")
for side in (-1, 1):
    angle = -side * pitch

    def shingle(name, colour, x, distance, outline, thickness):
        y = centre + side * distance * math.cos(pitch) - 0.095 * math.sin(angle)
        z = ridge - distance * math.sin(pitch) + 0.095 * math.cos(angle)
        ob = kit.extrude(name, outline, thickness, plane="XY", loc=(x, y, z),
                         mat=mat[colour], bevel=0.012, segments=2)
        ob.rotation_euler.x = angle
        parts.append(ob)

    step = (length - 0.08) / 3
    w, h, cut = 0.237, step / 2 - 0.012, 0.113
    tile = [(-w + cut, -h), (w - cut, -h), (w, -h + cut), (w, h - cut),
            (w - cut, h), (-w + cut, h), (-w, h - cut), (-w, -h + cut)]
    for row in range(3):
        for col in range(8):
            shingle("tile", "coral", (col - 3.5) * 0.5, 0.04 + (row + 0.5) * step, tile, 0.065)
    diamond = [(0, -0.12), (0.12, 0), (0, 0.12), (-0.12, 0)]
    for row in (1, 2):
        for col in range(-3, 4):
            shingle("diamond", "clay", col * 0.5, 0.04 + row * step, diamond, 0.09)

# Only the upper arch of each cap is exposed. Its flat base stays above the deck joint.
arch = [(centre + 0.19 * math.cos(i * math.pi / 12),
         ridge + 0.069 + 0.17 * math.sin(i * math.pi / 12)) for i in range(13)]
for i in range(8):
    end_profile("ridge cap", (i - 3.5) * 0.5, 0.492, arch, "cap")

house = kit.join(parts, "petalburg_house")
kit.apply_transforms(house)
kit.export([house], "petalburg_house", out, blend)
