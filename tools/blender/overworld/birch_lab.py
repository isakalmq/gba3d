# Professor Birch's lab in Littleroot Town (Emerald's LittlerootTown map, the 7 x 5
# metatile block at columns 3-9, rows 12-16) as a model for the 3D layer, built from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/birch_lab.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/littleroot/birch_lab.glb (then run `make godot` to import it);
# tools/blender/interior/preview.py renders it for review (use --outdoor). It stands in
# the same town as tools/blender/littleroot_house.py and follows its style: flat colours
# from the GBA palette, real roof tiles as geometry, no image files. The building is one
# object (one surface per material), the chimney another: only it is textured (cement, made
# here) and so only it carries UVs.
#
# Read off the sprite (112 x 80 px; X below is the model's, 16 px per tile):
#   front wall, from the left: a square slate corner pillar (X -3.38 .. -3.0, lit #9c9cb5)
#     with three ribbed bands (two dark grooves each); lavender plaster (#ced6ef) with tan
#     bricks (#bdbd84) showing through in a repeating 8 x 8 px pattern; two windows
#     (X -2.44 .. -1.56 and -1.44 .. -0.56): navy frames, 2 x 2 panes with the transom high
#     up, cyan glass whose lower panes fade to a light band and an olive sill line, each under
#     a green awning (#73ad39) with a pale front edge; the door bay (X 0 .. 2): two pairs of
#     slim light columns (X 0 .. 0.5 and 1.5 .. 2) with dark slate between and behind, the door
#     between the pairs (X 0.5 .. 1.5) under an olive panel (#a5ad7b); the door is green
#     (#73ad39, the awnings' paint) with a tall cyan slit on its right, a pull bar beside it,
#     a small cream lock plate on the left and a grey lower panel (the sprite dithers green
#     into grey); then plaster again and the right pillar. Along the bottom a khaki board
#     wainscot (boards 4 px wide, a light line on each, darker at the foot), a navy plinth
#     line and a grey footing; under the eave a slate band in shadow.
#   roof: a navy eave line on a slate fascia; nine rows of olive tiles (#a5ad7b / #bdbd84)
#     in a straight grid, two per tile across, grey joints (#84848c); along the top edge a
#     strip (navy line, olive with a row of navy dashes, pale, white) and a band of pale
#     panels (#d6dead, a white edge on each, olive bars). The sprite draws this ridge on the
#     front slope, as if seen from straight above; here it sits on the peak as a ridge vent:
#     navy drip edges, vent slots in its olive sides, a pale kerb and white sill, and the
#     frosted panels on its top, the same on both sides.
#   vent over columns 4-5: a squat housing with sloped sides carrying a short, wide round
#     duct; the duct's thick light rim is four segments with seams front, back, left and
#     right. It is hollow: inside, the far wall catches the light and the bottom is dark.
#
# The roof is a plain gable, 33 degrees like the house's main roof, with its ridge over the
# middle of the footprint and the same tiles on both slopes. The vent is a chimney astride
# the ridge, open down to the roof deck (0.56 deep), so the game camera (60 degrees down)
# sees its far wall and a dark floor as the sprite draws them. It is matte cement
# (roughness 1) with a tileable texture generated here (mottling, grain, pores and specks),
# so there is no image file to keep.
#
# Proportions are set for World3D's camera (60 degrees down, 40 degree fov, framing 10
# rows), compared with the GBA screen with the player on the door step: there the GBA
# shows the wall 1.75 tiles and the roof 3.2 tiles tall. A 60 degree camera shows any
# wall short and any roof deep, so the eaves are high (2.6, the house has 2.2) and barely
# overhang the walls. A gable under 60 degrees shows its back slope too, so the back eave
# is the top of the building on screen, about 5.4 rows above the foot of the front wall
# (the sprite is 5).
#
# Units are tiles. Origin: the middle of the 7 x 4 building footprint (columns 3-9, rows
# 13-16; row 12 is roof the player walks behind) at ground level; the front faces -Y.
#   X [-3.5, 3.5], Y [-2, 2]; the door is column 7, X [0.5, 1.5], as on the house.
#   walls at X +-3.33 and Y +-1.88, eaves and verges at the footprint's edges, the ridge
#   at Y 0.
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

OUT, BLEND = kit.cli(kit.LITTLEROOT_OUT)
kit.reset()

UP = Vector((0, 0, 1))

# -- materials (sRGB as the sprite has them, roughness) -------------------------------------
PALETTE = {
    "plaster": ("#ced6ef", 0.85),     # walls, columns
    "khaki": ("#bdbd84", 0.8),        # bricks, wainscot boards, the tiles' noses
    "olive": ("#a5ad7b", 0.75),       # roof tiles, skirting, the ridge vent, door panel
    "pillar": ("#9c9cb5", 0.7),       # corner pillars, sills, step
    "slate": ("#636b7b", 0.7),        # band under the eaves, fascia, barge boards, porch
    "navy": ("#424a6b", 0.6),         # frames, plinth, eave line, vent slots, the chimney's bottom
    "grey": ("#84848c", 0.9),         # roof deck (the tile joints), footing, kick plate
    "glass": ("#6bbdc6", 0.12),
    "glass_light": ("#a5d6e7", 0.15),
    "green": ("#73ad39", 0.6),        # awnings, door
    "white": ("#efeff7", 0.5),        # ridge vent sill and panel edges, awning edges
    "frosted": ("#d6dead", 0.35),     # ridge vent panels and kerb, wainscot battens, lock plate
}
MAT = {k: kit.material(k, base=c, rough=r) for k, (c, r) in PALETTE.items()}


def cement_texture(path, n=256, seed=11):
    """A tileable grey cement texture (sRGB): soft mottling, a fine sandy grain, small dark
    pores and a few light specks. Saved as a JPEG; returns its mean in linear light."""
    rng = np.random.default_rng(seed)
    f = np.fft.fftfreq(n)
    fr = np.hypot(*np.meshgrid(f, f))
    fr[0, 0] = 1.0

    def noise(beta):
        """Unit-variance noise with a 1/f^beta power spectrum; periodic, so it tiles."""
        spec = fr ** (-beta / 2)
        spec[0, 0] = 0.0
        x = np.real(np.fft.ifft2(np.fft.fft2(rng.standard_normal((n, n))) * spec))
        return (x - x.mean()) / x.std()

    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)

    def dots(count, r0, r1):
        out = np.zeros((n, n), np.float32)
        for cx, cy, r in zip(rng.uniform(0, n, count), rng.uniform(0, n, count), rng.uniform(r0, r1, count)):
            dx = (xx - cx + n / 2) % n - n / 2
            dy = (yy - cy + n / 2) % n - n / 2
            out = np.maximum(out, np.clip(1.0 - np.hypot(dx, dy) / r, 0.0, 1.0))
        return out

    v = 0.88 + 0.022 * noise(2.6) + 0.025 * noise(0.8)
    v = v - 0.3 * dots(240, 0.8, 1.9) + 0.07 * dots(160, 0.6, 1.3)
    v = np.clip(v, 0.0, 1.0).astype(np.float32)
    img = bpy.data.images.new("cement", n, n)
    img.pixels = np.dstack([v, v, v, np.ones_like(v)]).ravel()
    img.filepath_raw = path
    img.file_format = "JPEG"
    img.save(quality=90)
    return float(np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4).mean())


def tint_for(target, mean_lin):
    """The tint that brings a texture whose linear mean is mean_lin to the sRGB target."""
    def srgb(v):
        return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
    return tuple(round(255 * min(1.0, srgb(v / mean_lin))) for v in kit.rgb(target))


# the chimney: matte cement, one generated texture tinted per part (bump: pores in relief)
CEMENT_TEX = os.path.join(kit._TMP, "cement.jpg")
CEMENT_MEAN = cement_texture(CEMENT_TEX)
for k, (c, bump) in {"cement": ("#c6c9cf", 3.0), "cement_inner": ("#979aa3", 0.0)}.items():
    MAT[k] = kit.material(k, tex=CEMENT_TEX, tint=tint_for(c, CEMENT_MEAN), rough=1.0, bump=bump)


# -- mesh builder: everything goes into one bmesh ---------------------------------------------
# Hexahedron corner i sits at (bit0: +e1, bit1: +e2, bit2: +e3); faces in HEXA order are
# -e1, +e1, -e2, +e2, -e3, +e3.
HEXA = [(0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4), (2, 6, 7, 3), (0, 2, 3, 1), (4, 5, 7, 6)]


def newell(pts):
    n = Vector()
    for a, b in zip(pts, pts[1:] + pts[:1]):
        n += Vector(((a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y)))
    return n


class Mesh:
    def __init__(self):
        self.bm = bmesh.new()
        self.mats = []

    def _mi(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def convex(self, pts, faces, mat):
        """A convex piece: each face is turned to point away from the piece's centre."""
        pts = [Vector(p) for p in pts]
        vs = [self.bm.verts.new(p) for p in pts]
        c = sum(pts, Vector()) / len(pts)
        mi = self._mi(mat)
        for f in faces:
            q = [pts[i] for i in f]
            fc = sum(q, Vector()) / len(q)
            idx = list(f) if newell(q).dot(fc - c) >= 0 else list(reversed(f))
            self.bm.faces.new([vs[i] for i in idx]).material_index = mi

    def hexa(self, c, mat, skip=()):
        self.convex(c, [f for i, f in enumerate(HEXA) if i not in skip], mat)

    def box(self, lo, hi, mat, skip=()):
        self.hexa([Vector((hi[0] if i & 1 else lo[0], hi[1] if i & 2 else lo[1], hi[2] if i & 4 else lo[2]))
                   for i in range(8)], mat, skip)

    def fbox(self, f, u0, u1, v0, v1, w0, w1, mat, skip=()):
        """A box in a frame's (u, v, w) coordinates."""
        self.hexa([f.at(u1 if i & 1 else u0, v1 if i & 2 else v0, w1 if i & 4 else w0) for i in range(8)], mat, skip)

    def qhexa(self, f, ua0, ub0, ua1, ub1, v0, v1, wb, wt, mat):
        """Between row v0 (u from ua0 to ub0) and row v1 (ua1 .. ub1); w as (under, over) at each row."""
        c = []
        for i in range(8):
            right, top, over = i & 1, (i >> 1) & 1, (i >> 2) & 1
            u = (ub1 if right else ua1) if top else (ub0 if right else ua0)
            c.append(f.at(u, v1 if top else v0, (wt if top else wb)[over]))
        self.hexa(c, mat)

    def prism(self, poly, d, mat):
        """A convex polygon (3D points) extruded by the vector d."""
        n = len(poly)
        pts = [Vector(p) for p in poly] + [Vector(p) + Vector(d) for p in poly]
        faces = [list(range(n)), list(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        self.convex(pts, faces, mat)

    def cylinder(self, p0, p1, r, mat, segs=10, rot=0.0):
        p0, p1 = Vector(p0), Vector(p1)
        ax = (p1 - p0).normalized()
        t = ax.cross(UP if abs(ax.z) < 0.9 else Vector((1, 0, 0))).normalized()
        b = ax.cross(t)
        ring = [t * math.cos(rot + math.tau * i / segs) + b * math.sin(rot + math.tau * i / segs) for i in range(segs)]
        pts = [p0 + v * r for v in ring] + [p1 + v * r for v in ring]
        faces = [list(range(segs)), list(range(segs, 2 * segs))] + \
            [(i, (i + 1) % segs, segs + (i + 1) % segs, segs + i) for i in range(segs)]
        self.convex(pts, faces, mat)

    def lathe(self, centre, profile, a0, a1, steps, mat):
        """Spin a closed (r, z) profile about the vertical through centre from a0 to a1
        degrees; a part turn is capped at both ends."""
        full = abs(a1 - a0) >= 359.999
        cx, cy, cz = centre
        n, count = len(profile), steps if full else steps + 1
        rings = []
        for k in range(count):
            a = math.radians(a0 + (a1 - a0) * k / steps)
            rings.append([self.bm.verts.new((cx + r * math.cos(a), cy + r * math.sin(a), cz + z)) for r, z in profile])
        mi, new = self._mi(mat), []
        for k in range(steps):
            A, B = rings[k], rings[(k + 1) % count]
            for i in range(n):
                j = (i + 1) % n
                new.append(self.bm.faces.new([A[i], A[j], B[j], B[i]]))
        if not full:
            new += [self.bm.faces.new(rings[0]), self.bm.faces.new(rings[-1])]
        for f in new:
            f.material_index = mi
        bmesh.ops.recalc_face_normals(self.bm, faces=new)

    def plate_with_hole(self, cx, cy, hx, hy, z, r, mat, segs=32):
        """A horizontal rectangle (half sizes hx, hy) at height z, facing up, with a round
        hole of radius r: each hole vertex is joined to its spoke's end on the rectangle,
        and the corners go in between."""
        mi = self._mi(mat)
        corners = sorted((math.atan2(sy * hy, sx * hx) % math.tau, (sx, sy)) for sx in (-1, 1) for sy in (-1, 1))
        inner, outer = [], []
        for k in range(segs):
            a = math.tau * k / segs
            c, s = math.cos(a), math.sin(a)
            t = min(hx / abs(c) if abs(c) > 1e-9 else 1e9, hy / abs(s) if abs(s) > 1e-9 else 1e9)
            inner.append(self.bm.verts.new((cx + r * c, cy + r * s, z)))
            outer.append(self.bm.verts.new((cx + t * c, cy + t * s, z)))
        for k in range(segs):
            a0, a1 = math.tau * k / segs, math.tau * (k + 1) / segs
            mid = [self.bm.verts.new((cx + sx * hx, cy + sy * hy, z)) for a, (sx, sy) in corners if a0 < a < a1]
            ring = [inner[k], outer[k]] + mid + [outer[(k + 1) % segs], inner[(k + 1) % segs]]
            if newell([v.co for v in ring]).z < 0:
                ring.reverse()
            self.bm.faces.new(ring).material_index = mi

    def build(self, name):
        me = bpy.data.meshes.new(name)
        self.bm.normal_update()
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(MAT[m])
        ob = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(ob)
        kit.smooth(ob, angle=40)          # boxes stay flat, the round duct and columns smooth
        return ob


class Frame:
    """A roof plane: eave midpoint p0, facing horizontal direction d, pitch in degrees.
    u runs along the eave (to the right seen from outside), v up the slope, w out of it."""

    def __init__(self, p0, d, pitch):
        self.p0 = Vector(p0)
        d = Vector(d).normalized()
        p = math.radians(pitch)
        self.U = UP.cross(d)
        self.V = -d * math.cos(p) + UP * math.sin(p)
        self.W = self.U.cross(self.V)

    def at(self, u, v, w=0.0):
        return self.p0 + self.U * u + self.V * v + self.W * w


class Wall:
    """A wall face: a point on it and its outward normal. a runs along the wall (to the
    right seen from outside), z up, d out of the wall."""

    def __init__(self, origin, n):
        self.o, self.n = Vector(origin), Vector(n)
        self.r = UP.cross(self.n)

    def at(self, a, z, d=0.0):
        return self.o + self.r * a + UP * z + self.n * d

    def box(self, m, a0, a1, z0, z1, d0, d1, mat, open_back=False):
        m.hexa([self.at(a1 if i & 1 else a0, z1 if i & 2 else z0, d1 if i & 4 else d0) for i in range(8)],
               mat, skip=(4,) if open_back else ())


# -- dimensions ---------------------------------------------------------------------------------
EX = 3.5                          # verges: the footprint's sides
EY = 1.97                         # eaves, front and back: they barely overhang the walls
SX, FY = 3.33, 1.88               # wall faces
PX0, PX1 = 3.0, 3.38              # corner pillars (|X|); they stand 0.05 proud of both walls
PY0, PY1 = FY - 0.33, FY + 0.05
BAY0, BAY1, BAY_D = 0.0, 2.0, 0.30   # the door bay (X) and how far it is set back
DOOR0, DOOR1 = 0.5, 1.5           # the door frame: column 7
FOOT, PLINTH, SKIRT, WAIN = 0.05, 0.15, 0.28, 0.70
SILL, WIN_TOP = 0.96, 1.92        # window frames
DOOR_TOP = 2.00                   # outside of the door frame; the leaf is 1.86 tall
LINTEL = 2.30                     # the slate band under the eaves starts here

EAVE_Z = 2.60                     # top of the roof deck at the eaves
PITCH = 33.0                      # both slopes, as the house's main roof
P = math.radians(PITCH)
DECK = 0.08
TILE_T = 0.035
TILE_JOINT, TILE_LIP = 0.04, 0.055   # grey joint under each row, light nose at each tile's foot
COLS = 14                         # tiles and ridge vent panels across: two per map tile
COL_W = 6.9 / COLS
TILE_GAP = 0.036
ROWS = 8                          # tile rows on each slope


def roof_z(y):
    """Top of the roof deck over y."""
    return EAVE_Z + (EY - abs(y)) * math.tan(P)


def deck_under(y):
    return roof_z(y) - DECK / math.cos(P)


Z_R = roof_z(0)                   # the deck at the ridge
BAND_TOP = deck_under(FY) - 0.005
V_R = EY / math.cos(P)            # eave to ridge along a slope

# the ridge vent along the peak: CAP_A either side of the ridge, sides CAP_H over the deck
CAP_A, CAP_H, CAP_PITCH = 0.42, 0.32, 12.0
Z_CF = roof_z(CAP_A)              # the deck at its sides
Z_CS = Z_CF + CAP_H               # top of its sides
Z_CP = Z_CS + CAP_A * math.tan(math.radians(CAP_PITCH))   # its peak
V_CAP = (EY - CAP_A) / math.cos(P)                         # its sides, along a slope
ROW = V_CAP / ROWS
PANEL_ROWS = 3

# the chimney astride the ridge over columns 4-5: a housing with leaning sides, a drum with a
# thick rim on it, open down to just over the deck
VX = -1.53                         # its axis, on the ridge
HX, HY, HK = 0.92, 0.80, 0.12      # housing half sizes at the roof, how far its sides lean in
Z_HB = roof_z(HY) - 0.06           # housing bottom (buried in the roof)
Z_HT = Z_R + 0.28                  # housing top
HU0, HU1 = VX - HX, VX + HX
H_IN = HK * (Z_CP - Z_HB) / (Z_HT - Z_HB)   # how far in its sides are at the ridge vent's peak
R_TUBE, R_HOLE, R_BODY, R_IN, R_OUT = 0.37, 0.45, 0.60, 0.36, 0.68
Z_S = Z_HT + 0.14                  # drum top, rim bottom
Z_RIM = Z_S + 0.15
Z_FLOOR = Z_R + 0.01
Z_SOOT = Z_FLOOR + 0.22            # dark below this inside


m = Mesh()
FRONT = Wall((0, -FY, 0), (0, -1, 0))     # a = X
BACK = Wall((0, FY, 0), (0, 1, 0))        # a = -X
RIGHT = Wall((SX, 0, 0), (1, 0, 0))       # a = Y
LEFT = Wall((-SX, 0, 0), (-1, 0, 0))      # a = -Y


# -- body: plaster solids under the roof, the door bay set back ------------------------------
def body(x0, x1, y0):
    zf, zr, zb = deck_under(y0) - 0.01, deck_under(0) - 0.02, deck_under(FY) - 0.01
    m.prism([(x0, y0, 0), (x0, FY, 0), (x0, FY, zb), (x0, 0, zr), (x0, y0, zf)], (x1 - x0, 0, 0), "plaster")


body(-SX, BAY0, -FY)
body(BAY0, BAY1, -FY + BAY_D)
body(BAY1, SX, -FY)
m.box((BAY0, -FY - 0.025, LINTEL), (BAY1, -FY + BAY_D, deck_under(-FY) - 0.01), "slate")    # over the bay

# footing, plinth, the band under the eaves
m.box((-PX1 - 0.04, -PY1 - 0.04, 0), (PX1 + 0.04, PY1 + 0.04, FOOT), "grey")
for w, a0, a1 in ((FRONT, -PX0, BAY0), (FRONT, BAY1, PX0), (BACK, -PX0, PX0), (RIGHT, -PY0, PY0), (LEFT, -PY0, PY0)):
    w.box(m, a0, a1, FOOT, PLINTH, -0.02, 0.025, "navy", open_back=True)
for w, a in ((FRONT, SX), (BACK, SX), (RIGHT, FY), (LEFT, FY)):
    w.box(m, -a, a, LINTEL, BAND_TOP, -0.02, 0.025, "slate", open_back=True)


# -- wainscot: khaki boards with a light line at each board's left edge, darker at the foot --
def wainscot(w, a0, a1):
    w.box(m, a0, a1, PLINTH, SKIRT, -0.02, 0.03, "olive", open_back=True)
    w.box(m, a0, a1, SKIRT, WAIN, -0.02, 0.018, "khaki", open_back=True)
    a = a0
    while a < a1 - 0.05:
        w.box(m, a, min(a + 0.035, a1), PLINTH + 0.01, WAIN, 0.0, 0.034, "frosted", open_back=True)
        a += 0.25


for w, a0, a1 in ((FRONT, -PX0, BAY0), (FRONT, BAY1, PX0), (BACK, -PX0, PX0), (RIGHT, -PY0, PY0), (LEFT, -PY0, PY0)):
    wainscot(w, a0, a1)

# -- tan bricks showing through the plaster: the sprite's 8 x 8 px pattern (two px a brick,
#    rows two px apart), anchored at the wall's left edge and the band -----------------------
BRICKS = [[(3, 5)], [(1, 3), (7, 9)], [(-1, 1), (5, 7)], [(2, 4), (6, 7)]]
BRICK_ROW, BRICK_H = 0.17, 0.075


def bricks(w, a0, a1, anchor, z_lo):
    k = 0
    while True:
        z1 = LINTEL - 0.05 - k * BRICK_ROW
        z0 = z1 - BRICK_H
        if z0 < z_lo:
            break
        n = math.floor((a0 - anchor) / 0.5) - 1
        while anchor + n * 0.5 < a1:
            base = anchor + n * 0.5
            for p0, p1 in BRICKS[k % 4]:
                b0, b1 = max(base + p0 / 16 + 0.004, a0), min(base + p1 / 16 - 0.004, a1)
                if b1 - b0 > 0.03:
                    w.box(m, b0, b1, z0, z1, -0.005, 0.012, "khaki", open_back=True)
            n += 1
        k += 1


Z_BRICK_LO = WAIN + 0.12
bricks(FRONT, -PX0, -2.49, -PX0, Z_BRICK_LO)
bricks(FRONT, -0.51, BAY0, -PX0, Z_BRICK_LO)
bricks(FRONT, BAY1, PX0, -PX0, Z_BRICK_LO)
for w in (RIGHT, LEFT):
    bricks(w, -PY0, -0.5, -PY0, Z_BRICK_LO)
    bricks(w, 0.5, PY0, -PY0, Z_BRICK_LO)
bricks(BACK, -PX0, -2.01, -PX0, Z_BRICK_LO)
bricks(BACK, -0.99, 0.99, -PX0, Z_BRICK_LO)
bricks(BACK, 2.01, PX0, -PX0, Z_BRICK_LO)

# -- corner pillars: slate, with three ribbed bands of two grooves each ------------------------
GROOVES = []
for zc in (0.50, 1.27, 2.04):
    GROOVES += [(zc - 0.065, zc - 0.03), (zc + 0.03, zc + 0.065)]
for sx in (-1, 1):
    for sy in (-1, 1):
        x0, x1 = sorted((sx * PX0, sx * PX1))
        y0, y1 = sorted((sy * PY0, sy * PY1))
        top = BAND_TOP
        m.box((x0 + 0.025, y0 + 0.025, 0), (x1 - 0.025, y1 - 0.025, top), "navy")
        z = 0.0
        for g0, g1 in [g for g in GROOVES if g[1] < top] + [(top, top)]:
            m.box((x0, y0, z), (x1, y1, g0), "pillar")
            z = g1


# -- windows: navy frames, 2 x 2 panes with the transom high up; a green awning at the front,
#    a slate drip cap elsewhere ------------------------------------------------------------------
def window(w, a, awning, width=0.875, z0=SILL, z1=WIN_TOP):
    h0, h1 = a - width / 2, a + width / 2
    fr = 0.0625
    w.box(m, h0 + 0.03, h1 - 0.03, z0 + 0.03, z1 - 0.03, -0.01, 0.012, "glass", open_back=True)
    zt = z1 - (z1 - z0) * 0.3                         # transom
    # lower panes: a light band, and the room's sill seen through the glass at the foot
    lo = z0 + fr
    w.box(m, h0 + fr, h1 - fr, lo, lo + 0.17, -0.005, 0.016, "olive", open_back=True)
    w.box(m, h0 + fr, h1 - fr, lo + 0.17, lo + 0.26, -0.005, 0.016, "glass_light", open_back=True)
    for b0, b1, c0, c1 in ((h0, h0 + fr, z0, z1), (h1 - fr, h1, z0, z1), (h0, h1, z0, z0 + fr),
                           (h0, h1, z1 - fr, z1), (a - 0.05, a + 0.05, z0, z1), (h0, h1, zt - 0.03, zt + 0.03)):
        w.box(m, b0, b1, c0, c1, -0.01, 0.05, "navy", open_back=True)
    w.box(m, h0 - 0.04, h1 + 0.04, z0 - 0.06, z0, -0.01, 0.09, "pillar", open_back=True)        # sill
    if not awning:
        w.box(m, h0 - 0.04, h1 + 0.04, z1, z1 + 0.06, -0.01, 0.05, "slate", open_back=True)     # drip cap
        return
    # awning: slopes down and out from the wall, pale front edge
    zw, zf, dd, th = z1 + 0.25, z1 + 0.15, 0.16, 0.05
    c = []
    for i in range(8):
        aa = h1 + 0.02 if i & 1 else h0 - 0.02
        d = dd if i & 4 else -0.01
        top = zw + (zf - zw) * (d / dd)
        c.append(w.at(aa, top if i & 2 else top - th, d))
    m.hexa(c, "green")
    w.box(m, h0 - 0.025, h1 + 0.025, zf - th - 0.015, zf + 0.008, dd - 0.015, dd + 0.012, "white")


window(FRONT, -2.0, True)
window(FRONT, -1.0, True)
window(RIGHT, 0.0, False)
window(LEFT, 0.0, False)
window(BACK, -1.5, False)
window(BACK, 1.5, False)

# -- door bay: two pairs of slim light columns flush with the wall, slate between and behind,
#    the door under an olive panel ---------------------------------------------------------------
YB = -FY + BAY_D                                     # back of the bay
m.box((BAY0, YB - 0.015, FOOT), (BAY1, YB, LINTEL), "slate")
m.box((BAY0, -FY - 0.02, FOOT), (BAY0 + 0.015, YB, LINTEL), "slate")
m.box((BAY1 - 0.015, -FY - 0.02, FOOT), (BAY1, YB, LINTEL), "slate")
for x in (0.125, 0.375, 1.625, 1.875):
    m.box((x - 0.065, -FY - 0.02, PLINTH), (x + 0.065, -FY + 0.11, LINTEL), "plaster")
    m.box((x - 0.075, -FY - 0.03, FOOT), (x + 0.075, -FY + 0.12, PLINTH), "navy")
m.box((0.42, -EY - 0.02, 0), (1.58, YB, 0.08), "pillar")                       # step
# door: navy frame, green leaf with a grey lower panel, glass slit and pull bar on the right
m.box((DOOR0, YB - 0.03, FOOT), (DOOR1, YB - 0.01, DOOR_TOP), "navy")
for x0, x1, z0, z1 in ((DOOR0, DOOR0 + 0.0625, FOOT, DOOR_TOP), (DOOR1 - 0.0625, DOOR1, FOOT, DOOR_TOP),
                       (DOOR0, DOOR1, DOOR_TOP - 0.06, DOOR_TOP)):
    m.box((x0, YB - 0.09, z0), (x1, YB - 0.01, z1), "navy")
D0, D1 = DOOR0 + 0.0625, DOOR1 - 0.0625
m.box((D0, YB - 0.06, 0.08), (D1, YB - 0.03, 0.46), "grey")
m.box((D0, YB - 0.06, 0.46), (D1, YB - 0.03, DOOR_TOP - 0.06), "green")
m.box((1.0625, YB - 0.075, 0.34), (1.3125, YB - 0.06, 1.72), "slate")              # slit frame
m.box((1.11, YB - 0.085, 0.39), (1.1875, YB - 0.075, 1.67), "glass")
m.box((1.1875, YB - 0.085, 0.39), (1.265, YB - 0.075, 1.67), "glass_light")
m.box((1.0, YB - 0.1, 0.58), (1.04, YB - 0.06, 1.56), "olive")                       # pull bar
m.box((0.585, YB - 0.07, 0.88), (0.705, YB - 0.06, 1.0), "navy")                    # lock plate
m.box((0.6, YB - 0.095, 0.895), (0.69, YB - 0.07, 0.985), "frosted")
m.box((DOOR0, YB - 0.05, DOOR_TOP), (DOOR1, YB - 0.01, LINTEL), "olive")            # panel above


# -- roof: a gable with the same tiles on both slopes ------------------------------------------
F = Frame((0, -EY, EAVE_Z), (0, -1, 0), PITCH)     # u = X
B = Frame((0, EY, EAVE_Z), (0, 1, 0), PITCH)       # u = -X
m.fbox(F, -EX, EX, 0, V_R, -DECK, 0, "grey")       # decks: grey, showing between the tiles as joints
m.fbox(B, -EX, EX, 0, V_R, -DECK, 0, "grey")


def tiles(f, sx):
    """Flat tiles in a straight grid (the joints line up row to row, as in the sprite) with
    the grey deck showing between them; each has a raised light nose along its foot. sx is
    the sign of X along the slope's u. Tiles the chimney housing covers are left out."""
    v_h = (EY - HY + 0.1) / math.cos(P)
    for i in range(ROWS):
        v0, v1 = i * ROW + TILE_JOINT, (i + 1) * ROW
        for j in range(COLS):
            u0 = -EX + 0.05 + j * COL_W + TILE_GAP / 2
            u1 = u0 + COL_W - TILE_GAP
            x0, x1 = sorted((sx * u0, sx * u1))
            if v0 >= v_h and x0 >= HU0 + 0.1 and x1 <= HU1 - 0.1:
                continue
            m.fbox(f, u0, u1, v0 + TILE_LIP, v1, 0.0, TILE_T, "olive")
            m.fbox(f, u0, u1, v0, v0 + TILE_LIP, 0.0, TILE_T + 0.012, "khaki")


tiles(F, 1)
tiles(B, -1)

# eaves: slate fascia with a navy gutter line under it; slate barge boards on the verges
for sy in (-1, 1):
    y0, y1 = sorted((sy * (EY + 0.02), sy * (EY - 0.05)))
    m.box((-EX - 0.045, y0, EAVE_Z - 0.15), (EX + 0.045, y1, EAVE_Z + 0.03), "slate")
    y0, y1 = sorted((sy * (EY + 0.03), sy * (EY - 0.03)))
    m.box((-EX - 0.05, y0, EAVE_Z - 0.18), (EX + 0.05, y1, EAVE_Z - 0.13), "navy")
for su in (-1, 1):    # (their faces are staggered: coplanar faces flicker in Godot)
    u0, u1 = sorted((su * (EX - 0.04), su * (EX + 0.03)))
    m.fbox(F, u0, u1, -0.04, V_R + 0.02, -DECK - 0.1, 0.09, "slate")
    u0, u1 = sorted((su * (EX - 0.035), su * (EX + 0.025)))
    m.fbox(B, u0, u1, -0.04, V_R + 0.02, -DECK - 0.1, 0.09, "slate")


# ridge vent: an olive ridge along the peak, split by the chimney (its ends buried in the
# housing), slate end blocks at the verges
def cap_section(grow=0.0):
    a = CAP_A + grow
    return [(-a, Z_CF - 0.06), (-a, Z_CS + grow), (0, Z_CP + 1.5 * grow), (a, Z_CS + grow), (a, Z_CF - 0.06)]


SU0, SU1 = -EX + 0.05, EX - 0.05
for x0, x1 in ((SU0, HU0 + H_IN + 0.04), (HU1 - H_IN - 0.04, SU1)):
    m.prism([(x0, y, z) for y, z in cap_section()], (x1 - x0, 0, 0), "olive")
for sx in (-1, 1):
    x0, x1 = sorted((sx * (EX - 0.07), sx * (EX + 0.04)))
    m.prism([(x0, y, z) for y, z in cap_section(0.03)], (x1 - x0, 0, 0), "slate")

TRIM = ((SU0, HU0 + H_IN), (HU1 - H_IN, SU1))     # its trim runs up to the housing
V_TOP = CAP_A / math.cos(math.radians(CAP_PITCH))
PANEL_ROW = (V_TOP - 0.105) / PANEL_ROWS
for s, f in ((-1, F), (1, B)):
    side = Wall((0, s * CAP_A, 0), (0, s, 0))                 # a = -s X, like u on the slope
    top = Frame((0, s * CAP_A, Z_CS), (0, s, 0), CAP_PITCH)   # the vent's top, v up to the peak
    for x0, x1 in TRIM:
        a0, a1 = sorted((-s * x0, -s * x1))
        # foot: a navy drip edge on the top row of tiles; sides: olive with a row of vent
        # slots (navy behind olive bars), a pale kerb; a white sill along the top edge
        m.fbox(f, a0, a1, V_CAP - 0.07, V_CAP + 0.01, 0.02, 0.07, "navy")
        side.box(m, a0, a1, Z_CF + 0.12, Z_CF + 0.22, -0.01, 0.008, "navy", open_back=True)
        side.box(m, a0, a1, Z_CF + 0.04, Z_CF + 0.13, -0.01, 0.03, "olive", open_back=True)
        side.box(m, a0, a1, Z_CF + 0.21, Z_CF + 0.255, -0.01, 0.03, "olive", open_back=True)
        for j in range(COLS + 1):
            c = -EX + 0.05 + j * COL_W
            b0, b1 = max(c - COL_W / 4, a0), min(c + COL_W / 4, a1)
            if b1 - b0 > 0.02:
                side.box(m, b0, b1, Z_CF + 0.13, Z_CF + 0.21, -0.01, 0.03, "olive", open_back=True)
        side.box(m, a0, a1, Z_CF + 0.255, Z_CS + 0.005, -0.01, 0.035, "frosted", open_back=True)
        m.fbox(top, a0, a1, -0.035, 0.06, -0.02, 0.025, "white")
        # frosted panels, a white edge on each, the olive top showing between them as bars
        for i in range(PANEL_ROWS):
            v0 = 0.075 + i * PANEL_ROW
            for j in range(COLS):
                u0 = -EX + 0.05 + j * COL_W
                p0, p1 = max(u0 + 0.03, a0), min(u0 + COL_W - 0.03, a1)
                if p1 - p0 < 0.08:
                    continue
                m.fbox(top, p0, p1, v0 + 0.015, v0 + PANEL_ROW - 0.015, 0.0, 0.02, "frosted")
                if u0 + 0.03 >= a0:
                    m.fbox(top, u0 + 0.03, u0 + 0.08, v0 + 0.015, v0 + PANEL_ROW - 0.015, 0.02, 0.028, "white")
for x0, x1 in TRIM:
    m.box((x0, -0.06, Z_CP - 0.05), (x1, 0.06, Z_CP + 0.04), "slate")     # ridge line

# gable vents
for w in (RIGHT, LEFT):
    w.box(m, -0.26, 0.26, 2.95, 3.33, -0.01, 0.04, "slate", open_back=True)
    w.box(m, -0.2, 0.2, 3.0, 3.28, 0.0, 0.045, "navy", open_back=True)
    for k in range(3):
        z = 3.03 + k * 0.085
        w.box(m, -0.2, 0.2, z, z + 0.04, 0.03, 0.07, "pillar", open_back=True)

# -- the chimney: matte cement, hollow ------------------------------------------------------------
# A mesh of its own, so only it carries UVs (for the cement texture).
ch = Mesh()
# housing: a frustum astride the ridge, open at the top; a plate with a round hole closes it
c = [Vector((VX + (1 if i & 1 else -1) * (HX - (HK if i & 4 else 0)),
             (1 if i & 2 else -1) * (HY - (HK if i & 4 else 0)), Z_HT if i & 4 else Z_HB)) for i in range(8)]
ch.hexa(c, "cement", skip=(4, 5))
ch.plate_with_hole(VX, 0.0, HX - HK, HY - HK, Z_HT, R_HOLE, "cement")
# drum on the plate; inside it a tube down to just over the deck: cement, sooty (navy, the
# sprite's dark) in its lower part and on its floor
ch.lathe((VX, 0, 0), [(R_HOLE + 0.005, Z_HT - 0.03), (R_BODY, Z_HT - 0.03), (R_BODY, Z_S), (R_HOLE + 0.005, Z_S)],
         0, 360, 32, "cement")
ch.lathe((VX, 0, 0), [(R_TUBE, Z_SOOT), (R_HOLE - 0.005, Z_SOOT), (R_HOLE - 0.005, Z_S - 0.005), (R_TUBE, Z_S - 0.005)],
         0, 360, 32, "cement_inner")
ch.lathe((VX, 0, 0), [(R_TUBE, Z_FLOOR - 0.03), (R_HOLE - 0.005, Z_FLOOR - 0.03), (R_HOLE - 0.005, Z_SOOT),
                      (R_TUBE, Z_SOOT)], 0, 360, 32, "navy")
ch.cylinder((VX, 0, Z_FLOOR - 0.03), (VX, 0, Z_FLOOR), R_TUBE + 0.03, "navy", segs=16)
# the thick rounded rim in four segments, seams front, back, left and right
RIM = [(R_IN, Z_S + 0.02), (R_IN, Z_RIM - 0.06), (R_IN + 0.04, Z_RIM - 0.015), (0.46, Z_RIM), (0.58, Z_RIM),
       (R_OUT - 0.035, Z_RIM - 0.03), (R_OUT, Z_RIM - 0.09), (R_OUT - 0.005, Z_S + 0.03), (R_OUT - 0.045, Z_S),
       (0.42, Z_S)]
for k in range(4):
    ch.lathe((VX, 0, 0), RIM, k * 90 + 2.2, (k + 1) * 90 - 2.2, 7, "cement")

lab = m.build("BirchLab")
chimney = ch.build("BirchLabChimney")
kit.uv_box(chimney, scale=0.8)
print(f"roof: gable {PITCH:.0f} deg, ridge deck Z {Z_R:.3f}, ridge vent peak {Z_CP:.3f}, tile row {ROW:.3f}; "
      f"chimney axis ({VX}, 0), housing top {Z_HT:.2f}, rim top {Z_RIM:.2f}, depth {Z_RIM - Z_FLOOR:.2f}")
kit.export([lab, chimney], "birch_lab", OUT, BLEND)
