# The windows on the back wall of the Littleroot houses' ground floors (three in each:
# LittlerootTown_BrendansHouse_1F over columns 2, 5 and 6, May's the mirror image), built
# from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/window.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/window.glb. Tested with Blender 4.5 LTS.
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
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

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

window = kit.join(parts, "window")
kit.export([window], "window", OUT, BLEND)
