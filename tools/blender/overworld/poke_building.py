# The Pokémon Center and the Poké Mart as seen in every Hoenn town (the General tileset's
# 4 x 4 metatile blocks: Pokémon Center 0x048-0x063, Poké Mart 0x028-0x043), built from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/poke_building.py [-- OUTDIR] [--variant pokemon_center|poke_mart] [--blend FILE]
#
# writes godot/assets/overworld/<variant>.glb (then run `make godot` to import it);
# tools/blender/interior/preview.py renders it for review (--outdoor --grid 0.5,0). The two
# share one body and differ in the roof: the Center's is red with a raised vault in the
# middle, the Mart's blue and flat. Flat colours from the GBA palette; the only image is
# the emblem on the Poké Ball disc, drawn here (nothing generated).
#
# Read off the sprite (64 x 64 px, 16 px per tile; the top row is roof the player walks behind):
#   body: an octagon, its four corners cut off diagonally (the sprite's lit corner strips),
#     light blue-grey walls (#bdcde6) on a grey footing (#83838b), with two grey lines
#     round the body: at the height of the door's top and just under the sign. The
#     sprite's dark bands under the eaves are their shadow, left to the renderer.
#   door: column 1 (X -1 .. 0), one pane of blue glass (#62acee) from top to bottom in a
#     navy frame (#414a6a), and a pale threshold.
#   sign: columns 2.5-3.5 (X 0.5 .. 1.5), a white panel with a pale rim under a little grey
#     ledge, the name in the
#     sprite's red pixel capitals ("P.C", "MART") and under it the small print as a row of
#     red dashes, 2, 1, 2, 1 and 2 px long; both raised a little, pixel for pixel.
#   roof: one colour and material throughout (red on the Center, blue on the Mart): the
#     sprite's lighter tops and darker band are the light on its shape. An eave, a steep
#     band rising from the octagon of the eaves to a rectangular top, with a groove pressed
#     in round its middle (the Poké Ball's equator, carried on round the building), and the
#     top corrugated: grooves every 4 sprite pixels running front to back, the same on both
#     buildings. The Center's top has a vault over the middle two columns, an arc of a
#     larger circle (flat-topped, its sides meeting the top at an angle), grooved the same
#     way along its curve. On the front of the band a disc with the Poké Ball
#     painted on it: a pale ball halved by a band of the roof's colour, its button ringed in
#     the roof's colour and a lighter one (orange on the Center, light blue on the Mart).
#
# Proportions are set for WorldView3D's camera (60 degrees down), like the lab's: high eaves
# (2.6) and a tall band, so that from the game camera the wall, band and top take about the
# sprite's share of the 4 tiles.
#
# Units are tiles. Origin: the middle of the 4 x 3 building rows (row 0 of the block is roof
# the player walks behind) at ground level; the front faces -Y.
#   X [-2, 2], Y [-1.5, 1.5]; the door is the block's column 1, X [-1, 0].
import math
import os
import re
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

VARIANTS = {
    # one roof colour each: the sprite's lighter top and darker band are the light, which the
    # renderer gives the roof's own shape
    "pokemon_center": dict(sign="P.C", roof="#d4504a", button_ring="#ee9473", barrel=True, back_in=0.5),
    "poke_mart": dict(sign="MART", roof="#5486c8", button_ring="#62a4de", barrel=False, back_in=1.0),
}
NAME, V = kit.variant(VARIANTS)
OUT, BLEND = kit.cli(kit.OVERWORLD_OUT)
kit.reset()

PALETTE = {
    "wall": ("#d8e4f6", 0.8),  # the sprite's #bdcde6, lighter: the walls stand upright
    "footing": ("#83838b", 0.9),
    "navy": ("#414a6a", 0.6),
    "glass": ("#62acee", 0.12),
    "inside": (kit.DOOR_INSIDE, 0.9),  # the dark behind the open door
    "pale": ("#dee6ee", 0.6),
    "white": ("#ffffff", 0.5),
    "lettering": ("#cd4152", 0.5),
    "roof": (V["roof"], 0.45),
}
MAT = {k: kit.glass(c) if k == "glass" else kit.material(k, base=c, rough=r) for k, (c, r) in PALETTE.items()}

# -- dimensions -------------------------------------------------------------------------------
X0, X1, Y0, Y1 = -1.95, 1.95, -1.5, 1.0  # the footprint (front Y0); shallower than its
# three rows, so the back eave doesn't show above the block
CH = 0.5  # the corners cut off
WALL_IN = 0.07  # the walls stand this far inside the footprint
FOOT_H = 0.1
EAVE_Z, EAVE_T = 2.6, 0.07  # the eave slab: bottom and thickness
EAVE_OUT = 0.06  # ... and how far it overhangs the footprint
BAND_TOP, BAND_IN = 3.5, 0.5  # the band rises to here, this far in from the footprint
BACK_IN = V["back_in"]  # ... and this far in at the back (the Mart's top is shallow)
VAULT_W, VAULT_H = 0.95, 0.55  # half-width and rise of the Center's vault
# the corrugation: grooves pressed into the roof every 4 sprite pixels, front to back; the
# line round the band (the Poké Ball's equator, carried on round the building) is one more
GROOVE_STEP = 0.25
GROOVE_W, GROOVE_B, GROOVE_D = 0.065, 0.03, 0.03  # width at the top, at the bottom, depth


def outline(d, db=None, cut=None):
    """The footprint's outline (CCW from above) moved in by d (out, if negative), the back
    edge by db (default d); `cut` overrides the corners cut off, which otherwise keep 45
    degrees as the outline moves."""
    db = d if db is None else db
    x0, x1, y0, y1 = X0 + d, X1 - d, Y0 + d, Y1 - db
    c = max(CH - d * 0.414, 0.02) if cut is None else cut
    return [
        (x0 + c, y0),
        (x1 - c, y0),
        (x1, y0 + c),
        (x1, y1 - c),
        (x1 - c, y1),
        (x0 + c, y1),
        (x0, y1 - c),
        (x0, y0 + c),
    ]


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


def grooved(length, step=GROOVE_STEP):
    """A run of `length` with grooves every `step`, centred on it, as (s, depth) points."""
    n = int(length / step)
    if (length - (n - 1) * step) / 2 < GROOVE_W:
        n -= 1
    first = (length - (n - 1) * step) / 2
    pts = [(0.0, 0.0)]
    for k in range(n):
        c = first + k * step
        pts += [
            (c - GROOVE_W / 2, 0.0),
            (c - GROOVE_B / 2, GROOVE_D),
            (c + GROOVE_B / 2, GROOVE_D),
            (c + GROOVE_W / 2, 0.0),
        ]
    pts.append((length, 0.0))
    return pts


def extrude_profile(name, prof, y0, y1, mat, base_z):
    """A solid from a profile [(x, z)] (left to right, the top surface) run from y0 to y1,
    closed underneath at base_z: the roof's grooved deck and vault."""
    closed = prof + [(prof[-1][0], base_z), (prof[0][0], base_z)]
    bm = bmesh.new()
    f = [bm.verts.new((x, y0, z)) for x, z in closed]
    b = [bm.verts.new((x, y1, z)) for x, z in closed]
    n = len(closed)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((f[i], f[j], b[j], b[i]))
    bm.faces.new(f)
    bm.faces.new(list(reversed(b)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return kit.from_bmesh(name, bm, mat)


parts = []

# -- body ---------------------------------------------------------------------------------------
body = [
    loft("footing", [(outline(0.0), 0.0), (outline(0.0), FOOT_H)], MAT["footing"]),
    loft("wall", [(outline(WALL_IN), FOOT_H), (outline(WALL_IN), EAVE_Z)], MAT["wall"]),
]
FY = Y0 + WALL_IN  # the front wall's face
# two grey lines round the body, slim trims: one at the height of the door's top (the
# sprite's row 44), one just under the sign (row 56); both carry on diagonally across the
# cut corners in the sprite, so they run all the way round
for k, (z0, z1) in enumerate(((1.97, 2.04), (0.78, 0.85))):
    body.append(loft(f"grey_line{k}", [(outline(WALL_IN - 0.015), z0), (outline(WALL_IN - 0.015), z1)], MAT["footing"]))

# -- door: X -1 .. 0, one pane of glass in its frame, top to bottom. The doorway goes in a tile
#    deep, for the player to walk into; the pane slides right, into the wall -----------------------
DX0, DX1, DZ1 = -0.98, -0.02, 1.95
DOORWAY_D = 1.05
for solid in body:
    kit.cut(solid, (DX0, Y0 - 0.2, -0.2), (DX1, FY + DOORWAY_D, DZ1), MAT["inside"])
parts += body
parts.append(kit.box_minmax("doorway_floor", (DX0, FY, 0.0), (DX1, FY + DOORWAY_D, 0.03), MAT["footing"]))
for name, lo, hi in (
    ("jamb_l", (DX0, 0.0), (DX0 + 0.06, DZ1)),
    ("jamb_r", (DX1 - 0.06, 0.0), (DX1, DZ1)),
    ("lintel", (DX0, DZ1 - 0.06), (DX1, DZ1)),
):
    parts.append(kit.box_minmax("door_frame_" + name, (lo[0], FY - 0.02, lo[1]), (hi[0], FY + 0.1, hi[1]), MAT["navy"]))
pane = kit.box_minmax("glass", (DX0 + 0.05, FY + 0.03, 0.03), (DX1 - 0.05, FY + 0.07, DZ1 - 0.05), MAT["glass"])
leaf = kit.door_leaf([pane], "slide_right")
parts.append(kit.box_minmax("threshold", (DX0 - 0.04, FY - 0.22, 0.0), (DX1 + 0.04, FY, 0.035), MAT["pale"]))

# -- sign: X 0.5 .. 1.5 ------------------------------------------------------------------------------
# The sprite's sign is 16 x 12 px (rows 44-55): the name over rows 48-52, a blank row, then
# the small print as one row of red dashes 2, 1, 2, 1, 2 px long with 1 px gaps (row 54).
# Both are modelled pixel for pixel.
SX0, SX1, SZ0, SZ1 = 0.48, 1.52, 0.85, 1.92
PX, PZ = (SX1 - SX0) / 16, (SZ1 - SZ0) / 12  # one sprite pixel on the sign
parts.append(kit.box_minmax("sign_rim", (SX0, FY - 0.04, SZ0), (SX1, FY + 0.01, SZ1), MAT["pale"]))
parts.append(
    kit.box_minmax("sign", (SX0 + 0.04, FY - 0.055, SZ0 + 0.04), (SX1 - 0.04, FY - 0.03, SZ1 - 0.04), MAT["white"])
)
# the little grey ledge over the sign (the sprite's rows 44-46: a lit top, a grey front and
# its shadow), meeting the grey line round the body
parts.append(
    kit.box_minmax(
        "sign_ledge",
        (SX0 - 0.03, FY - 0.15, SZ1 - 0.03),
        (SX1 + 0.03, FY, SZ1 + 0.07),
        MAT["footing"],
        bevel=0.012,
        segments=2,
    )
)


def sign_z(row):
    """The height of the top of sprite row `row` on the sign."""
    return SZ1 - (row - 44) * PZ


# the name in the sprite's own pixel capitals (rows 48-52; the lighter edge pixels the GBA
# draws round them are left off, which rounds their corners), and the small print
LETTERS = {
    "P.C": ["..###......###..", ".##.##....##....", ".##.##....##....", ".####..##.##....", ".##....##..###.."],
    "MART": [".#.#..#..##..###", ".###.#.#.#.#..#.", ".#.#.#.#.#.#..#.", ".#.#.###.##...#.", ".#.#.#.#.#.#..#."],
}
SMALL_PRINT = "..##.#.##.#.##.."  # row 54


def pixel_row(name, row, pattern):
    """Red paint, a little raised, on the sign's pixels marked in pattern (runs merged)."""
    out = []
    for k, run in enumerate(re.finditer(r"#+", pattern)):
        out.append(
            kit.box_minmax(
                f"{name}{k}",
                (SX0 + run.start() * PX, FY - 0.065, sign_z(row + 1) + 0.04 * PZ),
                (SX0 + run.end() * PX, FY - 0.05, sign_z(row) - 0.04 * PZ),
                MAT["lettering"],
            )
        )
    return out


for i, pattern in enumerate(LETTERS[V["sign"]]):
    parts += pixel_row(f"letter{i}_", 48 + i, pattern)
parts += pixel_row("dash", 54, SMALL_PRINT)

# -- roof: one material throughout ------------------------------------------------------------
parts.append(loft("eave", [(outline(-EAVE_OUT), EAVE_Z), (outline(-EAVE_OUT), EAVE_Z + EAVE_T)], MAT["roof"]))
z_a = EAVE_Z + EAVE_T
CUT_EAVE = CH + EAVE_OUT * 0.414
# the band's slope, for pressing the equator groove in square to its face
BAND_RUN, BAND_RISE = BAND_IN + EAVE_OUT, BAND_TOP - z_a
SLANT = math.hypot(BAND_RUN, BAND_RISE)
NH, NV = BAND_RISE / SLANT, BAND_RUN / SLANT  # the face's normal: outwards, upwards


def band_ring(t, g=0.0):
    """The band's outline and height at t (0 at the eave, 1 at the top), pressed in by g.
    Its corners are cut at the eave and square at the top: the top is a rectangle."""
    d = BAND_IN * t - EAVE_OUT * (1 - t) + g * NH
    db = BACK_IN * t - EAVE_OUT * (1 - t) + g * NH
    return outline(d, db, cut=CUT_EAVE * (1 - t) + 0.003 * t), z_a + BAND_RISE * t - g * NV


ta, tb = GROOVE_W / 2 / SLANT, GROOVE_B / 2 / SLANT
parts.append(
    loft(
        "band",
        [
            band_ring(0),
            band_ring(0.5 - ta),
            band_ring(0.5 - tb, GROOVE_D),
            band_ring(0.5 + tb, GROOVE_D),
            band_ring(0.5 + ta),
            band_ring(1.0),
        ],
        MAT["roof"],
        cap_top=False,
    )
)

# the flat top: a rectangle inside the band's top edge, grooved front to back
dx0, dx1 = X0 + BAND_IN, X1 - BAND_IN
dy0, dy1 = Y0 + BAND_IN, Y1 - BACK_IN
deck_prof = [(dx0 + s, BAND_TOP - d) for s, d in grooved(dx1 - dx0)]
parts.append(extrude_profile("deck", deck_prof, dy0, dy1, MAT["roof"], BAND_TOP - 0.12))

if V["barrel"]:
    # the vault over the middle: an arc of a larger circle whose centre lies below the roof,
    # so its sides meet the top at an angle (the sprite's arched front is flat-topped with
    # sloping sides), run front to back and grooved like the deck along its curve
    R_V = (VAULT_W**2 + VAULT_H**2) / (2 * VAULT_H)
    ZC = VAULT_H - R_V  # the circle's centre, below the top
    A_V = math.asin(VAULT_W / R_V)  # half the arc's angle
    length = 2 * A_V * R_V

    def on_arc(s):
        """Point and outward normal at arc length s from the west foot."""
        a = -A_V + s / R_V
        nrm = Vector((math.sin(a), math.cos(a)))
        return Vector((0.0, ZC)) + nrm * R_V, nrm

    marks = grooved(length)
    spans = [(marks[1 + 4 * k][0], marks[4 + 4 * k][0]) for k in range((len(marks) - 2) // 4)]
    even = [length * i / 48 for i in range(49)]
    samples = sorted(set([s for s, _ in marks] + [e for e in even if not any(g0 <= e <= g1 for g0, g1 in spans)]))
    depth = dict(marks)
    prof = []
    for s in samples:
        p, nrm = on_arc(s)
        p = p - nrm * depth.get(s, 0.0)
        prof.append((p.x, BAND_TOP + p.y))
    vault = extrude_profile("vault", prof, dy0 - 0.02, dy1, MAT["roof"], BAND_TOP - 0.05)
    kit.smooth(vault, angle=35)
    parts.append(vault)

# -- the Poké Ball: a disc on the front of the band, the ball painted on its face -------------
b0, z0 = band_ring(0)
b1, z1 = band_ring(1)
yf0, yf1 = min(p[1] for p in b0), min(p[1] for p in b1)
tilt = math.atan2(yf1 - yf0, z1 - z0)  # the band's lean back from vertical
cy, cz = (yf0 + yf1) / 2, (z0 + z1) / 2  # on the equator
R_DISC, T_DISC = 0.52, 0.06


def emblem_texture(path, n=256, ss=4):
    """The sprite's emblem, drawn for the disc's face (sRGB): the roof's colour, and on it a
    pale ball (0.6 of the disc) halved by a band of the roof's colour, its button ringed in
    the roof's colour and a lighter one round a pale middle; a thin grey line round the ball."""
    import numpy as np

    def c(h):
        h = h.lstrip("#")
        return np.array([int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)

    m = n * ss
    yy, xx = np.mgrid[0:m, 0:m].astype(np.float32)
    u = (xx + 0.5) / m * 2 - 1
    v = (yy + 0.5) / m * 2 - 1
    r = np.hypot(u, v)
    rb = 0.6
    img = np.empty((m, m, 3), np.float32)
    img[:] = c(V["roof"])
    img[r < rb] = c("#a9b6cc")  # the line round the ball
    img[r < rb - 0.035] = c("#eef2f8")  # the ball
    img[(r < rb - 0.035) & (abs(v) < rb * 0.17)] = c(V["roof"])  # its band
    img[r < rb * 0.67] = c(V["roof"])  # the button: the roof's colour,
    img[r < rb * 0.5] = c(V["button_ring"])  # a lighter ring
    img[r < rb * 0.33] = c("#eef2f8")  # and the pale middle
    img = img.reshape(n, ss, n, ss, 3).mean((1, 3))
    im = bpy.data.images.new("emblem", n, n)
    im.pixels = np.concatenate([img, np.ones((n, n, 1), np.float32)], -1).ravel()
    im.filepath_raw = path
    im.file_format = "PNG"
    im.save()
    return path


emblem = kit.material("emblem", tex=emblem_texture(os.path.join(kit._TMP, f"{NAME}_emblem.png")), rough=0.35)
disc = kit.cylinder("disc", R_DISC, T_DISC, mat=MAT["roof"], segments=40, axis="Y")
front = kit.faces_where(disc, lambda c_, n_: n_.y < -0.9)
kit.set_material(disc, emblem, front)
kit.uv_fit(disc, axis="-Y", faces=front, rect=(-R_DISC, -R_DISC, R_DISC, R_DISC))
disc.data.transform(Matrix.Translation(Vector((0, -T_DISC / 2 - 0.005, 0))))
disc.data.transform(Matrix.Rotation(-tilt, 4, "X"))
disc.location = (0, cy, cz)
kit.apply_transforms(disc)
kit.smooth(disc, angle=30)
parts.append(disc)

building = kit.join(parts, NAME)
kit.export([building, leaf], NAME, OUT, BLEND)
