# The flower bed of Pokémon Emerald's General tileset (metatile 0x004): the red-and-peach
# flowers that dot Littleroot Town and most of Hoenn's towns, one clump per tile. Built
# from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/flowers.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/flowers.glb. WorldView3D draws every flower tile of a map as one
# MultiMesh of the GLB's first mesh, so this is ONE mesh object: four materials (leaf, young
# leaf, petal, centre), each a surface, and under 1,200 triangles (many are drawn at once).
#
# The sprite (16 x 16 px): a low leafy clump that fills the tile (px 0-15, rows 2-14), mid
# green #398c31 with dark olive #395200 between the leaf clusters and light #84c663 on their
# tops, and the clump's shadow on the grass under its front edge. It carries three blossoms
# in a loose triangle in its upper middle, centred on px (7, 4) at the back, (3, 9) front
# left and (10, 8) front right; each is a 6 x 4 px cross of peach #ffc694 petals round a
# 2 x 2 red #ce4252 centre, with a pixel or two of leaf between neighbours. On the GBA the
# tile is animated: the blossoms sway.
#
# Here: a mound of broad, arching leaves in three tiers round a small core: nine blunt outer
# leaves that droop to the grass (the sprite's rounded leaf clusters), six shorter ones for
# the mound's shoulder, and three lighter young leaves rising between the blossoms (the
# sprite's highlights). The three blossoms rest on top in the sprite's triangle, re-centred
# on the tile because WorldView3D turns every clump by a random angle, each tilted a little
# outwards. A blossom is
# five round petals as one cupped, scalloped disc, with a lens-shaped underside and a groove
# between the petals, and a domed red centre. The leaves are folded along the midrib, so the
# sun lights one half and leaves the other darker, as the sprite's two-tone leaves.
#
# Size: about 0.9 across (neighbouring tiles read as one bed with a little grass between
# the clumps, as on the GBA), 0.31 high (the player's shin), blossoms 0.30 across with a
# red centre a third of that, as the sprite's 2 of 6 px.
# Origin: the middle of the tile, at ground level. Looks the same from every side.
import math
import os
import random
import sys

import bmesh
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

LEAF = "#398c31"  # the sprite's mid green
LEAF_YOUNG = "#66af4f"  # between that and the sprite's light #84c663
PETAL = "#ffc694"
CENTRE = "#ce4252"

# the blossoms' centres in the sprite (px from the tile's top-left corner: where the four
# pixels of each 2 x 2 red centre meet), re-centred on the tile so a turned clump stays on
# it, SPREAD x the sprite's distances apart; height of each
SPRITE_BLOSSOMS = ((7, 4), (3, 9), (10, 8))
SPREAD = 1.0
BLOSSOM_Z = (0.240, 0.228, 0.234)
BLOSSOM_R = 0.15  # petal tips: 0.30 across
BLOSSOM_TILT = math.radians(18)
CENTRE_R, CENTRE_H = 0.052, 0.036

rng = random.Random(4)


def jitter(a):
    return rng.uniform(-a, a)


# -- leaves --------------------------------------------------------------------------------
def leaf(
    bm,
    base,
    yaw,
    length,
    width,
    pitch,
    bend,
    side=0.0,
    roll=0.0,
    fold=0.3,
    thick=0.012,
    stations=(0.14, 0.36, 0.6, 0.82),
    tip=0.75,
):
    """A broad leaf as a thin closed solid: its midrib leaves `base` at `pitch` (radians
    above the horizontal, heading `yaw`) and bends down by `bend` and sideways by `side`
    towards the tip. The blade is folded down from the midrib (`fold` x half-width), so it
    has a lit and a shaded half; underneath it is a shallow chevron. `tip` shapes the end:
    0.75 pointed, 0.5 blunt."""
    us = (0.0, *stations, 1.0)

    def frame(u):
        th, ps = pitch - bend * u, yaw + side * u
        f = Vector((math.cos(ps) * math.cos(th), math.sin(ps) * math.cos(th), math.sin(th)))
        l = Matrix.Rotation(roll, 3, f) @ Vector((-math.sin(ps), math.cos(ps), 0))
        return f, l, f.cross(l)

    # the midrib, integrated along the bend
    pts, p = [Vector(base)], Vector(base)
    for u0, u1 in zip(us, us[1:]):
        k = max(2, int((u1 - u0) * 60))
        for j in range(k):
            p = p + frame(u0 + (u1 - u0) * (j + 0.5) / k)[0] * length * (u1 - u0) / k
        pts.append(p.copy())

    # ovate outline: a rounded base, widest 40-50% along
    um = 0.5 / (0.5 + tip)
    norm = um**0.5 * (1 - um) ** tip

    def half_w(u):
        return width / 2 * u**0.5 * (1 - u) ** tip / norm

    v0 = bm.verts.new(pts[0])
    end = bm.verts.new(pts[-1])
    secs = []
    for u, c in zip(us[1:-1], pts[1:-1]):
        f, l, n = frame(u)
        w = half_w(u)
        t = thick * (1 - 0.6 * u)
        secs.append(
            tuple(
                bm.verts.new(c + d)
                for d in (
                    l * w - n * fold * w,  # P: left edge
                    n * t,  # T: midrib, top
                    -l * w - n * fold * w,  # Q: right edge
                    -n * t * 0.3,
                )
            )
        )  # B: midrib, underneath
    new = bm.faces.new
    P, T, Q, B = secs[0]
    new((v0, T, P)), new((v0, Q, T)), new((v0, P, B)), new((v0, B, Q))
    for (P0, T0, Q0, B0), (P1, T1, Q1, B1) in zip(secs, secs[1:]):
        new((T0, T1, P1, P0)), new((Q0, Q1, T1, T0))
        new((P0, P1, B1, B0)), new((B0, B1, Q1, Q0))
    P, T, Q, B = secs[-1]
    new((T, end, P)), new((Q, end, T)), new((P, end, B)), new((B, end, Q))


# the mound, in tiers from the grass up: (count, first yaw, base radius, base height,
# length, width, pitch and bend in degrees, tip shape, young?, stations along the leaf).
# The young leaves start at 0.58 rad (33 degrees): the gaps between the blossoms are at
# about 33, 146 and 276 degrees.
TIERS = (
    (9, 0.35, 0.08, 0.05, 0.43, 0.24, 48, 95, 0.55, False, (0.12, 0.32, 0.54, 0.76, 0.92)),  # skirt, to the grass
    (6, 0.00, 0.04, 0.14, 0.30, 0.19, 55, 100, 0.6, False, (0.14, 0.36, 0.6, 0.82)),  # the mound's shoulder
    (3, 0.58, 0.00, 0.17, 0.22, 0.14, 70, 105, 0.75, True, (0.2, 0.5, 0.78)),  # young, between the blossoms
)


def leaves(bm_outer, bm_young):
    for n, yaw0, r0, z0, length, width, pitch, bend, tip, young, stations in TIERS:
        for i in range(n):
            yaw = 2 * math.pi * i / n + yaw0 + jitter(0.12)
            leaf(
                bm_young if young else bm_outer,
                (r0 * math.cos(yaw), r0 * math.sin(yaw), z0 + jitter(0.01)),
                yaw,
                length=length * (1 + jitter(0.09)),
                width=width * (1 + jitter(0.08)),
                pitch=math.radians(pitch + jitter(5)),
                bend=math.radians(bend + jitter(6)),
                side=jitter(0.2),
                roll=jitter(0.15),
                stations=stations,
                tip=tip,
            )


def dome(bm, profile, segments, matrix=Matrix.Identity(4)):
    """Spin (radius, z) points, from the open bottom rim up to the axis, round local Z."""
    rings = []
    for r, z in profile[:-1]:
        rings.append(
            [
                bm.verts.new(matrix @ Vector((r * math.cos(a), r * math.sin(a), z)))
                for a in (2 * math.pi * k / segments for k in range(segments))
            ]
        )
    top = bm.verts.new(matrix @ Vector((0, 0, profile[-1][1])))
    for lo, hi in zip(rings, rings[1:]):
        for k in range(segments):
            j = (k + 1) % segments
            bm.faces.new((lo[k], lo[j], hi[j], hi[k]))
    for k in range(segments):
        bm.faces.new((rings[-1][k], rings[-1][(k + 1) % segments], top))


# -- blossoms ------------------------------------------------------------------------------
def blossom(
    bm_petal, bm_centre, at, spin, tilt_dir, per=6, cup=0.026, under=0.028, crease=0.006, size=1.0, tilt=BLOSSOM_TILT
):
    """Five round petals as one scalloped, cupped disc with a lens-shaped underside, and a
    domed centre, at `at`, turned by `spin` and tilted by `tilt` towards `tilt_dir`. `size` scales it."""
    R = BLOSSOM_R
    c, p = 0.55 * R, 0.45 * R  # petals: circles of radius p, c from the middle
    axis = Vector((0, 0, 1)).cross(Vector((*tilt_dir, 0)))
    m = Matrix.Translation(at) @ (Matrix.Rotation(tilt, 4, axis) if axis.length > 1e-6 else Matrix())
    if size != 1:
        m = m @ Matrix.Scale(size, 4)
    half, rim = [], []
    for k in range(5 * per):
        d = math.radians(-36 + 72 * (k % per) / per)  # from the petal's middle
        a = spin + math.radians(72 * (k // per)) + d
        r = c * math.cos(d) + math.sqrt(max(p * p - (c * math.sin(d)) ** 2, 0.0))
        g = crease if k % per == 0 else 0.0  # a groove between petals
        rim.append(bm_petal.verts.new(m @ Vector((r * math.cos(a), r * math.sin(a), cup - 0.6 * g))))
        half.append(bm_petal.verts.new(m @ Vector((0.5 * r * math.cos(a), 0.5 * r * math.sin(a), cup * 0.25 - g))))
    mid = bm_petal.verts.new(m @ Vector((0, 0, 0)))
    bottom = bm_petal.verts.new(m @ Vector((0, 0, -under)))
    N = len(rim)
    for k in range(N):
        j = (k + 1) % N
        bm_petal.faces.new((mid, half[k], half[j]))
        bm_petal.faces.new((half[k], rim[k], rim[j], half[j]))
        bm_petal.faces.new((bottom, rim[j], rim[k]))
    # the centre: a dome sitting in the cup
    h = CENTRE_H
    dome(bm_centre, ((CENTRE_R, -0.003), (CENTRE_R * 0.96, h * 0.45), (CENTRE_R * 0.62, h * 0.86), (0, h)), 10, m)


def blossoms(bm_petal, bm_centre):
    xy = [((px - 8) / 16, (8 - py) / 16) for px, py in SPRITE_BLOSSOMS]
    cx = sum(x for x, _ in xy) / 3
    cy = sum(y for _, y in xy) / 3
    for (x, y), z in zip(xy, BLOSSOM_Z):
        x, y = (x - cx) * SPREAD, (y - cy) * SPREAD
        d = Vector((x, y)).normalized()
        blossom(bm_petal, bm_centre, Vector((x, y, z)), rng.uniform(0, 2 * math.pi), d)


# -- assembling ----------------------------------------------------------------------------
def check_closed(ob):
    """Every leaf and petal disc is a closed shell: warn if one is open or inside out."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bad = [e for e in bm.edges if len(e.link_faces) != 2]
    vol = bm.calc_volume(signed=True)
    bm.free()
    if bad or vol <= 0:
        print(f"WARNING {ob.name}: {len(bad)} open edges, signed volume {vol:.5f}")


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    leaf_m = kit.material("flower_leaf", LEAF, rough=0.5)
    young_m = kit.material("flower_leaf_young", LEAF_YOUNG, rough=0.5)
    petal_m = kit.material("flower_petal", PETAL, rough=0.55)
    centre_m = kit.material("flower_centre", CENTRE, rough=0.4)

    bm_leaf, bm_young, bm_petal, bm_centre = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
    leaves(bm_leaf, bm_young)
    blossoms(bm_petal, bm_centre)
    leaf_ob = kit.from_bmesh("leaves", bm_leaf, leaf_m)
    young_ob = kit.from_bmesh("young_leaves", bm_young, young_m)
    petal_ob = kit.from_bmesh("petals", bm_petal, petal_m)
    for ob in (leaf_ob, young_ob, petal_ob):
        check_closed(ob)

    # the core fills the middle of the mound, so no grass shows through between the leaves
    bm_core = bmesh.new()
    dome(bm_core, ((0.08, 0.0), (0.14, 0.05), (0.11, 0.12), (0, 0.155)), 10)
    core_ob = kit.from_bmesh("core", bm_core, leaf_m)
    centre_ob = kit.from_bmesh("centres", bm_centre, centre_m)

    for ob in (leaf_ob, young_ob, petal_ob, core_ob, centre_ob):
        kit.smooth(ob, angle=70)
    flowers = kit.join([leaf_ob, young_ob, petal_ob, core_ob, centre_ob], "flowers")
    kit.export([flowers], "flowers", out, blend)


if __name__ == "__main__":
    main()
