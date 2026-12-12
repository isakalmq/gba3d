"""Parametric overworld characters: one rigged, animated GLB per recipe.

    blender -b --factory-startup -P tools/blender/characters/generate.py -- \
        [recipes.json] [--out godot/assets/characters/generated] [--only NAME,NAME] [--blend /tmp/x.blend]

The style is a soft vinyl toy: a big round head, a short round body, stubby limbs with
mitten hands, glossy 3D eyes, chunky hair with a fringe, matte pastel colours. Every part
is a coarse cage of a few primitives (ellipsoids and tubes through rings) sized by the
recipe; one level of Catmull-Clark subdivision makes it soft.

A recipe (tools/blender/characters/recipes_bpee.json) names a build (child, teen, adult,
woman, stout, elder), a skin colour, hair, an optional hat, eyes, a top, a bottom, shoes and
extras (glasses, belt, hem stripes, a hair clip, a beard). The body is skinned to the rig of
Quaternius's Ultimate Animated Character Pack (CC0, already in
godot/assets/quaternius_characters) and keeps that pack's clips, so a generated character
drops into CharacterModel like the pack's own models: same bones (Foot.L, Hips...), same
clips (Idle, Walk, Run, Jump, SitDown), materials named for what they are (Skin, Hair,
Shirt, Pants, Shoes, Hat, Coat, Accent, Eyes, Pupil) so a look can still recolour them.

The rig's limbs are long; the style's are short. Short legs come from a body that reaches
down over the tops of the legs (its lower part follows the legs), short arms from a hand
that sits partway down the forearm bone.

The face is a texture on the front of the head, opaque and in the skin colour: one cell per
expression (neutral, happy, surprised, angry) with the mouth, brows and blush, and the eyes
too for the line styles (narrow, closed). Round eyes are geometry. A client switches
expression by moving the Face material's UV offset a quarter of the way across per step.
"""

import json
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
RIG = os.path.join(ROOT, "godot/assets/quaternius_characters/Casual2_Male.glb")
CLIPS = ("Idle", "Walk", "Run", "Jump", "SitDown")

# ---------------------------------------------------------------------------- arguments

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(name, default=None):
    if name in argv:
        i = argv.index(name)
        v = argv[i + 1]
        del argv[i:i + 2]
        return v
    return default


OUT = opt("--out", os.path.join(ROOT, "godot/assets/characters/generated"))
ONLY = opt("--only")
BLEND = opt("--blend")
SUBDIV = int(opt("--subdiv", "1"))
RECIPES = argv[0] if argv else os.path.join(os.path.dirname(__file__), "recipes_bpee.json")

# ---------------------------------------------------------------------------- builds
# Proportions in the rig's units (a 3.2 unit tall T-pose; the client scales to tiles).
# head: head radius; torso/depth: body width and front-to-back; belly: extra round the
# middle; limb: arm and leg thickness; hips: hip and skirt flare; stoop: head forward.

BUILDS = {
    "child": dict(head=0.88, torso=1.08, depth=1.05, belly=0.04, limb=1.05, hips=1.00, stoop=0.00, legs=0.62, jowl=0.10),
    "teen":  dict(head=0.83, torso=1.08, depth=1.05, belly=0.00, limb=1.05, hips=1.00, stoop=0.00, legs=0.66, jowl=0.06),
    "adult": dict(head=0.78, torso=1.15, depth=1.10, belly=0.00, limb=1.10, hips=1.00, stoop=0.00, legs=0.72, jowl=0.06),
    "woman": dict(head=0.80, torso=1.06, depth=1.05, belly=0.00, limb=1.02, hips=1.08, stoop=0.00, legs=0.7, jowl=0.06),
    "stout": dict(head=0.80, torso=1.45, depth=1.40, belly=0.18, limb=1.30, hips=1.12, stoop=0.00, legs=0.58, jowl=0.16),
    "elder": dict(head=0.78, torso=1.12, depth=1.10, belly=0.05, limb=1.05, hips=1.05, stoop=0.06, legs=0.7, jowl=0.08),
}

EYE_X, EYE_Z = 0.36, -0.06     # eye centres on the face, as fractions of the head radius

# ---------------------------------------------------------------------------- helpers


def hexc(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) / 255 for i in (0, 2, 4))


def lin(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


class Part:
    """A cage bmesh plus the bones its vertices may follow (weighted by distance)."""

    def __init__(self, bones, material, leg_share=None):
        self.bm = bmesh.new()
        self.bones = bones
        self.material = material
        self.face_mat = {}       # face -> material name, when a part has several
        self.leg_share = leg_share
        if any(b.startswith("Foot") for b in bones):
            self.region = "feet"
        elif any(b.startswith(("Shoulder", "UpperArm", "LowerArm", "Fist")) for b in bones):
            self.region = "arm"
        else:
            self.region = ""


def ring(c, axis, rx, ry, n):
    """n points round centre c, in the plane normal to axis."""
    axis = Vector(axis).normalized()
    up = Vector((0, 0, 1)) if abs(axis.z) < 0.9 else Vector((0, 1, 0))
    a = axis.cross(up).normalized()
    b = axis.cross(a).normalized()
    return [Vector(c) + a * (math.cos(2 * math.pi * i / n) * rx) + b * (math.sin(2 * math.pi * i / n) * ry)
            for i in range(n)]


def tube(part, rings, n=8, caps=(True, True), mats=None):
    """A tube through rings [(centre, axis, rx, ry)]; segment i in mats[i] (optional)."""
    bm = part.bm
    loops = [[bm.verts.new(p) for p in ring(c, ax, rx, ry, n)] for c, ax, rx, ry in rings]
    for i in range(len(loops) - 1):
        for j in range(n):
            f = bm.faces.new((loops[i][j], loops[i][(j + 1) % n], loops[i + 1][(j + 1) % n], loops[i + 1][j]))
            if mats:
                part.face_mat[f] = mats[i]
    for k, cap in ((0, caps[0]), (-1, caps[1])):
        if cap:
            # a fan round a centre vertex subdivides rounder than one n-gon
            c = bm.verts.new(sum((v.co for v in loops[k]), Vector()) / n)
            for j in range(n):
                f = bm.faces.new((c, loops[k][j], loops[k][(j + 1) % n]))
                if mats:
                    part.face_mat[f] = mats[0 if k == 0 else -1]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


def ellipsoid(part, c, r, segs=8, rings_=5, tuck=None, mat=None, turn=0.0):
    """An ellipsoid; where tuck(x, y, z) on the unit sphere is true, the vertex is pulled in
    to tuck.depth (inside whatever it sits on), so a hair shell meets the head in a soft edge."""
    bm = part.bm
    res = bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings_, radius=1.0)
    verts = res["verts"]
    ca, sa = math.cos(turn), math.sin(turn)
    for v in verts:
        x, y, z = v.co
        k = 1.0
        if tuck:
            t = tuck(x, y, z)
            if isinstance(t, bool):
                k = tuck.depth if t else 1.0
            else:   # a signed distance above the cut: blend in over a band, no sawtooth edge
                w = min(1.0, max(0.0, (t + 0.18) / 0.36))
                k = tuck.depth + (1 - tuck.depth) * w * w * (3 - 2 * w)
        x, y = x * r[0] * k, y * r[1] * k
        v.co = Vector((c[0] + x * ca - y * sa, c[1] + x * sa + y * ca, c[2] + z * r[2] * k))
    if mat:
        for f in {f for v in verts for f in v.link_faces}:
            part.face_mat[f] = mat
    return verts


def torus(part, c, major, minor, n=12, m=6):
    """A ring facing -Y (glasses rims)."""
    bm = part.bm
    loops = []
    for i in range(n):
        a = 2 * math.pi * i / n
        loop = []
        for j in range(m):
            b = 2 * math.pi * j / m
            rr = major + minor * math.cos(b)
            loop.append(bm.verts.new((c[0] + rr * math.cos(a), c[1] + minor * math.sin(b), c[2] + rr * math.sin(a))))
        loops.append(loop)
    for i in range(n):
        for j in range(m):
            bm.faces.new((loops[i][j], loops[(i + 1) % n][j], loops[(i + 1) % n][(j + 1) % m], loops[i][(j + 1) % m]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


def cap(part, c, r, inner, cut, n=16, rows=6):
    """A shell over the top of an ellipsoid (hair, a hat) whose rim follows cut(x, y), the
    height on the unit sphere where it ends in direction (x, y). Below the rim a lip rolls
    in to the inner radii (inside the head), so the edge is a clean, rounded line."""
    bm = part.bm
    top = bm.verts.new((c[0], c[1], c[2] + r[2]))
    grid = []
    for i in range(n):
        a = 2 * math.pi * i / n
        dx, dy = math.cos(a), math.sin(a)
        zc = max(-0.95, min(0.95, cut(dx, dy)))
        col = []
        for j in range(1, rows + 1):
            z = 1 - (1 - zc) * (j / rows) ** 1.15
            q = math.sqrt(max(0.0, 1 - z * z))
            col.append(bm.verts.new((c[0] + dx * q * r[0], c[1] + dy * q * r[1], c[2] + z * r[2])))
        # the lip: a little lower and pulled in under the rim
        z = zc - 0.06
        q = math.sqrt(max(0.0, 1 - z * z))
        col.append(bm.verts.new((c[0] + dx * q * inner[0], c[1] + dy * q * inner[1], c[2] + z * inner[2])))
        grid.append(col)
    for i in range(n):
        a, b = grid[i], grid[(i + 1) % n]
        bm.faces.new((top, b[0], a[0]))
        for j in range(len(a) - 1):
            bm.faces.new((a[j], b[j], b[j + 1], a[j + 1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-9)))
    return (p - (a + ab * t)).length


def on_head(hc, rx, ry, rz, d):
    """The point of an ellipsoid round hc in direction d."""
    d = Vector(d).normalized()
    t = 1 / math.sqrt((d.x / rx) ** 2 + (d.y / ry) ** 2 + (d.z / rz) ** 2)
    return hc + d * t


# ---------------------------------------------------------------------------- face atlas

CELL = 128
EXPRESSIONS = ("neutral", "happy", "surprised", "angry")


def draw_face(recipe):
    """A 512x128 atlas on the skin colour, one cell per expression."""
    W, H = CELL * len(EXPRESSIONS), CELL
    skin = hexc(recipe.get("skin", "#F2C8A8"))
    img = np.zeros((H, W, 4), np.float32)
    img[...] = (*skin, 1.0)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32) + 0.5

    style = recipe.get("eyes", {}).get("style", "round")
    brow = hexc(recipe.get("brows", recipe.get("hair", {}).get("colour", "#302020")))
    mouth = hexc("#9a4a4a")
    dark = hexc("#2a1e1e")

    def put(mask, rgb, a=1.0):
        img[mask, :3] = img[mask, :3] * (1 - a) + np.array(rgb, np.float32) * a

    def oval(cx, cy, rx, ry, rgb, a=1.0):
        put(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1, rgb, a)

    def line(x0, y0, x1, y1, w, rgb):
        d = np.array([x1 - x0, y1 - y0], np.float32)
        L2 = max(float(d @ d), 1e-6)
        t = np.clip(((xx - x0) * d[0] + (yy - y0) * d[1]) / L2, 0, 1)
        put((xx - (x0 + t * d[0])) ** 2 + (yy - (y0 + t * d[1])) ** 2 <= (w / 2) ** 2, rgb)

    def arc(cx, cy, rx, ry, a0, a1, w, rgb, n=14):
        pts = [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in np.linspace(a0, a1, n)]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            line(x0, y0, x1, y1, w, rgb)

    # Pixel rows go up (Blender's order), so y is up the face. The cell spans the head's
    # width (see the planar UVs in assemble), with the eyes where the 3D eyes sit.
    ex, ey, my = EYE_X * CELL / 2, CELL / 2 + EYE_Z * CELL / 2, CELL / 2 - 0.36 * CELL / 2
    for k, expr in enumerate(EXPRESSIONS):
        o = k * CELL + CELL / 2
        if recipe.get("blush"):
            for s in (-1, 1):
                oval(o + s * (ex + 7), ey - 15, 10, 5, hexc(recipe["blush"]), 0.45)
        for s in (-1, 1):
            cx = o + s * ex
            if style == "narrow" and expr != "happy":
                line(cx - 8, ey, cx + 8, ey, 4, dark)
            elif style in ("narrow", "closed"):
                arc(cx, ey - 3, 8, 6, 0.25, math.pi - 0.25, 3.5, dark)          # ^ eyes
            if expr == "angry":
                line(cx - s * 11, ey + 21, cx + s * 9, ey + 15, 4.5, brow)
            elif expr == "surprised":
                arc(cx, ey + 20, 9, 4, 0.3, math.pi - 0.3, 3.5, brow)
            elif recipe.get("brows_always"):
                arc(cx, ey + 19, 10, 3, 0.4, math.pi - 0.4, 4, brow)
        if expr == "happy":
            arc(o, my + 6, 9, 7, math.pi + 0.35, 2 * math.pi - 0.35, 3.5, mouth)
        elif expr == "surprised":
            oval(o, my, 5, 6.5, mouth)
        elif expr == "angry":
            arc(o, my - 6, 8, 5, 0.45, math.pi - 0.45, 3.5, mouth)
        elif recipe.get("mouth"):
            arc(o, my + 4, 6, 4, math.pi + 0.5, 2 * math.pi - 0.5, 3, mouth)

    im = bpy.data.images.new("face", W, H, alpha=False)
    im.pixels.foreach_set(img.ravel())
    im.pack()
    return im


# ---------------------------------------------------------------------------- materials

ROUGH = {"Eyes": 0.18, "Pupil": 0.12, "Glasses": 0.35, "Shoes": 0.5}


def material(name, rgb, image=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = ROUGH.get(name, 0.62)
    if image is None:
        bsdf.inputs["Base Color"].default_value = (*lin(rgb), 1)
    else:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        tex.interpolation = "Linear"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return m


# ---------------------------------------------------------------------------- the body


def build(recipe):
    b = BUILDS[recipe.get("build", "teen")]
    parts = []
    T, D, bw, limb, hips = b["torso"], b["depth"], b["belly"], b["limb"], b["hips"]

    top = recipe.get("top", {})
    bottom = recipe.get("bottom", {})
    coat = recipe.get("coat")
    tstyle = top.get("style", "tshirt")
    bstyle = bottom.get("style", "pants")
    dress = tstyle == "dress"
    skirt = dress or bstyle in ("skirt", "longskirt")
    legs_mat = "Pants" if bstyle == "pants" and not dress else "Skin"

    # --- body: from over the tops of the legs up to the shoulders; front is -Y
    waist = 0.98
    body = Part(["Hips", "Abdomen", "Torso", "Neck", "UpperLeg.L", "UpperLeg.R"], "Shirt", leg_share=0.75)
    rings = [
        ((0, 0.02, 0.48), (0, 0, 1), 0.30 * T * hips, 0.21 * D),
        ((0, 0.02, 0.80), (0, 0, 1), 0.37 * T * hips + 0.5 * bw, 0.25 * D + 0.4 * bw),
        ((0, 0.02 - 0.2 * bw, waist), (0, 0, 1), 0.38 * T * hips + 0.6 * bw, 0.26 * D + 0.55 * bw),
        ((0, 0.02 - 0.25 * bw, 1.30), (0, 0, 1), 0.38 * T + 0.6 * bw, 0.27 * D + 0.55 * bw),
        ((0, 0.02 - 0.1 * bw, 1.68), (0, 0, 1), 0.35 * T + 0.3 * bw, 0.24 * D + 0.25 * bw),
        ((0, 0.02, 1.90), (0, 0, 1), 0.27 * T, 0.19 * D),
        ((0, 0.02, 2.02), (0, 0, 1), 0.15, 0.13),
    ]
    low = "Shirt" if dress else "Pants"
    tube(body, rings, n=10, mats=[low, low, "Shirt", "Shirt", "Shirt", "Skin"])
    parts.append(body)

    # --- head: sits on the shoulders, no neck
    R = b["head"]
    rx, ry, rz = R * 1.10, R * 0.98, R * 0.94
    hc = Vector((0, 0.01 - b["stoop"], 1.93 + rz * 0.88))
    head = Part(["Head"], "Skin")
    hv = ellipsoid(head, hc, (rx, ry, rz), segs=12, rings_=8)
    for v in hv:   # fuller cheeks: the lower half of the head a little wider
        dz = (v.co.z - hc.z) / rz
        if dz < 0.2:
            v.co.x = hc.x + (v.co.x - hc.x) * (1 + b["jowl"] * min(1.0, (0.2 - dz) / 0.8))
    for f in {f for v in hv for f in v.link_faces}:     # the front carries the face texture
        cen = f.calc_center_median() - hc
        if cen.y < -0.35 * R and -0.75 * R < cen.z < 0.55 * R and abs(cen.x) < 0.8 * R:
            head.face_mat[f] = "Face"
    parts.append(head)
    for s in (-1, 1):
        ear = Part(["Head"], "Skin")
        ellipsoid(ear, on_head(hc, rx, ry, rz, (s, 0.05, -0.08)) + Vector((-s * 0.02, 0, 0)),
                  (0.13 * R, 0.10 * R, 0.17 * R), segs=6, rings_=4)
        parts.append(ear)

    # --- eyes: glossy white, a dark pupil and a catchlight
    style = recipe.get("eyes", {}).get("style", "round")
    if style in ("round", "lashes", "big", "dot"):
        size = {"big": 1.18, "dot": 0.0}.get(style, 1.0)
        for s in (-1, 1):
            p = on_head(hc, rx, ry, rz, (s * EYE_X, -0.95, EYE_Z))
            if size:
                sc = Part(["Head"], "Eyes")
                ellipsoid(sc, p + Vector((0, 0.01 * R, 0)), (0.19 * R * size, 0.07 * R, 0.21 * R * size), segs=8, rings_=5,
                          turn=-s * 0.30)
                parts.append(sc)
            pu = Part(["Head"], "Pupil")
            pr = 0.14 * R * (size or 0.5)
            ellipsoid(pu, p + Vector((0, -0.045 * R, -0.01 * R)), (pr, 0.05 * R, pr * 1.1), segs=8, rings_=5, turn=-s * 0.30)
            parts.append(pu)
            hl = Part(["Head"], "Eyes")
            ellipsoid(hl, p + Vector((0.045 * R, -0.09 * R, 0.06 * R)), (0.04 * R, 0.02 * R, 0.045 * R),
                      segs=6, rings_=4)
            parts.append(hl)
            if style == "lashes":
                la = Part(["Head"], "Pupil")
                ellipsoid(la, p + Vector((s * 0.19 * R, -0.03 * R, 0.16 * R)), (0.06 * R, 0.03 * R, 0.025 * R), segs=6, rings_=4,
                          turn=-s * 0.5)
                parts.append(la)

    # --- glasses: round rims, arms to the ears, a bridge
    if recipe.get("glasses"):
        for s in (-1, 1):
            p = on_head(hc, rx, ry, rz, (s * EYE_X, -0.95, EYE_Z))
            g = Part(["Head"], "Glasses")
            torus(g, p + Vector((0, -0.10 * R, 0)), 0.25 * R, 0.025 * R, n=10, m=4)
            parts.append(g)
            arm_ = Part(["Head"], "Glasses")
            a0 = p + Vector((s * 0.25 * R, -0.10 * R, 0))
            a1 = on_head(hc, rx, ry, rz, (s, -0.25, EYE_Z)) + Vector((s * 0.02, 0, 0))
            tube(arm_, [(a0, a1 - a0, 0.02 * R, 0.02 * R), (a1, a1 - a0, 0.02 * R, 0.02 * R)], n=5)
            parts.append(arm_)
        br = Part(["Head"], "Glasses")
        pl = on_head(hc, rx, ry, rz, (-EYE_X, -0.95, EYE_Z)) + Vector((0.25 * R, -0.12 * R, 0.03 * R))
        pr_ = on_head(hc, rx, ry, rz, (EYE_X, -0.95, EYE_Z)) + Vector((-0.25 * R, -0.12 * R, 0.03 * R))
        tube(br, [(pl, pr_ - pl, 0.02 * R, 0.02 * R), (pr_, pr_ - pl, 0.02 * R, 0.02 * R)], n=5)
        parts.append(br)

    # --- hair: a shell over the head whose lower part tucks in under the hairline
    hair = recipe.get("hair", {})
    hstyle = hair.get("style", "short")
    hat = recipe.get("hat") or {}
    if hstyle != "bald":
        front, side, back, vol = {
            "short":     (0.42, 0.05, -0.45, 1.10),
            "spiky":     (0.40, 0.05, -0.40, 1.12),
            "swept":     (0.30, 0.00, -0.45, 1.12),
            "bob":       (0.26, -0.62, -0.70, 1.10),
            "long":      (0.30, -0.20, -0.75, 1.13),
            "twintails": (0.28, -0.05, -0.50, 1.12),
            "ponytail":  (0.38, 0.05, -0.45, 1.10),
            "bun":       (0.40, 0.05, -0.45, 1.10),
            "afro":      (0.40, 0.00, -0.55, 1.28),
            "receding":  (0.70, -0.05, -0.35, 1.08),
        }.get(hstyle, (0.40, 0.0, -0.45, 1.10))
        part_side = {"left": -1, "right": 1}.get(hair.get("part"), 0)
        dip = hair.get("dip", 0.0)
        side += hair.get("sides", 0.0)
        def hairline(x, y):
            # high over the forehead, at the ears on the sides, low at the back; a parted
            # fringe tilts across the forehead
            if y <= 0:
                # dip: the fringe comes down in a soft point over the middle of the forehead
                f = front + 0.30 * part_side * x - dip * math.exp(-(x / 0.28) ** 2)
                return side + (f - side) * (-y) ** 1.6
            return side + (back - side) * y ** 1.2

        h = Part(["Head"], "Hair")
        cap(h, hc + Vector((0, 0.02 * R, 0.03 * R)), (rx * vol, ry * vol, rz * vol * 0.98),
            (rx * 0.97, ry * 0.97, rz * 0.97), hairline, n=16, rows=6)
        parts.append(h)

        if hstyle == "spiky":
            for ax, az in [(-0.55, 0.55), (0, 0.85), (0.55, 0.55), (-0.3, 0.15), (0.3, 0.15)]:
                sp = Part(["Head"], "Hair")
                d = Vector((ax, 0.55, az)).normalized()
                base = hc + d * R * 0.95
                tube(sp, [(base, d, 0.22 * R, 0.18 * R), (base + d * 0.4 * R, d, 0.02, 0.02)], n=6)
                parts.append(sp)
        if part_side and hstyle == "swept":
            sw = Part(["Head"], "Hair")      # a swoop of fringe falling to one side
            ellipsoid(sw, hc + Vector((-part_side * 0.25 * R, -0.55 * R, 0.62 * R)), (0.60 * R, 0.45 * R, 0.22 * R),
                      segs=8, rings_=5, turn=part_side * 0.25)
            parts.append(sw)
        if hstyle == "long":
            bk = Part(["Head"], "Hair")
            ellipsoid(bk, hc + Vector((0, 0.30 * R, -0.75 * R)), (1.05 * R, 0.62 * R, 0.80 * R), segs=12, rings_=7)
            parts.append(bk)
            for s in (-1, 1):
                lk = Part(["Head"], "Hair")
                ellipsoid(lk, hc + Vector((s * 0.92 * R, 0.05 * R, -0.62 * R)), (0.24 * R, 0.36 * R, 0.62 * R), segs=8, rings_=5)
                parts.append(lk)
                cu = Part(["Head"], "Hair")
                ellipsoid(cu, hc + Vector((s * 1.0 * R, 0.05 * R, -1.12 * R)), (0.22 * R, 0.30 * R, 0.16 * R), segs=8, rings_=5)
                parts.append(cu)
        if hstyle == "ponytail":
            p = Part(["Head"], "Hair")
            ellipsoid(p, hc + Vector((0, 1.05 * R, -0.1 * R)), (0.26 * R, 0.26 * R, 0.50 * R), segs=8, rings_=5)
            parts.append(p)
        if hstyle == "twintails":
            for s in (-1, 1):
                t1 = Part(["Head"], "Hair")
                ellipsoid(t1, hc + Vector((s * 1.12 * R, 0.10 * R, -0.42 * R)), (0.28 * R, 0.28 * R, 0.42 * R), segs=8, rings_=5)
                parts.append(t1)
                t2 = Part(["Head"], "Hair")   # the curl at the end, turning outwards
                ellipsoid(t2, hc + Vector((s * 1.36 * R, 0.10 * R, -0.78 * R)), (0.24 * R, 0.24 * R, 0.17 * R), segs=8, rings_=5)
                parts.append(t2)
                if hair.get("ties"):
                    t = Part(["Head"], "Accent")
                    ellipsoid(t, hc + Vector((s * 1.02 * R, 0.10 * R, -0.08 * R)), (0.12 * R, 0.12 * R, 0.08 * R), segs=8, rings_=5)
                    parts.append(t)
        if hstyle == "bun":
            p = Part(["Head"], "Hair")
            ellipsoid(p, hc + Vector((0, 0.55 * R, 0.85 * R)), (0.34 * R, 0.30 * R, 0.28 * R), segs=8, rings_=5)
            parts.append(p)
        if hair.get("clip"):
            c = Part(["Head"], "Clip")
            p = on_head(hc, rx * vol, ry * vol, rz * vol, (-0.5, -0.6, 0.6))
            d = Vector((1, 0, 0.9))
            tube(c, [(p - d * 0.11 * R, d, 0.06 * R, 0.05 * R), (p + d * 0.11 * R, d, 0.06 * R, 0.05 * R)], n=6)
            parts.append(c)

    if recipe.get("beard"):
        bd = Part(["Head"], "Hair")    # round the jaw, below the cheeks
        ellipsoid(bd, hc + Vector((0, -0.30 * R, -0.62 * R)), (rx * 0.82, ry * 0.72, rz * 0.40), segs=12, rings_=6)
        parts.append(bd)

    # --- hats
    hs = hat.get("style")
    if hs in ("beanie", "cap", "sunhat"):
        hp = Part(["Head"], "Hat")
        cap(hp, hc + Vector((0, 0.02 * R, 0.06 * R)), (rx * 1.17, ry * 1.17, rz * 1.12), (rx * 1.05, ry * 1.05, rz),
            lambda x, y: 0.22, n=16, rows=5)
        parts.append(hp)
        if hs == "beanie":
            band = Part(["Head"], "Accent")
            tube(band, [(hc + Vector((0, 0.02 * R, 0.22 * R)), (0, 0, 1), rx * 1.14, ry * 1.14),
                        (hc + Vector((0, 0.02 * R, 0.45 * R)), (0, 0, 1), rx * 1.08, ry * 1.08)], n=12, caps=(False, False))
            parts.append(band)
        if hs == "cap":
            brim = Part(["Head"], "Hat")
            ellipsoid(brim, hc + Vector((0, -0.95 * R, 0.25 * R)), (0.75 * R, 0.5 * R, 0.07 * R), segs=10, rings_=4)
            parts.append(brim)
        if hs == "sunhat":
            brim = Part(["Head"], "Hat")
            ellipsoid(brim, hc + Vector((0, 0, 0.25 * R)), (1.7 * R, 1.7 * R, 0.08 * R), segs=16, rings_=4)
            parts.append(brim)
    if hs == "bow":     # a big bow on top of the head
        top_ = on_head(hc, rx * 1.1, ry * 1.1, rz * 1.1, (0, 0.05, 1))
        for s in (-1, 1):
            lp = Part(["Head"], "Hat")
            ellipsoid(lp, top_ + Vector((s * 0.42 * R, 0, 0.12 * R)), (0.42 * R, 0.22 * R, 0.30 * R), segs=8, rings_=5)
            parts.append(lp)
        kn = Part(["Head"], "Hat")
        ellipsoid(kn, top_ + Vector((0, -0.04 * R, 0.10 * R)), (0.17 * R, 0.18 * R, 0.18 * R), segs=8, rings_=5)
        parts.append(kn)
    if hs == "band":
        hp = Part(["Head"], "Hat")
        tube(hp, [(hc + Vector((0, 0.02 * R, 0.28 * R)), (0, 0, 1), rx * 1.09, ry * 1.09),
                  (hc + Vector((0, 0.02 * R, 0.50 * R)), (0, 0, 1), rx * 1.0, ry * 1.0)], n=14, caps=(False, False))
        parts.append(hp)

    # --- arms, along X in the rig's T-pose; the mitten hand sits on the forearm bone
    sleeve_end = {"tshirt": 0.52, "longsleeve": 0.92, "tank": 0.0, "dress": 0.48}.get(tstyle, 0.52)
    if "sleeves" in top:
        sleeve_end = {"none": 0.0, "short": 0.52, "long": 0.92}[top["sleeves"]]
    if coat:
        sleeve_end = 0.92
    arm_mat = "Coat" if coat else "Shirt"
    for s, side in ((1, "L"), (-1, "R")):
        a = Part([f"Shoulder.{side}", f"UpperArm.{side}", f"LowerArm.{side}"], "Skin")
        r0 = 0.175 * limb
        xs = [0.18, 0.40, 0.78, 0.94] + ([sleeve_end, sleeve_end + 0.015] if sleeve_end else [])
        xs = sorted(set(xs))

        def rr(x):
            r = r0 * (1 - 0.22 * (x - 0.18))
            return r * 1.16 if sleeve_end and x <= sleeve_end + 1e-6 else r
        rings_ = [((s * x, 0.02, 1.86), (s, 0, 0), rr(x), rr(x)) for x in xs]
        mats = [arm_mat if sleeve_end and xs[i + 1] <= sleeve_end + 1e-6 else "Skin" for i in range(len(xs) - 1)]
        tube(a, rings_, n=7, mats=mats)
        parts.append(a)
        hand = Part([f"LowerArm.{side}"], "Skin")
        ellipsoid(hand, (s * 1.03, 0.0, 1.85), (0.16 * limb, 0.13 * limb, 0.17 * limb), segs=8, rings_=5)
        parts.append(hand)

    # --- legs and shoes
    hem = 0.50 if bstyle == "shorts" else 0.0
    for s, side in ((1, "L"), (-1, "R")):
        lg = Part([f"UpperLeg.{side}", f"LowerLeg.{side}"], legs_mat)
        r0 = 0.18 * limb
        zs = [0.90, 0.60, 0.34, 0.13] + ([hem, hem - 0.015] if hem else [])
        zs = sorted(set(zs), reverse=True)
        rr_ = lambda z: r0 * (0.9 + 0.12 * z) * (1.12 if hem and z >= hem else 1)
        rings_ = [((s * 0.25, 0.03, z), (0, 0, -1), rr_(z), rr_(z)) for z in zs]
        mats = ["Pants" if zs[i + 1] >= hem - 1e-6 else "Skin" for i in range(len(zs) - 1)] if hem else None
        tube(lg, rings_, n=8, mats=mats)
        parts.append(lg)
        shoe = Part([f"Foot.{side}"], "Shoes")
        ellipsoid(shoe, (s * 0.255, -0.07, 0.10), (0.19 * limb, 0.27, 0.14), segs=8, rings_=5)
        parts.append(shoe)

    # --- skirts and dresses: a bell from the waist, with stripes round the hem
    if skirt:
        sk = Part(["Hips", "UpperLeg.L", "UpperLeg.R"], "Shirt" if dress else "Pants", leg_share=0.6)
        bottom_z = 0.24 if bstyle == "longskirt" else 0.50
        top_z = 1.20 if dress else waist + 0.08
        w_top, d_top = 0.37 * T * hips + 0.5 * bw, 0.26 * D + 0.45 * bw
        w_bot, d_bot = 0.56 * hips, 0.44 * D
        tube(sk, [((0, 0.02, top_z), (0, 0, -1), w_top, d_top),
                  ((0, 0.02, (top_z + bottom_z) / 2), (0, 0, -1), (w_top + 2 * w_bot) / 3, (d_top + 2 * d_bot) / 3),
                  ((0, 0.02, bottom_z), (0, 0, -1), w_bot, d_bot)], n=12, caps=(False, False))
        parts.append(sk)
        for i, _ in enumerate(top.get("hem") or bottom.get("hem") or []):
            st = Part(["Hips", "UpperLeg.L", "UpperLeg.R"], f"Hem{i}", leg_share=0.6)
            z0 = bottom_z + 0.035 + i * 0.07
            k0 = (z0 - bottom_z) / (top_z - bottom_z)
            w0 = w_bot + (w_top - w_bot) * k0 * 0.6
            d0 = d_bot + (d_top - d_bot) * k0 * 0.6
            tube(st, [((0, 0.02, z0 - 0.035), (0, 0, 1), w0 + 0.015, d0 + 0.015),
                      ((0, 0.02, z0 + 0.035), (0, 0, 1), w0 + 0.005, d0 + 0.005)], n=12, caps=(False, False))
            parts.append(st)

    # --- belt
    if recipe.get("belt"):
        bt = Part(["Hips", "Abdomen"], "Accent")
        z = 1.22 if dress else waist
        tube(bt, [((0, 0.02 - 0.2 * bw, z - 0.06), (0, 0, 1), (0.385 * T * hips + 0.6 * bw) * 1.03, (0.265 * D + 0.55 * bw) * 1.05),
                  ((0, 0.02 - 0.2 * bw, z + 0.06), (0, 0, 1), (0.385 * T + 0.6 * bw) * 1.03, (0.27 * D + 0.55 * bw) * 1.05)],
             n=10, caps=(False, False))
        parts.append(bt)

    # --- a lab coat: open at the front over the shirt, lapels, two pockets
    if coat:
        c = Part(["Hips", "Abdomen", "Torso", "UpperLeg.L", "UpperLeg.R"], "Coat", leg_share=0.7)
        tube(c, [((0, 0.02, 1.93), (0, 0, -1), 0.29 * T, 0.21 * D),
                 ((0, 0.02 - 0.1 * bw, 1.68), (0, 0, -1), 0.375 * T + 0.3 * bw, 0.26 * D + 0.25 * bw),
                 ((0, 0.02 - 0.25 * bw, 1.30), (0, 0, -1), 0.40 * T + 0.6 * bw, 0.29 * D + 0.55 * bw),
                 ((0, 0.02, 0.86), (0, 0, -1), 0.41 * T * hips + 0.5 * bw, 0.30 * D + 0.4 * bw),
                 ((0, 0.02, 0.42), (0, 0, -1), 0.44 * T * hips + 0.3 * bw, 0.33 * D + 0.3 * bw)], n=12, caps=(False, False))
        bm = c.bm
        def opening(f):   # a V from the collar, then straight down
            cen = f.calc_center_median()
            return cen.y < 0 and abs(cen.x) < 0.10 + max(0.0, cen.z - 1.35) * 0.35
        front = [f for f in bm.faces if opening(f)]
        bmesh.ops.delete(bm, geom=front, context="FACES_ONLY")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=-0.03)
        parts.append(c)
        for s in (-1, 1):
            pk = Part(["Hips", f"UpperLeg.{'L' if s > 0 else 'R'}"], "Coat", leg_share=0.7)
            ellipsoid(pk, (s * 0.25 * T, -(0.31 * D + 0.4 * bw) + 0.005, 0.70), (0.12, 0.02, 0.10), segs=8, rings_=4)
            parts.append(pk)
    return parts, hc, R


def assemble(recipe, name, arm, parts, hc, R):
    colours = {
        "Skin": recipe.get("skin", "#F2C8A8"),
        "Hair": recipe.get("hair", {}).get("colour", "#5a3a2a"),
        "Shirt": recipe.get("top", {}).get("colour", "#e06060"),
        "Pants": recipe.get("bottom", {}).get("colour", "#404058"),
        "Shoes": recipe.get("shoes", "#3a3a3a"),
        "Hat": (recipe.get("hat") or {}).get("colour", "#ffffff"),
        "Accent": recipe.get("accent", "#d04040"),
        "Clip": recipe.get("hair", {}).get("clip") or "#6080c0",
        "Coat": (recipe.get("coat") or {}).get("colour", "#ece8f2"),
        "Eyes": "#fbfbf8",
        "Pupil": recipe.get("eyes", {}).get("colour", "#1e1612"),
        "Glasses": recipe.get("glasses") or "#b0aaa0",
    }
    for i, col in enumerate(recipe.get("top", {}).get("hem") or recipe.get("bottom", {}).get("hem") or []):
        colours[f"Hem{i}"] = col
    mats = {k: material(k, hexc(v)) for k, v in colours.items()}
    mats["Face"] = material("Face", (1, 1, 1), image=draw_face(recipe))
    used = sorted({p.material for p in parts} | {m for p in parts for m in p.face_mat.values()}, key=list(mats).index)
    order = used

    # one cage mesh; each face remembers its part
    big = bmesh.new()
    part_layer = big.faces.layers.int.new("part")
    for pi, p in enumerate(parts):
        vmap = {v: big.verts.new(v.co) for v in p.bm.verts}
        for f in p.bm.faces:
            try:
                nf = big.faces.new([vmap[v] for v in f.verts])
            except ValueError:
                continue
            nf.material_index = order.index(p.face_mat.get(f, p.material))
            nf[part_layer] = pi
            nf.smooth = True
        p.bm.free()
    cage = bpy.data.meshes.new(name + "_cage")
    big.to_mesh(cage)
    big.free()
    for k in order:
        cage.materials.append(mats[k])
    tmp = bpy.data.objects.new("cage", cage)
    bpy.context.scene.collection.objects.link(tmp)

    # soften: Catmull-Clark, applied
    if SUBDIV:
        mod = tmp.modifiers.new("Subsurf", "SUBSURF")
        mod.levels = mod.render_levels = SUBDIV
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    me.name = name
    bpy.data.objects.remove(tmp)
    obj = bpy.data.objects.new("Body", me)
    bpy.context.scene.collection.objects.link(obj)
    for poly in me.polygons:
        poly.use_smooth = True

    # UVs: the face is planar-mapped from the front across the first atlas cell; everything
    # else points at a plain skin corner of it (only the Face material has the texture)
    uv = me.uv_layers.new(name="UVMap")
    face_i = order.index("Face") if "Face" in order else -1
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if poly.material_index == face_i:
                uv.data[li].uv = (((co.x - hc.x) / (R * 1.04) * 0.5 + 0.5) / len(EXPRESSIONS),
                                  (co.z - hc.z) / (R * 1.04) * 0.5 + 0.5)
            else:
                uv.data[li].uv = (0.5 / len(EXPRESSIONS), 0.02)

    # re-proportion the mesh like the rig (reproportion_rig)
    pa = me.attributes["part"].data
    vpart = [0] * len(me.vertices)
    for poly in me.polygons:
        for vi in poly.vertices:
            vpart[vi] = pa[poly.index].value
    k, arm_dx = proportions(recipe.get("build", "teen"))
    for vi, v in enumerate(me.vertices):
        v.co = reshape(v.co, k, arm_dx, parts[vpart[vi]].region)

    # weights: each vertex follows the bones of its part, by distance (two at most)
    bone = {bb.name: (arm.matrix_world @ bb.head_local, arm.matrix_world @ bb.tail_local) for bb in arm.data.bones}
    for bn in arm.data.bones.keys():
        obj.vertex_groups.new(name=bn)
    for vi, v in enumerate(me.vertices):
        p = parts[vpart[vi]]
        ds = []
        for bn in p.bones:
            h, t = bone[bn]
            d = seg_dist(v.co, h, t)
            if p.leg_share and bn.startswith("UpperLeg"):
                d /= p.leg_share
            ds.append((d, bn))
        ds.sort()
        ws = [(1 / (d * d + 1e-3) ** 2, bn) for d, bn in ds[:2]]
        tot = sum(w for w, _ in ws)
        for w, bn in ws:
            if w / tot > 0.02:
                obj.vertex_groups[bn].add([vi], w / tot, "REPLACE")
    me.attributes.remove(me.attributes["part"])
    obj.parent = arm
    m = obj.modifiers.new("Armature", "ARMATURE")
    m.object = arm
    me.calc_loop_triangles()
    return obj, len(me.loop_triangles)


# ---------------------------------------------------------------------------- re-proportioning
# The rig is the pack's: long legs, narrow shoulders. The style wants short legs and a wide
# body, so the rig itself is re-proportioned, and the mesh with it:
#  - legs: everything below the hips is scaled by k towards the ground, and the upper body
#    comes down by (1 - k) * the hip height. Every location key in the clips is scaled by k
#    too (the hips' bob, the feet's stride and lift), so the baked leg rotations still put
#    the feet where the clips put the foot bones. The feet keep their size.
#  - shoulders: the arm chains move out by arm_dx, so the arms hang beside a wide body.

HIP_Z = 1.0


def proportions(build):
    b = BUILDS[build]
    return b["legs"], max(0.0, 0.35 * b["torso"] + 0.3 * b["belly"] - 0.33)


def reshape(p, k, arm_dx, region):
    """Where a point of the mesh (built on the pack's proportions) goes."""
    x, y, z = p
    if region == "feet":
        return Vector((x, y, z))
    z = z - (1 - k) * HIP_Z if z > HIP_Z else z * k
    if region == "arm":
        x += math.copysign(arm_dx, x)
    return Vector((x, y, z))


def reproportion_rig(arm, k, arm_dx):
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for eb in arm.data.edit_bones:
        eb.use_connect = False
    for eb in arm.data.edit_bones:
        n = eb.name
        if n == "Bone" or n.startswith(("Foot", "PoleTarget")):
            continue
        region = "arm" if n.startswith(("Shoulder", "UpperArm", "LowerArm", "Fist")) else ""
        if n.startswith(("Shoulder", "UpperArm", "LowerArm", "Fist")):
            side = 1 if n.endswith(".L") else -1
            eb.head = reshape(eb.head, k, 0, "") + Vector((side * arm_dx, 0, 0))
            eb.tail = reshape(eb.tail, k, 0, "") + Vector((side * arm_dx, 0, 0))
        else:
            eb.head = reshape(eb.head, k, 0, region)
            eb.tail = reshape(eb.tail, k, 0, region)
    bpy.ops.object.mode_set(mode="OBJECT")
    for a in bpy.data.actions:
        for fc in a.fcurves:
            if fc.data_path.endswith(".location"):
                for kp in fc.keyframe_points:
                    kp.co.y *= k
                    kp.handle_left.y *= k
                    kp.handle_right.y *= k


def load_rig():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=RIG)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    for o in [o for o in bpy.data.objects if o.type != "ARMATURE"]:
        bpy.data.objects.remove(o)
    for a in list(bpy.data.actions):
        if a.name not in CLIPS:
            bpy.data.actions.remove(a)
    for a in bpy.data.actions:
        a.use_fake_user = True
    if arm.animation_data:
        arm.animation_data.action = None
    return arm


def main():
    with open(RECIPES) as f:
        data = json.load(f)
    chars = data["characters"]
    names = ONLY.split(",") if ONLY else list(chars)
    os.makedirs(OUT, exist_ok=True)
    for name in names:
        recipe = chars[name]
        arm = load_rig()
        reproportion_rig(arm, *proportions(recipe.get("build", "teen")))
        parts, hc, R = build(recipe)
        obj, tris = assemble(recipe, name, arm, parts, hc, R)
        path = os.path.join(OUT, name.lower() + ".glb")
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_animations=True,
                                  export_animation_mode="ACTIONS", export_skins=True, export_yup=True,
                                  export_apply=False)
        print(f"GEN {name}: {tris} triangles -> {path}")
        if BLEND:
            bpy.ops.wm.save_as_mainfile(filepath=BLEND.replace(".blend", f"_{name.lower()}.blend"))


main()
