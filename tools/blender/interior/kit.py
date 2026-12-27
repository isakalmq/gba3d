# Shared helpers for the interior models (tools/blender/interior/pieces/*.py): one script
# per piece of furniture, each writing godot/assets/interior/<piece>.glb.
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/bed.py [-- OUTDIR] [--blend FILE]
#
# A piece script starts with
#
#   import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
#   import kit
#   kit.reset()
#
# builds its objects with the helpers below and ends with kit.export([...], "bed").
#
# Conventions (the same as tools/blender/littleroot_house.py):
#   - 1 Blender unit = 1 map tile = 1 Godot unit (about a metre: the player is 1.5 tall).
#   - Blender is Z-up; the front of a piece faces -Y (south in WorldView3D, +Z in glTF), so a
#     piece that stands against the back wall has its back towards +Y.
#   - Floor pieces: origin = middle of the footprint, at floor level.
#     Wall pieces (picture, clock): origin on the wall surface (local Y = 0, the piece
#     sticks out towards -Y), at floor level, so the piece is modelled at its hanging height.
#     Pieces that sit on another (the PC on the desk): origin at the middle of the base.
#   - Colours are given in sRGB as the GBA shows them; materials scale them by
#     GAME_EXPOSURE because WorldView3D lights surfaces much brighter than their base colour.
#     preview.py divides its lights by the same factor.
#   - Materials are single-sided (backface culling) and meshes closed, like the house.
import math
import os
import random
import re
import sys
import tempfile

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, noise

import finish

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
TEXTURES = os.path.join(HERE, "textures")
OUT_DEFAULT = os.path.join(ROOT, "godot", "assets", "interior")
# outdoor models (tools/blender/overworld/): props used on every outdoor map, and Littleroot's buildings
OVERWORLD_OUT = os.path.join(ROOT, "godot", "assets", "overworld")
LITTLEROOT_OUT = os.path.join(ROOT, "godot", "assets", "littleroot")

# one source of truth for the game's exposure: littleroot_house.py
with open(os.path.join(HERE, "..", "littleroot_house.py")) as _f:
    GAME_EXPOSURE = float(re.search(r"^GAME_EXPOSURE = ([0-9.]+)", _f.read(), re.M).group(1))

_TMP = tempfile.mkdtemp(prefix="interior_")


# -- command line ------------------------------------------------------------------------
def _args():
    return sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []


def cli(default=None):
    """(output directory, .blend path or None) from the arguments after `--`. Options
    (`--name value`, e.g. --blend, --variant) are skipped when looking for the directory.
    Without an output directory, `default` (godot/assets/interior unless given)."""
    a = _args()
    blend = a[a.index("--blend") + 1] if "--blend" in a else None
    pos = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or not a[i - 1].startswith("--"))]
    out = os.path.abspath(pos[0]) if pos else (default or OUT_DEFAULT)
    os.makedirs(out, exist_ok=True)
    return out, blend


def variant(variants):
    """Pick one of a piece's variants with `--variant NAME` (default: the first one).
    `variants` maps each variant's name, which is also its GLB's name, to the settings
    that differ (a dict). Returns (name, settings). `--variant list` prints the names.

    A variant is the same model with other colours, a mirror image or a size: May's bed
    is bed.py with lavender cotton. Build every variant of a piece with
    `for v in $(blender ... -- --variant list); ...` or tools/blender/interior/build.sh."""
    a = _args()
    name = a[a.index("--variant") + 1] if "--variant" in a else next(iter(variants))
    if name == "list":
        print("variants:", " ".join(variants))
        sys.exit(0)
    if name not in variants:
        sys.exit(f"unknown variant {name!r}; choose from {', '.join(variants)}")
    return name, variants[name]


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# -- colour ------------------------------------------------------------------------------
def _lin1(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def rgb(c):
    """'#rrggbb' or (r, g, b) in 0..255 sRGB -> linear (r, g, b)."""
    if isinstance(c, str):
        c = c.lstrip("#")
        c = tuple(int(c[i : i + 2], 16) for i in (0, 2, 4))
    return tuple(_lin1(v) for v in c)


def tex_path(name):
    return name if os.path.isabs(name) else os.path.join(TEXTURES, name)


def load_image(name, non_color=False):
    img = bpy.data.images.load(tex_path(name), check_existing=True)
    if non_color:
        img.colorspace_settings.name = "Non-Color"
    return img


def derived_normal(name, strength=4.0, blur=1, invert=False):
    """A tangent-space normal map from an image's brightness (bright = raised), for a bit
    of relief on generated textures. Written to a temp file; the GLB embeds it."""
    src = load_image(name)
    w, h = src.size
    px = np.array(src.pixels[:], dtype=np.float32).reshape(h, w, 4)
    lum = px[..., :3] @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    for _ in range(blur):
        lum = (lum * 4 + np.roll(lum, 1, 0) + np.roll(lum, -1, 0) + np.roll(lum, 1, 1) + np.roll(lum, -1, 1)) / 8
    if invert:
        lum = 1.0 - lum
    s = strength * max(w, h) / 512.0
    dx = (np.roll(lum, -1, 1) - np.roll(lum, 1, 1)) * 0.5 * s
    dy = (np.roll(lum, -1, 0) - np.roll(lum, 1, 0)) * 0.5 * s  # rows run bottom-up: +V
    n = np.stack([-dx, -dy, np.ones_like(lum)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    out = np.concatenate([n * 0.5 + 0.5, np.ones((h, w, 1), np.float32)], -1)
    base = os.path.splitext(os.path.basename(tex_path(name)))[0]
    img = bpy.data.images.new(base + "_normal", w, h)
    img.colorspace_settings.name = "Non-Color"
    img.pixels = out.ravel()
    img.filepath_raw = os.path.join(_TMP, base + "_normal.jpg")
    img.file_format = "JPEG"
    img.save(quality=92)
    return img


# -- materials ---------------------------------------------------------------------------
def _inv_lin(f):
    return 255 * (12.92 * f if f <= 0.0031308 else 1.055 * f ** (1 / 2.4) - 0.055)


def matched_tint(tex, target, gain=(1.0, 1.0, 1.0)):
    """The tint that makes a texture's average colour come out as `target` (sRGB), so one
    generated texture (wood, fabric, plastic) can take any of the GBA's colours. Returned
    as sRGB for material(tint=...)."""
    img = load_image(tex)
    px = np.array(img.pixels[:], dtype=np.float32).reshape(-1, 4)[:, :3]
    lin = np.where(px <= 0.04045, px / 12.92, ((px + 0.055) / 1.055) ** 2.4).mean(0)
    want = rgb(target)
    return tuple(_inv_lin(w / m * g) for w, m, g in zip(want, lin, gain))


def neutral_texture(name, level=0.8):
    """A copy of a texture with its colour taken out (its brightness kept, scaled to a
    mean of `level`), written to a temp file: a generated fabric or wood made for one
    colour can then take any other through material(tint=...). Returns the path."""
    src = load_image(name)
    w, h = src.size
    px = np.array(src.pixels[:], dtype=np.float32).reshape(h, w, 4)
    lum = px[..., :3] @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    lum *= level / max(lum.mean(), 1e-6)
    out = np.concatenate([np.repeat(np.clip(lum, 0, 1)[..., None], 3, -1), np.ones((h, w, 1), np.float32)], -1)
    base = os.path.splitext(os.path.basename(tex_path(name)))[0] + "_neutral"
    img = bpy.data.images.new(base, w, h)
    img.pixels = out.ravel()
    img.filepath_raw = os.path.join(_TMP, base + ".jpg")
    img.file_format = "JPEG"
    img.save(quality=92)
    bpy.data.images.remove(img)
    return os.path.join(_TMP, base + ".jpg")


def material(
    name,
    base="#ffffff",
    rough=0.6,
    metal=0.0,
    tex=None,
    tint=None,
    normal=None,
    bump=0.0,
    rough_tex=None,
    emission=None,
    emission_strength=1.0,
    emission_tex=None,
    alpha_tex=False,
    double_sided=False,
):
    """A Principled material that survives the glTF export.

    base      colour when there is no texture ('#rrggbb' or 0..255 tuple, sRGB)
    tex       base-colour image (file name in textures/ or an absolute path)
    tint      colour multiplied with tex (default white); GAME_EXPOSURE is applied either way
    normal    a normal-map image, or bump > 0 to derive one from tex's brightness
    rough_tex a greyscale roughness image (used as glTF metallic-roughness, green channel)
    emission  an emissive colour (screens, lit faces); emission_tex an emissive image
    alpha_tex use tex's alpha channel (alpha-clipped, e.g. a decal)
    """
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.use_backface_culling = not double_sided
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if tex:
        img = load_image(tex)
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = img
        tn.location = (-700, 300)
        k = [c * GAME_EXPOSURE for c in (rgb(tint) if tint else (1.0, 1.0, 1.0))]
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        mix.inputs["B"].default_value = (*k, 1)
        mix.location = (-350, 300)
        nt.links.new(tn.outputs["Color"], mix.inputs["A"])
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
        if alpha_tex:
            # alpha -> Round is what the glTF exporter writes as alphaMode MASK (cut-out)
            rnd = nt.nodes.new("ShaderNodeMath")
            rnd.operation = "ROUND"
            rnd.location = (-350, 0)
            nt.links.new(tn.outputs["Alpha"], rnd.inputs[0])
            nt.links.new(rnd.outputs[0], bsdf.inputs["Alpha"])
        m.diffuse_color = (*k, 1)
    else:
        c = [v * GAME_EXPOSURE for v in rgb(base)]
        bsdf.inputs["Base Color"].default_value = (*c, 1)
        m.diffuse_color = (*c, 1)
    nimg = None
    if normal:
        nimg = load_image(normal, non_color=True)
    elif bump > 0 and tex:
        nimg = derived_normal(tex, bump)
    if nimg is not None:
        nn = nt.nodes.new("ShaderNodeTexImage")
        nn.image = nimg
        nn.location = (-700, -300)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (-350, -300)
        nt.links.new(nn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if rough_tex:
        rn = nt.nodes.new("ShaderNodeTexImage")
        rn.image = load_image(rough_tex, non_color=True)
        rn.location = (-700, 0)
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-350, 0)
        nt.links.new(rn.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    if emission is not None or emission_tex:
        bsdf.inputs["Emission Strength"].default_value = emission_strength
        if emission_tex:
            en = nt.nodes.new("ShaderNodeTexImage")
            en.image = load_image(emission_tex)
            en.location = (-700, -600)
            nt.links.new(en.outputs["Color"], bsdf.inputs["Emission Color"])
        else:
            bsdf.inputs["Emission Color"].default_value = (*rgb(emission), 1)
    return m


# colours of a Palette that are made of something
wood, painted_metal, metal = finish.wood, finish.painted_metal, finish.metal


def glass(colour=None, tex=None, glow=0.0):
    """The shared glass (finish.py) in this colour, or showing an image of what stands behind it. `glow` is
    how strongly a light inside shines through in that colour."""
    paint = {"tex": tex} if tex else {"base": colour}
    if glow:
        paint |= {"emission": colour, "emission_strength": glow}
    return material(finish.material_name("glass"), rough=finish.ROUGHNESS["glass"], **paint)


class Palette:
    """Many plain colours in one material: a small image with a cell per colour, each part's
    UVs pointing at its colour's cell. A prop made of many plain-coloured parts (books,
    boxes, a machine) then costs one draw surface instead of one per colour. All the
    colours share the roughness and metalness; give a part that needs its own (glass, a
    lamp) its own material, or a shared finish: kit.wood("#d9b76c") as a colour (finish.py).

        pal = kit.Palette("books", {"blue": "#6363c6", "red": "#c64a42"}, rough=0.5)
        pal.paint(kit.box(...), "blue")      # or kit.box(..., mat=pal["blue"])
    """

    CELL = 16  # pixels per colour: the cell's middle survives mipmapping at a distance

    def __init__(self, name, colours, rough=0.6, metal=0.0, double_sided=False):
        self.keys = list(colours)
        n, c = len(self.keys), self.CELL
        px = np.ones((c, n * c, 4), np.float32)
        for i, k in enumerate(self.keys):
            col = colours[k].lstrip("#")
            px[:, i * c : (i + 1) * c, :3] = [int(col[j : j + 2], 16) / 255 for j in (0, 2, 4)]  # sRGB, as stored
        img = bpy.data.images.new(name, n * c, c)
        img.pixels = px.ravel()
        path = os.path.join(_TMP, name + ".png")
        img.filepath_raw = path
        img.file_format = "PNG"
        img.save()
        bpy.data.images.remove(img)
        self.material = material(name, tex=path, rough=rough, metal=metal, double_sided=double_sided)
        self._tagged = {}
        # the colours of a shared finish (finish.py) go in that finish's own material
        self.finish, self._finishes = None, {}
        for made_of, group in finish.by_finish(colours).items():
            pal = Palette(f"{name}_{made_of}", group, rough=finish.ROUGHNESS[made_of])
            pal.finish, pal.material.name = made_of, finish.material_name(made_of)
            self._finishes.update(dict.fromkeys(group, pal))

    def __getitem__(self, key):
        """A stand-in to pass as `mat` to the mesh helpers: the part gets the palette's
        material, and its UVs are pointed at `key`'s cell by paint() or join()."""
        return _PaletteSlot(self._finishes.get(key, self), key)

    def paint(self, ob, key):
        """Give `ob` the palette's material, all its UVs on `key`'s cell. Returns ob."""
        if key in self._finishes:
            return self._finishes[key].paint(ob, key)
        me = ob.data
        me.materials.clear()
        me.materials.append(self.material)
        for p in me.polygons:
            p.material_index = 0
        uv = uv_layer(me)
        u = (self.keys.index(key) + 0.5) / len(self.keys)
        for lp in uv.data:
            lp.uv = (u, 0.5)
        if self.finish == "wood":
            finish.lay_grain(me)
        return ob


def stone(name, top, side):
    """What rock() is made of: the shared stone (finish.py) in the colours of its sunlit top and of its
    sides. Its shader finds both in the palette and paints where one gives way to the other."""
    return Palette(name, {"top": finish.stone(top), "side": finish.stone(side)})


class _PaletteSlot:
    def __init__(self, pal, key):
        self.pal, self.key = pal, key


# -- meshes ------------------------------------------------------------------------------
def _link(name, me):
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def from_bmesh(name, bm, mat=None, loc=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    ob = _link(name, me)
    if isinstance(mat, _PaletteSlot):
        mat.pal.paint(ob, mat.key)
    elif mat is not None:
        me.materials.append(mat)
    ob.location = loc
    return ob


def from_pydata(name, verts, faces, mat=None, loc=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.validate()
    ob = _link(name, me)
    if isinstance(mat, _PaletteSlot):
        mat.pal.paint(ob, mat.key)
    elif mat is not None:
        me.materials.append(mat)
    ob.location = loc
    return ob


def box(name, size, loc=(0, 0, 0), mat=None, bevel=0.0, segments=3):
    """An axis-aligned box of `size` (x, y, z) centred on `loc`."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    ob = from_bmesh(name, bm, mat, loc)
    if bevel:
        add_bevel(ob, bevel, segments)
    return ob


def box_minmax(name, lo, hi, mat=None, bevel=0.0, segments=3):
    lo, hi = Vector(lo), Vector(hi)
    return box(name, hi - lo, (lo + hi) / 2, mat, bevel, segments)


def cylinder(
    name, radius, depth, loc=(0, 0, 0), mat=None, segments=32, radius2=None, axis="Z", bevel=0.0, bevel_segments=3
):
    """A capped cylinder (or cone with radius2) centred on loc, along axis X, Y or Z."""
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius if radius2 is None else radius2,
        depth=depth,
    )
    if axis != "Z":
        rot = Matrix.Rotation(math.pi / 2, 4, "Y" if axis == "X" else "X")
        bmesh.ops.transform(bm, matrix=rot, verts=bm.verts)
    ob = from_bmesh(name, bm, mat, loc)
    if bevel:
        add_bevel(ob, bevel, bevel_segments)
    return ob


def sphere(name, radius, loc=(0, 0, 0), mat=None, segments=32, rings=16, scale=(1, 1, 1)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=radius)
    bmesh.ops.scale(bm, vec=Vector(scale), verts=bm.verts)
    ob = from_bmesh(name, bm, mat, loc)
    smooth(ob, angle=180)
    return ob


def lathe(name, profile, loc=(0, 0, 0), mat=None, segments=48, axis="Z"):
    """Spin a profile of (radius, height) points around the axis; give the points from
    the bottom of the axis up and start/end on the axis (radius 0) for a closed solid."""
    bm = bmesh.new()
    vs = [bm.verts.new((r, 0, z)) for r, z in profile]
    edges = [bm.edges.new((vs[i], vs[i + 1])) for i in range(len(vs) - 1)]
    bmesh.ops.spin(
        bm,
        geom=vs + edges,
        cent=(0, 0, 0),
        axis=(0, 0, 1),
        angle=2 * math.pi,
        steps=segments,
        use_merge=True,
        use_duplicate=False,
    )
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if axis != "Z":
        rot = Matrix.Rotation(math.pi / 2, 4, "Y" if axis == "X" else "X")
        bmesh.ops.transform(bm, matrix=rot, verts=bm.verts)
    ob = from_bmesh(name, bm, mat, loc)
    return ob


def rock(lumps, stone):
    """Weathered rocks: each of `lumps` is (middle, half its size each way, its cuts, turn), a round
    boulder with its foot in the ground, broken flatter along a few planes and chipped all over. A cut
    is (direction, distance from the middle) in a boulder whose half size is 1 each way. `stone` is
    a kit.stone: its shader paints their pale tops, dark sides and rough grain."""
    whole = bmesh.new()
    middle_at, sharp, foot = 0.22, 30, -0.05  # how high its widest part is, how hard the cuts' edges are
    chips = random.Random(4)
    for number, (middle, half, planes, turn) in enumerate(lumps):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=4 if half[0] > 0.25 else 3, radius=1)
        cuts = [(Vector(direction).normalized(), 0.90 * distance) for direction, distance in planes]
        for _ in range(26):  # smaller chips broken off all round
            chip = Vector([chips.gauss(0, 1) for _ in range(3)]).normalized()
            cuts.append((chip, chips.uniform(0.86, 0.97)))
        for v in bm.verts:
            out = v.co.normalized()
            # the nearest of the cuts and the ball round them, eased where two are as near
            reach = [max(0.0, out.dot(normal)) / distance for normal, distance in cuts]
            r = (1 + sum(k**sharp for k in reach)) ** (-1 / sharp)
            at = out + Vector((number * 3.7, 0, 0))
            v.co = out * r * (1 + 0.05 * noise.noise(at * 3.1) + 0.03 * noise.noise(at * 7.3))
            v.co.z = middle_at + v.co.z * (1 - middle_at if v.co.z > 0 else 1)
        bmesh.ops.bisect_plane(
            bm,
            geom=[*bm.verts, *bm.edges, *bm.faces],
            plane_co=(0, 0, foot / half[2]),
            plane_no=(0, 0, -1),
            clear_outer=True,
        )
        place = Matrix.Translation((*middle, 0)) @ Matrix.Rotation(turn, 4, "Z") @ Matrix.Diagonal((*half, 1))
        bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new("rock")
        bm.to_mesh(mesh)
        whole.from_mesh(mesh)
    ob = stone.paint(from_bmesh("rock", whole), "top")
    smooth(ob, 180)  # its roughness close up is the shader's
    return ob


def foam_line(points, mat, seed=0, dash=0.4, gap=0.1, width=0.05):
    """Dashes of foam at the water's surface (z = 0) along the waterline `points` (x, y) of what
    stands in it, which lies to their left: each a low strip with an uneven edge, thin at its ends."""
    r = random.Random(seed)
    spans = [math.dist(a, b) for a, b in zip(points, points[1:])]

    def at(s):
        """The point `s` along the line and the way out of the solid there."""
        for i, span in enumerate(spans):
            if s <= span or i == len(spans) - 1:
                (ax, ay), (bx, by) = points[i], points[i + 1]
                t = min(s / span, 1)
                return ax + (bx - ax) * t, ay + (by - ay) * t, (by - ay) / span, (ax - bx) / span
            s -= span

    total, start = sum(spans), gap * r.random()
    verts, faces = [], []
    while start < total - gap:
        long = min(dash * r.uniform(0.6, 1.4), total - start)
        first, steps = len(verts), max(4, round(long / 0.06))
        for k in range(steps + 1):
            x, y, ox, oy = at(start + long * k / steps)
            thick = math.sin(math.pi * k / steps) ** 0.6 * r.uniform(0.7, 1.1) + 0.08
            for off, z in ((-0.02, 0.008 + 0.012 * thick), (width * thick, 0.006)):
                verts.append((x + ox * off, y + oy * off, z))
        faces += [(first + 2 * k, first + 2 * k + 1, first + 2 * k + 3, first + 2 * k + 2) for k in range(steps)]
        start += long + gap * r.uniform(0.6, 1.5)
    return from_pydata("foam", verts, faces, mat)


def corrugated(x0, x1, ribs, a, b, mat, thick=0.03, name="sheet"):
    """Corrugated sheet metal from x0 to x1: one thin sheet folded into `ribs` flat ribs with sloping
    sides. It reaches from `a` to `b`, both (y, z) between the ribs and `b` further back, and is
    level or a straight slope. Of a rib's width 0.35 is flat on top, as much lies between two, and it
    is 0.19 high."""
    wide = (x1 - x0) / ribs
    foot, top, tall = wide * 0.325, wide * 0.175, wide * 0.19
    line = [(x0, 0.0)]
    for i in range(ribs):
        x = x0 + wide * (i + 0.5)
        line += [(x - foot, 0.0), (x - top, tall), (x + top, tall), (x + foot, 0.0)]
    line.append((x1, 0.0))
    long = math.dist(a, b)
    up_y, up_z = (a[1] - b[1]) / long, (b[0] - a[0]) / long
    verts = [(x, y + up_y * (h - d), z + up_z * (h - d)) for d in (0, thick) for y, z in (a, b) for x, h in line]
    n = len(line)
    front, back, under, behind = 0, n, 2 * n, 3 * n
    faces = [(under, front, back, behind), (front + n - 1, under + n - 1, behind + n - 1, back + n - 1)]
    for i in range(n - 1):
        k = i + 1
        faces.append((front + i, front + k, back + k, back + i))
        faces.append((under + k, under + i, behind + i, behind + k))
        faces.append((under + i, under + k, front + k, front + i))
        faces.append((behind + k, behind + i, back + i, back + k))
    return from_pydata(name, verts, faces, mat)


def rounded_rect(w, h, r, segments=6):
    """Counter-clockwise outline of a w x h rectangle with corner radius r, centred on 0."""
    r = min(r, w / 2 - 1e-5, h / 2 - 1e-5)
    pts = []
    for cx, cy, a0 in (
        (w / 2 - r, h / 2 - r, 0),
        (-w / 2 + r, h / 2 - r, 90),
        (-w / 2 + r, -h / 2 + r, 180),
        (w / 2 - r, -h / 2 + r, 270),
    ):
        for i in range(segments + 1):
            a = math.radians(a0 + 90 * i / segments)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def extrude(name, outline, depth, plane="XZ", loc=(0, 0, 0), mat=None, bevel=0.0, segments=3):
    """Extrude a counter-clockwise 2D outline by depth. plane 'XZ': the outline is drawn as
    seen from the front (x right, z up) and extruded from y=-depth/2 to +depth/2;
    'XY': seen from above, extruded along z from 0 to depth."""
    n = len(outline)
    verts = []
    for side in (0, 1):
        for u, v in outline:
            if plane == "XZ":
                verts.append((u, -depth / 2 + side * depth, v))
            else:
                verts.append((u, v, side * depth))
    if plane == "XZ":
        bottom = list(range(n))  # front face (y = -depth/2) faces -Y
        top = list(range(2 * n - 1, n - 1, -1))
    else:
        bottom = list(range(n - 1, -1, -1))  # bottom face faces -Z
        top = list(range(n, 2 * n))
    faces = [bottom, top]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, n + i, n + j, j) if plane == "XZ" else (i, j, n + j, n + i))
    ob = from_pydata(name, verts, faces, mat, loc)
    _fix_normals(ob)
    if bevel:
        add_bevel(ob, bevel, segments)
    return ob


def tube(name, points, radius, mat=None, segments=12, closed=False, loc=(0, 0, 0)):
    """A round tube along a polyline (bed frames, cables). Corners are not rounded: give
    extra points for bends, or use `arc` to make them."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = max(1, segments // 4 - 1)
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for p, q in zip(sp.points, points):
        p.co = (*q, 1)
    sp.use_cyclic_u = closed
    tmp = _link(name + "_curve", cu)
    tmp.location = loc
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)
    ob = _link(name, me)
    ob.location = loc
    if isinstance(mat, _PaletteSlot):
        mat.pal.paint(ob, mat.key)
    elif mat is not None:
        me.materials.clear()
        me.materials.append(mat)
    smooth(ob, angle=60)
    return ob


def arc(center, radius, a0, a1, steps=8, plane="XZ"):
    """Points on a circular arc (degrees), for tube paths with rounded bends."""
    cx, cy, cz = center
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        if plane == "XZ":
            pts.append((cx + radius * math.cos(a), cy, cz + radius * math.sin(a)))
        elif plane == "YZ":
            pts.append((cx, cy + radius * math.cos(a), cz + radius * math.sin(a)))
        else:
            pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a), cz))
    return pts


def _fix_normals(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


# -- modifiers and shading ---------------------------------------------------------------
def add_bevel(ob, width, segments=3, angle=40, harden=True):
    """Rounded edges (applied on export). Keeps the shading flat on the faces."""
    md = ob.modifiers.new("Bevel", "BEVEL")
    md.width = width
    md.segments = segments
    md.limit_method = "ANGLE"
    md.angle_limit = math.radians(angle)
    md.harden_normals = harden
    md.use_clamp_overlap = True
    for p in ob.data.polygons:
        p.use_smooth = True
    return md


def subsurf(ob, levels=2):
    """Catmull-Clark smoothing (applied on export): cushions, pillows, mattresses."""
    md = ob.modifiers.new("Subsurf", "SUBSURF")
    md.levels = levels
    md.render_levels = levels
    for p in ob.data.polygons:
        p.use_smooth = True
    return md


def smooth(ob, angle=30):
    """Smooth shading, with edges sharper than `angle` degrees kept sharp."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    lim = math.radians(angle)
    for e in bm.edges:
        e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0) > lim)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()


def set_material(ob, mat, faces=None):
    """Assign mat to the given polygon indices (all if None), adding a slot if needed."""
    me = ob.data
    if mat.name not in [m.name for m in me.materials if m]:
        me.materials.append(mat)
    idx = [m.name if m else None for m in me.materials].index(mat.name)
    for p in me.polygons:
        if faces is None or p.index in faces:
            p.material_index = idx


def faces_where(ob, pred):
    """Polygon indices whose (centre, normal) in object space satisfy pred."""
    return {p.index for p in ob.data.polygons if pred(Vector(p.center), Vector(p.normal))}


# -- UVs ---------------------------------------------------------------------------------
def uv_layer(me):
    return me.uv_layers.active or me.uv_layers.new(name="UVMap")


def uv_box(ob, scale=1.0, world=True, offset=(0.0, 0.0), faces=None):
    """Box-project UVs: each face is projected along its dominant axis, so a texture repeats
    every `scale` units (world space by default, so wood grain runs on across parts)."""
    bpy.context.view_layer.update()
    me = ob.data
    uv = uv_layer(me)
    mw = ob.matrix_world if world else Matrix.Identity(4)
    rot = mw.to_3x3()
    for p in me.polygons:
        if faces is not None and p.index not in faces:
            continue
        n = rot @ p.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for li in p.loop_indices:
            co = mw @ me.vertices[me.loops[li].vertex_index].co
            if ax == 2:
                u, v = co.x * (1 if n.z > 0 else -1), co.y
            elif ax == 1:
                u, v = co.x * (-1 if n.y > 0 else 1), co.z
            else:
                u, v = co.y * (1 if n.x > 0 else -1), co.z
            uv.data[li].uv = (u / scale + offset[0], v / scale + offset[1])


def uv_fit(ob, axis="-Y", faces=None, rect=None, margin=0.0):
    """Planar UVs that fit the selected faces (or rect=(u0, v0, u1, v1) in object units)
    exactly to the 0..1 square: decals such as screens, pictures, clock faces, the rug.
    axis is the direction the faces look towards: -Y (front), +Z (top), ...
    The rect is in the mesh's own coordinates: a box made with box()/box_minmax() keeps
    its centre in the object's location, so apply_transforms() it first to give a rect
    in room units."""
    me = ob.data
    uv = uv_layer(me)
    sign = -1 if axis[0] == "-" else 1
    a = "XYZ".index(axis[-1])

    def proj(co):
        if a == 2:
            return co.x * sign, co.y
        if a == 1:
            return co.x * -sign, co.z
        return co.y * sign, co.z

    polys = [p for p in me.polygons if faces is None or p.index in faces]
    pts = [proj(me.vertices[me.loops[li].vertex_index].co) for p in polys for li in p.loop_indices]
    if rect is None:
        us, vs = [p[0] for p in pts], [p[1] for p in pts]
        rect = (min(us) - margin, min(vs) - margin, max(us) + margin, max(vs) + margin)
    u0, v0, u1, v1 = rect
    for p in polys:
        for li in p.loop_indices:
            u, v = proj(me.vertices[me.loops[li].vertex_index].co)
            uv.data[li].uv = ((u - u0) / (u1 - u0), (v - v0) / (v1 - v0))


def uv_grain(ob, rep=2.0, offset=(0.0, 0.0)):
    """Wood UVs: the texture's grain (its U) along the part's longest side, whichever way each
    face looks, repeating every `rep` units both ways."""
    bpy.context.view_layer.update()
    me, mw = ob.data, ob.matrix_world
    pts = [mw @ v.co for v in me.vertices]
    ext = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
    along = max(range(3), key=lambda i: ext[i])
    uv, rot = uv_layer(me), mw.to_3x3()
    for p in me.polygons:
        n = rot @ p.normal
        look = max(range(3), key=lambda i: abs(n[i]))
        a, b = [i for i in range(3) if i != look]
        if along == b:
            a, b = b, a
        for li in p.loop_indices:
            co = mw @ me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (co[a] / rep + offset[0], co[b] / rep + offset[1])


# -- the light map's UVs -------------------------------------------------------------------
LIGHT_UV = "LightUV"
LIGHT_GAP = 0.06  # between the places of two faces, in units: about 4 texels of the light map
HIDDEN_SCALE = 0.06  # how big the faces the game's camera never sees are in the light map


PART_BY = 0.002  # how far apart faces of two parts that share a plane are moved, in units


def _parts(bm):
    """The number of the connected part each face belongs to, in the order they were joined."""
    part, count = {}, 0
    for f in bm.faces:
        if f in part:
            continue
        n, count, todo = count, count + 1, [f]
        while todo:
            g = todo.pop()
            if g not in part:
                part[g] = n
                todo += [h for e in g.edges for h in e.link_faces if h not in part]
    return part


def ready_for_light(ob):
    """Tidy what would come out black in baked light. Where two parts overlap in one plane, each
    keeps the light off the other: the later part's face is moved out a little. Sheets seen from
    both sides (leaves, curtains) are turned to face the camera, as only their front is baked."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    part = _parts(bm)
    planes = {}  # (axis, looks up it, where): the faces there, as (part, rectangle, face)
    for f in bm.faces:
        axis = max(range(3), key=lambda i: abs(f.normal[i]))
        if abs(f.normal[axis]) < 0.9999:
            continue
        u, v = [i for i in range(3) if i != axis]
        us, vs = [w.co[u] for w in f.verts], [w.co[v] for w in f.verts]
        key = (axis, f.normal[axis] > 0, round(f.verts[0].co[axis], 4))
        planes.setdefault(key, []).append((part[f], (min(us), min(vs), max(us), max(vs)), f))
    moves = {}
    for (axis, up, _), faces in planes.items():
        level = {}  # by part: how many others it lies over
        for i in sorted({p for p, _, _ in faces}):
            mine = [r for p, r, _ in faces if p == i]
            under = {
                p
                for p, q, _ in faces
                for r in mine
                if p < i and min(r[2], q[2]) - max(r[0], q[0]) > 1e-3 and min(r[3], q[3]) - max(r[1], q[1]) > 1e-3
            }
            level[i] = max((level[p] + 1 for p in under), default=0)
        for p, _, f in faces:
            for w in f.verts if level[p] else ():
                moves[w, axis] = level[p] * (PART_BY if up else -PART_BY)
    for (w, axis), by in moves.items():
        w.co[axis] += by
    sheets = {}
    for f, p in part.items():
        if not me.materials[f.material_index].use_backface_culling:
            sheets.setdefault(p, []).append(f)
    away = []
    for faces in sheets.values():
        looks = sum((f.normal * f.calc_area() for f in faces), Vector())
        if any(e.is_boundary for f in faces for e in f.edges) and looks.dot(Vector((0, -0.5, 0.87))) < 0:
            away += faces
    if away:
        bmesh.ops.reverse_faces(bm, faces=away)
    if moves or away:
        bm.to_mesh(me)
    bm.free()


def looks_away(n, turns=False):
    """Whether the game's camera, which looks north and down, never sees a face with the normal
    `n`. A piece that also stands turned (`turns`) shows all but its underside."""
    return n.z < -0.7 or (not turns and n.y > 0.5 and n.z < 0.3 * n.y)


def light_uv(ob, flat=False, turns=False, unlit=()):
    """A second UV layer that gives every face of `ob` its own place in 0..1, for the light
    room.py bakes ("sunlit" rooms). Faces the camera never sees (looks_away), and those of the
    materials named in `unlit`, get next to no room. `flat` lays the object out as seen from
    above instead, for a floor. Modifiers have to be applied (join does it)."""
    me = ob.data
    uv_layer(me)  # the textures' UVs stay the first layer, also where there are none
    first = me.uv_layers.active.name
    uv = me.uv_layers.new(name=LIGHT_UV)
    if flat:
        lo, hi = [[f(v.co[i] for v in me.vertices) for i in range(2)] for f in (min, max)]
        for lp, d in zip(me.loops, uv.data):
            co = me.vertices[lp.vertex_index].co
            d.uv = [(co[i] - lo[i]) / max(hi[0] - lo[0], hi[1] - lo[1]) for i in range(2)]
    else:
        # each face as seen along the axis it looks along the most, at its true size; faces that
        # touch and look the same way stay together as one island
        mw = ob.matrix_world
        rot = mw.to_3x3()
        nowhere = {i for i, m in enumerate(me.materials) if m.name in unlit}
        both_sides = [not m.use_backface_culling for m in me.materials]
        looks = []
        for p in me.polygons:
            n = rot @ p.normal
            axis = max(range(3), key=lambda i: abs(n[i]))
            unseen = p.material_index in nowhere or (not both_sides[p.material_index] and looks_away(n, turns))
            looks.append((axis, n[axis] > 0, unseen))
        island, by_edge = list(range(len(looks))), {}

        def root(i):
            while island[i] != i:
                island[i] = island[island[i]]
                i = island[i]
            return i

        for p in me.polygons:
            for key in p.edge_keys:
                other = by_edge.setdefault((key, looks[p.index]), p.index)
                island[root(p.index)] = root(other)
        corners = {}  # each island's loops and where they are
        for p in me.polygons:
            axis, _, unseen = looks[p.index]
            u, v = [i for i in range(3) if i != axis]
            k = HIDDEN_SCALE if unseen else 1.0
            for li in p.loop_indices:
                co = mw @ me.vertices[me.loops[li].vertex_index].co
                corners.setdefault(root(p.index), []).append((li, co[u] * k, co[v] * k))
        # laid in rows, tallest first, in about a square
        boxes = []
        for i, pts in corners.items():
            lo = [min(c[j] for c in pts) for j in (1, 2)]
            size = [max(c[j] for c in pts) - lo[j - 1] for j in (1, 2)]
            flip = size[1] > size[0]
            pts = [(li, *((v - lo[1], u - lo[0]) if flip else (u - lo[0], v - lo[1]))) for li, u, v in pts]
            boxes.append((min(size) + LIGHT_GAP, max(size) + LIGHT_GAP, i, pts))
        boxes.sort(key=lambda b: (-b[0], -b[1], b[2]))
        width = max(max(b[1] for b in boxes), 1.05 * math.sqrt(sum(b[0] * b[1] for b in boxes)))
        x = y = row = 0.0
        placed = []
        for h, w, _, pts in boxes:
            if x and x + w > width:
                x, y, row = 0.0, y + row, 0.0
            placed += [(li, u + x, v + y) for li, u, v in pts]
            x, row = x + w, max(row, h)
        side = max(width, y + row)
        for li, u, v in placed:
            uv.data[li].uv = (u / side, v / side)
    me.uv_layers.active = me.uv_layers[first]
    me.uv_layers[first].active_render = True


# -- building with parts --------------------------------------------------------------------
class Parts:
    """The parts of an outdoor model as they are made, each in a named colour of one of its
    materials: `Parts(palette, glass=material, ...)`, where a colour is a cell of the Palette or
    the name of a material of its own. `take()` hands over what was made since the last one, for
    a door leaf or a mesh of its own."""

    def __init__(self, palette, **materials):
        self.palette, self.materials, self.made = palette, materials, []

    def mat(self, colour):
        return self.materials[colour] if colour in self.materials else self.palette[colour]

    def add(self, ob, angle=None):
        """Keep `ob`, smooth where its faces meet at less than `angle` degrees. Returns it."""
        if angle:
            smooth(ob, angle)
        self.made.append(ob)
        return ob

    def take(self):
        made, self.made = self.made, []
        return made

    def box(self, colour, lo, hi, bevel=0.0):
        return self.add(box_minmax("box", lo, hi, self.mat(colour), bevel, 1))

    def front(self, colour, outline, at, depth, bevel=0.0):
        """An upright slab drawn as (x, z) from the front, its face at y = at[1], `depth` deep."""
        loc = (at[0], at[1] + depth / 2, at[2])
        return self.add(extrude("front", outline, depth, loc=loc, mat=self.mat(colour), bevel=bevel, segments=1))

    def side(self, colour, outline, x0, x1, bevel=0.0):
        """A profile drawn as (y, z), run along x."""
        ob = extrude("side", outline, x1 - x0, mat=self.mat(colour), bevel=bevel, segments=1)
        ob.rotation_euler.z = math.pi / 2
        ob.location.x = (x0 + x1) / 2
        apply_transforms(ob)
        return self.add(ob)

    def plan(self, colour, outline, z0, z1, bevel=0.0):
        """A shape drawn as (x, y) from above, from z0 up to z1."""
        return self.add(extrude("plan", outline, z1 - z0, "XY", (0, 0, z0), self.mat(colour), bevel, 1))

    def lathe(self, colour, profile, at=(0, 0, 0), segments=24, angle=40):
        """A closed profile of (radius, height), from the axis to the axis, spun round it."""
        return self.add(lathe("lathe", profile, at, self.mat(colour), segments), angle)

    def loft(self, colour, rings, angle=None):
        """A closed solid through `rings` from the bottom up: outlines of as many points (x, y, z) each,
        counter-clockwise as seen from above. Its faces are the foot, the top, then ring by ring."""
        n = len(rings[0])
        verts = [point for ring in rings for point in ring]
        faces = [tuple(range(n - 1, -1, -1)), tuple(range(len(verts) - n, len(verts)))]
        for k in range(0, len(verts) - n, n):
            faces += [(k + i, k + (i + 1) % n, k + n + (i + 1) % n, k + n + i) for i in range(n)]
        return self.add(from_pydata("loft", verts, faces, self.mat(colour)), angle)

    def repaint(self, ob, colour, where):
        """Another of the palette's colours for some faces of `ob`: a set of their indices, or those whose
        (centre, normal) satisfy `where`."""
        u = (self.palette.keys.index(colour) + 0.5) / len(self.palette.keys)
        uv, faces = uv_layer(ob.data), where if isinstance(where, set) else faces_where(ob, where)
        for f in ob.data.polygons:
            for loop in f.loop_indices if f.index in faces else ():
                uv.data[loop].uv = (u, 0.5)
        return ob

    def plate(self, colour, points, thick, inset=0.012):
        """A thin slab on a flat, convex outline in space (counter-clockwise as seen from
        outside), its upper edges drawn in by `inset`: a slate, a sheet of roofing, paint."""
        points = [Vector(p) for p in points]
        out = Vector((0, 0, 0))
        for p, q in zip(points, points[1:] + points[:1]):
            out += p.cross(q)
        out.normalize()
        n = len(points)
        top = []
        for i, p in enumerate(points):
            back, on = (points[i - 1] - p).normalized(), (points[(i + 1) % n] - p).normalized()
            reach = inset / max(math.sqrt((1 - back.dot(on)) / 2), 0.2)
            top.append(p + (back + on).normalized() * reach + out * thick)
        sides = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        faces = [tuple(range(n, 2 * n)), *sides]
        return self.add(from_pydata("plate", points + top, faces, self.mat(colour)))

    def paint(self, colour, shapes):
        """Many flat marks as one mesh: `shapes` are outlines in space, counter-clockwise as seen
        from outside, already a hair off the surface they are painted on."""
        verts, faces = [], []
        for shape in shapes:
            faces.append(tuple(range(len(verts), len(verts) + len(shape))))
            verts.extend(shape)
        return self.add(from_pydata("paint", verts, faces, self.mat(colour)))

    def courses(self, colour, quad, count, thick):
        """A sloping face laid in `count` overlapping courses. `quad` is its corners: upper left,
        upper right, lower right, lower left, as seen from outside. Each course stands `thick`
        off the face at its lower edge, which throws a shadow on the next."""
        a, b, c, d = (Vector(p) for p in quad)
        out = (d - a).cross(c - a).normalized()
        for i in range(count):
            s, t = i / count, (i + 1) / count
            left, right = a.lerp(d, s), b.lerp(c, s)
            low_left, low_right = a.lerp(d, t), b.lerp(c, t)
            foot = [left, low_left, low_right, right]
            up = [left + out * 0.004, low_left + out * thick, low_right + out * thick, right + out * 0.004]
            faces = [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6)]
            self.add(from_pydata("course", foot + up, faces, self.mat(colour)))

    def recess(self, solids, colour, outline, at, depth):
        """Carve an upright (x, z) outline into the front of `solids`, to `depth` behind y = at[1]."""
        for ob in solids:
            y0, y1 = at[1] - 0.4, at[1] + depth
            hole = extrude("hole", outline, y1 - y0, loc=(at[0], (y0 + y1) / 2, at[2]), mat=self.mat(colour))
            carve(ob, hole)


# -- assembling and exporting --------------------------------------------------------------
def join(objs, name):
    """Join objects into one (one draw call per material in Godot). Modifiers are applied."""
    objs = [o for o in objs if o is not None]
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        if o.modifiers:
            me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
            o.modifiers.clear()
            old = o.data
            o.data = me
            if old.users == 0:
                bpy.data.meshes.remove(old)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = name
    return ob


DOOR_INSIDE = "#343a54"  # the dark behind an open door


def cut(ob, lo, hi, mat):
    """Cut a box out of a closed solid: a doorway to walk into. The hole's walls, floor and
    ceiling get `mat`."""
    return carve(ob, box_minmax("hole", lo, hi, mat))


def carve(ob, hole):
    """Take the closed solid `hole` out of the closed solid `ob`, such as a window's opening out of a
    wall. What it leaves gets the hole's material, and the hole itself is used up."""
    bpy.context.view_layer.update()
    md = ob.modifiers.new("Cut", "BOOLEAN")
    md.operation, md.object, md.solver, md.material_mode = "DIFFERENCE", hole, "EXACT", "TRANSFER"
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    ob.modifiers.clear()
    ob.data = me
    bpy.data.objects.remove(hole)
    return ob


def door_leaf(parts, motion, hinge=(0, 0, 0)):
    """Join the parts of a door into the object WorldView3D opens: `motion` is "swing_right"
    or "swing_left" (hinged on that side as seen from the front, opening inwards),
    "slide_right" or "slide_left" (its own width into the wall), or "narrow_right" or
    "narrow_left" (drawn in towards that side, as if sliding into a wall too short for it).
    `hinge` becomes its origin: the edge on that side, which it turns or narrows about.
    Export it beside the building: kit.export([building, leaf], ...)."""
    ob = join(parts, "door_" + motion)
    apply_transforms(ob)
    ob.data.transform(Matrix.Translation(-Vector(hinge)))
    ob.location = hinge
    return ob


def apply_transforms(ob):
    """Bake location/rotation/scale into the mesh, leaving the object at the origin."""
    ob.data.transform(ob.matrix_basis)
    ob.matrix_basis = Matrix.Identity(4)


def export(objs, name, out=None, blend=None):
    """Write OUT/<name>.glb (modifiers applied, glTF Y-up) and print a summary."""
    if out is None:  # a script that didn't call cli() itself
        out, blend = cli()
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    path = os.path.join(out, name + ".glb")
    bpy.ops.export_scene.gltf(
        filepath=path,
        use_selection=True,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_image_format="AUTO",
        export_jpeg_quality=90,
        export_cameras=False,
        export_lights=False,
    )
    dg = bpy.context.evaluated_depsgraph_get()
    tris = 0
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in objs:
        if o.type != "MESH":
            continue
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        tris += len(me.loop_triangles)
        for v in me.vertices:
            w = o.matrix_world @ v.co
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
        ev.to_mesh_clear()
    mats = sorted({s.material.name for o in objs for s in getattr(o, "material_slots", []) if s.material})
    print(
        f"exported {path}: {os.path.getsize(path) / 1024:.0f} KiB, {tris} triangles, "
        f"bounds {tuple(round(c, 3) for c in lo)} .. {tuple(round(c, 3) for c in hi)}, materials {mats}"
    )
    if blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(blend))
    return path
