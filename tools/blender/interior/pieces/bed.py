# Brendan's bed (LittlerootTown_BrendansHouse_2F, column 1, rows 4-5) as a model for the
# 3D layer, built entirely from code so it can be tweaked and rebuilt:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/bed.py
#
# writes godot/assets/interior/bed.glb. Options after `--`: an output directory, and
# `--blend FILE` to also save the scene. tools/blender/interior/preview.py renders it.
#
# The sprite, made solid: a single bed with a grey-blue tubular metal frame (a tall hoop
# at the head, a low one at the foot), a white pillow, and a white duvet that drapes over
# the sides (lavender there, as the sprite shades them) and is turned back at the top
# over a band with the sprite's two orange-yellow stripes. The duvet is a cloth sheet
# laid over the rounded mattress (`cloth_point`), so it bends over the edges, flares a little
# and waves at the hem; its UVs follow the cloth, so the weave runs on over the edges.
#
# Units are tiles (1 Blender unit = 1 tile, the player is 1.5 tall). The origin is the
# middle of the footprint at floor level, the head is to the north (+Y). The frame is
# 1.30 wide (the bed's tile is 1 wide: like the sprite, it overhangs the walkable tiles
# beside it a little) and 1.98 long; the mattress top is at 0.48, the duvet at ~0.54-0.57,
# the headboard 1.03 and the footboard 0.69 high.
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

kit.reset()

# -- dimensions --------------------------------------------------------------------------
POST_X = 0.61           # frame posts (tube centres) at x = +-POST_X
TUBE_R = 0.034
HEAD_Y, FOOT_Y = 0.95, -0.95
HEAD_TOP, FOOT_TOP = 1.00, 0.66
HOOP_R = 0.15           # corner radius of the hoops
RAIL_Z = 0.265          # height of the bars that carry the mattress

MAT_X, MAT_Y0, MAT_Y1 = 0.50, -0.82, 0.90      # mattress half width, foot and head ends
MAT_Z0, MAT_Z1, MAT_R = 0.28, 0.48, 0.06       # bottom, top, edge radius

DUVET_T = 0.06                        # duvet thickness
FLAT_W = MAT_X - MAT_R                # half width of the flat top
DRAPE_R = MAT_R + DUVET_T             # radius the duvet bends with over the mattress edge
DUVET_Z = MAT_Z1 + DUVET_T            # top of the duvet
FOOT_FLAT = MAT_Y0 + MAT_R            # where the duvet starts to bend down at the foot
FOLD_Y = 0.40                         # the turned-back top edge
RETURN = 0.22                         # how far the turned-back band reaches down the bed
HANG = 0.20                           # how far the duvet hangs below the mattress edge
HANG_BAND = 0.15                      # ... and the turned-back band
CORNER_P = 6                          # foot corners: superellipse exponent (2 = round, hangs low)
FLARE = 0.07                          # outward flare of the hanging part (per unit down)
BEND = math.pi * DRAPE_R / 2
REACH = BEND + HANG                   # cloth beyond the flat top, measured on the cloth
# the turned-back band, measured from the fold: a wide stripe, white, a narrow stripe
STRIPES = ((0.0, 0.095), (0.137, 0.185))
SIDE_FROM = 0.45 * BEND               # the lavender side starts this far round the edge

# -- materials ---------------------------------------------------------------------------
COTTON = "bed_cotton.jpg"             # generated, tileable, grey: tinted per material
# bed: Brendan's; bed_may: May's, the same bed with lavender stripes and piping on the
# turned-back band (the sprite's #bda5e7) instead of the orange ones
NAME, C = kit.variant({
    "bed": dict(side="#e3d9f6", stripe="#ffc24a", piping="#a9cdf2", metal="#a2a5c3"),
    "bed_may": dict(side="#e7def7", stripe="#bda5e7", piping="#bdbdf7", metal="#a2a5c3"),
})
M = {
    "white": kit.material("duvet", tex=COTTON, tint="#fcfaff", rough=0.88, bump=1.6),
    "side": kit.material("duvet_side", tex=COTTON, tint=C["side"], rough=0.88, bump=1.6),
    "stripe": kit.material("stripe", tex=COTTON, tint=C["stripe"], rough=0.85, bump=1.6),
    "sheet": kit.material("sheet", tex=COTTON, tint="#f3f6fd", rough=0.9, bump=1.2),
    "pillow": kit.material("pillow", tex=COTTON, tint="#f7faff", rough=0.88, bump=1.2),
    "piping": kit.material("piping", tex=COTTON, tint=C["piping"], rough=0.8, bump=1.0),
    "metal": kit.material("frame", base=C["metal"], rough=0.32),
    "rubber": kit.material("feet", base="#55556a", rough=0.75),
}
TEX_REPEAT = 0.45                     # the weave repeats every this many units of cloth


# -- the duvet: a sheet of cloth laid over the mattress -----------------------------------
def bend(d, r):
    """(outwards, downwards) of a point d along the cloth past the edge of the flat top,
    for cloth that bends round an edge of radius r and then hangs, flaring slightly."""
    if d <= math.pi * r / 2:
        a = d / r
        return r * math.sin(a), r * (1 - math.cos(a))
    s = d - math.pi * r / 2
    return r + FLARE * s, r + s


def layer(t):
    """(y on the bed, height above the duvet's top surface, cloth past the foot edge, hang)
    at t along the cloth's length. The duvet: t < 0 hangs over the foot, 0..LEN_FLAT lies
    on top. The turned-back band: t in LEN_FLAT..ROLL_END rolls round the duvet's cut edge
    (from its underside, radius DUVET_T), then runs back down the bed on top of it."""
    if t < 0:
        return FOOT_FLAT, 0.0, -t, HANG
    if t <= LEN_FLAT:
        return FOOT_FLAT + t, 0.0, 0.0, HANG
    if t <= ROLL_END:
        ph = (t - LEN_FLAT) / DUVET_T
        return FOLD_Y + DUVET_T * math.sin(ph), -DUVET_T * math.cos(ph), 0.0, HANG_BAND
    return FOLD_Y - (t - ROLL_END), DUVET_T, 0.0, HANG_BAND


LEN_FLAT = FOLD_Y - FOOT_FLAT
ROLL_END = LEN_FLAT + math.pi * DUVET_T


def puff(x, y):
    """The duvet is a little fuller in the middle, and not quite flat."""
    k = 1 - (x / FLAT_W) ** 2
    e = min(max((y - FOOT_FLAT) / 0.25, 0.0), 1.0)
    return k * e * (0.028 + 0.006 * math.sin(7.0 * y + 2.0 * x) + 0.004 * math.sin(11.0 * x - 4.0 * y + 1.3))


def past_edge(u, t):
    """How far past the flat top (u, t) is, on the parameter grid, and which way."""
    dx = max(0.0, abs(u) - FLAT_W)
    dy = max(0.0, -t)
    sx = 1.0 if u >= 0 else -1.0
    if dx > 0 and dy > 0:
        # a foot corner: a superellipse rather than a circle, so the corner hangs only a
        # little lower than the sides instead of dropping like a cone
        d = (dx ** CORNER_P + dy ** CORNER_P) ** (1 / CORNER_P)
        n = math.hypot(dx, dy)
        return d, sx * dx / n, -dy / n
    if dy > 0:
        return dy, 0.0, -1.0
    return dx, sx, 0.0


def cloth_point(u, t):
    y0, lift, _, hang = layer(t)
    r, top = DRAPE_R + lift, DUVET_Z + lift
    sx = 1.0 if u >= 0 else -1.0
    ax = min(abs(u), FLAT_W)
    top += puff(sx * ax, y0)
    d, ox, oy = past_edge(u, min(t, 0.0) if t < 0 else 1.0)
    # every layer's hem ends `hang` below its bend, wherever the grid ends
    d *= (math.pi * r / 2 + hang) / REACH
    out, down = bend(d, r)
    x, y, z = sx * ax + ox * out, y0 + oy * out, top - down
    below = max(0.0, d - math.pi * r / 2)
    if below > 0:                                   # soft vertical folds in the hanging part
        q = 2 * math.pi * (x + y)
        w = (below / HANG) * (0.010 * math.sin(q / 0.24 + 0.7) + 0.005 * math.sin(q / 0.11 + 2.1))
        x, y = x + ox * w, y + oy * w
    return (x, y, z), d


def cloth(name, us, ts, flip=False):
    """A sheet over the parameter grid us x ts, with materials and UVs from the grid."""
    verts, params = [], []
    for t in ts:
        for u in us:
            p, _ = cloth_point(u, t)
            verts.append(p)
            params.append((u, t))
    nu = len(us)
    faces, kinds = [], []
    for j in range(len(ts) - 1):
        for i in range(nu - 1):
            a, b, c, d = j * nu + i, j * nu + i + 1, (j + 1) * nu + i + 1, (j + 1) * nu + i
            faces.append((a, d, c, b) if flip else (a, b, c, d))
            uc, tc = (us[i] + us[i + 1]) / 2, (ts[j] + ts[j + 1]) / 2
            kinds.append(cloth_kind(uc, tc))
    ob = kit.from_pydata(name, verts, faces)
    me = ob.data
    for k in ("white", "side", "stripe"):
        me.materials.append(M[k])
    order = ["white", "side", "stripe"]
    for p, k in zip(me.polygons, kinds):
        p.material_index = order.index(k)
        p.use_smooth = True
    uv = me.uv_layers.new(name="UVMap")
    for p in me.polygons:
        for li in p.loop_indices:
            u, t = params[me.loops[li].vertex_index]
            uv.data[li].uv = (u / TEX_REPEAT, t / TEX_REPEAT)
    # thickness inwards, then round off the cut edges
    so = ob.modifiers.new("Solidify", "SOLIDIFY")
    so.thickness = DUVET_T
    so.offset = -1
    so.use_even_offset = True
    so.use_quality_normals = True
    bv = ob.modifiers.new("Bevel", "BEVEL")
    bv.width = 0.014
    bv.segments = 2
    bv.limit_method = "ANGLE"
    bv.angle_limit = math.radians(50)
    return ob


def cloth_kind(u, t):
    if t > LEN_FLAT:
        s = t - ROLL_END
        if s < 0 or any(a <= s < b for a, b in STRIPES):
            return "stripe"
    d, _, _ = past_edge(u, t)
    return "side" if d > SIDE_FROM else "white"


def ramp(a, b, n):
    return [a + (b - a) * i / n for i in range(n + 1)]


def merged(*lists):
    out = []
    for v in sorted(v for l in lists for v in l):
        if not out or v - out[-1] > 1e-6:
            out.append(v)
    return out


beyond = merged(ramp(0, BEND, 7)[1:], ramp(BEND, REACH, 6)[1:], [SIDE_FROM])
us = [-(FLAT_W + d) for d in reversed(beyond)] + ramp(-FLAT_W, FLAT_W, 14) + [FLAT_W + d for d in beyond]
duvet = cloth("duvet", us, [-d for d in reversed(beyond)] + ramp(0, LEN_FLAT, 16))
band = cloth("duvet_fold", us, merged(ramp(LEN_FLAT, ROLL_END, 8),
                                      [ROLL_END + s for s in ramp(0, RETURN, 9)],
                                      [ROLL_END + v for st in STRIPES for v in st]), flip=True)

# -- mattress (in its fitted sheet) and pillow --------------------------------------------
mattress = kit.box_minmax("mattress", (-MAT_X, MAT_Y0, MAT_Z0), (MAT_X, MAT_Y1, MAT_Z1), M["sheet"],
                          bevel=MAT_R, segments=5)
kit.uv_box(mattress, TEX_REPEAT)


def pillow():
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)
    hx, hy, hz = 0.37, 0.20, 0.09
    for v in bm.verts:
        nx, ny, nz = v.co
        # thinner towards the seams, with a dent where a head would lie
        k = (1 - 0.65 * abs(nx) ** 3) * (1 - 0.65 * abs(ny) ** 3)
        z = nz * hz * k
        if nz > 0:
            z -= 0.016 * math.exp(-(nx * nx * 2.5 + ny * ny * 2.0))
        v.co = (nx * hx, ny * hy, z)
    ob = kit.from_bmesh("pillow", bm, M["pillow"], (0, 0.655, MAT_Z1 + 0.078))
    ob.rotation_euler = (math.radians(-7), 0, 0)      # leaning back against the headboard
    kit.subsurf(ob, 2)
    kit.uv_box(ob, TEX_REPEAT, world=False)
    return ob


def seam_of(ob):
    """The smoothed pillow's middle ring (its seam), in the pillow's own coordinates."""
    import bpy
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    ring = [v.co.copy() for v in me.vertices if abs(v.co.z) < 1e-4]
    ev.to_mesh_clear()
    ring.sort(key=lambda c: math.atan2(c.y, c.x))
    return [tuple(c) for c in ring]


pil = pillow()
# piping round the pillow's seam (the sprite's light blue pillow edge)
piping = kit.tube("piping", seam_of(pil), 0.0085, M["piping"], segments=8, closed=True)
piping.location = pil.location
piping.rotation_euler = pil.rotation_euler
kit.uv_box(piping, TEX_REPEAT, world=False)

# -- the frame: two hoops of tube, the bars between them, rubber feet ----------------------
def hoop(y, top, name):
    r = HOOP_R
    pts = ([(-POST_X, y, 0.035)] + kit.arc((-POST_X + r, y, top - r), r, 180, 90, 8)
           + kit.arc((POST_X - r, y, top - r), r, 90, 0, 8) + [(POST_X, y, 0.035)])
    return kit.tube(name, pts, TUBE_R, M["metal"], segments=12)


parts = [hoop(HEAD_Y, HEAD_TOP, "headboard"), hoop(FOOT_Y, FOOT_TOP, "footboard")]
for y in (HEAD_Y, FOOT_Y):
    parts.append(kit.tube("crossbar", [(-POST_X, y, RAIL_Z), (POST_X, y, RAIL_Z)], TUBE_R * 0.8, M["metal"], segments=12))
    for x in (-POST_X, POST_X):
        foot = kit.lathe("foot", [(0, 0), (0.036, 0), (0.040, 0.007), (0.038, 0.045), (0, 0.045)],
                         (x, y, 0), M["rubber"], segments=20)
        kit.smooth(foot, 50)
        parts.append(foot)
for x in (-0.44, 0.44):                                # side rails under the mattress
    parts.append(kit.box_minmax("rail", (x - 0.012, FOOT_Y, RAIL_Z - 0.03), (x + 0.012, HEAD_Y, MAT_Z0),
                                M["metal"], bevel=0.004, segments=2))

bed = kit.join([duvet, band, mattress, pil, piping] + parts, "bed")
kit.export([bed], NAME)
