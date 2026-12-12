"""Parametric overworld characters: one low-poly, rigged and animated GLB per recipe.

    blender -b --factory-startup -P tools/blender/characters/generate.py -- \
        [recipes.json] [--out godot/assets/characters/generated] [--only NAME,NAME] [--blend /tmp/x.blend]

A recipe (tools/blender/characters/recipes_bpee.json) names a build (child, teen, adult,
stout, elder), a skin colour, a hairstyle, an optional hat, a top, a bottom, shoes, an eye
style and colours. The script builds the body from simple parts sized to those parameters,
skins them to the rig of Quaternius's Ultimate Animated Character Pack (CC0, already in
godot/assets/quaternius_characters) and keeps that pack's clips, so a generated character
drops into CharacterModel like the pack's own models: same bones (Foot.L, Hips...), same
clips (Idle, Walk, Run, Jump, SitDown), materials named for what they are (Skin, Hair,
Shirt, Pants, Shoes, Hat, Coat, Accent) so a look can still recolour them.

The face is a texture, not geometry: a small atlas with one cell per expression (neutral,
happy, surprised, angry), drawn here in the recipe's eye style and colours. The Face
material shows the first cell; a client switches expression by moving the material's UV
offset a quarter of the way across per expression.

Budget: about 1,500 triangles, one 512x128 texture, 9 materials. The pack's own models are
3,200 triangles; image-to-3D results were 50k+.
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
RECIPES = argv[0] if argv else os.path.join(os.path.dirname(__file__), "recipes_bpee.json")

# ---------------------------------------------------------------------------- builds
# Proportions relative to the rig (a 3.2 unit tall T-pose; the client scales to tiles).
# head: head size; torso: shoulder/waist width; depth: front-to-back; belly: extra at the
# waist; limb: arm and leg thickness; hips: skirt/hip flare; stoop: head forward (elders).

BUILDS = {
    "child": dict(head=1.10, torso=0.88, depth=0.95, belly=0.0, limb=0.85, hips=1.0, stoop=0.0),
    "teen":  dict(head=1.00, torso=0.95, depth=1.00, belly=0.0, limb=0.92, hips=1.0, stoop=0.0),
    "adult": dict(head=0.90, torso=1.05, depth=1.05, belly=0.0, limb=1.00, hips=1.0, stoop=0.0),
    "woman": dict(head=0.92, torso=0.95, depth=1.00, belly=0.0, limb=0.90, hips=1.12, stoop=0.0),
    "stout": dict(head=0.92, torso=1.25, depth=1.35, belly=0.30, limb=1.20, hips=1.15, stoop=0.0),
    "elder": dict(head=0.90, torso=1.00, depth=1.05, belly=0.08, limb=0.95, hips=1.05, stoop=0.06),
}

# ---------------------------------------------------------------------------- helpers


def hexc(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) / 255 for i in (0, 2, 4))


def lin(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


class Part:
    """A bmesh plus, per vertex, the bones it may follow (weighted by distance)."""

    def __init__(self, bones, material):
        self.bm = bmesh.new()
        self.bones = bones
        self.material = material
        self.face_mat = {}   # face index -> material name, when a part has several
        self.uv = None


def ring(c, axis, rx, ry, n, phase=0.0):
    """n points round centre c, in the plane normal to axis; rx along the side, ry the other way."""
    axis = Vector(axis).normalized()
    up = Vector((0, 0, 1)) if abs(axis.z) < 0.9 else Vector((0, 1, 0))
    a = axis.cross(up).normalized()     # side
    b = axis.cross(a).normalized()      # front/back or up/down
    pts = []
    for i in range(n):
        t = 2 * math.pi * (i + phase) / n
        pts.append(Vector(c) + a * (math.cos(t) * rx) + b * (math.sin(t) * ry))
    return pts


def tube(part, rings, n=8, caps=(True, True), mats=None):
    """A tube through rings [(centre, axis, rx, ry)], segment i in mats[i] (optional)."""
    bm = part.bm
    loops = [[bm.verts.new(p) for p in ring(c, ax, rx, ry, n)] for c, ax, rx, ry in rings]
    for i in range(len(loops) - 1):
        for j in range(n):
            f = bm.faces.new((loops[i][j], loops[i][(j + 1) % n], loops[i + 1][(j + 1) % n], loops[i + 1][j]))
            if mats:
                f.material_index = 0
                part.face_mat[f] = mats[i]
    for k, cap in ((0, caps[0]), (-1, caps[1])):
        if cap:
            f = bm.faces.new(loops[k])
            if mats:
                part.face_mat[f] = mats[0 if k == 0 else -1]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


def ellipsoid(part, c, r, segs=10, rings_=6, keep=None, mat=None):
    """An ellipsoid; keep(x, y, z) on the unit sphere decides which vertices stay."""
    bm = part.bm
    res = bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings_, radius=1.0)
    verts = res["verts"]
    if keep:
        gone = [v for v in verts if not keep(v.co.x, v.co.y, v.co.z)]
        bmesh.ops.delete(bm, geom=gone, context="VERTS")
        verts = [v for v in verts if v.is_valid]
    for v in verts:
        v.co = Vector((c[0] + v.co.x * r[0], c[1] + v.co.y * r[1], c[2] + v.co.z * r[2]))
    if mat:
        for f in {f for v in verts for f in v.link_faces}:
            part.face_mat[f] = mat
    return verts


def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-9)))
    return (p - (a + ab * t)).length


# ---------------------------------------------------------------------------- face atlas

CELL = 128
EXPRESSIONS = ("neutral", "happy", "surprised", "angry")


def draw_face(recipe, name):
    """A 512x128 RGBA atlas, one cell per expression; transparent but for the features."""
    W, H = CELL * len(EXPRESSIONS), CELL
    img = np.zeros((H, W, 4), np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32) + 0.5

    eyes = recipe.get("eyes", {})
    style = eyes.get("style", "round")
    iris = hexc(eyes.get("colour", "#202028"))
    brow = hexc(recipe.get("brows", recipe.get("hair", {}).get("colour", "#302020")))
    mouth = hexc("#7a2e2e")
    dark = hexc("#18181c")
    white = (1, 1, 1)

    def put(mask, rgb):
        img[mask] = (*rgb, 1.0)

    def oval(cx, cy, rx, ry, rgb):
        put(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1, rgb)

    def line(x0, y0, x1, y1, w, rgb):
        d = np.array([x1 - x0, y1 - y0], np.float32)
        L2 = max(float(d @ d), 1e-6)
        t = np.clip(((xx - x0) * d[0] + (yy - y0) * d[1]) / L2, 0, 1)
        put((xx - (x0 + t * d[0])) ** 2 + (yy - (y0 + t * d[1])) ** 2 <= (w / 2) ** 2, rgb)

    def arc(cx, cy, rx, ry, a0, a1, w, rgb, n=12):
        pts = [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in np.linspace(a0, a1, n)]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            line(x0, y0, x1, y1, w, rgb)

    # Image rows go up (Blender's pixel order), so y is up the face. Features sit low on the
    # face like the sprites': eyes a little under the middle, mouth near the chin.
    ex, ey, mx, my = 27, 56, 0, 28
    for k, expr in enumerate(EXPRESSIONS):
        o = k * CELL + CELL / 2
        big = 1.25 if expr == "surprised" else 1.0
        for side in (-1, 1):
            cx = o + side * ex
            if expr == "happy" and style != "closed":
                arc(cx, ey - 4, 9, 9, 0.15, math.pi - 0.15, 4, dark)            # ^ eyes
            elif style in ("round", "lashes", "big"):
                rx, ry = (8, 12) if style != "big" else (10, 14)
                oval(cx, ey, rx * big, ry * big, dark)
                oval(cx, ey - 2, (rx - 3) * big, (ry - 4) * big, iris)
                oval(cx + 2.5 * side * -1 + 1, ey + 5 * big, 2.6, 3.2, white)  # catchlight
                if style == "lashes":
                    line(cx + side * 6, ey + 9, cx + side * 13, ey + 13, 3, dark)
            elif style == "narrow":
                line(cx - 8, ey, cx + 8, ey, 4 * big, dark)
            elif style == "dot":
                oval(cx, ey, 4.5 * big, 5.5 * big, dark)
            elif style == "closed":
                arc(cx, ey + 3, 9, 6, math.pi + 0.2, 2 * math.pi - 0.2, 4, dark)
            # brows
            if expr == "angry":
                line(cx - side * 2 + side * -9, ey + 22, cx + side * 9, ey + 15, 5, brow)
            elif expr == "surprised":
                arc(cx, ey + 20, 10, 4, 0.3, math.pi - 0.3, 4, brow)
            elif recipe.get("brows_always"):
                line(cx - 9, ey + 19, cx + 9, ey + 19, 4, brow)
        # mouth
        if expr == "neutral":
            line(o + mx - 6, my, o + mx + 6, my, 3, mouth)
        elif expr == "happy":
            oval(o + mx, my, 10, 7, mouth)
            put((yy > my) & (((xx - o - mx) / 10) ** 2 + ((yy - my) / 7) ** 2 <= 1), (0, 0, 0))
            img[(yy > my) & (((xx - o - mx) / 10.5) ** 2 + ((yy - my) / 7.5) ** 2 <= 1), 3] = 0
            line(o + mx - 10, my, o + mx + 10, my, 3, mouth)
        elif expr == "surprised":
            oval(o + mx, my - 2, 6, 8, mouth)
        elif expr == "angry":
            arc(o + mx, my - 8, 9, 6, 0.4, math.pi - 0.4, 3, mouth)
        if recipe.get("glasses"):
            for side in (-1, 1):
                arc(o + side * ex, ey, 14, 14, 0, 2 * math.pi, 3, hexc(recipe["glasses"]), n=20)
            line(o - ex + 14, ey + 2, o + ex - 14, ey + 2, 3, hexc(recipe["glasses"]))
        if recipe.get("blush"):
            for side in (-1, 1):
                m = ((xx - o - side * 36) / 9) ** 2 + ((yy - 38) / 4) ** 2 <= 1
                m &= img[..., 3] == 0
                img[m] = (*hexc(recipe["blush"]), 0.7)

    im = bpy.data.images.new("face", W, H, alpha=True)
    im.pixels.foreach_set(img.ravel())
    im.pack()
    return im


# ---------------------------------------------------------------------------- materials


def material(name, rgb, image=None, rough=0.85):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    if image is None:
        bsdf.inputs["Base Color"].default_value = (*lin(rgb), 1)
    else:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        tex.interpolation = "Linear"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        try:
            m.surface_render_method = "BLENDED"
        except AttributeError:
            pass
    return m


# ---------------------------------------------------------------------------- the body


def build(recipe, name, arm):
    b = BUILDS[recipe.get("build", "teen")]
    parts = []
    bone = {bb.name: (arm.matrix_world @ bb.head_local, arm.matrix_world @ bb.tail_local) for bb in arm.data.bones}

    top = recipe.get("top", {})
    bottom = recipe.get("bottom", {})
    coat = recipe.get("coat")
    tstyle = top.get("style", "tshirt")
    bstyle = bottom.get("style", "pants")
    limb = b["limb"]
    T, D = b["torso"], b["depth"]

    # torso: hips to the base of the neck; front is -Y
    torso = Part(["Hips", "Abdomen", "Torso", "Neck"], "Shirt")
    bw = b["belly"]
    hipw = 0.30 * max(T, b["hips"] * 0.95)
    rings = [
        ((0, 0.03, 0.92), (0, 0, 1), hipw, 0.19 * D),
        ((0, 0.03 - 0.08 * bw, 1.20), (0, 0, 1), 0.27 * T + 0.12 * bw, 0.18 * D + 0.14 * bw),
        ((0, 0.03 - 0.05 * bw, 1.55), (0, 0, 1), 0.29 * T + 0.06 * bw, 0.19 * D + 0.06 * bw),
        ((0, 0.02, 1.88), (0, 0, 1), 0.30 * T, 0.18 * D),
        ((0, 0.02, 2.02), (0, 0, 1), 0.14, 0.11),
    ]
    mats = ["Pants", "Shirt", "Shirt", "Shirt"]
    if tstyle == "dress":
        mats[0] = "Shirt"
    tube(torso, rings, n=10, mats=mats)
    parts.append(torso)

    # neck
    neck = Part(["Neck"], "Skin")
    tube(neck, [((0, 0.02, 1.98), (0, 0, 1), 0.10, 0.09), ((0, 0.02, 2.12), (0, 0, 1), 0.10, 0.09)], n=8)
    parts.append(neck)

    # head
    hs = b["head"]
    R = 0.56 * hs
    hc = Vector((0, 0.02 - b["stoop"], 2.06 + R * 0.92))
    head = Part(["Head"], "Skin")
    ellipsoid(head, hc, (R * 1.02, R * 0.95, R), segs=14, rings_=9)
    parts.append(head)
    # ears
    for s in (-1, 1):
        ear = Part(["Head"], "Skin")
        ellipsoid(ear, (hc.x + s * R * 1.0, hc.y + 0.02, hc.z - 0.05 * R), (0.06 * hs, 0.08 * hs, 0.12 * hs), segs=6, rings_=4)
        parts.append(ear)

    # face decal: the front of a slightly larger sphere, planar-mapped onto one atlas cell
    face = Part(["Head"], "Face")
    fv = ellipsoid(face, hc, (R * 1.035, R * 0.985, R * 1.015), segs=24, rings_=14,
                   keep=lambda x, y, z: y < -0.25 and -0.85 < z < 0.6)
    face.uv = lambda co: (((co.x - hc.x) / (R * 0.9) * 0.5 + 0.5) / len(EXPRESSIONS),
                          (co.z - hc.z) / (R * 0.9) * 0.5 + 0.5)
    parts.append(face)

    # hair
    hair = recipe.get("hair", {})
    hstyle = hair.get("style", "short")
    if hstyle != "bald":
        front = {"short": 0.42, "spiky": 0.40, "long": 0.38, "bob": 0.30, "ponytail": 0.40, "twintails": 0.40,
                 "bun": 0.42, "afro": 0.40, "receding": 0.70, "swept": 0.36}.get(hstyle, 0.4)
        back = {"short": -0.35, "long": -0.6, "bob": -0.75, "receding": -0.3, "afro": -0.55}.get(hstyle, -0.4)
        side = {"bob": -0.55, "long": -0.45}.get(hstyle, -0.05)

        # under a hat only the hair below its rim is kept, so the two never fight
        hat_ = recipe.get("hat") or {}
        hair_top = {"beanie": 0.32, "cap": 0.25, "sunhat": 0.3}.get(hat_.get("style"), 2.0)

        def keep(x, y, z, front=front, back=back, side=side, top=hair_top):
            # the hairline: high over the forehead, at the ears on the sides, low at the back
            cut = side + (front - side) * (-y) ** 1.5 if y <= 0 else side + (back - side) * y
            return cut < z < top

        h = Part(["Head"], "Hair")
        puff = 1.25 if hstyle == "afro" else 1.07
        ellipsoid(h, hc + Vector((0, 0.01, 0.03 * R)), (R * 1.07 * puff, R * 1.03 * puff, R * 1.06 * puff),
                  segs=14, rings_=9, keep=keep)
        parts.append(h)
        if hstyle == "spiky":
            for i, (ax, az) in enumerate([(-0.6, 0.6), (0, 0.9), (0.6, 0.6), (-0.35, 0.2), (0.35, 0.2)]):
                sp = Part(["Head"], "Hair")
                d = Vector((ax, 0.55, az)).normalized()
                base = hc + d * R * 0.9
                tube(sp, [(base, d, 0.16 * hs, 0.12 * hs), (base + d * 0.32 * hs, d, 0.01, 0.01)], n=5)
                parts.append(sp)
        if hstyle == "long":
            lb = Part(["Head", "Neck", "Torso"], "Hair")
            tube(lb, [(hc + Vector((0, 0.25 * R, -0.2 * R)), (0, 0, -1), R * 0.95, R * 0.55),
                      (hc + Vector((0, 0.35 * R, -1.15 * R)), (0, 0, -1), R * 0.8, R * 0.35)], n=10)
            lb.bones = ["Head"]
            parts.append(lb)
        if hstyle == "ponytail":
            p = Part(["Head"], "Hair")
            ellipsoid(p, hc + Vector((0, 0.95 * R, 0.0)), (0.17 * hs, 0.17 * hs, 0.35 * hs), segs=8, rings_=5)
            parts.append(p)
        if hstyle == "twintails":
            for s in (-1, 1):
                p = Part(["Head"], "Hair")
                ellipsoid(p, hc + Vector((s * 1.05 * R, 0.25 * R, -0.15 * R)), (0.14 * hs, 0.14 * hs, 0.32 * hs), segs=8, rings_=5)
                parts.append(p)
                if hair.get("ties"):
                    t = Part(["Head"], "Accent")
                    ellipsoid(t, hc + Vector((s * 1.0 * R, 0.25 * R, 0.18 * R)), (0.08, 0.08, 0.06), segs=6, rings_=4)
                    parts.append(t)
        if hstyle == "bun":
            p = Part(["Head"], "Hair")
            ellipsoid(p, hc + Vector((0, 0.45 * R, 0.95 * R)), (0.24 * hs, 0.22 * hs, 0.2 * hs), segs=8, rings_=5)
            parts.append(p)

    # beard
    if recipe.get("beard"):
        bd = Part(["Head"], "Hair")
        ellipsoid(bd, hc + Vector((0, -0.55 * R, -0.62 * R)), (R * 0.62, R * 0.35, R * 0.32), segs=10, rings_=5,
                  keep=lambda x, y, z: y < 0.2)
        parts.append(bd)

    # hat
    hat = recipe.get("hat")
    if hat:
        hst = hat["style"]
        hp = Part(["Head"], "Hat")
        if hst in ("beanie", "cap", "sunhat", "nurse"):
            lift = {"beanie": 0.18, "cap": 0.08, "sunhat": 0.1, "nurse": 0.35}[hst]
            ellipsoid(hp, hc + Vector((0, 0.02, 0.06 * R)), (R * 1.12, R * 1.10, R * 1.12), segs=14, rings_=9,
                      keep=lambda x, y, z, lift=lift: z > lift)
        if hst == "beanie":   # Brendan's knit hat: a dome with a band and a knot at the back
            band = Part(["Head"], "Accent")
            tube(band, [(hc + Vector((0, 0.02, 0.16 * R)), (0, 0, 1), R * 1.15, R * 1.13),
                        (hc + Vector((0, 0.02, 0.40 * R)), (0, 0, 1), R * 1.09, R * 1.07)], n=14, caps=(False, False))
            parts.append(band)
            knot = Part(["Head"], "Hat")
            ellipsoid(knot, hc + Vector((0, 1.05 * R, 0.5 * R)), (0.16, 0.12, 0.14), segs=6, rings_=4)
            parts.append(knot)
        if hst == "cap":
            brim = Part(["Head"], "Hat")
            ellipsoid(brim, hc + Vector((0, -0.95 * R, 0.12 * R)), (R * 0.85, R * 0.6, 0.04), segs=10, rings_=4)
            parts.append(brim)
        if hst == "sunhat":
            brim = Part(["Head"], "Hat")
            ellipsoid(brim, hc + Vector((0, 0.0, 0.15 * R)), (R * 1.75, R * 1.75, 0.04), segs=14, rings_=4)
            parts.append(brim)
        if hst == "band":
            tube(hp, [(hc + Vector((0, 0.02, 0.25 * R)), (0, 0, 1), R * 1.16, R * 1.12),
                      (hc + Vector((0, 0.02, 0.5 * R)), (0, 0, 1), R * 1.08, R * 1.04)], n=14, caps=(False, False))
            if hat.get("bow"):
                for s in (-1, 1):
                    bo = Part(["Head"], "Hat")
                    ellipsoid(bo, hc + Vector((s * 0.22 * R, 0.0, 1.05 * R)), (0.16 * hs, 0.07, 0.12 * hs), segs=6, rings_=4)
                    parts.append(bo)
        if hst == "nurse":
            pass
        parts.append(hp)

    # arms (T-pose along X)
    sleeve = {"tshirt": 0.62, "longsleeve": 1.22, "tank": 0.30, "dress": 0.55}.get(tstyle, 0.62)
    if coat:
        sleeve = 1.22
    for s, side in ((1, "L"), (-1, "R")):
        a = Part([f"Shoulder.{side}", f"UpperArm.{side}", f"LowerArm.{side}"], "Skin")
        xs = [0.24, 0.40, sleeve, sleeve + 0.01, 0.85, 1.24]
        xs = sorted(set(round(x, 3) for x in xs))
        rr = lambda x: (0.115 - 0.03 * (x - 0.24)) * limb
        ringl = [((s * x, 0.02, 1.84), (s, 0, 0), rr(x) * (1.12 if x <= sleeve + 0.005 else 1.0), rr(x)) for x in xs]
        armmat = "Coat" if coat else "Shirt"
        mats = [armmat if xs[i + 1] <= sleeve + 0.005 else "Skin" for i in range(len(xs) - 1)]
        tube(a, ringl, n=8, mats=mats)
        parts.append(a)
        hand = Part([f"Fist.{side}"], "Skin")
        ellipsoid(hand, (s * 1.34, 0.02, 1.84), (0.13 * limb, 0.10 * limb, 0.11 * limb), segs=8, rings_=5)
        parts.append(hand)

    # legs
    pant = {"pants": 0.14, "shorts": 0.62, "skirt": 2.0, "dress": 2.0, "longskirt": 2.0}.get(bstyle, 0.14)
    if tstyle == "dress":
        pant = 2.0
    for s, side in ((1, "L"), (-1, "R")):
        lg = Part([f"UpperLeg.{side}", f"LowerLeg.{side}"], "Skin")
        zs = sorted({1.0, 0.85, pant, pant - 0.01, 0.55, 0.12} - {2.0, 1.99})
        zs = [z for z in zs if 0.1 <= z <= 1.0][::-1]
        rr = lambda z: (0.10 + 0.06 * (z - 0.12)) * limb * (b["hips"] if z > 0.8 else 1.0)
        ringl = [((s * 0.26, 0.03, z), (0, 0, -1), rr(z) * (1.1 if z >= pant else 1.0), rr(z) * (1.1 if z >= pant else 1.0)) for z in zs]
        mats = ["Pants" if zs[i + 1] >= pant - 0.005 else "Skin" for i in range(len(zs) - 1)]
        tube(lg, ringl, n=8, mats=mats)
        parts.append(lg)
        shoe = Part([f"Foot.{side}"], "Shoes")
        ellipsoid(shoe, (s * 0.26, -0.06, 0.09), (0.15 * limb, 0.24, 0.11), segs=8, rings_=5,
                  keep=None)
        parts.append(shoe)

    # skirts and coats: cones from the waist, following the hips
    if bstyle in ("skirt", "longskirt") or tstyle == "dress":
        sk = Part(["Hips", "UpperLeg.L", "UpperLeg.R"], "Shirt" if tstyle == "dress" else "Pants")
        low = 0.25 if bstyle == "longskirt" else 0.55
        tube(sk, [((0, 0.03, 1.22), (0, 0, -1), 0.27 * T + 0.1 * bw, 0.19 * D + 0.1 * bw),
                  ((0, 0.03, low), (0, 0, -1), 0.50 * b["hips"], 0.40 * D)], n=12, caps=(False, False))
        sk.leg_share = 0.7
        parts.append(sk)
    if coat:
        c = Part(["Hips", "Abdomen", "Torso", "UpperLeg.L", "UpperLeg.R"], "Coat")
        tube(c, [((0, 0.02, 1.92), (0, 0, -1), 0.315 * T, 0.195 * D),
                 ((0, 0.03 - 0.05 * bw, 1.55), (0, 0, -1), 0.305 * T + 0.06 * bw, 0.205 * D + 0.06 * bw),
                 ((0, 0.03 - 0.08 * bw, 1.20), (0, 0, -1), 0.29 * T + 0.12 * bw, 0.20 * D + 0.14 * bw),
                 ((0, 0.03, 0.92), (0, 0, -1), 0.36 * b["hips"], 0.24 * D),
                 ((0, 0.03, 0.50), (0, 0, -1), 0.44 * b["hips"], 0.30 * D)], n=10, caps=(False, False))
        c.leg_share = 0.9
        parts.append(c)
        # the shirt shows in a V at the front: a small shirt-coloured panel
        v = Part(["Torso"], "Shirt")
        tube(v, [((0, -0.17 * D, 1.88), (0, 1, 0), 0.10, 0.005), ((0, -0.15 * D, 1.88), (0, 1, 0), 0.10, 0.005)], n=3)
        parts.append(v)

    # belt/accent stripe
    if recipe.get("belt"):
        bt = Part(["Hips", "Abdomen"], "Accent")
        tube(bt, [((0, 0.03, 0.96), (0, 0, 1), hipw * 1.04, 0.19 * D * 1.06 + 0.02 * bw),
                  ((0, 0.03 - 0.03 * bw, 1.06), (0, 0, 1), (0.27 * T + 0.04 * bw) * 1.05, (0.18 * D + 0.05 * bw) * 1.07)],
             n=10, caps=(False, False))
        parts.append(bt)
    return parts, bone


def assemble(recipe, name, arm, parts, bone):
    colours = {
        "Skin": recipe.get("skin", "#EDBA99"),
        "Hair": recipe.get("hair", {}).get("colour", "#3a2a20"),
        "Shirt": recipe.get("top", {}).get("colour", "#c03030"),
        "Pants": recipe.get("bottom", {}).get("colour", "#303040"),
        "Shoes": recipe.get("shoes", "#2a2a2a"),
        "Hat": (recipe.get("hat") or {}).get("colour", "#ffffff"),
        "Accent": recipe.get("accent", "#d04040"),
        "Coat": (recipe.get("coat") or {}).get("colour", "#f2f2ee") if recipe.get("coat") else "#f2f2ee",
    }
    face_img = draw_face(recipe, name)
    mats = {k: material(k, hexc(v)) for k, v in colours.items()}
    mats["Face"] = material("Face", (1, 1, 1), image=face_img, rough=0.6)
    order = list(mats)

    me = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new("Body", me)
    bpy.context.scene.collection.objects.link(obj)
    for k in order:
        me.materials.append(mats[k])

    big = bmesh.new()
    uv = big.loops.layers.uv.new("UVMap")
    weights = []   # per vertex of big: {bone: w}
    for p in parts:
        p.bm.verts.ensure_lookup_table()
        vmap = {}
        for v in p.bm.verts:
            nv = big.verts.new(v.co)
            vmap[v] = nv
            # inverse-distance blend of the part's bones; the two nearest win
            ds = []
            for bn in p.bones:
                h, t = bone[bn]
                d = seg_dist(v.co, h, t)
                if getattr(p, "leg_share", None) and bn.startswith("UpperLeg"):
                    d = d / p.leg_share
                ds.append((d, bn))
            ds.sort()
            ds = ds[:2]
            ws = [(1 / (d * d + 1e-3) ** 2, bn) for d, bn in ds]
            tot = sum(w for w, _ in ws)
            weights.append({bn: w / tot for w, bn in ws if w / tot > 0.02})
        for f in p.bm.faces:
            nf = big.faces.new([vmap[v] for v in f.verts])
            nf.material_index = order.index(p.face_mat.get(f, p.material))
            nf.smooth = True
            for l in nf.loops:
                l[uv].uv = p.uv(l.vert.co) if p.uv else (0.99, 0.99)
        p.bm.free()
    big.verts.index_update()
    big.to_mesh(me)
    big.free()

    for bn in arm.data.bones.keys():
        obj.vertex_groups.new(name=bn)
    for i, wd in enumerate(weights):
        for bn, w in wd.items():
            obj.vertex_groups[bn].add([i], w, "REPLACE")
    obj.parent = arm
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    tris = sum(len(f.vertices) - 2 for f in me.polygons)
    return obj, tris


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
        parts, bone = build(recipe, name, arm)
        obj, tris = assemble(recipe, name, arm, parts, bone)
        path = os.path.join(OUT, name.lower() + ".glb")
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_animations=True,
                                  export_animation_mode="ACTIONS", export_skins=True, export_yup=True,
                                  export_apply=False)
        print(f"GEN {name}: {tris} triangles -> {path}")
        if BLEND:
            bpy.ops.wm.save_as_mainfile(filepath=BLEND.replace(".blend", f"_{name.lower()}.blend"))


main()
