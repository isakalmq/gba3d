# The stairs in the Littleroot houses: the olive-gold wooden casing round a doorway in the
# back wall and, behind it, a stairwell going down (the 2F rooms, `stairs`) or up (the 1F
# floors, `--variant stairs_up`) to the north, built entirely from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/stairs.py
#
# writes godot/assets/interior/stairs.glb. Options after `--`: an output directory,
# `--blend FILE` to also save the scene, and `--preview-wall DIR` to write
# DIR/stairs_preview.glb instead, with a piece of the room's wall round the doorway, for
# preview.py (the real model has no wall: the room shell has the hole).
# Tested with Blender 4.5 LTS.
#
# Units are map tiles. The origin is on the room-side surface of the back wall (Y = 0;
# the room is towards -Y), at floor level, in the middle of the doorway. The room shell
# leaves a 1.4 x 2.0 hole through its 0.2-thick wall: X [-0.7, 0.7], Z [0, 2.0],
# Y [0, 0.2]. The casing sticks out of the wall by at most 0.05; the stairwell runs from
# Y = 0.2 to Y = 2.35 and down to Z = -1.55, all closed so nothing shows through. Its
# outside (the top of the ceiling, the outer faces) is near-black, like the GBA's void
# beyond the map, since the game's camera can look over the wall onto it.
#
# On the GBA the doorway is a dark slate rectangle with the top two steps showing. The
# game's ambient light would light the inside of the well as brightly as the room, so the
# darkening is baked into the well's textures: they are made here from the generated wood
# and plaster, fading to the sprite's slate (#52526b) and then near-black with depth, and
# the well's UVs run V along the depth.
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

PREVIEW = None
if "--preview-wall" in sys.argv:
    i = sys.argv.index("--preview-wall")
    PREVIEW = os.path.abspath(sys.argv[i + 1])
    del sys.argv[i:i + 2]
    os.makedirs(PREVIEW, exist_ok=True)
OUT, BLEND = kit.cli()
# stairs: down to the north (the 2F rooms); stairs_up: up to the north (the 1F floors),
# the same casing round the same hole with the steps rising into the well under a flat
# ceiling (the well stays below the wall top, where the shell's black panel starts)
NAME, V = kit.variant({"stairs": dict(up=False), "stairs_up": dict(up=True)})
UP = V["up"]

# -- dimensions ----------------------------------------------------------------------------
HW, OH, WALL_T = 0.7, 2.0, 0.2       # half-width and height of the hole, wall thickness
LINE = 0.02                           # jamb lining boards inside the hole
IW = HW - LINE                        # half-width of the well inside the lining (0.68)
CW = 0.09                             # casing width
RISE, RUN = 0.19, 0.24
SLOPE = RISE / RUN
Y1 = 0.25                             # the first step down, just behind the wall: from the
                                      # game's steep camera the stairs then drop out of sight
N = 8 if UP else 7                    # steps; the last one is the landing
Y_END = 2.3                           # far end of the well (inner face of the end wall)
Z_BOT = -0.12 if UP else -1.55        # bottom of everything
SKIN = 0.05                           # thickness of the well's walls and ceiling
STR = 0.03                            # stringer (side board) thickness
D = Y_END - WALL_T                    # depth range the well textures cover


def ceiling_z(y):
    if UP:
        return OH
    return OH if y <= Y1 else OH - SLOPE * (y - Y1)


def step_top(k):
    """Top of step k (k = 1 is the first step behind the threshold)."""
    return RISE * k if UP else -RISE * k


# -- colours (sampled from the sprite) -------------------------------------------------------
FRAME = "#b5a54a"      # casing body (the highlight #cec65a comes from the light)
STEP = "#ad8c39"       # the top steps
SLATE = "#52526b"      # the dark inside of the doorway
WALL = "#d6d6b5"       # the room's wall
BAND = "#b5b5a5"       # the wall's lower band
VOID = "#0d0d12"


# -- textures made from the generated ones -----------------------------------------------------
def _s2l(a):
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def _l2s(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)


def _load(name):
    img = bpy.data.images.load(kit.tex_path(name), check_existing=True)
    w, h = img.size
    return np.array(img.pixels[:], np.float32).reshape(h, w, 4)[..., :3]


def _save(srgb, name):
    h, w, _ = srgb.shape
    img = bpy.data.images.new(name, w, h)
    img.pixels = np.concatenate([srgb, np.ones((h, w, 1), np.float32)], -1).ravel()
    path = os.path.join(kit._TMP, name + ".jpg")
    img.filepath_raw = path
    img.file_format = "JPEG"
    img.save(quality=92)
    bpy.data.images.remove(img)
    return path


def recolour(name, target, contrast=1.0):
    """The image (linear) scaled so its mean is `target`, with optional extra contrast."""
    lin = _s2l(_load(name))
    mean = lin.mean((0, 1))
    lin = mean + (lin - mean) * contrast
    return lin * (np.array(kit.rgb(target)) / mean)


def box_down(a, n):
    """Average an (h, w, 3) image down to (n, n) (h and w multiples of n)."""
    h, w, _ = a.shape
    return a.reshape(n, h // n, n, w // n, 3).mean((1, 3))


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def well_texture(base_lin, rep, u_range, name, tw=512, th=1024, fade=(0.1, 0.62), grain_u=True):
    """A texture for the inside of the well: the base tiled every `rep` units, U across
    u_range (units) and V over the well's depth, fading to slate and then to near-black.
    grain_u turns a vertical-grain base so the grain runs along U (across the steps)."""
    n = max(16, int(round(tw * rep / (u_range[1] - u_range[0]))))
    n = 1 << int(round(math.log2(n)))
    small = box_down(base_lin, n)
    u = u_range[0] + (np.arange(tw) + 0.5) / tw * (u_range[1] - u_range[0])
    d = (np.arange(th) + 0.5) / th * D                       # depth into the well
    if grain_u:   # the base's grain runs down its rows: rows follow U
        out = small[np.ix_((u / rep * n).astype(int) % n, (d / rep * n).astype(int) % n)]
        out = out.transpose(1, 0, 2)
    else:
        out = small[np.ix_((d / rep * n).astype(int) % n, (u / rep * n).astype(int) % n)]
    s = smoothstep(fade[0], fade[1], d)[:, None, None]
    b = (1 - 0.6 * smoothstep(0.7, 2.0, d))[:, None, None]
    lin = (out * (1 - s) + np.array(kit.rgb(SLATE)) * s) * b
    return _save(_l2s(lin), name)   # rows run bottom-up, like V


frame_tex = _save(_l2s(recolour("stairs_wood.jpg", FRAME, 1.15)), "stairs_frame_wood")
# going down the steps drop out of sight at once; going up, the sprite shows three or
# four lit treads before the dark, so the wood fades later
well_wood_tex = well_texture(recolour("stairs_wood.jpg", STEP, 1.2), 0.7, (-HW, HW), "stairs_well_wood",
                             fade=(0.55, 1.6) if UP else (0.1, 0.62))
well_plaster_tex = well_texture(recolour("stairs_plaster.jpg", WALL), 1.0, (Z_BOT, OH + SKIN),
                                "stairs_well_plaster", fade=(0.05, 0.85), grain_u=False)

frame_m = kit.material("stairs_frame", tex=frame_tex, rough=0.42, bump=2.0)
well_wood_m = kit.material("stairs_well_wood", tex=well_wood_tex, rough=0.5)
well_plaster_m = kit.material("stairs_well_plaster", tex=well_plaster_tex, rough=0.9)
void_m = kit.material("stairs_void", base=VOID, rough=1.0)


# -- UVs -----------------------------------------------------------------------------------------
def uv_grain(ob, rep=0.8):
    """Wood UVs with the grain (the texture's V) along the part's longest side."""
    bpy.context.view_layer.update()
    me, mw = ob.data, ob.matrix_world
    pts = [mw @ v.co for v in me.vertices]
    ext = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
    g = max(range(3), key=lambda i: ext[i])
    uv = me.uv_layers.active or me.uv_layers.new(name="UVMap")
    rot = mw.to_3x3()
    for p in me.polygons:
        n = rot @ p.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        a, b = [i for i in range(3) if i != ax]
        if g == a:
            a, b = b, a           # V along the grain
        for li in p.loop_indices:
            co = mw @ me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (co[a] / rep, co[b] / rep)


def uv_depth(ob, kind):
    """Well UVs: V = depth into the well (Y - 0.2) / D; U across the well for faces that
    look up, down or along Y, and up the well's height for the faces that look sideways."""
    bpy.context.view_layer.update()
    me, mw = ob.data, ob.matrix_world
    uv = me.uv_layers.active or me.uv_layers.new(name="UVMap")
    rot = mw.to_3x3()
    for p in me.polygons:
        n = rot @ p.normal
        side = abs(n.x) > max(abs(n.y), abs(n.z))
        for li in p.loop_indices:
            co = mw @ me.vertices[me.loops[li].vertex_index].co
            if side:
                u = (co.z - Z_BOT) / (OH + SKIN - Z_BOT)
            else:
                u = (co.x + HW) / (2 * HW)
            v = (co.y - WALL_T) / D
            uv.data[li].uv = (min(max(u, 0.002), 0.998), min(max(v, 0.002), 0.998))


def prism_x(name, outline_yz, x0, x1, mat=None):
    """Extrude an outline drawn in the YZ plane from x0 to x1."""
    n = len(outline_yz)
    verts = [(x, y, z) for x in (x0, x1) for (y, z) in outline_yz]
    faces = [list(range(n)), list(range(2 * n - 1, n - 1, -1))]
    faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    ob = kit.from_pydata(name, verts, faces, mat)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def outer_faces_void(ob, pred):
    kit.set_material(ob, void_m, kit.faces_where(ob, pred))


# -- the casing on the room side -----------------------------------------------------------------
parts = []


def wood(ob, rep=0.8):
    uv_grain(ob, rep)
    parts.append(ob)
    return ob


Y_IN = 0.003            # backs of the casing sit just inside the wall face
for sx in (-1, 1):
    # jamb casing (the posts)
    x0, x1 = sorted((sx * HW, sx * (HW + CW)))
    wood(kit.box_minmax(f"post{sx}", (x0, -0.035, 0), (x1, Y_IN, OH + CW), frame_m, bevel=0.008))
    # plinth block at the foot, a little proud of the post (lit on top, as in the sprite)
    x0, x1 = sorted((sx * (HW - 0.005), sx * (HW + CW + 0.012)))
    wood(kit.box_minmax(f"plinth{sx}", (x0, -0.045, 0), (x1, Y_IN, 0.17), frame_m, bevel=0.007))
    # lining of the hole's side (the jamb)
    x0, x1 = sorted((sx * HW, sx * IW))
    wood(kit.box_minmax(f"jamb{sx}", (x0, -0.004, 0), (x1, WALL_T + 0.01, OH), frame_m, bevel=0.003))

# head casing over the posts, and a cap with a rounded front edge on top
wood(kit.box_minmax("head", (-HW - CW - 0.015, -0.042, OH), (HW + CW + 0.015, Y_IN, OH + CW + 0.01),
                    frame_m, bevel=0.008))
wood(kit.box_minmax("cap", (-HW - CW - 0.04, -0.05, OH + CW + 0.01), (HW + CW + 0.04, Y_IN, OH + CW + 0.045),
                    frame_m, bevel=0.012, segments=4))
# a slim bead along the inside edge of the casing (the sprite's inner highlight line)
BEAD = 0.011
for sx in (-1, 1):
    wood(kit.cylinder(f"bead{sx}", BEAD, OH - 0.17 + BEAD, (sx * (HW + BEAD * 0.6), -0.036, 0.17 + (OH - 0.17 + BEAD) / 2),
                      frame_m, segments=10))
wood(kit.cylinder("bead_head", BEAD, 2 * HW + 2.2 * BEAD, (0, -0.036, OH + BEAD * 0.6), frame_m, segments=10, axis="X"))
wood(kit.box_minmax("head_jamb", (-HW, -0.004, OH - LINE), (HW, WALL_T + 0.01, OH), frame_m, bevel=0.003))
# threshold: a low saddle across the doorway
wood(kit.box_minmax("threshold", (-HW + 0.004, -0.045, -0.02), (HW - 0.004, Y1 + 0.025, 0.015),
                    frame_m, bevel=0.008), rep=0.9)

# -- the stairwell -------------------------------------------------------------------------------
well = []


def piece(ob, kind):
    uv_depth(ob, kind)
    well.append(ob)
    return ob


# under the threshold (the top step's nosing), then the steps: solid blocks with a tread
# board on each whose rounded nosing overhangs the step below; the last is the landing
TX = IW - STR
piece(kit.box_minmax("block0", (-TX, 0.0, Z_BOT), (TX, Y1, -0.02), well_wood_m), "wood")
for k in range(1, N + 1):
    y0 = Y1 + RUN * (k - 1)
    y1 = Y1 + RUN * k if k < N else Y_END
    zt = step_top(k)
    blk = kit.box_minmax(f"block{k}", (-TX, y0, Z_BOT), (TX, y1, zt - 0.03), well_wood_m)
    piece(blk, "wood")
    # the rounded nosing overhangs the step below: towards the room going up
    ny0 = y0 - 0.025 if UP else y0
    ny1 = y1 + (0.025 if k < N and not UP else 0)
    tread = kit.box_minmax(f"tread{k}", (-TX, ny0, zt - 0.03), (TX, ny1, zt),
                           well_wood_m, bevel=0.012, segments=3)
    piece(tread, "wood")

# stringers: boards along both walls following the steps
line_h = 0.13


def stringer_outline():
    if UP:      # a board rising with the steps, a little above their nosings
        z_end = min(RISE + 0.10 + SLOPE * (Y_END - Y1), OH - 0.02)
        y_top = Y1 + (z_end - RISE - 0.10) / SLOPE
        return [(WALL_T, Z_BOT), (Y_END, Z_BOT), (Y_END, z_end), (y_top, z_end), (Y1, RISE + 0.10), (WALL_T, 0.10)]
    y_a = Y1 + (line_h - 0.10) / SLOPE - 0.0
    z_low = -RISE * N + 0.10
    y_b = Y1 + (line_h - z_low) / SLOPE
    return [(WALL_T, Z_BOT), (Y_END, Z_BOT), (Y_END, z_low), (y_b, z_low), (y_a, 0.10), (WALL_T, 0.10)]


for sx in (-1, 1):
    x0, x1 = sorted((sx * IW, sx * (IW - STR)))
    s = prism_x(f"stringer{sx}", stringer_outline(), x0, x1, well_wood_m)
    kit.add_bevel(s, 0.006, 2)
    piece(s, "wood")

# side walls, with tops following the sloping ceiling so nothing sticks up behind the wall
for sx in (-1, 1):
    x0, x1 = sorted((sx * IW, sx * (IW + SKIN)))
    out = [(WALL_T, Z_BOT), (Y_END + SKIN, Z_BOT), (Y_END + SKIN, ceiling_z(Y_END + SKIN) + SKIN),
           (Y1, OH + SKIN), (WALL_T, OH + SKIN)]
    w = prism_x(f"wall{sx}", out, x0, x1, well_plaster_m)
    piece(w, "plaster")
    outer_faces_void(w, lambda c, n, sx=sx: n.x * sx > 0.5 or n.z > 0.5 or n.z < -0.9)

# end wall and the sloping ceiling
ew = kit.box_minmax("end_wall", (-IW - SKIN, Y_END, Z_BOT), (IW + SKIN, Y_END + SKIN, ceiling_z(Y_END) + SKIN),
                    well_plaster_m)
piece(ew, "plaster")
outer_faces_void(ew, lambda c, n: n.y > 0.5 or n.z > 0.5 or n.z < -0.9)
ce = prism_x("ceiling", [(WALL_T, OH), (Y1, OH), (Y_END + SKIN, ceiling_z(Y_END + SKIN)),
                         (Y_END + SKIN, ceiling_z(Y_END + SKIN) + SKIN), (Y1, OH + SKIN), (WALL_T, OH + SKIN)],
             -IW - SKIN, IW + SKIN, well_plaster_m)
piece(ce, "plaster")
outer_faces_void(ce, lambda c, n: n.z > 0.3 or abs(n.x) > 0.9 or n.y > 0.9)

# a handrail on the right wall, on two brackets
RAIL_H = 0.85
rx = IW - 0.07
if UP:      # rising until it nearly meets the ceiling
    rail_z = lambda y: RAIL_H + SLOPE * (y - Y1)
    y_hi = Y1 + (OH - 0.12 - RAIL_H) / SLOPE
    rail_pts = [(rx, y, rail_z(y)) for y in (WALL_T + 0.1, y_hi)]
else:
    rail_z = lambda y: RAIL_H - SLOPE * (y - Y1)
    rail_pts = [(rx, y, rail_z(y)) for y in (WALL_T + 0.1, Y1 + RUN * (N - 1) + 0.05)]
    rail_pts.append((rx, Y_END - 0.08, rail_pts[-1][2]))
rail = kit.tube("rail", rail_pts, 0.024, well_wood_m, segments=16)
piece(rail, "wood")
for y in ((Y1 + 0.35, Y1 + 1.0) if UP else (Y1 + 0.35, Y1 + RUN * (N - 2))):
    z = rail_z(y) - 0.03
    br = kit.cylinder(f"bracket{y:.2f}", 0.008, 0.07, (IW - 0.035, y, z), well_wood_m, segments=8, axis="X")
    piece(br, "wood")

stairs = kit.join(parts + well, "stairs")

# -- preview-only wall round the doorway -----------------------------------------------------------
if PREVIEW:
    wall_m = kit.material("preview_wall", base=WALL, rough=0.9)
    band_m = kit.material("preview_band", base=BAND, rough=0.9)
    trim_m = kit.material("preview_trim", base="#ffffff", rough=0.6)
    bits = []
    for x0, x1 in ((-1.5, -HW), (HW, 1.5)):
        bits.append(kit.box_minmax("w", (x0, 0, 0.58), (x1, WALL_T, 2.42), wall_m))
        bits.append(kit.box_minmax("b", (x0, 0, 0), (x1, WALL_T, 0.58), band_m))
        bits.append(kit.box_minmax("t", (x0, -0.02, 2.42), (x1, WALL_T, 2.5), trim_m))
    bits.append(kit.box_minmax("w", (-HW, 0, OH), (HW, WALL_T, 2.42), wall_m))
    bits.append(kit.box_minmax("t", (-HW, -0.02, 2.42), (HW, WALL_T, 2.5), trim_m))
    wall = kit.join(bits, "preview_wall")
    kit.export([stairs, wall], NAME + "_preview", out=PREVIEW, blend=BLEND or "")
else:
    kit.export([stairs], NAME, out=OUT, blend=BLEND or "")
