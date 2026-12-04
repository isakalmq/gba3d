# Petalburg City's Pokémon Center (and, through a variant, the Poké Mart: poke_mart.py
# imports this file) as a low-poly model for the 3D layer, built from code:
#
#   blender -b --factory-startup -P tools/blender/town/pokemon_center.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/town/pokemon_center.glb. tools/blender/interior/preview.py renders it
# for review (see tools/blender/town/README.md for the command line).
#
# Read off the sprite (decomp metatiles 048-04B, 050-053, 058-05B, 060-063; the Mart's are
# 030-033, 038-03B, 041-043): a light slate front with white wedges at both ends, a dark rail
# either side of the door, a dark base, a dark slate eave band, a sliding glass door in
# tile column 1 and a lettered sign on its right, under a hip roof of vertical stripes that
# has a coloured band across its lower part with the Poké Ball emblem in the middle.
#
# Footprint 4 x 3 tiles: X [-2, 2], Y [-1.5, 1.5], origin in the middle at ground level,
# the front (the door) towards -Y. The roof overhangs by 0.2 (X +-2.2, Y +-1.7).
#   walls     z 0 .. 2.3     light slate; white corner pilasters (outer corner cut off, the
#             sprite's wedges); dark base; eave band 2.0 .. 2.3; light foot strip and a dark
#             rail (z 0.62 .. 0.70, where the sprite has it: it ends under the sign) either
#             side of the door
#   door      X [-1, 0], 1.9 high, set 0.14 into the front wall: dark frame and divider
#             (sliding leaves), glass over a lighter strip, a white threshold
#   sign      X [0.7, 1.68], z 0.7 .. 1.62 (the pilasters stop it short of the brief's 1.85),
#             a white plate with red lettering and a dashed line under a dark visor
#   roof      a hip roof of stripes from the eaves (z 2.42) up to a ridge 2 long and roof_h
#             high; across the lower front slope a band (to 1.14 up the slope) with the
#             emblem; dark slate fascia, ridge, hip lines and band lines. The hips and the back
#             keep their stripes down to the eaves, as in the sprite.
#
# Materials (4): `town_palette` (every flat colour of the building, one 64 x 64 swatch sheet
# the faces are UV-mapped into, so the budget of 6 materials holds), `town_roof` (stripes),
# `town_sign` (lettering), `town_glass`. About 1.4k triangles.
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass

HERE = os.path.dirname(os.path.abspath(__file__))
# -- colours: sampled from the decomp's tiles ----------------------------------------------
PALETTE = {
    "wall": "#bdcde6", "wall_lo": "#9cb4de", "white": "#ffffff", "white2": "#dee6ee",
    "dark": "#414a6a", "slate": "#62627b",
    "red": "#cd4152", "pink": "#de6a62", "orange": "#ffbd83", "orange_m": "#ee9473",
    "blue_l": "#73bdf6", "blue_m": "#62a4de", "blue_d": "#4a73ac",
    "ring_hi": "#dee6ee", "ring_lo": "#bdcde6", "plate": "#f4f7fb",
}
GLASS = "#62aeee"
CELL = 8                                   # swatch size in px; the sheet is 8 x 8 swatches
CELLS = {k: i for i, k in enumerate(PALETTE)}


@dataclass(frozen=True)
class Variant:
    name: str                  # GLB / mesh name
    sign: str                  # lettering on the sign
    roof_h: float              # ridge height above the eaves
    stripes: tuple             # palette keys: light, mid, seam A, seam B
    band: str                  # palette key of the band across the lower roof
    band_s: float = 1.14       # band height up the front slope (slope distance from the eave)
    ball: tuple = ()           # emblem: (inner ring, centre top, centre bottom, dot, seams across the ring)


CENTER = Variant("pokemon_center", "P.C", 1.2, ("orange", "orange_m", "red", "pink"), "red",
                 ball=("red", "ring_hi", "ring_lo", "orange", "pink"))

# -- plan ------------------------------------------------------------------------------------
HX, HY, H = 2.0, 1.5, 2.3                  # walls: half extents, height
EX, EY = 2.2, 1.7                          # eaves
ZE = H + 0.12                              # top of the fascia: where the roof surface starts
FASCIA = 0.14
RL = 1.0                                   # half the ridge length
DOOR = (-1.0, 0.0)                         # X range of the opening
DOOR_H = 1.9
RECESS = 0.14                              # how far the door is set into the wall
EMB_S = 0.6                                # the emblem's centre, up the front slope from the eave
PIL_IN = 1.74                              # inner edge of the corner pilasters
STRIPE_P = 0.5                             # roof stripe period (tiles)


# -- textures: drawn by code, at most 512 px ------------------------------------------------
# Pillow is not in Blender's own Python: when it is missing the script runs itself with the
# system python3 to draw them (`python3 pokemon_center.py --draw-textures DIR '<json>'` by hand).
def hexrgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def draw_textures(folder, spec):
    """palette.png (the swatches), roof.png (one period of the stripes), sign.png (the plate)."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    # palette: 8 x 8 swatches of CELL px
    img = Image.new("RGB", (CELL * 8, CELL * 8), "#ffffff")
    d = ImageDraw.Draw(img)
    for k, i in CELLS.items():
        x, y = (i % 8) * CELL, (i // 8) * CELL
        d.rectangle([x, y, x + CELL - 1, y + CELL - 1], fill=PALETTE[k])
    img.save(os.path.join(folder, "palette.png"))

    # roof: wide light stripe, seam, narrow mid stripe, seam (one period = STRIPE_P tiles).
    # The light stripe is centred on 0.27 of the width, so u = x / P + 0.27 puts one on x = 0.
    light, mid, seam_a, seam_b = spec["stripes"]
    w = 256
    cuts = [(0.54, light), (0.06, seam_a), (0.34, mid), (0.06, seam_b)]
    row, x = [], 0
    for i, (f, k) in enumerate(cuts):
        n = round(f * w) if i < len(cuts) - 1 else w - x
        row += [hexrgb(PALETTE[k])] * n
        x += n
    Image.fromarray(np.tile(np.array(row, np.uint8)[None], (32, 1, 1))).save(os.path.join(folder, "roof.png"))

    # sign: chunky red capitals on the white plate, a dashed line under them. The lettering is
    # drawn in a mask at a large size, cropped, and stretched a little taller (the sprite's
    # capitals are taller than wide) so that it fills the plate.
    size, S = (512, 480), 2          # the plate is 0.88 x 0.82
    W, H_ = size[0] * S, size[1] * S
    red = hexrgb(PALETTE["red"])
    text = spec["sign"]
    img = Image.new("RGB", (W, H_), PALETTE["plate"])
    d = ImageDraw.Draw(img)
    fs = 300
    font = ImageFont.load_default(size=fs)
    sw = fs // 22
    mask = Image.new("L", (fs * 3 * len(text), fs * 2), 0)
    md = ImageDraw.Draw(mask)
    x, gap = fs * 0.2, fs * 0.09
    for ch in text:
        bb = md.textbbox((0, 0), ch, font=font, stroke_width=sw)
        md.text((x - bb[0], fs * 0.3), ch, font=font, fill=255, stroke_width=sw, stroke_fill=255)
        x += bb[2] - bb[0] + gap
    mask = mask.crop(mask.getbbox())
    tw = 0.84 * W if len(text) > 3 else 0.74 * W
    th = min(0.44 * H_, tw * mask.height / mask.width * 1.3)
    mask = mask.resize((int(tw), int(th)), Image.LANCZOS)
    dash_h, dash_gap = 0.065 * H_, 0.10 * H_
    top = (H_ - (th + dash_gap + dash_h)) / 2
    img.paste(Image.new("RGB", mask.size, red), (int((W - tw) / 2), int(top)), mask)
    segs = [3, 1, 3, 1, 3]                    # the dashes: long, short, long, short, long
    unit = tw * 0.76 / (sum(segs) + 0.9 * (len(segs) - 1))
    y0 = top + th + dash_gap
    x = (W - (unit * sum(segs) + unit * 0.9 * (len(segs) - 1))) / 2
    for sg in segs:
        d.rectangle([x, y0, x + unit * sg, y0 + dash_h], fill=red)
        x += unit * (sg + 0.9)
    img.resize(size, Image.LANCZOS).save(os.path.join(folder, "sign.png"))


if "--draw-textures" in sys.argv:             # the system-python run, before bpy is needed
    i = sys.argv.index("--draw-textures")
    draw_textures(sys.argv[i + 1], json.loads(sys.argv[i + 2]))
    sys.exit(0)


def make_textures(v):
    folder = tempfile.mkdtemp(prefix="town_")
    spec = {"stripes": list(v.stripes), "sign": v.sign}
    try:
        import PIL  # noqa: F401
        draw_textures(folder, spec)
    except ImportError:
        subprocess.run([shutil.which("python3") or "python3", "-I", os.path.abspath(__file__),
                        "--draw-textures", folder, json.dumps(spec)], check=True)
    return [os.path.join(folder, n) for n in ("palette.png", "roof.png", "sign.png")]


sys.path.insert(0, os.path.join(HERE, "..", "interior"))
import kit  # noqa: E402
from mathutils import Vector  # noqa: E402


# -- mesh helpers ------------------------------------------------------------------------------
def newell(pts):
    n = Vector()
    for a, b in zip(pts, pts[1:] + pts[:1]):
        n += Vector(((a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y)))
    return n


def solid(name, verts, faces, mat=None):
    """A closed convex solid: every face is turned to point away from the centre."""
    vs = [Vector(v) for v in verts]
    c = sum(vs, Vector()) / len(vs)
    out = []
    for f in faces:
        pts = [vs[i] for i in f]
        fc = sum(pts, Vector()) / len(pts)
        out.append(tuple(f) if newell(pts).dot(fc - c) >= 0 else tuple(reversed(f)))
    return kit.from_pydata(name, [tuple(v) for v in vs], out, mat)


BOX_FACES = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


def build(v=CENTER, out=None, blend=None):
    kit.reset()
    if out is None:
        out, blend = kit.cli(default=os.path.join(kit.ROOT, "godot", "assets", "town"))
    pal_png, roof_png, sign_png = make_textures(v)

    pal = kit.material("town_palette", tex=pal_png, rough=0.75)
    roof_m = kit.material("town_roof", tex=roof_png, rough=0.55)
    sign_m = kit.material("town_sign", tex=sign_png, rough=0.5)
    glass_m = kit.material("town_glass", GLASS, rough=0.18, emission=GLASS, emission_strength=0.3)

    parts = []

    def paint(ob, key):
        me = ob.data
        uv = me.uv_layers.active or me.uv_layers.new(name="UVMap")
        i = CELLS[key]
        # the centre of a texel well inside the swatch, so filtering and block compression
        # can never blend a neighbour in
        u, w = ((i % 8) * CELL + 2.5) / (CELL * 8), 1 - ((i // 8) * CELL + 2.5) / (CELL * 8)
        for d in uv.data:
            d.uv = (u, w)
        return ob

    def add(ob, key=None):
        if key:
            paint(ob, key)
        parts.append(ob)
        return ob

    def block(name, lo, hi, key, mat=None):
        return add(kit.box_minmax(name, lo, hi, mat or pal), key)

    def bar(name, p0, p1, n, w, h0, h1, key, ext=0.0):
        """A bar from p0 to p1, w wide, from h0 to h1 along n (made square to the bar)."""
        p0, p1, n = Vector(p0), Vector(p1), Vector(n)
        a = (p1 - p0).normalized()
        p0, p1 = p0 - a * ext, p1 + a * ext
        n = (n - a * n.dot(a)).normalized()
        s = a.cross(n)
        vs = [p + s * (sx * w / 2) + n * h for p in (p0, p1) for sx in (-1, 1) for h in (h0, h1)]
        return add(solid(name, vs, BOX_FACES, pal), key)

    # -- walls --------------------------------------------------------------------------------
    d0, d1 = DOOR
    fy = -HY + RECESS                                    # the back of the door recess
    block("core", (-HX, fy, 0), (HX, HY, H), "wall")
    block("front_l", (-HX, -HY, 0), (d0, fy + 0.01, H), "wall")
    block("front_r", (d1, -HY, 0), (HX, fy + 0.01, H), "wall")
    block("lintel", (d0 - 0.01, -HY, DOOR_H), (d1 + 0.01, fy + 0.01, H), "wall")
    block("base", (-HX - 0.08, -HY - 0.08, 0), (HX + 0.08, HY + 0.08, 0.07), "dark")
    block("eave_band", (-HX - 0.1, -HY - 0.1, 2.0), (HX + 0.1, HY + 0.1, H), "slate")
    block("eave_line", (-HX - 0.1, -HY - 0.1, 1.97), (HX + 0.1, HY + 0.1, 2.0), "dark")
    # light strip along the foot of the front, either side of the door
    block("foot_l", (-PIL_IN, -HY - 0.03, 0.07), (d0, -HY, 0.22), "wall_lo")
    block("foot_r", (d1, -HY - 0.03, 0.07), (PIL_IN, -HY, 0.22), "wall_lo")
    # dark rail either side of the door (it ends under the sign, as in the sprite)
    block("rail_l", (-PIL_IN, -HY - 0.04, 0.62), (d0, -HY, 0.70), "dark")
    block("rail_r", (d1, -HY - 0.04, 0.62), (PIL_IN, -HY, 0.70), "dark")

    # white wedges: a pilaster at each corner, its outer front corner cut off
    for sx in (-1, 1):
        for sy in (-1, 1):
            pts = [(PIL_IN, -1.57), (1.93, -1.57), (2.05, -1.45), (2.05, -1.0), (PIL_IN, -1.0)]
            pts = [(sx * x, sy * y) for x, y in pts]
            area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
            if area < 0:
                pts.reverse()
            add(kit.extrude("pilaster", pts, 2.0 - 0.07, plane="XY", loc=(0, 0, 0.07), mat=pal), "white")

    # -- door: dark frame, glass, a lighter strip below it, the threshold --------------------
    block("door_post_l", (d0, -HY - 0.02, 0.03), (d0 + 0.05, fy, DOOR_H), "dark")
    block("door_post_r", (d1 - 0.05, -HY - 0.02, 0.03), (d1, fy, DOOR_H), "dark")
    block("door_head", (d0, -HY - 0.02, DOOR_H - 0.07), (d1, fy, DOOR_H), "dark")
    block("door_strip", (d0 + 0.05, -HY + 0.075, 0.06), (d1 - 0.05, -HY + 0.095, 0.36), "wall_lo")
    dm = (d0 + d1) / 2
    block("door_divider", (dm - 0.015, -HY + 0.05, 0.36), (dm + 0.015, -HY + 0.1, DOOR_H - 0.07), "dark")
    block("door_sill", (d0 + 0.05, -HY + 0.075, 0.03), (d1 - 0.05, -HY + 0.095, 0.06), "white2")
    block("door_glass", (d0 + 0.05, -HY + 0.07, 0.36), (d1 - 0.05, -HY + 0.09, DOOR_H - 0.07), None, glass_m)
    block("threshold", (d0 - 0.02, -HY - 0.1, 0.0), (d1 + 0.02, fy + 0.01, 0.035), "white2")

    # -- sign: a white plate in a light frame under a small dark visor ---------------------------
    sx0, sx1, sz0, sz1 = 0.70, 1.68, 0.70, 1.62
    block("sign_frame", (sx0, -HY - 0.07, sz0), (sx1, -HY, sz1), "white2")
    plate = kit.box_minmax("sign_plate", (sx0 + 0.05, -HY - 0.085, sz0 + 0.05), (sx1 - 0.05, -HY - 0.065, sz1 - 0.05), sign_m)
    kit.uv_fit(plate, axis="-Y", faces=kit.faces_where(plate, lambda c, n: n.y < -0.9))
    add(plate)
    block("sign_visor", (sx0 - 0.04, -HY - 0.14, sz1), (sx1 + 0.04, -HY, sz1 + 0.07), "slate")

    # -- roof -----------------------------------------------------------------------------------
    RH = v.roof_h
    ZR = ZE + RH
    alpha = math.atan2(RH, EY)                           # pitch of the front slope
    ex, ey = Vector((1, 0, 0)), Vector((0, math.cos(alpha), math.sin(alpha)))
    nrm = Vector((0, -math.sin(alpha), math.cos(alpha)))  # normal of the front slope

    def contour(h):
        """Half extents and height of the horizontal line h above the eaves on the roof."""
        t = h / RH
        return EX - (EX - RL) * t, EY * (1 - t), ZE + h

    hb = v.band_s * math.sin(alpha)                      # top of the band
    xb, yb, zb = contour(hb)
    # fascia: the dark box under the roof's edge
    block("fascia", (-EX, -EY, ZE - FASCIA), (EX, EY, ZE), "slate")
    # the roof: a hip roof in stripes, all four slopes, up to a ridge 2 long
    rv = [(-EX, -EY, ZE), (EX, -EY, ZE), (EX, EY, ZE), (-EX, EY, ZE), (-RL, 0, ZR), (RL, 0, ZR)]
    top = solid("roof", rv, [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4), (0, 1, 2, 3)], roof_m)
    uvl = top.data.uv_layers.new(name="UVMap")
    me = top.data
    for p in me.polygons:
        n = p.normal
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if abs(n.y) >= abs(n.x) and n.z >= 0:                # front / back slope: stripes along X
                u = co.x * (1 if n.y < 0 else -1)
            elif n.z >= 0:                                       # hips: stripes along Y
                u = co.y * (1 if n.x > 0 else -1)
            else:
                u = 0
            uvl.data[li].uv = (u / STRIPE_P + 0.27, co.z / STRIPE_P)
    add(top)
    # the band across the lower front slope (the hips and the back keep their stripes down to
    # the eaves, as in the sprite): a thin slab on the slope, ending at the hip lines
    bt = 0.016
    base = [Vector(p) for p in ((-EX, -EY, ZE), (EX, -EY, ZE), (xb, -yb, zb), (-xb, -yb, zb))]
    add(solid("band", [p for p in base] + [p + nrm * bt for p in base],
              [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], pal), v.band)

    # dark lines: ridge, hips, along the top of the band and through the middle of it
    up = (0, 0, 1)
    bar("ridge", (-RL, 0, ZR), (RL, 0, ZR), up, 0.09, -0.04, 0.035, "slate", ext=0.04)
    for sx in (-1, 1):
        for sy in (-1, 1):
            c, r = Vector((sx * EX, sy * EY, ZE)), Vector((sx * RL, 0, ZR))
            bar("hip", c + (r - c).normalized() * 0.07, r, up, 0.09, -0.04, 0.035, "slate")
    for h, w in ((hb, 0.07), (EMB_S * math.sin(alpha), 0.075)):
        cx, cy, cz = contour(h)
        bar("band_line", (-cx, -cy, cz), (cx, -cy, cz), nrm, w, -0.02, 0.022, "slate", ext=0.0)

    # -- the Poké Ball emblem on the front band: stacked thin discs -----------------------------
    c0 = Vector((0, -EY, ZE)) + ey * EMB_S

    def disc(name, r, h0, h1, key, a0=0, a1=360, seg=48):
        full = a1 - a0 >= 360
        steps = seg if full else seg // 2
        pts = []
        for i in range(steps if full else steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append(c0 + ex * (r * math.cos(a)) + ey * (r * math.sin(a)))
        vs = [p + nrm * h0 for p in pts] + [p + nrm * h1 for p in pts]
        n = len(pts)
        faces = [tuple(range(n)), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        return add(solid(name, vs, faces, pal), key)

    def seam(name, x0, x1, w, h0, h1, key):
        p0, p1 = c0 + ex * x0, c0 + ex * x1
        return bar(name, p0, p1, nrm, w, h0, h1, key)

    inner, centre_hi, centre_lo, dot, seams = v.ball
    R_OUT, R_RING, R_IN, R_CEN, R_DOT = 0.49, 0.44, 0.265, 0.195, 0.065
    disc("ball_outline", R_OUT, 0.026, 0.036, "dark")
    disc("ball_ring_hi", R_RING, 0.036, 0.046, "ring_hi", 0, 180)
    disc("ball_ring_lo", R_RING, 0.036, 0.046, "ring_lo", 180, 360)
    for sgn in (-1, 1):                                  # the seam of the ball crosses the ring
        seam("ball_seam", sgn * (R_IN + 0.02), sgn * (R_RING - 0.01), 0.075, 0.040, 0.052, seams)
    disc("ball_inner", R_IN, 0.046, 0.056, inner)
    disc("ball_centre_hi", R_CEN, 0.056, 0.066, centre_hi, 0, 180)
    disc("ball_centre_lo", R_CEN, 0.056, 0.066, centre_lo, 180, 360)
    disc("ball_dot", R_DOT, 0.066, 0.076, dot)

    ob = kit.join(parts, v.name)
    kit.apply_transforms(ob)                  # the origin stays at the footprint's middle, at ground level
    kit.export([ob], v.name, out=out, blend=blend)
    return ob


if __name__ == "__main__":
    build(CENTER)
