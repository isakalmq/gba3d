# The Hoenn tree of the General tileset (the primary tileset of most Hoenn towns and routes):
# the standard overworld tree, 72 of them in Petalburg City alone, and the border forest
# round every town. Built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/tree.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/tree.glb. The game draws it as a MultiMesh with hundreds of
# instances, so it is one mesh with one material and one 512 px texture (~2.7k triangles).
#
# The sprite (metatiles 1d4/1d5 over 1dc/1dd, 2 x 2 tiles): a rounded, slightly egg-shaped
# canopy, a little narrower at the top and widest in its lower middle, almost 2 tiles wide,
# coming down low so only a short grey-brown stub of trunk shows at the bottom middle. The
# canopy is made of many small rounded leaf clumps overlapping like scales in rows: bright
# yellow-green on the upper clumps (#b4ff83, #83c562), mid green (#398b31) and dark olive
# (#395200) on the lower and shaded ones. The teal patch round the base is a drawn-in shadow:
# the sun casts the real one.
#
# Built here as:
#   canopy  88 leaf clumps on an egg-shaped envelope (2.1 across, so neighbours on the 2 x 2
#           lattice of a forest just overlap; from 0.52 to 2.7 high, widest at 1.4), in
#           staggered rows like scales. Each clump is a low dome (27 triangles, with the exact
#           ellipsoid's normals so it shades round), slightly pointed at its lower lip and
#           tilted up a little, so the lip stands out over the row below like a shingle; its
#           upper rim is buried in a dark olive core (an egg 0.12 inside the envelope). Side
#           by side the clumps only just overlap, so the core shows as dark lines between
#           them, as the sprite's #395200 outlines round each scale (round the crown, where
#           the rows are short, they are wider so no holes open). No clumps on the underside
#           facing steeply down: the dark core shows there, as under a real tree.
#   trunk   a short stub 0.4 across, flared to 0.6 at the ground, rising into the core; about
#           0.55 of it shows under the leaves (from the game camera, mostly hidden).
#
# Colour: the GBA's light-to-dark leaves are in the texture, not in vertex colours (Godot's
# glTF import doesn't use COLOR_0 as albedo on a textured material). The texture is an atlas
# of 4 x 4 cells drawn here from textures/leaves_round.jpg (a shared, tileable foliage
# texture generated once by texgen.py, ~2 leaves across a clump's cap): 15 clump cells (five
# bands, three variants each) and one cell split between the core's dark leaves and the bark.
# A clump's dome maps onto a circle in its cell, its cap (the part that shows) on the inner
# 70%. The leaves are recoloured to the band's green, lightened at the top and darkened to
# dark olive towards the cap's edge and the lower lip: a dark outline round each scale (and
# the crevices, where no ambient occlusion reaches in Godot's Compatibility renderer). Each
# clump's band is picked by which way it faces, with a little noise: sky-facing clumps bright
# yellow-green (#b4ff83 / #83c562 highlights), then lighter and mid greens, the side and
# lower ones mid green #398b31 (lit mostly by the ambient light, so their albedo is lighter).
# The sun does the rest. Measured in Godot with World3D's light from the game's angle, fifth
# by fifth from the top, the canopy is within about 10 points of the sprite's share of bright
# (G > 190) and dark (G < 100) pixels, and of its mean colours.
#
# Origin: the base of the trunk, which stands between the two trunk tiles (the middle of the
# 2-tile trunk row); front towards -Y. Rotationally symmetric enough to be turned by 90
# degrees. Seeded, so it rebuilds identically.
import math
import os
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

# -- dimensions (tiles) ----------------------------------------------------------------------
TOP = 2.70            # the canopy's top (clump tops)
WIDE_Z = 1.40         # height of its widest part
R = 1.05              # its radius there: 2.1 across, so neighbours on the 2 x 2 lattice touch
BOT = 0.52            # the bottom of the envelope
UP_N, DN_N = 2.35, 2.0   # superellipse exponents of the upper and lower halves (>2: fuller)
CORE_IN = 0.12        # the core lies this far inside the envelope
CORE_SEG = 12
CORE_ROWS = 11        # points on the core's profile
ROW_STEP = 0.33       # rows of clumps, along the profile
CLUMP_STEP = 0.47     # clumps along a row
CLUMP_W = 0.54        # clump half-width / CLUMP_STEP (just over 0.5: neighbours barely overlap)
CLUMP_W_TOP = 0.74    # ... in the top rows round the crown, where the gaps would open widest
CLUMP_H = 0.72        # clump half-height above its centre / ROW_STEP
CLUMP_LOW = 1.25      # ... and below it, relative to above (a slightly pointed lower lip)
CLUMP_T = 0.20        # clump thickness (half), along its axis
TILT = math.radians(14)        # clumps face this much more upward than the envelope
LOWEST = math.radians(-66)     # no clumps where the envelope faces further down than this
MAX_SINK = 6          # a clump may sink up to 0.06 to bury its upper rim in the core
DOME_SEG = 9
DOME_RINGS = (math.radians(50), math.radians(110))   # polar angles of the dome's rings
TRUNK = [(0.30, 0.0), (0.23, 0.08), (0.20, 0.25), (0.185, 0.55), (0.17, 1.0)]   # (r, z)
TRUNK_SEG = 10
SEED = 7

# -- colours (sRGB as the GBA shows them; kit applies GAME_EXPOSURE) ----------------------------
# the clump bands, sky-facing to downward-facing; the lower ones get little sun, so they are
# lighter than the mid green (#398b31) they come out at
BANDS = [(170, 244, 124), (160, 238, 112), (100, 180, 74), (64, 160, 70), (84, 178, 78)]
# a clump's band is picked by which way it faces: the elevation of the envelope's normal there
BAND_E = [math.radians(e) for e in (60, 42, 24, 6)]
CORE_TOP, CORE_BOT = (36, 54, 4), (28, 40, 4)   # dark olive, as the sprite's #395200
BARK_DARK, BARK_LIGHT = (0x4c, 0x42, 0x3c), (0x96, 0x84, 0x80)   # round the sprite's #6a5a5a, #413931

ATLAS = 512           # the texture: 4 x 4 cells of 128 px
CELLS = 4
CELL = ATLAS // CELLS
MARGIN = 4 / CELL     # each cell's circle stays this far (in cell units) inside it
SRC_REGION = 2        # a cell shows 2 x 128 px of the 1024 px leaf texture
DETAIL = 0.55         # contrast of the leaf detail
DETAIL_SAT = 0.6      # how much of the leaves' own hue variation is kept
RIM_DARK = 0.80       # the clump's rim darkening (crevices)
# ... from and to these radii of the cell's circle, per band: the outlines are widest round
# the sky-facing clumps, as the sprite's dark lines are on its upper half
RIM = [(0.40, 0.62), (0.40, 0.62), (0.44, 0.66), (0.50, 0.72), (0.52, 0.74)]
LOW_DARK = 0.25       # extra darkening towards the clump's lower lip
TOP_LIGHT = 0.18      # and lightening of its top
CAP_UV = 0.70         # the dome's cap (to its first ring) spans this much of its cell's circle
RIM_FLOOR = 0.15      # the darkest the rim and lip get (dark olive, not black)


# -- the envelope --------------------------------------------------------------------------
def envelope(th):
    """(r, z) on the canopy's outer profile at polar angle th (0 top .. pi bottom)."""
    s, c = math.sin(th), math.cos(th)
    if c >= 0:
        return R * abs(s) ** (2 / UP_N), WIDE_Z + (TOP - WIDE_Z) * c ** (2 / UP_N)
    return R * abs(s) ** (2 / DN_N), WIDE_Z - (WIDE_Z - BOT) * (-c) ** (2 / DN_N)


def profile_table(n=4000):
    """The profile sampled densely: theta, r, z, outward normal (nr, nz), arc length."""
    th = np.linspace(0, math.pi, n)
    rz = np.array([envelope(t) for t in th])
    d = np.gradient(rz, axis=0)
    nrm = np.stack([-d[:, 1], d[:, 0]], 1)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    nrm[0], nrm[-1] = (0, 1), (0, -1)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rz, axis=0), axis=1))])
    return th, rz, nrm, s


TH, RZ, NRM, ARC = profile_table()


def at_arc(s):
    """Envelope point (r, z) and outward normal (nr, nz) at arc length s from the top."""
    i = int(np.clip(np.searchsorted(ARC, s), 1, len(ARC) - 1))
    f = (s - ARC[i - 1]) / max(ARC[i] - ARC[i - 1], 1e-9)
    rz = RZ[i - 1] * (1 - f) + RZ[i] * f
    n = NRM[i - 1] * (1 - f) + NRM[i] * f
    return rz, n / np.linalg.norm(n)


# the core: the envelope offset inwards, as a coarse lathe of CORE_ROWS profile points (its
# flat sides on the offset curve); core_radius(z) is that polyline, for the rim test
def core_profile():
    pts, nrm = [], []
    for si in np.linspace(0, ARC[-1], CORE_ROWS):
        (r, z), n = at_arc(si)
        pts.append((max(r - n[0] * CORE_IN, 0.0), z - n[1] * CORE_IN))
        nrm.append(tuple(n))
    pts[0], pts[-1] = (0.0, pts[0][1]), (0.0, pts[-1][1])
    return pts, nrm


CORE_PTS, CORE_NRM = core_profile()
_cz = np.array([p[1] for p in CORE_PTS[::-1]])
_cr = np.array([p[0] for p in CORE_PTS[::-1]])


def inside_core(p, margin=0.015):
    if not _cz[0] + margin < p[2] < _cz[-1] - margin:
        return False
    return math.hypot(p[0], p[1]) < np.interp(p[2], _cz, _cr) - margin


# -- the texture atlas ----------------------------------------------------------------------
def lin(c):
    c = np.asarray(c, np.float32) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def cell_rect(col, row):
    """UV rectangle (u0, v0, u1, v1) of the circle area of an atlas cell."""
    u0, v0 = col / CELLS, row / CELLS
    m = MARGIN / CELLS
    return u0 + m, v0 + m, u0 + 1 / CELLS - m, v0 + 1 / CELLS - m


def clump_cell(band, variant):
    i = band * 3 + variant              # cells 0..14 in rows of four; 15 is core | bark
    return i % CELLS, i // CELLS


CORE_BARK_CELL = (3, 3)


def build_atlas(rng):
    """The 512 px atlas as a temp JPEG (rows bottom-up, as Blender's pixels)."""
    src = kit.load_image("leaves_round.jpg")
    w, h = src.size
    leaves = lin(np.array(src.pixels[:], np.float32).reshape(h, w, 4)[..., :3] * 255.0)
    bpy.data.images.remove(src)
    det = leaves / leaves.reshape(-1, 3).mean(0)              # mean 1 per channel
    lum = det @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    det = lum[..., None] + (det - lum[..., None]) * DETAIL_SAT
    det = 1 + (det - 1) * DETAIL

    def region(k):
        """A k*CELL px square of the leaves at a random offset, scaled down to CELL."""
        size = CELL * SRC_REGION
        oy, ox = rng.integers(0, h), rng.integers(0, w)
        reg = np.roll(np.roll(det, -oy, 0), -ox, 1)[:size, :size]
        reg = reg.reshape(CELL, SRC_REGION, CELL, SRC_REGION, 3).mean((1, 3))
        return reg[:, :k] if k < CELL else reg

    yy, xx = np.mgrid[0:CELL, 0:CELL].astype(np.float32)
    # cell coordinates of the circle: -1..1 across its inscribed circle
    span = (CELL / 2) * (1 - 2 * MARGIN)
    dx, dy = (xx + 0.5 - CELL / 2) / span, (yy + 0.5 - CELL / 2) / span
    rho = np.minimum(np.hypot(dx, dy), 1.0)
    def clump_shade(rim_in, rim_out):
        shade = 1 - RIM_DARK * smoothstep(rim_in, rim_out, rho) - LOW_DARK * smoothstep(0.0, 1.0, -dy)
        shade = np.maximum(shade, RIM_FLOOR) * (1 + TOP_LIGHT * smoothstep(0.0, 0.8, dy) * (1 - rho ** 2))
        # the crevices go to dark olive: blue falls off faster than red and green
        return np.stack([shade, shade, shade ** 1.6], -1)

    atlas = np.zeros((ATLAS, ATLAS, 3), np.float32)
    for band, colour in enumerate(BANDS):
        shade = clump_shade(*RIM[band])
        for variant in range(3):
            col, row = clump_cell(band, variant)
            jitter = 1 + rng.uniform(-0.05, 0.05)
            tint = lin(colour) * jitter * np.array([1 + rng.uniform(-0.04, 0.04), 1, 1 + rng.uniform(-0.06, 0.06)])
            atlas[row * CELL:(row + 1) * CELL, col * CELL:(col + 1) * CELL] = region(CELL) * tint * shade
    # the core | bark cell: left half the core's leaves, darker towards the bottom; right half
    # the bark: grey-brown with darker vertical streaks, darker at the top under the leaves
    col, row = CORE_BARK_CELL
    half = CELL // 2
    v = (yy[:, :half] + 0.5) / CELL
    core = region(half) * (lin(CORE_BOT) + (lin(CORE_TOP) - lin(CORE_BOT)) * smoothstep(0.1, 0.9, v)[..., None])
    streak = rng.normal(0, 1, half + 8).astype(np.float32)
    streak = np.convolve(streak, np.ones(5) / 5, "same")[4:4 + half]
    streak = (streak - streak.min()) / (streak.max() - streak.min())
    fine = rng.normal(0, 0.05, (CELL, half)).astype(np.float32)
    fine = (fine + np.roll(fine, 1, 0) + np.roll(fine, -1, 0)) / 3
    t = np.clip(streak[None, :] + fine, 0, 1)[..., None]
    bark = lin(BARK_DARK) + (lin(BARK_LIGHT) - lin(BARK_DARK)) * t
    bark = bark * (1 - 0.35 * smoothstep(0.55, 1.0, v))[..., None]
    atlas[row * CELL:(row + 1) * CELL, col * CELL:col * CELL + half] = core
    atlas[row * CELL:(row + 1) * CELL, col * CELL + half:(col + 1) * CELL] = bark

    img = bpy.data.images.new("tree_leaves", ATLAS, ATLAS)
    img.pixels = np.concatenate([to_srgb(atlas), np.ones((ATLAS, ATLAS, 1), np.float32)], -1).ravel()
    path = os.path.join(tempfile.mkdtemp(prefix="tree_"), "tree_leaves.jpg")
    img.filepath_raw = path
    img.file_format = "JPEG"
    img.save(quality=90)
    bpy.data.images.remove(img)
    return path


# -- geometry -------------------------------------------------------------------------------
class Mesh:
    """Vertices, faces, and per-corner UVs and normals, built up part by part."""

    def __init__(self):
        self.v, self.f, self.uv, self.n = [], [], [], []

    def add(self, verts, normals, uvs, faces):
        """faces index into verts; each face is wound so it faces along its normals."""
        o = len(self.v)
        verts, normals = np.asarray(verts), np.asarray(normals)
        for face in faces:
            a, b, c = (verts[face[i]] for i in range(3))
            if np.dot(np.cross(b - a, c - a), normals[list(face)].sum(0)) < 0:
                face = face[::-1]
            self.f.append([o + i for i in face])
            self.uv.append([uvs[i] for i in face])
            self.n.append([normals[i] for i in face])
        self.v.extend(verts.tolist())

    def object(self, name, mat):
        ob = kit.from_pydata(name, self.v, self.f, mat)
        me = ob.data
        uv = me.uv_layers.new(name="UVMap")
        loops = []
        for p, uvs, ns in zip(me.polygons, self.uv, self.n):
            for li, t, n in zip(p.loop_indices, uvs, ns):
                uv.data[li].uv = t
                loops.append(Vector(n).normalized())
            p.use_smooth = True
        me.normals_split_custom_set(loops)
        return ob


def frame(phi, nr, nz):
    """Outward normal N, horizontal tangent E and up-the-surface tangent U at azimuth phi."""
    er = np.array([math.cos(phi), math.sin(phi), 0.0])
    E = np.array([-math.sin(phi), math.cos(phi), 0.0])
    N = er * nr + np.array([0, 0, 1.0]) * nz
    return N, E, np.cross(N, E)


def dome(mesh, base, A, E, U, a, b_up, b_low, c, cell):
    """A low dome: semi-axes a along E, b_up / b_low above / below its centre along U,
    c along its axis A; its rim (polar angle DOME_RINGS[-1]) is meant to be buried."""
    u0, v0, u1, v1 = cell
    verts, normals, uvs = [], [], []
    rings = [(0.0, 1)] + [(al, DOME_SEG) for al in DOME_RINGS]
    for al, n in rings:
        for j in range(n):
            be = 2 * math.pi * j / n
            x, y, z = math.sin(al) * math.cos(be), math.sin(al) * math.sin(be), math.cos(al)
            b = b_up if y >= 0 else b_low
            p = base + E * (a * x) + U * (b * y) + A * (c * z)
            nl = np.array([x / a, y / b, z / c])
            nl /= np.linalg.norm(nl)
            verts.append(p)
            normals.append(E * nl[0] + U * nl[1] + A * nl[2])
            r = 0.5 * (0.0 if al == 0 else CAP_UV if al < math.pi / 2 else 1.0)
            uvs.append((u0 + (0.5 + r * math.cos(be)) * (u1 - u0), v0 + (0.5 + r * math.sin(be)) * (v1 - v0)))
    faces = []
    for j in range(DOME_SEG):
        k = (j + 1) % DOME_SEG
        faces.append((0, 1 + j, 1 + k))
        faces.append((1 + j, 1 + DOME_SEG + j, 1 + DOME_SEG + k, 1 + k))
    mesh.add(verts, normals, uvs, faces)
    return verts[1 + DOME_SEG:]          # the rim


def canopy(mesh, rng):
    """The clumps, row by row from the top. Returns how many were placed."""
    total = ARC[-1]
    nrows = int(total / ROW_STEP) + 1
    count = 0
    for k in range(nrows):
        s0 = k * ROW_STEP
        (r, z), (nr, nz) = at_arc(s0)
        if math.atan2(nz, nr) < LOWEST:
            break
        n = 1 if k == 0 else max(3, round(2 * math.pi * r / CLUMP_STEP))
        for j in range(n):
            s = s0 + rng.uniform(-0.12, 0.12) * ROW_STEP * min(1.0, k / 3)
            (r, z), (nr, nz) = at_arc(s)
            phi = 2 * math.pi * (j + 0.5 * (k % 2) + rng.uniform(-0.15, 0.15)) / n
            N, E, U = frame(phi, nr, nz)
            tilt = TILT * rng.uniform(0.7, 1.3) * min(1.0, k / 2)
            A = N * math.cos(tilt) + U * math.sin(tilt)
            U2 = U * math.cos(tilt) - N * math.sin(tilt)
            size = rng.uniform(0.9, 1.12)
            if k == 0:
                a = b_up = b_low = 0.40 * size
            else:
                a = CLUMP_STEP * (CLUMP_W_TOP if k <= 2 else CLUMP_W) * size * min(1.0, 2 * math.pi * r / n / CLUMP_STEP) ** 0.5
                b_up = ROW_STEP * CLUMP_H * size
                b_low = b_up * CLUMP_LOW
            c = CLUMP_T * rng.uniform(0.9, 1.1)
            e = math.atan2(nz, nr) + math.radians(rng.uniform(-7, 7))
            band = sum(e < be for be in BAND_E)
            cell = cell_rect(*clump_cell(band, int(rng.integers(0, 3))))
            # the apex on the envelope; then sink the clump (a little) until its upper rim and
            # sides are in the core; the lower lip may hang free, like a shingle's
            p = np.array([r * math.cos(phi), r * math.sin(phi), z])
            base = p - A * c
            for sink in range(MAX_SINK):
                probe = Mesh()
                rim = dome(probe, base, A, E, U2, a, b_up, b_low, c, cell)
                if all(inside_core(q) for j, q in enumerate(rim)
                       if math.sin(2 * math.pi * j / DOME_SEG) > -0.35):
                    break
                base = base - N * 0.01
            dome(mesh, base, A, E, U2, a, b_up, b_low, c, cell)
            count += 1
    return count


def lathe_part(mesh, pts, normals, seg, cell, v_range):
    """A surface of revolution from (r, z) points (top to bottom or bottom to top; r = 0 closes
    it with a fan), mapped cylindrically onto cell, v from z over v_range. Open ends stay open:
    the trunk's top is in the core and its bottom on the ground."""
    u0, v0, u1, v1 = cell
    za, zb = v_range
    verts, nrm, uvs, faces = [], [], [], []
    for (r, z), (nr, nz) in zip(pts, normals):
        for j in range(seg + 1):         # a seam column, so u runs 0..1 without wrapping
            ph = 2 * math.pi * j / seg
            verts.append((r * math.cos(ph), r * math.sin(ph), z))
            nrm.append((nr * math.cos(ph), nr * math.sin(ph), nz))
            uvs.append((u0 + (u1 - u0) * j / seg, v0 + (v1 - v0) * (z - za) / (zb - za)))
    w = seg + 1
    for i in range(len(pts) - 1):
        for j in range(seg):
            a, b = i * w + j, (i + 1) * w + j
            if pts[i][0] < 1e-6:
                faces.append((a, b, b + 1))
            elif pts[i + 1][0] < 1e-6:
                faces.append((a, b, a + 1))
            else:
                faces.append((a, b, b + 1, a + 1))
    mesh.add(verts, nrm, uvs, faces)


def core(mesh):
    """The dark core under the clumps."""
    pts = [(r / math.cos(math.pi / CORE_SEG), z) for r, z in CORE_PTS]   # flat sides on the profile
    col, row = CORE_BARK_CELL
    u0, v0, u1, v1 = cell_rect(col, row)
    cell = (u0, v0, (u0 + u1) / 2 - 0.004, v1)
    lathe_part(mesh, pts, CORE_NRM, CORE_SEG, cell, (pts[-1][1], pts[0][1]))


def trunk(mesh):
    pts = TRUNK
    nrm = []
    for i, (r, z) in enumerate(pts):
        a, b = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]
        dr, dz = b[0] - a[0], b[1] - a[1]
        l = math.hypot(dr, dz)
        nrm.append((dz / l, -dr / l))
    col, row = CORE_BARK_CELL
    u0, v0, u1, v1 = cell_rect(col, row)
    cell = ((u0 + u1) / 2 + 0.004, v0, u1, v1)
    lathe_part(mesh, pts, nrm, TRUNK_SEG, cell, (0.0, pts[-1][1]))


def main():
    out, blend = kit.cli()
    kit.reset()
    rng = np.random.default_rng(SEED)
    leaves = kit.material("tree_leaves", tex=build_atlas(rng), bump=2.5, rough=0.9)
    mesh = Mesh()
    trunk(mesh)
    core(mesh)
    n = canopy(mesh, rng)
    print(f"{n} leaf clumps")
    ob = mesh.object("tree", leaves)
    kit.export([ob], "tree", out, blend)


main()
