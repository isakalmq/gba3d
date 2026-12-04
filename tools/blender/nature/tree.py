# A round, leafy tree for the 3D layer, built entirely from code:
#
#   blender -b --factory-startup -P tools/blender/nature/tree.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/nature/tree.glb (then run `make godot` to import it).
# tools/blender/interior/preview.py renders it for review:
#
#   blender -b --factory-startup -P tools/blender/interior/preview.py -- godot/assets/nature/tree.glb /tmp/tree
#
# The look is a stylised, glossy tree: a bell-shaped dome of broad overlapping leaves laid
# like shingles (yellow-green on top, deeper green low down and inside), over a dark core
# so the gaps between leaves read as depth, on a short, thick trunk with flared roots that
# stands on a patch of bare earth. Tested with Blender 4.5 LTS and Godot 4.7.
#
# How it is made:
#   - Leaves: 12 triangles each (folded along the midrib, drooping at the tip), scattered
#     over two egg-shaped shells; about 5k triangles for the whole tree. The leaves follow
#     the canopy's normal on the upper dome (a rosette at the crown) and hang on the lower
#     half.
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
# canopy is about 2.2 across and the tree about 2.6 tall; the trunk starts a little below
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
# The canopy is an egg: wider and fuller below its middle, tapering to a rounded crown.
ZC = 1.48          # height of the canopy's middle
RX = 0.80          # horizontal radius of the outer shell (leaf bases; the tips reach ~0.25 further)
RZ_TOP = 0.70      # vertical radius above the middle
RZ_BOT = 0.62      # and below it
TAPER = 0.42       # how much the crown narrows towards the top (a bell, not a ball)

N_OUTER = 300      # leaves on the outer shell
N_MID = 110        # leaves on the inner shell, filling gaps
N_CROWN = 7        # a rosette of leaves on top, covering the middle of the crown
MID_SCALE = 0.80   # inner shell size relative to the outer
LEAF_LEN = 0.45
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
def egg(d, s):
    """A point and outward normal on the egg-shaped shell of relative size s, for unit direction d."""
    x, y, z = d
    zr = RZ_TOP if z > 0 else RZ_BOT
    taper = 1 - TAPER * (0.65 * max(z, 0.0) + 0.35 * max(z, 0.0) ** 2)
    p = Vector((RX * taper * x * s, RX * taper * y * s, ZC + zr * z * s))
    n = Vector((x / RX, y / RX, z / zr)).normalized()
    return p, n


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


def build_leaves(mat):
    rng = random.Random(SEED)
    bm, uv_l = new_bm()
    z_lo, z_hi = ZC - RZ_BOT, ZC + RZ_TOP
    golden = math.pi * (3 - math.sqrt(5))
    for shell, (count, s) in enumerate(((N_OUTER, 1.0), (N_MID, MID_SCALE))):
        for i in range(count):
            # an even spread of directions over the sphere (golden spiral), nudged
            zz = 1 - 2 * (i + 0.5) / count
            if zz < -0.88:                       # the underside, hidden by the canopy itself
                continue
            r = math.sqrt(1 - zz * zz)
            th = i * golden + shell * 1.3
            d = Vector((r * math.cos(th), r * math.sin(th), zz))
            d = (d + Vector((rng.gauss(0, 0.09), rng.gauss(0, 0.09), rng.gauss(0, 0.09)))).normalized()
            p, n = egg(d, s)
            # growth direction: leaves lie down the slope like shingles, lifted off the surface
            # a little, so the camera (60 degrees down) sees their broad faces; at the flat
            # crown they spread out in all directions
            g = Vector((0, 0, -1))
            slope = g - n * g.dot(n)
            tang = n.cross(Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1)))).normalized()
            flat = 1.0 - min(slope.length, 1.0)          # 1 at the crown, 0 on the sides
            axis = n * 0.55 + slope * 0.85 + tang * (rng.uniform(0.08, 0.25) + 0.55 * flat)
            # the upper face looks outward, rolled a little
            ay = axis.normalized()
            face = n - ay * n.dot(ay)
            face = (Matrix.Rotation(rng.gauss(0, 0.12), 3, ay) @ face).normalized()
            size = rng.uniform(0.9, 1.12) * (1.0 if shell == 0 else 0.95)
            # light: from height, more on the outer shell, with scatter; no direction, so the
            # tree reads the same whichever way World3D turns it
            h = (p.z - z_lo) / (z_hi - z_lo)
            light = 0.02 + 0.74 * max(h, 0) ** 1.1 + (0.16 if shell == 0 else -0.04) + rng.gauss(0, 0.08)
            tile = int(round(min(max(light, 0.0), 1.0) * (N_TILES - 1)))
            add_leaf(bm, uv_l, p, axis, face, LEAF_LEN * size, LEAF_LEN * LEAF_ASPECT * size, tile)
    # the crown: the leaves above splay outward and would leave the core showing in the middle,
    # so a rosette of leaves lies over it, rising a little towards their tips
    z_top = ZC + RZ_TOP - 0.03
    for k in range(N_CROWN):
        a = math.tau * k / N_CROWN + rng.uniform(-0.2, 0.2)
        tilt = math.radians(rng.uniform(18, 32))
        axis = Vector((math.cos(a) * math.cos(tilt), math.sin(a) * math.cos(tilt), math.sin(tilt)))
        base = Vector((0.06 * math.cos(a), 0.06 * math.sin(a), z_top))
        up = Vector((0, 0, 1))
        face = (up - axis * up.dot(axis)).normalized()
        size = rng.uniform(0.95, 1.08)
        tile = int(round(min(max(0.88 + rng.gauss(0, 0.05), 0.0), 1.0) * (N_TILES - 1)))
        add_leaf(bm, uv_l, base, axis, face, LEAF_LEN * size, LEAF_LEN * LEAF_ASPECT * size, tile)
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
        return egg((math.sin(phi) * math.cos(theta), math.sin(phi) * math.sin(theta), math.cos(phi)), 0.70)[0]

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
    base = 0.20 + 0.10 * math.exp(-max(z, 0) / 0.18)
    lobes = (0.5 + 0.5 * math.cos(5 * (theta - phase))) ** 3
    return base * (1 + 0.75 * lobes * math.exp(-max(z, 0) / 0.22)) * (1 - 0.10 * smooth01((z - 0.7) / 0.6))


def build_trunk(mat):
    bm, uv_l = new_bm()
    heights = [-0.06, 0.0, 0.07, 0.16, 0.30, 0.48, 0.72, 1.0, 1.25]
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
