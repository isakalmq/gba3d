# The game console in Brendan's room (the purple cube left of the TV, with its pad on the
# floor in front) as a model for the 3D layer, built entirely from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/game_console.py
#
# writes godot/assets/interior/game_console.glb (then run `make godot` to import it).
# Options after `--`: an output directory, and `--blend FILE` to also save the scene.
# tools/blender/interior/preview.py renders it for review. Tested with Blender 4.5 LTS.
#
# The sprite's purple cube with a dark disc on top is the GameCube of its day, so this
# follows a photo of the indigo console, without any branding or text:
#   - an indigo cube with softly rounded edges on a slightly inset base band and four
#     black feet;
#   - on top, the disc lid outlined by a seam that curves round the three buttons, with a
#     plain black disc window; the white open button at the back left, power and reset in
#     rings at the front corners;
#   - the black carry handle at the back, its bar standing just above the top;
#   - on the front, a light grey panel centred on the face with an indigo margin all
#     round, its face curved (it bulges, most from top to bottom) and its edges rounded:
#     four countersunk controller ports with 1-4 dots over them, and below them the small
#     memory-card slots: a black card in slot A, the closed flap of slot B;
#   - on each side, a grid of 8 x 9 small square vents towards the back, with a curved
#     lip under it;
#   - the pad on the floor in front (stick, d-pad, start, big green A, red B, curved grey
#     X/Y, yellow C-stick, shoulders), its cable plugged into port 1.
#
# Units are map tiles (1 Blender unit = 1 tile, about a metre); the front faces -Y. The
# console is 0.46 wide (three times life, so it reads from the game camera, as the sprite
# draws it) and the pad 1.8x life. The origin is the middle of the footprint (console and
# pad together) at floor level; the back (+Y, the handle) goes against the wall.
# Texture (tools/blender/interior/textures): console_plastic.jpg, a fine satin grain used
# as a normal map on the plastics (the colours are plain material colours).
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

kit.reset()
OUT, BLEND = kit.cli()

# -- materials -------------------------------------------------------------------------------
PLASTIC = "console_plastic.jpg"
grain = kit.derived_normal(PLASTIC, strength=1.0)  # shared by every plastic part


def plastic(name, colour, rough=0.36):
    return kit.material(name, tex=PLASTIC, tint=colour, normal=grain.filepath_raw, rough=rough)


# game_console: Brendan's indigo console; game_console_orange: May's, the sprite's orange
# (#ffc64a lit, #c67b52 shaded), as the console came in orange too
NAME, C = kit.variant(
    {
        "game_console": dict(body="#6a5ec8", base="#5f54bb", seam="#2b2560", vent="#1c1838"),
        "game_console_orange": dict(body="#f4a93a", base="#e0952e", seam="#7a4216", vent="#3a2210"),
    }
)
M = {
    "body": plastic("console_indigo", C["body"], 0.34),  # the photo's indigo, a touch lighter
    "base": plastic("console_base", C["base"], 0.4),
    "seam": kit.material("console_seam", base=C["seam"], rough=0.6),
    "vent": kit.material("console_vent", base=C["vent"], rough=0.8),  # inside the vents
    "panel": plastic("console_panel", "#dddce6", 0.3),  # the light grey front panel
    "grey": plastic("console_grey", "#c6c6ce", 0.35),  # stick, d-pad, X/Y, shoulders
    "white": plastic("console_white", "#e8e8ec", 0.3),  # the open button, start
    "disc": kit.material("console_disc", base="#1a1a1f", rough=0.38),  # the lid's black window
    "black": kit.material("console_black", base="#1d1d23", rough=0.5),  # handle, feet, card
    "hole": kit.material("console_hole", base="#24242a", rough=0.7),  # port insides
    "cable": kit.material("console_cable", base="#1f1f26", rough=0.45),
    "green": plastic("pad_green", "#1f9e52", 0.25),
    "red": plastic("pad_red", "#d9262e", 0.25),
    "yellow": plastic("pad_yellow", "#f5c518", 0.3),
    "z": plastic("pad_z", "#7f74e0", 0.25),
}
parts = []


def add(ob, uv=0.3):
    """Keep a part; parts with the plastic grain get box-projected UVs."""
    if uv:
        kit.uv_box(ob, scale=uv)
    parts.append(ob)
    return ob


def ribbon(name, outline, width, mat, place):
    """A flat strip `width` wide along a closed 2D outline (a seam line), outward of it.
    place(u, v) -> Vector puts a 2D point in 3D."""
    n = len(outline)
    pts = [Vector(p) for p in outline]
    verts = []
    for i in range(n):
        a, b = pts[i - 1], pts[(i + 1) % n]
        t = (b - a).normalized()
        nrm = Vector((t.y, -t.x))  # outward for a counter-clockwise outline
        verts += [place(*pts[i]), place(*(pts[i] + nrm * width))]
    faces = [(2 * i, 2 * i + 1, 2 * ((i + 1) % n) + 1, 2 * ((i + 1) % n)) for i in range(n)]
    return kit.from_pydata(name, verts, faces, mat)


# -- the console's body -------------------------------------------------------------------------
W, D = 0.46, 0.48
FOOT = 0.012  # feet under the base
TOP = 0.35  # height of the top (wider than tall, as the photo)
SEAM = 0.045  # top of the base band
EDGE = 0.018  # the body's rounded edges
front, back = -D / 2, D / 2

# the upper shell; its rounded lower edges overhang the base band, which makes the seam
body = kit.box("body", (W, D, TOP - SEAM + 0.01), (0, 0, (TOP + SEAM - 0.01) / 2), M["body"], bevel=EDGE, segments=4)
add(body)
add(
    kit.box(
        "base",
        (W - 0.01, D - 0.01, SEAM - FOOT + 0.006),
        (0, 0, FOOT + (SEAM - FOOT + 0.006) / 2),
        M["base"],
        bevel=0.006,
        segments=2,
    )
)
for sx in (-1, 1):
    for y in (front + 0.035, back - 0.035):
        add(
            kit.box(
                "foot",
                (0.05, 0.045, FOOT + 0.003),
                (sx * (W / 2 - 0.045), y, (FOOT + 0.003) / 2),
                M["black"],
                bevel=0.003,
                segments=1,
            ),
            uv=0,
        )

# -- top: the lid seam round the three buttons, the disc window ---------------------------------
OPEN = Vector((-(W / 2 - 0.082), back - 0.078))
POWER = Vector((-(W / 2 - 0.058), front + 0.062))
RESET = Vector((W / 2 - 0.058, front + 0.062))


def lid_outline(step=0.008):
    """The lid seen from above: a rounded rectangle with round notches for the buttons."""
    x0, x1, y0, y1, r = -(W / 2 - 0.03), W / 2 - 0.03, front + 0.072, back - 0.03, 0.03
    base = kit.rounded_rect(x1 - x0, y1 - y0, r, 6)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    pts = []
    for i in range(len(base)):  # resample evenly so the notches are smooth
        a, b = Vector(base[i]), Vector(base[(i + 1) % len(base)])
        k = max(1, int((b - a).length / step))
        pts += [a.lerp(b, j / k) + Vector((cx, cy)) for j in range(k)]
    out = []
    for p in pts:
        for c, rr in ((OPEN, 0.046), (POWER, 0.033), (RESET, 0.033)):
            if (p - c).length < rr:
                p = c + (p - c).normalized() * rr if (p - c).length > 1e-6 else p
        out.append(p)
    # drop points that collapsed together
    clean = [out[0]]
    for p in out[1:]:
        if (p - clean[-1]).length > step * 0.3:
            clean.append(p)
    return [(p.x, p.y) for p in clean]


add(ribbon("lid_seam", lid_outline(), 0.0028, M["seam"], lambda u, v: Vector((u, v, TOP + 0.0006))), uv=0)
LID_C = Vector((0.005, (front + 0.072 + back - 0.03) / 2 + 0.005))
add(kit.cylinder("window", 0.12, 0.0024, (LID_C.x, LID_C.y, TOP + 0.0006), M["disc"], segments=56), uv=0)
# the open button: a white dome in a dark ring
add(kit.cylinder("open_ring", 0.036, 0.002, (OPEN.x, OPEN.y, TOP + 0.0005), M["seam"], segments=32), uv=0)
add(
    kit.cylinder(
        "open_button",
        0.031,
        0.009,
        (OPEN.x, OPEN.y, TOP + 0.003),
        M["white"],
        segments=24,
        bevel=0.004,
        bevel_segments=2,
    )
)
# power and reset: low indigo buttons in dark rings
for c in (POWER, RESET):
    add(kit.cylinder("corner_ring", 0.0235, 0.002, (c.x, c.y, TOP + 0.0005), M["seam"], segments=24), uv=0)
    add(
        kit.cylinder(
            "corner_button",
            0.02,
            0.005,
            (c.x, c.y, TOP + 0.0015),
            M["body"],
            segments=16,
            bevel=0.002,
            bevel_segments=2,
        )
    )


# -- back: the carry handle, hinged low on the back and leaning back a little, so its bar
#    shows as a black band just above the top's back edge ---------------------------------------
HINGE = Vector((0, back + 0.014, 0.1))


def handle_outline():
    """The handle seen from behind: a U from hinges on the back up over the top."""
    ow, iw = W / 2 - 0.02, W / 2 - 0.068  # outer and inner half widths
    zb, zt, band = HINGE.z, TOP + 0.022, 0.045  # hinge height, top of the bar, its width
    ro, ri = 0.06, 0.022
    pts = [(-ow, zb)]
    pts += [
        (-ow + ro - ro * math.cos(a), zt - ro + ro * math.sin(a)) for a in (math.radians(t) for t in range(0, 91, 15))
    ]
    pts += [
        (ow - ro + ro * math.sin(a), zt - ro + ro * math.cos(a)) for a in (math.radians(t) for t in range(0, 91, 15))
    ]
    pts += [(ow, zb), (iw, zb)]
    pts += [
        (iw - ri + ri * math.cos(a), zt - band - ri + ri * math.sin(a))
        for a in (math.radians(t) for t in range(0, 91, 15))
    ]
    pts += [
        (-iw + ri - ri * math.sin(a), zt - band - ri + ri * math.cos(a))
        for a in (math.radians(t) for t in range(0, 91, 15))
    ]
    pts += [(-iw, zb)]
    return pts


handle = kit.extrude(
    "handle", handle_outline(), 0.024, plane="XZ", loc=(0, back + 0.014, 0), mat=M["black"], bevel=0.008, segments=2
)
kit.apply_transforms(handle)
tilt = Matrix.Translation(HINGE) @ Matrix.Rotation(math.radians(-12), 4, "X") @ Matrix.Translation(-HINGE)
handle.data.transform(tilt)
add(handle, uv=0)
for sx in (-1, 1):  # hinge blocks on the back
    add(
        kit.box(
            "hinge",
            (0.05, 0.024, 0.05),
            (sx * (W / 2 - 0.044), back + 0.008, HINGE.z),
            M["black"],
            bevel=0.008,
            segments=1,
        ),
        uv=0,
    )

# -- front: the curved panel, centred on the face above the base -------------------------------
PW, PH = 0.38, 0.19  # the panel: 83% of the width, 60% of the face's height
PZ = (SEAM + TOP) / 2  # centred between the base seam and the top
PR = 0.016  # corner radius
PROUD, BULGE_V, BULGE_H = 0.007, 0.013, 0.004  # how far its edge and middle stand out


def surf_y(x, z):
    """Y of the panel's face at (x, z): it bulges, most from top to bottom."""
    u = max(-1.0, min(1.0, x / (PW / 2)))
    v = max(-1.0, min(1.0, (z - PZ) / (PH / 2)))
    return front - PROUD - BULGE_H * (1 - u * u) - BULGE_V * (1 - v * v)


def pillow():
    outline = kit.rounded_rect(PW, PH, PR, 6)
    bm = bmesh.new()
    fr = [bm.verts.new((x, front - 0.001, PZ + z)) for x, z in outline]
    bk = [bm.verts.new((x, front + 0.012, PZ + z)) for x, z in outline]
    n = len(outline)
    bm.faces.new(fr)
    bm.faces.new(bk)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((fr[i], fr[j], bk[j], bk[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # cut the faces into a grid so the face can bulge
    for k in range(1, 10):
        g = bm.verts[:] + bm.edges[:] + bm.faces[:]
        bmesh.ops.bisect_plane(bm, geom=g, plane_co=(-PW / 2 + k * PW / 10, 0, 0), plane_no=(1, 0, 0))
    for k in range(1, 6):
        g = bm.verts[:] + bm.edges[:] + bm.faces[:]
        bmesh.ops.bisect_plane(bm, geom=g, plane_co=(0, 0, PZ - PH / 2 + k * PH / 6), plane_no=(0, 0, 1))
    for v in bm.verts:
        if v.co.y < front:
            v.co.y = surf_y(v.co.x, v.co.z)
    ob = kit.from_bmesh("panel", bm, M["panel"])
    kit.add_bevel(ob, 0.0045, 2, angle=30)
    return ob


panel = pillow()
PORT_DX, PORT_Z = 0.088, PZ + PH / 2 - 0.32 * PH
R_HOLE, R_LIP = 0.019, 0.031
PORTS = [Vector(((i - 1.5) * PORT_DX, surf_y((i - 1.5) * PORT_DX, PORT_Z), PORT_Z)) for i in range(4)]


def port_cutter(p):
    """A countersunk hole: the rounded lip keeps the panel's colour, the hole is dark. Its
    axis is Y and its profile heights run towards the front, from deep in the body."""
    deep = (front + 0.03) - p.y
    prof = [
        (0, -deep),
        (R_HOLE, -deep),
        (R_HOLE, -0.0065),
        (R_HOLE + 0.003, -0.0032),
        (R_LIP - 0.003, -0.0006),
        (R_LIP, 0.0),
        (R_LIP + 0.006, 0.03),
        (0, 0.03),
    ]
    ob = kit.lathe("port_cut", prof, loc=tuple(p), mat=M["panel"], segments=24, axis="Y")
    kit.set_material(ob, M["hole"], kit.faces_where(ob, lambda c, n: -c.y < -0.006))
    return ob


ports_cut = kit.join([port_cutter(p) for p in PORTS], "port_cutter")
ports_cut.hide_render = True
for target in (panel, body):
    md = target.modifiers.new("ports", "BOOLEAN")
    md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", ports_cut
    md.material_mode = "TRANSFER"
add(panel)

# 1-4 dots over the ports
for i, p in enumerate(PORTS):
    for k in range(i + 1):
        x, z = p.x + (k - i / 2) * 0.0085, PZ + PH / 2 - 0.09 * PH
        add(kit.cylinder("dot", 0.0024, 0.002, (x, surf_y(x, z) + 0.0004, z), M["seam"], segments=6, axis="Y"), uv=0)


def on_panel(name, w, h, r, x, z, mat, lift=0.0004, segs=4):
    """A flat rounded rectangle laid on the panel's curved face."""
    outline = kit.rounded_rect(w, h, r, segs)
    verts = [Vector((x + u, surf_y(x + u, z + v) - lift, z + v)) for u, v in outline]
    return kit.from_pydata(name, verts, [list(range(len(outline)))], mat)


# the memory-card slots, under ports 1-2 (A, with a card in it) and 3-4 (B, its flap shut)
SLOT_Z = PZ + PH / 2 - 0.76 * PH
CARD_W, CARD_T, CARD_OUT = 0.108, 0.018, 0.055
SLOT_A, SLOT_B = -PORT_DX, PORT_DX
add(on_panel("slot_a", CARD_W + 0.004, CARD_T + 0.004, 0.003, SLOT_A, SLOT_Z, M["seam"]), uv=0)
sy = surf_y(SLOT_A, SLOT_Z)
add(
    kit.box(
        "card",
        (CARD_W, CARD_OUT + 0.01, CARD_T),
        (SLOT_A, sy - CARD_OUT / 2 + 0.005, SLOT_Z),
        M["black"],
        bevel=0.002,
        segments=2,
    ),
    uv=0,
)
add(
    kit.box(
        "card_grip",
        (CARD_W - 0.006, 0.008, CARD_T + 0.003),
        (SLOT_A, sy - CARD_OUT + 0.006, SLOT_Z),
        M["black"],
        bevel=0.002,
        segments=2,
    ),
    uv=0,
)
# slot B's flap: a fine seam round it and a little lip to pull it by
FLAP_W, FLAP_H = 0.116, 0.026
flap = [(u, v) for u, v in kit.rounded_rect(FLAP_W, FLAP_H, 0.004, 3)]
add(
    ribbon(
        "flap_seam",
        flap,
        0.0018,
        M["seam"],
        lambda u, v: Vector((SLOT_B + u, surf_y(SLOT_B + u, SLOT_Z + v) - 0.0004, SLOT_Z + v)),
    ),
    uv=0,
)
add(on_panel("flap_lip", 0.05, 0.0028, 0.0012, SLOT_B, SLOT_Z + FLAP_H / 2 - 0.006, M["seam"]), uv=0)

# -- sides: a grid of small square vents in each side, a curved lip under it -------------------
NY, NZ, PITCH, RIB, POCKET = 8, 9, 0.021, 0.0042, 0.01
VY = 0.035  # towards the back of the side
VZ = 0.19
GW, GH = NY * PITCH, NZ * PITCH
pockets = [kit.box("vent_cut", (2 * POCKET, GW + RIB, GH + RIB), (sx * W / 2, VY, VZ), M["vent"]) for sx in (-1, 1)]
vent_cut = kit.join(pockets, "vent_cutter")
vent_cut.hide_render = True
md = body.modifiers.new("vents", "BOOLEAN")
md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", vent_cut
md.material_mode = "TRANSFER"
for sx in (-1, 1):
    add(kit.box("vent_back", (0.002, GW, GH), (sx * (W / 2 - POCKET + 0.001), VY, VZ), M["vent"]), uv=0)
    xr = sx * (W / 2 - POCKET / 2 - 0.0003)  # ribs from the pocket's floor to the side's face
    ribs = []
    for i in range(NY + 1):
        ribs.append(kit.box("rib_v", (POCKET - 0.0006, RIB, GH + RIB), (xr, VY - GW / 2 + i * PITCH, VZ), M["body"]))
    for j in range(NZ + 1):
        ribs.append(kit.box("rib_h", (POCKET - 0.0006, GW + RIB, RIB), (xr, VY, VZ - GH / 2 + j * PITCH), M["body"]))
    add(kit.join(ribs, "ribs"))
    # the lip: a shallow crescent under the grid, standing a little out of the side
    top_z, dip = VZ - GH / 2 - 0.006, 0.016
    lip = [(u, top_z) for u in (GW / 2 + 0.004, -(GW / 2 + 0.004))]
    lip += [
        (-(GW / 2 + 0.004) * math.cos(math.radians(t)), top_z - dip * math.sin(math.radians(t)))
        for t in range(15, 166, 15)
    ]
    ob = kit.extrude("vent_lip", [(u, v) for u, v in lip], 0.008, plane="XZ", mat=M["body"], bevel=0.002, segments=1)
    kit.apply_transforms(ob)
    ob.data.transform(Matrix.Rotation(math.pi / 2, 4, "Z"))
    ob.location = (sx * (W / 2 - 0.001), VY, 0)
    add(ob)


# the base band on the sides is taller than at the front: a seam along each side, and the
# outlines of two small covers under it
SIDE_SEAM = 0.078
for sx in (-1, 1):
    xs = sx * (W / 2 + 0.0004)
    add(kit.box("side_seam", (0.001, D - 2 * EDGE, 0.0028), (xs, 0, SIDE_SEAM), M["seam"]), uv=0)
    for cy_, cw in ((front + 0.12, 0.075), (back - 0.13, 0.06)):
        cover = kit.rounded_rect(cw, 0.042, 0.004, 2)
        ob = ribbon("cover_seam", cover, 0.0018, M["seam"], lambda u, v: Vector((0, u, v)))
        if sx < 0:  # mirrored for the left side, which also turns it to face -X
            ob.data.transform(Matrix.Scale(-1, 4, (0, 1, 0)))
        ob.location = (xs, cy_, FOOT + 0.034)
        add(ob, uv=0)


# -- the pad: a smooth body from metaballs, buttons placed on its surface ------------------------
def pad_body():
    """The pad's shell at life size around its own middle (+y = the cable end, the grips
    point to -y): a wide bar with round lobes under the stick and the buttons, the d-pad
    and C-stick pods hanging from its middle with only a shallow notch between them, and
    two long grips. About 150 x 110 x 36 mm."""
    mb = bpy.data.metaballs.new("pad")
    mb.resolution = mb.render_resolution = 0.0038
    mb.threshold = 0.6

    def el(kind, co, r, size=(1, 1, 1), ang=0.0):
        e = mb.elements.new(type=kind)
        e.co, e.radius = co, r
        e.size_x, e.size_y, e.size_z = size
        e.rotation = Quaternion((0, 0, 1), ang)

    # a lone element's surface lies at about 0.58 of its radius (threshold 0.6, stiffness 2)
    el("ELLIPSOID", (0, 0.013, 0.015), 0.05, (1.5, 0.66, 0.5))  # the bar
    el("ELLIPSOID", (-0.046, 0.003, 0.016), 0.052, (1, 1, 0.55))  # stick lobe
    el("ELLIPSOID", (0.047, 0.007, 0.016), 0.055, (1, 1, 0.55))  # button lobe
    el("ELLIPSOID", (-0.022, -0.029, 0.013), 0.035, (1, 0.95, 0.6))  # d-pad pod
    el("ELLIPSOID", (0.027, -0.031, 0.013), 0.035, (1, 0.95, 0.6))  # C-stick pod
    el("ELLIPSOID", (0.002, -0.013, 0.013), 0.04, (1.0, 0.55, 0.5))  # bridge between the pods
    for sx in (-1, 1):
        a, b = Vector((sx * 0.056, -0.012)), Vector((sx * 0.068, -0.075))
        m, d = (a + b) / 2, b - a
        el("CAPSULE", (m.x, m.y, 0.016), 0.028, (d.length / 2, 1, 1), math.atan2(d.y, d.x))
    ob = bpy.data.objects.new("pad", mb)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(ob)
    bpy.data.metaballs.remove(mb)
    for v in me.vertices:  # it lies on the floor: flatten what's below it
        v.co.z = max(v.co.z, 0.0)
    shell = bpy.data.objects.new("pad", me)
    bpy.context.collection.objects.link(shell)
    me.materials.append(M["body"])
    dec = shell.modifiers.new("lighter", "DECIMATE")
    dec.ratio = 0.35
    kit.smooth(shell, angle=60)
    return shell


shell = pad_body()


def surface(x, y):
    """The shell's top at (x, y), in pad space."""
    ok, loc, _n, _i = shell.ray_cast(Vector((x, y, 0.2)), Vector((0, 0, -1)))
    return loc.z if ok else 0.03


def kidney(cx, cy, r0, r1, a0, a1, n=7):
    """Outline of a curved (kidney) button: a ring sector round (cx, cy) with round ends."""
    a0, a1 = math.radians(a0), math.radians(a1)
    rm, rc = (r0 + r1) / 2, (r1 - r0) / 2
    pts = [
        (cx + r1 * math.cos(a0 + (a1 - a0) * i / n), cy + r1 * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)
    ]
    ex, ey = cx + rm * math.cos(a1), cy + rm * math.sin(a1)
    pts += [(ex + rc * math.cos(a1 + math.pi * i / 6), ey + rc * math.sin(a1 + math.pi * i / 6)) for i in range(1, 6)]
    pts += [
        (cx + r0 * math.cos(a1 - (a1 - a0) * i / n), cy + r0 * math.sin(a1 - (a1 - a0) * i / n)) for i in range(n + 1)
    ]
    sx, sy = cx + rm * math.cos(a0), cy + rm * math.sin(a0)
    pts += [
        (sx + rc * math.cos(a0 + math.pi + math.pi * i / 6), sy + rc * math.sin(a0 + math.pi + math.pi * i / 6))
        for i in range(1, 6)
    ]
    return pts


pad = [shell]


def on_pad(ob, x, y, lift=0.0, r=0.0):
    """Stand a part on the shell at (x, y): its own z becomes a height above the surface
    (the highest point within r of (x, y), so a wide part doesn't sink into a slope)."""
    pts = [(x, y)] + (
        [(x + r * math.cos(k * math.pi / 4), y + r * math.sin(k * math.pi / 4)) for k in range(8)] if r else []
    )
    base = max(surface(*p) for p in pts)
    ob.location = (x, y, base + lift + ob.location.z)
    pad.append(ob)
    return ob


def octagon(name, r, h, mat, z=0.0):
    ob = kit.cylinder(name, r, h, (0, 0, z), mat, segments=8)
    ob.data.transform(Matrix.Rotation(math.pi / 8, 4, "Z"))
    return ob


def collar(name, xy, r, gate_r, h=0.016):
    """A round purple collar rising just over the shell, a dark octagonal gate in its top."""
    on_pad(
        kit.cylinder(name, r, h, (0, 0, 0.0025 - h / 2), M["body"], segments=20, bevel=0.003, bevel_segments=2),
        *xy,
        r=r,
    )
    on_pad(octagon(name + "_gate", gate_r, 0.002, M["seam"]), *xy, lift=0.0018, r=r)


# left: the grey stick in its gate, the d-pad on the pod below and right of it
STICK = (-0.046, 0.004)
collar("stick_collar", STICK, 0.022, 0.0172)
on_pad(kit.cylinder("stick_shaft", 0.0055, 0.014, (0, 0, 0.007), M["grey"], segments=12), *STICK, r=0.022)
on_pad(
    kit.cylinder("stick_cap", 0.0142, 0.0065, (0, 0, 0.0148), M["grey"], segments=20, bevel=0.0025, bevel_segments=2),
    *STICK,
    r=0.022,
)
on_pad(
    kit.lathe(
        "stick_ring",
        [(0.0075, 0.0178), (0.0105, 0.0178), (0.0105, 0.0196), (0.0075, 0.0196), (0.0075, 0.0178)],
        mat=M["grey"],
        segments=20,
    ),
    *STICK,
    r=0.022,
)
DPAD = (-0.022, -0.03)
for size in ((0.025, 0.0085, 0.009), (0.0085, 0.025, 0.0094)):  # not coplanar
    on_pad(kit.box("dpad", size, (0, 0, -0.001), M["grey"], bevel=0.0015, segments=2), *DPAD, r=0.0125)
# middle: start
on_pad(
    kit.cylinder("start", 0.0042, 0.004, (0, 0, 0.0008), M["white"], segments=12, bevel=0.0012, bevel_segments=2),
    0.0,
    0.008,
    r=0.004,
)
# right: big green A, small red B, grey X and Y curving round A, the yellow C-stick below
A = (0.047, 0.008)
on_pad(
    kit.cylinder("btn_a", 0.0118, 0.012, (0, 0, 0.0), M["green"], segments=22, bevel=0.003, bevel_segments=2),
    *A,
    r=0.0118,
)
on_pad(
    kit.cylinder("btn_b", 0.0066, 0.01, (0, 0, 0.0), M["red"], segments=16, bevel=0.0025, bevel_segments=2),
    0.028,
    -0.006,
    r=0.0066,
)
for name, a0, a1 in (("btn_x", -38, 22), ("btn_y", 72, 132)):
    ob = kit.extrude(
        name, kidney(0, 0, 0.0148, 0.0228, a0, a1), 0.007, plane="XY", mat=M["grey"], bevel=0.0018, segments=2
    )
    ob.location.z = -0.002
    on_pad(ob, *A, r=0.024)
CSTICK = (0.027, -0.031)
collar("c_collar", CSTICK, 0.0158, 0.0125)
on_pad(kit.cylinder("c_shaft", 0.004, 0.01, (0, 0, 0.005), M["grey"], segments=10), *CSTICK, r=0.0158)
on_pad(octagon("c_cap", 0.0105, 0.0065, M["yellow"], z=0.0115), *CSTICK, r=0.0158)
# shoulders on the cable edge: grey L and R, a purple Z in front of R
for sx in (-1, 1):
    sh = kit.box("shoulder", (0.038, 0.012, 0.012), (0, 0, 0), M["grey"], bevel=0.004, segments=2)
    sh.rotation_euler = (math.radians(-15), 0, math.radians(sx * -10))
    on_pad(sh, sx * 0.046, 0.03, lift=-0.005)
z_btn = kit.box("btn_z", (0.024, 0.007, 0.006), (0, 0, 0), M["z"], bevel=0.0022, segments=2)
z_btn.rotation_euler = (math.radians(-35), 0, math.radians(10))
on_pad(z_btn, 0.043, 0.024, lift=-0.002)
pad.append(kit.cylinder("pad_plug", 0.0055, 0.014, (0, 0.03, 0.013), M["body"], segments=12, axis="Y"))

PS = 1.8  # bigger than life, as the sprite draws it
PX, PY, PA = 0.07, front - 0.12, math.radians(-10)
PAD = Matrix.Translation((PX, PY, 0)) @ Matrix.Rotation(PA, 4, "Z") @ Matrix.Scale(PS, 4)
for ob in pad:
    bpy.context.view_layer.update()
    ob.matrix_basis = PAD @ ob.matrix_basis
    add(ob, uv=0 if ob.name.startswith(("pad_plug", "stick_collar_gate", "c_collar_gate")) else 0.25)


# -- the cable: out of port 1, down to the floor and round to the pad's top edge ----------------
def catmull(points, steps=10):
    pts = [points[0]] + points + [points[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for k in range(steps):
            t = k / steps
            out.append(
                0.5
                * (
                    (2 * p1)
                    + (-p0 + p2) * t
                    + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                    + (-p0 + 3 * p1 - 3 * p2 + p3) * t * t * t
                )
            )
    out.append(points[-1])
    return out


R = 0.0055
port = PORTS[0]
PLUG = 0.034  # how far the plug stands out of the port
add(
    kit.cylinder(
        "plug",
        0.0155,
        PLUG + 0.012,
        (port.x, port.y - PLUG / 2 + 0.006, port.z),
        M["body"],
        segments=20,
        axis="Y",
        bevel=0.004,
        bevel_segments=2,
    )
)
add(
    kit.cylinder(
        "plug_boot",
        0.0085,
        0.014,
        (port.x, port.y - PLUG - 0.006, port.z),
        M["cable"],
        segments=12,
        axis="Y",
        bevel=0.002,
        bevel_segments=1,
    ),
    uv=0,
)
start = Vector((port.x, port.y - PLUG - 0.012, port.z))
pad_end = PAD @ Vector((0.0, 0.037, 0.013))
tail = PAD @ Vector((0.0, 0.05, R / PS))
ctrl = [
    start,
    Vector((port.x - 0.004, start.y - 0.025, port.z * 0.5)),
    Vector((port.x + 0.01, front - 0.065, R)),
    Vector((port.x + 0.07, front - 0.05, R)),
    Vector((tail.x - 0.04, tail.y - 0.004, R)),
    tail,
    pad_end,
]
path = [Vector((p.x, p.y, max(p.z, R))) for p in catmull(ctrl, 7)]
add(kit.tube("cable", [tuple(p) for p in path], R, M["cable"], segments=8), uv=0)

# -- join, centre the footprint on the origin, export -------------------------------------------
ob = kit.join(parts, "game_console")
for cutter in (ports_cut, vent_cut):
    bpy.data.objects.remove(cutter)
kit.apply_transforms(ob)
xs = [v.co.x for v in ob.data.vertices]
ys = [v.co.y for v in ob.data.vertices]
shift = Vector((-(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2, 0))
for v in ob.data.vertices:
    v.co += shift
kit.export([ob], NAME, OUT, BLEND)
