# The metal signboard of Emerald's General tileset (metatile 0x003): the sign that stands
# by Professor Birch's lab and beside every house door in Littleroot, and in most towns,
# as a model for the 3D layer, built from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/sign.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/sign.glb (then run `make godot` to import it);
# tools/blender/interior/preview.py renders it for review (use --outdoor). Conventions are
# in tools/blender/interior/README.md. World3D draws every sign of a map as one MultiMesh
# and takes the first mesh in the GLB, so everything is joined into ONE object (one
# surface per material).
#
# Read off the sprite (16 x 16 px; A grey #84848c, B navy #424a6b, C white, D lavender
# #bdcee7, E dark #63637b, F lavender shade #9cb5de, G light blue #63a5de, H blue #4a73ad,
# I light lavender #dee7ef, J red #ce4252, K orange #ef9473):
#
#   AAAAAAAAAAAAAAAA   grey top, white highlight under it
#   BCCCCCCCCCCCCCCB
#   BDDDDDDDDDDDDDDB   the frame's face, lavender, edged in navy
#   BDDDEEEEEEEEDDDB   the window's arch, outlined dark; it runs on down as the navy
#   BDDEFFFFFFFFEDDB   lines at x = 2 and 13 and closes along row 12
#   BDEFFGHHHHGFFEDB   the emblem: a blue upside-down U, 8 x 3 px, flat on top with
#   BDEDHHDDDDHHDEDB   rounded (light-blue) shoulders, a dot and a short dash at its
#   BIBDHDHDHHDHDBIB   foot inside it
#   BIBDDDDDDDDDDBIB
#   BIBDJJKJKJJKDBIB   a line of red and orange dashes: writing
#   BIBDDDDDDDDDDBIB
#   BDBFFFFFFFFFFBDB
#   BDBBBBBBBBBBBBDB   navy under the panel
#   BDBAAAAAAAAAABDB   grey between the legs; each leg navy | lavender | navy, the
#   BDBAAAAAAAAAABDB   frame's sides running on down to the ground
#   EBEAAAAAAAAAAEBE
#
# Here: a navy steel frame clad on the front with a lavender plate shaped like a gate, with
# an arch-topped window; the panel sits a little behind the plate, so the navy shows round
# it as the sprite's outline. The emblem and the writing are raised shapes on the panel (the
# emblem's upper edges catch the sun, as the sprite's light-blue shoulders). The grey top is
# a cap rail over a lavender moulding whose face slopes up towards World3D's camera and sun,
# so it renders as the light line under the grey. The grey band is a plate set back between
# the legs: the sign's base reads solid, as in the sprite. The legs stand upright and the
# frame bends back above them, so the board leans back LEAN degrees and its face reads from
# World3D's camera (60 degrees down). The back is plain navy.
#
# Units are tiles. Origin: the middle of the tile at ground level (the footprint, legs and
# leaning board, is centred on it); the front faces -Y.
#   legs z 0 .. Z_KNEE (0.30); board z 0.30 .. TOP (0.95), 0.80 wide (0.82 with the cap),
#   0.69 long along its face, about 0.09 thick
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
from mathutils import Matrix  # noqa: E402

import kit  # noqa: E402

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)

# -- dimensions ---------------------------------------------------------------------------
LEAN = math.radians(20)     # the board leans back this much above the legs
Z_KNEE = 0.30               # where the legs end and the board starts
TOP = 0.95                  # top of the cap rail
T = 0.07                    # depth of the navy frame
W = 0.40                    # half the frame's width
LEG = 0.15                  # width of a leg / side of the frame (the sprite's 3 px)
CLAD = 0.012                # thickness of the lavender cladding
EDGE = 0.025                # navy left showing outside the cladding
OUTLINE = 0.03              # navy left showing round the panel (the window's outline)
CAP_H = 0.035               # height of the cap rail
CAP_FRONT = -0.016          # its front: over the moulding below it, like a cornice
LIP = (0.032, 0.038)        # the highlight moulding under the cap: how far it stands out, how tall
Y_KNEE = -0.145             # front of the legs (the board leans back from here)

WIN = W - LEG + OUTLINE     # half width of the window in the cladding (0.28)
L = (TOP - Z_KNEE + CAP_FRONT * math.sin(LEAN)) / math.cos(LEAN) - CAP_H   # board length along its face
V_WIN = L - 0.085           # top of the window
PANEL = (W - LEG, 0.05, V_WIN - OUTLINE)    # half width, bottom, top of the panel

# -- materials: the sprite's palette --------------------------------------------------------
navy = kit.material("sign_navy", "#424a6b", rough=0.4)
lavender = kit.material("sign_lavender", "#bdcee7", rough=0.36)
grey = kit.material("sign_grey", "#84848c", rough=0.32)
blue = kit.material("sign_blue", "#4a73ad", rough=0.34)
red = kit.material("sign_red", "#ce4252", rough=0.4)
orange = kit.material("sign_orange", "#ef9473", rough=0.4)


# -- helpers ----------------------------------------------------------------------------------
def board(ob):
    """Move a part modelled upright (x across, y = depth into the board from the frame's
    front, z = up the board from its bottom edge) onto the leaning board."""
    m = Matrix.Translation((0, Y_KNEE, Z_KNEE)) @ Matrix.Rotation(-LEAN, 4, "X")
    ob.matrix_basis = m @ ob.matrix_basis
    return ob


def arch_rect(hw, v0, v1, rx, ry, seg=5):
    """Counter-clockwise outline of a rectangle (half width hw, from v0 up to v1) whose top
    corners are rounded (elliptical, rx x ry) and bottom corners square."""
    pts = [(-hw, v0), (hw, v0)]
    for cx, a0 in ((hw - rx, 0), (-hw + rx, 90)):
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append((cx + rx * math.cos(a), v1 - ry + ry * math.sin(a)))
    return pts


def band(outer, inner):
    """The counter-clockwise outline of an upside-down U: `outer` with the arch_rect `inner`
    cut out of it from below (both from arch_rect, or with their two bottom corners first)."""
    return [outer[0], inner[0]] + inner[2:][::-1] + [inner[1], outer[1]] + outer[2:]


def across(name, profile, x0, x1, mat, bevel=0.0, segments=2):
    """A side profile (u = y, v = z, counter-clockwise as seen from +X) extruded across
    from x0 to x1."""
    ob = kit.extrude(name, profile, x1 - x0, plane="XZ", mat=mat)
    ob.rotation_euler = (0, 0, math.pi / 2)
    ob.location = ((x0 + x1) / 2, 0, 0)
    if bevel:
        kit.add_bevel(ob, bevel, segments)
    return ob


def area(pts):
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))


def slab(name, outline, d0, d1, mat, bevel=0.0, segments=2):
    """An outline (drawn on the board's face, x across, z up) extruded from depth d0 to d1."""
    assert area(outline) > 0, name
    ob = kit.extrude(name, outline, d1 - d0, plane="XZ", loc=(0, (d0 + d1) / 2, 0), mat=mat,
                     bevel=bevel, segments=segments)
    return board(ob)


parts = []

# -- navy frame: two sides that are the legs and, bent back at the knee, the board's sides ---
t2 = math.tan(LEAN / 2)
top_f = (Y_KNEE + L * math.sin(LEAN), Z_KNEE + L * math.cos(LEAN))
side = [(Y_KNEE, 0.0), (Y_KNEE + T, 0.0), (Y_KNEE + T, Z_KNEE - T * t2),
        (top_f[0] + T * math.cos(LEAN), top_f[1] - T * math.sin(LEAN)), top_f, (Y_KNEE, Z_KNEE)]
for sx in (-1, 1):
    x0, x1 = sorted((sx * (W - LEG), sx * W))
    parts.append(across("frame_side", side, x0, x1, navy, bevel=0.008))
# the board between the sides: its front shows as the outline round the panel and the
# navy band along the bottom; its back is the sign's plain back
parts.append(board(kit.box_minmax("frame_board", (-(W - LEG) - 0.006, 0, 0), (W - LEG + 0.006, T, L),
                                  navy, bevel=0.005, segments=2)))
# feet: small navy pads the legs stand on
for sx in (-1, 1):
    x0, x1 = sorted((sx * (W - LEG - 0.008), sx * (W + 0.008)))
    parts.append(kit.box_minmax("foot", (x0, Y_KNEE - 0.022, 0), (x1, Y_KNEE + T + 0.014, 0.024),
                                navy, bevel=0.008, segments=1))

# -- grey: the cap rail on top, and the plate set back between the legs -----------------------
parts.append(board(kit.box_minmax("cap", (-W - 0.01, CAP_FRONT, L - 0.002), (W + 0.01, T + 0.01, L + CAP_H),
                                  grey, bevel=0.01, segments=2)))
z_plate = Z_KNEE - 0.003
parts.append(kit.box_minmax("plate", (-(W - LEG) - 0.01, Y_KNEE + 0.02, 0.0),
                            (W - LEG + 0.01, Y_KNEE + 0.04, z_plate), grey, bevel=0.004, segments=1))

# -- lavender cladding: a gate-shaped plate with an arch-topped window, and on the legs ------
WC = W - EDGE
win = arch_rect(WIN, 0.0, V_WIN, 0.11, 0.13, seg=5)
clad = band([(-WC, 0.0), (WC, 0.0), (WC, L - LIP[1]), (-WC, L - LIP[1])], win)
parts.append(slab("cladding", clad, -CLAD, 0.0, lavender, bevel=0.004, segments=1))
# the sprite's white line under the grey top: a moulding along the top of the cladding whose
# face slopes back 40 degrees from the board's, so it faces World3D's camera and sun (about
# 60 degrees up) and catches the light; it renders much lighter than the face below
lip = [(-LIP[0], L - LIP[1]), (0.0, L - LIP[1]), (0.0, L + 0.004), (-0.006, L + 0.004),
       (-LIP[0], L - LIP[1] + 0.008)]          # its top tucks into the cap
parts.append(board(across("lip", lip, -WC, WC, lavender, bevel=0.003, segments=1)))
for sx in (-1, 1):
    x0, x1 = sorted((sx * WIN, sx * WC))
    parts.append(kit.box_minmax("leg_clad", (x0, Y_KNEE - CLAD, 0.024), (x1, Y_KNEE, Z_KNEE + 0.004),
                                lavender))

# -- the panel, a little behind the cladding so the navy shows round it ------------------------
PW, P0, P1 = PANEL
parts.append(slab("panel", arch_rect(PW, P0, P1, 0.08, 0.1, seg=5), -CLAD / 2, 0.0, lavender,
                  bevel=0.003, segments=1))
FACE = -CLAD / 2            # depth of the panel's face

# rows of the sprite's field (rows 4..11) on the panel, from the top
ROW = (P1 - P0) / 8


def row(r):
    """(bottom, top) of sprite row r (4..11) on the panel."""
    top = P1 - (r - 4) * ROW
    return top - ROW, top


# -- the emblem: a blue arch (an upside-down U, rounded shoulders) with a dot and a dash at its
#    foot inside it; rows 5-7, columns 4-11 ------------------------------------------------------
E_BASE, E_TOP = row(7)[0] + 0.006, row(5)[1] - 0.004
outer = arch_rect(0.195, E_BASE, E_TOP, 0.085, 0.085, seg=5)
inner = arch_rect(0.145, E_BASE, E_TOP - 0.056, 0.045, 0.05, seg=4)
# raised enough that its upper edges catch the sun, as the sprite's light-blue shoulders
parts.append(slab("emblem", band(outer, inner), FACE - 0.016, FACE + 0.002, blue, bevel=0.005,
                  segments=1))
mb, mt = E_BASE, E_BASE + 0.04
for x0, x1 in ((-0.098, -0.052), (0.0, 0.098)):
    parts.append(board(kit.box_minmax("mark", (x0, FACE - 0.007, mb), (x1, FACE + 0.002, mt), blue)))

# -- the writing: red and orange dashes along row 9 (red red orange red orange red red orange) --
wb, wt = row(9)
wm = (wb + wt) / 2
GAP = 0.008
for x0, x1, m in ((-0.20, -0.10, red), (-0.10, -0.05, orange), (-0.05, 0.0, red),
                  (0.0, 0.05, orange), (0.05, 0.15, red), (0.15, 0.20, orange)):
    parts.append(board(kit.box_minmax("dash", (x0 + GAP / 2, FACE - 0.007, wm - 0.027),
                                      (x1 - GAP / 2, FACE + 0.002, wm + 0.027), m)))

sign = kit.join(parts, "sign")
kit.apply_transforms(sign)          # the join keeps the first part's turn; bake it into the mesh
kit.export([sign], "sign", out, blend)
