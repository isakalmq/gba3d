# Brendan's PC (LittlerootTown_BrendansHouse_2F): a retro off-white computer, a CRT
# monitor on a desktop case with a floppy drive, two buttons and an orange power light,
# as the GBA sprite draws it, built from code so it can be tweaked and rebuilt:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/pc.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/pc.glb (see README.md in this folder for the conventions).
# Origin: the middle of the base, at the bottom of the feet; it stands on the desk top
# (z = 0.75) over the desk's left half, back to the wall. Front faces -Y.
# Footprint 0.66 x 0.54, 0.74 tall; the screen is 4:3 (0.46 x 0.345).
# Textures: textures/pc_plastic.jpg (tileable plastic grain), textures/pc_screen.jpg
# (the switched-off CRT glass with its glare, after the sprite).
import os
import sys

import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

kit.reset()

# -- materials (colours from the sprite: #d6d6b5/#ffffff plastic, #bdbda5 front, #848494
# screen, #52526b trim, #e79421 power light) ----------------------------------------------
plastic = kit.material("pc_plastic", tex="pc_plastic.jpg", tint="#f4f2e6", bump=0.6, rough=0.42)
shade = kit.material("pc_plastic_front", tex="pc_plastic.jpg", tint="#d4d2bc", bump=0.6, rough=0.45)
trim = kit.material("pc_trim", base="#56566e", rough=0.5)
slot = kit.material("pc_slot", base="#23232c", rough=0.8)
rubber = kit.material("pc_rubber", base="#3a3a42", rough=0.9)
led = kit.material("pc_led", base="#e79421", rough=0.3, emission="#ff9426", emission_strength=4.0)


def levels(name, lo, hi):
    """A copy of a texture with its levels stretched (lo -> black, hi -> white), written to a
    temp file: the screen's glare as an emission map, so it reads as on the sprite."""
    src = kit.load_image(name)
    w, h = src.size
    px = np.array(src.pixels[:], dtype=np.float32).reshape(h, w, 4)
    px[..., :3] = np.clip((px[..., :3] - lo) / (hi - lo), 0, 1) ** 1.2
    img = bpy.data.images.new(name + "_glow", w, h)
    img.pixels = px.ravel()
    img.filepath_raw = os.path.join(kit._TMP, "pc_screen_glow.jpg")
    img.file_format = "JPEG"
    img.save(quality=90)
    return img.filepath_raw


screen = kit.material("pc_screen", tex="pc_screen.jpg", tint="#ffffff", rough=0.15,
                      emission_tex=levels("pc_screen.jpg", 0.47, 0.72), emission_strength=0.8)

parts = []


def part(ob, mat_uv=True):
    if mat_uv:
        kit.uv_box(ob, scale=0.5)
    parts.append(ob)
    return ob


def recalc(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


def rr_loop(w, h, r, y, zc, seg=6):
    """A rounded rectangle w x h (corner r) in the XZ plane at depth y, centred on z = zc."""
    return [(u, y, zc + v) for u, v in kit.rounded_rect(w, h, r, seg)]


def loft_ring(name, loops, mat):
    """A closed tube through the loops in order (the last joins the first): a bezel."""
    n = len(loops[0])
    verts = [p for lp in loops for p in lp]
    faces = []
    for i in range(len(loops)):
        j = (i + 1) % len(loops)
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((i * n + k, i * n + k2, j * n + k2, j * n + k))
    ob = kit.from_pydata(name, verts, faces, mat)
    recalc(ob)
    kit.smooth(ob, angle=50)
    return ob


def tapered(name, front, back, mat, bevel=0.0):
    """A hexahedron between two axis-aligned rectangles (x0, x1, z0, z1, y)."""
    verts = []
    for (x0, x1, z0, z1, y) in (front, back):
        verts += [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)]
    faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    ob = kit.from_pydata(name, verts, faces, mat)
    recalc(ob)
    if bevel:
        kit.add_bevel(ob, bevel, 4, angle=20)
    return ob


# -- the case --------------------------------------------------------------------------------
CW, CD = 0.66, 0.52
FOOT = 0.014
CZ0, CZ1 = FOOT - 0.002, 0.26
YF = -CD / 2                                      # case front
part(kit.box("case", (CW, CD, CZ1 - CZ0), (0, 0, (CZ0 + CZ1) / 2), plastic, bevel=0.02, segments=4))
for x in (-0.26, 0.26):
    for y in (-0.19, 0.19):
        part(kit.cylinder("foot", 0.026, FOOT, (x, y, FOOT / 2), rubber, segments=20), False)

# the front panel, a shade darker, standing a little proud
panel = part(kit.box("front_panel", (0.605, 0.014, 0.20), (0, YF - 0.003, 0.138), shade, bevel=0.006))
PF = YF - 0.010                                   # the panel's front face
# floppy drive: a light bezel strip with a dark slot and an eject button
part(kit.box("drive", (0.50, 0.012, 0.054), (0.0, PF - 0.004, 0.200), plastic, bevel=0.005))
part(kit.box("slot", (0.24, 0.010, 0.011), (-0.01, PF - 0.0058, 0.208), slot, bevel=0.002, segments=2), False)
part(kit.box("eject", (0.034, 0.010, 0.012), (0.18, PF - 0.0075, 0.193), trim, bevel=0.003, segments=2), False)
part(kit.box("drive_light", (0.016, 0.006, 0.006), (0.18, PF - 0.0085, 0.212), slot, bevel=0.001, segments=1), False)
# two square buttons on the left, the orange power light on the right
for x in (-0.235, -0.18):
    part(kit.box("button", (0.036, 0.014, 0.036), (x, PF - 0.003, 0.09), trim, bevel=0.006, segments=3), False)
part(kit.cylinder("led_rim", 0.016, 0.008, (0.235, PF - 0.001, 0.09), trim, segments=24, axis="Y"), False)
part(kit.cylinder("led", 0.010, 0.010, (0.235, PF - 0.004, 0.09), led, segments=20, axis="Y"), False)
# a few vent slots low on the panel, between the buttons and the light
for i in range(5):
    part(kit.box("vent", (0.012, 0.006, 0.05), (-0.09 + i * 0.045, PF - 0.0012, 0.09), slot,
                 bevel=0.003, segments=2), False)

# -- the monitor -----------------------------------------------------------------------------
# a low swivel base on the case
base = kit.lathe("swivel", [(0, CZ1 - 0.004), (0.13, CZ1 - 0.004), (0.146, CZ1 + 0.002),
                            (0.15, CZ1 + 0.009), (0.143, CZ1 + 0.016), (0.125, CZ1 + 0.02),
                            (0, CZ1 + 0.02)], mat=plastic, segments=48)
base.scale = (1, 0.72, 1)
base.location = (0, -0.02, 0)
kit.apply_transforms(base)
kit.smooth(base, angle=60)
part(base)

MZ0 = CZ1 + 0.018                                 # bottom of the monitor
MW, MH = 0.57, 0.461
MZC = MZ0 + MH / 2
MYF = -0.23                                       # front of the bezel
# the housing behind the bezel, a hair smaller so the part line shows
part(kit.box("housing", (MW - 0.012, 0.17, MH - 0.012), (0, MYF + 0.05 + 0.085, MZC), plastic,
             bevel=0.035, segments=5))
# the bezel: outer edge rounded over, the screen set into a sloped recess. A 4:3 screen,
# 0.46 x 0.345, with a thin top bezel and a slightly deeper bottom one
SW, SH = 0.46, 0.345
SZC = MZ0 + 0.068 + SH / 2                         # screen centre (bottom bezel 0.068)
R = 0.055


def outer(inset, y):
    return rr_loop(MW - 2 * inset, MH - 2 * inset, max(R - inset, 0.01), y, MZC)


def inner(grow, y):
    return rr_loop(SW + 2 * grow, SH + 2 * grow, 0.025 + grow, y, SZC)


bezel = loft_ring("bezel", [
    inner(0.000, MYF + 0.040),                    # bottom of the recess, round the glass
    inner(0.012, MYF + 0.008),                    # the sloped recess wall
    inner(0.020, MYF + 0.0015),                   # a small round-over into the front face
    inner(0.026, MYF + 0.000),
    outer(0.014, MYF + 0.000),                    # the front face out to the rounded edge
    outer(0.004, MYF + 0.004),
    outer(0.000, MYF + 0.013),
    outer(0.000, MYF + 0.058),                    # the side, back into the housing
    inner(0.000, MYF + 0.058),                    # (back face, hidden in the housing)
], plastic)
part(bezel)

# the CRT glass: bulges out of the recess, a little larger than the opening
GW, GH = SW + 0.03, SH + 0.03
nx, nz = 28, 18
verts, faces = [], []
for j in range(nz + 1):
    for i in range(nx + 1):
        u, v = i / nx * 2 - 1, j / nz * 2 - 1
        y = MYF + 0.043 - 0.024 * (1 - u * u * 0.85) * (1 - v * v * 0.85)
        verts.append((u * GW / 2, y, SZC + v * GH / 2))
for j in range(nz):
    for i in range(nx):
        a = j * (nx + 1) + i
        faces.append((a, a + 1, a + nx + 2, a + nx + 1))   # faces -Y
glass = kit.from_pydata("glass", verts, faces, screen)
kit.smooth(glass, angle=180)
kit.uv_fit(glass, axis="-Y")
# the screen texture is square: use its full width and the top part of its height, so the
# glare stays square and in the top-right corner
crop = (GW / GH) ** -1
for d in glass.data.uv_layers.active.data:
    d.uv = (d.uv.x, 1 - crop + d.uv.y * crop)
part(glass, False)

# the tube's tapered back
part(tapered("crt_back", (-0.25, 0.25, MZC - 0.20, MZC + 0.20, MYF + 0.20),
             (-0.165, 0.165, MZC - 0.135, MZC + 0.125, MYF + 0.48), plastic, bevel=0.04))
# vent grille across the top of the housing (the grey line on the sprite's top)
for i in range(7):
    part(kit.box("top_vent", (0.014, 0.075, 0.006), (-0.12 + i * 0.04, MYF + 0.135, MZ0 + MH - 0.0025),
                 slot, bevel=0.003, segments=2), False)
# badge and power button on the bottom bezel
part(kit.box("badge", (0.07, 0.006, 0.016), (-0.17, MYF - 0.0015, MZ0 + 0.034), trim, bevel=0.003,
             segments=2), False)
part(kit.cylinder("power", 0.012, 0.008, (0.19, MYF - 0.002, MZ0 + 0.034), shade, segments=24, axis="Y",
                  bevel=0.003, bevel_segments=2), False)
part(kit.cylinder("power_led", 0.004, 0.006, (0.162, MYF - 0.0015, MZ0 + 0.034), led, segments=12, axis="Y"),
     False)

pc = kit.join(parts, "pc")
kit.export([pc], "pc")
