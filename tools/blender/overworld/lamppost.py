# The street lamp of Rustboro City (Rustboro tileset: the lamp's head, metatile 0x212 or
# 0x213, over its post, 0x21a): a cast-iron lamp post with a six-sided lantern under a
# six-sided cap, seventeen of them along Rustboro's streets, as a model for the 3D layer, built
# from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/lamppost.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/lamppost.glb (then run `make godot` to import it);
# tools/blender/interior/preview.py renders it for review (--outdoor --grid 0,0). World3D
# draws every lamp post of a map as one MultiMesh of the GLB's first mesh, so everything is
# joined into ONE object: two materials (iron and glass), each a surface.
#
# The sprite (16 x 32 px, the head's tile over the post's; A dark #29315a, B navy #414a6a,
# C slate #62627b, D grey #83838b, E light blue #9cb4de, F white #dee6ee):
#
#    0  ........A.......   the finial
#    1  ......BAFAA.....   the cap: a dome over a brim 11 px across (rows 4-5), lit grey
#    2  .....BDADACA....   on its left
#    3  ....BDACCBABA...
#    4  ...BDDDAAABBBA..
#    5  ...BDDDDCBBBBA..
#    6  ....BBDDCCBAA...   the brim's underside
#    7  ....AECBBBBEA...   the globe's top in the cap's shade, its rim light blue
#    8  .....CFFFEEB....   the globe: a bowl 7 px across, white on its lit side and light
#    9  .....AFFEEEA....   blue on the other, narrowing down to
#   10  ......AFEEA.....
#   11  .......AAA......   the cup it sits in
#   12  ......BACAA.....   a ball on top of the post, a glint on each side
#   13  .....BFAAADA....
#   14  ......AADAA.....
#   15  .......BAA......   the post: 3 px, navy, a grey highlight down its middle
#  ...  .......BDA......   (rows 16-23)
#   24  ......BDDDB.....   the base: 5 px across, its top lit
#   25  ......BBDBA.....
#   26  ......BBBBA.....
#   27  ......BBBBAD....   the grey to its right is its shadow on the ground, which the
#   28  ......BBBBADD...   renderer casts here
#   29  .......BBBDDDD..
#   30  .........DDDDD..
#   31  ..........DDD...
#
# On the GBA the head's tile is walkable (people pass behind the lamp, under its head) and the
# post's tile is blocked: the lamp stands on the post's tile, and from World3D's camera its head
# rises over the tile behind, as on the GBA.
#
# Here: the sprite's parts in its rows' proportions. The post is turned on the lathe: a plinth
# with a foot ring and a bead round its top, a post, a ring and a ball where the post ends,
# and the neck. The head is six-sided (`hexed`, the profile swept round a hexagon), a lantern
# rather than the sprite's round globe: a tray flaring out of the neck (the sprite's cup),
# frosted panes widening up to the cap, and the cap (a band round the panes' top, the brim's
# underside, a rounded lip, a domed roof); then a round collar, a ball and a point on top. A
# flat side faces the camera, so it sees a pane between two narrower ones, and the roof's six
# faces from above. Every corner is rounded (`fillet`, and the hexagon's corners by CORNER),
# so the edges catch a narrow highlight. The iron is one colour, a lighter navy than the
# sprite's B so that, lit and shaded, it comes out between the sprite's B and A; it is a little
# glossy, so the sun and the sky catch its curves as the sprite's grey highlights. The panes
# are opaque and glossy in the sprite's F, a little bluer, and flat: each takes its own shade
# of the light, from the sprite's white F on the lit side to its light blue E.
#
# Size: 2.12 tall, about 1.4 times the player (1.5), as the sprite (30 px) is to the player's
# (about 21 px). A sprite column is PX across, so the post is its 3 px and the base its 5;
# World3D's camera (52 degrees down) shows a height at about 0.6 of its size, so the lamp
# keeps about the sprite's shape on screen. A hexagon's size here is from corner to corner, its
# width from the camera: the lantern is a little fuller than the sprite's 7 px and the brim a
# little narrower than its 11 (0.52 across): from the camera the cap's top would otherwise
# hide most of the lantern, which is what tells the lamp apart. The ball is narrower than the
# sprite's 7 px (which take in its glints), so the post stays slender.
#
# Units are tiles. Origin: the middle of the post's tile, at ground level; the post is round,
# the head six-sided with a corner to the east and west.
import math
import os
import sys

import bmesh

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)

PX = 0.05           # one sprite column, across
SEGMENTS = 16       # round the base, the post and the finial
CORNER = 0.012      # how far the head's six corners are rounded (the style guide's small trim)
FILLET_STEP = 0.011  # about how long each arc segment of a rounded corner is (1-3 of them)

# -- heights (the sprite's rows, bottom up) ---------------------------------------------------
Z_POST = 0.39       # the base, rows 24-29 (the sprite draws its top and foot in 3/4 view)
Z_KNOT = 1.02       # the post, rows 15-23, up to the knot: a ring and a ball, rows 12-14
BALL_Z = 1.125      # the ball's middle (row 13)
Z_NECK = 1.21       # the neck over the ball, then the tray (row 11)
Z_GLOBE = 1.255     # the lantern's foot, in the tray (rows 7-10)
Z_CAP = 1.665       # the band round the panes' top (row 7), then the brim (rows 4-6)
Z_DOME = 1.845      # the top of the brim, where the dome starts (rows 1-3)
TOP = 2.12          # the finial's point (row 0)

# -- radii (half the sprite's columns) ---------------------------------------------------------
R_POST = 1.5 * PX               # 3 px
R_BASE = 2.5 * PX               # 5 px
R_BALL = 2.4 * PX               # with its band
R_GLOBE = 3.7 * PX              # 7 px: the panes' top, corner to corner
R_FOOT = 2.3 * PX               # the panes' foot (row 10, 5 px with the tray's rim)
R_BRIM = 5.2 * PX               # 11 px

IRON = kit.material("lamp_iron", "#4e5878", rough=0.32)       # the sprite's navy, lit
GLASS = kit.material("lamp_glass", "#dde6f2", rough=0.2)      # its white, a little bluer


# -- profiles ---------------------------------------------------------------------------------
def fillet(corners):
    """A profile polyline from (r, z, radius) corners: each corner with a radius is rounded
    by an arc tangent to its two edges (smaller where the edges are short). The first and
    last corners are kept as they are."""
    pts = [(corners[0][0], corners[0][1])]
    for i in range(1, len(corners) - 1):
        (ax, az, _), (px, pz, rad), (bx, bz, _) = corners[i - 1], corners[i], corners[i + 1]
        ux, uz, vx, vz = ax - px, az - pz, bx - px, bz - pz
        lu, lv = math.hypot(ux, uz), math.hypot(vx, vz)
        ux, uz, vx, vz = ux / lu, uz / lu, vx / lv, vz / lv
        half = math.acos(max(-1.0, min(1.0, ux * vx + uz * vz))) / 2
        if rad <= 0 or half < 1e-3 or half > math.pi / 2 - 1e-3:
            pts.append((px, pz))
            continue
        d = min(rad / math.tan(half), lu * 0.49, lv * 0.49)     # the tangent points' distance
        rad = d * math.tan(half)
        steps = max(1, min(3, round(rad * (math.pi - 2 * half) / FILLET_STEP)))
        bxs, bzs = ux + vx, uz + vz                             # along the bisector to the centre
        lb, reach = math.hypot(bxs, bzs), rad / math.sin(half)
        cx, cz = px + bxs / lb * reach, pz + bzs / lb * reach
        a1 = math.atan2(pz + uz * d - cz, px + ux * d - cx)
        a2 = math.atan2(pz + vz * d - cz, px + vx * d - cx)
        da = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi      # the short way round
        for k in range(steps + 1):
            a = a1 + da * k / steps
            pts.append((cx + rad * math.cos(a), cz + rad * math.sin(a)))
    pts.append((corners[-1][0], corners[-1][1]))
    return pts


def arc(cz, r, a0, a1, steps):
    """Points on a circle of radius r round (0, cz) from angle a0 to a1 (radians, a1 included)."""
    return [(r * math.cos(a0 + (a1 - a0) * k / steps), cz + r * math.sin(a0 + (a1 - a0) * k / steps))
            for k in range(steps + 1)]


def check(name, profile):
    for (r0, z0), (r1, z1) in zip(profile, profile[1:]):
        assert z1 >= z0 - 1e-6 or r1 <= r0, (name, (r0, z0), (r1, z1))   # no folds back down


def turned(name, profile, mat, segments, smooth_angle=50):
    """The profile turned round the Z axis, smooth-shaded except at its sharp corners."""
    check(name, profile)
    ob = kit.lathe(name, profile, mat=mat, segments=segments)
    kit.smooth(ob, angle=smooth_angle)
    return ob


def hexed(name, profile, mat, smooth_angle=50):
    """The profile swept round a hexagon instead of a circle: r is the distance to a corner
    (a corner on the X axis, so a flat side faces the camera, at -Y), and the corners are
    rounded off by CORNER in two steps (less where the hexagon is small). The flat sides are
    shaded flat; the rounded corners and the profile's curves smooth, its sharp corners sharp."""
    check(name, profile)
    cos30 = math.cos(math.pi / 6)
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        if r < 1e-6:
            rings.append([bm.verts.new((0.0, 0.0, z))])
            continue
        c = min(CORNER, 0.25 * r)
        reach = (r * cos30 - c) / cos30           # to the centre of each corner's arc
        ring = []
        for i in range(6):
            phi = math.radians(60 * i)
            for t in (-30, 0, 30):                # from one side's normal round to the next
                a = phi + math.radians(t)
                ring.append(bm.verts.new((reach * math.cos(phi) + c * math.cos(a),
                                          reach * math.sin(phi) + c * math.sin(a), z)))
        rings.append(ring)
    bm.verts.index_update()
    flat = set()                                  # the edges where a side meets a corner
    for lo, hi in zip(rings, rings[1:]):
        n = max(len(lo), len(hi))
        for j in range(n):
            if len(lo) == 1:
                bm.faces.new((lo[0], hi[j], hi[(j + 1) % n]))
            elif len(hi) == 1:
                bm.faces.new((lo[j], lo[(j + 1) % n], hi[0]))
            else:
                bm.faces.new((lo[j], lo[(j + 1) % n], hi[(j + 1) % n], hi[j]))
                if j % 3 != 1:
                    flat.add(frozenset((lo[j].index, hi[j].index)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = kit.from_bmesh(name, bm, mat)            # keeps the vertices in their order
    kit.smooth(ob, angle=smooth_angle)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for e in bm.edges:
        if frozenset(v.index for v in e.verts) in flat:
            e.smooth = False
    bm.to_mesh(ob.data)
    bm.free()
    return ob


parts = []

# -- the iron post, one profile from the ground up: the base, the post, the knot and the neck --
FOOT = R_BASE + 0.022
BALL_R = R_BALL - 0.013
r_in, r_neck = R_POST - 0.010, 0.052            # where the ball meets the post and the neck
a_in, a_neck = -math.acos(r_in / BALL_R), math.acos(r_neck / BALL_R)
z_in = BALL_Z + BALL_R * math.sin(a_in)
body = fillet([
    (0.0, 0.0, 0),
    (FOOT, 0.0, 0.010),                          # the foot ring, rounded over
    (FOOT + 0.004, 0.036, 0.012),
    (R_BASE + 0.006, 0.052, 0.006),
    (R_BASE, 0.066, 0.004),                      # the plinth, tapering a little
    (R_BASE - 0.008, 0.252, 0.004),
    (R_BASE + 0.008, 0.262, 0.006),              # a bead round its top
    (R_BASE + 0.008, 0.292, 0.010),
    (R_BASE - 0.010, 0.305, 0.008),
    (R_POST + 0.016, 0.338, 0.030),              # the shoulder into the post (the base's lit top)
    (R_POST, Z_POST, 0.030),
    (R_POST - 0.006, z_in - 0.036, 0.004),       # the post, a little slimmer at the top
    (R_POST + 0.008, z_in - 0.030, 0.004),       # a ring under the ball
    (R_POST + 0.008, z_in - 0.010, 0.006),
    (r_in, z_in, 0),
])
# the ball, with a band round it where it is widest (the sprite's glints)
lower, upper = arc(BALL_Z, BALL_R, a_in, -0.2, 4), arc(BALL_Z, BALL_R, 0.2, a_neck, 4)
band = fillet([(*lower[-1], 0), (R_BALL, BALL_Z - 0.016, 0.006), (R_BALL, BALL_Z + 0.016, 0.006),
               (*upper[0], 0)])
body += lower[1:] + band[1:-1] + upper
body += fillet([
    (*upper[-1], 0),
    (r_neck - 0.004, Z_NECK + 0.012, 0.010),     # the neck, on up into the tray
    (r_neck - 0.004, Z_NECK + 0.040, 0),
    (0.0, Z_NECK + 0.040, 0),
])[1:]
parts.append(turned("body", body, IRON, SEGMENTS))

# -- the lantern, six-sided: a tray flaring out of the neck, then the panes, widening up to the
#    cap ----------------------------------------------------------------------------------------
TRAY_TOP = Z_GLOBE + 0.026
R_TRAY = R_FOOT + 0.020
tray = fillet([
    (0.0, Z_NECK + 0.014, 0),
    (r_neck + 0.006, Z_NECK + 0.014, 0.004),     # out of the neck (the sprite's cup, row 11)
    (R_TRAY, TRAY_TOP - 0.018, 0.010),           # flaring out under the panes
    (R_TRAY, TRAY_TOP, 0.005),                   # a rim round their foot (row 10's dark ends)
    (0.0, TRAY_TOP, 0),
])
parts.append(hexed("tray", tray, IRON))
panes = [(0.0, TRAY_TOP - 0.012), (R_FOOT, TRAY_TOP - 0.012),        # the foot, in the tray
         (R_GLOBE, Z_CAP - 0.006),                                     # the top, in the band
         (R_GLOBE - 0.004, Z_CAP + 0.012), (0.0, Z_CAP + 0.012)]
parts.append(hexed("panes", panes, GLASS))

# -- the cap, six-sided: a band the panes tuck into, its underside out to the brim, a rounded
#    lip and a domed roof; then, round, a collar, a ball and a point ------------------------------
R_BAND = R_GLOBE + 0.012
ROOF_TOP = 1.962
cap = fillet([
    (0.0, Z_CAP - 0.006, 0),
    (R_BAND, Z_CAP - 0.006, 0.006),              # the band round the panes' top (row 7)
    (R_BAND, Z_CAP + 0.024, 0.008),
    (R_BRIM - 0.006, Z_CAP + 0.052, 0.010),      # the brim's underside (row 6)
    (R_BRIM, Z_CAP + 0.066, 0.015),              # its lip (rows 4-5), rounded
    (R_BRIM, Z_DOME - 0.068, 0.022),
    (R_BRIM - 0.022, Z_DOME - 0.034, 0.013),
    (R_BRIM - 0.062, Z_DOME + 0.018, 0.066),     # the roof (rows 1-3), round-shouldered
    (0.080, ROOF_TOP - 0.014, 0.030),
    (0.060, ROOF_TOP, 0),
    (0.0, ROOF_TOP, 0),
])
parts.append(hexed("cap", cap, IRON))
FIN_Z, FIN_R = 2.03, 0.034
fin = arc(FIN_Z, FIN_R, -1.2, 0.95, 4)
finial = fillet([
    (0.0, ROOF_TOP - 0.008, 0),
    (0.046, ROOF_TOP - 0.008, 0),                # in the roof's top
    (0.046, ROOF_TOP + 0.008, 0.006),
    (0.056, 1.982, 0.005),                       # a collar
    (*fin[0], 0),
]) + fin[1:] + [(0.010, FIN_Z + 0.040), (0.0, TOP)]   # a ball and a point
parts.append(turned("finial", finial, IRON, 12))

lamp = kit.join(parts, "lamppost")
kit.apply_transforms(lamp)          # the join keeps the first part's transform; bake it in
kit.export([lamp], "lamppost", out, blend)
