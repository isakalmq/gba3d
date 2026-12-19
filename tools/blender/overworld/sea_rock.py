# The grey rock in the sea of Pokémon Emerald's General tileset: the 2x2 block of metatiles
# 0x150 0x151 over 0x158 0x159 (or 0x152 0x153 on top, with sand behind it, and a right
# column against a cliff, a pier or sand) that stands in the sea all over Hoenn, Route 104's
# shore first. You can't surf through it. Built from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/sea_rock.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/sea_rock.glb. WorldView3D draws every rock as one MultiMesh of
# one of the GLB's meshes, so each rock is ONE mesh object. sea_rock has five materials (rock,
# its lit top, its wet foot, the foam round it, the darker water round it), each a surface;
# sea_rock_shallow is the same rock and foam without the darker water, for the one-tile rock
# drawn into shallow water (General 0x194).
#
# The sprite (32 x 32 px, the rock centred where the four tiles meet): a rounded boulder about
# a tile across (px 8-24), its upper half lit pale blue-grey (#bdcde6, specks of #dee6ee),
# its sides mid grey #83838b, and its lower front in dark shadows (#62627b, #414a6a) round a
# fissure. A dashed white line of foam (#dee6ee) rings it at the waterline, and it sits in a
# patch of darker water (#29418b, #39529c) about 1.7 tiles across.
#
# Here: a chiselled boulder, a ball flattened by plane cuts into facets (a flat-ish top, as
# the sprite's lit top), with two smaller lumps leaning on it low down, so the seams between
# them are the fissures. It is cut off under the water (WorldView3D's water is opaque). The faces
# that look up are the pale top, the band just above the water is dark and wet. Dashes of
# foam ring the waterline, and a see-through dark blue disc, fading out at its ragged edge,
# lies on the water round it.
#
# Size: 0.95 across at the waterline (the sprite's 15 px), 0.55 above the water (the player's
# knee), the dark water 1.75 across, inside the 2x2 block.
# Origin: where the block's four tiles meet, at the water's surface. Looks the same from every
# side (WorldView3D turns each rock at random).
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

ROCK = "#9898a2"  # lift the sprite grey to compensate for side lighting
ROCK_TOP = "#bdcde6"  # the sprite’s lit top
ROCK_WET = "#72738b"  # its shadows, #62627b and #414a6a
FOAM = "#dee6ee"
DEEP = "#29418b"  # the darker water round the rock
DEEP_ALPHA = 0.25  # how much of it covers the view's water, in the middle

CUT_Z = -0.1  # the rock is cut off here, under the water
WET_Z = 0.1  # faces wholly lower than this are the wet foot
DEEP_R = 0.86  # the dark water's radius (its edge wavers by DEEP_WAVER)
DEEP_WAVER = 0.05
DEEP_Z = 0.004

rng = random.Random(11)


# -- the rock ------------------------------------------------------------------------------
def lump(bm, centre, radii, cuts, subdivisions, seed, lean=(0.0, 0.0), bumps=0.025):
    """A chiselled lump: an icosphere pressed flat by `cuts` planes (each (normal, distance)
    in the unit sphere's space), stretched to `radii`, leaned and roughened a little."""
    r = random.Random(seed)
    sub = bmesh.new()
    bmesh.ops.create_icosphere(sub, subdivisions=subdivisions, radius=1.0)
    planes = [(Vector(n).normalized(), d) for n, d in cuts]
    for v in sub.verts:
        p = v.co.copy()
        for _ in range(3):  # a corner between two cuts settles in a few rounds
            for n, d in planes:
                k = p.dot(n) - d
                if k > 0:
                    p -= n * k
        n = noise.noise(p * 2.3 + Vector((seed, 0, 0)))
        p *= 1 + bumps * n
        q = Vector((p.x * radii[0], p.y * radii[1], p.z * radii[2]))
        q.x += lean[0] * max(q.z, 0)
        q.y += lean[1] * max(q.z, 0)
        v.co = q + Vector(centre)
    # turn it so its facets don't line up with the other lumps'
    bmesh.ops.rotate(sub, verts=sub.verts, cent=Vector(centre), matrix=Matrix.Rotation(r.uniform(0, math.tau), 3, "Z"))
    me = bpy.data.meshes.new("lump")
    sub.to_mesh(me)
    sub.free()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)


def chisel(n, top=(0.08, -0.05, 1.0, 0.74), seed=0, lo=0.72, hi=0.88):
    """n plane cuts round the sides (mostly above the waterline) and one across the top."""
    r = random.Random(seed)
    cuts = [(top[:3], top[3])]
    for i in range(n):
        a = math.tau * (i + r.uniform(-0.3, 0.3)) / n
        z = r.uniform(-0.2, 0.75)
        s = math.sqrt(1 - z * z)
        cuts.append(((s * math.cos(a), s * math.sin(a), z), r.uniform(lo, hi)))
    return cuts


def rock_bmesh():
    bm = bmesh.new()
    # the boulder: widest just above the water, 0.55 above it
    lump(bm, (0, 0, 0.0), (0.47, 0.44, 0.66), chisel(14, seed=3), 3, seed=1, lean=(0.05, 0.03))
    # two smaller lumps leaning on it low down, front left and back right
    lump(bm, (-0.23, -0.22, -0.02), (0.28, 0.26, 0.36), chisel(8, top=(0.3, -0.2, 1.0, 0.78), seed=5), 2, seed=2)
    lump(bm, (0.26, 0.17, -0.03), (0.26, 0.27, 0.32), chisel(8, top=(-0.2, 0.3, 1.0, 0.8), seed=8), 2, seed=3)
    # cut off under the water, and closed
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    cut = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, CUT_Z), plane_no=(0, 0, 1), clear_inner=True)
    bmesh.ops.holes_fill(bm, edges=[e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge)], sides=0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def waterline(bm, z=0.015, steps=72):
    """The rock's radius at height z, round it: the farthest point of its cross-section
    at each of `steps` angles."""
    cross = bm.copy()
    geom = cross.verts[:] + cross.edges[:] + cross.faces[:]
    cut = bmesh.ops.bisect_plane(cross, geom=geom, plane_co=(0, 0, z), plane_no=(0, 0, 1))
    pts = [v.co.copy() for v in cut["geom_cut"] if isinstance(v, bmesh.types.BMVert)]
    cross.free()
    radius = []
    for i in range(steps):
        a = math.tau * i / steps
        d = Vector((math.cos(a), math.sin(a)))
        best = 0.0
        for p in pts:
            q = Vector((p.x, p.y))
            # points within a narrow wedge round the direction
            if q.length > 1e-6 and q.normalized().dot(d) > math.cos(math.tau / steps * 1.5):
                best = max(best, q.dot(d))
        radius.append(best)
    # fill angles no point fell near
    for i in range(steps):
        if radius[i] == 0.0:
            radius[i] = max(radius[i - 1], radius[(i + 1) % steps])
    # eased, so the foam follows the rock's outline without its every facet
    return [
        max(
            radius[i],
            (radius[i - 2] + 2 * radius[i - 1] + 3 * radius[i] + 2 * radius[(i + 1) % steps] + radius[(i + 2) % steps])
            / 9,
        )
        for i in range(steps)
    ]


def radius_at(radius, a):
    steps = len(radius)
    f = (a % math.tau) / math.tau * steps
    i = int(f) % steps
    t = f - int(f)
    return radius[i] * (1 - t) + radius[(i + 1) % steps] * t


# -- the foam ------------------------------------------------------------------------------
def foam(bm, radius, dashes=12, fill=0.7, per=5):
    """Dashes of foam round the waterline: each a low, rounded strip, tucked into the rock on
    the inside and thinning to the water on the outside, closed at both ends."""
    for i in range(dashes):
        a0 = math.tau * (i + rng.uniform(-0.12, 0.12)) / dashes
        span = math.tau / dashes * fill * rng.uniform(0.8, 1.1)
        width = rng.uniform(0.035, 0.05)
        secs = []
        for k in range(per + 1):
            u = k / per
            a = a0 + span * u
            taper = 0.25 + 0.75 * math.sin(math.pi * u) ** 0.5
            r = radius_at(radius, a)
            d = Vector((math.cos(a), math.sin(a), 0))
            secs.append(
                [
                    bm.verts.new(d * rr + Vector((0, 0, zz)))
                    for rr, zz in (
                        (r - 0.04, -0.01),  # under, inside the rock
                        (r - 0.04, 0.016 * taper + 0.004),  # inside, on top
                        (r + 0.008, 0.02 * taper + 0.004),  # the crest
                        (r + width * taper, 0.003),  # outside, thin to the water
                    )
                ]
            )
        for s0, s1 in zip(secs, secs[1:]):
            for j in range(4):
                bm.faces.new((s0[j], s0[(j + 1) % 4], s1[(j + 1) % 4], s1[j]))
        bm.faces.new(secs[0][::-1])
        bm.faces.new(secs[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)


# -- the dark water --------------------------------------------------------------------------
def deep_material():
    """A see-through dark blue that fades out from DEEP_ALPHA (v = 0) to nothing (v = 1), from
    a tiny texture the disc's UVs pick from. Alpha taken straight from a texture is what the
    glTF exporter writes as alphaMode BLEND. The colour is stored scaled by GAME_EXPOSURE, as
    kit.material does for its colours."""
    w, h = 4, 64
    c = [kit._inv_lin(v * kit.GAME_EXPOSURE) / 255 for v in kit.rgb(DEEP)]
    px = []
    for row in range(h):  # Blender's rows run bottom-up: v = row / (h - 1)
        t = row / (h - 1)
        fade = 1 - t * t * (3 - 2 * t)
        px += [*c, DEEP_ALPHA * fade] * w
    img = bpy.data.images.new("sea_rock_deep", w, h, alpha=True)
    img.pixels = px
    img.filepath_raw = os.path.join(kit._TMP, "sea_rock_deep.png")
    img.file_format = "PNG"
    img.save()
    m = bpy.data.materials.new("sea_rock_deep")
    m.use_nodes = True
    m.use_backface_culling = True
    m.surface_render_method = "BLENDED"
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.6
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = img
    tn.location = (-500, 200)
    nt.links.new(tn.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tn.outputs["Alpha"], bsdf.inputs["Alpha"])
    m.diffuse_color = (*kit.rgb(DEEP), DEEP_ALPHA)
    return m


def deep_disc(segments=28, rings=(0.0, 0.4, 0.62, 0.8, 1.0)):
    """A flat disc on the water, its edge wavering; UV v runs from the middle (0) out (1)."""
    verts, uvs, faces = [], [], []
    waver = [
        1 + DEEP_WAVER / DEEP_R * (noise.noise(Vector((math.cos(a) * 1.7, math.sin(a) * 1.7, 0.5))) * 2)
        for a in (math.tau * k / segments for k in range(segments))
    ]
    verts.append((0, 0, DEEP_Z))
    uvs.append((0.5, 0.0))
    for t in rings[1:]:
        for k in range(segments):
            a = math.tau * k / segments
            r = DEEP_R * t * (waver[k] if t > 0.7 else 1)
            verts.append((r * math.cos(a), r * math.sin(a), DEEP_Z))
            uvs.append((0.5, t))

    def ring(i):
        return 1 + (i - 1) * segments

    for k in range(segments):
        faces.append((0, ring(1) + k, ring(1) + (k + 1) % segments))
    for i in range(1, len(rings) - 1):
        for k in range(segments):
            j = (k + 1) % segments
            faces.append((ring(i) + k, ring(i + 1) + k, ring(i + 1) + j, ring(i) + j))
    ob = kit.from_pydata("deep", verts, faces)
    uv = ob.data.uv_layers.new(name="UVMap")
    for p in ob.data.polygons:
        for li in p.loop_indices:
            uv.data[li].uv = uvs[ob.data.loops[li].vertex_index]
    return ob


# -- assembling ----------------------------------------------------------------------------
def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    rock_m = kit.material("sea_rock", ROCK, rough=0.8)
    top_m = kit.material("sea_rock_top", ROCK_TOP, rough=0.75)
    wet_m = kit.material("sea_rock_wet", ROCK_WET, rough=0.45)
    foam_m = kit.material("sea_foam", FOAM, rough=0.6)
    deep_m = deep_material()

    bm = rock_bmesh()
    radius = waterline(bm)
    rock = kit.from_bmesh("rock", bm, rock_m)
    kit.set_material(rock, top_m, kit.faces_where(rock, lambda c, n: n.z > 0.62 and c.z > 0.16))
    # the wet foot: the small faces just above the water, and those that look down
    me = rock.data
    wet = {p.index for p in me.polygons if max(me.vertices[i].co.z for i in p.vertices) < WET_Z or p.normal.z < -0.3}
    kit.set_material(rock, wet_m, wet)
    kit.smooth(rock, angle=26)

    bm_foam = bmesh.new()
    foam(bm_foam, radius)
    foam_ob = kit.from_bmesh("foam", bm_foam, foam_m)
    kit.smooth(foam_ob, angle=60)

    deep = deep_disc()
    kit.set_material(deep, deep_m)

    print("waterline radius: %.3f .. %.3f" % (min(radius), max(radius)))
    # the same rock in shallow water, where the GBA draws no darker water round it
    copies = []
    for ob in (rock, foam_ob):
        c = ob.copy()
        c.data = ob.data.copy()
        bpy.context.collection.objects.link(c)
        copies.append(c)
    shallow = kit.join(copies, "sea_rock_shallow")
    sea_rock = kit.join([rock, foam_ob, deep], "sea_rock")
    kit.export([sea_rock, shallow], "sea_rock", out, blend)


main()
