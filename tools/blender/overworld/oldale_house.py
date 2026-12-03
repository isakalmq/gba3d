# Oldale Town's house (the Petalburg tileset's 4 x 4 metatile block 0x26C-0x28F, door 0x287,
# METATILE_Petalburg_Door_Oldale; both Oldale houses are this block) as a model for the 3D
# layer, built from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/oldale_house.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/oldale_house.glb (then run `make godot` to import it);
# tools/blender/interior/preview.py renders it for review (--outdoor --grid 0.5,0). Flat
# colours from the GBA palette, the roof's tiles as geometry, no image files.
#
# Read off the sprite (64 x 64 px, 16 px per tile; the top row is roof the player walks behind):
#   roof: a gable along the front, its ridge a pale yellow line (#ffe67b) with a dark shadow
#     under it. The front slope is brown tiles (#bd8b73) in staggered courses, each tile
#     half a tile wide with a light tan left edge (#deac73) and dark joints (#62627b); the
#     back slope, seen over the ridge, is the same tiles in yellow (#ffe67b / #deac73) on
#     mauve (#9c6a73). A navy eave line (#414a6a) and a dark fascia.
#   walls: tan (#cdb47b) with a darker wainscot (#ac8b7b) and a grey footing; at each end two
#     wooden posts with a light edge (#eee6cd); under the eaves a dark band.
#   door: column 1 (X -1 .. 0), salmon (#cd8b6a) with a light frame (#f6a483), a navy
#     outline, a pale blue glass panel high up and a small knob on the left.
#   window: column 2 (X 0 .. 1), a salmon frame with 2 x 2 panes, light blue above, deeper
#     blue below (#9ccdf6 / #629cee), on a pale sill.
#
# Proportions for World3D's camera (60 degrees down), like the lab's and the Pokémon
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
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

OUT, BLEND = kit.cli(kit.OVERWORLD_OUT)
kit.reset()

PALETTE = {
    "wall": ("#d8be84", 0.8),          # the sprite's #cdb47b, a little lighter: it stands upright
    "wainscot": ("#ac8b7b", 0.8),
    "post": ("#e0cf98", 0.7),
    "post_lit": ("#eee6cd", 0.7),
    "footing": ("#83838b", 0.9),
    "shadow": ("#62627b", 0.85),       # the band under the eaves, tile joints, fascia
    "navy": ("#414a6a", 0.6),
    "door": ("#cd8b6a", 0.6),
    "door_frame": ("#f6a483", 0.6),
    "glass": ("#9ccdf6", 0.12),
    "glass_deep": ("#629cee", 0.12),
    "sill": ("#d5cd94", 0.7),
    "knob": ("#eee6cd", 0.3),
    "tile": ("#b27a5e", 0.75),
    "tile_edge": ("#deac73", 0.75),
    "tile_back": ("#f0cf6e", 0.75),
    "deck_back": ("#9c6a73", 0.9),
    "ridge": ("#ffe67b", 0.6),
}
MAT = {k: kit.material(k, base=c, rough=r) for k, (c, r) in PALETTE.items()}

X0, X1, Y0, Y1 = -1.95, 1.95, -1.45, 1.0
EAVE = 2.7
OVER = 0.16                          # the roof's overhang at the eaves and verges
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
# two posts at each end of the front, and one at each back corner
for sx in (-1, 1):
    for x in (1.83, 1.4):
        cx = sx * x
        parts.append(B(f"post{sx}{x}", (cx - 0.09, FY - 0.09, 0.1), (cx + 0.09, FY + 0.09, EAVE - 0.02), MAT["post"], bevel=0.02, segments=1))
        parts.append(B(f"post_lit{sx}{x}", (cx - 0.08, FY - 0.1, 0.45), (cx - 0.04, FY - 0.08, EAVE - 0.32), MAT["post_lit"]))
    parts.append(B(f"post_back{sx}", (sx * 1.83 - 0.09, Y1 - 0.14, 0.1), (sx * 1.83 + 0.09, Y1 + 0.04, EAVE - 0.02), MAT["post"], bevel=0.02, segments=1))

# -- door: X -1 .. 0 ---------------------------------------------------------------------------
DX0, DX1, DZ = -0.94, -0.06, 2.0
parts.append(B("door_outline", (DX0 - 0.04, FY - 0.03, 0.1), (DX1 + 0.04, FY + 0.01, DZ + 0.04), MAT["navy"]))
parts.append(B("door_frame", (DX0, FY - 0.05, 0.1), (DX1, FY - 0.02, DZ), MAT["door_frame"]))
parts.append(B("door", (DX0 + 0.06, FY - 0.07, 0.1), (DX1 - 0.04, FY - 0.04, DZ - 0.06), MAT["door"], bevel=0.01, segments=1))
parts.append(B("door_glass_rim", (DX0 + 0.16, FY - 0.08, 1.38), (DX1 - 0.14, FY - 0.06, 1.74), MAT["navy"]))
parts.append(B("door_glass", (DX0 + 0.2, FY - 0.09, 1.42), (DX1 - 0.18, FY - 0.07, 1.7), MAT["glass"]))
parts.append(kit.sphere("knob", 0.045, (DX0 + 0.13, FY - 0.1, 1.0), MAT["knob"], segments=10, rings=6))

# -- window: X 0 .. 1 -----------------------------------------------------------------------------
WX0, WX1, WZ0, WZ1 = 0.06, 0.94, 0.9, 2.2
parts.append(B("window_outline", (WX0 - 0.03, FY - 0.03, WZ0), (WX1 + 0.03, FY + 0.01, WZ1), MAT["navy"]))
parts.append(B("window_frame", (WX0, FY - 0.05, WZ0 + 0.03), (WX1, FY - 0.02, WZ1 - 0.03), MAT["door"]))
mx, mz = (WX0 + WX1) / 2, (WZ0 + WZ1) / 2 - 0.05
for i, (a, b) in enumerate(((WX0 + 0.08, mx - 0.03), (mx + 0.03, WX1 - 0.08))):
    parts.append(B(f"pane_up{i}", (a, FY - 0.06, mz + 0.03), (b, FY - 0.04, WZ1 - 0.1), MAT["glass"]))
    parts.append(B(f"pane_lo{i}", (a, FY - 0.06, WZ0 + 0.12), (b, FY - 0.04, mz - 0.03), MAT["glass_deep"]))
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
kit.set_material(deck, MAT["deck_back"], kit.faces_where(deck, lambda c, nn: nn.z > 0.3 and c.y > RIDGE_Y))
parts.append(deck)
# the gable walls under the roof's ends
bm = bmesh.new()
gp = [(Y0 + 0.05, EAVE - 0.01), (RIDGE_Y, RIDGE_Z - 0.12), (Y1 - 0.05, EAVE - 0.01)]
for gx in (X0 + 0.05, X1 - 0.05):
    vs = [bm.verts.new((gx, y, z)) for y, z in gp]
    bm.faces.new(vs if gx > 0 else list(reversed(vs)))
gable = kit.from_bmesh("gable", bm, MAT["wall"])
kit._fix_normals(gable)
for p in gable.data.polygons:                  # outward: away from the middle
    if (p.normal.x > 0) != (p.center.x > 0):
        p.flip()
parts.append(gable)
parts.append(B("fascia", (RX0, YF - 0.03, EAVE - 0.16), (RX1, YF + 0.02, EAVE - 0.08), MAT["navy"]))


def tiles(front):
    """Staggered courses of tiles, half a tile wide, each a thin slab tilted a little steeper
    than the roof so its lower edge stands proud; the left edge of each in light tan."""
    pitch = PITCH if front else BACK_PITCH
    run = (RIDGE_Y - YF) if front else (YB - RIDGE_Y)
    length = run / math.cos(pitch)
    course = 0.25
    k = max(1, round(length / course))
    course = length / k
    w = 0.5
    out = []
    for c in range(k):
        s0 = c * course                       # distance up the slope from the eave
        stagger = (c % 2) * 0.25
        x = RX0 - stagger
        while x < RX1 - 1e-3:
            xa, xb = max(x, RX0), min(x + w, RX1)
            if xb - xa > 0.05:
                t = kit.box_minmax("t", (xa + 0.015, 0, 0), (xb - 0.015, course - 0.02, 0.04), MAT["tile" if front else "tile_back"])
                if front:
                    kit.set_material(t, MAT["tile_edge"], kit.faces_where(t, lambda cc, nn: nn.x < -0.5))
                    edge = kit.box_minmax("te", (xa + 0.015, 0, 0.0), (xa + 0.13, course - 0.02, 0.042), MAT["tile_edge"])
                    out.append(edge)
                out.append(t)
            x += w
        yield c, s0, course, out
        out = []


roof_tiles = []
for front in (True, False):
    pitch = PITCH if front else BACK_PITCH
    for c, s0, course, objs in tiles(front):
        tilt = pitch + math.radians(9)        # a little steeper: the lower edge stands proud
        for ob in objs:
            kit.apply_transforms(ob)          # box_minmax leaves the box's centre in its location
            if front:
                rot = Matrix.Rotation(tilt, 4, "X")
                base = Vector((0, YF, EAVE)) + Vector((0, math.cos(pitch), math.sin(pitch))) * s0
            else:
                rot = Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Rotation(tilt, 4, "X")
                base = Vector((0, YB, EAVE)) + Vector((0, -math.cos(pitch), math.sin(pitch))) * s0
                ob.data.transform(Matrix.Diagonal((-1, 1, 1, 1)))   # keep x where it was after the turn
                kit._fix_normals(ob)
            ob.data.transform(rot)
            ob.location = base
            kit.apply_transforms(ob)
            roof_tiles.append(ob)
parts += roof_tiles

# the ridge: a pale yellow cap along the top, a dark line under its front edge
ridge = kit.box_minmax("ridge", (RX0, RIDGE_Y - 0.14, RIDGE_Z - 0.02), (RX1, RIDGE_Y + 0.14, RIDGE_Z + 0.07), MAT["ridge"], bevel=0.02, segments=1)
parts.append(ridge)
parts.append(B("ridge_shadow", (RX0, RIDGE_Y - 0.2, RIDGE_Z - 0.06), (RX1, RIDGE_Y - 0.12, RIDGE_Z + 0.0), MAT["shadow"]))

house = kit.join(parts, "oldale_house")
kit.export([house], "oldale_house", OUT, BLEND)
