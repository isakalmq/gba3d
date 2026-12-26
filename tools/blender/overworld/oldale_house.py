# Oldale Town's house (the Petalburg tileset's 4 x 4 metatile block 0x26C-0x28F, door 0x287,
# METATILE_Petalburg_Door_Oldale; both Oldale houses are this block) as a model for the 3D
# layer, built from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/oldale_house.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/oldale_house.glb (then run `make godot` to import it);
# tools/blender/interior/preview.py renders it for review (--outdoor --grid 0.5,0). Flat
# colours from the GBA palette, the roof's tiles and the boards as geometry, no image files.
#
# Read off the sprite (64 x 64 px, 16 px per tile; the top row is roof the player walks behind):
#   roof: a gable along the front, clay pantiles: courses a quarter of a tile deep, ridges
#     and valleys running down the slope half a tile apart (the sprite's light tan edge on
#     each tile is the lit side of a ridge), each course's lower edge standing proud of the
#     one below, and half-round ridge tiles along the top: all one brownish red clay (the
#     front slope's #bd8b73; the sprite's yellow back slope and ridge too); a dark
#     fascia (#414a6a).
#   walls: tan (#cdb47b) with a darker wainscot (#ac8b7b) and a grey footing in the middle
#     of the front, round the door and window; everywhere else thick vertical boards a third
#     of a tile wide (the sprite's light board edges are the light on their bevels), running
#     up to the roof; under the eaves over the door and window a dark band.
#   door: column 1 (X -1 .. 0), salmon (#cd8b6a) with a light frame (#f6a483), a navy
#     outline, a pale blue glass panel high up and a small knob on the left.
#   window: column 2 (X 0 .. 1), a salmon frame with 2 x 2 panes of one blue glass (the
#     sprite's lighter and deeper panes are light), on a pale sill.
#
# Proportions for WorldView3D's camera (60 degrees down), like the lab's and the Pokémon
# Center's: high eaves (2.7), a 27 degree roof with its ridge just behind the middle, and a
# footprint shallower than the three rows (Y to +1.0), so that the ridge falls about where
# the sprite draws it and the back eave about at the top of the block.
#
# Units are tiles. Origin: the middle of the 4 x 3 building rows (row 0 is roof) at ground
# level; the front faces -Y. X [-2, 2], Y [-1.5, 1.5]; the door is the block's column 1.
import math
import os
import sys

import bmesh
from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

OUT, BLEND = kit.cli(kit.OVERWORLD_OUT)
kit.reset()

PALETTE = {
    "wall": ("#d8be84", 0.8),  # the sprite's #cdb47b, a little lighter: it stands upright
    "wainscot": ("#ac8b7b", 0.8),
    "footing": ("#83838b", 0.9),
    "shadow": ("#62627b", 0.85),  # the band under the eaves, the roof deck, fascia
    "navy": ("#414a6a", 0.6),
    "inside": (kit.DOOR_INSIDE, 0.9),  # the dark behind the open door
    "door": ("#cd8b6a", 0.6),
    "door_frame": ("#f6a483", 0.6),
    "glass": ("#8ec4f4", 0.12),  # one glass: the sprite's lighter and deeper panes are light
    "sill": ("#d5cd94", 0.7),
    "knob": ("#eee6cd", 0.3),
    "tile": ("#b87c5c", 0.7),  # brownish red clay, the whole roof
    "board": ("#d2b87e", 0.75),  # the sprite's tan; the bevels' light sets the boards apart
}
MAT = {k: kit.glass(c) if k == "glass" else kit.material(k, base=c, rough=r) for k, (c, r) in PALETTE.items()}

X0, X1, Y0, Y1 = -1.95, 1.95, -1.45, 1.0
EAVE = 2.7
OVER = 0.16  # the roof's overhang at the eaves and verges
RIDGE_Y = -0.2
PITCH = math.radians(27)
RIDGE_Z = EAVE + (RIDGE_Y - (Y0 - OVER)) * math.tan(PITCH)
BACK_PITCH = math.atan2(RIDGE_Z - EAVE, (Y1 + OVER) - RIDGE_Y)

parts = []
B = kit.box_minmax

# -- walls ------------------------------------------------------------------------------------
parts.append(B("footing", (X0, Y0, 0), (X1, Y1, 0.1), MAT["footing"]))
parts.append(B("wall", (X0 + 0.05, Y0 + 0.05, 0.1), (X1 - 0.05, Y1 - 0.05, EAVE), MAT["wall"]))
FY = Y0 + 0.05
parts.append(B("wainscot", (X0 + 0.04, FY - 0.01, 0.1), (X1 - 0.04, Y1 - 0.04, 0.42), MAT["wainscot"]))
parts.append(B("eave_band", (X0 + 0.04, FY - 0.01, EAVE - 0.3), (X1 - 0.04, Y1 - 0.04, EAVE), MAT["shadow"]))
# thick vertical boards over every wall but the middle of the front, where the door and
# window are (the sprite's ends of the front: boards a third of a tile wide with light edges
# and dark gaps); they stand on the footing and run up to the roof: to the eaves at the front
# and back, following the slopes to the ridge on the gable ends
BOARD_T, BOARD_GAP, BOARD_W = 0.07, 0.025, 0.32
BACK_Y = Y1 - 0.05
SIDE_X0, SIDE_X1 = X0 + 0.05, X1 - 0.05


def under_roof(y):
    """The height of the roof deck's underside over y (it is 0.12 thick)."""
    if y <= RIDGE_Y:
        return EAVE - 0.12 + (y - (Y0 - OVER)) * math.tan(PITCH)
    return EAVE - 0.12 + ((Y1 + OVER) - y) * math.tan(BACK_PITCH)


def prism(name, poly, to3d, t0, t1, mat):
    """A slab from a 2D outline [(a, z)], t0..t1 thick; to3d(a, z, t) places a point."""
    bm = bmesh.new()
    f0 = [bm.verts.new(to3d(a_, z, t0)) for a_, z in poly]
    f1 = [bm.verts.new(to3d(a_, z, t1)) for a_, z in poly]
    n_ = len(poly)
    bm.faces.new(f0)
    bm.faces.new(list(reversed(f1)))
    for i in range(n_):
        j = (i + 1) % n_
        bm.faces.new((f0[i], f1[i], f1[j], f0[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return kit.from_bmesh(name, bm, mat)


def boards(name, a0, a1, face):
    """Boards side by side from a0 to a1 along a wall face: 'front', 'back' (along X) or
    'west', 'east' (along Y), standing BOARD_T proud of it, up to the roof's underside."""
    n = max(1, round((a1 - a0) / BOARD_W))
    w = (a1 - a0 - (n - 1) * BOARD_GAP) / n
    out = []
    for i in range(n):
        u0 = a0 + i * (w + BOARD_GAP)
        u1 = u0 + w
        if face in ("front", "back"):
            y_out = FY - BOARD_T if face == "front" else BACK_Y + BOARD_T
            top = under_roof(y_out) - 0.005
            poly = [(u0, 0.1), (u1, 0.1), (u1, top), (u0, top)]
            t0, t1 = (FY - BOARD_T, FY) if face == "front" else (BACK_Y, BACK_Y + BOARD_T)
            to3d = lambda a_, z, t: (a_, t, z)
        else:
            poly = [(u0, 0.1), (u1, 0.1), (u1, under_roof(u1) - 0.005)]
            if u0 < RIDGE_Y < u1:
                poly.append((RIDGE_Y, under_roof(RIDGE_Y) - 0.005))
            poly.append((u0, under_roof(u0) - 0.005))
            t0, t1 = (SIDE_X0 - BOARD_T, SIDE_X0) if face == "west" else (SIDE_X1, SIDE_X1 + BOARD_T)
            to3d = lambda a_, z, t: (t, a_, z)
        ob = prism(f"{name}{i}", poly, to3d, t0, t1, MAT["board"])
        kit.add_bevel(ob, 0.016, segments=1)
        out.append(ob)
    return out


parts += boards("board_fl", SIDE_X0 - BOARD_T, -1.0, "front")  # left of the door
parts += boards("board_fr", 1.0, SIDE_X1 + BOARD_T, "front")  # right of the window
parts += boards("board_w", FY, BACK_Y, "west")
parts += boards("board_e", FY, BACK_Y, "east")
parts += boards("board_b", SIDE_X0 - BOARD_T, SIDE_X1 + BOARD_T, "back")

# -- door: X -1 .. 0 ---------------------------------------------------------------------------
# hinged on the right and opening inwards, into a dark doorway the player walks into
DX0, DX1, DZ = -0.94, -0.06, 2.0
L0, L1, LZ, YD = DX0 + 0.06, DX1 - 0.06, DZ - 0.06, FY + 0.02  # the leaf, and its face
INSIDE = 1.05
for solid in [p for p in parts if p.name in ("footing", "wall", "wainscot")]:
    kit.cut(solid, (L0, Y0 - 0.2, -0.2), (L1, FY + INSIDE, LZ), MAT["inside"])
parts.append(B("doorway_floor", (L0, Y0, 0.0), (L1, FY + INSIDE, 0.03), MAT["footing"]))
for name, x0, x1, z0, z1 in (
    ("left", DX0, L0, 0.0, DZ),
    ("right", L1, DX1, 0.0, DZ),
    ("top", DX0, DX1, LZ, DZ),
):
    edge = 0.04
    o0, o1 = (x0 - edge if name != "right" else x0), (x1 + edge if name != "left" else x1)
    parts.append(B(f"door_outline_{name}", (o0, FY - 0.01, z0), (o1, FY + 0.05, z1 + edge), MAT["navy"]))
    parts.append(B(f"door_frame_{name}", (x0, FY - 0.02, z0), (x1, FY + 0.06, z1), MAT["door_frame"]))
leaf = kit.door_leaf(
    [
        B("door", (L0, YD, 0.03), (L1, YD + 0.04, LZ), MAT["door"], bevel=0.01, segments=1),
        B("door_glass_rim", (DX0 + 0.16, YD - 0.01, 1.38), (DX1 - 0.14, YD + 0.01, 1.74), MAT["navy"]),
        B("door_glass", (DX0 + 0.2, YD - 0.02, 1.42), (DX1 - 0.18, YD, 1.7), MAT["glass"]),
        kit.sphere("knob", 0.045, (DX0 + 0.13, YD - 0.03, 1.0), MAT["knob"], segments=10, rings=6),
    ],
    "swing_right",
    (L1, YD, 0),
)

# -- window: X 0 .. 1 -----------------------------------------------------------------------------
WX0, WX1, WZ0, WZ1 = 0.06, 0.94, 0.9, 2.2
parts.append(B("window_outline", (WX0 - 0.03, FY - 0.03, WZ0), (WX1 + 0.03, FY + 0.01, WZ1), MAT["navy"]))
parts.append(B("window_frame", (WX0, FY - 0.05, WZ0 + 0.03), (WX1, FY - 0.02, WZ1 - 0.03), MAT["door"]))
mx, mz = (WX0 + WX1) / 2, (WZ0 + WZ1) / 2 - 0.05
for i, (a, b) in enumerate(((WX0 + 0.08, mx - 0.03), (mx + 0.03, WX1 - 0.08))):
    parts.append(B(f"pane_up{i}", (a, FY - 0.06, mz + 0.03), (b, FY - 0.04, WZ1 - 0.1), MAT["glass"]))
    parts.append(B(f"pane_lo{i}", (a, FY - 0.06, WZ0 + 0.12), (b, FY - 0.04, mz - 0.03), MAT["glass"]))
parts.append(B("sill", (WX0 - 0.06, FY - 0.12, WZ0 - 0.06), (WX1 + 0.06, FY, WZ0 + 0.02), MAT["sill"]))

# -- roof --------------------------------------------------------------------------------------------
RX0, RX1 = X0 - OVER, X1 + OVER
YF, YB = Y0 - OVER, Y1 + OVER


def slope_point(y, z_off=0.0):
    """A point on the roof's surface at y (front or back slope), z_off above it."""
    if y <= RIDGE_Y:
        z = EAVE + (y - YF) * math.tan(PITCH)
        n = Vector((0, -math.sin(PITCH), math.cos(PITCH)))
    else:
        z = EAVE + (YB - y) * math.tan(BACK_PITCH)
        n = Vector((0, math.sin(BACK_PITCH), math.cos(BACK_PITCH)))
    return Vector((0, y, z)) + n * z_off


# the deck: a solid gable under the tiles (its top shows in the joints)
bm = bmesh.new()
prof = [(YF, EAVE - 0.12), (YF, EAVE), (RIDGE_Y, RIDGE_Z), (YB, EAVE), (YB, EAVE - 0.12), (RIDGE_Y, RIDGE_Z - 0.12)]
L = [bm.verts.new((RX0, y, z)) for y, z in prof]
R = [bm.verts.new((RX1, y, z)) for y, z in prof]
n = len(prof)
for i in range(n):
    j = (i + 1) % n
    bm.faces.new((L[i], L[j], R[j], R[i]))
bm.faces.new(list(reversed(L)))
bm.faces.new(R)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
deck = kit.from_bmesh("deck", bm, MAT["shadow"])
parts.append(deck)
# the gable walls under the roof's ends
bm = bmesh.new()
gp = [(Y0 + 0.05, EAVE - 0.01), (RIDGE_Y, RIDGE_Z - 0.12), (Y1 - 0.05, EAVE - 0.01)]
for gx in (X0 + 0.05, X1 - 0.05):
    vs = [bm.verts.new((gx, y, z)) for y, z in gp]
    bm.faces.new(vs if gx > 0 else list(reversed(vs)))
gable = kit.from_bmesh("gable", bm, MAT["wall"])
kit._fix_normals(gable)
for p in gable.data.polygons:  # outward: away from the middle
    if (p.normal.x > 0) != (p.center.x > 0):
        p.flip()
parts.append(gable)
parts.append(B("fascia", (RX0, YF - 0.03, EAVE - 0.16), (RX1, YF + 0.02, EAVE - 0.08), MAT["navy"]))


# Clay pantiles: courses a quarter of a tile deep, each a wavy sheet with a ridge every half
# tile (where the sprite draws each tile's lit left edge) and a valley between, running down
# the slope. A course's lower edge stands proud of the course below and its upper edge tucks
# under the next, so the ridges and valleys show along every course edge as well as on top.
WAVE_P, WAVE_A = 0.5, 0.045  # the wave's period across the roof and half its height
TILE_T = 0.025  # the sheet's thickness
LIFT = 0.11  # how far a course's lower edge stands off the deck
WAVE_STEPS = 8  # samples per period


def wave(x):
    return WAVE_A * (1 + math.cos(2 * math.pi * (x - (X0 + 0.05)) / WAVE_P))


def course(name, origin, e_s, e_n, s_lo, s_hi, mat):
    """One course across the roof, from s_lo to s_hi up the slope (frame: origin on the deck
    at the eave, e_s up the slope, e_n out of it)."""
    n = int(round((RX1 - RX0) / WAVE_P * WAVE_STEPS))
    xs = [RX0 + (RX1 - RX0) * i / n for i in range(n + 1)]

    def pt(x, s_, h):
        return Vector((x, 0, 0)) + origin + e_s * s_ + e_n * h

    bm = bmesh.new()
    rows = []  # per x: top-lower, top-upper, bottom-upper, bottom-lower
    for x in xs:
        w = wave(x)
        rows.append(
            [
                bm.verts.new(pt(x, s_lo, LIFT + w + TILE_T)),
                bm.verts.new(pt(x, s_hi, 0.005 + w + TILE_T)),
                bm.verts.new(pt(x, s_hi, 0.005 + w)),
                bm.verts.new(pt(x, s_lo, LIFT + w)),
            ]
        )
    for a, b in zip(rows, rows[1:]):
        for k in range(4):
            bm.faces.new((a[k], b[k], b[(k + 1) % 4], a[(k + 1) % 4]))
    bm.faces.new(rows[0])
    bm.faces.new(list(reversed(rows[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = kit.from_bmesh(name, bm, mat)
    kit.smooth(ob, angle=50)  # round ridges, sharp course edges
    return ob


for front in (True, False):
    pitch = PITCH if front else BACK_PITCH
    run = (RIDGE_Y - YF) if front else (YB - RIDGE_Y)
    length = run / math.cos(pitch)
    k = max(1, round(length / 0.25))
    step = length / k
    if front:
        origin = Vector((0, YF, EAVE))
        e_s = Vector((0, math.cos(pitch), math.sin(pitch)))
        e_n = Vector((0, -math.sin(pitch), math.cos(pitch)))
    else:
        origin = Vector((0, YB, EAVE))
        e_s = Vector((0, -math.cos(pitch), math.sin(pitch)))
        e_n = Vector((0, math.sin(pitch), math.cos(pitch)))
    for c in range(k):
        parts.append(
            course(f"course{int(front)}_{c}", origin, e_s, e_n, c * step - 0.02, (c + 1) * step + 0.06, MAT["tile"])
        )

# the ridge: half-round ridge tiles along the top
ridge = kit.cylinder(
    "ridge", 0.13, RX1 - RX0 + 0.04, ((RX0 + RX1) / 2, RIDGE_Y, RIDGE_Z + 0.03), MAT["tile"], segments=20, axis="X"
)
kit.smooth(ridge, angle=40)
parts.append(ridge)

house = kit.join(parts, "oldale_house")
kit.export([house, leaf], "oldale_house", OUT, BLEND)
