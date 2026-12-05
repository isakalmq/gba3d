# A round, leafy tree for the 3D layer, built entirely from code:
#
#   blender -b --factory-startup -P tools/blender/nature/tree.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/nature/tree.glb (then run `make godot` to import it).
# tools/blender/interior/preview.py renders it for review:
#
#   blender -b --factory-startup -P tools/blender/interior/preview.py -- godot/assets/nature/tree.glb /tmp/tree
#
# The look is a stylised, glossy tree: a round canopy of broad overlapping leaves laid like
# shingles (yellow-green on top, deeper green low down), over a dark core so the gaps
# between leaves read as depth, on a stout trunk with flared roots that stands on a patch of
# bare earth. Tested with Blender 4.5 LTS and Godot 4.7.
#
# The canopy is widest high up and tucks in underneath on purpose: World3D looks down at 60
# degrees, and a bell that is widest low down hides the whole trunk from there. The trunk
# shows up to about 0.6 above the ground; tools/blender/nature/check_tree.py measures that
# and the tidiness of the leaves.
#
# How it is made:
#   - Leaves: 12 triangles each (folded along the midrib, drooping at the tip), laid on an
#     egg-shaped shell in staggered rings like the scales of a pine cone, starting with a
#     rosette at the crown; about 2.2k triangles for the whole tree. Every leaf points down
#     the slope and is lifted off the shell by the same angle, so neighbours stay parallel,
#     and every other leaf in a ring sits a little further out, so the ones that overlap
#     sideways never touch. (Scattering leaves in random directions cut them through each
#     other, and looked messy at the crown.)
#   - Leaf colour comes from a texture atlas, not vertex colours: 16 tiles of the same leaf
#     (midrib, veins, a darker rim, darker at the base), one per "light" level from deep
#     green to lime. A leaf's light depends only on its height and depth in the canopy, never
#     on a direction, so the tree looks right however World3D rotates it. (Vertex colours
#     would do the same job, but Godot's glTF importer does not enable them on a mesh's first
#     surface, and it stores them in 8 bits.)
#   - Vertex normals are blended towards the canopy's own, so the dome shades as one soft
#     ball and each leaf still catches a little light of its own.
#   - Trunk: a lathe with five root lobes near the ground and a procedural bark texture.
#   - Everything is joined into one mesh, which is what World3D's prop batching expects (a
#     single MeshInstance3D), with four materials: leaves, bark, core, earth.
#   - The textures are generated here with a fixed seed, so a rebuild is identical.
#
# Units are map tiles (1 Blender unit = 1 tile = 1 Godot unit). Origin: the middle of the
# trunk at ground level, so the model stands on y = 0. A GBA tree is 2 x 2 tiles: the
# canopy is about 2.1 across and the tree about 2.8 tall; the trunk starts a little below
# the ground so it never floats. Place it with scale 1 (World3D scales Kenney's trees, which
# are much smaller, by 2.3 or more).
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "interior"))
import kit  # noqa: E402

OUT_DEFAULT = os.path.abspath(os.path.join(HERE, "..", "..", "..", "godot", "assets", "nature"))

# -- shape -------------------------------------------------------------------------------
# The canopy is an egg whose widest part sits high and whose underside tucks in (see the
# header for why). The shell's radius is where the leaves start; their tips reach further.
ZC = 1.96          # height of the canopy's widest part
RX = 0.70          # horizontal radius of the shell the leaf bases sit on (tips reach ~0.25 further)
RZ_TOP = 0.74      # vertical radius above the widest part
RZ_BOT = 0.90      # and below it
TAPER_TOP = 0.30   # how much the crown narrows towards the top
TAPER_BOT = 0.55   # and the underside towards the trunk
LOW_CUT = 0.60     # no leaves below this (of the underside's depth): hidden by the rest

# Leaves lie on the shell in staggered rings: each ring is offset by half a leaf from the
# one above it.
ROW = 0.19         # distance between rings, along the shell
SPACING = 0.19     # distance between leaves in a ring
CROWN_LEAVES = 5   # leaves in the rosette at the very top, the first ring
LIFT_TOP = 34.0    # degrees a leaf's tip is lifted off the shell, on the upper dome
LIFT_BOT = 22.0    # and on the underside, where less lift keeps the leaves from flaring out over the trunk
STACK = 0.08       # every other leaf in a ring sits this far out, so overlapping neighbours never touch
TRUNK_R = 0.28     # the trunk's radius above its root flare: stout, about a quarter of the canopy's width
LEAF_LEN = 0.47
LEAF_ASPECT = 0.72      # width / length: broad leaves
LEAF_CURL = 0.20        # tip droop, as a fraction of the length
LEAF_FOLD = 0.14        # edges lifted above the midrib, as a fraction of half the width
NORMAL_BLEND = 0.55     # 0 = each leaf's own normals, 1 = the canopy's

SEED = 7

# leaf colour by "light" f in 0..1 (sRGB), dark to light. Leaves face the sun more squarely
# than the house's walls, so in World3D they come out brighter than authored; LEAF_GAIN
# (linear) darkens the ramp until the lit tops stop clipping.
LEAF_GAIN = 0.50
LEAF_RAMP = [(0.00, (24, 104, 44)), (0.30, (52, 152, 44)), (0.62, (112, 208, 40)), (1.00, (178, 242, 52))]
CORE_COLOUR = (50, 112, 26)
EARTH_COLOUR = (122, 82, 50)

# the leaf atlas: GRID x GRID tiles of TILE px, PAD px of edge replicated around each leaf
GRID, TILE, PAD = 4, 128, 6
N_TILES = GRID * GRID


# -- colour and textures (procedural, fixed seed) ------------------------------------------
def srgb_to_lin(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(np.asarray(c, np.float32), 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def ramp_lin(f):
    """The leaf colour at light f, as linear RGB."""
    f = min(max(f, 0.0), 1.0)
    for (f0, c0), (f1, c1) in zip(LEAF_RAMP, LEAF_RAMP[1:]):
        if f <= f1:
            t = (f - f0) / (f1 - f0)
            a, b = srgb_to_lin(np.array(c0) / 255.0), srgb_to_lin(np.array(c1) / 255.0)
            return (a + (b - a) * t) * LEAF_GAIN
    return srgb_to_lin(np.array(LEAF_RAMP[-1][1]) / 255.0) * LEAF_GAIN


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def smooth01(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def save_image(name, rgb_array):
    """rgb_array: (h, w, 3) sRGB values in 0..1, row 0 = bottom (v = 0). Saved as a PNG the GLB embeds."""
    h, w, _ = rgb_array.shape
    img = bpy.data.images.new(name, w, h)
    px = np.concatenate([rgb_array, np.ones((h, w, 1), np.float32)], -1).astype(np.float32)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = os.path.join(kit._TMP, name + ".png")
    img.file_format = "PNG"
    img.save()
    return img.filepath_raw


def leaf_pattern(n):
    """One leaf as a multiplier on its colour, (n, n, 3): u across (0.5 = midrib), v from the
    base (0) to the tip (1). A lighter midrib, darker veins and rim, darker at the base."""
    v, u = np.mgrid[0:n, 0:n].astype(np.float32) / (n - 1)
    x = (u - 0.5) * 2
    ax = np.abs(x)
    lum = 0.80 + 0.14 * v + 0.07 * (1 - ax)
    rib = np.exp(-(x / 0.045) ** 2) * (1 - 0.55 * v)
    lum = lum + 0.14 * rib
    s = v - 0.55 * ax                                   # constant along a side vein
    phase = (s * 5.5) % 1.0
    vein = np.exp(-((phase - 0.5) / 0.06) ** 2) * smoothstep(0.07, 0.22, ax) * (1 - smoothstep(0.62, 0.95, ax)) * (1 - 0.7 * v)
    lum = lum - 0.11 * vein
    lum = lum - 0.12 * smoothstep(0.78, 1.0, ax)        # a slightly darker rim
    lum = lum * (0.74 + 0.36 * v)                       # tucked under its neighbours at the base, lit at the tip
    return np.stack([lum, lum, lum * (0.93 + 0.07 * rib)], -1)    # the midrib reads a touch yellow


def leaf_atlas():
    """The leaf texture at every light level; returns the PNG's path. Tile k is light k / (N_TILES - 1)."""
    inner = TILE - 2 * PAD
    pat = leaf_pattern(inner)
    size = GRID * TILE
    atlas = np.zeros((size, size, 3), np.float32)
    for k in range(N_TILES):
        tile = lin_to_srgb(ramp_lin(k / (N_TILES - 1))[None, None, :] * pat)
        tile = np.pad(tile, ((PAD, PAD), (PAD, PAD), (0, 0)), mode="edge")      # no bleeding between tiles
        col, row = k % GRID, k // GRID
        atlas[row * TILE:(row + 1) * TILE, col * TILE:(col + 1) * TILE] = tile
    return save_image("leaf_atlas", atlas)


def atlas_uv(tile, u, v):
    """The atlas coordinate of a point (u across, v along) of a leaf in tile `tile`."""
    col, row = tile % GRID, tile // GRID
    inner = TILE - 2 * PAD
    return ((col * TILE + PAD + u * inner) / (GRID * TILE), (row * TILE + PAD + v * inner) / (GRID * TILE))


def bark_texture(n=256):
    """Bark: u wraps around the trunk (periodic, so no seam), v runs up it. Vertical ridges
    and crevices, a grainy fine layer, and one knot. Returns the PNG's path."""
    rng = np.random.default_rng(SEED)
    v, u = np.mgrid[0:n, 0:n].astype(np.float32) / n
    t = np.zeros((n, n), np.float32)
    for k, a in ((3, 1.0), (5, 0.8), (8, 0.6), (13, 0.4), (21, 0.25)):
        ph, ph2 = rng.uniform(0, 1, 2).tolist()
        m = int(rng.integers(1, 4))
        t += a * np.sin(2 * np.pi * (k * u + ph + 0.12 * np.sin(2 * np.pi * (m * v + ph2))))
    t = (t - t.min()) / (t.max() - t.min())
    grain = rng.normal(0, 1, (n, n)).astype(np.float32)
    for _ in range(2):                                  # smear the grain up the trunk
        grain = (grain * 2 + np.roll(grain, 1, 0) + np.roll(grain, -1, 0)) / 4
    grain = grain / (grain.std() * 6)
    t = np.clip((t - 0.5) * 1.35 + 0.5 + grain, 0, 1)   # contrast: deeper crevices
    # a knot: a dark ring around a dark hollow, squashed along the trunk
    du = (u - 0.30 + 0.5) % 1.0 - 0.5
    d = np.sqrt((du / 0.075) ** 2 + ((v - 0.34) / 0.10) ** 2)
    t = t * (1 - 0.55 * np.exp(-(d - 0.9) ** 2 / 0.12)) * (1 - 0.35 * np.exp(-(d / 0.5) ** 2))
    dark, light = np.array([88, 54, 34]) / 255.0, np.array([178, 122, 74]) / 255.0
    return save_image("bark", np.clip(dark + (light - dark) * t[..., None], 0, 1))


# -- mesh helpers ------------------------------------------------------------------------
def new_bm():
    bm = bmesh.new()
    return bm, bm.loops.layers.uv.new("UVMap")


def finish(name, bm, mat, normals=None):
    """bmesh -> a smooth-shaded object with one material; `normals` (one per vertex) as custom normals."""
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    if normals is not None:
        me.normals_split_custom_set_from_vertices([tuple(n) for n in normals])
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def welded_normals(me):
    """Smooth vertex normals that agree across UV seams (vertices at the same position)."""
    acc = {}
    for p in me.polygons:
        for vi in p.vertices:
            key = tuple(round(c, 4) for c in me.vertices[vi].co)
            acc[key] = acc.get(key, Vector()) + p.normal * p.area
    return [acc[tuple(round(c, 4) for c in v.co)].normalized() for v in me.vertices]


# -- canopy ------------------------------------------------------------------------------
def egg(d, s=1.0):
    """A point on the egg-shaped shell of relative size s, for unit direction d."""
    x, y, z = d
    zr = RZ_TOP if z > 0 else RZ_BOT
    k = TAPER_TOP if z > 0 else TAPER_BOT
    taper = 1 - k * (0.65 * abs(z) + 0.35 * z * z)
    return Vector((RX * taper * x * s, RX * taper * y * s, ZC + zr * z * s))


def canopy_normal(p):
    """The canopy's own normal at a point: an ellipsoid's, from the egg's middle."""
    q = p - Vector((0, 0, ZC))
    zr = RZ_TOP if q.z > 0 else RZ_BOT
    return Vector((q.x / RX ** 2, q.y / RX ** 2, q.z / zr ** 2)).normalized()


# a leaf is a fan of five stations along its length; (t along, half-width as a fraction of the max)
STATIONS = [(0.0, 0.0), (0.20, 0.82), (0.48, 1.0), (0.77, 0.66), (1.0, 0.0)]


def add_leaf(bm, uv_l, base, axis, face, length, width, tile):
    """One leaf starting at `base`, growing along `axis`, its upper face towards `face`,
    textured from atlas tile `tile`."""
    y = axis.normalized()
    z = (face - y * face.dot(y)).normalized()
    x = y.cross(z)
    rows = []
    for t, wf in STATIONS:
        hw = wf * width / 2
        row = []
        for s in ((0,) if wf == 0 else (-1, 0, 1)):
            droop = -LEAF_CURL * length * t * t
            lift = LEAF_FOLD * abs(s) * hw
            vert = bm.verts.new(base + x * (s * hw) + y * (t * length) + z * (droop + lift))
            row.append((vert, atlas_uv(tile, 0.5 + 0.5 * s, t)))
        rows.append(row)

    def face_of(*items):
        f = bm.faces.new([it[0] for it in items])
        for loop, it in zip(f.loops, items):
            loop[uv_l].uv = it[1]
        f.smooth = True

    b, (l1, m1, r1), (l2, m2, r2), (l3, m3, r3), tip = rows[0][0], rows[1], rows[2], rows[3], rows[4][0]
    face_of(b, r1, m1), face_of(b, m1, l1)
    for (la, ma, ra), (lb, mb, rb) in (((l1, m1, r1), (l2, m2, r2)), ((l2, m2, r2), (l3, m3, r3))):
        face_of(ra, rb, mb, ma)
        face_of(ma, mb, lb, la)
    face_of(r3, tip, m3), face_of(m3, tip, l3)


def direction(phi, theta):
    return (math.sin(phi) * math.cos(theta), math.sin(phi) * math.sin(theta), math.cos(phi))


def shell_frame(phi, theta):
    """The shell at polar angle phi (0 = the top) and azimuth theta: its point, the unit
    vector down the slope along the meridian, and the outward normal."""
    e = 1e-3
    m = (egg(direction(phi + e, theta)) - egg(direction(phi - e, theta))).normalized()
    t = (egg(direction(phi, theta + e)) - egg(direction(phi, theta - e))).normalized()
    return egg(direction(phi, theta)), m, m.cross(t)


def build_leaves(mat):
    rng = random.Random(SEED)
    bm, uv_l = new_bm()
    z_lo, z_hi = ZC - RZ_BOT, ZC + RZ_TOP

    def leaf(base, m, n, lift, size, light, tilt_noise=0.0, raise_by=0.0):
        base = base + n * raise_by
        ang = math.radians(lift) + tilt_noise
        axis = m * math.cos(ang) + n * math.sin(ang)
        face = (Matrix.Rotation(rng.gauss(0, 0.05), 3, axis.normalized()) @ n).normalized()
        h = (base.z - z_lo) / (z_hi - z_lo)
        f = 0.02 + 0.74 * max(h, 0) ** 1.1 + light + rng.gauss(0, 0.07)
        tile = int(round(min(max(f, 0.0), 1.0) * (N_TILES - 1)))
        add_leaf(bm, uv_l, base, axis, face, LEAF_LEN * size, LEAF_LEN * LEAF_ASPECT * size, tile)

    # the first ring is the rosette at the very top: small leaves that start at the pole and
    # spread outward; the rings below it follow at the usual spacing
    top = egg((0, 0, 1))
    off = rng.uniform(0, math.tau)
    for k in range(CROWN_LEAVES):
        th = off + math.tau * k / CROWN_LEAVES
        m = Vector((math.cos(th), math.sin(th), 0))
        leaf(top + m * 0.04 - Vector((0, 0, 0.02)), m, Vector((0, 0, 1)), LIFT_TOP, 0.8, 0.05)

    # rings of leaves down the shell, evenly spaced along the meridian
    phis = np.linspace(0, math.acos(-LOW_CUT), 800)
    pts = [egg(direction(ph, 0.0)) for ph in phis]
    arc = np.concatenate([[0], np.cumsum([(b - a).length for a, b in zip(pts, pts[1:])])])
    j = 0
    while ROW * (j + 1) < arc[-1]:
        phi = float(np.interp(ROW * (j + 1), arc, phis))
        r = egg(direction(phi, 0.0)).xy.length
        count = max(CROWN_LEAVES, round(math.tau * r / SPACING))
        count += count % 2                           # an even count, so the alternation closes up
        for i in range(count):
            th = math.tau * (i + 0.5 * (j % 2) + rng.gauss(0, 0.08)) / count
            base, m, n = shell_frame(phi, th)
            zrel = (base.z - ZC) / (RZ_TOP if base.z > ZC else RZ_BOT)
            lift = LIFT_BOT + (LIFT_TOP - LIFT_BOT) * smooth01((zrel + 0.1) / 0.7)
            size = rng.uniform(0.92, 1.1) * (0.85 if r < 0.3 else 1.0)
            if zrel < 0:                             # the rings shrink towards the trunk: so do the leaves
                size *= min(1.0, (r + 0.1) / 0.5)
            leaf(base, m, n, lift, size, 0.0, rng.gauss(0, 0.04), STACK if i % 2 else 0.0)
        j += 1
    # vertex normals: each leaf's own smooth normal, pulled towards the canopy's
    tmp = bpy.data.meshes.new("leaves_tmp")
    bm.to_mesh(tmp)
    tmp.update()
    normals = [(v.normal * (1 - NORMAL_BLEND) + canopy_normal(v.co) * NORMAL_BLEND).normalized() for v in tmp.vertices]
    bpy.data.meshes.remove(tmp)
    return finish("leaves", bm, mat, normals)


def build_core(mat):
    """A dark closed blob inside the leaves, so gaps show deep green instead of sky. Built by
    hand (bmesh's own sphere comes out in an unstable order, and a rebuild should be the same)."""
    bm = bmesh.new()
    nu, nv = 14, 9

    def at(theta, phi):
        return egg(direction(phi, theta), 0.70)

    top, bottom = bm.verts.new(at(0, 0)), bm.verts.new(at(0, math.pi))
    rings = [[bm.verts.new(at(math.tau * i / nu, math.pi * j / nv)) for i in range(nu)] for j in range(1, nv)]
    for i in range(nu):
        k = (i + 1) % nu
        bm.faces.new((top, rings[0][i], rings[0][k]))
        for a, b in zip(rings, rings[1:]):
            bm.faces.new((a[i], b[i], b[k], a[k]))
        bm.faces.new((bottom, rings[-1][k], rings[-1][i]))
    return finish("core", bm, mat)


# -- trunk and ground ----------------------------------------------------------------------
def trunk_radius(theta, z, phase):
    base = TRUNK_R + 0.10 * math.exp(-max(z, 0) / 0.18)
    lobes = (0.5 + 0.5 * math.cos(5 * (theta - phase))) ** 3
    return base * (1 + 0.75 * lobes * math.exp(-max(z, 0) / 0.22)) * (1 - 0.10 * smooth01((z - 0.7) / 0.6))


def build_trunk(mat):
    bm, uv_l = new_bm()
    heights = [-0.06, 0.0, 0.07, 0.16, 0.30, 0.48, 0.72, 1.0, 1.3, 1.6]
    segs, phase = 16, 0.4
    rings = []
    for z in heights:
        ring = []
        for k in range(segs + 1):                     # the first and last share a position: a UV seam
            th = math.tau * (k % segs) / segs
            r = trunk_radius(th, z, phase)
            ring.append((bm.verts.new((r * math.cos(th), r * math.sin(th), z)), (k / segs, z * 0.8)))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for k in range(segs):
            items = (a[k], a[k + 1], b[k + 1], b[k])
            f = bm.faces.new([it[0] for it in items])
            for loop, it in zip(f.loops, items):
                loop[uv_l].uv = it[1]
            f.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    tmp = bpy.data.meshes.new("trunk_tmp")
    bm.to_mesh(tmp)
    tmp.update()
    normals = welded_normals(tmp)
    bpy.data.meshes.remove(tmp)
    return finish("trunk", bm, mat, normals)


def build_earth(mat):
    """A flat, irregular patch of bare earth around the trunk, just above the ground."""
    rng = random.Random(SEED + 1)
    bm = bmesh.new()
    n = 16
    pts = []
    for i in range(n):
        th = math.tau * i / n
        r = 0.44 * (1 + 0.14 * math.sin(3 * th + 1.0) + rng.uniform(-0.07, 0.07))
        pts.append(bm.verts.new((r * 1.06 * math.cos(th), r * 0.94 * math.sin(th), 0.02)))
    bm.faces.new(pts)                                  # counter-clockwise from above: faces up
    bmesh.ops.triangulate(bm, faces=bm.faces)          # no n-gons in the export
    return finish("earth", bm, mat)


# -- build --------------------------------------------------------------------------------
def main():
    out, blend = kit.cli()
    if not any(not a.startswith("--") for a in (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])):
        out = OUT_DEFAULT                              # no output directory given
        os.makedirs(out, exist_ok=True)
    kit.reset()

    leaf_mat = kit.material("leaf", tex=leaf_atlas(), rough=0.7, double_sided=True)
    bark_mat = kit.material("bark", tex=bark_texture(), rough=0.9)
    core_mat = kit.material("canopy_core", base=CORE_COLOUR, rough=0.95)
    earth_mat = kit.material("earth", base=EARTH_COLOUR, rough=1.0)

    parts = [build_leaves(leaf_mat), build_trunk(bark_mat), build_core(core_mat), build_earth(earth_mat)]
    tree = kit.join(parts, "tree")
    kit.export([tree], "tree", out=out, blend=blend)


main()
