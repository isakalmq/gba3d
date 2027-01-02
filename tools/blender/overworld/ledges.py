# Ledges (one-way ridges) for the 3D layer: a kit of pieces that join up into a ledge of any
# length and shape, built from code like the interior pieces:
#
#   blender -b --factory-startup -P tools/blender/overworld/ledges.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/ledges.glb: one mesh per shape the bridge reports
# (native/src/ledges.cpp, LedgeShape), named ledge_straight, ledge_end_left, ledge_end_right,
# ledge_single, ledge_corner_outer and ledge_corner_inner, sharing one rock texture. Those are for
# ground that is level on both sides; where the solved ground really is higher behind the ledge,
# ledge_step, ledge_step_outer and ledge_step_inner take their place. WorldView3D
# places one per ledge tile, turned to the way it drops. tools/blender/overworld/ledges_preview.py lays
# them out like the game for review.
#
# A ledge is the edge of a step down: the grass of the high side runs flat to a rock lip, and a
# slope of rocks half a tile wide drops to the low side, as the GBA draws it (a band of rock with grass right up
# to its top). The game keeps both sides at one height, so behind the lip the high ground comes
# down again in a long, gentle slope that is lit like flat ground and so can't be seen from the
# game's camera. A step's piece has no such slope: its grass is level to the tile's edges, where
# the high ground takes over. On the GBA the ledge runs through the half of the tile it drops to (the lower
# half of a south ledge), so here the ridge line runs a quarter tile from the tile's centre
# towards the drop. Every piece is the same cross-section swept along its ridge line, so
# pieces meet without a seam:
#   - Units are tiles (1 Blender unit = 1 tile = 1 Godot unit). The origin is the tile's centre
#     at ground level; the tile spans [-0.5, 0.5] in X and Y.
#   - Each piece is modelled dropping south (-Y, +Z in Godot) and turned by WorldView3D. The ridge
#     line is travelled with the drop on the right, and it reaches the tile's edge at "ports":
#     a straight run goes from the west port to the east port (y = -0.25); the outer corner
#     (the high ground's south-east corner, MB_JUMP_SOUTHEAST) comes in from the west and turns
#     north (x = +0.25); the inner corner (the low ground's north-west corner, Route 101's 0x06E)
#     comes up from the south and turns east. At the ends of a ledge the step comes down into
#     the ground, rounded off like the GBA's rock band.
#   - The rocks (ROCKS) repeat every tile along the ridge, in its shape and in its
#     texture; each piece holds whole repeats, so they carry on across pieces.
# Colours follow the interior kit (tools/blender/interior/kit.py): sRGB as the GBA shows them,
# scaled by GAME_EXPOSURE on export. With solved heights, WorldView3D draws the grass
# (ledge_grass) with the terrain's ground under it (assets/terrain/ground.gdshader), so the
# back slope runs into the ground without a line; GRASS is its colour without them.
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "interior"))
import kit  # noqa: E402


# -- the cross-section ---------------------------------------------------------------------
HEIGHT = 0.50  # the step's height at the lip: half a step of the terrain, whose cliffs rise a tile a row
BACK = 1.00  # how far behind the ridge line the high ground is back at the ground
LIP = 0.25  # the lip, behind the ridge line: the rock is as wide as the GBA's, half a tile


def _high_ground(n=6, flat=0.28):
    """The grass of the high side: up from the ground BACK behind the ridge line, easing in and
    out (a half cosine), to HEIGHT at `flat`, then level to the lip. BACK reaches into the tile
    behind the ledge, but not to its centre, where a person stands on the real ground."""
    pts = [(BACK + (flat - BACK) * k / n, HEIGHT * (1 - math.cos(math.pi * k / n)) / 2) for k in range(n + 1)]
    pts[0] = (BACK, -0.01)
    return pts + [(LIP, HEIGHT)]


# (d, z): d is the distance from the ridge line towards the high side (negative: towards the
# drop), z the height. From the foot of the high ground's back slope up to the lip, over the
# rock's thin top and down its sloping face, and out over the shaded ground at its foot, as the
# GBA draws a shadow under a ledge. The slope dips 1 cm below the ground so no gap shows
# against it; the face stands on the shade, which lies just above the ground, so no bare
# ground shows between them.
PROFILE = _high_ground() + [
    (0.205, HEIGHT - 0.030),  # rock: the lip, right below the grass that hangs over it
    (0.160, 0.422),
    (0.112, 0.370),
    (0.062, 0.314),
    (0.010, 0.252),
    (-0.043, 0.186),
    (-0.098, 0.118),
    (-0.150, 0.056),
    (-0.195, 0.004),  # rock: the foot of the face, which is straight with a hint of a bulge
    (-0.27, 0.004),
    (-0.35, 0.004),
    (-0.43, 0.004),
    (-0.49, 0.004),
    (-0.56, 0.004),  # shade on the ground
]
# A real step's rock starts a little further back: the ground's class changes to what lies below
# halfway across the tile (terrain_plan.cpp), and the grass must end before that.
STEP_PROFILE = PROFILE[:7] + [(0.33, HEIGHT), (0.275, HEIGHT - 0.030), (0.215, 0.422), (0.150, 0.370)] + PROFILE[11:]
# what each band between two profile points is
PARTS = ["grass"] * 7 + ["top"] * 2 + ["face"] * 7 + ["shade"] * 5
ROCK = range(7, 17)  # the points on the rock, which get its bumps
FOOT = 16
# how far each shade point is from the shadow at the foot: 0 in it, 1 none left
SHADE = [1.0] * 16 + [0.0, 0.2, 0.5, 0.75, 0.9, 1.0]
assert len(PARTS) == len(PROFILE) - 1 and len(SHADE) == len(PROFILE)
MATERIALS = {"grass": 0, "top": 1, "face": 1, "shade": 2}

RIDGE_Y = -0.25  # the ridge line, a quarter tile towards the drop
CORNER_RADIUS = 0.25  # the ridge line's bend in a corner
GRASS = "#75af5e"  # WorldView3D's ground, Color(0.33, 0.5, 0.26), before GAME_EXPOSURE
# The shadow on the ground at the foot is a see-through black that fades out (alpha blended):
# it darkens whatever ground it lies on, and where two pieces' shadows overlap (around a
# corner) they darken together in any order, instead of two opaque surfaces at one height
# fighting over who is in front. The most it takes away from the light below it:
SHADOW_ALPHA = 0.28
# The rock's own texture (rock_texture) is painted in the GBA's mauve browns, from the light
# catching a rock's top to the crease between two:
ROCK_SHADES = ("#eecdb7", "#c9a497", "#a07b75", "#805d59", "#684a50")
# A tile's rocks, side by side along the ridge. Every rock runs the whole way from the lip to the
# foot, as the GBA draws them. For each: where the crease on its left lies at the lip, halfway down
# and at the foot (tiles along the ridge); how far across it the paint turns from the side that
# catches the light to the side that doesn't; how far down the face it starts
# to get darker; how far it stands out of the face (tiles); and where the crease on its left is
# darkest (lip 0, foot 1). All uneven, so they look like broken rock and not like a rope.
ROCKS = (
    ((0.05, 0.00, 0.02), 0.60, 0.60, 0.008, 0.95),
    ((0.47, 0.44, 0.36), 0.45, 0.50, 0.000, 0.15),
    ((0.70, 0.71, 0.63), 0.35, 0.68, 0.004, 0.55),
)


def boulder(s, v):
    """The rock a point of the face is on, s in tiles along the ridge and v from the lip (0) to the
    foot (1): its row in ROCKS, how far in from its creases the point is, in tiles, and how far
    across the rock it lies (0 to 1 along the ridge)."""
    past = []  # how far each rock's left crease is behind the point; the pattern repeats every tile
    for (lip, middle, foot), *_ in ROCKS:
        at = lip + (middle - lip) * 2 * v if v < 0.5 else middle + (foot - middle) * (2 * v - 1)
        past.append((s - at) % 1.0)
    k = min(range(len(ROCKS)), key=past.__getitem__)
    before, after = past[k], 1.0 - max(past)
    return ROCKS[k], min(before, after), before / (before + after)


def lumps(s, i):
    """Bumps of the rock along the ridge (s in tiles, periodic over a tile) at profile point i:
    rocks that hardly stand out, with shallow creases between them, and the grass's uneven edge."""
    if i > FOOT:
        return lumps(s, FOOT)[0], 0.0  # the shade follows the foot of the face
    if i not in ROCK:
        return 0.0, 0.0
    v = (i - ROCK[0]) / (FOOT - ROCK[0])
    (*_, stands_out, _), inset, across = boulder(s, v)
    solid = min(1.0, inset / 0.08)
    solid = solid * solid * (3 - 2 * solid)  # 0 at the bottom of a crease, easing to 1 on the rock
    out = (0.006 + stands_out) * solid - 0.006
    lip, foot = max(0.0, 1.0 - v / 0.35), max(0.0, (v - 0.65) / 0.35)
    # Grass grows over both edges in slow, uneven waves that don't follow the rocks, so the rock
    # looks like it lies in the grass and not on it.
    a = 2 * math.pi * s
    over = 0.030 + 0.026 * math.sin(2 * a + 0.4) + 0.022 * math.sin(3 * a + 1.9) + 0.014 * math.sin(5 * a + 0.7)
    out += over * lip + (0.022 * math.sin(a) + 0.020 * math.sin(3 * a + 1.0) + 0.012 * math.sin(4 * a) - 0.01) * foot
    return out, 0.0  # (outwards towards the drop, up)


# -- ridge lines ---------------------------------------------------------------------------
def _v(x, y):
    return Vector((x, y))


def _left(u):
    return Vector((-u.y, u.x))


class Ridge:
    """A ridge line: one straight leg, or two at a right angle with a rounded bend. point(j, d)
    is sample j offset by d to the left (the high side); offsets inside the bend that would fold
    back on themselves are mitred instead."""

    def __init__(self, a, b, corner=None, per_tile=40, bend_steps=16):
        self.a, self.b, self.c = a, b, corner
        if corner is None:
            self.u1 = (b - a).normalized()
            self.n1 = _left(self.u1)
            n = max(2, round((b - a).length * per_tile))
            self.samples = [("leg1", i / n) for i in range(n + 1)]
            self.length = (b - a).length
            return
        p = corner
        self.u1, self.u2 = (p - a).normalized(), (b - p).normalized()
        self.n1, self.n2 = _left(self.u1), _left(self.u2)
        turn = self.u1.x * self.u2.y - self.u1.y * self.u2.x
        self.sgn = 1 if turn > 0 else -1  # +1: a left turn, the high side inside
        r = CORNER_RADIUS
        self.t1, self.t2 = p - self.u1 * r, p + self.u2 * r
        self.centre = p + (self.n1 + self.n2) * (r * self.sgn)
        l1, l2 = (self.t1 - a).length, (b - self.t2).length
        self.legs = (l1, l2)
        self.length = l1 + r * math.pi / 2 + l2
        self.samples = []
        if l1 > 1e-6:
            n = max(1, round(l1 * per_tile))
            self.samples += [("leg1", i / n) for i in range(n)]
        self.samples += [("bend", i / bend_steps) for i in range(bend_steps + 1)]
        if l2 > 1e-6:
            n = max(1, round(l2 * per_tile))
            self.samples += [("leg2", i / n) for i in range(1, n + 1)]

    def s(self, j):
        """Distance along the ridge line to sample j."""
        kind, t = self.samples[j]
        if self.c is None:
            return t * self.length
        l1, l2 = self.legs
        if kind == "leg1":
            return t * l1
        if kind == "bend":
            return l1 + t * CORNER_RADIUS * math.pi / 2
        return l1 + CORNER_RADIUS * math.pi / 2 + t * l2

    def point(self, j, d):
        kind, t = self.samples[j]
        if self.c is None:
            return self.a.lerp(self.b, t) + self.n1 * d
        r, e = CORNER_RADIUS, d * self.sgn  # e > 0: inside the bend
        # past the bend's centre the offsets of the two legs meet in a mitre; with no straight
        # legs to meet along (the inner corner), they stop at the centre instead of folding over
        mitre = self.c + (self.n1 + self.n2) * (min(e, r + min(self.legs)) * self.sgn) if e >= r else None
        if kind == "leg1":
            end = mitre if mitre is not None else self.t1 + self.n1 * d
            return (self.a + self.n1 * d).lerp(end, t)
        if kind == "leg2":
            start = mitre if mitre is not None else self.t2 + self.n2 * d
            return start.lerp(self.b + self.n2 * d, t)
        if mitre is not None:
            return mitre
        v1 = (self.t1 - self.centre).normalized()
        v2 = (self.t2 - self.centre).normalized()
        ang = math.atan2(v1.x * v2.y - v1.y * v2.x, v1.dot(v2)) * t
        v = Vector((v1.x * math.cos(ang) - v1.y * math.sin(ang), v1.x * math.sin(ang) + v1.y * math.cos(ang)))
        return self.centre + v * (r - e)


def rock_v(i):
    """The rock texture's v at profile point i: near 0 at the lip, near 1 at the foot."""
    return 0.02 + 0.96 * (i - ROCK[0]) / (FOOT - ROCK[0])


def ramp(x, tip, length):
    """0 at a ledge's tip, rounding up like a quarter circle to 1 at `length` from it."""
    u = min(1.0, max(0.0, abs(x - tip) / length))
    return math.sqrt(1 - (1 - u) ** 2)


# -- building a piece ----------------------------------------------------------------------
def sweep(name, ridge, mats, taper=None, ports=(), high=None):
    """The profile swept along `ridge`. taper(j) gives a factor per sample for the ends, where
    the step comes down into the ground: the rock's height and how far it and its shadow reach
    towards the drop shrink with it; points at ground level stay put. Ports are the sample
    indices (0 or -1) where the ridge leaves the tile, which get a cross-section face (hidden
    inside the neighbour's ridge when there is one). `high` makes it the edge of a real step: the
    tile's corners on the high side, in order from the ridge's end back to its start, which the
    grass reaches level instead of sloping down."""
    profile = STEP_PROFILE if high else PROFILE
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    # a piece holds whole repeats of the bumps and of the texture, so both carry on into the
    # next piece; they stretch a little to fit (the inner corner's short bend most)
    n_tiles = max(1, round(ridge.length))
    n_lumps = n_tiles  # boulder() repeats every tile
    n = len(ridge.samples)

    def row_at(j, ghost=0):
        """Row j's points; ghost = -1 / +1 carries the ridge on straight past its first / last
        sample by one more step, as the neighbouring piece does."""
        k = (0, 1) if ghost < 0 else (n - 1, n - 2)
        if ghost:
            j = k[0]
        along = ridge.s(j) / ridge.length if ridge.length > 0 else 0
        if ghost:
            along = 2 * along - ridge.s(k[1]) / ridge.length
        s = along * n_lumps
        h = taper(j) if taper else 1.0
        row = []
        for i, (d, z) in enumerate(profile):
            out, up = lumps(s, i)
            dd = d - out
            if dd < LIP or i in ROCK:
                dd = LIP + (dd - LIP) * h  # the rock and its shadow draw in to the lip
            p = ridge.point(j, dd)
            if ghost:
                p = 2 * p - ridge.point(k[1], dd)
            zz = z if i == 0 or i >= FOOT else (z + up) * h  # ground level stays put
            row.append(Vector((p.x, p.y, zz)))
        return row, along

    grid, us = [], []
    for j in range(n):
        row, along = row_at(j)
        grid.append(row)
        us.append(along * n_tiles)
    rock_normals = smooth_rock_normals(
        ([row_at(0, -1)[0]] if 0 in ports else []) + grid + ([row_at(n - 1, 1)[0]] if -1 in ports else [])
    )
    rows = [[bm.verts.new(p) for p in row] for row in grid]
    # rock: v from the lip to the foot, as rock_texture paints it; shade: v picks how dark from
    # its gradient. Both are kept off the edges, which wrap.
    part_of = {}
    for j in range(len(rows) - 1):
        for i in range(ROCK[0] if high else 0, len(PROFILE) - 1):
            q = [rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]]
            if len({tuple(round(c, 6) for c in v.co) for v in q}) < 3:
                continue
            try:
                f = bm.faces.new(q)
            except ValueError:
                continue
            rock = PARTS[i] in ("top", "face")
            for loop in f.loops:
                jj = j if loop.vert in rows[j] else j + 1
                ii = rows[jj].index(loop.vert)
                loop[uv].uv = (us[jj], rock_v(ii)) if rock else (0.5, 0.03 + 0.94 * SHADE[ii])
            part_of[f] = PARTS[i]
    back = [bm.verts.new((x, y, HEIGHT)) for x, y in high or ()]
    if high:
        lawn = bm.faces.new([row[ROCK[0]] for row in rows] + back)
        lawn.normal_update()
        if lawn.normal.z < 0:
            lawn.normal_flip()
        part_of[lawn] = "grass"
        for loop in lawn.loops:
            loop[uv].uv = (0.5, 0.97)
    for j in ports:
        # the ridge's cross-section; the shade is flat
        if high:
            corner = back[-1 if j == 0 else 0]
            ring = rows[j][ROCK[0] : FOOT + 1]
            sections = [("face", ring + [bm.verts.new((corner.co.x, corner.co.y, 0.0)), corner])]
        else:
            # the slope's half is grass, which the game leaves out where a berry bed lies under it
            lip = rows[j][ROCK[0]].co
            below = bm.verts.new((lip.x, lip.y, 0.0))
            sections = [("grass", rows[j][: ROCK[0] + 1] + [below]), ("face", rows[j][ROCK[0] : FOOT + 1] + [below])]
        k = 1 if j == 0 else -2
        outwards = rows[j][0].co - rows[k][0].co  # away from the piece, along the ridge
        outwards.z = 0
        for part, ring in sections:
            try:
                f = bm.faces.new(ring)
            except ValueError:
                continue
            f.normal_update()
            if f.normal.dot(outwards) < 0:
                f.normal_flip()
            for loop in f.loops:
                loop[uv].uv = (loop.vert.co.x + loop.vert.co.y, loop.vert.co.z)
            part_of[f] = part
    for f, part in part_of.items():
        f.material_index = MATERIALS[part]
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges)
    ob = kit.from_bmesh(name, bm)
    for m in mats:
        ob.data.materials.append(m)
    kit.smooth(ob, angle=75)
    set_normals(ob, rock_normals)
    return ob


def _key(p):
    return (round(p.x, 5), round(p.y, 5), round(p.z, 5))


def smooth_rock_normals(grid):
    """The rock's smooth normals, worked out from the rows of points rather than the mesh, so
    that rows carried on past a port (ghost rows, not part of the mesh) count: two pieces then
    give the same normals where they meet, with no shading seam. Keyed by position."""
    bands = range(ROCK[0], FOOT)  # the rock's bands: top and face
    normals = {}
    for j in range(len(grid)):
        for i in ROCK:
            acc = Vector((0.0, 0.0, 0.0))
            for b in (i - 1, i):
                if b not in bands:
                    continue
                for jj in (j - 1, j):
                    if 0 <= jj < len(grid) - 1:
                        a, b1, c, d = grid[jj][b], grid[jj][b + 1], grid[jj + 1][b + 1], grid[jj + 1][b]
                        acc += (c - a).cross(d - b1)  # area-weighted, facing out (the faces' winding)
            if acc.length > 1e-12:
                # half towards the sky, so a ledge isn't much darker for the way it faces
                normals[_key(grid[j][i])] = (acc.normalized() + Vector((0.0, 0.0, 1.6))).normalized()
    return normals


def set_normals(ob, rock_normals):
    """Light the grass slope and the shade like the flat ground: their normals point straight
    up, so the back slope runs into the ground with no line where it faces away from the sun
    (on the GBA the high ground is one colour); the slope still shows in its outline and in the
    shadow the rock casts on it. The rock gets smooth_rock_normals, split from the grass's;
    the cross-section faces at the ports stay flat."""
    me = ob.data
    up = {MATERIALS["grass"], MATERIALS["shade"]}
    bm = bmesh.new()
    bm.from_mesh(me)
    for e in bm.edges:
        if len(e.link_faces) == 2 and (e.link_faces[0].material_index in up) != (e.link_faces[1].material_index in up):
            e.smooth = False
    bm.to_mesh(me)
    bm.free()
    normals = [tuple(n.vector) for n in me.corner_normals]
    for p in me.polygons:
        for li in p.loop_indices:
            if p.material_index in up:
                normals[li] = (0.0, 0.0, 1.0)
            elif p.loop_total > 4:  # a port's cross-section
                normals[li] = tuple(p.normal)
            else:
                n = rock_normals.get(_key(me.vertices[me.loops[li].vertex_index].co))
                if n is not None:
                    normals[li] = tuple(n)
    me.normals_split_custom_set(normals)


def build(mats):
    y = RIDGE_Y
    W, E = -0.5, 0.5
    pieces = {}
    # a straight run: west port to east port
    pieces["straight"] = sweep("ledge_straight", Ridge(_v(W, y), _v(E, y)), ports=(0, -1), mats=mats)

    # ends: the step comes down into the ground over a third of a tile, rounding off near the edge
    tip_l, tip_r, length = -0.45, 0.45, 0.34

    def end(name, a, b, tip, port):
        r = Ridge(_v(a, y), _v(b, y), per_tile=40)
        return sweep(name, r, taper=lambda j: ramp(r.point(j, 0).x, tip, length), ports=port, mats=mats)

    pieces["end_left"] = end("ledge_end_left", tip_l, E, tip_l, (-1,))  # the west end: the ridge carries on east
    pieces["end_right"] = end("ledge_end_right", W, tip_r, tip_r, (0,))  # the east end: it carries on west
    r1 = Ridge(_v(tip_l, y), _v(tip_r, y), per_tile=40)
    pieces["single"] = sweep(
        "ledge_single",
        r1,
        mats=mats,
        taper=lambda j: min(ramp(r1.point(j, 0).x, tip_l, length), ramp(r1.point(j, 0).x, tip_r, length)),
    )
    # corners: the ridge turns at (0.25, -0.25)
    x = -RIDGE_Y
    pieces["corner_outer"] = sweep(
        "ledge_corner_outer", Ridge(_v(W, y), _v(x, E), corner=_v(x, y)), ports=(0, -1), mats=mats
    )
    pieces["corner_inner"] = sweep(
        "ledge_corner_inner", Ridge(_v(x, W), _v(E, y), corner=_v(x, y)), ports=(0, -1), mats=mats
    )
    # the same where the ground behind the ledge really is higher. A run ends at whatever stands
    # beside it, a cliff or higher ground, so its ends are straight too.
    nw, ne, sw = (W, E), (E, E), (W, W)
    pieces["step"] = sweep("ledge_step", Ridge(_v(W, y), _v(E, y)), ports=(0, -1), mats=mats, high=(ne, nw))
    pieces["step_outer"] = sweep(
        "ledge_step_outer", Ridge(_v(W, y), _v(x, E), corner=_v(x, y)), ports=(0, -1), mats=mats, high=(nw,)
    )
    pieces["step_inner"] = sweep(
        "ledge_step_inner", Ridge(_v(x, W), _v(E, y), corner=_v(x, y)), ports=(0, -1), mats=mats, high=(ne, nw, sw)
    )
    return pieces


def rock_texture():
    """The rock, a tile along the ridge (u) by the face from lip to foot (v): each boulder light on
    its upper shoulder and darker towards the crease, in the soft-edged flat shades
    of a painted cartoon rather than a photograph's grain."""
    w, h = 512, 256
    shades = [np.array([int(c[k : k + 2], 16) / 255 for k in (1, 3, 5)]) for c in ROCK_SHADES]
    px = np.ones((h, w, 4), np.float32)
    for y in range(h):
        v = min(1.0, max(0.0, ((y + 0.5) / h - 0.02) / 0.96))
        for x in range(w):
            s = (x + 0.5) / w
            rock, inset, across = boulder(s, v)
            _, edge, top, _, _ = rock
            # 0 the lightest shade .. 4 the darkest: a rock is light on its left, darker on its right
            tone = 1.5 + 0.8 * min(1.0, max(0.0, (across - edge) / 0.12 + 0.5))
            # the shade of the grass that hangs over the lip, and a little darker at the foot
            tone += 1.3 * max(0.0, 1.0 - v / 0.16) + 0.3 * max(0.0, (v - top) / (1.0 - top))
            # the creases: a shade or so darker than the rock, each fading out along the face, so
            # they don't read as rings around a tube
            near = ROCKS.index(rock) if across < 0.5 else (ROCKS.index(rock) + 1) % len(ROCKS)
            depth = max(0.0, 1.0 - ((v - ROCKS[near][4]) / 0.75) ** 2)
            tone += 1.2 * depth * max(0.0, 1.0 - inset / 0.035)
            tone = min(3.999, max(0.0, tone))
            k = int(tone)
            f = min(1.0, max(0.0, (tone - k - 0.5) / 0.7 + 0.5))  # flat shades with a soft step
            px[y, x, :3] = shades[k] * (1 - f) + shades[k + 1] * f
    img = bpy.data.images.new("ledge_rock", w, h)
    img.pixels = px.ravel()
    img.filepath_raw = os.path.join(kit._TMP, "ledge_rock.png")
    img.file_format = "PNG"
    img.save()
    path = img.filepath_raw
    bpy.data.images.remove(img)
    return path


def shade_material():
    """The shadow at the foot of the face: black, with an alpha that fades from SHADOW_ALPHA at
    the foot (v = 0) to nothing (v = 1), from a tiny texture the shade's UVs pick from. Alpha
    taken straight from a texture is what the glTF exporter writes as alphaMode BLEND."""
    w, h = 4, 64
    px = []
    for r in range(h):  # Blender's rows run bottom-up: v = r / (h - 1)
        t = r / (h - 1)
        px += [0.0, 0.0, 0.0, SHADOW_ALPHA * (1 - t * t * (3 - 2 * t))] * w
    img = bpy.data.images.new("ledge_shade", w, h, alpha=True)
    img.pixels = px
    img.filepath_raw = os.path.join(kit._TMP, "ledge_shade.png")
    img.file_format = "PNG"
    img.save()
    m = bpy.data.materials.new("ledge_shade")
    m.use_nodes = True
    m.use_backface_culling = True
    m.surface_render_method = "BLENDED"
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 1.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.0
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = img
    tn.location = (-500, 200)
    nt.links.new(tn.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tn.outputs["Alpha"], bsdf.inputs["Alpha"])
    m.diffuse_color = (0, 0, 0, SHADOW_ALPHA)
    return m


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    rock = kit.material("ledge_rock", tex=rock_texture(), rough=0.9)
    mats = [
        kit.material("ledge_grass", base=GRASS, rough=0.9),
        rock,
        shade_material(),
    ]
    pieces = build(mats)
    kit.export(list(pieces.values()), "ledges", out=out)
    if blend:
        for i, ob in enumerate(pieces.values()):  # side by side for a look in Blender
            ob.location.x = i * 1.5
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(blend))


main()
