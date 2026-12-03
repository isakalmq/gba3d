# The framed picture on the back wall of Brendan's room (over column 2), as a model for the
# 3D layer, built from code so it can be tweaked and rebuilt:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/picture.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/picture.glb (then run `make godot` to import it);
# tools/blender/interior/preview.py renders it for review (with --wall).
#
# The GBA sprite is a 15x10 px frame: a dark navy moulding, a mid-blue inner lip and an
# 11x6 px picture: a map of Hoenn, olive-gold land on a pale-blue sea with pink towns. Here
# that is a rounded, painted-wood moulding with a bevelled blue slip round a varnished
# poster (textures/picture_art.jpg, see its .json): an illustrated town map of Hoenn in the
# sprite's colours: the western mainland with Mt. Chimney smoking in the north and its arm
# reaching east, the islands of the eastern sea (Mossdeep, Sootopolis's crater, Ever
# Grande) and Dewford off the south-west; no text.
#
# Units are tiles. The origin is on the wall's surface (local Y = 0; the picture sticks out
# towards -Y, at most DEPTH), at floor level, centred in X; the picture's middle hangs at
# Z = CENTRE_Z.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402

import kit  # noqa: E402

W, H = 1.0, 0.66          # outer size of the frame (the sprite's 15:10)
BAND = 0.126              # frame width all round: leaves an 11:6 opening, as in the sprite
CENTRE_Z = 1.6
NAVY, BLUE = "#52526b", "#6b94c6"

# Cross-section of the frame, from the wall at the outer edge inwards: (inset from the
# outer edge, distance out from the wall, material of the segment ending at this point).
# A rounded navy moulding, a small step, then a blue slip sloping down to the glass.
PROFILE = [
    (0.000, 0.000, None),
    (0.000, 0.030, "navy"),
    (0.004, 0.042, "navy"),
    (0.012, 0.050, "navy"),
    (0.024, 0.055, "navy"),
    (0.038, 0.056, "navy"),
    (0.050, 0.053, "navy"),
    (0.060, 0.046, "navy"),
    (0.066, 0.038, "navy"),
    (0.068, 0.033, "navy"),
    (0.070, 0.030, "blue"),
    (0.074, 0.031, "blue"),
    (0.090, 0.027, "blue"),
    (0.110, 0.021, "blue"),
    (0.120, 0.016, "blue"),
    (BAND, 0.012, "blue"),
    (BAND, 0.010, "blue"),
]
DEPTH = max(h for _, h, _ in PROFILE)
CORNER_R = 0.016          # the outer corners are softly rounded (the sprite's grey corner pixels)
CORNER_SEGS = 4


def _lin_to_srgb255(v):
    v = max(v, 0.0)
    s = v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
    return s * 255.0


def tint_for(target, tex):
    """The tint that makes the (near-white, grained) texture average out at `target`."""
    img = kit.load_image(tex)
    px = np.array(img.pixels[:], dtype=np.float32).reshape(-1, 4)[:, :3]
    lin = np.where(px <= 0.04045, px / 12.92, ((px + 0.055) / 1.055) ** 2.4)
    mean = lin.mean(axis=0)
    return tuple(_lin_to_srgb255(t / m) for t, m in zip(kit.rgb(target), mean))


def frame_and_art(mats):
    """One closed mesh: rounded-rectangle rings of the profile joined by quads (mitred at
    the corners), the back closed against the wall and the painting as the innermost face."""
    rings = []
    for s, h, _ in PROFILE:
        r = max(CORNER_R - s * 0.25, 0.002)
        rings.append([(u, -h, v + CENTRE_Z) for u, v in kit.rounded_rect(W - 2 * s, H - 2 * s, r, CORNER_SEGS)])
    n = len(rings[0])
    verts = [p for ring in rings for p in ring]
    faces, fmat = [], []
    order = ["navy", "blue", "art"]
    for i in range(len(rings) - 1):
        m = order.index(PROFILE[i + 1][2])
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            faces.append((a, b, b + n, a + n))
            fmat.append(m)
    back = list(range(n))[::-1]
    art = [(len(rings) - 1) * n + k for k in range(n)]
    faces += [back, art]
    fmat += [order.index("navy"), order.index("art")]
    ob = kit.from_pydata("picture", verts, faces)
    kit._fix_normals(ob)
    for m in mats:
        ob.data.materials.append(m)
    for p, mi in zip(ob.data.polygons, fmat):
        p.material_index = mi
    return ob, len(faces) - 1, len(faces) - 2


def frame_uvs(ob, art_face, scale=0.6):
    """Wood grain along each rail: horizontal on the top and bottom rails, vertical on the
    sides (split at the mitres); the painting fills the 0..1 square."""
    me = ob.data
    uv = me.uv_layers.new(name="UVMap")
    for p in me.polygons:
        if p.index == art_face:
            continue
        c = p.center
        side = (W / 2 - abs(c.x)) < (H / 2 - abs(c.z - CENTRE_Z))
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if side:
                uv.data[li].uv = ((co.z - co.y) / scale, (co.x + 0.37) / scale)
            else:
                uv.data[li].uv = ((co.x + 0.21) / scale, (co.z - co.y) / scale)
    kit.uv_fit(ob, axis="-Y", faces={art_face})


def main():
    kit.reset()
    navy = kit.material("frame_navy", tex="picture_wood.jpg", tint=tint_for(NAVY, "picture_wood.jpg"),
                        bump=1.2, rough=0.38)
    blue = kit.material("frame_blue", tex="picture_wood.jpg", tint=tint_for(BLUE, "picture_wood.jpg"),
                        bump=0.8, rough=0.42)
    # satin varnish: a glassy gloss would mirror the room and darken the picture from the
    # game camera, which looks down on it
    art = kit.material("painting", tex="picture_art.jpg", rough=0.55)
    ob, art_face, _ = frame_and_art([navy, blue, art])
    frame_uvs(ob, art_face)
    kit.smooth(ob, angle=35)
    kit.export([ob], "picture")


main()
