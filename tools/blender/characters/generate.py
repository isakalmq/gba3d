"""Parametric overworld characters: one rigged, animated GLB per recipe.

    blender -b --factory-startup -P tools/blender/characters/generate.py -- \
        [recipes.json] [--out godot/assets/characters/generated] [--only NAME,NAME] [--blend /tmp/x.blend] [--draft]

The style is a soft vinyl toy: a big round head, a short round body, stubby limbs with
mitten hands, glossy 3D eyes, chunky hair with a fringe, matte pastel colours.
Profiles, sweeps and fitted surfaces form the control meshes for a single subdivision pass.

A recipe (tools/blender/characters/recipes_bpee.json) names a build (child, teen, adult, slim,
broad, wide, woman, plump, stout, elder, potbelly), a skin colour, hair, an optional hat, eyes, a top, a bottom, shoes and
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
expression (neutral, happy, surprised, angry, shut) with the brows and blush, and the eyes
too for the line styles (narrow, closed). Round eyes are geometry. A client switches
expression by moving the Face material's UV offset a fifth of the way across per step, and
leaves out the eyes' own materials (Eyes, Iris, Pupil) in the shut one.
"""

import json
import math
import os
import re
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from contact import bake_contact
from faces import eye_layout, face_parts
from hair import hair_parts
from poses import pose_arms, stand, stoop
from swimming import WATERLINE, swimmer_parts
from wardrobe import clothing_parts
from shapes import hexc, step

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
RIG = os.path.join(ROOT, "godot/assets/quaternius_characters/Casual2_Male.glb")
CLIPS = ("Idle", "Walk", "Run", "Jump", "SitDown")
# Use the same linear palette scale as the rest of the Blender assets.
with open(os.path.join(ROOT, "tools/blender/littleroot_house.py")) as f:
    GAME_EXPOSURE = float(re.search(r"^GAME_EXPOSURE = ([0-9.]+)", f.read(), re.M).group(1))

# The game's light leaves skin a good deal darker than its colour here. It gets this much more
# than the rest, and the whites of the eyes with it.
SKIN_LIGHT = 1.22
# How far the face looks up, in degrees. The camera looks down at 52.
GAZE = 25
# How much lower what is drawn on the face is at its outer end, per unit across. The camera
# still sees the face from above, which lifts what lies further round the head.
FACE_TILT = 0.24

# ---------------------------------------------------------------------------- arguments

argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []


def opt(name, default=None):
    if name in argv:
        i = argv.index(name)
        v = argv[i + 1]
        del argv[i : i + 2]
        return v
    return default


OUT = opt("--out", os.path.join(ROOT, "godot/assets/characters/generated"))
ONLY = opt("--only")
BLEND = opt("--blend")
SUBDIV = int(opt("--subdiv", "1"))
# Leaves out the baked contact shade, which takes most of the time.
DRAFT = "--draft" in argv
if DRAFT:
    argv.remove("--draft")
RECIPES = argv[0] if argv else os.path.join(os.path.dirname(__file__), "recipes_bpee.json")

# ---------------------------------------------------------------------------- builds
# Proportions in the rig's units (a 3.2 unit tall T-pose; the client scales to tiles).
# The jaw sits just over the neck. Aspect is the head's height / width.
# Shoulder and stance offsets move the entire joint chains as well as the mesh.
BUILDS = {
    "child": dict(head=0.761, aspect=0.925, jaw=1.82, jowl=0.13, legs=0.57, shoulder=0.00, stance=0.015),
    "teen": dict(head=0.675, aspect=1.00, jaw=1.99, jowl=0.06, legs=0.70, shoulder=0.00, stance=0.010),
    "adult": dict(head=0.575, aspect=1.03, jaw=2.045, jowl=0.06, legs=0.74, shoulder=0.10, stance=0.010),
    "broad": dict(head=0.575, aspect=1.03, jaw=2.045, jowl=0.06, legs=0.74, shoulder=0.185, stance=0.035),
    "slim": dict(head=0.575, aspect=1.06, jaw=2.045, jowl=0.04, legs=0.76, shoulder=0.045, stance=0.000),
    "wide": dict(head=0.575, aspect=1.03, jaw=2.045, jowl=0.06, legs=0.74, shoulder=0.265, stance=0.060),
    "woman": dict(head=0.640, aspect=1.02, jaw=1.98, jowl=0.06, legs=0.70, shoulder=0.00, stance=0.010),
    "plump": dict(head=0.690, aspect=0.94, jaw=1.95, jowl=0.09, legs=0.70, shoulder=0.18, stance=0.045),
    "stout": dict(head=0.795, aspect=0.80, jaw=1.79, jowl=0.08, legs=0.724, shoulder=0.374, stance=0.172),
    "elder": dict(head=0.650, aspect=0.95, jaw=1.95, jowl=0.09, legs=0.65, shoulder=0.04, stance=0.010),
    "potbelly": dict(head=0.650, aspect=0.95, jaw=1.95, jowl=0.09, legs=0.65, shoulder=0.12, stance=0.035),
}


# ---------------------------------------------------------------------------- helpers


def lin(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-9)))
    return (p - (a + ab * t)).length


# ---------------------------------------------------------------------------- face atlas

CELL = 128
EXPRESSIONS = ("neutral", "happy", "surprised", "angry", "shut")


def draw_face(recipe):
    """An atlas on the skin colour, one cell per expression."""
    W, H = CELL * len(EXPRESSIONS), CELL
    skin = hexc(recipe.get("skin", "#F2C8A8"))
    img = np.zeros((H, W, 4), np.float32)
    img[...] = (*skin, 1.0)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32) + 0.5

    style = recipe.get("eyes", {}).get("style", "round")
    brow = hexc(recipe.get("brows", recipe.get("hair", {}).get("colour", "#302020")))
    dark = hexc("#2a1e1e")

    def put(mask, rgb, a=1.0):
        img[mask, :3] = img[mask, :3] * (1 - a) + np.array(rgb, np.float32) * a

    def line(x0, y0, x1, y1, w, rgb):
        d = np.array([x1 - x0, y1 - y0], np.float32)
        L2 = max(float(d @ d), 1e-6)
        t = np.clip(((xx - x0) * d[0] + (yy - y0) * d[1]) / L2, 0, 1)
        put((xx - (x0 + t * d[0])) ** 2 + (yy - (y0 + t * d[1])) ** 2 <= (w / 2) ** 2, rgb)

    def tilted(side, middle, points, w, rgb):
        """A line with its outer end lower, so that it is level as the camera sees it."""
        points = [(x, y - FACE_TILT * side * (x - middle)) for x, y in points]
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            line(x0, y0, x1, y1, w, rgb)

    def curve(cx, cy, rx, ry, a0, a1, n=14):
        return [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in np.linspace(a0, a1, n)]

    # Pixel rows go up (Blender's order), so y is up the face. The cell spans the head's
    # width (see the planar UVs in assemble), with the eyes where the 3D eyes sit.
    x, z, ew, eh, _, _ = eye_layout(recipe)
    ex, ey = x * CELL / 2, (1 + z) * CELL / 2
    for k, expr in enumerate(EXPRESSIONS):
        o = k * CELL + CELL / 2
        if recipe.get("blush"):
            for s in (-1, 1):
                fade = np.exp(-(((xx - o - s * (ex + 8)) / 10) ** 2) - ((yy - ey + 14) / 6) ** 2)
                alpha = 0.30 * fade[..., None]
                img[..., :3] += (hexc(recipe["blush"]) - img[..., :3]) * alpha
        for s in (-1, 1):
            cx = o + s * ex
            if style in ("round", "big", "lashes"):
                # Soft contact at the recessed eye rim, strongest under the brow.
                u, v = (xx - cx) / (ew * CELL / 2), (yy - ey) / (eh * CELL / 2)
                rim = np.exp(-(((np.hypot(u, v) - 0.965) / 0.146) ** 2))
                shade = (0.28 + 0.17 * np.clip(v, -1, 1)) * rim
                img[..., :3] *= 1 - shade[..., None] * np.array([0.75, 0.94, 1.0])
            if style == "narrow" and expr not in ("happy", "shut"):
                tilted(s, cx, [(cx - 8, ey), (cx + 8, ey)], 4, dark)
            elif style in ("narrow", "closed"):
                tilted(s, cx, curve(cx, ey - 3, 8, 6, 0.25, math.pi - 0.25), 3.5, dark)  # ^ eyes
            elif expr == "shut":
                # The lid, down: a curve along the lower rim of the eye.
                rx, ry = 0.92 * ew * CELL / 2, 0.62 * eh * CELL / 2
                tilted(s, cx, curve(cx, ey, rx, ry, math.pi + 0.15, math.tau - 0.15), 3.6, dark)
            stern = recipe.get("brows_always") == "stern"
            if expr == "angry":
                tilted(s, cx, [(cx - s * 11, ey + 14), (cx + s * 9, ey + 23)], 4.5, brow)
            elif expr == "surprised":
                tilted(s, cx, curve(cx, ey + 22, 9, 5, 0.3, math.pi - 0.3), 3.5, brow)
            elif stern:
                tilted(s, cx, [(cx - s * 12, ey + 13.5), (cx + s * 11, ey + 23)], 5.2, brow)
            elif recipe.get("brows_always"):
                tilted(s, cx, curve(cx, ey + 19, 10, 3, 0.35, math.pi - 0.35), 3.8, brow)

    return packed_image("face", img)


def packed_image(name, pixels):
    im = bpy.data.images.new(name, pixels.shape[1], pixels.shape[0], alpha=False)
    im.pixels.foreach_set(pixels.ravel())
    im.pack()
    return im


# ---------------------------------------------------------------------------- materials

ROUGH = {
    "Eyes": 0.38,
    "Iris": 0.29,
    "Pupil": 0.13,
    "Glasses": 0.32,
    "Shoes": 0.5,
    "Hair": 0.55,
    "Lenses": 0.2,
    "Screen": 0.25,
    "Lens": 0.2,
}


def material(name, rgb, image=None, light=1.0):
    """light brightens it on top of the exposure that every material gets."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = ROUGH.get(name, 0.62)
    if image is None:
        bsdf.inputs["Base Color"].default_value = (*(v * GAME_EXPOSURE * light for v in lin(rgb)), 1)
    else:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        tex.interpolation = "Linear"
        # glTF stores this multiplier in baseColorFactor, as on untextured
        # skin. Keep the four atlas cells in their original sRGB colours.
        tint = nt.nodes.new("ShaderNodeMix")
        tint.data_type = "RGBA"
        tint.blend_type = "MULTIPLY"
        tint.inputs[0].default_value = 1
        tint.inputs[7].default_value = (GAME_EXPOSURE * light,) * 3 + (1,)
        nt.links.new(tex.outputs["Color"], tint.inputs[6])
        nt.links.new(tint.outputs[2], bsdf.inputs["Base Color"])
    return m


# ---------------------------------------------------------------------------- the body


def build(recipe):
    b = BUILDS[recipe.get("build", "teen")]
    R = b["head"]
    hc = Vector((0, -0.10 if recipe.get("build") == "elder" else -0.035, b["jaw"] + R * b["aspect"]))
    head = face_parts(recipe, b, hc) + hair_parts(recipe, b, hc)
    body = swimmer_parts if recipe.get("swims") else clothing_parts
    return head + body(recipe, b), hc, R


def trim_colours(recipe):
    """Colours of the smaller pieces, by material name. Only outfits that have them use them."""
    hat, top, jacket, bottom, gloves, bag, trainers, neckwear, goggles = (
        value if isinstance(value := recipe.get(key), dict) else {}
        for key in (
            "hat",
            "top",
            "jacket",
            "bottom",
            "gloves",
            "bag",
            "trainers",
            "neckwear",
            "goggles",
        )
    )
    wrist = gloves.get("wrist") or [None, None]
    found = {
        "Band": hat.get("band"),
        "Emblem": hat.get("emblem"),
        "Front": hat.get("front"),
        "Horns": hat.get("horns"),
        "Necklace": top.get("necklace"),
        "Mark": top.get("mark"),
        "Cuffs": top.get("cuff_colour"),
        "Sleeves": top.get("sleeve_colour"),
        "Lapel": jacket.get("lapels"),
        "Armband": jacket.get("bands"),
        "Edge": jacket.get("edge"),
        "Buckle": recipe.get("buckle"),
        "Pocket": jacket.get("pockets") or (top.get("pockets") if isinstance(top.get("pockets"), str) else None),
        "Goggles": goggles.get("colour"),
        "Foam": "#F4FAFF" if recipe.get("swims") else None,
        "Ring": recipe.get("ring"),
        "RingStripe": recipe.get("ring_stripes"),
        "Yoke": top.get("yoke") or jacket.get("yoke"),
        "HemBand": top.get("hem_colour") or jacket.get("hem_colour"),
        "Number": "#F8F8FC" if top.get("number") else None,
        "Digit": top.get("number"),
        "Net": "#F4F1E4" if recipe.get("holds") == "net" else None,
        "Pole": {"net": "#B98A4E", "rod": "#7A5A3A"}.get(recipe.get("holds")),
        "Line": "#F4F4F8" if recipe.get("holds") == "rod" else None,
        "Float": "#E0404A" if recipe.get("holds") == "rod" else None,
        "Wings": recipe.get("wings"),
        "Staff": "#5A668E" if recipe.get("holds") == "staff" else None,
        "Stone": "#E8703A" if recipe.get("holds") == "staff" else None,
        "Panel": top.get("panels"),
        "Collar": top.get("collar_colour"),
        "Piping": top.get("collar_stripes"),
        "Zip": top.get("zip"),
        "Inside": top.get("vneck"),
        "Rib": top.get("rib", top.get("colour")) if top.get("vneck") else None,
        "Stripe": top.get("stripe"),
        "Buttons": top.get("buttons"),
        "Tie": neckwear.get("colour"),
        "Lenses": recipe.get("lenses") or goggles.get("lenses"),
        "Console": "#F1EFF6" if recipe.get("holds") == "console" else None,
        "Screen": "#4C5C74" if recipe.get("holds") == "console" else None,
        "Mic": "#34363F" if recipe.get("holds") == "microphone" else None,
        "MicHead": "#C4C8D4" if recipe.get("holds") == "microphone" else None,
        "Camera": "#3C3F4A" if recipe.get("holds") == "camera" else None,
        "Grip": {"camera": "#9A9CA6", "rod": "#33363F"}.get(recipe.get("holds")),
        "Lens": "#8FA6C8" if recipe.get("holds") == "camera" else None,
        "Earring": recipe.get("earrings"),
        "Belt": recipe.get("belt") if isinstance(recipe.get("belt"), str) else None,
        "Bag": bag.get("colour"),
        "BagLid": bag.get("lid", bag.get("colour")),
        "BagBuckle": bag.get("buckle", bag.get("colour")),
        "Strap": bag.get("strap", bag.get("colour")),
        "Glove": gloves.get("colour"),
        "Fingers": gloves.get("fingers"),
        "Wrist": wrist[0],
        "Wristband": wrist[1],
        "Side": bottom.get("side"),
        "Leggings": bottom.get("leggings"),
        "Socks": bottom.get("socks"),
        "Warmers": bottom.get("warmers"),
        "Anklets": bottom.get("anklets"),
        "Ankles": bottom.get("cuff_colour"),
        "Sole": trainers.get("sole"),
        "Toe": trainers.get("toe"),
        "Tongue": trainers.get("tongue"),
        "Lace": trainers.get("strap"),
    }
    return {name: colour for name, colour in found.items() if colour}


def share_materials(parts, trim):
    """Trim in one colour becomes one material: every material is a draw call in the game."""
    first = {}
    shared = {name: first.setdefault(colour.lower(), name) for name, colour in trim.items()}
    for p in parts:
        p.material = shared.get(p.material, p.material)
        p.face_mat = {f: shared.get(m, m) for f, m in p.face_mat.items()}


def joined(parts, order, which):
    """These parts as one bmesh. Each face knows its part, its material and its place in the texture."""
    big = bmesh.new()
    part_layer = big.faces.layers.int.new("part")
    paint_layer = big.loops.layers.uv.new("paint")
    for pi in which:
        p = parts[pi]
        vmap = {v: big.verts.new(v.co) for v in p.bm.verts}
        for f in p.bm.faces:
            nf = big.faces.new([vmap[v] for v in f.verts])
            nf.material_index = order.index(p.face_mat.get(f, p.material))
            nf[part_layer] = pi
            nf.smooth = True
            if p.stitching:
                for loop, uv in zip(nf.loops, p.stitching.corners(f)):
                    loop[paint_layer].uv = uv
        p.bm.free()
    return big


def subdivided(big):
    """Softened with Catmull-Clark."""
    cage = bpy.data.meshes.new("cage")
    big.to_mesh(cage)
    big.free()
    tmp = bpy.data.objects.new("cage", cage)
    bpy.context.scene.collection.objects.link(tmp)
    if SUBDIV:
        mod = tmp.modifiers.new("Subsurf", "SUBSURF")
        mod.levels = mod.render_levels = SUBDIV
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(tmp)
    return me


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
        "Coat": (recipe.get("coat") or recipe.get("jacket") or {}).get("colour", "#ece8f2"),
        "Eyes": "#fff9f0",
        "Iris": recipe.get("eyes", {}).get("colour", "#392319"),
        "Pupil": "#0d0604",
        "Trim": recipe.get("trim", "#eee7da"),
        "Glasses": recipe.get("glasses") or "#b0aaa0",
        **trim_colours(recipe),
    }
    for i, col in enumerate(recipe.get("top", {}).get("hem") or recipe.get("bottom", {}).get("hem") or []):
        colours[f"Hem{i}"] = col
    share_materials(parts, trim_colours(recipe))
    # Stitched seams and prints are painted on their piece's own colour (stitching.py).
    stitched = {p.stitching.material or p.material: p.stitching for p in parts if p.stitching}
    mats = {}
    for k, v in colours.items():
        stitches = packed_image("stitches", stitched[k].draw(hexc(v))) if k in stitched else None
        # Bare arms may be made as a shirt in the colour of the skin.
        bare = k in ("Skin", "Eyes") or v.lower() == colours["Skin"].lower()
        mats[k] = material(k, hexc(v), image=stitches, light=SKIN_LIGHT if bare else 1.0)
    mats["Face"] = material("Face", (1, 1, 1), image=draw_face(recipe), light=SKIN_LIGHT)
    used = {p.material for p in parts} | {m for p in parts for m in p.face_mat.values()}
    if missing := used - mats.keys():
        raise ValueError(f"{name}: the recipe gives no colour for {', '.join(sorted(missing))}")
    order = [key for key in mats if key in used]

    # one cage mesh; each face remembers its part
    me = subdivided(joined(parts, order, [pi for pi, p in enumerate(parts) if not p.fine]))
    if any(p.fine for p in parts):
        whole = joined(parts, order, [pi for pi, p in enumerate(parts) if p.fine])
        whole.from_mesh(me)
        whole.to_mesh(me)
        whole.free()
    for k in order:
        me.materials.append(mats[k])
    me.name = name
    obj = bpy.data.objects.new("Body", me)
    bpy.context.scene.collection.objects.link(obj)
    for poly in me.polygons:
        poly.use_smooth = True

    # UVs: the face is planar-mapped from the front across the first atlas cell; everything
    # else points at a plain skin corner of it (only Face and stitched pieces have a texture)
    paint = [tuple(corner.uv) for corner in me.uv_layers["paint"].data]
    me.uv_layers.remove(me.uv_layers["paint"])
    painted = {order.index(k) for k in stitched}
    uv = me.uv_layers.new(name="UVMap")
    face_i = order.index("Face") if "Face" in order else -1
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if poly.material_index == face_i:
                uv.data[li].uv = (((co.x - hc.x) / R * 0.5 + 0.5) / len(EXPRESSIONS), (co.z - hc.z) / R * 0.5 + 0.5)
            elif poly.material_index in painted:
                uv.data[li].uv = paint[li]
            else:
                uv.data[li].uv = (0.5 / len(EXPRESSIONS), 0.02)

    # Turn the face up to the high overworld camera, or the brow would hide the eyes. Do
    # this after UV projection and about the skull centre, not the neck joint.
    gaze = Matrix.Rotation(math.radians(-GAZE), 3, "X")
    # re-proportion the mesh like the rig (reproportion_rig)
    pa = me.attributes["part"].data
    vpart = [0] * len(me.vertices)
    for poly in me.polygons:
        for vi in poly.vertices:
            vpart[vi] = pa[poly.index].value
    k, arm_dx, stance = proportions(recipe.get("build", "teen"))
    for vi, v in enumerate(me.vertices):
        part = parts[vpart[vi]]
        if part.bones == ["Head"]:
            v.co = hc + gaze @ (v.co - hc)
        v.co = reshape(v.co, k, arm_dx, part.region)

    # Distance weighting on rigid pieces, controlled gradients on sleeves and hems.
    bone = {bb.name: (arm.matrix_world @ bb.head_local, arm.matrix_world @ bb.tail_local) for bb in arm.data.bones}
    for bn in arm.data.bones.keys():
        obj.vertex_groups.new(name=bn)
    for vi, v in enumerate(me.vertices):
        p = parts[vpart[vi]]
        x, y, z = v.co
        if p.region == "arm":
            # Never bind an armpit to the torso or the cuff to a different
            # joint than the hand. Blend only in the elbow region.
            blend = step(0.69, 0.98, abs(x) - arm_dx)
            weights = [(1 - blend, p.bones[0]), (blend, p.bones[1])]
        elif p.region == "pullover" and z < k + 0.26:
            # Lift the front edge over the knee while the hips turn.
            blend = 0.415 * step(k + 0.26, k - 0.09, z) * step(0.25, -0.36, y)
            left = step(-0.49, 0.49, x)
            weights = [(1 - blend, "Hips"), (blend * left, "UpperLeg.L"), (blend * (1 - left), "UpperLeg.R")]
        elif p.region == "trousers" and z > 0.6 * k:
            # Keep the wide upper thigh inside the waistband during a high step.
            blend = step(0.6 * k, 0.95 * k, z)
            weights = [(1 - blend, p.bones[0]), (blend, "Hips")]
        elif p.region == "apron" and z < k + 0.2:
            # Flat in front of the trousers: it goes as far forward as the thigh behind it.
            blend = step(k + 0.2, 0.8 * k, z)
            left = step(-0.20, 0.20, x)
            weights = [(1 - blend, "Hips"), (blend * left, "UpperLeg.L"), (blend * (1 - left), "UpperLeg.R")]
        elif p.region in ("seat", "hem") and z < k:
            # Ease in each thigh from the centre of the garment, without
            # snapping across the midline on alternate steps.
            blend = (0.34 if p.region == "seat" else 0.84) * step(k, 0.68 * k, z)
            left = step(-0.33 - stance, 0.33 + stance, x)
            weights = [(1 - blend, "Hips"), (blend * left, "UpperLeg.L"), (blend * (1 - left), "UpperLeg.R")]
        else:
            distances = sorted((seg_dist(v.co, *bone[bn]), bn) for bn in p.bones)
            weights = [(1 / (d * d + 1e-3) ** 2, bn) for d, bn in distances[:2]]
        total = sum(w for w, _ in weights)
        for w, bn in weights:
            if w > 0:
                obj.vertex_groups[bn].add([vi], w / total, "REPLACE")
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
    return b["legs"], b["shoulder"], b["stance"]


def reshape(p, k, arm_dx, region):
    """Where a point of the mesh (built on the pack's proportions) goes."""
    x, y, z = p
    if region == "feet":
        return Vector((x, y, z))
    z = z - (1 - k) * HIP_Z if z > HIP_Z else z * k
    if region == "arm":
        x += math.copysign(arm_dx, x)
    return Vector((x, y, z))


WRIST_X = 1.08  # where a mitten starts on the arm of the slimmer builds (wardrobe.arm_parts)


def reproportion_rig(arm, k, arm_dx, stance, grips=False):
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for eb in arm.data.edit_bones:
        eb.use_connect = False
    for eb in arm.data.edit_bones:
        n = eb.name
        if n == "Bone":
            continue
        side = 1 if n.endswith(".L") else -1
        dx = 0
        if n.startswith(("Shoulder", "UpperArm", "LowerArm", "Fist")):
            dx = arm_dx
        if n.startswith(("UpperLeg", "LowerLeg", "Foot", "PoleTarget")):
            dx = stance
        if grips and n.startswith("Fist"):
            # The mitten sits partway down the forearm. Bring the wrist there, so that a
            # client that puts the wrist on a handlebar puts the hand on it.
            back = eb.head.x - side * WRIST_X
            eb.head.x -= back
            eb.tail.x -= back
        region = "feet" if n.startswith(("Foot", "PoleTarget")) else ""
        eb.head = reshape(eb.head, k, 0, region) + Vector((side * dx, 0, 0))
        eb.tail = reshape(eb.tail, k, 0, region) + Vector((side * dx, 0, 0))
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
    # Discard the donor mesh materials so "Skin" and "Hair" remain stable
    # recolouring keys, without Blender's numeric collision suffixes.
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m, do_unlink=True)
    for a in list(bpy.data.actions):
        # Before action slots, glTF import appended the armature to the clip.
        a.name = a.name.removesuffix("_" + arm.name)
        if a.name not in CLIPS:
            bpy.data.actions.remove(a)
    missing = set(CLIPS) - set(bpy.data.actions.keys())
    if missing:
        raise RuntimeError(f"Missing rig actions: {sorted(missing)}")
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
        reproportion_rig(arm, *proportions(recipe.get("build", "teen")), grips=recipe.get("rides", False))
        parts, hc, R = build(recipe)
        if recipe.get("arms"):
            pose_arms(arm, recipe["arms"])
        if recipe.get("stands"):
            stand(arm, recipe["stands"])
        if recipe.get("stoop"):
            stoop(arm, recipe["stoop"])
        obj, tris = assemble(recipe, name, arm, parts, hc, R)
        if not DRAFT:
            bake_contact(obj, arm)
        if recipe.get("swims"):
            # The origin is on the surface of the water, where the game puts a swimmer.
            arm.location.z -= reshape((0, 0, WATERLINE), proportions(recipe.get("build", "teen"))[0], 0, "").z
        obj["game_exposure"] = GAME_EXPOSURE
        obj["skin_light"] = SKIN_LIGHT
        path = os.path.join(OUT, name.lower() + ".glb")
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.export_scene.gltf(
            filepath=path,
            export_format="GLB",
            export_animations=True,
            export_animation_mode="ACTIONS",
            export_skins=True,
            export_yup=True,
            export_apply=False,
            export_extras=True,
            export_vertex_color="ACTIVE",
        )
        print(f"GEN {name}: {tris} triangles -> {path}")
        if BLEND:
            bpy.ops.wm.save_as_mainfile(filepath=BLEND.replace(".blend", f"_{name.lower()}.blend"))


main()
