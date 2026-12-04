# The windows on the back wall of the Littleroot houses' ground floors (three in each:
# LittlerootTown_BrendansHouse_1F over columns 2, 5 and 6, May's the mirror image), built
# from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/window.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/window.glb. Tested with Blender 4.5 LTS. Variants
# (--variant): window_valance (LAYOUT_HOUSE1's window: a yellow pleated valance in scalloped
# tabs under a white rail) and window_curtains (LAYOUT_HOUSE2's: peach curtains on a
# terracotta rod, tied back at the sides, a white sheer gathered up between them).
#
# The sprite (15 x 11 px): a slate outline, light-blue glass shaded darker along the top
# and left (the frame's shadow), a slate glazing bar a little left of the middle where two
# sliding sashes overlap, the bottom rail of the left sash showing low on the glass,
# white streaks of reflection in the lower right, and a white line under and right of it
# (light on the sill). Here: a slate aluminium frame standing a little proud of the wall,
# two sliding sashes one behind the other, sky-blue glass with the reflection drawn into
# its texture (made here, no image generation), and a white sill.
#
# Units are tiles. Origin: on the wall's surface (local Y = 0; the window stands out
# towards -Y), at floor level, centred under the window, which is 0.94 wide and 0.72
# tall, centred 1.45 up (the sprite's place on the 2.5-high wall).
import math
import os
import sys

import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

NAME, V = kit.variant({
    "window": dict(dressing=None),
    # the shared houses' windows (LAYOUT_HOUSE1 / HOUSE2 column 5): the same window dressed
    "window_valance": dict(dressing="valance"),     # HOUSE1: a yellow pleated valance, white rail
    "window_curtains": dict(dressing="curtains"),   # HOUSE2: peach curtains tied back, a sheer
})
OUT, BLEND = kit.cli()
kit.reset()

W, H = 0.94, 0.72          # outside of the frame: landscape, as the sprite's 15 x 11 px
ZC = 1.45                  # centre height
F = 0.045                  # frame width
FD = 0.05                  # how far the frame stands out of the wall
SASH = 0.03                # sash frame width
SPLIT = -0.06              # where the sashes meet (left of the middle, as in the sprite)
SILL = (W + 0.08, 0.07, 0.03)

SLATE = "#52526b"
GLASS = "#8cbdf7"
GLASS_DARK = "#6b94c6"
LIGHT = "#bddeff"


def glass_texture():
    """Sky-blue glass: darker towards the top and left (the frame's shadow, as the sprite
    shades it) and two diagonal streaks of reflection towards the lower right."""
    n = 256
    v, u = np.mgrid[0:n, 0:n] / (n - 1)          # v = 0 at the bottom row (Blender's rows run up)
    lin = lambda c: np.array(kit.rgb(c), np.float32)
    shade = np.clip(1.15 - np.minimum(u / 0.16, (1 - v) / 0.24), 0, 1) ** 1.5   # near left / top
    img = lin(GLASS) * (1 - shade[..., None]) + lin(GLASS_DARK) * shade[..., None]
    d = u - v                                      # diagonals: lower right is d > 0
    for c, w in ((0.40, 0.08), (0.62, 0.04)):
        k = np.clip(1 - np.abs(d - c) / w, 0, 1) ** 0.6
        img = img * (1 - k[..., None]) + lin(LIGHT) * k[..., None]
    img = np.where(img <= 0.0031308, img * 12.92, 1.055 * np.clip(img, 0, 1) ** (1 / 2.4) - 0.055)
    im = bpy.data.images.new("window_glass", n, n)
    im.pixels = np.concatenate([img, np.ones((n, n, 1), np.float32)], -1).ravel()
    path = os.path.join(kit._TMP, "window_glass.jpg")
    im.filepath_raw = path
    im.file_format = "JPEG"
    im.save(quality=92)
    return path


frame_m = kit.material("window_frame", SLATE, rough=0.35, metal=0.3)
glass_m = kit.material("window_glass", tex=glass_texture(), rough=0.22)
sill_m = kit.material("window_sill", "#f4f4ee", rough=0.4)

x0, x1, z0, z1 = -W / 2, W / 2, ZC - H / 2, ZC + H / 2
parts = []
# the outer frame: four bars standing out of the wall, with softened edges
for name, lo, hi in [("top", (x0, -FD, z1 - F), (x1, 0, z1)),
                     ("bottom", (x0, -FD, z0), (x1, 0, z0 + F)),
                     ("left", (x0, -FD, z0 + F), (x0 + F, 0, z1 - F)),
                     ("right", (x1 - F, -FD, z0 + F), (x1, 0, z1 - F))]:
    parts.append(kit.box_minmax(name, lo, hi, frame_m, bevel=0.008, segments=2))

# two sashes: the left one at the front, the right one behind, overlapping at SPLIT
ix0, ix1, iz0, iz1 = x0 + F, x1 - F, z0 + F, z1 - F
for name, a, b, y in (("sash_l", ix0, SPLIT + SASH / 2, -0.034), ("sash_r", SPLIT - SASH / 2, ix1, -0.018)):
    t = 0.012
    for bn, lo, hi in [("t", (a, y - t, iz1 - SASH), (b, y + t, iz1)),
                       ("b", (a, y - t, iz0), (b, y + t, iz0 + SASH * (1.6 if name == "sash_l" else 1))),
                       ("l", (a, y - t, iz0), (a + SASH, y + t, iz1)),
                       ("r", (b - SASH, y - t, iz0), (b, y + t, iz1))]:
        parts.append(kit.box_minmax(name + bn, lo, hi, frame_m, bevel=0.004, segments=1))
    pane = kit.box_minmax(name + "_glass", (a + SASH, y - 0.003, iz0 + SASH), (b - SASH, y + 0.003, iz1 - SASH), glass_m)
    # one texture across the whole window, so the streaks run on from pane to pane
    kit.apply_transforms(pane)          # uv_fit works in the mesh's own coordinates
    kit.uv_fit(pane, "-Y", rect=(ix0, iz0, ix1, iz1))
    parts.append(pane)

# the white sill
parts.append(kit.box_minmax("sill", (-SILL[0] / 2, -SILL[1], z0 - SILL[2]), (SILL[0] / 2, 0, z0 + 0.002),
                            sill_m, bevel=0.01, segments=2))



# -- dressings ---------------------------------------------------------------------------------
def fabric(name, nu, nv, point, mat):
    """A pleated cloth surface facing -Y: point(u, v) for u, v in 0..1 (u across, v down)
    gives each vertex; a grid of nu x nv quads, smooth shaded."""
    bm = bmesh.new()
    vs = [[bm.verts.new(point(i / nu, j / nv)) for i in range(nu + 1)] for j in range(nv + 1)]
    for j in range(nv):
        for i in range(nu):
            bm.faces.new((vs[j][i], vs[j + 1][i], vs[j + 1][i + 1], vs[j][i + 1]))
    bm.normal_update()
    for f in bm.faces:                      # face the room (-Y)
        if f.normal.y > 0:
            f.normal_flip()
    ob = kit.from_bmesh(name, bm, mat)
    kit.smooth(ob, angle=80)
    return ob


if V["dressing"] == "valance":
    # HOUSE1's sprite: a white rail along the top and under it a yellow valance (#ded552) in
    # four scalloped tabs, grey fold lines between them, over the top of the window
    yellow = kit.material("valance", "#ded552", rough=0.8, double_sided=True)
    rail_m = kit.material("valance_rail", "#f6f6f2", rough=0.4)
    VW, VT, VB, TABS = W + 0.1, z1 + 0.07, z1 - 0.16, 4
    parts.append(kit.box_minmax("rail", (-VW / 2 - 0.02, -0.1, VT), (VW / 2 + 0.02, 0, VT + 0.045), rail_m,
                                bevel=0.01, segments=2))

    def valance(u, v):
        x = -VW / 2 + VW * u
        t = (u * TABS) % 1.0                                   # across one tab
        hem = VB - 0.05 * math.sqrt(max(0.0, 1 - (2 * t - 1) ** 2))   # each tab's rounded hem
        z = VT - (VT - hem) * v
        y = -0.075 - 0.022 * math.cos(2 * math.pi * u * TABS * 2)    # two soft pleats a tab
        return (x, y, z)

    parts.append(fabric("valance", TABS * 16, 4, valance, yellow))

elif V["dressing"] == "curtains":
    # HOUSE2's sprite: a terracotta rod (#de835a) along the top; peach curtains (#ffcd8b) at
    # each side, narrow where a tieback holds them and wider again below, hanging past the
    # sill; between them a white sheer, gathered up in the middle so a triangle of glass
    # shows at the bottom (light blue) and a slit at the top
    peach = kit.material("curtain", "#ffcd8b", rough=0.85, double_sided=True)
    sheer = kit.material("sheer", "#f6f6f2", rough=0.8, double_sided=True)
    rod_m = kit.material("curtain_rod", "#de835a", rough=0.5)
    CT, CB = z1 + 0.06, z0 - 0.14                              # top and bottom of the curtains
    ZT = z0 + 0.22                                             # the tiebacks
    parts.append(kit.box_minmax("rod", (-W / 2 - 0.12, -0.11, CT), (W / 2 + 0.12, -0.02, CT + 0.05), rod_m,
                                bevel=0.012, segments=2))

    def inner(z):
        """How far in from the outside a curtain reaches at height z: wide at the top,
        pulled in at the tieback, flaring below it."""
        if z >= ZT:
            return 0.12 + 0.2 * ((z - ZT) / (CT - ZT)) ** 0.8
        return 0.12 + 0.12 * ((ZT - z) / (ZT - CB)) ** 0.7

    for sx in (-1, 1):
        def curtain(u, v, sx=sx):
            z = CT - (CT - CB) * v
            outer = W / 2 + 0.08
            x = sx * (outer - (outer - (W / 2 + 0.08 - inner(z))) * u)
            folds = 0.03 * math.cos(2 * math.pi * u * 3) * (0.4 + 0.6 * abs(z - ZT) / (CT - ZT))
            return (x, -0.085 + folds, z)
        parts.append(fabric(f"curtain{sx}", 18, 14, curtain, peach))
        tx = sx * (W / 2 + 0.08 - inner(ZT) / 2)
        parts.append(kit.box_minmax(f"tieback{sx}", (tx - inner(ZT) / 2 - 0.02, -0.13, ZT - 0.025),
                                    (tx + inner(ZT) / 2 + 0.02, -0.04, ZT + 0.025), rod_m, bevel=0.012, segments=2))

    SW = W / 2 + 0.02

    def sheer_cloth(u, v):
        x = -SW + 2 * SW * u
        hem = z0 + 0.04 + 0.3 * (1 - abs(x) / SW) ** 1.3           # higher in the middle
        top = CT - 0.02
        z = top - (top - hem) * v
        gap = 0.008 * math.exp(-((x / 0.05) ** 2)) * (1 - v)         # a slit at the top middle
        y = -0.072 - 0.01 * math.cos(2 * math.pi * u * 10) + gap
        return (x, y, z)

    parts.append(fabric("sheer", 60, 10, sheer_cloth, sheer))

window = kit.join(parts, NAME)
kit.export([window], NAME, OUT, BLEND)
