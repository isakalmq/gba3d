# The kitchen counter of the sunlit rooms: a pale worktop with a steel sink and tap, a sponge,
# two mugs and a stack of plates on it, over oak doors and drawers. Built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/kitchen_counter_oak.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/kitchen_counter_oak.glb. The sprite's round hotplate reads as the
# plates here. Units are tiles. Origin: middle of the footprint at floor level, the back towards
# +Y. 2.0 wide, 0.72 deep, the worktop at 0.92.
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

W, D, TOP, SLAB = 2.0, 0.72, 0.92, 0.075
F = -D / 2
SINK = (-0.86, -0.02, -0.22, 0.16)  # the bowl's opening: x0, x1, y0, y1
BOWL = 0.2

oak_m = sunlit.wood("counter_oak", sunlit.OAK)
top_m = kit.material("counter_top", "#d8d0c8", rough=0.35)
steel_m = kit.material("counter_steel", "#c3cad6", rough=0.3, metal=0.5)
chrome_m = kit.material("counter_chrome", "#dfe3ea", rough=0.15, metal=0.7)
small = kit.Palette(
    "counter_things",
    {
        "kick": "#5b5350",
        "gap": "#6f4a26",
        "plate": sunlit.WHITE,
        "ring": "#cfcdd2",
        "red": "#e0705f",
        "blue": "#5b6fc9",
        "inside": "#f1e9e4",
        "sponge": "#e9c95a",
        "pad": "#6d9a5c",
        "handle": "#8c8078",
        "drain": "#6a7484",
    },
    rough=0.35,
)
parts = []


def add(ob):
    parts.append(ob)
    return ob


def oak(name, lo, hi, bevel=0.014):
    ob = add(kit.box_minmax(name, lo, hi, oak_m, bevel=bevel, segments=3))
    kit.uv_grain(ob)
    return ob


# -- the cupboards: two doors under the sink, two drawers beside them -----------------------------
add(kit.box_minmax("kick", (-W / 2 + 0.02, F + 0.07, 0), (W / 2 - 0.02, D / 2, 0.1), small["kick"]))
oak("case", (-W / 2 + 0.01, F + 0.055, 0.08), (W / 2 - 0.01, D / 2, 0.6), 0)
for sx in (-1, 1):
    a, b = sorted((sx * (W / 2 - 0.01), sx * (W / 2 - 0.04)))
    oak(f"side{sx}", (a, F + 0.055, 0.08), (b, D / 2, TOP - SLAB), 0)
add(kit.box_minmax("dark", (-W / 2 + 0.03, F + 0.05, 0.09), (W / 2 - 0.03, F + 0.06, TOP - SLAB), small["gap"]))
G, LOW, HIGH = 0.012, 0.1, TOP - SLAB - 0.012
split = 0.14
fronts = [
    (-W / 2 + 0.015, (split - W / 2) / 2 - G / 2, LOW, HIGH),
    ((split - W / 2) / 2 + G / 2, split - G / 2, LOW, HIGH),
    (split + G / 2, W / 2 - 0.015, (LOW + HIGH) / 2 + G / 2, HIGH),
    (split + G / 2, W / 2 - 0.015, LOW, (LOW + HIGH) / 2 - G / 2),
]
for i, (a, b, lo, hi) in enumerate(fronts):
    oak(f"front{i}", (a, F + 0.025, lo), (b, F + 0.055, hi))
mid = fronts[1][0] - G / 2
for x in (mid - 0.09, mid + 0.09):
    add(
        kit.box_minmax(
            "grip", (x - 0.014, F, HIGH - 0.24), (x + 0.014, F + 0.026, HIGH - 0.08), small["handle"], 0.008, 2
        )
    )
for lo, hi in ((f[2], f[3]) for f in fronts[2:]):
    x, z = (fronts[2][0] + fronts[2][1]) / 2, hi - 0.09
    add(kit.box_minmax("grip", (x - 0.11, F, z - 0.014), (x + 0.11, F + 0.026, z + 0.014), small["handle"], 0.008, 2))

# -- the worktop: one slab with a hole for the sink, its outer edge rounded -------------------------
sx0, sx1, sy0, sy1 = SINK
ring = [
    [(-W / 2, F), (W / 2, F), (W / 2, D / 2), (-W / 2, D / 2)],
    [(sx0 - 0.02, sy0 - 0.02), (sx1 + 0.02, sy0 - 0.02), (sx1 + 0.02, sy1 + 0.02), (sx0 - 0.02, sy1 + 0.02)],
]
verts = [(x, y, z) for z in (TOP, TOP - SLAB) for loop in ring for x, y in loop]
faces = []
for i in range(4):
    j = (i + 1) % 4
    faces += [(i, j, 4 + j, 4 + i), (8 + j, 8 + i, 12 + i, 12 + j), (i, 8 + i, 8 + j, j)]
worktop = add(kit.from_pydata("worktop", verts, faces, top_m))
kit.add_bevel(worktop, 0.02, 3)

# -- the sink: a steel rim and a round-cornered bowl, lofted down through its outlines --------------
cx, cy = (sx0 + sx1) / 2, (sy0 + sy1) / 2
sw, sd = sx1 - sx0, sy1 - sy0
levels = [  # grown by, height, corner radius
    (0.045, 0.0, 0.06),
    (0.04, 0.012, 0.06),
    (0.012, 0.014, 0.05),
    (0.0, 0.002, 0.05),
    (-0.012, -BOWL + 0.05, 0.06),
    (-0.03, -BOWL + 0.012, 0.07),
    (-0.06, -BOWL, 0.06),
]
verts, faces = [], []
for grow, z, r in levels:
    verts += [(cx + x, cy + y, TOP + z) for x, y in kit.rounded_rect(sw + 2 * grow, sd + 2 * grow, r, 6)]
n = len(verts) // len(levels)
for k in range(len(levels) - 1):
    faces += [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for i in range(n)]
faces.append(tuple(range((len(levels) - 1) * n, len(levels) * n)))
bowl = add(kit.from_pydata("bowl", verts, faces, steel_m))
kit.smooth(bowl, 60)
add(kit.cylinder("drain", 0.045, 0.008, (cx, cy, TOP - BOWL + 0.004), small["drain"], segments=20))

# -- the tap ----------------------------------------------------------------------------------------
ty = sy1 + 0.1
add(kit.cylinder("tap_foot", 0.05, 0.03, (cx, ty, TOP + 0.015), chrome_m, segments=24, bevel=0.01))
add(kit.cylinder("tap_body", 0.036, 0.2, (cx, ty, TOP + 0.12), chrome_m, segments=24, bevel=0.012))
spout = [(cx, ty, TOP + 0.17), (cx, ty - 0.1, TOP + 0.2), (cx, ty - 0.17, TOP + 0.185), (cx, ty - 0.2, TOP + 0.14)]
add(kit.tube("tap_spout", spout, 0.024, chrome_m, segments=16))
lever = add(kit.box("tap_lever", (0.05, 0.13, 0.026), (cx, ty + 0.0, TOP + 0.25), chrome_m, bevel=0.012))
lever.rotation_euler.x = math.radians(20)

# -- what stands on it --------------------------------------------------------------------------------
add(kit.box("sponge", (0.18, 0.11, 0.05), (-0.78, 0.27, TOP + 0.055), small["sponge"], bevel=0.014))
add(kit.box("sponge_pad", (0.18, 0.11, 0.03), (-0.78, 0.27, TOP + 0.016), small["pad"], bevel=0.01))


def mug(name, x, y, r, h, colour, turn):
    wall = 0.014
    out = [(0, 0), (r * 0.86, 0), (r * 0.95, 0.012), (r, 0.05), (r, h - 0.006), (r - wall / 2, h)]
    add(kit.lathe(name, [*out, (r - wall, h - 0.006)], (x, y, TOP), small[colour], segments=28))
    kit.smooth(parts[-1], 50)
    add(kit.lathe(name + "_in", [(0, 0.03), (r - wall, 0.04), (r - wall, h - 0.006)], (x, y, TOP), small["inside"], 28))
    for p in parts[-1].data.polygons:  # seen from inside
        p.flip()
    kit.smooth(parts[-1], 50)
    path = kit.arc((r * 0.95, 0, h * 0.52), h * 0.27, -90, 90, 10)
    handle = add(kit.tube(name + "_handle", path, 0.015, small[colour], segments=10))
    handle.rotation_euler.z = math.radians(turn)
    handle.location = (x, y, TOP)


mug("mug_red", 0.3, 0.2, 0.09, 0.17, "red", 100)
mug("mug_blue", 0.68, 0.2, 0.1, 0.2, "blue", -15)
for i in range(3):
    z, r = TOP + 0.018 * i, 0.19
    prof = [
        (0, z),
        (0.1, z),
        (r, z + 0.026),
        (r, z + 0.032),
        (r - 0.012, z + 0.033),
        (0.115, z + 0.012),
        (0, z + 0.012),
    ]
    add(kit.lathe(f"plate{i}", prof, (0.47, -0.12, 0), small["plate"], segments=40))
    kit.smooth(parts[-1], 40)
z = TOP + 0.05
add(
    kit.lathe(
        "plate_ring", [(0.112, z - 0.001), (0.116, z + 0.0005), (0.12, z + 0.0005)], (0.47, -0.12, 0), small["ring"], 40
    )
)

sunlit.export([kit.join(parts, "kitchen_counter_oak")], "kitchen_counter_oak", OUT, BLEND)
