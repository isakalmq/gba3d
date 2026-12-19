# Brendan's desk (LittlerootTown_BrendansHouse_2F, columns 0-1 against the back wall) for
# the 3D layer, built entirely from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/desk.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/desk.glb. The GBA sprite is a pale wooden desk with a dark
# apron, covered with a yellow gingham cloth, an open notebook standing on its right half
# (two white pages, a grey binding) and the PC on its left half. Here: a maple top and
# legs with a slate-painted apron and a shallow drawer, a gingham desk mat with a piped
# edge, and a yellow spiral notebook open on a wire book stand, plus a pencil. The PC
# (pc.py) and the chair (desk_chair.py) are separate pieces.
#
# Units are tiles (see README.md). Origin: middle of the footprint at floor level, the
# back towards +Y. The desk is 1.9 x 0.6; the mat's top, where the PC stands, is at
# exactly z = DESK_TOP. The left half of the top (x -0.95 .. 0) is left clear for the PC,
# and the space under it for the chair.
#
# Textures (textures/, prompts beside them): desk_wood.jpg (maple), desk_cotton.jpg
# (cotton weave; the gingham is drawn over it here, so its checks are exact and match the
# sprite's colours) and desk_notebook.jpg (the notebook's open pages).
import math
import os
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

# desk: Brendan's; desk_may: May's, its mirror image (the notebook on the left, the PC on
# the right); lab_desk: the same desk with nothing on it, for Birch's lab (its PC, books
# and papers are separate pieces); lab_side_desk: a narrow one standing end-on to the room
# (0.9 x 2.8, its long side along Y), bare, as on the lab's side desks (columns 1 and 11,
# rows 9-11, all blocked; their PCs, turned to face the chair, and mugs are separate pieces). The lab's
# desks fill their tiles as the sprites do: deeper, with a deep apron, and the back desks
# with the sprite's brown drawer unit hung under the right end (pedestal)
D_STD = dict(
    mirror=False,
    notebook=True,
    size=(1.9, 0.6),
    drawer=True,
    nb=(0.5, 0.03),
    cover="#e2d559",
    apron_lo=0.56,
    pedestal=False,
)
NAME, V = kit.variant(
    {
        "desk": D_STD,
        "desk_may": dict(D_STD, mirror=True),
        "lab_desk": dict(D_STD, notebook=False, size=(1.9, 0.85), drawer=False, apron_lo=0.47, pedestal=True),
        "lab_side_desk": dict(D_STD, size=(0.9, 2.8), drawer=False, notebook=False, apron_lo=0.47),
    }
)
OUT, BLEND = kit.cli()
kit.reset()

W, D = V["size"]  # footprint
DESK_TOP = 0.75  # top of the mat (what the PC stands on)
MAT_T = 0.005  # mat thickness
TOP_Z = DESK_TOP - MAT_T  # top of the wooden slab
SLAB = 0.045
APRON_LO, APRON_T = V["apron_lo"], 0.025
LEG_IN = 0.025  # legs' outer faces inset from the top's edge
LEG_TOP, LEG_BOT = 0.075, 0.058  # leg thickness, tapered
WOOD_UV = 0.9  # one repeat of the wood texture, in tiles
GINGHAM_UV = 0.52  # one repeat of the gingham (4 checks)

# -- materials ---------------------------------------------------------------------------
wood_normal = kit.derived_normal("desk_wood.jpg", strength=3.0).filepath_raw


def normal_strength(m, s):
    for n in m.node_tree.nodes:
        if n.type == "NORMAL_MAP":
            n.inputs["Strength"].default_value = s
    return m


def gingham_texture():
    """Yellow gingham in the sprite's colours, woven into the cotton texture."""
    cot = kit.load_image("desk_cotton.jpg")
    w, h = cot.size
    px = np.array(cot.pixels[:], np.float32).reshape(h, w, 4)
    lum = px[..., :3].mean(-1)
    weave = 1 + (lum / lum.mean() - 1) * 0.8
    n, ss = 4, 4  # checks per tile, supersampling
    t = (np.arange(w * ss) + 0.5) / (w * ss) * n % 1.0
    sx = (t >= 0.5).astype(np.float32).reshape(w, ss).mean(1)[None, :]
    t = (np.arange(h * ss) + 0.5) / (h * ss) * n % 1.0
    sy = (t >= 0.5).astype(np.float32).reshape(h, ss).mean(1)[:, None]
    srgb = lambda c: np.array([int(c[i : i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)
    white, single, both = srgb("#fffdf0"), srgb("#f4ef9c"), srgb("#e0d886")
    col = (
        white * ((1 - sx) * (1 - sy))[..., None]
        + single * (sx * (1 - sy) + sy * (1 - sx))[..., None]
        + both * (sx * sy)[..., None]
    ) * weave[..., None]
    img = bpy.data.images.new("desk_gingham", w, h)
    img.pixels = np.concatenate([np.clip(col, 0, 1), np.ones((h, w, 1), np.float32)], -1).ravel()
    img.filepath_raw = os.path.join(tempfile.mkdtemp(), "desk_gingham.jpg")
    img.file_format = "JPEG"
    img.save(quality=92)
    return img.filepath_raw


wood = normal_strength(kit.material("wood", tex="desk_wood.jpg", tint="#d6dfff", normal=wood_normal, rough=0.45), 0.6)
paint = normal_strength(kit.material("paint", base="#55566f", normal=wood_normal, rough=0.42), 0.25)
gingham = kit.material(
    "gingham", tex=gingham_texture(), rough=0.9, normal=kit.derived_normal("desk_cotton.jpg", strength=2.0).filepath_raw
)
piping = kit.material("piping", base="#d9cf6c", rough=0.8)
pad = kit.material("pad", base="#3d3d4c", rough=0.7)
paper = kit.material("paper", base="#e9e5d8", rough=0.9)
# a little below white, so the rules and pencil marks survive the game's bright light
pages = kit.material("pages", tex="desk_notebook.jpg", tint="#e6e4dc", rough=0.85)
cover = kit.material("cover", base=V["cover"], rough=0.5)
wire = kit.material("wire", base="#a4a6b0", rough=0.3, metal=0.9)
pencil_paint = kit.material("pencil_paint", base="#f2c84b", rough=0.35)
pencil_wood = kit.material("pencil_wood", base="#e7c59a", rough=0.7)
graphite = kit.material("graphite", base="#3a3a40", rough=0.4, metal=0.3)
eraser = kit.material("eraser", base="#ec9aa2", rough=0.8)
ferrule = kit.material("ferrule", base="#c8c8cc", rough=0.25, metal=1.0)

parts = []

# -- the desk ----------------------------------------------------------------------------
top = kit.box_minmax("top", (-W / 2, -D / 2, TOP_Z - SLAB), (W / 2, D / 2, TOP_Z), wood, bevel=0.012)
kit.uv_box(top, WOOD_UV)
parts.append(top)

lx = W / 2 - LEG_IN - LEG_TOP / 2  # leg centres
ly = D / 2 - LEG_IN - LEG_TOP / 2
PAD_H = 0.008


def leg(name, cx, cy):
    """A square leg, its outer faces vertical and its inner faces tapering towards the floor."""
    sx, sy = (1 if cx > 0 else -1), (1 if cy > 0 else -1)
    z0, z1 = PAD_H, TOP_Z - SLAB
    t, b = LEG_TOP / 2, LEG_BOT / 2
    # outer faces vertical, inner faces tapered
    xo, yo = cx + sx * t, cy + sy * t
    verts = []
    for z, hw in ((z0, b), (z1, t)):
        xi, yi = xo - sx * 2 * hw, yo - sy * 2 * hw
        for x, y in ((xi, yi), (xo, yi), (xo, yo), (xi, yo)):
            verts.append((x, y, z))
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = kit.from_pydata(name, verts, faces, wood)
    kit._fix_normals(ob)
    kit.add_bevel(ob, 0.006, 2)
    kit.uv_box(ob, WOOD_UV)
    for lp in ob.data.uv_layers.active.data:  # grain runs up the leg
        lp.uv = (lp.uv[1], lp.uv[0])
    # a dark felt pad under the foot
    pad_ob = kit.box(
        "pad",
        (2 * b - 0.003, 2 * b - 0.003, PAD_H + 0.002),
        (xo - sx * b, yo - sy * b, (PAD_H + 0.002) / 2),
        pad,
        bevel=0.002,
        segments=2,
    )
    return [ob, pad_ob]


for cx in (-lx, lx):
    for cy in (-ly, ly):
        parts += leg(f"leg_{cx:+.0f}{cy:+.0f}", cx, cy)

# apron: painted, a touch behind the legs' faces, all round
az0, az1 = APRON_LO, TOP_Z - SLAB
xin = lx - LEG_TOP / 2 + 0.004  # into the legs a little
yf = -D / 2 + LEG_IN + 0.01  # outer face of the front apron
apron = [
    kit.box_minmax("apron_f", (-xin, yf, az0), (xin, yf + APRON_T, az1), paint, bevel=0.004),
    kit.box_minmax(
        "apron_b", (-xin, D / 2 - LEG_IN - 0.01 - APRON_T, az0), (xin, D / 2 - LEG_IN - 0.01, az1), paint, bevel=0.004
    ),
]
yin = ly - LEG_TOP / 2 + 0.004
for s in (-1, 1):
    xo = s * (W / 2 - LEG_IN - 0.01)
    apron.append(
        kit.box_minmax(
            "apron_s", (min(xo, xo - s * APRON_T), -yin, az0), (max(xo, xo - s * APRON_T), yin, az1), paint, bevel=0.004
        )
    )
for a in apron:
    kit.uv_box(a, WOOD_UV)
parts += apron

# the lab desks' drawer unit: a brown cabinet hung under the right end, between the legs,
# two drawers high, stopping a hand above the floor
if V["pedestal"]:
    drawer_wood = kit.material(
        "drawer_wood",
        tex="desk_wood.jpg",
        tint=kit.matched_tint("desk_wood.jpg", "#9a6a3c"),
        normal=wood_normal,
        rough=0.5,
    )
    px1 = lx - LEG_TOP / 2 - 0.004
    px0 = px1 - 0.62
    py0, py1 = yf + 0.004, D / 2 - LEG_IN - 0.01
    pz0 = 0.12
    cab = kit.box_minmax("pedestal", (px0, py0, pz0), (px1, py1, az1), drawer_wood, bevel=0.006, segments=2)
    kit.uv_box(cab, WOOD_UV)
    parts.append(cab)
    rows = ((pz0 + 0.02, (pz0 + az1) / 2 - 0.008), ((pz0 + az1) / 2 + 0.008, az1 - 0.02))
    for i, (z0, z1) in enumerate(rows):
        fr = kit.box_minmax(
            f"ped_drawer{i}",
            (px0 + 0.025, py0 - 0.012, z0),
            (px1 - 0.025, py0 + 0.002, z1),
            drawer_wood,
            bevel=0.005,
            segments=2,
        )
        kit.uv_box(fr, WOOD_UV)
        pull = kit.box_minmax(
            f"ped_pull{i}",
            ((px0 + px1) / 2 - 0.08, py0 - 0.026, z1 - 0.05),
            ((px0 + px1) / 2 + 0.08, py0 - 0.012, z1 - 0.032),
            paint,
            bevel=0.004,
            segments=2,
        )
        parts += [fr, pull]

# a shallow drawer in the right half of the front apron, with a wooden knob
dx0, dx1 = 0.09, 0.80
drawer = kit.box_minmax("drawer", (dx0, yf - 0.007, az0 + 0.014), (dx1, yf + 0.004, az1 - 0.012), paint, bevel=0.0045)
kit.uv_box(drawer, WOOD_UV)
if V["drawer"]:
    parts.append(drawer)
else:
    bpy.data.objects.remove(drawer)
knob = kit.lathe(
    "knob",
    [(0, 0), (0.008, 0), (0.008, 0.007), (0.0165, 0.013), (0.018, 0.018), (0.0155, 0.023), (0.009, 0.0255), (0, 0.026)],
    segments=24,
    mat=wood,
    axis="Y",
)
knob.location = ((dx0 + dx1) / 2, yf - 0.007, (az0 + 0.014 + az1 - 0.012) / 2)
kit.smooth(knob, 50)
kit.uv_box(knob, WOOD_UV)
if V["drawer"]:
    parts.append(knob)
else:
    bpy.data.objects.remove(knob)

# -- the gingham mat, with a yellow piped edge ---------------------------------------------
mx0, mx1, my0, my1 = -W / 2 + 0.035, W / 2 - 0.035, -D / 2 + 0.04, D / 2 - 0.03
pipe = kit.box_minmax(
    "piping", (mx0, my0, TOP_Z - 0.0005), (mx1, my1, DESK_TOP - 0.0006), piping, bevel=0.002, segments=3
)
kit.uv_box(pipe, 0.2)
cloth = kit.box_minmax(
    "mat", (mx0 + 0.011, my0 + 0.011, TOP_Z), (mx1 - 0.011, my1 - 0.011, DESK_TOP), gingham, bevel=0.0018, segments=2
)
# start the checks at the mat's corner so the pattern sits square on it
kit.uv_box(cloth, GINGHAM_UV, offset=(-(mx0 + 0.011) / GINGHAM_UV % 1.0, -(my0 + 0.011) / GINGHAM_UV % 1.0))
parts += [pipe, cloth]

# -- the notebook on its wire stand ----------------------------------------------------------
# Built upright in its own frame (pages facing -Y, bottom edge on z = 0, centred on x = 0)
# and then leaned back by TILT onto the stand.
(NB_X, NB_Y), NB_Z, TILT = V["nb"], DESK_TOP + 0.025, 25.0
M = Matrix.Translation((NB_X, NB_Y, NB_Z)) @ Matrix.Rotation(math.radians(-TILT), 4, "X")
Minv = M.inverted()
PW, PH, GUT = 0.27, 0.36, 0.016  # page size, half the gap at the spiral
PT, CT = 0.008, 0.0028  # page block and cover thickness
book = []
for s in (-1, 1):
    xa, xb = sorted((s * GUT, s * (GUT + PW)))
    blk = kit.box_minmax("pages", (xa, 0, 0), (xb, PT, PH), paper, bevel=0.0015, segments=2)
    kit.apply_transforms(blk)  # mesh in the book's frame, for uv_fit
    front = kit.faces_where(blk, lambda c, n: n.y < -0.9)
    kit.set_material(blk, pages, front)
    kit.uv_fit(blk, axis="-Y", faces=front, rect=(xa, 0, xb, PH))
    uvl = blk.data.uv_layers.active.data
    for p in blk.data.polygons:  # left page: left half of the spread
        if p.index in front:
            for li in p.loop_indices:
                u, v = uvl[li].uv
                uvl[li].uv = (u * 0.5 + (0.5 if s > 0 else 0.0), v)
    ca, cb = sorted((s * (GUT - 0.006), s * (GUT + PW + 0.008)))
    cov = kit.box_minmax("cover", (ca, PT, -0.007), (cb, PT + CT, PH + 0.007), cover, bevel=0.0012, segments=2)
    book += [blk, cov]
# the spiral: rings through both page blocks' inner edges
for i in range(15):
    z = 0.02 + i * (PH - 0.04) / 14
    r = GUT + 0.006
    ring = kit.tube(
        "ring",
        [(r * math.cos(a), PT / 2 + r * 0.75 * math.sin(a), z) for a in np.linspace(0, 2 * math.pi, 15)[:-1]],
        0.0016,
        wire,
        segments=8,
        closed=True,
    )
    book.append(ring)
for o in book:
    o.matrix_world = M @ o.matrix_world

# wire stand: two side frames (front foot, lip, ledge, back rail, kickstand) and cross bars
R = 0.0035


def W_(x, y, z):
    return M @ Vector((x, y, z))


def foot_below(p, z=TOP_Z + MAT_T + R):
    return Vector((p.x, p.y, z))


frames = []
SX = 0.19
for s in (-1, 1):
    x = s * SX
    lip = W_(x, -0.016, -0.006)
    ledge = W_(x, PT + CT + 0.006, -0.006)
    rail_top = W_(x, PT + CT + 0.006, 0.28)
    rear = Vector((NB_X + x, rail_top.y + 0.085, DESK_TOP + R))
    pts = [foot_below(lip), lip, ledge, rail_top, rear]
    frames.append(pts)
    book.append(kit.tube("stand_side", [tuple(p) for p in pts], R, wire, segments=8))
for a, b in ((0, 0), (1, 1), (3, 3), (4, 4)):
    book.append(kit.tube("stand_bar", [tuple(frames[0][a]), tuple(frames[1][b])], R, wire, segments=8))
# the lip: a bar along the front, a little in front of the pages' bottom edge
lip_l, lip_r = W_(-0.25, -0.016, -0.006), W_(0.25, -0.016, -0.006)
book.append(kit.tube("stand_lip", [tuple(lip_l), tuple(lip_r)], R, wire, segments=8))
if V["notebook"]:
    parts += book
else:
    for o in book:
        bpy.data.objects.remove(o)

# -- a pencil lying in front of the notebook ---------------------------------------------------
PR = 0.0048
pen = []
pen.append(kit.cylinder("pencil", PR, 0.15, (0, 0, 0), pencil_paint, segments=6, axis="X"))
pen.append(kit.cylinder("pencil_tip", PR, 0.02, (0.085, 0, 0), pencil_wood, segments=6, radius2=0.0014, axis="X"))
pen.append(kit.cylinder("pencil_lead", 0.0014, 0.005, (0.0975, 0, 0), graphite, segments=6, radius2=0.0002, axis="X"))
pen.append(kit.cylinder("pencil_ferrule", PR * 1.04, 0.012, (-0.081, 0, 0), ferrule, segments=16, axis="X"))
pen.append(
    kit.cylinder(
        "pencil_eraser", PR, 0.011, (-0.0925, 0, 0), eraser, segments=16, axis="X", bevel=0.0015, bevel_segments=2
    )
)
rot = (
    Matrix.Translation((NB_X + 0.1, NB_Y - 0.2, DESK_TOP + PR * math.cos(math.pi / 6)))
    @ Matrix.Rotation(math.radians(28), 4, "Z")
    @ Matrix.Rotation(math.pi / 6, 4, "X")
)
for o in pen:
    o.matrix_world = rot @ o.matrix_world
    kit.smooth(o, 35)
if V["notebook"]:
    parts += pen
else:
    for o in pen:
        bpy.data.objects.remove(o)

desk = kit.join(parts, NAME)
if V["mirror"]:
    kit.apply_transforms(desk)
    desk.data.transform(Matrix.Scale(-1, 4, (1, 0, 0)))
    desk.data.flip_normals()
kit.export([desk], NAME, OUT, BLEND)
