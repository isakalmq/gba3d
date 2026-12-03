# Professor Birch's lab in Littleroot Town (Emerald's LittlerootTown map, the 7 x 5
# metatile block at columns 3-9, rows 12-16) as a model for the 3D layer, built from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/birch_lab.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/littleroot/birch_lab.glb (then run `make godot` to import it);
# tools/blender/interior/preview.py renders it for review (use --outdoor). It stands in
# the same town as tools/blender/littleroot_house.py and follows its style: flat colours
# from the GBA palette, real roof tiles as geometry, no textures. Everything is joined into
# one object (one surface per material).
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
#     in a straight grid, two per tile across, grey joints (#84848c); above them a strip
#     (navy line, olive with a row of navy dashes, pale, white) and then a band of pale
#     panels (#d6dead, a white edge on each, olive bars) right under the top edge. The
#     dashes are vent slots in a flashing apron, the white line the skylight's sill and the
#     pale band a frosted-glass skylight that runs the length of the ridge.
#   vent over columns 4-5: a squat slate housing with sloped sides carrying a short, wide
#     round duct; the duct's thick light rim is four segments with seams front, back, left
#     and right; dark inside.
#
# Proportions are set for World3D's camera (60 degrees down, 40 degree fov, framing 10
# rows), compared with the GBA screen with the player on the door step: there the GBA
# shows the wall 1.75 tiles and the roof 3.2 tiles tall (wall/roof 55%), the house 28%.
# A 60 degree camera shows any wall short and any roof deep, so the eaves are high (2.7,
# the house has 2.2) and overhang the front wall by only 0.09, and the ridge is low (3.85)
# and forward: on screen the wall/roof is about 40% and the top ends 5.8 tiles above the
# player (GBA 5.4, the house 5.8). The roof is not a symmetric gable: the front slope
# (20.5 degrees) rises to a ridge 2.6 tiles behind the front wall (Y 0.75), and the back
# slope (about 51 degrees, its eave at 2.3) falls steeper than the camera looks down, so
# it stays out of sight and the skylight is the top of the building, as in the sprite,
# instead of a band of back-slope tiles as on the house. The sides carry the asymmetric
# gable; the back, which the game never shows, is plain.
#
# Units are tiles. Origin: the middle of the 7 x 4 building footprint (columns 3-9, rows
# 13-16; row 12 is roof the player walks behind) at ground level; the front faces -Y.
#   X [-3.5, 3.5], Y [-2, 2]; the door is column 7, X [0.5, 1.5], as on the house.
#   walls at X +-3.33 and Y +-1.88, eaves and verges at the footprint's edges.
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

OUT, BLEND = kit.cli(kit.LITTLEROOT_OUT)
kit.reset()

UP = Vector((0, 0, 1))

# -- materials (sRGB as the sprite has them, roughness) -------------------------------------
PALETTE = {
    "plaster": ("#ced6ef", 0.85),     # walls, columns, the vent's rim
    "khaki": ("#bdbd84", 0.8),        # bricks, wainscot boards, the tiles' noses
    "tile": ("#b0b47e", 0.75),        # every third roof tile, a shade lighter
    "olive": ("#a5ad7b", 0.75),       # roof tiles, skirting, skylight bars, door panel
    "pillar": ("#9c9cb5", 0.7),       # corner pillars, sills, step, vent housing
    "slate": ("#636b7b", 0.7),        # band under the eave, fascia, porch, vent duct
    "navy": ("#424a6b", 0.6),         # frames, plinth, eave line, groove cores, vent inside
    "grey": ("#84848c", 0.9),         # roof deck (the tile joints), footing, kick plate
    "glass": ("#6bbdc6", 0.12),
    "glass_light": ("#a5d6e7", 0.15),
    "green": ("#73ad39", 0.6),        # awnings, door
    "white": ("#efeff7", 0.5),        # skylight sill and highlights, awning edges
    "frosted": ("#d6dead", 0.35),     # skylight panels, wainscot battens, lock plate
}
MAT = {k: kit.material(k, base=c, rough=r) for k, (c, r) in PALETTE.items()}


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
EYF, EYB = 1.97, 2.0              # front and back eaves (the front barely overhangs the wall)
SX, FY = 3.33, 1.88               # wall faces
PX0, PX1 = 3.0, 3.38              # corner pillars (|X|); they stand 0.05 proud of both walls
PY0, PY1 = FY - 0.33, FY + 0.05
BAY0, BAY1, BAY_D = 0.0, 2.0, 0.30   # the door bay (X) and how far it is set back
DOOR0, DOOR1 = 0.5, 1.5           # the door frame: column 7
FOOT, PLINTH, SKIRT, WAIN = 0.05, 0.15, 0.28, 0.70
SILL, WIN_TOP = 0.96, 1.92        # window frames
DOOR_TOP = 2.00                   # outside of the door frame; the leaf is 1.86 tall
LINTEL, BAND_TOP = 2.38, 2.66     # the slate band under the eave (front and sides)
BACK_LINTEL = 2.02                # the back eave is lower: its band starts here

EAVE_Z, EAVE_ZB = 2.70, 2.30      # top of the roof deck at the front and back eaves
Y_R = 0.75                        # the ridge, 2.6 behind the front wall
TOP_Z = 3.85                      # top of the skylight at the ridge
DECK = 0.08
TILE_T = 0.035
TILE_JOINT, TILE_LIP = 0.04, 0.055   # grey joint under each row, light nose at each tile's foot
SKY_W = 0.12                      # how far the skylight stands off the roof plane
PANEL_ROWS, PANEL_ROW = 3, 0.15
COLS = 14                         # tiles and skylight panels across: two per map tile
COL_W = 6.9 / COLS
TILE_GAP = 0.036
ROWS = 9


def _pitch():
    """Front pitch that puts the skylight's top at TOP_Z over the ridge."""
    lo, hi = 5.0, 45.0
    for _ in range(50):
        p = (lo + hi) / 2
        r = math.radians(p)
        z = EAVE_Z + (Y_R + EYF) * math.tan(r) + (SKY_W + 0.02) * math.cos(r)
        lo, hi = (p, hi) if z < TOP_Z else (lo, p)
    return (lo + hi) / 2


PITCH = _pitch()
P = math.radians(PITCH)
F = Frame((0, -EYF, EAVE_Z), (0, -1, 0), PITCH)
V_R = (Y_R + EYF) / math.cos(P)                    # ridge, along the front slope
Z_TOP = F.at(0, V_R, SKY_W + 0.02).z
V_P0 = V_R - 0.05 - PANEL_ROWS * PANEL_ROW        # bottom of the panels
V_S = V_P0 - 0.17                                  # bottom of the skylight (pale kerb, white sill)
V_A = V_S - 0.20                                   # flashing apron with the vent slots
ROW = V_A / ROWS                                   # tiles below it
Q = math.degrees(math.atan((Z_TOP - 0.02 - EAVE_ZB) / (EYB - Y_R)))   # back slope
QR = math.radians(Q)
B = Frame((0, EYB, EAVE_ZB), (0, 1, 0), Q)
V_RB = (EYB - Y_R) / math.cos(QR)

# the vent: a housing on the front slope over columns 4-5, the duct standing on it
VX, VY = -1.53, -0.20              # duct axis
R_BODY, R_OUT, R_IN = 0.60, 0.68, 0.36
HOUSE_W = 0.34                     # housing height off the roof plane
HOUSE_K = 0.12                     # its sides slope in this much


def v_of(y):
    return (y + EYF) / math.cos(P)


VH0, VH1 = v_of(VY - R_BODY) - 0.2, v_of(VY + R_BODY) + 0.2
HU0, HU1 = VX - 0.92, VX + 0.92
Z_HOUSE_BACK = F.at(0, v_of(VY + R_BODY), HOUSE_W).z      # housing top behind the duct
Z_RIM = Z_HOUSE_BACK + 0.17                                # rim top: level with the ridge on screen
Z_S = Z_RIM - 0.15                                         # rim bottom


def under_housing(u0, u1, v0, v1):
    return u0 >= HU0 + 0.03 and u1 <= HU1 - 0.03 and v0 >= VH0 + 0.03 and v1 <= VH1 + 0.1


def deck_under(y):
    """Z of the underside of the roof deck at y (front slope up to the ridge, back slope after)."""
    if y <= Y_R:
        return EAVE_Z + (y + EYF) * math.tan(P) - DECK / math.cos(P)
    return EAVE_ZB + (EYB - y) * math.tan(QR) - DECK / math.cos(QR)


m = Mesh()
FRONT = Wall((0, -FY, 0), (0, -1, 0))     # a = X
BACK = Wall((0, FY, 0), (0, 1, 0))        # a = -X
RIGHT = Wall((SX, 0, 0), (1, 0, 0))       # a = Y
LEFT = Wall((-SX, 0, 0), (-1, 0, 0))      # a = -Y


# -- body: plaster solids under the roof, the door bay set back ------------------------------
def body(x0, x1, y0):
    zf, zr, zb = deck_under(y0) - 0.01, deck_under(Y_R) - 0.02, deck_under(FY) - 0.01
    m.prism([(x0, y0, 0), (x0, FY, 0), (x0, FY, zb), (x0, Y_R, zr), (x0, y0, zf)], (x1 - x0, 0, 0), "plaster")


body(-SX, BAY0, -FY)
body(BAY0, BAY1, -FY + BAY_D)
body(BAY1, SX, -FY)
m.box((BAY0, -FY - 0.025, LINTEL), (BAY1, -FY + BAY_D, deck_under(-FY) - 0.01), "slate")    # over the bay

# footing, plinth, the band under the eave
m.box((-PX1 - 0.04, -PY1 - 0.04, 0), (PX1 + 0.04, PY1 + 0.04, FOOT), "grey")
for w, a0, a1 in ((FRONT, -PX0, BAY0), (FRONT, BAY1, PX0), (BACK, -PX0, PX0), (RIGHT, -PY0, PY0), (LEFT, -PY0, PY0)):
    w.box(m, a0, a1, FOOT, PLINTH, -0.02, 0.025, "navy", open_back=True)
FRONT.box(m, -SX, SX, LINTEL, BAND_TOP, -0.02, 0.025, "slate", open_back=True)
BACK.box(m, -SX, SX, BACK_LINTEL, deck_under(FY) - 0.01, -0.02, 0.025, "slate", open_back=True)


def y_under(z):
    """Where the back slope's underside comes down to z."""
    return min(FY, EYB - (z + DECK / math.cos(QR) - EAVE_ZB) / math.tan(QR) - 0.01)


for sx in (-1, 1):    # side bands, cut by the back slope
    x0, x1 = sorted((sx * (SX - 0.02), sx * (SX + 0.025)))
    m.prism([(x0, -FY, LINTEL), (x0, y_under(LINTEL), LINTEL), (x0, y_under(BAND_TOP), BAND_TOP),
             (x0, -FY, BAND_TOP)], (x1 - x0, 0, 0), "slate")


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
        top = BAND_TOP if sy < 0 else deck_under(y1) - 0.01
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
m.box((0.42, -EYF - 0.02, 0), (1.58, YB, 0.08), "pillar")                       # step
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

# -- roof ------------------------------------------------------------------------------------
# decks: grey, showing between the tiles as the sprite's joints
m.fbox(F, -EX, EX, 0, V_R, -DECK, 0, "grey")
m.fbox(B, -EX, EX, 0, V_RB, -DECK, 0, "grey")


def tiles(f, rows, row, v_end, skip=None, nose=True):
    """Flat tiles in a straight grid (the joints line up row to row, as in the sprite) with
    the grey deck showing between them; each has a raised light nose along its foot."""
    for i in range(rows):
        v0 = i * row + TILE_JOINT
        v1 = min((i + 1) * row, v_end)
        for j in range(COLS):
            u0 = -EX + 0.05 + j * COL_W + TILE_GAP / 2
            u1 = u0 + COL_W - TILE_GAP
            if skip and skip(u0, u1, v0, v1):
                continue
            body = "tile" if (i + j) % 3 == 0 else "olive"
            if nose:
                m.fbox(f, u0, u1, v0 + TILE_LIP, v1, 0.0, TILE_T, body)
                m.fbox(f, u0, u1, v0, v0 + TILE_LIP, 0.0, TILE_T + 0.012, "khaki")
            else:
                m.fbox(f, u0, u1, v0, v1, 0.0, TILE_T, body)


tiles(F, ROWS, ROW, V_A, under_housing)
NB = max(1, round(V_RB / 0.26))
tiles(B, NB, V_RB / NB, V_RB, nose=False)

# eaves: slate fascia with a navy gutter line under it; slate barge boards on the verges
for sy, ey, ez in ((-1, EYF, EAVE_Z), (1, EYB, EAVE_ZB)):
    y0, y1 = sorted((sy * (ey + 0.02), sy * (ey - 0.05)))
    m.box((-EX - 0.045, y0, ez - 0.15), (EX + 0.045, y1, ez + 0.03), "slate")
    y0, y1 = sorted((sy * (ey + 0.03), sy * (ey - 0.03)))
    m.box((-EX - 0.05, y0, ez - 0.18), (EX + 0.05, y1, ez - 0.13), "navy")
for su in (-1, 1):    # (their faces are staggered: coplanar faces flicker in Godot)
    u0, u1 = sorted((su * (EX - 0.04), su * (EX + 0.03)))
    m.fbox(F, u0, u1, -0.04, V_R + 0.02, -DECK - 0.1, 0.09, "slate")
    u0, u1 = sorted((su * (EX - 0.035), su * (EX + 0.025)))
    m.fbox(B, u0, u1, -0.04, V_RB + 0.02, -DECK - 0.1, 0.09, "slate")
    u0, u1 = sorted((su * (EX - 0.06), su * (EX + 0.02)))
    m.fbox(F, u0, u1, V_S - 0.03, V_R + 0.02, 0.05, SKY_W + 0.05, "slate")   # skylight ends

# flashing apron over the top row of tiles: a navy drip edge, olive with a row of vent slots
SU0, SU1 = -EX + 0.05, EX - 0.05


def spans(u0, u1):
    """[u0, u1] minus the vent housing."""
    out = []
    if u0 < HU0:
        out.append((u0, min(u1, HU0)))
    if u1 > HU1:
        out.append((max(u0, HU1), u1))
    return out


for a0, a1 in spans(SU0, SU1):
    m.fbox(F, a0, a1, V_A - 0.07, V_A + 0.0, 0.02, 0.095, "navy")              # drip edge
    m.fbox(F, a0, a1, V_A, V_S, 0.02, 0.05, "navy")                          # slot backs
    m.fbox(F, a0, a1, V_A, V_A + 0.06, 0.05, 0.075, "olive")
    m.fbox(F, a0, a1, V_A + 0.14, V_S, 0.05, 0.075, "olive")
for j in range(COLS + 1):                                                  # between the slots
    c = -EX + 0.05 + j * COL_W
    for a0, a1 in spans(max(c - COL_W / 4, SU0), min(c + COL_W / 4, SU1)):
        m.fbox(F, a0, a1, V_A + 0.06, V_A + 0.14, 0.05, 0.075, "olive")

# skylight: a frosted-glass strip along the ridge, raised on an olive body, white sill
m.fbox(F, SU0, SU1, V_S, V_R + 0.02, -0.02, SKY_W, "olive")
for a0, a1 in spans(SU0, SU1):
    m.fbox(F, a0, a1, V_S - 0.02, V_S + 0.1, 0.06, SKY_W + 0.035, "frosted")      # pale kerb
    m.fbox(F, a0, a1, V_S + 0.06, V_S + 0.13, SKY_W, SKY_W + 0.04, "white")       # sill
for i in range(PANEL_ROWS):
    v0 = V_P0 + i * PANEL_ROW
    for j in range(COLS):
        u0 = -EX + 0.05 + j * COL_W
        u1 = u0 + COL_W
        if u0 >= HU0 - 0.02 and u1 <= HU1 + 0.02 and v0 < VH1:
            continue
        m.fbox(F, u0 + 0.03, u1 - 0.03, v0 + 0.02, v0 + PANEL_ROW - 0.02, SKY_W, SKY_W + 0.02, "frosted")
        m.fbox(F, u0 + 0.03, u0 + 0.08, v0 + 0.02, v0 + PANEL_ROW - 0.02, SKY_W + 0.02, SKY_W + 0.028, "white")
# ridge cap
m.box((-EX - 0.045, Y_R - 0.09, Z_TOP - 0.07), (EX + 0.045, Y_R + 0.06, Z_TOP + 0.045), "slate")

# gable vents
for w, a in ((RIGHT, 0.4), (LEFT, -0.4)):
    w.box(m, a - 0.26, a + 0.26, 2.95, 3.33, -0.01, 0.04, "slate", open_back=True)
    w.box(m, a - 0.2, a + 0.2, 3.0, 3.28, 0.0, 0.045, "navy", open_back=True)
    for k in range(3):
        z = 3.03 + k * 0.085
        w.box(m, a - 0.2, a + 0.2, z, z + 0.04, 0.03, 0.07, "pillar", open_back=True)

# -- the vent ------------------------------------------------------------------------------------
# housing: a frustum standing on the slope, its top parallel to the roof
c = []
for i in range(8):
    top = i & 4
    k = HOUSE_K if top else 0.0
    u = (HU1 - k) if i & 1 else (HU0 + k)
    v = (VH1 - k) if i & 2 else (VH0 + k)
    c.append(F.at(u, v, HOUSE_W if top else -0.03))
m.hexa(c, "pillar")
# duct: a short wide drum, dark inside, its thick rounded rim in four segments
z_base = F.at(0, v_of(VY - R_BODY), HOUSE_W).z - 0.05
ZF = Z_RIM - 0.5
m.lathe((VX, VY, 0), [(0.46, z_base), (R_BODY, z_base), (R_BODY, Z_S), (0.46, Z_S)], 0, 360, 32, "slate")
m.lathe((VX, VY, 0), [(0.38, ZF), (0.46, ZF), (0.46, Z_S - 0.01), (0.38, Z_S - 0.01)], 0, 360, 32, "pillar")
m.cylinder((VX, VY, ZF - 0.03), (VX, VY, ZF + 0.005), 0.39, "navy", segs=16)
RIM = [(R_IN, Z_S + 0.02), (R_IN, Z_RIM - 0.06), (R_IN + 0.04, Z_RIM - 0.015), (0.46, Z_RIM), (0.58, Z_RIM),
       (R_OUT - 0.035, Z_RIM - 0.03), (R_OUT, Z_RIM - 0.09), (R_OUT - 0.005, Z_S + 0.03), (R_OUT - 0.045, Z_S),
       (0.42, Z_S)]
for k in range(4):
    m.lathe((VX, VY, 0), RIM, k * 90 + 2.2, (k + 1) * 90 - 2.2, 7, "plaster")

lab = m.build("BirchLab")
print(f"roof: front pitch {PITCH:.1f} deg, ridge Y {Y_R}, skylight top Z {Z_TOP:.3f}, back pitch {Q:.1f} deg, "
      f"tile row {ROW:.3f}; vent axis ({VX}, {VY}), rim top {Z_RIM:.2f}, housing v {VH0:.2f}..{VH1:.2f} "
      f"(apron at {V_A:.2f}, ridge at {V_R:.2f})")
kit.export([lab], "birch_lab", OUT, BLEND)
