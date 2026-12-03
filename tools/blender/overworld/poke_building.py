# The Pokémon Center and the Poké Mart as seen in every Hoenn town (the General tileset's
# 4 x 4 metatile blocks: Pokémon Center 0x048-0x063, Poké Mart 0x028-0x043), built from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/poke_building.py [-- OUTDIR] [--variant pokemon_center|poke_mart] [--blend FILE]
#
# writes godot/assets/overworld/<variant>.glb (then run `make godot` to import it);
# tools/blender/interior/preview.py renders it for review (--outdoor --grid 0.5,0). The two
# share one body and differ in the roof: the Center's is red and orange with a raised barrel
# vault in the middle, the Mart's blue with a flat ribbed top. Flat colours from the GBA
# palette, no textures (so no image files and nothing generated).
#
# Read off the sprite (64 x 64 px, 16 px per tile; the top row is roof the player walks behind):
#   body: an octagon, its four corners cut off diagonally (the sprite's lit corner strips).
#     Light blue-grey walls (#bdcde6) on a grey footing (#83838b); under the eaves a dark
#     frieze (#62627b) over a pale blue line (#9cb4de), then a grey ledge line (#83838b) over
#     the door and sign.
#   door: column 1 (X -1 .. 0), a tall blue glass sliding door (#62acee) in a navy frame
#     (#414a6a), a pale blue kick plate and a pale threshold.
#   sign: columns 2.5-3.5 (X 0.5 .. 1.5), a white panel with a pale rim, the name in red
#     capitals ("P.C", "MART") and a row of red dashes under it (the sprite's small print).
#   roof: a navy eave line, then a steep band all round (red #cd4152 / blue #4a73ac) with a
#     dark line round its middle: the Poké Ball's equator, carried on round the building. On
#     the front of the band the Poké Ball: a pale ring and face, the dark equator, the
#     button in the middle (orange-ringed on the Center, blue on the Mart).
#     The Center: above the band a ribbed orange deck (#ffbd83, red ribs) and a barrel vault
#     over the middle two columns (#ee9473, red ribs) whose arched front end is red.
#     The Mart: a flat, ribbed light-blue top (#73bdf6, blue ribs) over the whole band.
#
# Proportions are set for World3D's camera (60 degrees down), like the lab's: high eaves
# (2.15) and a tall band, so that from the game camera the wall, band and top take about the
# sprite's share of the 4 tiles.
#
# Units are tiles. Origin: the middle of the 4 x 3 building rows (row 0 of the block is roof
# the player walks behind) at ground level; the front faces -Y.
#   X [-2, 2], Y [-1.5, 1.5]; the door is the block's column 1, X [-1, 0].
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

VARIANTS = {
    "pokemon_center": dict(
        sign="P.C", band="#cd4152", band_lit="#de6a62", deck="#ffbd83", rib="#cd4152",
        vault="#ee9473", button_ring="#ee9473", button="#dee6ee", ring="#dee6ee", face="#bdcde6",
        barrel=True, back_in=0.5),
    "poke_mart": dict(
        sign="MART", band="#4a73ac", band_lit="#528bc5", deck="#73bdf6", rib="#4a73ac",
        vault=None, button_ring="#4a73ac", button="#62a4de", ring="#bdcde6", face="#ffffff",
        barrel=False, back_in=1.0),
}
NAME, V = kit.variant(VARIANTS)
OUT, BLEND = kit.cli(kit.OVERWORLD_OUT)
kit.reset()

PALETTE = {
    "wall": ("#d8e4f6", 0.8),          # the sprite's #bdcde6, lighter: the walls stand upright
    "footing": ("#83838b", 0.9),
    "frieze": ("#62627b", 0.8),
    "paleblue": ("#9cb4de", 0.8),
    "navy": ("#414a6a", 0.6),
    "glass": ("#62acee", 0.12),
    "pale": ("#dee6ee", 0.6),
    "white": ("#ffffff", 0.5),
    "lettering": ("#cd4152", 0.5),
    "band": (V["band"], 0.55),
    "deck": (V["deck"], 0.6),
    "rib": (V["rib"], 0.55),
    "ring": (V["ring"], 0.4),
    "face": (V["face"], 0.4),
    "button_ring": (V["button_ring"], 0.4),
    "button": (V["button"], 0.35),
}
if V["vault"]:
    PALETTE["vault"] = (V["vault"], 0.55)
MAT = {k: kit.material(k, base=c, rough=r) for k, (c, r) in PALETTE.items()}

# -- dimensions -------------------------------------------------------------------------------
X0, X1, Y0, Y1 = -1.95, 1.95, -1.5, 1.0     # the footprint (front Y0); shallower than its
                                             # three rows, so the back eave doesn't show above the block
CH = 0.5                                     # the corners cut off
WALL_IN = 0.07                               # the walls stand this far inside the footprint
FOOT_H = 0.1
EAVE_Z, EAVE_T = 2.6, 0.07                   # the eave slab: bottom and thickness
BAND_TOP, BAND_IN = 3.5, 0.5                 # the band rises to here, this far in from the eave
BACK_IN = V["back_in"]                       # ... and this far in at the back (the Mart's top is shallow)
DECK_RISE = 0.04                             # the deck's ribs stand up this much
VAULT_W, VAULT_H = 0.85, 0.45                # half-width and rise of the Center's barrel vault


def octagon(inset, out=0.0, back=None):
    """The footprint's outline (CCW from above) moved in by inset (out: moved out); the back
    edge moved in by `back` instead, if given."""
    d = inset - out
    x0, x1, y0, y1 = X0 + d, X1 - d, Y0 + d, Y1 - (d if back is None else back - out)
    c = max(CH - d * 0.414, 0.02)            # a cut corner keeps its 45 degrees
    return [(x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c)]


def loft(name, rings, mat, cap_bottom=True, cap_top=True):
    """A solid through outlines at heights: rings = [(outline, z), ...] from the bottom up."""
    bm = bmesh.new()
    vs = [[bm.verts.new((x, y, z)) for x, y in ol] for ol, z in rings]
    n = len(vs[0])
    for a, b in zip(vs, vs[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    if cap_bottom:
        bm.faces.new(list(reversed(vs[0])))
    if cap_top:
        bm.faces.new(vs[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return kit.from_bmesh(name, bm, mat)


parts = []

# -- body ---------------------------------------------------------------------------------------
parts.append(loft("footing", [(octagon(0.0), 0.0), (octagon(0.0), FOOT_H)], MAT["footing"], cap_bottom=False))
parts.append(loft("wall", [(octagon(WALL_IN), FOOT_H), (octagon(WALL_IN), EAVE_Z)], MAT["wall"],
                  cap_bottom=False, cap_top=False))
# frieze under the eaves and the pale line under it, standing just proud of the wall
parts.append(loft("frieze", [(octagon(WALL_IN - 0.01), EAVE_Z - 0.27), (octagon(WALL_IN - 0.01), EAVE_Z)],
                  MAT["frieze"], cap_bottom=True, cap_top=False))
parts.append(loft("paleline", [(octagon(WALL_IN - 0.008), EAVE_Z - 0.36), (octagon(WALL_IN - 0.008), EAVE_Z - 0.27)],
                  MAT["paleblue"], cap_bottom=True, cap_top=False))
# grey ledge line over the door and sign, across the front only
FY = Y0 + WALL_IN                              # the front wall's face
LEDGE_Z = 1.98
parts.append(kit.box_minmax("ledge", (X0 + CH, FY - 0.03, LEDGE_Z), (X1 - CH, FY + 0.01, LEDGE_Z + 0.05), MAT["footing"]))

# -- door: X -1 .. 0 ------------------------------------------------------------------------------
DX0, DX1, DZ1 = -0.98, -0.02, 1.95
parts.append(kit.box_minmax("door_frame", (DX0, FY - 0.04, FOOT_H), (DX1, FY + 0.01, DZ1), MAT["navy"]))
for i, (a, b) in enumerate(((DX0 + 0.06, -0.51), (-0.49, DX1 - 0.06))):     # two sliding leaves
    parts.append(kit.box_minmax(f"glass{i}", (a, FY - 0.06, 0.36), (b, FY - 0.03, DZ1 - 0.06), MAT["glass"]))
    parts.append(kit.box_minmax(f"kick{i}", (a, FY - 0.06, FOOT_H + 0.04), (b, FY - 0.03, 0.34), MAT["paleblue"]))
parts.append(kit.box_minmax("threshold", (DX0 - 0.04, FY - 0.22, 0.0), (DX1 + 0.04, FY, 0.035), MAT["pale"]))

# -- sign: X 0.5 .. 1.5 ------------------------------------------------------------------------------
SX0, SX1, SZ0, SZ1 = 0.48, 1.52, 0.85, 1.92
parts.append(kit.box_minmax("sign_rim", (SX0, FY - 0.04, SZ0), (SX1, FY + 0.01, SZ1), MAT["pale"]))
parts.append(kit.box_minmax("sign", (SX0 + 0.04, FY - 0.055, SZ0 + 0.04), (SX1 - 0.04, FY - 0.03, SZ1 - 0.04), MAT["white"]))


def lettering(text, x0, x1, z0, z1, y):
    """Red capitals filling (x0..x1, z0..z1) on the plane y, raised a little."""
    cu = bpy.data.curves.new("text", "FONT")
    cu.body = text
    cu.extrude = 0.008
    cu.offset = 0.015                            # bold, like the sprite's pixel capitals
    cu.align_x = "CENTER"
    ob = bpy.data.objects.new("text", cu)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    bpy.data.objects.remove(ob)
    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    sx = (x1 - x0) / (max(xs) - min(xs))
    sz = (z1 - z0) / (max(ys) - min(ys))
    s = min(sx, sz)
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    # the font is drawn in XY facing +Z: stand it up facing -Y
    me.transform(Matrix.Translation(Vector((-cx, -cy, 0))))
    me.transform(Matrix.Diagonal((s, s, 1, 1)))
    me.transform(Matrix.Rotation(math.pi / 2, 4, "X"))
    me.transform(Matrix.Translation(Vector(((x0 + x1) / 2, y, (z0 + z1) / 2))))
    me.materials.append(MAT["lettering"])
    t = kit._link("lettering", me)
    return t


parts.append(lettering(V["sign"], SX0 + 0.1, SX1 - 0.1, 1.3, 1.74, FY - 0.06))
for i in range(5):                               # the small print: a row of red dashes
    x = SX0 + 0.17 + i * 0.18
    parts.append(kit.box_minmax(f"dash{i}", (x, FY - 0.065, 1.05), (x + 0.1, FY - 0.05, 1.11), MAT["lettering"]))

# -- roof ------------------------------------------------------------------------------------
parts.append(loft("eave", [(octagon(0.0, out=0.06), EAVE_Z), (octagon(0.0, out=0.06), EAVE_Z + EAVE_T)], MAT["navy"]))
# the band: from the eave in and up to the deck, with the dark equator line round its middle
z_a = EAVE_Z + EAVE_T


def band_ring(t):
    """The band's outline and height at t (0 at the eave, 1 at the deck)."""
    return octagon(BAND_IN * t, out=0.06 * (1 - t), back=BACK_IN * t), z_a + (BAND_TOP - z_a) * t


band = loft("band", [band_ring(0), band_ring(0.44)], MAT["band"], cap_top=False)
equator = loft("equator", [band_ring(0.44), band_ring(0.56)], MAT["frieze"], cap_bottom=False, cap_top=False)
band2 = loft("band2", [band_ring(0.56), band_ring(1.0)], MAT["band"], cap_bottom=False, cap_top=False)
parts += [band, equator, band2]

# the deck: inside the band's top edge, ribbed front to back
deck_ol = octagon(BAND_IN, back=BACK_IN)
dx0, dx1 = min(p[0] for p in deck_ol), max(p[0] for p in deck_ol)
dy0, dy1 = min(p[1] for p in deck_ol), max(p[1] for p in deck_ol)
parts.append(loft("deck", [(deck_ol, BAND_TOP - 0.02), (deck_ol, BAND_TOP)], MAT["deck"], cap_bottom=False))
RIB = 0.25                                         # rib spacing (the sprite's 4 px)


def deck_y_range(x):
    """Front and back of the deck at x (its cut corners)."""
    c = max(CH - BAND_IN * 0.414, 0.02)
    edge = min(x - dx0, dx1 - x)
    cut = max(0.0, c - edge)
    return dy0 + cut, dy1 - cut


n_ribs = int((dx1 - dx0) / RIB)
for i in range(1, n_ribs + 1):
    x = dx0 + (dx1 - dx0) * i / (n_ribs + 1)
    if V["barrel"] and abs(x) < VAULT_W + 0.02:
        continue
    ya, yb = deck_y_range(x)
    parts.append(kit.box_minmax(f"rib{i}", (x - 0.018, ya + 0.01, BAND_TOP - 0.01), (x + 0.018, yb - 0.01, BAND_TOP + DECK_RISE), MAT["rib"]))

if V["barrel"]:
    # the barrel vault over the middle: an arch profile run front to back, with narrow rib
    # facets between wide ones, and a red front end
    steps = 16
    prof = []
    for i in range(steps + 1):
        a = math.pi * i / steps
        prof.append((-VAULT_W * math.cos(a), VAULT_H * math.sin(a)))
    # split each segment into a narrow rib facet and a wide panel
    pts, mats = [], []
    for (u0, v0), (u1, v1) in zip(prof, prof[1:]):
        pts.append((u0, v0))
        mats.append("rib")
        k = 0.16
        pts.append((u0 + (u1 - u0) * k, v0 + (v1 - v0) * k))
        mats.append("vault")
    pts.append(prof[-1])
    vy0, vy1 = dy0 - 0.04, dy1 - 0.02
    bm = bmesh.new()
    front = [bm.verts.new((u, vy0, BAND_TOP + v)) for u, v in pts]
    back = [bm.verts.new((u, vy1, BAND_TOP + v)) for u, v in pts]
    fidx = []
    for i in range(len(pts) - 1):
        f = bm.faces.new((front[i], back[i], back[i + 1], front[i + 1]))
        fidx.append(mats[i])
    cap_f = bm.faces.new(list(reversed(front)))
    cap_b = bm.faces.new(back)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    vault = kit.from_bmesh("vault", bm)
    me = vault.data
    for k in ("vault", "rib", "band"):
        me.materials.append(MAT[k])
    for p in me.polygons:
        if p.index < len(fidx):
            p.material_index = ("vault", "rib").index(fidx[p.index])
        else:
            p.material_index = 2
    kit.smooth(vault, angle=30)
    parts.append(vault)
    # the dark rim round the arched front end
    rim = kit.tube("vault_rim", [(u, vy0 - 0.012, BAND_TOP + v) for u, v in prof], 0.03, MAT["frieze"], segments=6)
    parts.append(rim)

# -- the Poké Ball on the front of the band ----------------------------------------------------
b0, z0 = band_ring(0)
b1, z1 = band_ring(1)
yf0, yf1 = min(p[1] for p in b0), min(p[1] for p in b1)
tilt = math.atan2(yf1 - yf0, z1 - z0)              # the band's lean back from vertical
mid_t = 0.5
cy, cz = yf0 + (yf1 - yf0) * mid_t, z0 + (z1 - z0) * mid_t
R = 0.47


def ball_part(name, r, t, mat, segs=32, off=0.0):
    """A flat disc on the band's face, `off` out from it, `t` thick."""
    ob = kit.cylinder(name, r, t, mat=mat, segments=segs, axis="Y")
    ob.data.transform(Matrix.Translation(Vector((0, -t / 2 - off, 0))))
    ob.data.transform(Matrix.Rotation(-tilt, 4, "X"))
    ob.location = (0, cy, cz)
    kit.apply_transforms(ob)
    return ob


parts.append(ball_part("ball_ring", R, 0.03, MAT["ring"]))
parts.append(ball_part("ball_face", R * 0.8, 0.02, MAT["face"], off=0.03))
# the equator across the ball, in line with the band's
eq = kit.box("ball_eq", (2 * R * 0.98, 0.02, 0.07), mat=MAT["frieze"])
eq.data.transform(Matrix.Translation(Vector((0, -0.04, 0))))
eq.data.transform(Matrix.Rotation(-tilt, 4, "X"))
eq.location = (0, cy, cz)
kit.apply_transforms(eq)
parts.append(eq)
parts.append(ball_part("button_ring", R * 0.36, 0.03, MAT["frieze"], off=0.045))
parts.append(ball_part("button_rim", R * 0.31, 0.03, MAT["button_ring"], off=0.06))
parts.append(ball_part("button", R * 0.19, 0.03, MAT["button"], off=0.075))

building = kit.join(parts, NAME)
kit.export([building], NAME, OUT, BLEND)
