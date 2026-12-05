# The TV in Brendan's room (and anywhere else the GBA draws this set): a 1990s CRT
# television on a low cabinet with two frosted pale-blue glass doors, built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/tv.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/tv.glb (--variant tv_tall: on a taller cabinet, 1.1 times the
# size, for the shared houses). tools/blender/interior/preview.py renders it for
# review (use --wall). Conventions are in tools/blender/interior/README.md.
#
# Read off the sprite (16 x 27 px): a dark slate body with a light grey top, a grey screen
# with a white glare in its top-left corner, three small buttons under the screen, a strip
# of grey cabinet top in front of the set, and a cabinet of two pale-blue glass doors
# (white glare on the left edge, deeper blue on the right) in a thin dark frame.
#
# A 4:3 set: the screen opening is 0.60 x 0.45, the body nearly square (0.80 x 0.74) with a
# deep tube housing behind, on a cabinet as wide as the set (as in the sprite).
# Footprint 0.88 x 0.68 (cabinet top, door pulls, tube), 1.30 tall. Origin: middle of the
# footprint at floor level; the front faces -Y, the back (+Y) goes against the wall.
#   cabinet  z 0 .. 0.51 (feet, dark carcass, glass doors, grey top slab)
#   TV       z 0.51 .. 1.30 (grey swivel plinth, slate body and rear tube housing,
#            light grey top cover with vent slots, raised bezel, bulging glass screen)
import math
import os
import sys

import bmesh

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

NAME, V = kit.variant({
    "tv": dict(cab_top=0.51, scale=1.0),
    # the shared houses' TV (LAYOUT_HOUSE2 column 2): the same set on a taller cabinet, a
    # little bigger, 1.62 tall like the display cabinet and chest of drawers beside it
    "tv_tall": dict(cab_top=0.68, scale=1.1),
})
kit.reset()
OUT, BLEND = kit.cli()

# -- materials: the sprite's palette -------------------------------------------------------
grain = kit.derived_normal("tv_plastic.jpg", strength=1.5).filepath_raw   # fine plastic grain
slate = kit.material("tv_body", "#63637b", rough=0.42, normal=grain)        # body (front 'd')
frame = kit.material("tv_frame", "#52526b", rough=0.45, normal=grain)       # outline colour
top_light = kit.material("tv_top", "#cecec6", rough=0.5, normal=grain)      # the light top band
grey = kit.material("tv_grey", "#949494", rough=0.4, normal=grain)          # cabinet top, plinth
vent = kit.material("tv_vent", "#2e2e3c", rough=0.7)
slot = kit.material("tv_slot", "#8a8a92", rough=0.6)   # vent slots in the light top
button = kit.material("tv_button", "#d6d6b5", rough=0.35)
led = kit.material("tv_led", "#ff5a4a", rough=0.3, emission="#ff3a2a", emission_strength=2.0)
chrome = kit.material("tv_chrome", "#d8dce6", rough=0.18, metal=1.0)
foot = kit.material("tv_foot", "#3a3a4a", rough=0.6)
# a faint glow from the glass keeps the screen as light as the sprite's grey
screen_m = kit.material("tv_screen", tex="tv_screen.jpg", rough=0.08, emission_tex="tv_screen.jpg",
                        emission_strength=0.2)
# frosted doors glow a little, as if lit through, to stay as bright as the sprite's pale blue
glass = kit.material("tv_glass", tex="tv_glass.jpg", rough=0.22, emission_tex="tv_glass.jpg",
                     emission_strength=0.15)


# -- local mesh helpers ----------------------------------------------------------------------
def recalc(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


def ring(name, outer, inner, depth, mat, y, z, seg=8):
    """A closed rounded-rectangle frame lying in the XZ plane: outer/inner = (w, h, r)."""
    o = kit.rounded_rect(*outer, seg)
    i = kit.rounded_rect(*inner, seg)
    n = len(o)
    verts = [(u, -depth / 2, v) for u, v in o] + [(u, -depth / 2, v) for u, v in i] + \
            [(u, depth / 2, v) for u, v in o] + [(u, depth / 2, v) for u, v in i]
    fo, fi, bo, bi = 0, n, 2 * n, 3 * n
    faces = []
    for k in range(n):
        j = (k + 1) % n
        faces += [(fo + k, fo + j, fi + j, fi + k),      # front
                  (bo + k, bi + k, bi + j, bo + j),      # back
                  (fo + k, bo + k, bo + j, fo + j),      # outer wall
                  (fi + k, fi + j, bi + j, bi + k)]      # inner wall
    ob = kit.from_pydata(name, verts, faces, mat, (0, y, z))
    recalc(ob)
    kit.smooth(ob, angle=50)
    return ob


def loft(name, y0, rect0, y1, rect1, mat, bevel=0.0):
    """A box whose front (at y0) and back (at y1) are different rectangles (x0, x1, z0, z1)."""
    verts = []
    for y, (x0, x1, z0, z1) in ((y0, rect0), (y1, rect1)):
        verts += [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = kit.from_pydata(name, verts, faces, mat)
    recalc(ob)
    if bevel:
        kit.add_bevel(ob, bevel, 3)
    return ob


def bulge(name, w, h, y_edge, depth, z, mat, nx=24, nz=16):
    """The CRT glass: a w x h sheet facing -Y whose middle bulges `depth` towards -Y."""
    verts, faces = [], []
    for j in range(nz + 1):
        for i in range(nx + 1):
            u, v = (i / nx - 0.5) * w, (j / nz - 0.5) * h
            d = depth * (1 - (2 * u / w) ** 2 * 0.85) * (1 - (2 * v / h) ** 2 * 0.85)
            verts.append((u, y_edge - d, v))
    for j in range(nz):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + nx + 1, a + nx + 2, a + 1))      # wound to face -Y
    ob = kit.from_pydata(name, verts, faces, mat, (0, 0, z))
    for p in ob.data.polygons:
        p.use_smooth = True
    kit.uv_fit(ob, axis="-Y")
    return ob


parts = []
plastic = []          # parts that get box-projected UVs for the grain normal map


def add(ob, grained=True):
    parts.append(ob)
    if grained:
        plastic.append(ob)
    return ob


# -- cabinet: as wide as the set, as in the sprite ------------------------------------------
CAB_TOP = V["cab_top"]
for x in (-0.36, 0.36):
    for y in (-0.25, 0.25):
        add(kit.cylinder("foot", 0.035, 0.045, (x, y, 0.0225), foot, segments=16, bevel=0.008), False)
add(kit.box_minmax("carcass", (-0.43, -0.31, 0.04), (0.43, 0.31, CAB_TOP - 0.036), frame, bevel=0.018))
add(kit.box_minmax("cab_top", (-0.44, -0.33, CAB_TOP - 0.036), (0.44, 0.33, CAB_TOP), grey, bevel=0.014))
for sx in (-1, 1):
    # a glass door: a thin slab standing just proud of the carcass front, framed by it
    x0, x1 = (0.016, 0.40) if sx > 0 else (-0.40, -0.016)
    door = kit.box_minmax("door", (x0, -0.326, 0.068), (x1, -0.306, CAB_TOP - 0.062), glass, bevel=0.006)
    kit.uv_fit(door, axis="-Y", faces=kit.faces_where(door, lambda c, n: n.y < -0.5))
    parts.append(door)
    # a slim chrome pull next to the middle divider
    hx = 0.05 * sx
    pz = CAB_TOP - 0.2
    add(kit.box("pull", (0.014, 0.016, 0.1), (hx, -0.336, pz), chrome, bevel=0.005), False)
    add(kit.box("pull_post", (0.01, 0.014, 0.012), (hx, -0.328, pz + 0.045), chrome), False)
    add(kit.box("pull_post", (0.01, 0.014, 0.012), (hx, -0.328, pz - 0.045), chrome), False)

# -- television: a 4:3 set, its body nearly square, a deep tube housing behind ----------------
add(kit.box_minmax("plinth", (-0.27, -0.19, CAB_TOP - 0.005), (0.27, 0.2, CAB_TOP + 0.03), grey, bevel=0.012))
B0, B1 = CAB_TOP + 0.03, CAB_TOP + 0.77            # front body, bottom and top: 0.80 wide, 0.74 tall
FRONT = -0.25
add(kit.box_minmax("body", (-0.40, FRONT, B0), (0.40, 0.04, B1), slate, bevel=0.05))
add(loft("tube", 0.03, (-0.36, 0.36, B0 + 0.05, B1 - 0.05), 0.34, (-0.21, 0.21, B0 + 0.16, B1 - 0.20),
         slate, bevel=0.03))
# the light grey top: a cover over the flat of the top, with vent slots
add(kit.box_minmax("top_cover", (-0.35, -0.205, B1 - 0.012), (0.35, -0.005, B1 + 0.016), top_light, bevel=0.01))
for k in range(6):
    y = -0.17 + k * 0.03
    add(kit.box("vent", (0.38, 0.009, 0.004), (0, y, B1 + 0.0165), slot), False)

# the screen in a raised bezel: the opening is exactly 4:3 (0.60 x 0.45), the glass behind
# it 4:3 too so the texture isn't stretched
SZ = CAB_TOP + 0.45                      # screen centre height
SCREEN_W, SCREEN_H = 0.60, 0.45
add(ring("bezel", (0.68, 0.53, 0.06), (SCREEN_W, SCREEN_H, 0.04), 0.025, frame, FRONT - 0.0005, SZ), False)
parts.append(bulge("screen", 0.624, 0.468, FRONT - 0.002, 0.028, SZ, screen_m))

# controls under the screen: a power button with its LED, two channel buttons, speaker slots
BZ = CAB_TOP + 0.133
add(kit.cylinder("power", 0.019, 0.02, (-0.07, FRONT - 0.006, BZ), button, segments=20, axis="Y", bevel=0.005), False)
add(kit.cylinder("led", 0.006, 0.01, (-0.115, FRONT - 0.002, BZ), led, segments=12, axis="Y"), False)
for x in (0.02, 0.065):
    add(kit.cylinder("button", 0.015, 0.018, (x, FRONT - 0.005, BZ), button, segments=20, axis="Y", bevel=0.004), False)
for sx in (-1, 1):
    for k in range(3):
        add(kit.box("speaker", (0.13, 0.006, 0.008), (sx * 0.25, FRONT - 0.001, BZ - 0.016 + k * 0.016), vent), False)

for ob in plastic:
    kit.uv_box(ob, scale=0.5)

tv = kit.join(parts, NAME)
if V["scale"] != 1.0:
    kit.apply_transforms(tv)            # scale about the origin, not the joined object's
    tv.scale = (V["scale"],) * 3
    kit.apply_transforms(tv)
kit.export([tv], NAME, OUT, BLEND)
