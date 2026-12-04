# The Pokémon Gym's roadside sign in Petalburg City (metatiles 130/131, next to the path),
# built from code:
#
#   blender -b --factory-startup -P tools/blender/town/gym_sign.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/town/gym_sign.glb. tools/blender/interior/preview.py renders it for
# review (use --ground '#6eae56'). Conventions are in tools/blender/town/README.md.
#
# Read off the sprite (15 x 24 px): a light grey-white plaque with chamfered corners (white
# top edge, light blue shading along the bottom, a dark outline), a big round Poké Ball
# emblem in its upper part (a dark slate ring that is cut by the light equator on both sides,
# a light ring inside it and a dark button in the middle), the red letters GYM under it, and
# a short dark post on a wide dark slate base with a light blue highlight down its middle.
#
# Footprint 0.8 x 0.3 (plaque 0.8 wide x 0.15 thick, base 0.52 wide), 1.5 tall. Origin: the
# middle of the tile at ground level; the plaque faces -Y.
#   base    z 0 .. 0.07   slate disc (12 sides)
#   post    z 0.07 .. 0.5 dark #414a6a with a light highlight strip, a slate collar under the plaque
#   plaque  z 0.5 .. 1.5  rounded slab, edges #bdcde6, plain #dee6ee back; the front face is a
#                         separate material carrying the texture (emblem + lettering)
#
# The texture (205 x 256 px, drawn by code at 4x and scaled down) is made with Pillow, which
# Blender's own Python does not ship: the script runs itself with the system python3 to draw
# it (`python3 gym_sign.py --draw-texture FILE.png` does the same by hand).
import math
import os
import shutil
import subprocess
import sys
import tempfile

TEX_W, TEX_H = 205, 256           # plaque 0.8 x 1.0 -> 0.8 aspect, within the 256 px limit
PLAQUE_W, PLAQUE_H, PLAQUE_T = 0.8, 1.0, 0.15


def draw_face(path):
    """The plaque's front: face colour, lighter edge, shading, the emblem and GYM (Pillow + numpy)."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    S = 4
    W, H = TEX_W * S, TEX_H * S

    def col(h):
        return np.array([int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)], np.float32)

    FACE, SHADE, EDGE, WHITE = col("#dee6ee"), col("#bdcde6"), col("#f4f8fc"), col("#ffffff")
    SLATE, NAVY, BLUE, RED = col("#62627b"), col("#414a6a"), col("#9cb4de"), col("#cd4152")

    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    img = np.empty((H, W, 3), np.float32)
    img[:] = FACE
    # a gentle shading towards the bottom, and the light blue strip along it like the sprite's
    t = np.clip((yy / H - 0.55) / 0.45, 0, 1)[..., None]
    img = img * (1 - 0.35 * t) + SHADE * (0.35 * t)
    img[yy > 0.935 * H] = SHADE
    # the lighter edge: white along the top, a thin pale border around the rest
    bw = 0.030 * W
    border = (xx < bw) | (xx > W - bw) | (yy < bw) | (yy > H - bw)
    img[border] = EDGE
    img[yy < 0.045 * H] = WHITE

    # the emblem: a Poké Ball seen face on
    cx, cy, R = 0.5 * W, 0.415 * H, 0.355 * W
    dx, dy = xx - cx, yy - cy
    rho = np.sqrt(dx * dx + dy * dy) / R
    ring = (rho >= 0.62) & (rho <= 1.0)
    band = (np.abs(dy) < 0.10 * R) & (rho > 0.48)                 # the equator cuts the ring on both sides
    img[ring & ~band] = SLATE
    img[(rho >= 0.44) & (rho < 0.52)] = SHADE                    # the lighter inner ring
    img[(rho >= 0.52) & (rho < 0.62)] = FACE
    img[rho < 0.44] = NAVY                                       # the button
    img[(rho < 0.44) & (np.abs(dy) < 0.045 * R)] = SLATE         # a hint of the Poké Ball's band across it
    img[band & (rho >= 0.62) & (rho <= 1.0)] = FACE

    # GYM: block letters, stretched wide so they stay thick and legible from the game camera
    font = ImageFont.load_default(size=300)
    sw = 14
    probe = Image.new("L", (1800, 600), 0)
    ImageDraw.Draw(probe).text((60, 40), "GYM", font=font, fill=255, stroke_width=sw)
    bb = probe.getbbox()
    glyphs = probe.crop(bb)
    gw, gh = int(0.82 * W), int(0.185 * H)
    glyphs = glyphs.resize((gw, gh), Image.LANCZOS)
    gx0, gy0 = (W - gw) // 2, int(0.74 * H)
    mask = np.zeros((H, W), np.float32)
    mask[gy0:gy0 + gh, gx0:gx0 + gw] = np.asarray(glyphs, np.float32) / 255.0
    img = img * (1 - mask[..., None]) + RED * mask[..., None]

    out = Image.fromarray(np.clip(img + 0.5, 0, 255).astype(np.uint8)).resize((TEX_W, TEX_H), Image.LANCZOS)
    out.save(path)
    return path


if "--draw-texture" in sys.argv:       # run by hand or by the Blender run below, before bpy is needed
    draw_face(sys.argv[sys.argv.index("--draw-texture") + 1])
    sys.exit(0)


def make_texture():
    path = os.path.join(tempfile.mkdtemp(prefix="gym_sign_"), "gym_sign_face.png")
    try:
        import PIL  # noqa: F401
        draw_face(path)
    except ImportError:             # Blender's Python has no Pillow: draw it with the system's
        py = shutil.which("python3") or "python3"
        subprocess.run([py, "-I", os.path.abspath(__file__), "--draw-texture", path], check=True)
    return path


sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

kit.reset()
OUT, BLEND = kit.cli(default=os.path.join(kit.ROOT, "godot", "assets", "town"))

# -- materials: the sprite's palette -------------------------------------------------------
face_m = kit.material("gym_face", tex=make_texture(), rough=0.55)
edge_m = kit.material("gym_edge", "#bdcde6", rough=0.6)
back_m = kit.material("gym_back", "#dee6ee", rough=0.6)
post_m = kit.material("gym_post", "#414a6a", rough=0.6)
slate_m = kit.material("gym_slate", "#62627b", rough=0.65)
light_m = kit.material("gym_highlight", "#9cb4de", rough=0.5)

# -- the plaque ------------------------------------------------------------------------------
PZ0 = 0.5                                  # bottom of the plaque
parts = []
plaque = kit.extrude("plaque", kit.rounded_rect(PLAQUE_W, PLAQUE_H, 0.075, segments=3), PLAQUE_T,
                     plane="XZ", loc=(0, 0, PZ0 + PLAQUE_H / 2), mat=edge_m)
kit.set_material(plaque, face_m, faces=kit.faces_where(plaque, lambda c, n: n.y < -0.5))
kit.set_material(plaque, back_m, faces=kit.faces_where(plaque, lambda c, n: n.y > 0.5))
front = kit.faces_where(plaque, lambda c, n: n.y < -0.5)
kit.uv_fit(plaque, axis="-Y", faces=front, rect=(-PLAQUE_W / 2, -PLAQUE_H / 2, PLAQUE_W / 2, PLAQUE_H / 2))
parts.append(plaque)

# -- base, post and collar -------------------------------------------------------------------
parts.append(kit.cylinder("base", 0.26, 0.07, (0, 0, 0.035), slate_m, segments=12, bevel=0.012, bevel_segments=1))
parts.append(kit.box_minmax("post", (-0.07, -0.05, 0.06), (0.07, 0.05, 0.47), post_m))
parts.append(kit.box_minmax("post_highlight", (-0.022, -0.054, 0.10), (0.022, -0.048, 0.44), light_m))
parts.append(kit.box_minmax("collar", (-0.15, -0.06, 0.42), (0.15, 0.06, PZ0 + 0.02), slate_m, bevel=0.01, segments=1))

sign = kit.join(parts, "gym_sign")
kit.export([sign], "gym_sign", OUT, BLEND)
