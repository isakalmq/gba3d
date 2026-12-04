# Ledges (one-way ridges) for the 3D layer: a kit of pieces that join up into a ledge of any
# length and shape, built from code like the interior pieces:
#
#   blender -b --factory-startup -P tools/blender/outdoor/ledges.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/outdoor/ledges.glb: one mesh per shape the bridge reports
# (bridge/Ledges.cs, LedgeShape), named ledge_straight, ledge_end_left, ledge_end_right,
# ledge_single, ledge_corner_outer and ledge_corner_inner, sharing one rock texture. World3D
# places one per ledge tile, turned to the way it drops. tools/blender/outdoor/preview.py lays
# them out like the game for review.
#
# A ledge is a low ridge with a grassy back slope on the high side and a steep rock face on the
# side you jump down to. On the GBA the ridge runs through the half of the tile it drops to (the
# lower half of a south ledge), so here the lip runs a quarter tile from the tile's centre
# towards the drop. Every piece is the same cross-section swept along its ridge line, so
# pieces meet without a seam:
#   - Units are tiles (1 Blender unit = 1 tile = 1 Godot unit). The origin is the tile's centre
#     at ground level; the tile spans [-0.5, 0.5] in X and Y.
#   - Each piece is modelled dropping south (-Y, +Z in Godot) and turned by World3D. The ridge
#     line is travelled with the drop on the right, and it reaches the tile's edge at "ports":
#     a straight run goes from the west port to the east port (y = -0.25); the outer corner
#     (the high ground's south-east corner, MB_JUMP_SOUTHEAST) comes in from the west and turns
#     north (x = +0.25); the inner corner (the low ground's north-west corner, Route 101's 0x06E)
#     comes up from the south and turns east. Ends and single tiles taper to a rounded tip.
#   - The rock's bumps repeat three times per tile along the ridge and its texture once; each
#     piece holds whole repeats of both, so they carry on across pieces.
# Colours follow the interior kit (tools/blender/interior/kit.py): sRGB as the GBA shows them,
# scaled by GAME_EXPOSURE on export. The grass is World3D's ground colour, so the back slope
# runs into the ground without a line.
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "interior"))
import kit  # noqa: E402

OUT_DEFAULT = os.path.join(kit.ROOT, "godot", "assets", "outdoor")

# -- the cross-section ---------------------------------------------------------------------
# (d, z): d is the distance from the ridge line towards the high side (negative: towards the
# drop), z the height. From the foot of the grassy back slope over the rock crest and lip,
# down the face, and out over the shaded ground at its foot, as the GBA draws a shadow under
# a ledge. The slope dips 1 cm below the ground so no gap shows against it; the face stands
# on the shade, which lies just above the ground, so no bare ground shows between them.
PROFILE = [
    (0.70, -0.01), (0.58, 0.03), (0.46, 0.09), (0.35, 0.165), (0.25, 0.245),     # grass back slope
    (0.17, 0.31), (0.09, 0.375), (0.01, 0.425), (-0.06, 0.44), (-0.115, 0.41),   # rock: top, crest, lip
    (-0.15, 0.33), (-0.165, 0.23), (-0.18, 0.13), (-0.195, 0.05), (-0.205, 0.006), # rock: the face
    (-0.215, 0.004), (-0.28, 0.004), (-0.36, 0.004), (-0.44, 0.004), (-0.52, 0.004),  # shade on the ground
]
# what each band between two profile points is
PARTS = ["grass"] * 5 + ["top"] * 4 + ["face"] * 5 + ["shade"] * 5
ROCK = range(5, 15)      # the points on the rock, which get its bumps
FOOT = 14
# how far each shade point is from the shadow at the foot: 0 in it, 1 none left
SHADE = [1.0] * 14 + [0.0, 0.0, 0.3, 0.65, 0.9, 1.0]
MATERIALS = {"grass": 0, "top": 1, "face": 2, "shade": 3}

LUMP_REPEATS = 3         # the bumps repeat every third of a tile, the texture every tile
RIDGE_Y = -0.25          # the ridge line, a quarter tile towards the drop
CORNER_RADIUS = 0.25     # the ridge line's bend in a corner
GRASS = "#75af5e"        # World3D's ground, Color(0.33, 0.5, 0.26), before GAME_EXPOSURE
# The shadow on the ground at the foot is a see-through black that fades out (alpha blended):
# it darkens whatever ground it lies on, and where two pieces' shadows overlap (around a
# corner) they darken together in any order, instead of two opaque surfaces at one height
# fighting over who is in front. The most it takes away from the light below it:
SHADOW_ALPHA = 0.42
# the texture is redder than the GBA's mauve rock: a light top (#9c7373 .. #bd948b) and a
# darker face (#835a5a .. #624152), as on the GBA, where the face reads as the drop
TOP_TINT, FACE_TINT = "#ecf2ff", "#b6bee3"


def lumps(s, i):
    """Bumps of the rock along the ridge (s in tiles, periodic over 1 / LUMP_REPEATS) at profile
    point i: three chunky lobes per tile, slanting with height like the GBA's diagonal rock
    chunks, with finer ripples on them."""
    if i > FOOT:
        return lumps(s, FOOT)[0], 0.0                    # the shade follows the foot of the face
    if i not in ROCK:
        return 0.0, 0.0
    k = i - ROCK[0]
    t = s + 0.045 * k                                    # slant: the chunks lean as they rise
    chunk = 1 - abs(math.sin(math.pi * (3 * t + 0.15)))  # three creased lobes per tile
    fine = 0.5 * math.sin(2 * math.pi * (6 * t + 0.3)) + 0.3 * math.sin(2 * math.pi * (12 * s + 0.6 + 0.1 * k))
    v = chunk - 0.6 + 0.25 * fine
    face = min(1.0, max(0.0, (0.1 - PROFILE[i][0]) / 0.1))   # the face bulges, the top rises
    top = 1.0 - 0.6 * face
    return 0.04 * v * (0.4 + face), 0.045 * v * top          # (outwards towards the drop, up)


# -- ridge lines ---------------------------------------------------------------------------
def _v(x, y):
    return Vector((x, y))


def _left(u):
    return Vector((-u.y, u.x))


class Ridge:
    """A ridge line: one straight leg, or two at a right angle with a rounded bend. point(j, d)
    is sample j offset by d to the left (the high side); offsets inside the bend that would fold
    back on themselves are mitred instead."""

    def __init__(self, a, b, corner=None, per_tile=24, bend_steps=16):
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
        self.sgn = 1 if turn > 0 else -1                     # +1: a left turn, the high side inside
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
        r, e = CORNER_RADIUS, d * self.sgn                  # e > 0: inside the bend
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


def cap_taper(x, tip, length):
    """0 at a ridge's tip, rising like a quarter circle to 1 at `length` from it."""
    u = min(1.0, max(0.0, abs(x - tip) / length))
    return math.sqrt(max(0.0, 1 - (1 - u) ** 2))


# -- building a piece ----------------------------------------------------------------------
def sweep(name, ridge, mats, taper=None, ports=()):
    """The profile swept along `ridge`. taper(j) gives (width, height) factors per sample for
    rounded ends; ports are the sample indices (0 or -1) where the ridge leaves the tile, which
    get a cross-section face (hidden inside the neighbour's ridge when there is one)."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    # a piece holds whole repeats of the bumps and of the texture, so both carry on into the
    # next piece; they stretch a little to fit (the inner corner's short bend most)
    n_tiles = max(1, round(ridge.length))
    n_lumps = max(1, round(ridge.length * LUMP_REPEATS)) / LUMP_REPEATS
    rows, us = [], []
    for j in range(len(ridge.samples)):
        along = ridge.s(j) / ridge.length if ridge.length > 0 else 0
        s = along * n_lumps
        wd, wz = taper(j) if taper else (1.0, 1.0)
        row = []
        for i, (d, z) in enumerate(PROFILE):
            out, up = lumps(s, i)
            dd = (d - out) * wd
            p = ridge.point(j, dd)
            zz = (z + up) * wz
            row.append(bm.verts.new((p.x, p.y, zz)))
        rows.append(row)
        us.append(along * n_tiles)
    # rock: v along the profile, so the texture isn't stretched down the face; shade: v picks
    # how dark from its gradient (kept off the edges, which wrap)
    vs = [0.0]
    for i in range(1, len(PROFILE)):
        (d0, z0), (d1, z1) = PROFILE[i - 1], PROFILE[i]
        vs.append(vs[-1] + math.hypot(d1 - d0, z1 - z0))
    part_of = {}
    for j in range(len(rows) - 1):
        for i in range(len(PROFILE) - 1):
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
                ii = (rows[jj].index(loop.vert))
                loop[uv].uv = (us[jj], vs[ii] * 1.6) if rock else (0.5, 0.03 + 0.94 * SHADE[ii])
            part_of[f] = PARTS[i]
    for j in ports:
        ring = rows[j][:FOOT + 1]                            # the ridge's cross-section; the shade is flat
        k = 1 if j == 0 else -2
        outwards = (ring[0].co - rows[k][0].co)               # away from the piece, along the ridge
        outwards.z = 0
        try:
            f = bm.faces.new(ring)
        except ValueError:
            continue
        f.normal_update()
        if f.normal.dot(outwards) < 0:
            f.normal_flip()
        for loop in f.loops:
            loop[uv].uv = (loop.vert.co.x + loop.vert.co.y, loop.vert.co.z)
        part_of[f] = "face"
    for f, part in part_of.items():
        f.material_index = MATERIALS[part]
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges)
    ob = kit.from_bmesh(name, bm)
    for m in mats:
        ob.data.materials.append(m)
    kit.smooth(ob, angle=75)
    flat_ground(ob)
    return ob


def flat_ground(ob):
    """Light the grass slope and the shade like the flat ground: their normals point straight
    up, so the back slope runs into the ground with no line where it faces away from the sun
    (on the GBA the high ground is one colour); the slope still shows in its outline and in the
    shadow the rock casts on it. The rock keeps its own normals, split from the grass's."""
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
        if p.material_index in up:
            for li in p.loop_indices:
                normals[li] = (0.0, 0.0, 1.0)
    me.normals_split_custom_set(normals)


def build(mats):
    y = RIDGE_Y
    W, E = -0.5, 0.5
    pieces = {}
    # a straight run: west port to east port
    pieces["straight"] = sweep("ledge_straight", Ridge(_v(W, y), _v(E, y)), ports=(0, -1), mats=mats)

    # ends: the ridge narrows and drops to a rounded tip; the face stays tall nearly to the end
    tip_l, tip_r, cap_w, cap_h = -0.44, 0.44, 0.42, 0.26

    def end(name, a, b, tip, port):
        r = Ridge(_v(a, y), _v(b, y), per_tile=36)
        def taper(j):
            x = r.point(j, 0).x
            return cap_taper(x, tip, cap_w), cap_taper(x, tip, cap_h)
        return sweep(name, r, taper=taper, ports=port, mats=mats)

    pieces["end_left"] = end("ledge_end_left", tip_l, E, tip_l, (-1,))      # the west end: the ridge carries on east
    pieces["end_right"] = end("ledge_end_right", W, tip_r, tip_r, (0,))     # the east end: it carries on west
    r1 = Ridge(_v(tip_l, y), _v(tip_r, y), per_tile=36)
    pieces["single"] = sweep(
        "ledge_single", r1, mats=mats,
        taper=lambda j: (min(cap_taper(r1.point(j, 0).x, tip_l, cap_w), cap_taper(r1.point(j, 0).x, tip_r, cap_w)),
                         min(cap_taper(r1.point(j, 0).x, tip_l, cap_h), cap_taper(r1.point(j, 0).x, tip_r, cap_h))))
    # corners: the ridge turns at (0.25, -0.25)
    x = -RIDGE_Y
    pieces["corner_outer"] = sweep("ledge_corner_outer", Ridge(_v(W, y), _v(x, E), corner=_v(x, y)),
                                   ports=(0, -1), mats=mats)
    pieces["corner_inner"] = sweep("ledge_corner_inner", Ridge(_v(x, W), _v(E, y), corner=_v(x, y)),
                                   ports=(0, -1), mats=mats)
    return pieces


def shade_material():
    """The shadow at the foot of the face: black, with an alpha that fades from SHADOW_ALPHA at
    the foot (v = 0) to nothing (v = 1), from a tiny texture the shade's UVs pick from. Alpha
    taken straight from a texture is what the glTF exporter writes as alphaMode BLEND."""
    w, h = 4, 64
    px = []
    for r in range(h):                                   # Blender's rows run bottom-up: v = r / (h - 1)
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
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    blend = a[a.index("--blend") + 1] if "--blend" in a else None
    pos = [v for i, v in enumerate(a) if v != "--blend" and (i == 0 or a[i - 1] != "--blend")]
    out = os.path.abspath(pos[0]) if pos else OUT_DEFAULT
    os.makedirs(out, exist_ok=True)
    kit.reset()
    rock_normal = kit.derived_normal("rock_cliff.jpg", 3.0)
    mats = [
        kit.material("ledge_grass", base=GRASS, rough=0.9),
        kit.material("ledge_rock_top", tex="rock_cliff.jpg", tint=TOP_TINT, rough=0.85, normal=rock_normal.filepath_raw),
        kit.material("ledge_rock_face", tex="rock_cliff.jpg", tint=FACE_TINT, rough=0.9, normal=rock_normal.filepath_raw),
        shade_material(),
    ]
    pieces = build(mats)
    kit.export(list(pieces.values()), "ledges", out=out)
    if blend:
        for i, ob in enumerate(pieces.values()):   # side by side for a look in Blender
            ob.location.x = i * 1.5
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(blend))


main()
