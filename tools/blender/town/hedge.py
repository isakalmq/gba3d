# Petalburg's clipped hedges, as a connectable pair of models in tile units, built from code:
#
#   blender -b --factory-startup -P tools/blender/town/hedge.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/town/hedge_post.glb and hedge_arm.glb. The game builds a hedge tile by
# tile: one post at the middle of every hedge tile, plus one arm towards each neighbouring
# hedge tile (the arm models "south"; the game turns it about Z for the other three
# directions), which makes straight runs, corners, Ts and ends. Conventions and palette are in
# tools/blender/town/README.md.
#
# Read off the sprite (tiles 23F, 244-246, 24C, 254, 264-266): a tall wall of one tile with a
# flat light-green top, a thin darker rim where the top rounds off, a darker green south face and
# a dark shadowed strip at the foot; the end of a hedge is rounded off in plan as well.
#
# The post is a rounded box 0.86 x 0.86 x 1.1 (origin: middle of the tile at ground level).
# Its cross-section, the PROFILE below, is the one the arm sweeps: a dark foot strip, a very
# slightly barrelled wall, and a two-step rounded shoulder up to the flat top. The vertical
# corners of the post are rounded with the same radius as the shoulder (RV), so its corners are
# octants of a sphere and the straight part of its walls is exactly the arm's prism:
#
#   post:  a ring of vertices per PROFILE point (inset from the 0.43 half-width, height); the
#          plan of every ring is the same rounded square, inset, with its corners concentric.
#   arm:   the PROFILE swept along Y from the south edge (-0.5) to Y = -(0.43 - RV), exactly
#          where the post's walls stop being straight. Nothing overlaps (no coplanar faces to
#          z-fight) and nothing pokes out: the arm's last ring of vertices is the post's ring.
#
# Everything is flat-shaded, and the leafy look is a small grain texture drawn below (leaf
# shapes over darker gaps, 256 px, one repeat per tile) tinted by the three materials: top
# #83c562, side #398b31, foot strip #395200. The UVs are box-projected in the local frame, so the
# grain runs on from a post into a straight arm; where arms turn (rotated about Z) it simply
# starts afresh, which a leaf pattern hides.
import math
import os
import sys

import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

kit.reset()
OUT, BLEND = kit.cli(default=os.path.join(kit.ROOT, "godot", "assets", "town"))

# -- dimensions (tile units) --------------------------------------------------------------------
HALF = 0.43            # half width: the hedge is 0.86 wide
H = 1.10               # height
SHOULDER = 0.15        # radius of the rounded shoulder (2 facets)
BARREL = 0.02          # how far the wall bows out at mid height (inset at the foot and shoulder)
FOOT_INSET = 0.02      # the dark foot strip sits a little behind the leafy wall
FOOT_H = 0.15          # height of the dark foot strip
PLAN_SEG = 3           # segments of each rounded vertical corner of the post

# PROFILE: (inset from HALF, height) from the foot up; segment k joins point k and k + 1 and uses
# material MATS[k]
th = math.radians(45)
SH = H - SHOULDER
PROFILE = [
    (FOOT_INSET, 0.0),
    (FOOT_INSET, FOOT_H),
    (0.0, FOOT_H + 0.05),
    (BARREL, 0.58),
    (BARREL, SH),
    (BARREL + SHOULDER * (1 - math.cos(th)), SH + SHOULDER * math.sin(th)),
    (BARREL + SHOULDER, H),
]
MATS = ["base", "side", "side", "side", "side", "top"]
RV = PROFILE[-1][0]                    # inset of the flat top = corner radius of the post's plan
C = HALF - RV                          # the corner arcs' centres are at (+-C, +-C)
ARM_END = -C                           # the arm runs from -0.5 to here


# -- the leaf texture (drawn here, 256 px, tiles every tile): lens-shaped leaves in overlapping
#    layers over darker gaps, light on one flank and with a faint midrib. It is only a grain of
#    brightness: the three materials tint it with the sprite's hedge colours. ---------------------
def leaf_texture(path, size=256, leaves=300, seed=11):
    rng = np.random.default_rng(seed)
    img = np.full((size, size), 0.86, np.float32)
    for _ in range(leaves):
        cx, cy = rng.uniform(0, size, 2)
        ang = rng.uniform(0, math.pi)
        a = rng.uniform(12, 19)                         # half length, px
        w = a * rng.uniform(0.38, 0.5)                  # half width
        tone = rng.uniform(0.93, 1.0)
        R = int(a) + 2
        ix, iy = int(cx), int(cy)
        lx, ly = np.meshgrid(np.arange(-R, R + 1) - (cx - ix), np.arange(-R, R + 1) - (cy - iy))
        u = lx * math.cos(ang) + ly * math.sin(ang)
        v = -lx * math.sin(ang) + ly * math.cos(ang)
        lens = np.clip(1 - (u / a) ** 2, 0, 1)
        alpha = np.clip((w * lens - np.abs(v)) / 1.2 + 0.5, 0, 1) * (lens > 0)
        val = tone * (1 + 0.07 * v / w) * (1 - 0.06 * np.exp(-(v / 1.3) ** 2))
        rows, cols = (np.arange(-R, R + 1) + iy) % size, (np.arange(-R, R + 1) + ix) % size
        cur = img[np.ix_(rows, cols)]
        img[np.ix_(rows, cols)] = cur * (1 - alpha) + np.minimum(val, 1.0) * alpha
    rgba = np.stack([img, img, img, np.ones_like(img)], -1)
    im = bpy.data.images.new("hedge_leaves_src", size, size)
    im.colorspace_settings.name = "sRGB"
    im.pixels = rgba[::-1].ravel()                      # rows run bottom-up
    im.filepath_raw = path
    im.file_format = "JPEG"
    im.save(quality=92)
    bpy.data.images.remove(im)
    lin = np.where(img <= 0.04045, img / 12.92, ((img + 0.055) / 1.055) ** 2.4)
    return float(lin.mean())


COLOURS = {"top": "#83c562", "side": "#398b31", "base": "#395200"}
LEAVES = os.path.join(kit._TMP, "hedge_leaves.jpg")
LEAF_MEAN = leaf_texture(LEAVES)                        # mean linear brightness of the grain


def srgb_tint(hexcol):
    """The sRGB colour that, multiplied with the texture's mean, gives hexcol."""
    out = []
    for c in kit.rgb(hexcol):
        c = min(c / LEAF_MEAN, 1.0)
        out.append(round(255 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055)))
    return tuple(out)


def make_materials():
    return {k: kit.material("hedge_" + k, tex=LEAVES, tint=srgb_tint(COLOURS[k]),
                            rough=0.95 if k == "base" else 0.9) for k in COLOURS}


mats = make_materials()
mat_names = list(mats)


def finish(name, verts, faces, face_mats):
    ob = kit.from_pydata(name, verts, faces)
    me = ob.data
    for m in mats.values():
        me.materials.append(m)
    # from_pydata may drop degenerate faces: validate() keeps polygons in order otherwise
    assert len(me.polygons) == len(face_mats), (len(me.polygons), len(face_mats))
    for p, k in zip(me.polygons, face_mats):
        p.material_index = mat_names.index(k)
    kit._fix_normals(ob)
    kit.uv_box(ob, scale=1.0, world=True)
    return ob


# -- the post -----------------------------------------------------------------------------------
def plan(inset):
    """The rounded square of a ring, counter-clockwise from the south wall's east end."""
    r = RV - inset
    pts = []
    for cx, cy, a0 in ((C, -C, 270), (C, C, 0), (-C, C, 90), (-C, -C, 180)):
        for j in range(PLAN_SEG + 1):
            a = math.radians(a0 + 90 * j / PLAN_SEG)
            pts.append((round(cx + r * math.cos(a), 9), round(cy + r * math.sin(a), 9)))
    return pts


def build_post():
    verts, faces, fm = [], [], []
    ids = []                                    # ids[k][j]: vertex of ring k, plan point j
    for inset, z in PROFILE:
        ring, seen = [], {}
        for (x, y) in plan(inset):
            if (x, y) not in seen:
                seen[(x, y)] = len(verts)
                verts.append((x, y, z))
            ring.append(seen[(x, y)])
        ids.append(ring)
    n = len(ids[0])

    def add(face, mat):
        out = []
        for v in face:                         # drop the repeats of a collapsed corner
            if not out or out[-1] != v:
                out.append(v)
        if len(out) > 1 and out[0] == out[-1]:
            out.pop()
        if len(set(out)) >= 3:
            faces.append(out)
            fm.append(mat)

    for k in range(len(PROFILE) - 1):
        for j in range(n):
            j2 = (j + 1) % n
            add((ids[k][j], ids[k][j2], ids[k + 1][j2], ids[k + 1][j]), MATS[k])
    add(list(reversed(ids[0])), "base")        # underside
    top = []
    for v in ids[-1]:
        if v not in top:
            top.append(v)
    add(top, "top")
    return finish("hedge_post", verts, faces, fm)


# -- the arm ------------------------------------------------------------------------------------
def build_arm(y0=-0.5, y1=ARM_END):
    right = [(HALF - i, z) for i, z in PROFILE]
    loop = right + [(-x, z) for x, z in reversed(right)]      # the cross-section, closed
    m = len(loop)
    verts = [(x, y0, z) for x, z in loop] + [(x, y1, z) for x, z in loop]
    faces, fm = [], []
    seg_mat = MATS + ["top"] + list(reversed(MATS))           # right wall, top, left wall
    seg_mat.append("base")                                    # the underside closes the loop
    for k in range(m):
        k2 = (k + 1) % m
        faces.append((k, k2, m + k2, m + k))
        fm.append(seg_mat[k])
    faces.append(list(range(m)))
    fm.append("side")
    faces.append(list(range(2 * m - 1, m - 1, -1)))
    fm.append("side")
    return finish("hedge_arm", verts, faces, fm)


post = build_post()
kit.export([post], "hedge_post", OUT, BLEND)

kit.reset()
mats = make_materials()
arm = build_arm()
kit.export([arm], "hedge_arm", OUT, BLEND.replace(".blend", "_arm.blend") if BLEND else None)
