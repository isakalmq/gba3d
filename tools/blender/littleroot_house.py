# Littleroot Town's house (Brendan's; May's is its mirror image) and mailbox as low-poly
# models for the 3D layer, built entirely from code so they can be tweaked and rebuilt:
#
#   blender -b --factory-startup -P tools/blender/littleroot_house.py
#
# writes godot/assets/littleroot/littleroot_house.glb and littleroot_mailbox.glb (then run
# `make godot` to import them). Options after `--`: an output directory, and
# `--blend FILE` to also save the scene. tools/blender/preview.py renders them for review.
# Tested with Blender 4.5 LTS.
#
# Units are map tiles (1 Blender unit = 1 tile = 1 Godot unit). Blender is Z-up and the
# front of the house faces -Y, which the glTF exporter turns into +Z (south in World3D).
# The origin is the centre of the 5x4-tile collision footprint, at ground level:
#   X [-2.5, 2.5]  (map columns x0 .. x0+4; the door is column x0+3, X [0.5, 1.5])
#   Y [-2, 2]      (map rows y0+1 .. y0+4; the row above, y0, is roof you walk behind)
# where (x0, y0) is the top-left of the house's 5x5 block (MapFeatures.HouseDoorRight).
# The mailbox's origin is the centre of its tile, at ground level.
import bpy
import math
import os
import sys
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
BLEND = ARGS[ARGS.index("--blend") + 1] if "--blend" in ARGS else None
_pos = [a for i, a in enumerate(ARGS) if a != "--blend" and (i == 0 or ARGS[i - 1] != "--blend")]
OUT = _pos[0] if _pos else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "godot", "assets", "littleroot")
os.makedirs(OUT, exist_ok=True)

UP = Vector((0, 0, 1))


# -- materials ---------------------------------------------------------------------------
def lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


PALETTE = {
    # colours from the untinted parts of the reference (wall, right pillar, roof top)
    "wall":       ((228, 223, 204), 0.85),
    "wood":       ((198, 170, 106), 0.7),
    "door":       ((184, 154, 100), 0.65),
    "frame":      ((66, 74, 107), 0.6),
    "glass":      ((112, 186, 222), 0.12),
    "roof_a":     ((232, 160, 88), 0.75),
    "roof_b":     ((219, 142, 78), 0.75),
    "deck":       ((128, 80, 66), 0.9),
    "cap":        ((246, 208, 120), 0.6),
    "fascia":     ((78, 82, 108), 0.7),
    "stone":      ((142, 144, 154), 0.9),
    "step":       ((176, 176, 180), 0.9),
    "mb_body":    ((214, 226, 240), 0.5),
    "mb_blue":    ((71, 115, 174), 0.5),
    "mb_red":     ((206, 64, 60), 0.5),
    "mb_post":    ((129, 132, 140), 0.7),
}


# World3D's sun and ambient light a surface far brighter than Blender's preview does, so
# the exported base colours are scaled by this (in linear space) to look like PALETTE in
# the game; tools/blender/preview.py divides its lights by the same factor.
GAME_EXPOSURE = 0.5


def make_material(name, rgb, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    # closed solids with outward faces: single-sided, so Godot culls back faces and can
    # mirror the house (May's) without lighting it from behind
    m.use_backface_culling = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    base = [lin(c) * GAME_EXPOSURE for c in rgb]
    bsdf.inputs["Base Color"].default_value = (*base, 1)
    bsdf.inputs["Roughness"].default_value = rough
    m.diffuse_color = (*base, 1)
    return m


# -- mesh builder ------------------------------------------------------------------------
# Hexahedron corner i sits at (bit0: +e1, bit1: +e2, bit2: +e3) of a right-handed frame;
# these faces then point outwards.
HEXA_FACES = [(0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4), (2, 6, 7, 3), (0, 2, 3, 1), (4, 5, 7, 6)]


class Builder:
    def __init__(self, name):
        self.name = name
        self.verts, self.faces, self.mats, self.smooth = [], [], [], []
        self.mat_names = []
        self.pieces = []          # (first face, first vertex) of each convex piece

    def piece(self):
        self.pieces.append((len(self.faces), len(self.verts)))

    def _mi(self, mat):
        if mat not in self.mat_names:
            self.mat_names.append(mat)
        return self.mat_names.index(mat)

    def face(self, pts, mat, smooth=False):
        base = len(self.verts)
        self.verts.extend(Vector(p) for p in pts)
        self.faces.append(tuple(range(base, base + len(pts))))
        self.mats.append(self._mi(mat))
        self.smooth.append(smooth)

    def hexa(self, c, mat):
        self.piece()
        base = len(self.verts)
        self.verts.extend(Vector(p) for p in c)
        mi = self._mi(mat)
        for f in HEXA_FACES:
            self.faces.append(tuple(base + i for i in f))
            self.mats.append(mi)
            self.smooth.append(False)

    def box(self, center, size, mat, e1=(1, 0, 0), e2=(0, 1, 0)):
        e1, e2 = Vector(e1).normalized(), Vector(e2).normalized()
        e3 = e1.cross(e2)
        c, (a, b, d) = Vector(center), size
        self.hexa([c + e1 * ((i & 1) - 0.5) * a + e2 * (((i >> 1) & 1) - 0.5) * b
                   + e3 * (((i >> 2) & 1) - 0.5) * d for i in range(8)], mat)

    def aabb(self, lo, hi, mat):
        lo, hi = Vector(lo), Vector(hi)
        self.box((lo + hi) / 2, hi - lo, mat)

    def cylinder(self, p0, p1, r, mat, segs=10, caps=True, rot=0.0):
        self.piece()
        p0, p1 = Vector(p0), Vector(p1)
        ax = (p1 - p0).normalized()
        t = ax.cross(UP if abs(ax.z) < 0.9 else Vector((1, 0, 0))).normalized()
        b = ax.cross(t)
        ring = [t * math.cos(rot + a) + b * math.sin(rot + a)
                for a in (math.tau * i / segs for i in range(segs))]
        for i in range(segs):
            j = (i + 1) % segs
            self.face([p0 + ring[i] * r, p0 + ring[j] * r, p1 + ring[j] * r, p1 + ring[i] * r], mat, smooth=True)
        if caps:
            self.face([p0 + v * r for v in reversed(ring)], mat)
            self.face([p1 + v * r for v in ring], mat)

    def prism(self, profile, e_depth, depth, mat):
        """Extrude a convex polygon (list of 3D points) along e_depth."""
        self.piece()
        d = Vector(e_depth) * depth
        n = len(profile)
        p = [Vector(v) for v in profile]
        self.face(p, mat)
        self.face([v + d for v in reversed(p)], mat)
        for i in range(n):
            j = (i + 1) % n
            self.face([p[j], p[i], p[i] + d, p[j] + d], mat)

    def orient(self):
        """Every piece is convex: point each face away from its piece's centre."""
        bounds = self.pieces + [(len(self.faces), len(self.verts))]
        for (f0, v0), (f1, v1) in zip(bounds, bounds[1:]):
            centre = sum(self.verts[v0:v1], Vector()) / (v1 - v0)
            for fi in range(f0, f1):
                f = self.faces[fi]
                pts = [self.verts[i] for i in f]
                n = Vector()
                for a, b in zip(pts, pts[1:] + pts[:1]):     # Newell normal
                    n += Vector(((a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y)))
                fc = sum(pts, Vector()) / len(pts)
                if n.dot(fc - centre) < 0:
                    self.faces[fi] = tuple(reversed(f))

    def build(self, materials):
        self.orient()
        me = bpy.data.meshes.new(self.name)
        me.from_pydata([tuple(v) for v in self.verts], [], self.faces)
        for mn in self.mat_names:
            me.materials.append(materials[mn])
        for poly, mi, sm in zip(me.polygons, self.mats, self.smooth):
            poly.material_index = mi
            poly.use_smooth = sm
        me.validate()
        ob = bpy.data.objects.new(self.name, me)
        bpy.context.collection.objects.link(ob)
        return ob


# -- roof faces --------------------------------------------------------------------------
class Slope:
    """A roof plane: eave midpoint P0, facing horizontal direction d, pitch in degrees.
    Plane coords: u along the eave (to the right seen from outside), v up the slope, w out."""

    def __init__(self, p0, d, pitch, half_width, length, hip_left=False, hip_right=False):
        self.p0, self.d = Vector(p0), Vector(d).normalized()
        p = math.radians(pitch)
        self.U = UP.cross(self.d)
        self.V = (-self.d * math.cos(p) + UP * math.sin(p)).normalized()
        self.W = self.U.cross(self.V)
        self.hw, self.L = half_width, length
        self.kl = math.cos(p) if hip_left else 0.0    # hips at 45 degrees in plan
        self.kr = math.cos(p) if hip_right else 0.0

    def at(self, u, v, w=0.0):
        return self.p0 + self.U * u + self.V * v + self.W * w

    def ul(self, v):
        return -self.hw + self.kl * v

    def ur(self, v):
        return self.hw - self.kr * v

    def quad_hexa(self, b, ua0, ub0, ua1, ub1, v0, v1, w_bot, w_top, mat):
        """Hexa between rows v0 (u from ua0 to ub0) and v1 (ua1..ub1); w as (under, over) at each end."""
        c = []
        for i in range(8):
            right, top, over = i & 1, (i >> 1) & 1, (i >> 2) & 1
            u = (ub1 if right else ua1) if top else (ub0 if right else ua0)
            v = v1 if top else v0
            w = (w_top if top else w_bot)[over]
            c.append(self.at(u, v, w))
        b.hexa(c, mat)


def roof(b, s, hole=None, row=0.19, overlap=0.05, col=0.31, gap=0.018, t=0.032, deck=0.07, fascia=True):
    """Tile a slope. hole = (u0, u1, v): no tiles above v between u0 and u1 (a wall stands there)."""
    # deck: shows through the gaps between tiles as the dark grout lines of the sprite
    if hole:
        u0, u1, vh = hole
        s.quad_hexa(b, s.ul(0), s.ur(0), s.ul(vh), s.ur(vh), 0, vh + 0.03, (-deck, 0), (-deck, 0), "deck")
        for a, c in ((s.ul(vh), u0 + 0.03), (u1 - 0.03, s.ur(vh))):
            s.quad_hexa(b, a, c, a, c, vh, s.L, (-deck, 0), (-deck, 0), "deck")
    else:
        s.quad_hexa(b, s.ul(0), s.ur(0), s.ul(s.L), s.ur(s.L), 0, s.L, (-deck, 0), (-deck, 0), "deck")
    if fascia:
        s.quad_hexa(b, s.ul(0) - 0.02, s.ur(0) + 0.02, s.ul(0.07) - 0.02, s.ur(0.07) + 0.02,
                    -0.03, 0.07, (-deck - 0.1, 0.0), (-deck - 0.1, 0.0), "fascia")
    i = 0
    while i * row < s.L - 0.02:
        v0 = i * row
        v1 = min(v0 + row + overlap, s.L)
        off = (i % 2) * col / 2
        j0 = math.floor((s.ul(v0) + s.hw - off) / col) - 1
        u = -s.hw - off + j0 * col
        n = 0
        while u < s.ur(v0):
            ua, ub = u + gap / 2, u + col - gap / 2
            u += col
            a0, b0 = max(ua, s.ul(v0)), min(ub, s.ur(v0))
            if b0 - a0 < 0.05:
                continue
            if hole and v0 >= hole[2] - 0.01 and ua >= hole[0] and ub <= hole[1]:
                continue      # inside the wall
            top = v1
            # tiles cut by a hip end where the hip line crosses them
            if s.kl and ub < s.ul(v1):
                top = min(top, (ub - (-s.hw)) / s.kl - 0.005)
            if s.kr and ua > s.ur(v1):
                top = min(top, (s.hw - ua) / s.kr - 0.005)
            a1, b1 = max(ua, s.ul(top)), min(ub, s.ur(top))
            if b1 < a1 + 0.004:
                mid = (a1 + b1) / 2
                a1, b1 = mid - 0.002, mid + 0.002
            mat = "roof_a" if (i + n) % 3 else "roof_b"
            n += 1
            # each tile rests on the row below: lifted at its lower edge, so the edge shows a lip
            s.quad_hexa(b, a0, b0, a1, b1, v0, top, (t * 0.9, 2 * t), (0.0, t), mat)
        i += 1


# -- the house ---------------------------------------------------------------------------
GF_X, GF_Y, GF_H = 2.35, 1.85, 2.2          # ground floor walls (half extents, height)
EAVE_X, EAVE_Y = 2.5, 2.0                    # lower roof's eaves = the footprint edges
LOWER_PITCH = 25.0
UF_X, UF_Y = 1.7, 1.2                        # upper floor walls (half extents)
UF_TOP = 3.45
MAIN_PITCH = 33.0
MAIN_OVER, GABLE_OVER = 0.25, 0.22


def gable_roof(b, half_depth, z_eave, pitch, hw, hole=None, ridge_r=0.1, end_r=0.17, verge_r=0.07):
    """A roof sloped front and back (ridge along X), flat gable ends at X = +-hw.
    hole = (half width, run): the upper floor rises through the slopes that far from the eaves;
    the ridge then only shows beyond it, at the two ends."""
    p = math.radians(pitch)
    L = half_depth / math.cos(p)
    for d in (-1, 1):
        s = Slope((0, d * half_depth, z_eave), (0, d, 0), pitch, hw, L)
        roof(b, s, hole=(-hole[0], hole[0], hole[1] / math.cos(p)) if hole else None)
        # verge: barge board under a row of rounded edge tiles
        for side in (-1, 1):
            u = side * (hw - 0.02)
            s.quad_hexa(b, u - 0.04, u + 0.04, u - 0.04, u + 0.04, -0.03, L + 0.02,
                        (-0.2, 0.0), (-0.2, 0.0), "fascia")
            b.cylinder(s.at(side * (hw + 0.01), -0.03, verge_r + 0.015),
                       s.at(side * (hw + 0.01), L, verge_r + 0.015), verge_r, "cap", segs=8)
    rz = z_eave + half_depth * math.tan(p)
    spans = [(-hw - 0.06, hw + 0.06)] if not hole else [(-hw - 0.06, -hole[0] + 0.05), (hole[0] - 0.05, hw + 0.06)]
    for x0, x1 in spans:
        b.cylinder((x0, 0, rz + ridge_r * 0.7), (x1, 0, rz + ridge_r * 0.7), ridge_r, "cap", segs=10)
        b.aabb((max(x0, -hw + 0.1), -ridge_r * 1.3, rz - 0.02), (min(x1, hw - 0.1), ridge_r * 1.3, rz + 0.06), "cap")
    for sx in (-1, 1):   # round end tiles at both ends of the ridge
        x = sx * (hw + 0.06)
        b.cylinder((x - 0.05, 0, rz + ridge_r * 0.9), (x + 0.05, 0, rz + ridge_r * 0.9), end_r, "cap", segs=14)
        b.cylinder((x + sx * 0.04, 0, rz + ridge_r * 0.9), (x + sx * 0.07, 0, rz + ridge_r * 0.9),
                   end_r * 0.6, "roof_b", segs=12)
    return rz


def window(b, origin, n, a, z0, w, h, panes=2, glass="glass", sill=True):
    """A framed window on a wall. origin: point on the wall plane, n: outward normal,
    a: offset along the wall (to the right seen from outside), z0: sill height."""
    n = Vector(n)
    r = UP.cross(n)
    o = Vector(origin)
    fr = 0.06
    def at(x, z, d):
        return o + r * x + UP * z + n * d
    # glass sits just proud of the wall, the frame further out, so the glass reads recessed
    b.box(at(a, z0 + h / 2, 0.01), (w, h, 0.02), glass, r, UP)
    for x, z, sw, sh in ((a - w / 2 + fr / 2, z0 + h / 2, fr, h), (a + w / 2 - fr / 2, z0 + h / 2, fr, h),
                         (a, z0 + fr / 2, w, fr), (a, z0 + h - fr / 2, w, fr)):
        b.box(at(x, z, 0.035), (sw, sh, 0.07), "frame", r, UP)
    for k in range(1, panes):
        b.box(at(a - w / 2 + w * k / panes, z0 + h / 2, 0.03), (0.04, h - fr, 0.06), "frame", r, UP)
    if sill:
        b.box(at(a, z0 - 0.03, 0.06), (w + 0.12, 0.06, 0.12), "wall", r, UP)


def house():
    b = Builder("LittlerootHouse")

    # -- ground floor ----------------------------------------------------------------
    ALC = 0.25                                                       # door alcove depth
    b.aabb((-GF_X - 0.03, -GF_Y + ALC, 0), (GF_X + 0.03, GF_Y + 0.03, 0.14), "stone")      # footing
    b.aabb((-GF_X, -GF_Y + ALC, 0), (GF_X, GF_Y, GF_H), "wall")      # core
    DX0, DX1 = 0.55, 1.45                                            # alcove sides
    b.aabb((-GF_X, -GF_Y, 0), (DX0, -GF_Y + ALC, GF_H), "wall")      # front, left of the door
    b.aabb((DX1, -GF_Y, 0), (GF_X, -GF_Y + ALC, GF_H), "wall")       # front, right of the door
    b.aabb((DX0, -GF_Y, 1.98), (DX1, -GF_Y + ALC, GF_H), "wall")     # over the alcove
    # footing along the front (cut at the alcove), then the step into it
    # (ending under the pillar plinths, so no faces are coplanar with the walls)
    b.aabb((-GF_X - 0.03, -GF_Y - 0.03, 0), (DX0 - 0.31, -GF_Y + ALC - 0.01, 0.14), "stone")
    b.aabb((DX1 + 0.31, -GF_Y - 0.03, 0), (GF_X + 0.03, -GF_Y + ALC - 0.01, 0.14), "stone")
    b.aabb((DX0 - 0.05, -EAVE_Y + 0.02, 0), (DX1 + 0.05, -GF_Y + ALC, 0.07), "step")

    # door at the back of the alcove: wooden slats in a dark frame, knob on the left
    dz0, dz1 = 0.07, 1.82
    df = -GF_Y + ALC
    b.aabb((DX0 + 0.03, df - 0.04, dz0), (DX1 - 0.03, df, dz1), "frame")
    b.aabb((DX0 + 0.08, df - 0.07, dz0), (DX1 - 0.08, df - 0.03, dz1 - 0.06), "door")
    for k in (1, 2, 3):
        x = DX0 + 0.08 + (DX1 - DX0 - 0.16) * k / 4
        b.aabb((x - 0.012, df - 0.085, dz0 + 0.12), (x + 0.012, df - 0.06, dz1 - 0.2), "frame")
    b.aabb((DX0 + 0.08, df - 0.085, dz1 - 0.2), (DX1 - 0.08, df - 0.06, dz1 - 0.17), "frame")
    b.cylinder((DX0 + 0.15, df - 0.07, 0.95), (DX0 + 0.15, df - 0.13, 0.95), 0.035, "cap", segs=8)

    # wooden pillars either side of the door, and the corner posts
    for x0, x1 in ((DX0 - 0.3, DX0), (DX1, DX1 + 0.3)):
        b.aabb((x0, -GF_Y - 0.07, 0), (x1, -GF_Y + 0.02, GF_H), "wood")
        b.aabb((x0 - 0.02, -GF_Y - 0.09, 0), (x1 + 0.02, -GF_Y + 0.02, 0.12), "frame")   # plinth
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx, cy = sx * GF_X, sy * GF_Y
            b.aabb((cx - 0.08, cy - 0.08, 0), (cx + 0.08, cy + 0.08, GF_H), "wood")
    # the beam under the eaves (front and back; the sides get theirs with the gable walls)
    for sy in (-1, 1):
        b.aabb((-GF_X, sy * GF_Y - 0.035, 1.98), (GF_X, sy * GF_Y + 0.035, 2.1), "wood")

    # windows: the front one from the sprite, plus one per side and two at the back
    window(b, (0, -GF_Y, 0), (0, -1, 0), -1.05, 0.82, 1.05, 0.78)
    window(b, (GF_X, 0, 0), (1, 0, 0), 0.0, 0.82, 0.9, 0.78)
    window(b, (-GF_X, 0, 0), (-1, 0, 0), 0.0, 0.82, 0.9, 0.78)
    window(b, (0, GF_Y, 0), (0, 1, 0), -1.1, 0.82, 1.0, 0.78)
    window(b, (0, GF_Y, 0), (0, 1, 0), 1.1, 0.82, 1.0, 0.78)

    # -- lower roof: sloped front and back only, as in the sprite (its tile rows run
    # across the "ears" at both sides too), with gable ends left and right. The upper
    # floor rises through its middle, so its ridge shows only at the two ends.
    tl = math.tan(math.radians(LOWER_PITCH))
    pz = GF_H - 0.04 - (EAVE_Y - GF_Y) * tl + 0.07
    gable_roof(b, EAVE_Y, pz, LOWER_PITCH, EAVE_X, hole=(UF_X, EAVE_Y - UF_Y),
               ridge_r=0.085, end_r=0.14, verge_r=0.06)
    pz_in = pz + (EAVE_Y - UF_Y) * tl          # where the slopes meet the upper floor
    for sx in (-1, 1):   # wall triangles under the lower roof's gable ends
        x = sx * GF_X
        b.prism([(x, -GF_Y, GF_H), (x, GF_Y, GF_H), (x, 0, GF_H + GF_Y * tl)], (-sx, 0, 0), 0.3, "wall")
        b.aabb((x - 0.04, -GF_Y - 0.04, 1.98), (x + 0.04, GF_Y + 0.04, GF_H + 0.04), "wood")   # beam
        b.box((x + sx * 0.02, 0, GF_H + 0.34), (0.04, 0.3, 0.2), "frame")        # vent
        b.box((x + sx * 0.035, 0, GF_H + 0.34), (0.03, 0.22, 0.12), "deck")

    # -- upper floor --------------------------------------------------------------------
    b.aabb((-UF_X, -UF_Y, GF_H - 0.1), (UF_X, UF_Y, UF_TOP), "wall")
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx, cy = sx * UF_X, sy * UF_Y
            b.aabb((cx - 0.07, cy - 0.07, pz_in), (cx + 0.07, cy + 0.07, UF_TOP), "wood")
    # gable ends: wall triangles with a beam along the bottom
    rz = UF_TOP + UF_Y * math.tan(math.radians(MAIN_PITCH))
    for sx in (-1, 1):
        x = sx * UF_X
        b.prism([(x, -UF_Y, UF_TOP), (x, UF_Y, UF_TOP), (x, 0, rz)], (-sx, 0, 0), 0.3, "wall")
        b.aabb((x - 0.04, -UF_Y - 0.04, UF_TOP - 0.06), (x + 0.04, UF_Y + 0.04, UF_TOP + 0.04), "wood")
        b.box((x + sx * 0.02, 0, UF_TOP + 0.38), (0.04, 0.34, 0.22), "frame")       # vent
        b.box((x + sx * 0.035, 0, UF_TOP + 0.38), (0.03, 0.26, 0.14), "deck")

    # -- main gable roof ----------------------------------------------------------------
    mz = UF_TOP - MAIN_OVER * math.tan(math.radians(MAIN_PITCH)) + 0.06
    gable_roof(b, UF_Y + MAIN_OVER, mz, MAIN_PITCH, UF_X + GABLE_OVER)
    return b


def mailbox():
    """The mailbox beside the door (tile x0+5, y0+4): origin at the centre of its tile."""
    b = Builder("LittlerootMailbox")
    b.aabb((-0.08, -0.08, 0), (0.08, 0.08, 0.5), "mb_post")
    b.aabb((-0.16, -0.16, 0), (0.16, 0.16, 0.06), "mb_post")
    # body: a box with a rounded top, seen front-on in the sprite
    w, d, h0 = 0.56, 0.42, 0.5
    prof = [(-w / 2, -d / 2, h0), (w / 2, -d / 2, h0), (w / 2, -d / 2, h0 + 0.3)]
    for k in range(1, 8):
        a = math.pi * k / 8
        prof.append((w / 2 * math.cos(a), -d / 2, h0 + 0.3 + w / 2 * math.sin(a) * 0.6))
    prof.append((-w / 2, -d / 2, h0 + 0.3))
    b.prism(prof, (0, 1, 0), d, "mb_body")
    # front: blue arched slot plate and a red band
    b.aabb((-0.17, -d / 2 - 0.02, h0 + 0.26), (0.17, -d / 2, h0 + 0.42), "mb_blue")
    b.aabb((-0.12, -d / 2 - 0.035, h0 + 0.31), (0.12, -d / 2 - 0.01, h0 + 0.35), "frame")
    b.aabb((-0.2, -d / 2 - 0.02, h0 + 0.1), (0.2, -d / 2, h0 + 0.16), "mb_red")
    # red flag on the side
    b.aabb((w / 2, 0.02, h0 + 0.2), (w / 2 + 0.03, 0.06, h0 + 0.55), "mb_red")
    b.aabb((w / 2, 0.02, h0 + 0.45), (w / 2 + 0.03, 0.2, h0 + 0.55), "mb_red")
    return b


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    materials = {k: make_material(k, rgb, r) for k, (rgb, r) in PALETTE.items()}
    h = house().build(materials)
    m = mailbox().build(materials)
    for ob, name in ((h, "littleroot_house"), (m, "littleroot_mailbox")):
        print(f"{ob.name}: {len(ob.data.vertices)} verts, {len(ob.data.polygons)} faces, "
              f"{sum(len(p.vertices) - 2 for p in ob.data.polygons)} tris, dims {tuple(round(x, 2) for x in ob.dimensions)}")
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.ops.export_scene.gltf(filepath=os.path.abspath(os.path.join(OUT, name + ".glb")), use_selection=True,
                                  export_format="GLB", export_yup=True, export_apply=True)
    if BLEND:
        m.location = (3.0, -1.5, 0)     # beside the door, as in the town
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(BLEND))


main()
