# A round, leafy tree for the 3D layer, built entirely from code:
#
#   blender -b --factory-startup -P tools/blender/nature/tree.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/nature/tree.glb and tree_b.glb (then run `make godot` to import them).
# They are two looks of the same tree (see STYLES): A, and the calmer, more regular B.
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
# shows its flared base, up to about 0.15 above the ground; tools/blender/nature/check_tree.py measures that
# and the tidiness of the leaves.
#
# How it is made:
#   - Leaves: 12 triangles each (folded along the midrib, drooping at the tip), scattered over
#     an egg-shaped shell in loose rings, with a cluster at the crown. Each leaf gets a random
#     direction (turning furthest at the crown, where "down the slope" means little), lift,
#     size, tilt and height above the shell, and is tested against the leaves already placed:
#     one that would cut through or touch another is rolled again, calmer and smaller each
#     time, and dropped if nothing fits. So the crown looks natural, not a regular rosette,
#     and no two leaves intersect.
#   - Gaps: a last pass looks at the canopy by ray from the game camera and a ring of other
#     views, and tucks extra leaves in under the outer ones wherever the dark core or the sky
#     shows through (check_tree.py counts what is left: well under 1%). They sit a little
#     deeper than the rest and are shaded darker, so they read as depth, not as clutter.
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
# canopy is about 2.1 across and the tree about 2.4 tall; the trunk starts a little below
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
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "interior"))
import kit  # noqa: E402

OUT_DEFAULT = os.path.abspath(os.path.join(HERE, "..", "..", "..", "godot", "assets", "nature"))

# -- shape -------------------------------------------------------------------------------
# The canopy is an egg whose widest part sits high and whose underside tucks in (see the
# header for why). The shell's radius is where the leaves start; their tips reach further.
ZC = 1.40          # height of the canopy's widest part
RX = 0.70          # horizontal radius of the shell the leaf bases sit on (tips reach ~0.25 further)
RZ_TOP = 0.74      # vertical radius above the widest part
RZ_BOT = 0.90      # and below it
TAPER_TOP = 0.30   # how much the crown narrows towards the top
TAPER_BOT = 0.55   # and the underside towards the trunk
LOW_CUT = 0.60     # no leaves below this (of the underside's depth): hidden by the rest

# Leaves are scattered over the shell in loose rings, then each one is rolled for a random
# direction, lift, size and height above the shell. A leaf that would cut through one that is
# already there is rolled again, calmer and smaller each time, and dropped if nothing fits.
# More randomness (YAW_*, POS_JITTER, ...) looks more natural but drops more leaves; the
# ROW / SPACING values leave enough of them to cover the core.
ROW = 0.17         # distance between rings, along the shell
SPACING = 0.17     # distance between leaves in a ring
CROWN_MIN, CROWN_MAX = 5, 7   # leaves in the cluster at the very top
LIFT_TOP = 34.0    # degrees a leaf's tip is lifted off the shell, on the upper dome
LIFT_BOT = 22.0    # and on the underside, where less lift keeps the leaves from flaring out over the trunk
YAW_JITTER = 0.34  # radians (sd): how far a leaf may turn away from straight down the slope
YAW_MAX = 0.75     # and the most it may turn
YAW_TOP = 2.5      # near the crown "down the slope" means little, so leaves turn this many times further
LIFT_JITTER = 6.0  # degrees (sd) added to the lift
ROLL_JITTER = 0.22 # radians (sd): leaves tilt sideways a little
POS_JITTER = 0.32  # sd of the position, as a fraction of the spacing, along and between rings
RAISE_MAX = 0.13   # a leaf sits up to this far above the shell
SIZE_RANGE = (0.82, 1.2)      # leaf size, relative to LEAF_LEN
STRAY = 0.08       # chance that a leaf on the upper dome sticks out further than its neighbours
GAP = 0.02         # overlapping leaves are kept at least this far apart (no z-fighting)
TRIES = 30         # how many times a leaf is rolled before it is dropped
CORE_SCALE = 0.82  # the dark core inside the leaves, relative to the shell
FILL_PASSES = 4    # rounds of looking for uncovered spots and tucking leaves into them
FILL_STEP = 0.11   # how finely the canopy is searched for them
FILL_DEPTH = (0.84, 1.0)   # fill leaves sit this deep (relative to the shell), mostly out of sight
TRUNK_R = 0.28     # the trunk's radius above its root flare: stout, about a quarter of the canopy's width
LEAF_LEN = 0.47
LEAF_ASPECT = 0.72      # width / length: broad leaves
LEAF_CURL = 0.20        # tip droop, as a fraction of the length
LEAF_FOLD = 0.14        # edges lifted above the midrib, as a fraction of half the width
NORMAL_BLEND = 0.55     # 0 = each leaf's own normals, 1 = the canopy's

SEED = 7

# Named looks. "a" is the base settings above; each style overrides some of them. Both are
# built by default: A to tree.glb, the calmer B to tree_b.glb. (--style a|b builds just one.)
STYLES = {
    "a": {},
    "b": dict(YAW_JITTER=0.2, YAW_MAX=0.5, YAW_TOP=1.8, POS_JITTER=0.2, LIFT_JITTER=3.5,
              ROLL_JITTER=0.12, RAISE_MAX=0.10, STRAY=0.03),
}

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


# the vertices of a leaf, in order: (side -1..1, t along the leaf, half-width fraction)
LEAF_VERTS = [(side, t, wf) for t, wf in STATIONS for side in ((0,) if wf == 0 else (-1, 0, 1))]
# and its faces (indices into LEAF_VERTS): 12 triangles, as 2 tris + 4 quads + 2 tris
LEAF_FACES = [(0, 3, 2), (0, 2, 1), (3, 6, 5, 2), (2, 5, 4, 1), (6, 9, 8, 5), (5, 8, 7, 4), (9, 10, 8), (8, 10, 7)]


def leaf_points(base, axis, face, length, width):
    """The vertices of one leaf starting at `base`, growing along `axis`, its upper face towards
    `face`; and the direction that upper face points in."""
    y = axis.normalized()
    z = (face - y * face.dot(y)).normalized()
    x = y.cross(z)
    pts = []
    for side, t, wf in LEAF_VERTS:
        hw = wf * width / 2
        droop = -LEAF_CURL * length * t * t
        lift = LEAF_FOLD * abs(side) * hw
        pts.append(base + x * (side * hw) + y * (t * length) + z * (droop + lift))
    return pts, z


def add_leaf(bm, uv_l, pts, tile):
    """Adds a leaf made by leaf_points, textured from atlas tile `tile`."""
    verts = [bm.verts.new(p) for p in pts]
    for idx in LEAF_FACES:
        f = bm.faces.new([verts[i] for i in idx])
        for loop, i in zip(f.loops, idx):
            side, t, _ = LEAF_VERTS[i]
            loop[uv_l].uv = atlas_uv(tile, 0.5 + 0.5 * side, t)
        f.smooth = True


class LeafPacker:
    """Remembers the leaves placed so far, to tell whether a new one would cut through them."""

    def __init__(self):
        self.verts, self.polys, self.bvh = [], [], None

    def fits(self, pts, up):
        """True if the leaf neither touches nor comes within GAP of any leaf placed so far."""
        if self.bvh is None:
            return True
        for off in (0.0, GAP, -GAP):
            moved = [p + up * off for p in pts]
            if self.bvh.overlap(BVHTree.FromPolygons(moved, LEAF_FACES)):
                return False
        return True

    def add(self, pts):
        n = len(self.verts)
        self.verts.extend(tuple(p) for p in pts)
        self.polys.extend(tuple(n + i for i in f) for f in LEAF_FACES)
        self.bvh = BVHTree.FromPolygons(self.verts, self.polys)


def direction(phi, theta):
    return (math.sin(phi) * math.cos(theta), math.sin(phi) * math.sin(theta), math.cos(phi))


def shell_frame(phi, theta):
    """The shell at polar angle phi (0 = the top) and azimuth theta: its point, the unit
    vector down the slope along the meridian, and the outward normal."""
    e = 1e-3
    m = (egg(direction(phi + e, theta)) - egg(direction(phi - e, theta))).normalized()
    t = (egg(direction(phi, theta + e)) - egg(direction(phi, theta - e))).normalized()
    return egg(direction(phi, theta)), m, m.cross(t)


def build_leaves(mat, core):
    rng = random.Random(SEED)
    bm, uv_l = new_bm()
    packer = LeafPacker()
    z_lo, z_hi = ZC - RZ_BOT, ZC + RZ_TOP
    stats = {"placed": 0, "retried": 0, "dropped": 0, "filled": 0, "unfilled": 0}

    def place(make, light=0.0, raise_max=RAISE_MAX, tag=""):
        """Rolls a leaf until it fits. make(calm) gives (base, m, n, lift, size): a point on the
        shell, the way down the slope, the way out, the lift in degrees and the size; calm goes
        from 1 (anything goes) towards 0 (the plain, regular leaf) with every failed try."""
        for attempt in range(TRIES):
            calm = 1.0 - attempt / TRIES
            base, m, n, lift, size = make(calm)
            size *= 0.6 + 0.4 * calm                 # a leaf that is hard to fit gets smaller
            wide = 1 + (YAW_TOP - 1) * smooth01((base.z - ZC) / RZ_TOP / 0.5 - 0.9)   # 1 below, YAW_TOP at the crown
            yaw = max(-YAW_MAX * wide, min(YAW_MAX * wide, rng.gauss(0, YAW_JITTER * wide))) * calm
            m = Matrix.Rotation(yaw, 3, n) @ m
            ang = math.radians(lift + rng.gauss(0, LIFT_JITTER) * calm)
            axis = m * math.cos(ang) + n * math.sin(ang)
            face = (Matrix.Rotation(rng.gauss(0, ROLL_JITTER) * calm, 3, axis.normalized()) @ n).normalized()
            base = base + n * rng.uniform(0, raise_max)
            pts, up = leaf_points(base, axis, face, LEAF_LEN * size, LEAF_LEN * LEAF_ASPECT * size)
            if not packer.fits(pts, up):
                continue
            h = (base.z - z_lo) / (z_hi - z_lo)
            f = 0.02 + 0.74 * max(h, 0) ** 1.1 + light + rng.gauss(0, 0.09)
            add_leaf(bm, uv_l, pts, int(round(min(max(f, 0.0), 1.0) * (N_TILES - 1))))
            packer.add(pts)
            stats["filled" if tag else "placed"] += 1
            stats["retried"] += attempt > 0 and not tag
            return True
        stats["unfilled" if tag else "dropped"] += 1
        return False

    # the cluster at the very top: small leaves that start around the pole and spread outward,
    # in random directions, not an even rosette
    top = egg((0, 0, 1))
    for _ in range(rng.randint(CROWN_MIN, CROWN_MAX)):
        def crown(calm):
            th = rng.uniform(0, math.tau)
            m = Vector((math.cos(th), math.sin(th), 0))
            return (top + m * rng.uniform(0.0, 0.10) - Vector((0, 0, 0.02)), m, Vector((0, 0, 1)),
                    rng.uniform(18, 46), rng.uniform(0.62, 0.95))
        place(crown, 0.05)

    # loose rings of leaves down the shell, spaced along the meridian
    phis = np.linspace(0, math.acos(-LOW_CUT), 800)
    pts = [egg(direction(ph, 0.0)) for ph in phis]
    arc = np.concatenate([[0], np.cumsum([(b - a).length for a, b in zip(pts, pts[1:])])])
    j = 0
    while ROW * (j + 1) < arc[-1]:
        row_arc = ROW * (j + 1)
        r = egg(direction(float(np.interp(row_arc, arc, phis)), 0.0)).xy.length
        count = max(CROWN_MIN, round(math.tau * r / SPACING))
        for i in range(count):
            def ring(calm):
                a = min(max(row_arc + rng.gauss(0, POS_JITTER * ROW) * calm, 0.0), arc[-1])
                th = math.tau * (i + 0.5 * (j % 2) + rng.gauss(0, POS_JITTER) * calm) / count
                phi = float(np.interp(a, arc, phis))
                base, m, n = shell_frame(phi, th)
                zrel = (base.z - ZC) / (RZ_TOP if base.z > ZC else RZ_BOT)
                lift = LIFT_BOT + (LIFT_TOP - LIFT_BOT) * smooth01((zrel + 0.1) / 0.7)
                size = rng.uniform(*SIZE_RANGE) * (0.85 if base.xy.length < 0.3 else 1.0)
                if zrel < 0:                         # the rings shrink towards the trunk: so do the leaves
                    size *= min(1.0, (base.xy.length + 0.1) / 0.5)
                elif zrel > 0.1 and rng.random() < STRAY * calm:
                    lift += rng.uniform(10, 22)      # one that sticks out
                    size *= 1.1
                return base, m, n, lift, size
            place(ring)
        j += 1

    # Look for spots where the core or the sky shows through, from the game camera and a ring of
    # other views, and tuck an extra leaf in under the outer ones.
    cme = core.data
    core_bvh = BVHTree.FromPolygons([tuple(v.co) for v in cme.vertices], [tuple(q.vertices) for q in cme.polygons])
    views = [Vector((math.sin(a) * math.cos(pt), -math.cos(a) * math.cos(pt), math.sin(pt)))
             for pt in (math.radians(60), math.radians(35)) for a in np.linspace(0, math.tau, 8, endpoint=False)]
    views.append(Vector((0, 0, 1)))

    def uncovered(q, n):
        for v in views:
            if n.dot(v) < 0.3:
                continue
            o = q + v * 1.5
            leaf_hit, core_hit = packer.bvh.ray_cast(o, -v), core_bvh.ray_cast(o, -v)
            if leaf_hit[0] is None or (core_hit[0] is not None and core_hit[3] < leaf_hit[3]):
                return True
        return False

    centre = Vector((0, 0, ZC))
    for _ in range(FILL_PASSES):
        before = stats["filled"]
        for phi in [0.0] + list(np.arange(FILL_STEP, math.acos(-LOW_CUT), FILL_STEP)):
            count = max(1, round(math.tau * egg(direction(phi, 0.0)).xy.length / FILL_STEP)) if phi else 1
            for i in range(count):
                th = math.tau * (i + rng.random()) / count
                q, _, n = shell_frame(phi, th)
                if not uncovered(q, n):
                    continue

                def fill(calm):
                    base, m, n = shell_frame(phi + rng.gauss(0, 0.05), th + rng.gauss(0, 0.06))
                    base = centre + (base - centre) * rng.uniform(*FILL_DEPTH) - m * rng.uniform(0.0, 0.2)
                    return base, m, n, rng.uniform(LIFT_BOT, LIFT_TOP), rng.uniform(0.7, 1.0)
                place(fill, -0.08, 0.0, "fill")
        if stats["filled"] == before:
            break
    print(f"leaves: {stats['placed']} placed ({stats['retried']} after a re-roll), {stats['dropped']} dropped; "
          f"{stats['filled']} more tucked into gaps ({stats['unfilled']} gaps left)")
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
        return egg(direction(phi, theta), CORE_SCALE)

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
    return base * (1 + 0.75 * lobes * math.exp(-max(z, 0) / 0.22)) * (1 - 0.10 * smooth01((z - 0.45) / 0.45))


def build_trunk(mat):
    bm, uv_l = new_bm()
    heights = [-0.06, 0.0, 0.07, 0.16, 0.28, 0.42, 0.58, 0.76, 0.94, 1.1]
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
def build(style, out, blend):
    for k in {k for st in STYLES.values() for k in st}:       # back to the base settings first
        globals()[k] = BASE[k]
    globals().update(STYLES[style])
    kit.reset()

    leaf_mat = kit.material("leaf", tex=leaf_atlas(), rough=0.7, double_sided=True)
    bark_mat = kit.material("bark", tex=bark_texture(), rough=0.9)
    core_mat = kit.material("canopy_core", base=CORE_COLOUR, rough=0.95)
    earth_mat = kit.material("earth", base=EARTH_COLOUR, rough=1.0)

    core = build_core(core_mat)
    parts = [build_leaves(leaf_mat, core), build_trunk(bark_mat), core, build_earth(earth_mat)]
    name = "tree" if style == "a" else "tree_" + style
    tree = kit.join(parts, name)
    kit.export([tree], name, out=out, blend=blend)


BASE = {k: globals()[k] for st in STYLES.values() for k in st}


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    style = "all"
    if "--style" in args:
        i = args.index("--style")
        style = args[i + 1]
        del sys.argv[sys.argv.index("--") + 1 + i:sys.argv.index("--") + 3 + i]
        args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out, blend = kit.cli()
    if not any(not a.startswith("--") for a in args):
        out = OUT_DEFAULT                              # no output directory given
        os.makedirs(out, exist_ok=True)
    for st in (STYLES if style == "all" else [style]):
        build(st, out, blend if style != "all" else None)


main()
