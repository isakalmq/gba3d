# The ground of Petalburg City (PetalburgCity, 30 x 30 tiles): the grass, the sand paths,
# the two ponds with their earthen banks, and the worn sandy patch in front of house 1's
# door. It is the town's "room shell": every other piece (buildings, trees, hedges, signs,
# flowers) stands on it.
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/petalburg_ground.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/petalburg_ground.glb. Origin: the map's north-west corner at
# ground level, so tile (c, r) is centred on (c + 0.5, -(r + 0.5)); the land is flat at Z = 0.
#
# The layout is the GROUND grid below, read tile by tile from the decomp's map (metatiles of
# gTileset_General + gTileset_Petalburg). Everything is built from the outlines of its tiles:
#   grass   one mesh for the whole map, with holes for the paths and the ponds (a constrained
#           Delaunay fill, so it shares its boundary vertices with them: no cracks, no overlap)
#   paths   flush with the grass. Outer corners rounded (r 0.42, the corner metatiles
#           118/11a/128/12a), inner ones barely; the outline sits 0.03 inside the tiles. The
#           GBA's speckled border of darker sand and orange-brown dots (2-3 px of 16) is an
#           alpha-cut decal strip 4 mm above the ground along the outline, its grains denser
#           at the edge, a few spilling onto the grass.
#   ponds   water at Z = -0.35 (the room file's water_level), sunk into the grass. The
#           earth bank slopes from the grass edge down below the water. As on the GBA the
#           north, west and east banks are a rim 0.25 wide inside the outer water tiles
#           (4 px earth), and the south bank lies on the top of the grass row under the
#           water (the `b` row, 2 px), so the south edge of the hole is 0.125 into that row.
#           Convex corners rounded (r 0.3, metatiles 0b0/0b2), the land corners poking into
#           the ponds nearly sharp (0c0/0c2). The GBA's dark-blue band beside the north,
#           west and east banks (4 px) is a gentle tint of the water fading over the first
#           0.25 tiles of open water (the sun, from the south-east, shades the east and south
#           banks itself, but never the north and west ones).
#   patch   a soft, roughly round light-sand blob 0.8 across on tile (10, 20) (metatile 201),
#           an alpha-cut decal like the path border.
#
# Textures: grass_short.jpg, sand_path.jpg and earth_bank.jpg (generated once by texgen.py at
# low quality, reusable by other towns) are tiled in world space (a repeat per 3, 2.5 and 1.5
# tiles), their contrast raised a little (the generations are flatter than the GBA's specks)
# and tinted to the GBA tiles' average colours; the path border, the patch and the water's
# tint ramp are drawn here with numpy (seeded, so they rebuild identically).
#
# Checked in Godot 4.7 (Compatibility) with World3D's sun, ambient and camera: at the indoor
# light level (IndoorLight 0.55, where Brendan's room matches the GBA) the grass, sand and
# water come out within a few units of the GBA's colours.
import itertools
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector, geometry

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

# `.` grass (also under the trees, buildings, hedges and flowers), `p` sand path, `w` pond
# water, `b` grass whose top edge carries the pond's south bank, `d` the worn patch. Row 28
# columns 5-10 are also the south bank (trees stand there; on the GBA their canopies hide it):
# the south bank runs along the whole bottom edge of the water.
GROUND = """
..............................
..............................
......................wwww....
...................wwwwwww....
...................wwwwwww....
...................wwwwwww....
......pp...........wwwwwww....
......pp...........wwwwwww....
......pp...........wwwwwww....
......pp......ppp..bbbbb......
......pp......ppp.............
......pp......ppp.............
..ppppppppppppppp.............
..ppppppppppppppp........pp...
..wwwww........pp........pp...
..wwwww........pp........pp...
..wwwww........pp........pp...
..wwwww........ppppppppppppp..
..wwwww........ppppppppppppp..
..wwwww........pp.............
..wwwww...d....pp.............
..wwwww........pp.............
..wwwww........pp.............
..wwwwwwwwww...pp.............
..wwwwwwwwww...pp.............
..wwwwwwwwww...ppppppp........
..wwwwwwwwww...ppppppp........
..wwwwwwwwww..................
..bbb......b..................
..............................
""".split()
H, W = len(GROUND), len(GROUND[0])
assert H == 30 and all(len(r) == W == 30 for r in GROUND)

# -- colours (sRGB as the GBA shows them; kit applies GAME_EXPOSURE) ------------------------
GRASS = (118, 198, 166)       # metatile 001's average: #73c5a4 with #a4d5c5 / #41b483 specks
SAND = (222, 205, 131)        # metatile 121's average: #decd83 with #d5b46a grains
EARTH = (123, 89, 98)         # the bank rim's average: #835a5a, #624152, #9c7373, #bd948b
WATER = (0x73, 0xbd, 0xf6)
WATER_SHADE = (0x52, 0x86, 0xc8)   # the water against the N/W/E banks (GBA band #4a73ac, softened)
EDGE_SAND = (0xd5, 0xb4, 0x6a)     # path border grains
EDGE_DOT = (0xcd, 0x9c, 0x52)      # its orange-brown dots
PATCH_IN = (0xee, 0xe6, 0xa4)      # worn patch: centre
PATCH_MID = (0xde, 0xcd, 0x83)

# -- dimensions (tiles) ---------------------------------------------------------------------
PATH_IN = 0.03            # the path outline sits this far inside its tiles
PATH_R, PATH_R_IN = 0.42, 0.10      # corner radii: outer (convex) and inner corners
EDGE_OUT, EDGE_W = 0.03, 0.20       # border decal: from 0.03 outside the outline, 0.2 wide
DECAL_Z = 0.004
SOUTH_BANK = 0.125        # the south bank's rim on the row below the water (2 GBA px)
POND_R, POND_R_IN = 0.30, 0.05      # pond corners: convex, and the land corners
WATER_Z = -0.35
# the bank's profile: (inset on the north/west/east banks, inset on the south bank, z),
# from the grass edge down below the water; the water's edge hides under ring 4
BANK = [(0.000, 0.000, 0.000),
        (0.045, 0.040, -0.012),
        (0.095, 0.080, -0.045),
        (0.150, 0.105, -0.120),
        (0.205, 0.125, -0.230),
        (0.255, 0.145, -0.340),
        (0.300, 0.165, -0.440),
        (0.340, 0.180, -0.520)]
WATER_RING = 4
SHADE_W = 0.30            # the tint fades out over this much (from the hidden water edge)
PATCH_TILE = next((c, r) for r, row in enumerate(GROUND) for c, ch in enumerate(row) if ch == "d")
PATCH_SIZE = 1.0          # the decal quad; the blob in it is about 0.8 across
# texture repeats in world units
GRASS_UV, SAND_UV, EARTH_UV, EDGE_REPEAT = 3.0, 2.5, 1.5, 2.0
GRASS_CONTRAST, SAND_CONTRAST, EARTH_CONTRAST = 1.35, 1.8, 1.7


# -- outlines -------------------------------------------------------------------------------
def outlines(mask):
    """The boundary loops of a set of tiles, as corner points running counter-clockwise
    (inside on the left) in room coordinates: tile (c, r) spans x c..c+1, y -(r+1)..-r."""
    inside = lambda c, r: 0 <= r < H and 0 <= c < W and mask[r][c]
    nxt = {}

    def edge(a, b):
        assert a not in nxt, f"tiles meet only at the corner {a}: outline is ambiguous"
        nxt[a] = b
    for r in range(H):
        for c in range(W):
            if not inside(c, r):
                continue
            x0, x1, yt, yb = c, c + 1, -r, -(r + 1)
            if not inside(c, r - 1):
                edge((x1, yt), (x0, yt))        # top edge, running west
            if not inside(c, r + 1):
                edge((x0, yb), (x1, yb))        # bottom edge, running east
            if not inside(c - 1, r):
                edge((x0, yt), (x0, yb))        # west edge, running south
            if not inside(c + 1, r):
                edge((x1, yb), (x1, yt))        # east edge, running north
    loops = []
    while nxt:
        start = min(nxt)
        pts, p = [start], nxt.pop(start)
        while p != start:
            pts.append(p)
            p = nxt.pop(p)
        # keep only the corners
        n = len(pts)
        loops.append([pts[i] for i in range(n)
                      if (pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]) !=
                      (pts[(i + 1) % n][0] - pts[i][0], pts[(i + 1) % n][1] - pts[i][1])])
    return loops


def ring(corners, inset, r_convex, r_inner, seg=(6, 4), rmin=0.01):
    """The outline offset inwards by inset[i] along edge i (corner i to i+1), with its corners
    rounded: convex corners with radius r_convex (less the inset), the others (the inside's
    reflex corners) with r_inner (plus the inset). Every ring of the same outline has the
    same number of points, so rings can be stitched into strips. Returns the points and, for
    each, (incoming edge, outgoing edge, t) so per-edge values can be blended round corners."""
    n = len(corners)
    pts, src = [], []
    for i in range(n):
        p = Vector(corners[i])
        tin = (p - Vector(corners[i - 1])).normalized()
        tout = (Vector(corners[(i + 1) % n]) - p).normalized()
        nin, nout = Vector((-tin.y, tin.x)), Vector((-tout.y, tout.x))
        din, dout = inset[i - 1], inset[i]
        if tin.x * tout.y - tin.y * tout.x > 0:         # convex: the arc's centre is inside
            m, k = seg[0], -1
            a, b = max(r_convex - din, rmin), max(r_convex - dout, rmin)
        else:                                           # reflex: its centre is outside
            m, k = seg[1], 1
            a, b = max(r_inner + din, rmin), max(r_inner + dout, rmin)
        c = p + (din - k * a) * nin + (dout - k * b) * nout
        for j in range(m + 1):
            th = math.pi / 2 * j / m
            pts.append(c + k * (a * math.cos(th) * nin + b * math.sin(th) * nout))
            src.append(((i - 1) % n, i, j / m))
    for i in range(len(pts)):
        assert (pts[i] - pts[i - 1]).length > 1e-4, "ring points coincide: radii too large for an edge"
    return pts, src


def cum_length(pts, repeat):
    """Distance along a closed ring at each point (and back at the start), scaled so the loop
    holds a whole number of texture repeats: no seam where it closes."""
    d = [0.0]
    for i in range(1, len(pts) + 1):
        d.append(d[-1] + (pts[i % len(pts)] - pts[i - 1]).length)
    k = max(1, round(d[-1] / repeat)) / d[-1]
    return [x * k for x in d]


# -- meshes -----------------------------------------------------------------------------------
def build(name, verts, faces, mat, uvs=None, face_uvs=None):
    """A mesh from verts/faces; uvs per vertex, or face_uvs per face corner."""
    ob = kit.from_pydata(name, verts, faces, mat)
    me = ob.data
    if uvs is not None or face_uvs is not None:
        layer = me.uv_layers.new(name="UVMap")
        for p in me.polygons:
            for k, li in enumerate(p.loop_indices):
                layer.data[li].uv = (uvs[me.loops[li].vertex_index] if uvs is not None
                                     else face_uvs[p.index][k])
    return ob


def fill(loops, z):
    """Triangles filling the region bounded by the loops (holes left open), at height z."""
    verts, faces = [], []
    for lp in loops:
        faces.append(list(range(len(verts), len(verts) + len(lp))))
        verts += [Vector((p.x, p.y)) for p in lp]
    out_v, _, out_f, *_ = geometry.delaunay_2d_cdt(verts, [], faces, 2, 1e-7)
    tris = []
    for f in out_f:
        a, b, c = (out_v[i] for i in f)
        tris.append(list(f) if (b - a).cross(c - a) > 0 else list(reversed(f)))
    return [(v.x, v.y, z) for v in out_v], tris


def strip(outer, inner, z_out, z_in):
    """Quads between two rings of the same outline (outer first: their normals face up)."""
    n = len(outer)
    verts = [(p.x, p.y, z_out) for p in outer] + [(p.x, p.y, z_in) for p in inner]
    faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return verts, faces


def merge(parts):
    verts, faces, extra = [], [], []
    for v, f, *e in parts:
        o = len(verts)
        verts += v
        faces += [[i + o for i in face] for face in f]
        if e:
            extra += e[0]
    return verts, faces, extra


# -- generated textures ------------------------------------------------------------------------
def _noise(rng, h, w, sy, sx):
    """Gaussian-blurred white noise, periodic in both directions, normalised to 0..1 ranks
    (so a threshold t covers a fraction t of the image)."""
    n = rng.standard_normal((h, w))
    fy, fx = np.fft.fftfreq(h)[:, None], np.fft.fftfreq(w)[None, :]
    g = np.exp(-2 * np.pi ** 2 * ((fy * sy) ** 2 + (fx * sx) ** 2))
    out = np.real(np.fft.ifft2(np.fft.fft2(n) * g))
    return np.argsort(np.argsort(out.ravel())).reshape(h, w) / (h * w - 1.0)


def _rgb(c):
    return np.array(c, np.float32) / 255.0


def _save(name, rgba):
    """Write an RGBA float array (rows bottom-up, as Blender stores them) as a temp PNG."""
    h, w = rgba.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.pixels = np.clip(rgba, 0, 1).astype(np.float32).ravel()
    path = os.path.join(kit._TMP, name + ".png")
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    return path


def _ramp(x, pts):
    xs, ys = zip(*pts)
    return np.interp(x, xs, ys)


def edge_texture():
    """The path's speckled border: u along the edge (EDGE_REPEAT tiles), v across it from
    EDGE_OUT outside the outline (v = 0, over the grass) to EDGE_W further in. Grains of darker
    sand, solid just inside the outline, thinning out into the path and a few spilling onto
    the grass; the outermost ones orange-brown."""
    w, h = 512, 64
    rng = np.random.default_rng(7)
    s = -EDGE_OUT + EDGE_W * (np.arange(h) + 0.5) / h               # inset from the outline
    cover = _ramp(s, [(-0.03, 0.0), (0.0, 0.5), (0.015, 0.92), (0.06, 0.92), (0.12, 0.42), (0.17, 0.0)])
    grains = _noise(rng, h, w, 2.0, 1.7)
    alpha = (grains < cover[:, None]).astype(np.float32)
    dots = _noise(rng, h, w, 2.0, 1.7) < _ramp(s, [(0.0, 0.5), (0.04, 0.22), (0.17, 0.08)])[:, None]
    col = np.where(dots[..., None], _rgb(EDGE_DOT), _rgb(EDGE_SAND))
    col = col * (0.96 + 0.08 * _noise(rng, h, w, 1.0, 1.0))[..., None]
    return _save("path_edge", np.concatenate([col, alpha[..., None]], -1))


def patch_texture():
    """The worn patch (metatile 201): pale sand #eee6a4 in the middle, #decd83 then grains of
    #d5b46a / #cd9c52 at its ragged edge; about 0.8 across in a PATCH_SIZE square."""
    n = 256
    rng = np.random.default_rng(11)
    y, x = (np.mgrid[0:n, 0:n] + 0.5) / n - 0.5
    r = np.hypot(x, y) * PATCH_SIZE
    ang = np.arctan2(y, x)
    wobble = 1 + 0.07 * np.sin(3 * ang + 1.3) + 0.05 * np.sin(5 * ang + 0.4)   # not quite round
    r = r * wobble
    grains = _noise(rng, n, n, 2.0, 2.0)
    alpha = (grains < _ramp(r, [(0.30, 1.0), (0.37, 0.6), (0.47, 0.0)])).astype(np.float32)
    t = _ramp(r, [(0.22, 0.0), (0.35, 1.0)])[..., None]
    col = _rgb(PATCH_IN) * (1 - t) + _rgb(PATCH_MID) * t
    dark = _noise(rng, n, n, 2.0, 2.0) < _ramp(r, [(0.25, 0.0), (0.33, 0.45), (0.47, 0.8)])
    dot = _noise(rng, n, n, 2.0, 2.0) < 0.3
    col = np.where(dark[..., None], np.where(dot[..., None], _rgb(EDGE_DOT), _rgb(EDGE_SAND)), col)
    col = col * (0.97 + 0.06 * _noise(rng, n, n, 1.0, 1.0))[..., None]
    return _save("worn_patch", np.concatenate([col, alpha[..., None]], -1))


def water_ramp():
    """A 64 x 4 ramp: u = 0 the shaded water against a bank, u = 1 open water."""
    u = (np.arange(64) + 0.5) / 64
    t = np.clip((u - 0.25) / 0.72, 0, 1)            # dark to just past the waterline, then fading
    t = (t * t * (3 - 2 * t))[:, None]
    col = _rgb(WATER_SHADE) * (1 - t) + _rgb(WATER) * t
    rgba = np.concatenate([np.repeat(col[None], 4, 0), np.ones((4, 64, 1), np.float32)], -1)
    return _save("water_ramp", rgba)


def contrasted(tex, k):
    """A generated texture with its contrast raised k times about its mean (the low-quality
    generations come out flatter than the GBA's speckles), as a temp JPEG of the same name."""
    src = kit.load_image(tex)
    w, h = src.size
    px = np.array(src.pixels[:], dtype=np.float32).reshape(h, w, 4)
    mean = px[..., :3].reshape(-1, 3).mean(0)
    px[..., :3] = np.clip(mean + (px[..., :3] - mean) * k, 0, 1)
    bpy.data.images.remove(src)
    img = bpy.data.images.new(os.path.splitext(tex)[0], w, h)
    img.pixels = px.ravel()
    path = os.path.join(kit._TMP, tex)
    img.filepath_raw = path
    img.file_format = "JPEG"
    img.save(quality=92)
    bpy.data.images.remove(img)
    return path


def _inv_lin(f):
    return 255 * (12.92 * f if f <= 0.0031308 else 1.055 * f ** (1 / 2.4) - 0.055)


def matched_tint(tex, target):
    """The tint that makes a texture's average colour come out as `target` (sRGB)."""
    img = kit.load_image(tex)
    px = np.array(img.pixels[:], dtype=np.float32).reshape(-1, 4)[:, :3]
    lin = np.where(px <= 0.04045, px / 12.92, ((px + 0.055) / 1.055) ** 2.4).mean(0)
    return tuple(_inv_lin(w / m) for w, m in zip(kit.rgb(target), lin))


# -- the ground ---------------------------------------------------------------------------------
def main():
    out, blend = kit.cli()
    kit.reset()
    grass_tex, sand_tex, earth_tex = (contrasted(t, k) for t, k in (("grass_short.jpg", GRASS_CONTRAST),
                                                                    ("sand_path.jpg", SAND_CONTRAST),
                                                                    ("earth_bank.jpg", EARTH_CONTRAST)))
    m_grass = kit.material("ground_grass", tex=grass_tex, tint=matched_tint(grass_tex, GRASS), rough=0.95, bump=1.0)
    m_path = kit.material("ground_path", tex=sand_tex, tint=matched_tint(sand_tex, SAND), rough=0.9, bump=1.0)
    m_edge = kit.material("ground_path_edge", tex=edge_texture(), alpha_tex=True, rough=0.9)
    m_bank = kit.material("ground_bank", tex=earth_tex, tint=matched_tint(earth_tex, EARTH), rough=0.8, bump=2.5)
    m_water = kit.material("ground_water", tex=water_ramp(), rough=0.18)
    m_patch = kit.material("ground_patch", tex=patch_texture(), alpha_tex=True, rough=0.9)

    path_mask = [[ch == "p" for ch in row] for row in GROUND]
    water_mask = [[ch == "w" for ch in row] for row in GROUND]
    paths, ponds = outlines(path_mask), outlines(water_mask)
    print(f"{len(paths)} path outline(s), {len(ponds)} pond(s)")

    # paths: the outline, the fill and the border decal
    path_rings, edge_parts = [], []
    for corners in paths:
        def ring_at(d, corners=corners):
            return ring(corners, [d] * len(corners), PATH_R, PATH_R_IN)[0]

        outline = ring_at(PATH_IN)
        path_rings.append(outline)
        outer, inner = ring_at(PATH_IN - EDGE_OUT), ring_at(PATH_IN - EDGE_OUT + EDGE_W)
        mid = ring_at(PATH_IN - EDGE_OUT + EDGE_W / 2)
        u = [x / EDGE_REPEAT for x in cum_length(mid, EDGE_REPEAT)]
        v, f = strip(outer, inner, DECAL_Z, DECAL_Z)
        m = len(outer)
        edge_parts.append((v, f, [[(u[i], 0.0), (u[i + 1], 0.0), (u[i + 1], 1.0), (u[i], 1.0)] for i in range(m)]))

    # ponds: the bank's rings, the water's edge and its tint
    pond_edges, bank_parts, water_parts = [], [], []
    for corners in ponds:
        n = len(corners)
        south = []
        for i in range(n):
            d = Vector(corners[(i + 1) % n]) - Vector(corners[i])
            south.append(d.x > 0)            # running east: the bottom edge (inside to the north)
        base = [-SOUTH_BANK if s else 0.0 for s in south]
        rings = [ring(corners, [b + (ds if s else dn) for b, s in zip(base, south)], POND_R, POND_R_IN)[0]
                 for dn, ds, _ in BANK]
        pond_edges.append(rings[0])
        # bank: u along the shore, v down the slope
        u = [x / EARTH_UV for x in cum_length(rings[3], EARTH_UV)]
        vv = [0.0]
        for (a, _, za), (b, _, zb) in itertools.pairwise(BANK):
            vv.append(vv[-1] + math.hypot(b - a, zb - za) / EARTH_UV)
        for k in range(len(BANK) - 1):
            v, f = strip(rings[k], rings[k + 1], BANK[k][2], BANK[k + 1][2])
            m = len(rings[k])
            bank_parts.append((v, f, [[(u[i], -vv[k]), (u[i + 1], -vv[k]), (u[i + 1], -vv[k + 1]), (u[i], -vv[k + 1])]
                                      for i in range(m)]))
        # water: from under the bank (ring WATER_RING) a strip over which the bank's tint fades,
        # then the open water. The south bank gets no tint (the GBA has none there).
        dn, ds, _ = BANK[WATER_RING]
        w0, src = ring(corners, [b + (ds if s else dn) for b, s in zip(base, south)], POND_R, POND_R_IN)
        w1, _ = ring(corners, [b + (ds + 0.02 if s else dn + SHADE_W) for b, s in zip(base, south)],
                     POND_R, POND_R_IN)
        shade = [(1.0 if south[e] else 0.0) * (1 - t) + (1.0 if south[e2] else 0.0) * t for e, e2, t in src]
        v, f = strip(w0, w1, WATER_Z, WATER_Z)
        uv = [(0.04 + 0.92 * s, 0.5) for s in shade] + [(0.96, 0.5)] * len(w1)
        fv, ff = fill([w1], WATER_Z)
        water_parts.append((v, f, uv))
        water_parts.append((fv, ff, [(0.96, 0.5)] * len(fv)))

    objs = []
    # grass: the map with the paths and the ponds cut out
    square = [Vector(p) for p in ((0, -H), (W, -H), (W, 0), (0, 0))]
    gv, gf = fill([square] + path_rings + pond_edges, 0.0)
    grass = build("grass", gv, gf, m_grass)
    kit.uv_box(grass, scale=GRASS_UV)
    objs.append(grass)

    pv, pf, _ = merge([fill([r], 0.0) for r in path_rings])
    path = build("path", pv, pf, m_path)
    kit.uv_box(path, scale=SAND_UV)
    objs.append(path)

    ev, ef, euv = merge(edge_parts)
    objs.append(build("path_edge", ev, ef, m_edge, face_uvs=euv))

    bv, bf, buv = merge(bank_parts)
    objs.append(build("bank", bv, bf, m_bank, face_uvs=buv))

    wv, wf, wuv = merge(water_parts)
    objs.append(build("water", wv, wf, m_water, uvs=wuv))

    # worn patch in front of house 1's door
    cx, cy, hs = PATCH_TILE[0] + 0.5, -(PATCH_TILE[1] + 0.5), PATCH_SIZE / 2
    objs.append(build("patch", [(cx - hs, cy - hs, DECAL_Z), (cx + hs, cy - hs, DECAL_Z), (cx + hs, cy + hs, DECAL_Z),
                                (cx - hs, cy + hs, DECAL_Z)], [(0, 1, 2, 3)], m_patch,
                      uvs=[(0, 0), (1, 0), (1, 1), (0, 1)]))

    for o in objs:
        for p in o.data.polygons:
            assert p.normal.z > 0, f"{o.name}: face {p.index} faces down"
    kit.export(objs, "petalburg_ground", out, blend)


main()
