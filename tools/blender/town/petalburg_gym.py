# Petalburg City's Gym (Norman's) as a low-poly model for the 3D layer, built from code:
#
#   blender -b --factory-startup -P tools/blender/town/petalburg_gym.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/town/petalburg_gym.glb. tools/blender/interior/preview.py renders it
# for review. Conventions are in tools/blender/town/README.md.
#
# Read off the sprite (metatiles 1AA-1AC, 1B2-1B4, 1B8-1BC, 1C0-1CD of the decomp, 6 x 4
# tiles plus a one-tile entrance): a flat-roofed hall of slate-blue walls under a tan roof
# with a regular grid of darker dots and a light edge; a dark band under the roof; the
# left wing has two windows (dark ring, pale surround, a glare on the glass), a grey gear
# emblem and a white sign plate with red "GYM" and three grey dots after it; the right
# wing has one window; a tab of the same dotted roof sticks out over the entrance, where a
# glass double door (dark frame, grey mullion, pale lower panels) sits between two white
# panels that flare out to the hall's wall.
#
# The sprite is 2.5D (a tile row of its height is partly depth), so this is re-read as a
# 3D building with the same shapes, colours and details:
#   hall      X [-3, 3], Y [-2, 2], z 0 .. 3.0 walls, parapet to 3.18, origin = middle at ground
#   entrance  trapezoid bay, front (door) at Y = -3 over X [0, 1]; the two white wedge
#             panels run back to X -0.5 / 1.5 at the hall wall (Y = -2); its tab roof is
#             X [-0.5, 1.5], Y [-3, -2] at z 2.6 with a dark slate edge band
# The front faces -Y (south in World3D).
#
# Materials (3): gym_paint (an atlas of the sprite's flat colours, UVs point at a swatch),
# gym_roof (the dotted tan roof, repeats every 4 tiles) and gym_decal (the GYM sign and the
# window glass with its glare). The textures are drawn by this script with PIL; Blender's
# Python has none, so the script runs itself again under the system python3 to draw them.
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# the sprite's flat colours, one 64 x 64 cell each in an 8 x 8 atlas
SWATCHES = [
    ("wall", "#9cb4de"), ("panel", "#bdcde6"), ("light", "#dee6ee"), ("white", "#ffffff"),
    ("band", "#62627b"), ("base", "#414a6a"), ("cap", "#83838b"), ("lip", "#cd9c52"),
    ("glass", "#62aeee"), ("red", "#cd4152"), ("tan", "#d5b46a"),
]
ATLAS, CELL = 512, 64
# the decal sheet: the sign plate on top (1.2 x 0.5 tiles), the window glass below it
ROOF_TILE = 3.2                    # world size of the roof texture: a dot every 0.2 tiles
SIGN_RECT = (0, 0, 512, 213)
GLASS_RECT = (0, 224, 288, 384)


def draw_textures(out):
    """Draw gym_paint.png, gym_roof.png and gym_decal.png into `out` (needs PIL)."""
    from PIL import Image, ImageDraw, ImageFont

    # -- paint atlas ------------------------------------------------------------------------
    img = Image.new("RGB", (ATLAS, ATLAS), "#ff00ff")
    d = ImageDraw.Draw(img)
    for i, (_, hx) in enumerate(SWATCHES):
        x, y = (i % 8) * CELL, (i // 8) * CELL
        d.rectangle([x, y, x + CELL - 1, y + CELL - 1], fill=hx)
    img.save(os.path.join(out, "gym_paint.png"))
    # the glass glows a little (as the TV's screen does): World3D's light leaves it duller than
    # the sprite's bright blue. Only the glass swatch is lit.
    glow = Image.new("RGB", (ATLAS, ATLAS), "#000000")
    i = [n for n, _ in SWATCHES].index("glass")
    ImageDraw.Draw(glow).rectangle([(i % 8) * CELL, (i // 8) * CELL, (i % 8) * CELL + CELL - 1,
                                    (i // 8) * CELL + CELL - 1], fill="#62aeee")
    glow.save(os.path.join(out, "gym_paint_glow.png"))

    # -- roof: tan with a regular grid of darker square dots (the sprite's, which has eight a
    # tile; five read better at 110 px a tile). The texture covers ROOF_TILE = 3.2 tiles, 16
    # dots across; the dots sit on multiples of 0.2 of the world, so the grid is symmetric
    # about X, Y = 0 and runs on across the entrance tab
    img = Image.new("RGB", (512, 512), "#d5b46a")
    d = ImageDraw.Draw(img)
    for gx in range(17):
        for gy in range(17):
            cx, cy = gx * 32, gy * 32
            d.rounded_rectangle([cx - 8, cy - 8, cx + 7, cy + 7], radius=3, fill="#cd9c52")
    img.save(os.path.join(out, "gym_roof.png"))

    # -- decals ------------------------------------------------------------------------------
    img = Image.new("RGB", (512, 512), "#dee6ee")
    d = ImageDraw.Draw(img)
    # sign plate: pale plate, red capitals (thick), a short row of grey dots after them
    x0, y0, x1, y1 = SIGN_RECT
    d.rectangle([x0, y0, x1 - 1, y1 - 1], fill="#dee6ee")
    d.rectangle([x0, y0, x1 - 1, y1 - 1], outline="#bdcde6", width=7)
    font = ImageFont.load_default(size=132)
    x = 34
    for ch in "GYM":
        l, t, r, b = font.getbbox(ch)
        d.text((x - l, (y1 - (b - t)) / 2 - t + 2), ch, font=font, fill="#cd4152",
               stroke_width=5, stroke_fill="#cd4152")
        x += (r - l) + 22
    for dx, w in ((368, 40), (424, 26), (468, 26)):
        d.rounded_rectangle([dx, 100, dx + w - 1, 100 + 22], radius=4, fill="#83838b")
    # window glass: blue with a pale glare in the top-left corner and a thin streak
    gx0, gy0, gx1, gy1 = GLASS_RECT
    gw, gh = gx1 - gx0, gy1 - gy0
    d.rectangle([gx0, gy0, gx1 - 1, gy1 - 1], fill="#62aeee")
    d.polygon([(gx0, gy0), (gx0 + gw * 0.46, gy0), (gx0 + gw * 0.16, gy1), (gx0, gy1)], fill="#bdcde6")
    d.polygon([(gx0, gy0), (gx0 + gw * 0.24, gy0), (gx0 + gw * 0.08, gy0 + gh * 0.62), (gx0, gy0 + gh * 0.62)],
              fill="#dee6ee")
    d.polygon([(gx0 + gw * 0.62, gy0), (gx0 + gw * 0.72, gy0), (gx0 + gw * 0.52, gy1), (gx0 + gw * 0.42, gy1)],
              fill="#73bdf6")
    img.save(os.path.join(out, "gym_decal.png"))
    glow = Image.new("RGB", (512, 512), "#000000")
    glow.paste(img.crop(GLASS_RECT), GLASS_RECT[:2])
    glow.save(os.path.join(out, "gym_decal_glow.png"))


if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "--textures":
    draw_textures(sys.argv[2])       # run under the system python, which has PIL
    sys.exit(0)

# -- Blender ---------------------------------------------------------------------------------
import math      # noqa: E402
import shutil    # noqa: E402
import tempfile  # noqa: E402

import bpy       # noqa: E402
from mathutils import Vector  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "..", "interior"))
import kit  # noqa: E402

kit.reset()
OUT, BLEND = kit.cli(default=os.path.join(kit.ROOT, "godot", "assets", "town"))

TEX = tempfile.mkdtemp(prefix="petalburg_gym_")
subprocess.run([shutil.which("python3") or "python3", "-I", os.path.abspath(__file__), "--textures", TEX],
               check=True)

GLOW = 0.35
M_PAINT = kit.material("gym_paint", tex=os.path.join(TEX, "gym_paint.png"), rough=0.8,
                       emission_tex=os.path.join(TEX, "gym_paint_glow.png"), emission_strength=GLOW)
M_ROOF = kit.material("gym_roof", tex=os.path.join(TEX, "gym_roof.png"), rough=0.9)
M_DECAL = kit.material("gym_decal", tex=os.path.join(TEX, "gym_decal.png"), rough=0.55,
                       emission_tex=os.path.join(TEX, "gym_decal_glow.png"), emission_strength=GLOW)
SWATCH = {n: i for i, (n, _) in enumerate(SWATCHES)}


class Decal:
    """A rectangle of the decal sheet (pixels, y down) stretched over a face."""

    def __init__(self, rect):
        self.rect = rect


SIGN = Decal(SIGN_RECT)
GLASS = Decal(GLASS_RECT)


class Frame:
    """Local axes on a wall: u right (seen from outside), v up, d outward; origin on the wall."""

    def __init__(self, origin, n):
        self.o, self.n, self.up = Vector(origin), Vector(n), Vector((0, 0, 1))
        self.r = self.up.cross(self.n)

    def P(self, u, v, d):
        return self.o + self.r * u + self.up * v + self.n * d

    def uv(self, p):
        q = p - self.o
        return q.dot(self.r), q.dot(self.up)


WORLD = Frame((0, 0, 0), (0, -1, 0))               # u = X, d = -Y
FRONT = Frame((0, -1.95, 0), (0, -1, 0))           # the hall's walls
BACK = Frame((0, 1.95, 0), (0, 1, 0))
RIGHT = Frame((2.95, 0, 0), (1, 0, 0))
LEFT = Frame((-2.95, 0, 0), (-1, 0, 0))
DOOR = Frame((0, -2.9, 0), (0, -1, 0))             # the door plane; its front face is Y = -3


def newell(pts):
    n = Vector()
    for a, b in zip(pts, pts[1:] + pts[:1]):
        n += Vector(((a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y)))
    return n


class Mesh:
    """One mesh with three materials; every face carries its UVs, so colours are swatches.
    Faces of convex solids are turned outward by the solid's centre; the hand-wound ones
    (rect, prism, plate) assert their direction."""

    def __init__(self):
        self.verts, self.faces, self.mat, self.uvs = [], [], [], []

    def face(self, pts, spec, fr=WORLD, centre=None):
        pts = [Vector(p) for p in pts]
        if centre is not None and newell(pts).dot(sum(pts, Vector()) / len(pts) - centre) < 0:
            pts.reverse()                            # it faced the solid's inside
        if isinstance(spec, Decal):
            lo = [min(c) for c in zip(*[fr.uv(p) for p in pts])]
            hi = [max(c) for c in zip(*[fr.uv(p) for p in pts])]
            x0, y0, x1, y1 = spec.rect
            uvs = []
            for p in pts:
                u, v = fr.uv(p)
                fu, fv = (u - lo[0]) / max(hi[0] - lo[0], 1e-6), (v - lo[1]) / max(hi[1] - lo[1], 1e-6)
                uvs.append(((x0 + fu * (x1 - x0)) / ATLAS, 1 - (y1 - fv * (y1 - y0)) / ATLAS))
            m = 2
        elif spec == "roof":
            uvs = [(p.x / ROOF_TILE, p.y / ROOF_TILE) for p in pts]
            m = 1
        else:
            i = SWATCH[spec]
            uvs = [(((i % 8) + 0.5) * CELL / ATLAS, 1 - ((i // 8) + 0.5) * CELL / ATLAS)] * len(pts)
            m = 0
        base = len(self.verts)
        self.verts += [tuple(p) for p in pts]
        self.faces.append(tuple(range(base, base + len(pts))))
        self.mat.append(m)
        self.uvs.append(uvs)

    # a box in a frame: u, v, d are (lo, hi) ranges; s the default look of the faces; out/inn/l/r/t/b override
    def fbox(self, fr, u, v, d, s="wall", **o):
        (u0, u1), (v0, v1), (d0, d1) = u, v, d
        P = fr.P
        c = P((u0 + u1) / 2, (v0 + v1) / 2, (d0 + d1) / 2)
        quads = {
            "out": [P(u0, v0, d1), P(u1, v0, d1), P(u1, v1, d1), P(u0, v1, d1)],
            "inn": [P(u0, v0, d0), P(u0, v1, d0), P(u1, v1, d0), P(u1, v0, d0)],
            "l": [P(u0, v0, d0), P(u0, v0, d1), P(u0, v1, d1), P(u0, v1, d0)],
            "r": [P(u1, v0, d0), P(u1, v1, d0), P(u1, v1, d1), P(u1, v0, d1)],
            "t": [P(u0, v1, d0), P(u0, v1, d1), P(u1, v1, d1), P(u1, v1, d0)],
            "b": [P(u0, v0, d0), P(u1, v0, d0), P(u1, v0, d1), P(u0, v0, d1)],
        }
        for k, q in quads.items():
            self.face(q, o.get(k, s), fr, c)

    # an axis-aligned box in world coordinates (front = -Y: out = -Y, inn = +Y, l = -X, r = +X, t, b)
    def abox(self, x0, x1, y0, y1, z0, z1, s="wall", **o):
        self.fbox(WORLD, (x0, x1), (z0, z1), (-y1, -y0), s, **o)

    # a flat rectangle on a wall facing outward
    def rect(self, fr, u, v, d, spec):
        P = fr.P
        q = [P(u[0], v[0], d), P(u[1], v[0], d), P(u[1], v[1], d), P(u[0], v[1], d)]
        assert newell(q).dot(fr.n) > 0
        self.face(q, spec, fr)

    # a vertical prism from a counter-clockwise plan polygon; edges[i] is the look of the wall
    # from pts[i] to pts[i+1] (a spec, or a list of (z0, z1, spec) bands)
    def prism(self, pts, z0, z1, edges, top="cap", bottom="cap"):
        n = len(pts)
        cx, cy = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
        self.face([(x, y, z1) for x, y in pts], top)
        self.face([(x, y, z0) for x, y in reversed(pts)], bottom)
        for i in range(n):
            (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
            bands = edges[i] if isinstance(edges[i], list) else [(z0, z1, edges[i])]
            for a, b, spec in bands:
                q = [Vector(c) for c in ((ax, ay, a), (bx, by, a), (bx, by, b), (ax, ay, b))]
                assert newell(q).dot(Vector(((ax + bx) / 2 - cx, (ay + by) / 2 - cy, 0))) > 0    # polygon is counter-clockwise
                self.face(q, spec)

    # a flat plate on a wall from an outline (counter-clockwise seen from outside), swept d0 .. d1
    def plate(self, fr, outline, d0, d1, front, side, centre=None):
        P = fr.P
        cu, cv = centre if centre else (sum(p[0] for p in outline) / len(outline),
                                        sum(p[1] for p in outline) / len(outline))
        n = len(outline)
        assert sum(outline[i][0] * outline[(i + 1) % n][1] - outline[(i + 1) % n][0] * outline[i][1]
                   for i in range(n)) > 0              # counter-clockwise seen from outside
        for i in range(n):
            j = (i + 1) % n
            self.face([P(*outline[i], d1), P(*outline[j], d1), P(cu, cv, d1)], front, fr)
            self.face([P(*outline[i], d0), P(*outline[j], d0), P(*outline[j], d1), P(*outline[i], d1)], side, fr)

    def build(self, name):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.verts, [], self.faces)
        for m in (M_PAINT, M_ROOF, M_DECAL):
            me.materials.append(m)
        uv = me.uv_layers.new(name="UVMap")
        for poly, m, uvs in zip(me.polygons, self.mat, self.uvs):
            poly.material_index = m
            poly.use_smooth = False
            for li, c in zip(poly.loop_indices, uvs):
                uv.data[li].uv = c
        me.validate()
        ob = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(ob)
        return ob


def circle(r, n=16, c=(0.0, 0.0), a0=0.0):
    return [(c[0] + r * math.cos(a0 + 2 * math.pi * i / n), c[1] + r * math.sin(a0 + 2 * math.pi * i / n))
            for i in range(n)]


def gear(r_in, r_out, teeth=8, c=(0.0, 0.0)):
    """Outline of a gear: trapezoid teeth, counter-clockwise."""
    pts = []
    step = 2 * math.pi / teeth
    for k in range(teeth):
        a = k * step
        for da, r in ((-0.36, r_in), (-0.2, r_out), (0.2, r_out), (0.36, r_in)):
            pts.append((c[0] + r * math.cos(a + da * step), c[1] + r * math.sin(a + da * step)))
    return pts


# =============================================================================================
# the building
# =============================================================================================
M = Mesh()
HALL_X, HALL_Y = 3.0, 2.0
WX, WY = 2.95, 1.95            # the walls' faces, 5 cm inside the footprint
ROOF_Z = 3.0
BAND_Z0 = 2.62

# -- the hall: a dark base strip with a grey top, slate-blue walls, a navy line, the dark band
M.abox(-3.0, 3.0, -2.0, 2.0, 0.0, 0.22, "base", t="cap")
M.abox(-WX, WX, -WY, WY, 0.22, 2.55, "wall")
M.abox(-2.98, 2.98, -1.98, 1.98, 2.55, BAND_Z0, "base")
# (over the entrance the band's front face is the roof's tan edge: the roof steps down to the tab)
M.abox(-2.98, -0.5, -1.98, 1.98, BAND_Z0, ROOF_Z, "band")
M.abox(-0.5, 1.5, -1.98, 1.98, BAND_Z0, ROOF_Z, "band", out="lip")
M.abox(1.5, 2.98, -1.98, 1.98, BAND_Z0, ROOF_Z, "band")

# -- the roof: tan dotted deck inside a slim parapet (light outer face, grey cap)
M.abox(-2.875, 2.875, -1.875, 1.875, ROOF_Z - 0.01, ROOF_Z + 0.012, "roof")
M.abox(-0.5, 1.5, -1.985, -1.87, ROOF_Z - 0.01, ROOF_Z + 0.012, "roof", out="lip", l="lip", r="lip")
PAR = 0.14
# the parapet runs round the hall but leaves the entrance open, where the roof carries on to the tab
for (x0, x1, y0, y1) in ((-3.0, -0.5, -2.0, -1.875), (1.5, 3.0, -2.0, -1.875), (-3.0, 3.0, 1.875, 2.0),
                         (-3.0, -2.875, -1.875, 1.875), (2.875, 3.0, -1.875, 1.875)):
    M.abox(x0, x1, y0, y1, ROOF_Z, ROOF_Z + PAR, "light")
for (x0, x1, y0, y1) in ((-3.014, -0.486, -2.014, -1.862), (1.486, 3.014, -2.014, -1.862),
                         (-3.014, 3.014, 1.862, 2.014), (-3.014, -2.862, -1.862, 1.862),
                         (2.862, 3.014, -1.862, 1.862)):
    M.abox(x0, x1, y0, y1, ROOF_Z + PAR - 0.01, ROOF_Z + PAR + 0.03, "cap")


# -- windows: a pale panel, a dark ring, the glass (with its glare) set back inside the ring
def window(fr, uc, vc, w=0.8, h=0.5):
    M.fbox(fr, (uc - w / 2 - 0.07, uc + w / 2 + 0.07), (vc - h / 2 - 0.08, vc + h / 2 + 0.08), (0, 0.02), "panel")
    M.fbox(fr, (uc - w / 2 - 0.1, uc + w / 2 + 0.1), (vc - h / 2 - 0.12, vc - h / 2 - 0.08), (0, 0.07), "light")  # sill
    ring = 0.06
    M.fbox(fr, (uc - w / 2, uc - w / 2 + ring), (vc - h / 2, vc + h / 2), (0.02, 0.05), "band")
    M.fbox(fr, (uc + w / 2 - ring, uc + w / 2), (vc - h / 2, vc + h / 2), (0.02, 0.05), "band")
    M.fbox(fr, (uc - w / 2 + ring, uc + w / 2 - ring), (vc + h / 2 - ring, vc + h / 2), (0.02, 0.05), "band")
    M.fbox(fr, (uc - w / 2 + ring, uc + w / 2 - ring), (vc - h / 2, vc - h / 2 + ring), (0.02, 0.05), "band")
    M.fbox(fr, (uc - w / 2 + ring, uc + w / 2 - ring), (vc - h / 2 + ring, vc + h / 2 - ring), (0.0, 0.03), "glass",
           out=GLASS)


# -- the front: two wings, each with grey pilasters at its ends and a belt rail low down
for (a, b) in ((-2.95, -2.76), (-0.58, -0.5), (1.5, 1.58), (2.76, 2.95)):
    M.fbox(FRONT, (a, b), (0.22, 2.55), (0, 0.045), "cap")
for (a, b) in ((-2.76, -0.58), (1.58, 2.76)):
    M.fbox(FRONT, (a, b), (0.50, 0.58), (0, 0.06), "light")
    M.fbox(FRONT, (a, b), (0.58, 0.63), (0, 0.06), "cap")
    M.fbox(FRONT, (a, b), (0.22, 0.30), (0, 0.03), "panel")      # lighter panel at the foot

window(FRONT, -2.0, 1.95)
window(FRONT, -1.0, 1.95)
window(FRONT, 2.0, 1.95)

# the sign plate (white, red GYM, grey dots) and the gear emblem on the left wing
M.fbox(FRONT, (-1.88, -0.68), (0.9, 1.4), (0, 0.04), "light", out=SIGN)
EC = (-2.32, 1.15)
M.plate(FRONT, gear(0.185, 0.245, 8, EC), 0.0, 0.035, "cap", "cap", EC)
M.plate(FRONT, circle(0.15, 20, EC), 0.0, 0.05, "panel", "panel", EC)
M.plate(FRONT, circle(0.085, 16, EC), 0.0, 0.075, "base", "base", EC)
for (du, dv) in ((0.16, 0.016), (0.016, 0.16)):                 # a cross of spokes from the ring to the hub
    M.fbox(FRONT, (EC[0] - du, EC[0] + du), (EC[1] - dv, EC[1] + dv), (0, 0.058), "cap")

# -- the entrance bay: tab roof, white wedge panels, the glass double door
TAB_Z0, TAB_Z1 = 2.2, 2.6
M.abox(-0.515, 1.515, -3.015, -1.94, TAB_Z0, TAB_Z0 + 0.07, "base")                 # navy line under the band
M.abox(-0.5, 1.5, -3.0, -1.95, TAB_Z0 + 0.07, TAB_Z1 - 0.06, "band")                 # dark slate edge band
M.abox(-0.5, 1.5, -3.0, -1.95, TAB_Z1 - 0.06, TAB_Z1 - 0.02, "lip")                  # the sprite's darker tan lip
M.abox(-0.45, 1.45, -2.94, -1.97, TAB_Z1 - 0.03, TAB_Z1, "roof")                     # the same dotted roof

WEDGE_T = 0.08
bands = [(0.0, 0.15, "wall"), (0.15, 0.30, "panel"), (0.30, 0.46, "light"), (0.46, TAB_Z0, "white")]
mx, my = 1.05 / math.hypot(0.5, 1.05), 0.5 / math.hypot(0.5, 1.05)      # inward normal of the left wedge (+X, +Y)
A, B = (0.0, -3.0), (-0.5, -1.95)
A2, B2 = (A[0] + mx * WEDGE_T, A[1] + my * WEDGE_T), (B[0] + mx * WEDGE_T, B[1] + my * WEDGE_T)
left = [A, A2, B2, B]
M.prism(left, 0.0, TAB_Z0, ["base", "light", "wall", bands])
right = [(1.0 - x, y) for x, y in reversed(left)]
M.prism(right, 0.0, TAB_Z0, ["wall", "light", "base", bands])

# the door in its dark frame: pale panels low down, glass above, a grey mullion
M.fbox(DOOR, (0.0, 1.0), (2.0, TAB_Z0), (0, 0.1), "wall")                            # header between the wedges
M.fbox(DOOR, (0.0, 0.07), (0.0, 2.0), (0, 0.1), "base")
M.fbox(DOOR, (0.93, 1.0), (0.0, 2.0), (0, 0.1), "base")
M.fbox(DOOR, (0.07, 0.93), (1.93, 2.0), (0, 0.1), "base")
M.fbox(DOOR, (0.07, 0.93), (0.0, 0.10), (0, 0.1), "base")
M.fbox(DOOR, (0.465, 0.535), (0.10, 1.93), (0, 0.1), "band")
M.fbox(DOOR, (0.07, 0.93), (0.10, 1.93), (0, 0.04), "base")                           # backing
for (u0, u1) in ((0.07, 0.465), (0.535, 0.93)):
    M.rect(DOOR, (u0, u1), (0.78, 1.93), 0.05, "glass")
    M.rect(DOOR, (u0, u1), (0.44, 0.78), 0.05, "wall")
    M.rect(DOOR, (u0, u1), (0.22, 0.44), 0.05, "panel")
    M.rect(DOOR, (u0, u1), (0.10, 0.22), 0.05, "light")
for u in (0.43, 0.57):
    M.fbox(DOOR, (u - 0.012, u + 0.012), (0.9, 1.2), (0.1, 0.12), "light")

# -- sides and back: the same walls, a window or two
window(RIGHT, 0.0, 1.85)
window(LEFT, 0.0, 1.85)
window(BACK, -1.2, 1.85)
window(BACK, 1.2, 1.85)

gym = M.build("petalburg_gym")
kit.export([gym], "petalburg_gym", OUT, BLEND)
