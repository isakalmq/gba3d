# The dining table in the Littleroot houses' ground floors (LittlerootTown_BrendansHouse_1F
# columns 3-4, rows 6-7, with a pink cloth; May's, columns 6-7, with a yellow one), built
# from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/dining_table.py -- --variant dining_table_yellow
#
# writes godot/assets/interior/<variant>.glb (dining_table_pink by default). Tested with
# Blender 4.5 LTS.
#
# The sprite: a square table with a pale top (#d6d6b5, showing at its four corners) on
# short olive legs, and a square cloth laid on it diagonally, so its corners hang over the
# middle of each side (the front one shows as the darker strip, #d67bad / #cea542) and the
# table's corners peek out between them; a white line of lace runs just inside the cloth's
# edge. Here: a pale-wood table with tapered olive legs and a cotton cloth draped over it,
# the cloth's corners falling over the edges in soft curves, with a white lace border. The
# cloth's texture is made here from bed_cotton.jpg (the weave) and the border drawn on it.
#
# Units are tiles. Origin: middle of the footprint at floor level. The top is 1.66 x 1.5
# at 0.72.
import math
import os
import sys

import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

NAME, V = kit.variant(
    {
        "dining_table_pink": dict(cloth="#f7ceef", hang="#d67bad"),
        "dining_table_yellow": dict(cloth="#efef8c", hang="#cea542"),
        # the shared houses' table (LAYOUT_HOUSE1 / HOUSE2): no cloth, its top painted the
        # sprite's pale yellow (#f6f6a4) over the same olive legs
        "dining_table_bare": dict(cloth=None, top="#ece6a0"),
        # the sunlit rooms': stout oak legs and a pink cloth with two pale stripes round it
        "dining_table_oak": dict(cloth="#fbb0c0", stripes="#fdccd6", leg=0.19, sunlit=True),
    }
)
OUT, BLEND = kit.cli()
kit.reset()

TW, TD = 1.66, 1.5  # table top
TOP = 0.72
SLAB = 0.045
LEG = V.get("leg", 0.1) * 2**0.5 if V.get("sunlit") else 0.1  # leg section at the top (they taper to 0.08)
APRON = 0.09
CLOTH_HALF_DIAG = 1.22  # the cloth's corners reach this far from the middle along X and Y
DROP_R = 0.035  # bend radius of the cloth over the table's edge
CLOTH_T = 0.006
BORDER = 0.07  # where the lace runs, in from the cloth's edge (units)

WOOD = "desk_wood.jpg"
if V.get("sunlit"):
    top_m, leg_m = sunlit.wood("table_top", sunlit.OAK), sunlit.wood("table_leg", sunlit.OAK_DARK)
else:
    top_m = kit.material(
        "table_top", tex=WOOD, tint=kit.matched_tint(WOOD, V.get("top", "#d8d2b2")), rough=0.45, bump=1.2
    )
    leg_m = kit.material("table_leg", tex=WOOD, tint=kit.matched_tint(WOOD, "#ad8c39"), rough=0.5, bump=1.2)


def cloth_texture():
    """The cloth's colour: the cotton weave tinted to the sprite's cloth colour, with a white
    lace line inside the edge. u, v run across the square cloth (0..1)."""
    n = 1024
    weave = kit.load_image("bed_cotton.jpg")
    ww, wh = weave.size
    p = np.array(weave.pixels[:], np.float32).reshape(wh, ww, 4)[..., :3].mean(-1)
    reps = 3  # the weave repeats 3 times across the cloth
    yy, xx = np.mgrid[0:n, 0:n]
    p = p[(yy * reps * wh // n) % wh, (xx * reps * ww // n) % ww]
    p = p / p.mean()
    side = CLOTH_HALF_DIAG * math.sqrt(2)  # the cloth's side length
    e = np.minimum(np.minimum(xx, n - 1 - xx), np.minimum(yy, n - 1 - yy)) / n * side  # distance to the edge
    col = np.array(kit.rgb(V["cloth"]), np.float32)
    img = col[None, None, :] * p[..., None]
    if V.get("sunlit"):
        img = np.broadcast_to(col, img.shape) * (0.9 + 0.1 * p[..., None])
        band = sum(np.clip((w - np.abs(e - at)) / 0.006, 0, 1) for at, w in ((0.08, 0.02), (0.17, 0.035)))[..., None]
        return sunlit.save_image(img * (1 - band) + np.array(kit.rgb(V["stripes"])) * band, "table_cloth")
    lace = np.clip(1 - np.abs(e - BORDER) / 0.014, 0, 1)[..., None]
    img = img * (1 - lace) + np.array(kit.rgb("#ffffff"), np.float32) * p[..., None] * lace
    hem = np.clip(1 - e / 0.012, 0, 1)[..., None]  # a slightly darker hem
    img = img * (1 - 0.15 * hem)
    img = np.where(img <= 0.0031308, img * 12.92, 1.055 * np.clip(img, 0, 1) ** (1 / 2.4) - 0.055)
    im = bpy.data.images.new("table_cloth", n, n)
    im.pixels = np.concatenate([img, np.ones((n, n, 1), np.float32)], -1).ravel()
    path = os.path.join(kit._TMP, "table_cloth.jpg")
    im.filepath_raw = path
    im.file_format = "JPEG"
    im.save(quality=92)
    return path


cloth_m = kit.material("table_cloth", tex=cloth_texture(), rough=0.9, bump=0.8) if V["cloth"] else None

parts = []


def wood(ob, rep=0.9):
    if V.get("sunlit"):
        kit.uv_grain(ob)
    else:
        kit.uv_box(ob, scale=rep)
    parts.append(ob)
    return ob


# -- the table -------------------------------------------------------------------------------
wood(kit.box_minmax("top", (-TW / 2, -TD / 2, TOP - SLAB), (TW / 2, TD / 2, TOP), top_m, bevel=0.012, segments=3))
IN = 0.06
for sx in (-1, 1):
    for sy in (-1, 1):
        x, y = sx * (TW / 2 - IN - LEG / 2), sy * (TD / 2 - IN - LEG / 2)
        leg = kit.cylinder(
            f"leg{sx}{sy}", LEG / 2, TOP - SLAB, (x, y, (TOP - SLAB) / 2), leg_m, segments=4, radius2=LEG / 2 * 0.8
        )
        leg.rotation_euler.z = math.pi / 4
        kit.apply_transforms(leg)
        kit.add_bevel(leg, 0.008, 2, angle=30)
        wood(leg)
for name, lo, hi in [
    ("apron_f", (-TW / 2 + IN, -TD / 2 + IN, TOP - SLAB - APRON), (TW / 2 - IN, -TD / 2 + IN + 0.025, TOP - SLAB)),
    ("apron_b", (-TW / 2 + IN, TD / 2 - IN - 0.025, TOP - SLAB - APRON), (TW / 2 - IN, TD / 2 - IN, TOP - SLAB)),
    ("apron_l", (-TW / 2 + IN, -TD / 2 + IN, TOP - SLAB - APRON), (-TW / 2 + IN + 0.025, TD / 2 - IN, TOP - SLAB)),
    ("apron_r", (TW / 2 - IN - 0.025, -TD / 2 + IN, TOP - SLAB - APRON), (TW / 2 - IN, TD / 2 - IN, TOP - SLAB)),
]:
    wood(kit.box_minmax(name, lo, hi, leg_m))


if V["cloth"] is None:  # the bare table
    table = kit.join(parts, NAME)
    kit.export([table], NAME, OUT, BLEND)
    sys.exit(0)


# -- the cloth: a square laid diagonally, draped over the edges ---------------------------------
def drape(x, y):
    """Where the flat cloth point (x, y) ends up: on the top, or bent over the nearest edge
    and hanging down, flaring out a little."""
    hx, hy = TW / 2, TD / 2
    ox, oy = abs(x) - hx, abs(y) - hy
    z = TOP + CLOTH_T
    if ox <= 0 and oy <= 0:
        return x, y, z
    # the cloth bends over whichever edge it crossed (the corners only cross one)
    if ox > oy:
        o, sgn, axis = ox, math.copysign(1, x), 0
    else:
        o, sgn, axis = oy, math.copysign(1, y), 1
    bend = math.pi * DROP_R / 2
    if o < bend:
        a = o / DROP_R
        out, down = DROP_R * math.sin(a), DROP_R * (1 - math.cos(a))
    else:
        out, down = DROP_R + 0.06 * (o - bend), DROP_R + (o - bend)
    p = [x, y]
    p[axis] = sgn * ((hx, hy)[axis] + out)
    return p[0], p[1], z - down


N = 40
side = CLOTH_HALF_DIAG * math.sqrt(2)
bm = bmesh.new()
uv = bm.loops.layers.uv.new("UVMap")
grid = []
for i in range(N + 1):
    row = []
    for j in range(N + 1):
        a, b = (i / N - 0.5) * side, (j / N - 0.5) * side
        x, y = (a - b) / math.sqrt(2), (a + b) / math.sqrt(2)  # turned 45 degrees
        row.append(bm.verts.new(drape(x, y)))
    grid.append(row)
for i in range(N):
    for j in range(N):
        f = bm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]))
        for loop, (di, dj) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            loop[uv].uv = ((i + di) / N, (j + dj) / N)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
for f in bm.faces:
    if f.normal.z < -0.1 and f.calc_center_median().z > TOP - 0.001:
        bmesh.ops.reverse_faces(bm, faces=[f])
cloth = kit.from_bmesh("cloth", bm, cloth_m)
# make sure the cloth faces up and out
cloth.data.update()
if sum(p.normal.z for p in cloth.data.polygons) < 0:
    for p in cloth.data.polygons:
        p.flip()
sol = cloth.modifiers.new("Solidify", "SOLIDIFY")
sol.thickness = CLOTH_T
sol.offset = -1
kit.smooth(cloth, angle=60)
parts.append(cloth)

table = kit.join(parts, NAME)
(sunlit if V.get("sunlit") else kit).export([table], NAME, OUT, BLEND)
