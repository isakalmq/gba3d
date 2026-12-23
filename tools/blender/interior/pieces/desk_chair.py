# The orange desk chair in Brendan's room (pushed in at the desk on column 0, row 2), as a
# model for the 3D layer, built entirely from code. Variants: desk_chair_purple (May's
# room) and dining_chair (lime green: round the 1F tables and in Birch's lab), the same
# chair the GBA draws in other colours (--variant NAME):
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/desk_chair.py
#
# writes godot/assets/interior/desk_chair.glb (then run `make godot` to import it). Options
# after `--`: an output directory, and `--blend FILE` to also save the scene. Render it for
# review with tools/blender/interior/preview.py. Tested with Blender 4.5 LTS.
#
# The sprite is an upholstered chair: a thick marigold cushion (lit top #ffc64a, shaded
# sides #c67b52), a separate thin backrest of the same orange, and slate legs (#52526b).
# Here that becomes a modern chair: a soft, slightly domed seat cushion with burnt-orange
# piping on chunky slate legs, the rear ones running on up behind a gently curved
# backrest, and rubber pads. The fabric is a generated woven texture
# (textures/chair_fabric.jpg).
#
# Units are tiles (1 unit = 1 tile, the player is 1.5 tall). Origin: middle of the
# footprint, at floor level. The seat faces +Y (north, towards the desk) and the backrest
# is at -Y (towards the camera). Seat top 0.45, backrest top 0.87, footprint 0.47 x 0.51.
import math
import os
import sys

import bmesh
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

kit.reset()

# -- variants and materials ------------------------------------------------------------
# desk_chair: Brendan's marigold chair (the fabric texture's own colour); the others are the
# same chair in another colour (fabric: the sprite's lit top, piping: its shade)
NAME, V = kit.variant(
    {
        "desk_chair": dict(fabric=None, piping="#c9783f"),
        "desk_chair_purple": dict(fabric="#bda5e7", piping="#947bb5"),  # May's room
        "dining_chair": dict(fabric="#b5ff6b", piping="#8cc64a"),  # the 1F tables, the lab
        "dining_chair_red": dict(fabric="#e25e4a", piping="#b8443a"),  # the shared houses' tables
    }
)
if V["fabric"] is None:
    FABRIC = kit.material("chair_fabric", tex="chair_fabric.jpg", bump=1.2, rough=0.88)
else:
    _grey = kit.neutral_texture("chair_fabric.jpg")
    FABRIC = kit.material("chair_fabric", tex=_grey, tint=kit.matched_tint(_grey, V["fabric"]), bump=1.2, rough=0.88)
PIPING = kit.material("chair_piping", base=V["piping"], rough=0.7)
FRAME = kit.material("chair_frame", base="#52526b", rough=0.42, metal=0.25)
RUBBER = kit.material("chair_rubber", base="#2c2c36", rough=0.85)

FABRIC_REPEAT = 0.3  # the woven texture repeats every this many units


# -- a rounded box (kit has none): a cube whose edges and corners are quarter circles ----
def _axis_coords(h, r, band, mid):
    """Coordinates from -h to h along one axis: `band` steps through each rounded edge
    (evenly spaced in angle once projected) and `mid` steps across the flat part."""
    inner = h - r
    edge = [inner + r * math.tan(math.radians(45 * (k + 1) / band)) for k in range(band)]
    flat = [-inner + 2 * inner * k / mid for k in range(mid + 1)]
    return [-e for e in reversed(edge)] + flat + edge


def rounded_box(name, size, r, loc=(0, 0, 0), mat=None, band=3, mid=6, bulge=0.0):
    """A box of `size` with every edge rounded to radius r. bulge > 0 domes the top face
    by that much in the middle (a cushion)."""
    he = Vector(size) / 2
    coords = [_axis_coords(he[i], r, band, mid) for i in range(3)]
    bm = bmesh.new()
    for a in range(3):
        b, c = (a + 1) % 3, (a + 2) % 3
        for s in (-1, 1):
            grid = []
            for tb in coords[b]:
                row = []
                for tc in coords[c]:
                    p = [0.0, 0.0, 0.0]
                    p[a], p[b], p[c] = s * he[a], tb, tc
                    row.append(bm.verts.new(p))
                grid.append(row)
            for i in range(len(grid) - 1):
                for j in range(len(grid[0]) - 1):
                    q = [grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]]
                    bm.faces.new(q if s > 0 else q[::-1])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    lim = he - Vector((r, r, r))
    for v in bm.verts:
        p = v.co.copy()
        inner = Vector(max(-lim[i], min(lim[i], p[i])) for i in range(3))
        d = p - inner
        v.co = inner + d.normalized() * r if d.length > 1e-9 else p
        if bulge and v.co.z > 0:
            fx = max(0.0, 1 - (v.co.x / he.x) ** 2)
            fy = max(0.0, 1 - (v.co.y / he.y) ** 2)
            v.co.z += bulge * fx * fy * (v.co.z / he.z)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = kit.from_bmesh(name, bm, mat, loc)
    kit.smooth(ob, angle=180)
    return ob


def seam_loop(size, r, z, phi=45, out=0.003, segments=6):
    """The closed path round a rounded box's side at the height where its edge has turned
    phi degrees (piping sits there)."""
    hx, hy = size[0] / 2, size[1] / 2
    k = math.cos(math.radians(phi))
    w, d = 2 * (hx - r + k * r + out), 2 * (hy - r + k * r + out)
    pts = kit.rounded_rect(w, d, k * r + out, segments)
    return [(x, y, z) for x, y in pts]


def deform(ob, fn):
    for v in ob.data.vertices:
        v.co = fn(v.co.copy())


parts = []

# -- seat: a domed cushion with piping round its top and bottom seams, on a slate pan ----
SEAT = (0.5, 0.44, 0.11)
SEAT_R = 0.04
SEAT_Y = 0.0
SEAT_Z0 = 0.36  # underside of the cushion
cushion = rounded_box("cushion", SEAT, SEAT_R, (0, SEAT_Y, SEAT_Z0 + SEAT[2] / 2), FABRIC, band=4, mid=8, bulge=0.012)
kit.uv_box(cushion, FABRIC_REPEAT)
parts.append(cushion)
for z in (
    SEAT_Z0 + SEAT[2] - SEAT_R + SEAT_R * math.sin(math.radians(45)),
    SEAT_Z0 + SEAT_R - SEAT_R * math.sin(math.radians(45)),
):
    p = kit.tube("seat_piping", seam_loop(SEAT, SEAT_R, z), 0.008, PIPING, segments=8, closed=True)
    p.location.y = SEAT_Y
    parts.append(p)
parts.append(rounded_box("seat_pan", (0.46, 0.4, 0.03), 0.012, (0, SEAT_Y, SEAT_Z0 - 0.013), FRAME, band=2, mid=2))

# -- frame: chunky slate legs; the rear ones run on up as the backrest's uprights --------
LEG = 0.046  # legs are LEG x LEG, rounded
LEAN = math.radians(5)  # the rear legs, uprights and backrest lean back
FOOT_X, FRONT_Y, REAR_Y = 0.215, 0.185, -0.215
TOP_X = 0.2
UP_TOP = 0.85


def beam(name, p0, p1, w, d, r, mat):
    """A rounded w x d bar from p0 to p1."""
    p0, p1 = Vector(p0), Vector(p1)
    ax = p1 - p0
    ob = rounded_box(name, (w, d, ax.length), r, mat=mat, band=2, mid=2)
    q = Vector((0, 0, 1)).rotation_difference(ax.normalized())
    ob.data.transform(Matrix.Translation((p0 + p1) / 2) @ q.to_matrix().to_4x4())
    return ob


def upright_y(z):
    """Y of the rear legs' centre line at height z."""
    return REAR_Y - z * math.tan(LEAN)


for sx in (-1, 1):
    parts.append(
        beam(
            "front_leg",
            (sx * FOOT_X, FRONT_Y, 0.004),
            (sx * TOP_X, FRONT_Y - 0.012, SEAT_Z0 - 0.02),
            LEG,
            LEG,
            0.013,
            FRAME,
        )
    )
    parts.append(
        beam(
            "rear_leg", (sx * FOOT_X, REAR_Y, 0.004), (sx * TOP_X, upright_y(UP_TOP), UP_TOP), LEG, 0.034, 0.013, FRAME
        )
    )
    parts.append(
        beam(
            "stretcher",
            (sx * 0.208, REAR_Y - 0.01, 0.14),
            (sx * 0.208, FRONT_Y - 0.004, 0.14),
            0.026,
            0.026,
            0.009,
            FRAME,
        )
    )
    for y in (FRONT_Y, REAR_Y):
        parts.append(rounded_box("pad", (0.054, 0.054, 0.012), 0.005, (sx * FOOT_X, y, 0.006), RUBBER, band=2, mid=1))

# -- backrest: a thinner cushion on the uprights, curved to the sitter ----------------------
BACK = (0.46, 0.07, 0.29)
BACK_R = 0.03
BACK_Z = 0.725
BACK_C = Vector((0, upright_y(BACK_Z) + 0.034 / 2 + BACK[1] / 2, BACK_Z))
CURVE = 0.02  # how far the sides come forward (+Y)


def back_shape(co):
    co.y += CURVE * (co.x / (BACK[0] / 2)) ** 2
    co = Matrix.Rotation(-LEAN, 3, "X") @ co  # top leans back, towards -Y
    return co + BACK_C


back = rounded_box("backrest", BACK, BACK_R, mat=FABRIC, band=3, mid=8)
deform(back, back_shape)
kit.smooth(back, angle=180)
kit.uv_box(back, FABRIC_REPEAT)
parts.append(back)
# piping all the way round the backrest's edge, in the middle of its thickness
loop = kit.rounded_rect(BACK[0] + 0.006, BACK[2] + 0.006, BACK_R + 0.003, 6)
bp = kit.tube("back_piping", [(x, 0, z) for x, z in loop], 0.008, PIPING, segments=8, closed=True)
deform(bp, back_shape)
parts.append(bp)

chair = kit.join(parts, "desk_chair")
sunlit.export([chair], NAME, turns=True)
