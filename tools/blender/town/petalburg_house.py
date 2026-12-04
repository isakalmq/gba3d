# Petalburg City's generic red-roofed house, in two widths, as low-poly models for the 3D
# layer, built from code:
#
#   blender -b --factory-startup -P tools/blender/town/petalburg_house.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/town/house_4.glb and house_5.glb (one parametrised function, `build`).
# tools/blender/interior/preview.py renders them for review (see tools/blender/town/README.md
# for the command line). Without --blend the scene is not saved; with it the 5-wide house is.
#
# Read off the sprite (decomp metatiles 008-00A, 010-012, 018-01A, 00B, 013, 020-022; the
# 4-wide house is 4 x 4 tiles with the door in column 1 and a window in column 2, the 5-wide
# one has a window, the door and a window in columns 1-3):
#   - the wall is a warm wood front (#d5b46a, darker #cd9c52 below the window sill) with a
#     dark slate band under the roof and a dark base strip. Every wall starts with a slim
#     slatted corner post, a dark gap and a wide plain pillar; between the pillars the wall
#     is the dark slate behind them.
#   - the door (the full column) is a dark frame round a red leaf: light red (#de6a62) on top
#     with a small blue window in a slate frame, a checkered band at knob height, dark red
#     (#cd4152) below, a pale knob on the left, and a grey lintel above it.
#   - a window fills a column: a tan panel, a darker tan surround, a dark frame round a
#     2 x 3 grid of panes (white-blue on top, deeper blue towards the sill) and a pale sill.
#   - the roof is a big gable roof, red with a lattice of dark slate seams: tall hexagonal
#     tiles in columns (8 px = half a tile wide) with small diamonds between them, lit along
#     their lower edges in #de6a62. Under the eaves a dark slate board; at the ridge a light
#     orange rounded cap (#ffbd83, #ee9473 rim) divided into half-tile segments, flanked by
#     dark slate lines. The back slope shows over the ridge as the same lattice in orange
#     and pink stripes.
#
# Footprint 4 (5) x 3 tiles: X [-2, 2] ([-2.5, 2.5]), Y [-1.5, 1.5]; origin in the middle at
# ground level, the door towards -Y. The GBA draws the roof 2.5D, so this is a re-reading of
# it as a house: walls 2.2 high and 0.25 in from the footprint's ends (their front face is
# 0.05 behind the footprint's edge, which the pillars and the window frames reach), under a
# gable roof of pitch 36.87 degrees (3:4, so a slope is 2.1875 long and the sprite's 8 px
# lattice period of half a tile fits it) with eaves 0.3 out at the front and back and 0.25
# at the gable ends. The eaves have a flat soffit at z 2.2 and a 0.16 slate fascia: the game
# camera looks down at 60 degrees, so an eave hides the wall under it up to 1.68 - 1.73 x the
# set-back, and boxing it at the top of the wall keeps the door's little window (up to z 1.5)
# in view. The back is plain but closed.
#   walls       z 0 .. 2.0 wood, 2.0 .. 2.2 slate band (it juts out 0.07), base strip 0 .. 0.08
#   door        one column, leaf 0.875 x 1.8 with a 1.86 frame, lintel at z 1.9 .. 1.99
#   windows     0.85 x 0.8, z 0.84 .. 1.64 on a panel; one more in each gable wall
#   roof        eave edge z 2.2 .. 2.36, ridge 3.67, cap to 3.82 (and 0.05 past the gable ends)
#
# Materials (4): `house_atlas` (a 512 px sheet: 16 px swatches for every flat colour the faces
# are UV-mapped into, plus the door, the slatted post and the wide pillar), `house_roof_front`
# and `house_roof_back` (one period of the lattice, tiling) and `house_ridge` (the cap's
# profile). All are matte (specular level 0.1, exported as KHR_materials_specular): at the
# default the white of the preview's lights washes the red roof out to salmon.
import math
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

# -- colours: sampled from the decomp's tiles ----------------------------------------------
C = {
    "slate": "#62627b", "dark": "#414a6a", "grey": "#83838b",
    "tan": "#d5b46a", "tan_dark": "#cd9c52", "tan_light": "#decd83", "cream": "#eee6a4",
    "red": "#cd4152", "pink": "#de6a62", "peach": "#ee9473", "orange": "#ffbd83",
    "blue": "#73bdf6", "blue_dark": "#62acee",
    "back_a": "#f6a683", "back_b": "#e67d6b",              # the back slope, a step lighter (see draw_textures)
    "pane_hi": "#dee6ee", "pane_mid": "#bdcde6", "pane_lo": "#9cb4de", "white": "#ffffff",
}
SWATCH = 16                                   # swatch size in px; 32 per row of the atlas
ATLAS = 512
PXU = 128                                     # texture px per unit in the atlas regions
CELLS = {k: i for i, k in enumerate(C)}

# regions of the atlas (x, y, w, h in px, y from the top), drawn at PXU px per unit
DOOR_W, DOOR_H = 0.875, 1.8                   # the leaf
POST_H = 2.0                                  # pillars and posts, z 0 .. 2
REGIONS = {
    "door": (8, 40, round(DOOR_W * PXU), round(DOOR_H * PXU)),
    "slat": (130, 40, 36, round(POST_H * PXU)),
    "wide": (176, 40, 45, round(POST_H * PXU)),
}
WAINSCOT = 0.72                               # top of the darker lower band


def hexrgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


# -- textures: drawn by code, at most 512 px ------------------------------------------------
# Pillow is not in Blender's own Python: when it is missing the script runs itself with the
# system python3 to draw them (`python3 petalburg_house.py --draw-textures DIR` by hand).
def draw_textures(folder):
    """atlas.png, roof_front.png, roof_back.png, ridge.png."""
    from PIL import Image, ImageDraw

    SS = 4

    def stroke(d, pts, width, col, k, wrap=None):
        """A polyline of round-capped strokes; pts in sprite px (8 px = one period), k px per
        sprite px at SS x supersampling. wrap = period in px: copies shifted by one period."""
        offs = [(0, 0)] if wrap is None else [(i * wrap, j * wrap) for i in (-1, 0, 1) for j in (-1, 0, 1)]
        for ox, oy in offs:
            p = [((x + ox) * k * SS, (y + oy) * k * SS) for x, y in pts]
            w = max(1, round(width * k * SS))
            d.line(p, fill=col, width=w, joint="curve")
            for x, y in p:
                d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=col)

    def finish(img, size):
        return img.resize((size, size), Image.LANCZOS)

    # -- front slope: one period = 8 x 8 sprite px = half a tile each way --------------------
    n = 128
    k = n / 8
    img = Image.new("RGB", (n * SS, n * SS), C["red"])
    d = ImageDraw.Draw(img)
    # light lines inside the tiles' lower edges, then the slate seams over them
    stroke(d, [(1.5, 2.5), (3.5, 4.5), (5.5, 4.5), (7.5, 2.5)], 1.0, C["pink"], k, 8)
    stroke(d, [(2.5, 5.5), (0.5, 7.5), (-1.5, 5.5)], 1.0, C["pink"], k, 8)
    stroke(d, [(0.5, 0.5), (0.5, 2.5)], 1.25, C["slate"], k, 8)
    stroke(d, [(0.5, 2.5), (3.5, 5.5), (5.5, 5.5), (8.5, 2.5)], 1.25, C["slate"], k, 8)
    stroke(d, [(3.5, 5.5), (0.5, 8.5)], 1.25, C["slate"], k, 8)
    stroke(d, [(5.5, 5.5), (8.5, 8.5)], 1.25, C["slate"], k, 8)
    finish(img, n).save(os.path.join(folder, "roof_front.png"))

    # -- back slope: the same lattice, flatter, red seams on pink and peach stripes ----------
    # (the sun only just reaches the north slope, so the stripes are a step lighter than the sprite's)
    img = Image.new("RGB", (n * SS, n * SS), C["back_a"])
    d = ImageDraw.Draw(img)
    for row in range(8):
        d.rectangle([0, row * k * SS, n * SS, (row + 1) * k * SS], fill=C["back_a"] if row % 2 == 0 else C["back_b"])
    for pts in ([(0.5, 5.5), (0.5, 9.5)],
                [(0.5, 1.5), (1.5, 1.5), (3.5, 3.5), (5.5, 3.5), (7.5, 1.5), (8.5, 1.5)],
                [(3.5, 3.5), (1.5, 5.5), (0.5, 5.5)], [(5.5, 3.5), (7.5, 5.5), (8.5, 5.5)]):
        stroke(d, pts, 0.9, C["red"], k, 8)
    finish(img, n).save(os.path.join(folder, "roof_back.png"))

    # -- ridge cap: u along the ridge (one segment = half a tile), v along the profile from
    #    the front foot over the top to the back foot ------------------------------------------
    img = Image.new("RGB", (n, n), C["orange"])
    d = ImageDraw.Draw(img)

    def band(v0, v1, col):                      # v is 0 at the bottom of the image
        d.rectangle([0, round((1 - v1) * n), n, round((1 - v0) * n) - 1], fill=col)

    band(0.0, 0.045, C["slate"])
    band(0.045, 0.24, C["peach"])
    band(0.76, 0.955, C["peach"])
    band(0.955, 1.0, C["slate"])
    for x0 in (0, n - 7):                       # the seam between two half-tile segments
        d.rectangle([x0, 0, x0 + 6, n], fill=C["pink"])
    d.rectangle([0, 0, n, round(0.045 * n)], fill=C["slate"])
    d.rectangle([0, round(0.955 * n), n, n], fill=C["slate"])
    img.save(os.path.join(folder, "ridge.png"))

    # -- atlas: swatches, the door leaf, the slatted post, the wide pillar ---------------------
    img = Image.new("RGB", (ATLAS, ATLAS), C["slate"])
    d = ImageDraw.Draw(img)
    for key, i in CELLS.items():
        x, y = (i % 32) * SWATCH, (i // 32) * SWATCH
        d.rectangle([x, y, x + SWATCH - 1, y + SWATCH - 1], fill=C[key])

    # the door leaf (0.875 x 1.8 at 128 px/unit = 112 x 230): light red top with a small window,
    # a checkered band at knob height, dark red below
    x0, y0, w, h = REGIONS["door"]
    leaf = Image.new("RGB", (w, h), C["pink"])
    ld = ImageDraw.Draw(leaf)
    ld.rectangle([0, 0, w, 5], fill=C["red"])                       # shade under the frame
    band_top, cell = 122, 8                                         # z 0.84 .. 0.68
    ld.rectangle([0, band_top + 20, w, h], fill=C["red"])
    for r in range(2):
        for c in range(0, w // cell + 1):
            ld.rectangle([c * cell, band_top + r * 10, c * cell + cell - 1, band_top + r * 10 + 9],
                         fill=C["red"] if (c + r) % 2 == 0 else C["pink"])
    wx0, wy0, ww, wh = 16, 38, 80, 54                               # the window: a slate ring round blue
    ld.rectangle([wx0, wy0, wx0 + ww, wy0 + wh], fill=C["slate"])
    ld.rectangle([wx0 + 6, wy0 + 6, wx0 + ww - 6, wy0 + wh - 6], fill=C["blue"])
    ld.rectangle([wx0 + 6, wy0 + 6, wx0 + ww - 6, wy0 + 15], fill=C["blue_dark"])
    img.paste(leaf, (x0, y0))

    # the slatted corner post: cream edge, slats of two woods, a grey shaded edge, a plain
    # darker foot below the wainscot line
    x0, y0, w, h = REGIONS["slat"]
    post = Image.new("RGB", (w, h), C["tan_dark"])
    pd = ImageDraw.Draw(post)
    foot = round(WAINSCOT * PXU)
    top_h = h - foot
    pd.rectangle([0, 0, w, top_h], fill=C["tan"])
    pitch = 19
    for j in range(0, top_h, pitch):
        pd.rectangle([8, j, w - 7, min(j + 10, top_h) - 1], fill=C["tan_light"])
    pd.rectangle([w - 6, 0, w, top_h], fill=C["grey"])
    pd.rectangle([w - 6, top_h, w, h], fill=C["slate"])
    pd.rectangle([0, 0, 7, h], fill=C["cream"])
    img.paste(post, (x0, y0))

    # the wide pillar: cream edge, wood, a darker edge; darker below the wainscot line
    x0, y0, w, h = REGIONS["wide"]
    pil = Image.new("RGB", (w, h), C["tan_dark"])
    pd = ImageDraw.Draw(pil)
    pd.rectangle([0, 0, w, top_h], fill=C["tan"])
    pd.rectangle([w - 8, 0, w, top_h], fill=C["tan_dark"])
    pd.rectangle([0, 0, 7, top_h], fill=C["cream"])
    pd.rectangle([0, top_h, 7, h], fill=C["tan"])
    img.paste(pil, (x0, y0))

    for x, y, w, h in REGIONS.values():         # repeat each region's edge pixels outwards, so mip maps
        for box, size in (((0, 0, 1, h), (4, h)), ((w - 1, 0, w, h), (4, h))):     # never blend the
            side = img.crop((x + box[0], y, x + box[2], y + h)).resize(size)      # neighbouring art in
            img.paste(side, (x - 4 if box[0] == 0 else x + w, y))
        for yy, box in ((y - 4, (x - 4, y, x + w + 4, y + 1)), (y + h, (x - 4, y + h - 1, x + w + 4, y + h))):
            img.paste(img.crop(box).resize((w + 8, 4)), (x - 4, yy))
    img.save(os.path.join(folder, "atlas.png"))


if "--draw-textures" in sys.argv:             # the system-python run, before bpy is needed
    draw_textures(sys.argv[sys.argv.index("--draw-textures") + 1])
    sys.exit(0)


def make_textures():
    folder = tempfile.mkdtemp(prefix="petalburg_house_")
    try:
        import PIL  # noqa: F401
        draw_textures(folder)
    except ImportError:
        subprocess.run([shutil.which("python3") or "python3", "-I", os.path.abspath(__file__),
                        "--draw-textures", folder], check=True)
    return {n: os.path.join(folder, n + ".png") for n in ("atlas", "roof_front", "roof_back", "ridge")}


import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "..", "interior"))
import kit  # noqa: E402

# -- mesh builder -----------------------------------------------------------------------------
# Hexahedron corner i is at (bit 0: +a, bit 1: +b, bit 2: +c) of its frame; each face lists its
# four corners so that (s, t) runs (0,0) (1,0) (1,1) (0,1), the texture rect's corners.
HEXA = {"x-": (0, 2, 6, 4), "x+": (1, 3, 7, 5), "y-": (0, 1, 5, 4), "y+": (2, 3, 7, 6),
        "z-": (0, 1, 3, 2), "z+": (4, 5, 7, 6)}
UNIT_ST = ((0, 0), (1, 0), (1, 1), (0, 1))
MAT_ATLAS, MAT_FRONT, MAT_BACK, MAT_RIDGE = range(4)


def newell(pts):
    n = Vector()
    for a, b in zip(pts, pts[1:] + pts[:1]):
        n += Vector(((a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y)))
    return n


class Builder:
    """Faces with their own UVs and materials. Surfaces are given as
         'name'                  a swatch of the atlas (every vertex at the swatch's middle)
         ('rect', 'region')      a region of the atlas, stretched over the face's (s, t)
         ('fn', material, fn)    fn(point) -> (u, v) in another material's texture
         None                    no face (hidden)"""

    def __init__(self):
        self.verts, self.faces, self.uvs, self.mats, self.smooth = [], [], [], [], []

    # -- surfaces ---------------------------------------------------------------------------
    @staticmethod
    def swatch(key):
        i = CELLS[key]
        return ((i % 32) * SWATCH + SWATCH / 2) / ATLAS, 1 - ((i // 32) * SWATCH + SWATCH / 2) / ATLAS

    def surface(self, spec, pts, st):
        if isinstance(spec, str):
            return MAT_ATLAS, [self.swatch(spec)] * len(pts)
        if spec[0] == "rect":
            x, y, w, h = REGIONS[spec[1]]
            u0, u1 = (x + 0.5) / ATLAS, (x + w - 0.5) / ATLAS
            v0, v1 = 1 - (y + h - 0.5) / ATLAS, 1 - (y + 0.5) / ATLAS     # image y runs down
            return MAT_ATLAS, [(u0 + (u1 - u0) * s, v0 + (v1 - v0) * t) for s, t in st]
        return spec[1], [spec[2](p) for p in pts]

    def face(self, pts, spec, st=UNIT_ST, centre=None, smooth=False):
        """One face; when `centre` is given the face is turned to look away from it."""
        pts = [Vector(p) for p in pts]
        st = list(st)
        if centre is not None:
            fc = sum(pts, Vector()) / len(pts)
            if newell(pts).dot(fc - Vector(centre)) < 0:
                pts.reverse()
                st.reverse()
        mat, uvs = self.surface(spec, pts, st)
        base = len(self.verts)
        self.verts += [tuple(p) for p in pts]
        self.faces.append(tuple(range(base, base + len(pts))))
        self.uvs.append(uvs)
        self.mats.append(mat)
        self.smooth.append(smooth)

    # -- primitives -------------------------------------------------------------------------
    def hexa(self, c, f):
        """A convex hexahedron from 8 corners; f maps 'x-' .. 'z+' (and '*' for the rest) to
        surfaces. Faces are turned to point away from the centre."""
        c = [Vector(p) for p in c]
        mid = sum(c, Vector()) / 8
        for key, idx in HEXA.items():
            spec = f.get(key, f.get("*"))
            if spec is not None:
                self.face([c[i] for i in idx], spec, UNIT_ST, centre=mid)

    def box(self, lo, hi, f):
        c = [(hi[0] if i & 1 else lo[0], hi[1] if i & 2 else lo[1], hi[2] if i & 4 else lo[2]) for i in range(8)]
        self.hexa(c, f)

    def prism(self, prof, x0, x1, f):
        """A convex (y, z) profile extruded along X; f: 'x-', 'x+' (the ends) and '*' (the sides)."""
        n = len(prof)
        mid = Vector(((x0 + x1) / 2, sum(p[0] for p in prof) / n, sum(p[1] for p in prof) / n))
        for key, x in (("x-", x0), ("x+", x1)):
            spec = f.get(key, f.get("*"))
            if spec is not None:
                self.face([(x, y, z) for y, z in prof], spec, [(0, 0)] * n, centre=mid)
        spec = f.get("*")
        if spec is not None:
            for i in range(n):
                (ya, za), (yb, zb) = prof[i], prof[(i + 1) % n]
                self.face([(x0, ya, za), (x1, ya, za), (x1, yb, zb), (x0, yb, zb)], spec, centre=mid)

    def cylinder(self, centre, axis, r, length, f, n=8):
        """A cylinder along X, Y or Z (axis 0, 1, 2) centred on `centre`; f: 'side', 'cap'."""
        a1, a2 = [i for i in range(3) if i != axis]
        ring = []
        for sgn in (-1, 1):
            r_ = []
            for i in range(n):
                t = math.tau * (i + 0.5) / n
                p = [0.0, 0.0, 0.0]
                p[axis] = centre[axis] + sgn * length / 2
                p[a1] = centre[a1] + r * math.cos(t)
                p[a2] = centre[a2] + r * math.sin(t)
                r_.append(Vector(p))
            ring.append(r_)
        for i in range(n):
            j = (i + 1) % n
            self.face([ring[0][i], ring[0][j], ring[1][j], ring[1][i]], f["side"], centre=centre)
        for r_ in ring:
            self.face(r_, f["cap"], [(0, 0)] * n, centre=centre)

    def build(self, name, mats):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.verts, [], self.faces)
        uv = me.uv_layers.new(name="UVMap")
        for poly, uvs in zip(me.polygons, self.uvs):
            for li, t in zip(poly.loop_indices, uvs):
                uv.data[li].uv = t
        for m in mats:
            me.materials.append(m)
        for poly, mi, sm in zip(me.polygons, self.mats, self.smooth):
            poly.material_index = mi
            poly.use_smooth = sm
        me.update()
        ob = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(ob)
        return ob


class Wall:
    """A wall plane: origin `o` on the wall at ground level, outward normal `n`; a runs along
    it (to the right seen from outside), z up, d out of the wall."""

    NAMES = {"l": "x-", "r": "x+", "in": "y-", "out": "y+", "bot": "z-", "top": "z+"}

    def __init__(self, b, o, n):
        self.b, self.o, self.n = b, Vector(o), Vector(n)
        self.r = Vector((0, 0, 1)).cross(self.n).normalized()

    def p(self, a, z, d):
        return self.o + self.r * a + Vector((0, 0, z)) + self.n * d

    def box(self, a0, a1, z0, z1, d0, d1, f):
        c = [self.p(a1 if i & 1 else a0, z1 if i & 4 else z0, d1 if i & 2 else d0) for i in range(8)]
        self.b.hexa(c, {self.NAMES.get(k, k): v for k, v in f.items()})

    def window(self, ac, z0, d0, w=0.85, h=0.8, sill=True):
        """A dark frame round a 2 x 3 grid of panes on a darker tan surround, d0 off the wall."""
        fr, mu, mh = 0.05, 0.05, 0.04                      # frame, vertical and horizontal mullions
        a0, a1 = ac - w / 2, ac + w / 2
        self.box(a0 - 0.05, a1 + 0.05, z0 - 0.03, z0 + h + 0.05, d0, d0 + 0.015, {"*": "tan_dark"})
        d1, d2 = d0 + 0.015, d0 + 0.05
        for lo, hi, zl, zh in ((a0, a0 + fr, z0, z0 + h), (a1 - fr, a1, z0, z0 + h),
                               (a0 + fr, a1 - fr, z0, z0 + fr), (a0 + fr, a1 - fr, z0 + h - fr, z0 + h)):
            self.box(lo, hi, zl, zh, d1, d2, {"*": "dark"})
        self.box(ac - mu / 2, ac + mu / 2, z0 + fr, z0 + h - fr, d1, d2, {"*": "dark"})
        inner = h - 2 * fr
        ph = (inner - 2 * mh) / 3
        z = z0 + fr
        for row, key in enumerate(("pane_lo", "pane_mid", "pane_hi")):     # bottom to top
            for lo, hi in ((a0 + fr, ac - mu / 2), (ac + mu / 2, a1 - fr)):
                self.box(lo, hi, z, z + ph, d1, d2 - 0.008, {"out": key, "*": "dark"})
            if row < 2:
                self.box(a0 + fr, a1 - fr, z + ph, z + ph + mh, d1, d2, {"*": "dark"})
            z += ph + mh
        if sill:
            self.box(a0 - 0.06, a1 + 0.06, z0 - 0.11, z0 - 0.03, d0, d0 + 0.07, {"*": "tan_light"})


# -- the house ------------------------------------------------------------------------------------
FRONT = 1.45                  # the walls' half depth
BAND_Z0, WALL_TOP = 2.0, 2.2
YE = 1.75                     # the eaves' half depth
FASCIA = 0.16
PITCH = 0.75                  # tan of the roof pitch (36.87 degrees)
COS, SIN = 0.8, 0.6
SLOPE = YE / COS              # length of a slope from the eave to the ridge, 2.1875
ZF = WALL_TOP + FASCIA        # the roof's top edge at the eaves
RIDGE_Z = ZF + YE * PITCH
RIDGE_UNDER = WALL_TOP + YE * PITCH
CAP_R = 0.15


def build(W, name, out, blend=None):
    kit.reset()
    tex = make_textures()
    mats = [kit.material("house_atlas", tex=tex["atlas"], rough=0.85),
            kit.material("house_roof_front", tex=tex["roof_front"], rough=0.9),
            kit.material("house_roof_back", tex=tex["roof_back"], rough=0.9),
            kit.material("house_ridge", tex=tex["ridge"], rough=0.8)]
    for m in mats:      # matte: at the default the white of the lights washes the red roof out
        m.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.1
    b = Builder()
    HX = W / 2                                     # the roof's half length, the footprint's
    CX = HX - 0.25                                 # the walls'

    # -- walls ---------------------------------------------------------------------------------
    # the front is dark slate, the wood panels and pillars stand in front of it
    b.box((-CX, -FRONT, 0), (CX, FRONT, WAINSCOT), {"y-": "slate", "z+": None, "*": "tan_dark"})
    b.box((-CX, -FRONT, WAINSCOT), (CX, FRONT, BAND_Z0), {"y-": "slate", "z+": None, "z-": None, "*": "tan"})
    b.box((-CX - 0.05, -FRONT - 0.07, BAND_Z0), (CX + 0.05, FRONT + 0.07, WALL_TOP), {"*": "slate"})
    # the base strip: dark all round, grey along the front between the wide pillars (as in the sprite)
    b.box((-CX - 0.05, -FRONT, 0), (CX + 0.05, FRONT + 0.03, 0.08), {"y-": None, "*": "dark"})
    xb = HX - 1 + 0.05
    b.box((-CX - 0.05, -FRONT - 0.03, 0), (-xb, -FRONT, 0.08), {"*": "dark"})
    b.box((xb, -FRONT - 0.03, 0), (CX + 0.05, -FRONT, 0.08), {"*": "dark"})
    b.box((-xb, -FRONT - 0.03, 0), (xb, -FRONT, 0.08), {"*": "grey"})
    # a pale rail along the sides and the back at the sill line
    rz0, rz1 = WAINSCOT - 0.02, WAINSCOT + 0.03
    b.box((-CX - 0.02, FRONT, rz0), (CX + 0.02, FRONT + 0.02, rz1), {"*": "tan_light"})
    for sx in (-1, 1):
        b.box((sx * CX, -FRONT, rz0), (sx * (CX + 0.02), FRONT + 0.02, rz1), {"*": "tan_light"})

    # the gable ends: wood up to the roof, a slatted vent in each
    def under(y):
        return WALL_TOP + PITCH * (YE - abs(y)) + 0.01
    prof = [(-1.5, WALL_TOP), (1.5, WALL_TOP), (1.5, under(1.5)), (0, RIDGE_UNDER + 0.01), (-1.5, under(1.5))]
    b.prism(prof, -CX, CX, {"*": "tan"})
    for sx in (-1, 1):
        g = Wall(b, (sx * CX, 0, 0), (sx, 0, 0))
        g.box(-0.3, 0.3, 2.62, 2.95, 0, 0.03, {"*": "slate"})
        for k in range(3):
            g.box(-0.25, 0.25, 2.67 + k * 0.1, 2.72 + k * 0.1, 0.03, 0.045, {"*": "dark"})

    # -- the back: plain, with a post at each corner ---------------------------------------------
    for sx in (-1, 1):
        x0, x1 = sorted((sx * (CX + 0.03), sx * (HX - 0.5)))
        b.box((x0, 1.2, 0), (x1, 1.5, WAINSCOT), {"*": "tan_dark"})
        b.box((x0, 1.2, WAINSCOT), (x1, 1.5, BAND_Z0), {"z-": None, "*": "tan"})
    # the gable walls' windows
    for sx in (-1, 1):
        Wall(b, (sx * CX, 0, 0), (sx, 0, 0)).window(0.0, 0.84, 0.0)

    # -- the front -------------------------------------------------------------------------------
    f = Wall(b, (0, -FRONT, 0), (0, -1, 0))        # a runs along +X, d goes towards -Y
    kinds = ["door", "window"] if W == 4 else ["window", "door", "window"]
    for i, kind in enumerate(kinds):
        c0 = -HX + 1 + i
        c1 = c0 + 1
        if kind == "window":
            f.box(c0, c1, 0, WAINSCOT + 0.02, -0.02, 0.02, {"out": "tan_dark", "*": "tan_dark"})
            f.box(c0, c1, 0.78, BAND_Z0, -0.02, 0.02, {"out": "tan", "*": "tan"})
            f.window((c0 + c1) / 2, 0.84, 0.02)
        else:
            fw = 0.0625                              # the dark frame, one sprite pixel wide
            f.box(c0, c0 + fw, 0, 1.86, -0.02, 0.05, {"*": "dark"})
            f.box(c1 - fw, c1, 0, 1.86, -0.02, 0.05, {"*": "dark"})
            f.box(c0 + fw, c1 - fw, 1.80, 1.86, -0.02, 0.05, {"*": "dark"})
            f.box(c0 + fw, c1 - fw, 0, 1.80, -0.05, 0.02, {"out": ("rect", "door"), "*": "red"})
            f.box(c0 - 0.04, c1 + 0.04, 1.90, 1.99, 0, 0.19, {"out": "grey", "top": "grey", "*": "slate"})
            kx = c0 + fw + 0.075                    # the pale knob on its slate plate
            b.cylinder(f.p(kx, 0.86, 0.026), 1, 0.045, 0.012, {"side": "slate", "cap": "slate"})
            b.cylinder(f.p(kx, 0.86, 0.043), 1, 0.03, 0.035, {"side": "pane_hi", "cap": "pane_hi"})
    # the front's pillars: a wide plain one and the slatted corner post, either side
    for sx in (-1, 1):
        xb = sx * (HX - 1)                           # the boundary of the middle columns
        w0, w1 = sorted((xb + sx * 0.05, xb + sx * 0.40))
        f.box(w0, w1, 0, BAND_Z0, -0.15, 0.05, {"out": ("rect", "wide"), "*": "tan"})
        x0, x1 = sorted((sx * (CX + 0.03), sx * (HX - 0.5)))
        side = "x-" if sx < 0 else "x+"
        b.box((x0, -1.5, 0), (x1, -1.2, POST_H), {"y-": ("rect", "slat"), side: ("rect", "slat"), "*": "tan"})

    # -- the roof --------------------------------------------------------------------------------
    def front_uv(p):                                  # u across (a tile = two periods), v up the slope
        s = (p.y + YE) / COS
        return (p.x + HX) * 2 - 0.0625, 0.625 + 2 * s

    def back_uv(p):
        return (p.x + HX) * 2 - 0.0625, 2 * (p.y / COS)

    def shell(sy, top_spec):
        """Half the roof shell (the front for sy -1, the back for 1): a parallelogram section
        from the soffit edge up to the ridge, with its fascia and a slate underside."""
        f0 = Vector((sy * YE, WALL_TOP))
        ru = Vector((0, RIDGE_UNDER))
        f1 = Vector((sy * YE, ZF))
        corners = []
        for i in range(8):
            x = HX if i & 1 else -HX
            q = f0 + (ru - f0) * (1 if i & 2 else 0) + (f1 - f0) * (1 if i & 4 else 0)
            corners.append((x, q.x, q.y))
        b.hexa(corners, {"x-": "slate", "x+": "slate", "y-": "slate", "y+": None, "z-": "slate", "z+": top_spec})
    shell(-1, ("fn", MAT_FRONT, front_uv))
    shell(1, ("fn", MAT_BACK, back_uv))

    def on_slope(sy, x, s, h):
        """A point on a slope: x, s up from the eave's top edge, h out of the surface."""
        n = Vector((0, sy * SIN, COS))
        return Vector((x, sy * (YE - s * COS), ZF + s * SIN)) + n * h

    for sy in (-1, 1):
        for sx in (-1, 1):
            # the slate verge board along the slope's edge
            xs = sorted((sx * (HX - 0.08), sx * (HX + 0.01)))
            c = [on_slope(sy, xs[i & 1], SLOPE if i & 2 else 0.04, 0.05 if i & 4 else -0.03) for i in range(8)]
            b.hexa(c, {"*": "slate"})
        # slate lines either side of the ridge cap: a flat strip on the slope
        s1, s2 = (YE - CAP_R - 0.07) / COS, (YE - CAP_R) / COS
        c = [on_slope(sy, -HX if not i & 1 else HX, s2 if i & 2 else s1, 0.012 if i & 4 else -0.02) for i in range(8)]
        b.hexa(c, {"*": "slate"})

    # the ridge cap: a half-round with short legs, along the whole ridge and a little beyond
    n_arc = 10
    zb = RIDGE_Z - PITCH * CAP_R - 0.02                # the legs end just inside the slopes
    arc = [(CAP_R * math.cos(math.pi * (1 - i / n_arc)), RIDGE_Z + CAP_R * math.sin(math.pi * (1 - i / n_arc)))
           for i in range(n_arc + 1)]
    path = [(-CAP_R, zb)] + arc + [(CAP_R, zb)]        # (y, z), from the front foot over the top
    dist = [0.0]
    for p, q in zip(path, path[1:]):
        dist.append(dist[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
    Lc = HX + 0.05
    inside = (0, 0, RIDGE_Z - 0.06)
    m = len(path)
    base = len(b.verts)
    for x in (-Lc, Lc):
        b.verts += [(x, y, z) for y, z in path]
    for i in range(m - 1):                              # vertices shared along the path: smooth shading
        quad = [base + i, base + m + i, base + m + i + 1, base + i + 1]
        pts = [Vector(b.verts[k]) for k in quad]
        if newell(pts).dot(sum(pts, Vector()) / 4 - Vector((pts[0].x, *inside[1:]))) < 0:
            quad.reverse()
        b.faces.append(tuple(quad))
        b.uvs.append([((b.verts[k][0] + HX) * 2 - 0.0625, dist[(k - base) % m] / dist[-1]) for k in quad])
        b.mats.append(MAT_RIDGE)
        b.smooth.append(True)
    for x in (-Lc, Lc):                                 # the closed ends: the cap's orange
        b.face([(x, y, z) for y, z in path], ("fn", MAT_RIDGE, lambda p: (0.5, 0.5)), [(0, 0)] * m, centre=inside)

    ob = b.build(name, mats)
    kit.export([ob], name, out=out, blend=blend)


OUT, BLEND = kit.cli(default=os.path.join(kit.ROOT, "godot", "assets", "town"))
build(4, "house_4", OUT)
build(5, "house_5", OUT, BLEND)
