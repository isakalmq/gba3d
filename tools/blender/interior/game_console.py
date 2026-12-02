# The game console in Brendan's room (the purple cube left of the TV, with its pad on the
# floor in front) as a model for the 3D layer, built entirely from code:
#
#   blender -b --factory-startup -P tools/blender/interior/game_console.py
#
# writes godot/assets/interior/game_console.glb (then run `make godot` to import it).
# Options after `--`: an output directory, and `--blend FILE` to also save the scene.
# tools/blender/interior/preview.py renders it for review. Tested with Blender 4.5 LTS.
#
# A generic design after the sprite, no logos: a light-purple cube with soft edges and a
# dark round disc lid on top, a cream front strip with two card slots and a power button,
# two controller ports below it, vents on the sides, and a pad with two grips lying on the
# floor to its front right, its cable running back to a port.
#
# Units are map tiles (1 Blender unit = 1 tile); the front faces -Y. The origin is the
# middle of the footprint (console and pad together) at floor level; the console's back
# is the +Y side, which goes against the wall. Textures (tools/blender/interior/textures):
# console_plastic.jpg (a fine satin grain, tinted per part) and console_lid.jpg.
import math
import os
import sys

from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit  # noqa: E402

kit.reset()
OUT, BLEND = kit.cli()

# -- materials: colours from the sprite ---------------------------------------------------
PLASTIC = "console_plastic.jpg"
grain = kit.derived_normal(PLASTIC, strength=1.2)     # shared by every plastic part


def plastic(name, colour, rough=0.38):
    return kit.material(name, tex=PLASTIC, tint=colour, normal=grain.filepath_raw, rough=rough)


M = {
    "body":   plastic("console_body", "#9c8cef", 0.36),      # the sprite's light purple
    "band":   plastic("console_band", "#6a64c8", 0.4),       # the darker purple of its front
    "plate":  plastic("console_plate", "#dcdac0", 0.42),     # cream front strip
    "port":   plastic("console_port", "#b5b5a5", 0.45),      # grey port surround
    "lid":    kit.material("console_lid", tex="console_lid.jpg", rough=0.3, bump=0.6),
    "dark":   kit.material("console_dark", base="#2c2c3e", rough=0.55),   # slots, port holes
    "rubber": kit.material("console_rubber", base="#3a3a48", rough=0.85),
    "cable":  kit.material("console_cable", base="#4a4a62", rough=0.5),
    "pad":    plastic("pad_body", "#9c8cef", 0.34),
    "stick":  plastic("pad_stick", "#52526b", 0.5),
    "white":  plastic("pad_white", "#f4f4ee", 0.3),
    "green":  plastic("pad_green", "#8fe05a", 0.3),
    "yellow": plastic("pad_yellow", "#e7d64a", 0.3),
    "blue":   plastic("pad_blue", "#a8cff8", 0.3),
    "led":    kit.material("console_led", base="#7dff6b", rough=0.3, emission="#7dff6b", emission_strength=2.0),
}
parts = []


def add(ob, uv=0.35):
    """Keep a part; parts with the plastic grain get box-projected UVs."""
    if uv:
        kit.uv_box(ob, scale=uv)
    parts.append(ob)
    return ob


# -- the console ----------------------------------------------------------------------------
W, D, H = 0.46, 0.46, 0.40          # a little bigger than real, to read from the game camera
FEET = 0.016
cx, cy = -0.06, 0.12                # its centre, before the whole piece is centred
z0, z1 = FEET, FEET + H
front = cy - D / 2

add(kit.box("body", (W, D, H), (cx, cy, (z0 + z1) / 2), M["body"], bevel=0.045, segments=5))

# feet
for sx in (-1, 1):
    for sy in (-1, 1):
        add(kit.cylinder("foot", 0.028, FEET + 0.004, (cx + sx * 0.15, cy + sy * 0.15, (FEET + 0.004) / 2),
                         M["rubber"], segments=20, bevel=0.004), uv=0)

# disc lid on top: a dark disc in a thin dark groove ring, the push button in the middle
LID_R = 0.152
add(kit.cylinder("lid_groove", LID_R + 0.008, 0.006, (cx, cy + 0.01, z1 + 0.001), M["dark"], segments=64), uv=0)
lid = kit.cylinder("lid", LID_R, 0.012, (cx, cy + 0.01, z1 + 0.004), M["lid"], segments=64, bevel=0.004)
kit.uv_fit(lid, axis="+Z")
parts.append(lid)
add(kit.cylinder("lid_button", 0.03, 0.008, (cx, cy + 0.01, z1 + 0.012), M["band"], segments=32, bevel=0.003))

# front: a darker purple fascia (the sprite's front colour) framed by the light bevel, a
# cream strip with two card slots and the power button, two controller ports below
fy = front - 0.006                  # the fascia's face, proud of the body's front
FW, FH = W - 0.08, H - 0.085
add(kit.box("fascia", (FW, 0.03, FH), (cx, fy + 0.015, z0 + 0.04 + FH / 2), M["band"], bevel=0.01))
PZ = z0 + 0.268                     # height of the cream strip
add(kit.box("plate", (FW - 0.04, 0.012, 0.075), (cx, fy - 0.002, PZ), M["plate"], bevel=0.008))
for sx in (-1, 1):                  # two card slots
    add(kit.box("slot", (0.1, 0.006, 0.014), (cx - 0.035 + sx * 0.07, fy - 0.008, PZ + 0.006), M["dark"],
                bevel=0.003), uv=0)
add(kit.cylinder("power", 0.017, 0.012, (cx + 0.135, fy - 0.009, PZ + 0.004), M["white"], segments=24,
                 axis="Y", bevel=0.003))
add(kit.cylinder("led", 0.0055, 0.006, (cx + 0.135, fy - 0.007, PZ - 0.026), M["led"], segments=12, axis="Y"), uv=0)
PORTS = []
for i in range(2):                  # controller ports: grey ring, dark hole
    px = cx - 0.11 + i * 0.08
    pz = z0 + 0.115
    add(kit.cylinder("port", 0.029, 0.01, (px, fy - 0.003, pz), M["port"], segments=32, axis="Y", bevel=0.003))
    add(kit.cylinder("port_hole", 0.017, 0.006, (px, fy - 0.007, pz), M["dark"], segments=24, axis="Y"), uv=0)
    PORTS.append(Vector((px, fy - 0.01, pz)))

# vents on both sides
for sx in (-1, 1):
    for k in range(5):
        add(kit.box("vent", (0.006, 0.24, 0.012), (cx + sx * (W / 2 + 0.001), cy + 0.02, z0 + 0.13 + k * 0.035),
                    M["dark"], bevel=0.002), uv=0)


# -- the pad: built around its own middle, then scaled, turned and laid in front -------------
def pad_outline(n=96):
    """The pad seen from above: a body blended with two grips (a smooth union of a rounded
    box and two discs), found along rays from the middle; +y is the cable end."""
    def sdf(x, y):
        bx, by, r = 0.085, 0.032, 0.03
        qx, qy = abs(x) - bx + r, abs(y - 0.012) - by + r
        box = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r
        grips = min(math.hypot(x - sx * 0.072, y + 0.034) - 0.042 for sx in (-1, 1))
        k = 0.03
        h = max(k - abs(box - grips), 0) / k
        return min(box, grips) - h * h * k / 4
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        dx, dy = math.cos(a), math.sin(a)
        lo, hi = 0.0, 0.3
        for _ in range(40):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if sdf(dx * mid, dy * mid) < 0 else (lo, mid)
        pts.append((dx * lo, dy * lo))
    return pts


PS = 1.25                                        # bigger than life, as the sprite draws it
PX, PY, PA = cx + 0.13, front - 0.15, math.radians(-10)
PT = 0.036                                       # thickness (before scaling)
PAD = Matrix.Translation((PX, PY, 0)) @ Matrix.Rotation(PA, 4, "Z") @ Matrix.Scale(PS, 4)
pad_parts = []


def pad_part(ob, x=0.0, y=0.0):
    ob.location = (x, y, ob.location.z)
    pad_parts.append(ob)
    return ob


def pad_at(x, y, z):
    return PAD @ Vector((x, y, z))


pad_part(kit.extrude("pad", pad_outline(), PT, plane="XY", mat=M["pad"], bevel=0.012, segments=4))
top = PT
# left: a d-pad, with the analogue stick above it
pad_part(kit.box("dpad_h", (0.042, 0.014, 0.008), (0, 0, top + 0.003), M["stick"], bevel=0.003), -0.07, -0.03)
pad_part(kit.box("dpad_v", (0.014, 0.042, 0.008), (0, 0, top + 0.003), M["stick"], bevel=0.003), -0.07, -0.03)
pad_part(kit.cylinder("stick_well", 0.026, 0.006, (0, 0, top + 0.001), M["stick"], segments=32), -0.045, 0.022)
pad_part(kit.cylinder("stick", 0.009, 0.02, (0, 0, top + 0.01), M["stick"], segments=16), -0.045, 0.022)
pad_part(kit.cylinder("stick_cap", 0.02, 0.009, (0, 0, top + 0.022), M["white"], segments=32, bevel=0.004),
         -0.045, 0.022)
# right: a big green button with small yellow, blue and white ones round it
pad_part(kit.cylinder("btn_a", 0.017, 0.012, (0, 0, top + 0.004), M["green"], segments=32, bevel=0.004),
         0.072, -0.012)
for name, mat, x, y in (("btn_b", "yellow", 0.04, -0.04), ("btn_x", "blue", 0.105, 0.012),
                        ("btn_y", "white", 0.066, 0.03)):
    pad_part(kit.cylinder(name, 0.0095, 0.01, (0, 0, top + 0.003), M[mat], segments=24, bevel=0.003), x, y)
pad_part(kit.cylinder("start", 0.007, 0.006, (0, 0, top + 0.002), M["stick"], segments=16), 0.0, 0.0)
for sx in (-1, 1):                               # shoulder buttons on the cable edge
    pad_part(kit.box("shoulder", (0.05, 0.014, 0.02), (0, 0, top * 0.6), M["band"], bevel=0.006), sx * 0.062, 0.046)
pad_part(kit.box("pad_plug", (0.026, 0.02, 0.014), (0, 0, top * 0.5), M["band"], bevel=0.004), 0.0, 0.052)
for ob in pad_parts:
    ob.matrix_basis = PAD @ ob.matrix_basis
    add(ob, uv=0 if ob.name.startswith(("start", "pad_plug")) else 0.3)


# -- the cable: from the pad's top edge, a loose bend on the floor, up into the left port ------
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


R = 0.0075
port = PORTS[0]
ctrl = [pad_at(0.0, 0.06, top * 0.5), pad_at(0.0, 0.085, R / PS), pad_at(-0.06, 0.1, R / PS),
        Vector((port.x + 0.07, front - 0.075, R)), Vector((port.x + 0.01, front - 0.06, R)),
        Vector((port.x, front - 0.04, port.z * 0.45)), port + Vector((0, -0.015, 0)), port]
path = [Vector((p.x, p.y, max(p.z, R))) for p in catmull(ctrl, 8)]     # no dipping into the floor
add(kit.tube("cable", [tuple(p) for p in path], R, M["cable"], segments=12), uv=0)
add(kit.cylinder("plug", 0.016, 0.03, port + Vector((0, -0.012, 0)), M["cable"], segments=20, axis="Y",
                 bevel=0.004), uv=0)

# -- join, centre the footprint on the origin, export -------------------------------------
ob = kit.join(parts, "game_console")
kit.apply_transforms(ob)
xs = [v.co.x for v in ob.data.vertices]
ys = [v.co.y for v in ob.data.vertices]
shift = Vector((-(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2, 0))
for v in ob.data.vertices:
    v.co += shift
kit.export([ob], "game_console", OUT, BLEND)
