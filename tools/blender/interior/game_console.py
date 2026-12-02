# The game console in Brendan's room (the purple cube left of the TV, with its pad on the
# floor in front) as a model for the 3D layer, built entirely from code:
#
#   blender -b --factory-startup -P tools/blender/interior/game_console.py
#
# writes godot/assets/interior/game_console.glb (then run `make godot` to import it).
# Options after `--`: an output directory, and `--blend FILE` to also save the scene.
# tools/blender/interior/preview.py renders it for review. Tested with Blender 4.5 LTS.
#
# The sprite's purple cube with a dark disc on top is the GameCube of its day, so this
# follows that console's shapes, without any branding: an indigo cube on an inset base,
# a disc lid with a plain black window, the round open button at the back left and
# power/reset at the front corners, a black carry handle folded against the back, a
# silver panel on the lower front with four deep controller ports and two memory-card
# flaps, a square-grid vent on each side; and its pad on the floor in front (two grips,
# grey stick in an octagonal gate, d-pad, big green A, red B, grey X/Y, yellow C-stick),
# its cable plugged into port 1.
#
# Units are map tiles (1 Blender unit = 1 tile, about a metre); the front faces -Y. The
# console is 0.46 wide, a little bigger than life so it reads from the game camera, and
# the pad 1.25x life. The origin is the middle of the footprint (console and pad
# together) at floor level; the back (+Y, the folded handle) goes against the wall.
# Texture (tools/blender/interior/textures): console_plastic.jpg, a fine satin grain used
# as a normal map on the plastics (the colours are plain material colours).
import math
import os
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit  # noqa: E402

kit.reset()
OUT, BLEND = kit.cli()

# -- materials -------------------------------------------------------------------------------
PLASTIC = "console_plastic.jpg"
grain = kit.derived_normal(PLASTIC, strength=1.0)     # shared by every plastic part


def plastic(name, colour, rough=0.36):
    return kit.material(name, tex=PLASTIC, tint=colour, normal=grain.filepath_raw, rough=rough)


M = {
    "body":   plastic("console_indigo", "#6a5ec8", 0.34),     # between the photo's indigo and the sprite's lilac
    "base":   plastic("console_base", "#4b4199", 0.45),
    "seam":   kit.material("console_seam", base="#2e2866", rough=0.6),
    "panel":  plastic("console_panel", "#dcdce2", 0.3),       # the silver front panel
    "grey":   plastic("console_grey", "#c8c8d0", 0.35),       # buttons, stick, d-pad
    "disc":   kit.material("console_disc", base="#17171c", rough=0.12),   # the lid's black window
    "black":  kit.material("console_black", base="#1d1d23", rough=0.5),   # handle, feet, card
    "hole":   kit.material("console_hole", base="#121216", rough=0.8),    # port insides
    "cable":  kit.material("console_cable", base="#1f1f26", rough=0.45),
    "green":  plastic("pad_green", "#24a35a", 0.25),
    "red":    plastic("pad_red", "#dc2c33", 0.25),
    "yellow": plastic("pad_yellow", "#f2c41c", 0.3),
    "z":      plastic("pad_z", "#8a7ee4", 0.25),
}
parts = []


def add(ob, uv=0.3):
    """Keep a part; parts with the plastic grain get box-projected UVs."""
    if uv:
        kit.uv_box(ob, scale=uv)
    parts.append(ob)
    return ob


def slab(name, w, d, h, r, loc, mat, bevel=0.0):
    """A rounded-rectangle slab seen from above (w x d, corner radius r), from loc.z up."""
    return kit.extrude(name, kit.rounded_rect(w, d, r, 8), h, plane="XY", loc=loc, mat=mat,
                       bevel=bevel, segments=2)


def plate(name, w, h, r, depth, loc, mat, bevel=0.0):
    """A rounded-rectangle plate seen from the front (w x h), depth along Y, centred on loc."""
    return kit.extrude(name, kit.rounded_rect(w, h, r, 8), depth, plane="XZ", loc=loc, mat=mat,
                       bevel=bevel, segments=2)


# -- the console ------------------------------------------------------------------------------
W, D, H = 0.46, 0.47, 0.35          # body; real proportions are a little lower, but the sprite is boxy
FOOT, BASE = 0.008, 0.022
z0 = FOOT + BASE                    # bottom of the body
z1 = z0 + H                         # its top
front, back = -D / 2, D / 2
EDGE = 0.026                        # the body's rounded edges

body = kit.box("body", (W, D, H), (0, 0, (z0 + z1) / 2), M["body"], bevel=EDGE, segments=5)
add(body)
add(slab("base", W - 0.03, D - 0.03, BASE + 0.004, 0.03, (0, 0, FOOT), M["base"], bevel=0.004))
for sx in (-1, 1):
    for sy in (-1, 1):
        add(kit.cylinder("foot", 0.022, FOOT + 0.002, (sx * 0.17, sy * 0.17, (FOOT + 0.002) / 2),
                         M["black"], segments=20), uv=0)

# top: the disc lid behind a front strip, outlined by a dark seam, with the black window
LID_W, LID_F, LID_B = W - 0.075, front + 0.085, back - 0.035
lid_cy, lid_d = (LID_F + LID_B) / 2, LID_B - LID_F
add(slab("lid_seam", LID_W + 0.009, lid_d + 0.009, 0.004, 0.032, (0, lid_cy, z1 - 0.001), M["seam"]), uv=0)
add(slab("lid", LID_W, lid_d, 0.0065, 0.028, (0, lid_cy, z1 - 0.001), M["body"], bevel=0.0025))
LID_TOP = z1 + 0.0055
add(kit.cylinder("window", 0.118, 0.004, (0, lid_cy + 0.01, LID_TOP + 0.0012), M["disc"], segments=72,
                 bevel=0.0015), uv=0)
# the big round open button at the back left, sitting in a seam ring
OB = Vector((-(W / 2 - 0.07), back - 0.075))
add(kit.cylinder("open_ring", 0.036, 0.003, (OB.x, OB.y, LID_TOP + 0.0005), M["seam"], segments=48), uv=0)
add(kit.cylinder("open_button", 0.032, 0.009, (OB.x, OB.y, LID_TOP + 0.004), M["grey"], segments=40,
                 bevel=0.004))
# power and reset: round buttons in seam rings at the front corners of the top
for sx in (-1, 1):
    p = (sx * (W / 2 - 0.062), front + 0.048)
    add(kit.cylinder("corner_ring", 0.022, 0.003, (p[0], p[1], z1 + 0.0005), M["seam"], segments=32), uv=0)
    add(kit.cylinder("corner_button", 0.018, 0.005, (p[0], p[1], z1 + 0.002), M["body"], segments=32,
                     bevel=0.002))

# back: the carry handle folded down flat against the back, its bar just over the top
def handle_outline():
    """The handle seen from behind: a U from hinges low on the sides up over the top."""
    ow, iw = W / 2 - 0.022, W / 2 - 0.062          # outer and inner half widths
    zb, zt, band = z0 + 0.13, z1 + 0.03, 0.04       # hinge height, top of the bar, its width
    ro, ri = 0.06, 0.022
    pts = [(-ow, zb)]
    pts += [(-ow + ro - ro * math.cos(a), zt - ro + ro * math.sin(a))
            for a in (math.radians(t) for t in range(0, 91, 10))]
    pts += [(ow - ro + ro * math.sin(a), zt - ro + ro * math.cos(a))
            for a in (math.radians(t) for t in range(0, 91, 10))]
    pts += [(ow, zb), (iw, zb)]
    pts += [(iw - ri + ri * math.cos(a), zt - band - ri + ri * math.sin(a))
            for a in (math.radians(t) for t in range(0, 91, 10))]
    pts += [(-iw + ri - ri * math.sin(a), zt - band - ri + ri * math.cos(a))
            for a in (math.radians(t) for t in range(0, 91, 10))]
    pts += [(-iw, zb)]
    return pts


add(kit.extrude("handle", handle_outline(), 0.018, plane="XZ", loc=(0, back + 0.011, 0), mat=M["black"],
                bevel=0.005), uv=0)
for sx in (-1, 1):                  # hinge blocks
    add(kit.box("hinge", (0.03, 0.016, 0.03), (sx * (W / 2 - 0.042), back + 0.006, z0 + 0.13),
                M["black"], bevel=0.005), uv=0)

# front: the silver panel over the lower 60%, four deep ports, two memory-card flaps
PANEL_T = 0.03                      # thick, half sunk into the body, so the ports can be deep
P_FACE = front - 0.011              # the panel's face
pz0, pz1 = z0 + 0.026, z0 + 0.6 * H
panel = plate("panel", W - 0.05, pz1 - pz0, 0.016, PANEL_T, (0, P_FACE + PANEL_T / 2, (pz0 + pz1) / 2),
              M["panel"], bevel=0.004)
PORT_R, PORT_Z, PORT_DX = 0.021, pz1 - 0.058, 0.09
PORTS = [Vector(((i - 1.5) * PORT_DX, P_FACE, PORT_Z)) for i in range(4)]
cutters = [kit.cylinder("port_cut", PORT_R, 0.044, (p.x, P_FACE, p.z), M["hole"], segments=40, axis="Y")
           for p in PORTS]
cutter = kit.join(cutters, "port_cutter")
cutter.hide_render = True
cut = panel.modifiers.new("ports", "BOOLEAN")
cut.operation, cut.solver, cut.object = "DIFFERENCE", "EXACT", cutter
cut.material_mode = "TRANSFER"      # the holes take the cutter's dark material
add(panel)
for i, p in enumerate(PORTS):
    # a slim raised rim round each port, and i + 1 dots above it
    add(kit.lathe("port_rim", [(PORT_R, -0.003), (PORT_R + 0.006, -0.003), (PORT_R + 0.006, 0.0015),
                               (PORT_R + 0.004, 0.003), (PORT_R, 0.003), (PORT_R, -0.003)],
                  loc=(p.x, P_FACE, p.z), mat=M["grey"], segments=32, axis="Y"), uv=0)
    # the hole goes through the panel to the body's face: dark at the bottom
    add(kit.cylinder("port_floor", PORT_R + 0.001, 0.002, (p.x, front - 0.001, p.z), M["hole"], segments=20,
                     axis="Y"), uv=0)
    for k in range(i + 1):
        add(kit.cylinder("dot", 0.0028, 0.002, (p.x + (k - i / 2) * 0.009, P_FACE - 0.0005, p.z + 0.036),
                         M["seam"], segments=8, axis="Y"), uv=0)
FLAP_Z = pz0 + 0.048
for k, sx in enumerate((-1, 1)):
    fx = sx * PORT_DX
    add(plate("flap_seam", 0.152, 0.058, 0.008, 0.003, (fx, P_FACE - 0.0005, FLAP_Z), M["seam"]), uv=0)
    add(plate("flap", 0.146, 0.052, 0.006, 0.003, (fx, P_FACE - 0.0015, FLAP_Z), M["panel"], bevel=0.001))
    add(kit.box("flap_slot", (0.05, 0.003, 0.004), (fx, P_FACE - 0.003, FLAP_Z + 0.017), M["seam"],
                bevel=0.0008), uv=0)
# a memory card in slot A, as in the photo
add(kit.box("card", (0.044, 0.02, 0.009), (-PORT_DX, P_FACE - 0.012, FLAP_Z + 0.017), M["black"], bevel=0.002),
    uv=0)

# sides: a square-grid vent sunk into each side, dark behind purple ribs flush with the side
GRID_Y, GRID_Z, GRID_W, GRID_H, NY, NZ = 0.015, z0 + 0.165, 0.27, 0.22, 9, 8
RIB, POCKET = 0.0075, 0.009
pockets = [kit.box("vent_cut", (2 * POCKET, GRID_W + RIB, GRID_H + RIB), (sx * W / 2, GRID_Y, GRID_Z),
                   M["body"]) for sx in (-1, 1)]
pocket = kit.join(pockets, "vent_cutter")
pocket.hide_render = True
cut = body.modifiers.new("vents", "BOOLEAN")
cut.operation, cut.solver, cut.object = "DIFFERENCE", "EXACT", pocket
for sx in (-1, 1):
    xs = sx * W / 2
    add(kit.box("vent_back", (0.002, GRID_W, GRID_H), (sx * (W / 2 - POCKET + 0.001), GRID_Y, GRID_Z), M["seam"]),
        uv=0)
    xr = sx * (W / 2 - POCKET / 2 - 0.0002)      # ribs from the pocket's floor to the side's face
    for i in range(NY + 1):
        y = GRID_Y - GRID_W / 2 + i * GRID_W / NY
        add(kit.box("rib_v", (POCKET - 0.0004, RIB, GRID_H + RIB), (xr, y, GRID_Z), M["body"]))
    for j in range(NZ + 1):
        z = GRID_Z - GRID_H / 2 + j * GRID_H / NZ
        add(kit.box("rib_h", (POCKET - 0.0004, GRID_W + RIB, RIB), (xr, GRID_Y, z), M["body"]))


# -- the pad: a smooth body from metaballs, buttons placed on its surface ------------------------
def pad_body():
    """The pad's shell at life size around its own middle (+y = the cable end, the grips
    point to -y): a flat, wide face with broad lobes under the stick and the buttons, a
    lower lip carrying the d-pad and C-stick, and two grips. About 156 x 115 x 38 mm."""
    mb = bpy.data.metaballs.new("pad")
    mb.resolution = mb.render_resolution = 0.005     # Blender's finest
    mb.threshold = 0.6

    def el(kind, co, r, size=(1, 1, 1), ang=0.0):
        e = mb.elements.new(type=kind)
        e.co, e.radius = co, r
        e.size_x, e.size_y, e.size_z = size
        e.rotation = Quaternion((0, 0, 1), ang)

    el("ELLIPSOID", (0, 0.004, 0.014), 0.06, (1.1, 0.6, 0.45))
    el("ELLIPSOID", (0, -0.018, 0.012), 0.055, (1.15, 0.55, 0.4))
    for sx in (-1, 1):
        el("ELLIPSOID", (sx * 0.042, 0.008, 0.014), 0.06, (1, 1, 0.6))
        a, b = Vector((sx * 0.048, -0.015)), Vector((sx * 0.055, -0.05))
        m, d = (a + b) / 2, b - a
        el("CAPSULE", (m.x, m.y, 0.013), 0.04, (d.length / 2, 1, 1), math.atan2(d.y, d.x))
    ob = bpy.data.objects.new("pad", mb)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(ob)
    bpy.data.metaballs.remove(mb)
    for v in me.vertices:            # it lies on the floor: flatten what's below it
        v.co.z = max(v.co.z, 0.0)
    shell = bpy.data.objects.new("pad", me)
    bpy.context.collection.objects.link(shell)
    me.materials.append(M["body"])
    dec = shell.modifiers.new("lighter", "DECIMATE")     # the grid is finer than the shape needs
    dec.ratio = 0.5
    kit.smooth(shell, angle=60)
    return shell


shell = pad_body()


def surface(x, y):
    """The shell's top at (x, y), in pad space."""
    ok, loc, _n, _i = shell.ray_cast(Vector((x, y, 0.2)), Vector((0, 0, -1)))
    return loc.z if ok else 0.03


def kidney(cx, cy, r0, r1, a0, a1, n=12):
    """Outline of a curved (kidney) button: a ring sector round (cx, cy) with round ends."""
    a0, a1 = math.radians(a0), math.radians(a1)
    rm, rc = (r0 + r1) / 2, (r1 - r0) / 2
    pts = [(cx + r1 * math.cos(a0 + (a1 - a0) * i / n), cy + r1 * math.sin(a0 + (a1 - a0) * i / n))
           for i in range(n + 1)]
    ex, ey = cx + rm * math.cos(a1), cy + rm * math.sin(a1)
    pts += [(ex + rc * math.cos(a1 + math.pi * i / 6), ey + rc * math.sin(a1 + math.pi * i / 6)) for i in range(1, 6)]
    pts += [(cx + r0 * math.cos(a1 - (a1 - a0) * i / n), cy + r0 * math.sin(a1 - (a1 - a0) * i / n))
            for i in range(n + 1)]
    sx, sy = cx + rm * math.cos(a0), cy + rm * math.sin(a0)
    pts += [(sx + rc * math.cos(a0 + math.pi + math.pi * i / 6), sy + rc * math.sin(a0 + math.pi + math.pi * i / 6))
            for i in range(1, 6)]
    return pts


pad = [shell]


def on_pad(ob, x, y, lift=0.0, r=0.0):
    """Stand a part on the shell at (x, y): its own z becomes a height above the surface
    (the highest point within r of (x, y), so a wide part doesn't sink into a slope)."""
    base = max([surface(x, y)] + [surface(x + r * math.cos(k * math.pi / 4), y + r * math.sin(k * math.pi / 4))
                                  for k in range(8)] if r else [surface(x, y)])
    ob.location = (x, y, base + lift + ob.location.z)
    pad.append(ob)
    return ob


def octagon(name, r, h, mat):
    ob = kit.cylinder(name, r, h, (0, 0, 0), mat, segments=8)
    ob.data.transform(Matrix.Rotation(math.pi / 8, 4, "Z"))
    return ob


# left: the analogue stick in its octagonal gate, the d-pad below and to the right
def collar(name, xy, r, gate_r, h=0.016):
    """A round purple collar rising just over the shell (tall, so a slope can't show its foot)
    with a dark octagonal gate let into its top; returns the shell height it stands on."""
    on_pad(kit.cylinder(name, r, h, (0, 0, 0.002 - h / 2), M["body"], segments=32, bevel=0.003), *xy, r=r)
    on_pad(octagon(name + "_gate", gate_r, 0.002, M["seam"]), *xy, lift=0.0015, r=r)


STICK = (-0.046, 0.007)
collar("stick_collar", STICK, 0.022, 0.0175)
on_pad(kit.cylinder("stick_shaft", 0.0055, 0.014, (0, 0, 0.007), M["grey"], segments=16), *STICK, r=0.022)
on_pad(kit.cylinder("stick_cap", 0.0145, 0.0065, (0, 0, 0.0145), M["grey"], segments=32, bevel=0.0025), *STICK,
       r=0.022)
on_pad(kit.lathe("stick_ring", [(0.0085, 0.0175), (0.011, 0.0175), (0.011, 0.0195), (0.0085, 0.0195), (0.0085, 0.0175)],
                 mat=M["grey"], segments=32), *STICK, r=0.022)
DPAD = (-0.025, -0.024)
for size in ((0.026, 0.0085, 0.011), (0.0085, 0.026, 0.011)):
    on_pad(kit.box("dpad", size, (0, 0, -0.0015), M["grey"], bevel=0.0015), *DPAD, r=0.013)
# middle: start
on_pad(kit.cylinder("start", 0.0042, 0.004, (0, 0, 0.0005), M["grey"], segments=16, bevel=0.001), 0.0, 0.003)
# right: big green A, small red B, grey X and Y curving round A, the yellow C-stick below
A = (0.047, 0.007)
on_pad(kit.cylinder("btn_a", 0.0115, 0.012, (0, 0, 0.0), M["green"], segments=32, bevel=0.003), *A, r=0.0115)
on_pad(kit.cylinder("btn_b", 0.0065, 0.01, (0, 0, 0.0), M["red"], segments=28, bevel=0.0025), 0.028, -0.006,
       r=0.0065)
for name, a0, a1 in (("btn_x", -38, 32), ("btn_y", 72, 138)):
    ob = kit.extrude(name, kidney(0, 0, 0.0165, 0.0245, a0, a1), 0.006, plane="XY", mat=M["grey"],
                     bevel=0.0018, segments=2)
    on_pad(ob, *A, lift=-0.001)
CSTICK = (0.025, -0.026)
collar("c_collar", CSTICK, 0.0155, 0.0125)
on_pad(kit.cylinder("c_shaft", 0.004, 0.01, (0, 0, 0.005), M["grey"], segments=12), *CSTICK, r=0.0155)
on_pad(octagon("c_cap", 0.0105, 0.006, M["yellow"]), *CSTICK, lift=0.0085, r=0.0155)
# shoulders on the cable edge: grey L and R, a purple Z behind R
for sx in (-1, 1):
    sh = kit.box("shoulder", (0.036, 0.012, 0.011), (0, 0, 0), M["grey"], bevel=0.004)
    sh.rotation_euler = (math.radians(-18), 0, math.radians(sx * -8))
    on_pad(sh, sx * 0.046, 0.029, lift=-0.004)
z_btn = kit.box("btn_z", (0.024, 0.007, 0.006), (0, 0, 0), M["z"], bevel=0.0022)
z_btn.rotation_euler = (math.radians(-35), 0, math.radians(8))
on_pad(z_btn, 0.044, 0.037, lift=-0.004)
pad.append(kit.cylinder("pad_plug", 0.0055, 0.014, (0, 0.03, 0.012), M["body"], segments=16, axis="Y"))

PS = 1.25                                        # bigger than life, as the sprite draws it
PX, PY, PA = 0.075, front - 0.165, math.radians(-12)
PAD = Matrix.Translation((PX, PY, 0)) @ Matrix.Rotation(PA, 4, "Z") @ Matrix.Scale(PS, 4)
for ob in pad:
    bpy.context.view_layer.update()
    ob.matrix_basis = PAD @ ob.matrix_basis
    add(ob, uv=0 if ob.name.startswith(("pad_plug", "stick_collar_gate", "c_collar_gate")) else 0.25)


# -- the cable: from the pad's top edge, a loose loop on the floor, up into port 1 --------------
def catmull(points, steps=10):
    pts = [points[0]] + points + [points[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for k in range(steps):
            t = k / steps
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t * t * t))
    out.append(points[-1])
    return out


R = 0.0055
port = PORTS[0]
plug_len = 0.032
add(kit.cylinder("plug", 0.0155, plug_len, port + Vector((0, -plug_len / 2 + 0.006, 0)), M["body"],
                 segments=24, axis="Y", bevel=0.004))
add(kit.cylinder("plug_boot", 0.008, 0.014, port + Vector((0, -plug_len - 0.001, 0)), M["cable"],
                 segments=16, axis="Y", bevel=0.002), uv=0)
pad_end = PAD @ Vector((0.0, 0.036, 0.011))
tail = PAD @ Vector((0.0, 0.07, R / PS))
start = port + Vector((0, -plug_len - 0.008, 0))
ctrl = [pad_end, tail, Vector((tail.x - 0.04, tail.y + 0.02, R)),
        Vector((port.x + 0.03, front - 0.10, R)), Vector((port.x - 0.01, front - 0.075, R)),
        Vector((port.x - 0.005, start.y - 0.02, port.z * 0.4)), start]
path = [Vector((p.x, p.y, max(p.z, R))) for p in catmull(ctrl, 10)]
add(kit.tube("cable", [tuple(p) for p in path], R, M["cable"], segments=12), uv=0)

# -- join, centre the footprint on the origin, export -------------------------------------------
ob = kit.join(parts, "game_console")
bpy.data.objects.remove(cutter)
bpy.data.objects.remove(pocket)
kit.apply_transforms(ob)
xs = [v.co.x for v in ob.data.vertices]
ys = [v.co.y for v in ob.data.vertices]
shift = Vector((-(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2, 0))
for v in ob.data.vertices:
    v.co += shift
kit.export([ob], "game_console", OUT, BLEND)
