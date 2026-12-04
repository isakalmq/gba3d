# One vegetable-bed tile of Petalburg City (metatile 007: the raised planter boxes east of a
# house), built from code:
#
#   blender -b --factory-startup -P tools/blender/town/vegetable_bed.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/town/vegetable_bed.glb. tools/blender/interior/preview.py renders it
# for review (use --ground '#6eae56'). Conventions are in tools/blender/town/README.md.
#
# Read off the sprite (one 16 x 16 px tile): two raised planter boxes one above the other
# (each 14 x 8 px: a grey-brown rim #6a5a5a with a lit orange and a shaded red-brown inside
# wall, a dark soil-coloured front #413931), and in each box two round cabbage heads of
# overlapping leaves (dark #398b31 edges, mid #83c562, bright #b4ff83 highlights) that fill
# the box from rim to rim. A strip of grass shows between the columns of boxes.
#
# The game puts this model on every vegetable tile; they sit in a grid, so everything stays
# inside the tile (nothing reaches the tile edge: boxes keep an even 0.08 gap, in depth and
# across), which keeps neighbours from overlapping or z-fighting.
# Footprint 1 x 1, 0.4 high. Origin: the middle of the tile at ground level, front -Y.
#   boxes   2 of 0.92 x 0.42 x 0.2 at y = -0.25 and +0.25 (rim 0.055, soil 3 cm below the rim)
#   plants  2 cabbage heads per box, 0.35 high: a dark flat base, three mid-green leaves
#           leaning outwards and a bright round heart (each head is 5 low-poly ellipsoids)
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

kit.reset()
OUT, BLEND = kit.cli(default=os.path.join(kit.ROOT, "godot", "assets", "town"))

# -- materials: the sprite's palette -------------------------------------------------------
soil_m = kit.material("veg_soil", "#413931", rough=0.95)
rim_m = kit.material("veg_rim", "#6a5a5a", rough=0.8)           # rim top and inner walls
side_m = kit.material("veg_side", "#4d423f", rough=0.85)        # outer walls (dark like the sprite's front)
leaf_dark = kit.material("veg_leaf_dark", "#398b31", rough=0.55)
leaf_mid = kit.material("veg_leaf_mid", "#83c562", rough=0.5)
leaf_hi = kit.material("veg_leaf_hi", "#b4ff83", rough=0.45)

# -- layout ---------------------------------------------------------------------------------
BW, BD, BH = 0.92, 0.42, 0.20      # box width (x), depth (y), height
RIM = 0.055                        # rim thickness
SOIL_Z = 0.17                      # soil surface
GAP = (1.0 - 2 * BD) / 2           # 0.08: between the two boxes and from box to tile edge, in depth
BOX_Y = (-(BD + GAP) / 2, (BD + GAP) / 2)


def planter(name, cy):
    """A hollow rim (outer walls dark, top and inner walls grey-brown) with a soil block in it."""
    ox, oy = BW / 2, BD / 2
    ix, iy = ox - RIM, oy - RIM

    def ring(x, y, z):
        return [(-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]

    verts = ring(ox, oy, 0) + ring(ox, oy, BH) + ring(ix, iy, BH) + ring(ix, iy, 0)
    ob_, ot, it, ib = 0, 4, 8, 12
    faces, outer = [], set()
    for k in range(4):
        j = (k + 1) % 4
        outer.add(len(faces))
        faces.append((ob_ + k, ob_ + j, ot + j, ot + k))          # outer wall
        faces.append((ot + k, ot + j, it + j, it + k))            # rim top
        faces.append((it + k, it + j, ib + j, ib + k))            # inner wall
        faces.append((ib + k, ib + j, ob_ + j, ob_ + k))          # underside
    rim = kit.from_pydata(name + "_rim", verts, faces, rim_m, (0, cy, 0))
    kit._fix_normals(rim)
    kit.set_material(rim, side_m, faces=outer)
    soil = kit.box_minmax(name + "_soil", (-ix + 0.002, cy - iy + 0.002, 0.01),
                          (ix - 0.002, cy + iy - 0.002, SOIL_Z), soil_m)
    return [rim, soil]


def ellipsoid(name, semi, loc, mat, yaw=0.0, tilt=0.0):
    """A low-poly leaf: an ellipsoid with semi-axes (x, y, z), its long x axis turned to
    `yaw` degrees about Z and its outer end tipped down by `tilt` degrees."""
    ob = kit.sphere(name, 1.0, (0, 0, 0), mat, segments=6, rings=3, scale=semi)
    ob.rotation_euler = (0, math.radians(tilt), math.radians(yaw))
    ob.location = loc
    kit.apply_transforms(ob)
    return ob


def cabbage(name, cx, cy, turn):
    """A cabbage head on the soil at (cx, cy): dark base, three mid leaves, bright heart."""
    z = SOIL_Z
    parts = [ellipsoid(name + "_base", (0.205, 0.152, 0.065), (cx, cy, z + 0.02), leaf_dark, turn)]
    for k in range(3):
        a = turn + 20 + 120 * k
        r = 0.095
        parts.append(ellipsoid(f"{name}_leaf{k}", (0.135, 0.10, 0.06),
                               (cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)), z + 0.07),
                               leaf_mid, a, 32))
    parts.append(ellipsoid(name + "_heart", (0.12, 0.11, 0.105), (cx, cy, z + 0.075), leaf_hi, turn))
    return parts


parts = []
for bi, cy in enumerate(BOX_Y):
    parts += planter(f"box{bi}", cy)
    for hi_, cx in enumerate((-0.205, 0.205)):
        parts += cabbage(f"cab{bi}{hi_}", cx, cy, 30 + 70 * (bi * 2 + hi_))

veg = kit.join(parts, "vegetable_bed")
kit.export([veg], "vegetable_bed", OUT, BLEND)
