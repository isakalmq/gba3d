# The round overworld tree of Emerald's General tileset (Littleroot Town, most of Hoenn's
# towns and routes; forests are rows of it), built from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/tree.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/tree.glb. WorldView3D draws all the trees of a map as one
# MultiMesh from the first mesh in the GLB, so the tree is ONE mesh with three materials
# (light leaves, dark leaves, bark) and a strict triangle budget (at most 1,500).
#
# The sprite (a 2x2 metatile block, 32 x 32 px, plus a few px of canopy on the row above):
# a round, bushy broadleaf canopy about 2 tiles across made of small scalloped leaf clumps,
# highlights #b5ff84 and light #84c663 on top, mid #398c31 lower down and in the gaps, a dark
# olive underside and outlines #395200; under it, a short thick trunk #6b5a5a / #423931 with
# splayed roots. The dark green on the grass round its base (#18a56b) is the drawn-in shadow,
# left to the lighting.
#
# The model: a dome of 28 rounded leaf clumps pushed part-way out of a core. Each clump is a
# cap (flattened, a little lumpy) whose axis leans up from the canopy's surface, so the disc
# round its pole is its upper side: on the clumps of the upper canopy that crown is light
# green (the sprite's light scallop tops); the rest of every clump and the core are mid green
# (the colour that dominates the sprite). The core shows between the clumps and as the
# underside; its normals point down, so it stays in shade from every side, as the sprite's
# dark olive gaps and underside.
#
# The normals are set, not computed from the few triangles: each clump's own, turned further
# out and down towards its rim (a lit top, a shaded edge) and blended with the canopy's, so
# the crown shades as one soft mass. The faces of each part hidden inside another are
# dropped, which spends the budget on what shows. The tree is round in plan and looks the
# same from every side, because WorldView3D turns every tree by a random angle. A short, thick,
# flared trunk with three roots stands under it.
#
# Size: canopy 1.97-2.03 across (trees in a forest stand 2 tiles apart, so neighbouring
# canopies just touch), its underside 0.73 up, the top 2.55 (the player is 1.5).
#
# Origin: the base of the trunk, centred, at ground level. The roots reach a little below
# the ground so the tree stays planted on a slightly lower floor.
import math
import os
import random
import sys

import bmesh
from mathutils import Vector, noise

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

SEED = 5

# the canopy's envelope: an ellipsoid through the clumps' outer surfaces, its top half
# taller than its bottom half (a domed top, a flatter underside)
HALF_W = 1.0  # half the canopy's width (the clumps reach 0.98-1.01)
CENTRE_Z = 1.42  # height of its widest point
UP_Z = 1.18  # widest point -> top     (the clumps reach 2.55)
DOWN_Z = 0.78  # widest point -> underside (the core's underside at 0.73)
DEPTH = 0.15  # how far the clumps stand out of the core

N_CLUMPS = 28  # clumps over the envelope from LOWEST_EL up to the top
LOWEST_EL = -60  # degrees: below this the core is the underside
CLUMP_R = 0.32  # clump radius on top; lower clumps grow towards CLUMP_R_LOW
CLUMP_R_LOW = 0.37
CLUMP_FLAT = 0.88  # vertical squash of a clump's top half
CLUMP_FLAT_LOW = 0.6  # and of its bottom half
LUMPS = 0.05  # radial noise on the clumps
CAP_SEGMENTS = 12  # a clump is a cap round an axis, with rings at these polar angles; the
CAP_RINGS = (44, 78, 112)  # last ring lies inside the core, the disc inside the first is the crown
CAP_TILT = 0.5  # a cap's axis leans from the canopy's normal towards straight up by this
CAP_PUFF = 1.03  # cap vertices sit this far out, so its faces straddle the true surface
CAP_SAG = 0.07
CORE_SUBDIV = 2  # Blender counts the bare icosahedron as 1: 2 is 80 faces (a finer core
# is hardly culled, the clumps being smaller than its faces)
ROUNDER = 0.7  # clump normals turn this much further from the cap's axis towards its rim
RIM_SHADE = 0.9  # and down, so each clump darkens towards its lower edge (see clump_normal)
AS_ONE = 0.6  # then blend towards the envelope's normal, so the crown shades as one mass
CORE_SHADE = 1.6  # how far the core's normals tilt down (see core_normal)
CROWN_EL = 10  # clumps above this elevation (degrees, +-CROWN_JITTER) have light crowns
CROWN_JITTER = 12
TOP_R = 1.15  # the clump on top is this much bigger, to close the top

TRUNK = [  # (height, radius, root flare) rings from below the ground up into the core
    (-0.12, 0.23, 0.17),
    (0.00, 0.23, 0.17),
    (0.12, 0.2, 0.07),
    (0.35, 0.18, 0.0),
    (0.95, 0.165, 0.0),
]
TRUNK_SIDES = 12
ROOTS = 3

LEAF_LIGHT = "#98dc5c"  # the clumps' crowns
LEAF_DARK = "#3a8a2c"  # the rest of the clumps, and the core
BARK = "#6b5a5a"


# -- solids --------------------------------------------------------------------------------
def frame(axis):
    """Two unit vectors perpendicular to axis and to each other."""
    a = Vector(axis).normalized()
    u = (Vector((0, 0, 1)) if abs(a.z) < 0.9 else Vector((1, 0, 0))).cross(a).normalized()
    return u, a.cross(u)


def cap_mesh(axis, segments, rings, turn=0.0):
    """A unit-sphere cap round axis: a pole and rings at the given polar angles (degrees),
    open below the last ring. Each ring is turned half a step from the one above, so the
    quads between them split into even triangles. Returns (unit directions, faces)."""
    a = Vector(axis).normalized()
    u, v = frame(a)
    dirs = [a]
    for k, th in enumerate(rings):
        t = math.radians(th)
        for j in range(segments):
            f = turn + math.tau * (j + 0.5 * k) / segments
            dirs.append(u * (math.sin(t) * math.cos(f)) + v * (math.sin(t) * math.sin(f)) + a * math.cos(t))
    dirs = [d * CAP_PUFF for d in dirs]
    faces = [[0, 1 + j, 1 + (j + 1) % segments] for j in range(segments)]
    for k in range(len(rings) - 1):
        o0, o1 = 1 + k * segments, 1 + (k + 1) * segments
        for j in range(segments):
            j1 = (j + 1) % segments
            faces.append([o0 + j, o1 + j, o0 + j1])
            faces.append([o0 + j1, o1 + j, o1 + j1])
    return dirs, faces


def ico_mesh(subdiv):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    dirs = [v.co.copy() for v in bm.verts]
    faces = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    return dirs, faces


class Solid:
    """An ellipsoid with separate vertical radii above and below its centre, meshed from unit
    directions (a cap or a whole sphere) that are scaled onto it with a little radial noise.
    Knows whether a point is surely inside its mesh, and its normal at a point."""

    def __init__(self, centre, r, rz_up, rz_down, mesh, mats, sag, lumps=0.0, seed=0.0, bend=None):
        self.c = Vector(centre)
        self.r, self.up, self.down = r, rz_up, rz_down
        dirs, self.faces = mesh
        self.mats = mats if isinstance(mats, list) else [mats] * len(self.faces)
        self.verts, self.normals = [], []
        off = Vector((seed, seed * 0.37, seed * 0.71))
        for d in dirs:
            k = 1.0 + lumps * noise.noise(d * 1.6 + off)
            q = Vector((d.x * r, d.y * r, d.z * (rz_up if d.z > 0 else rz_down))) * k
            p = self.c + q
            self.verts.append(p)
            self.normals.append(bend(p, self.normal(p)) if bend else self.normal(p))
        # the mesh is inscribed in the ellipsoid: a point is surely inside the mesh when it is
        # this far in (sag: how far the faces dip below the surface), less the noise
        self.margin = 1.0 - sag - lumps

    def _q(self, p):
        q = p - self.c
        return Vector((q.x / self.r, q.y / self.r, q.z / (self.up if q.z > 0 else self.down)))

    def inside(self, p):
        return self._q(p).length < self.margin

    def normal(self, p):
        q = p - self.c
        rz = self.up if q.z > 0 else self.down
        return Vector((q.x / self.r**2, q.y / self.r**2, q.z / rz**2)).normalized()


def envelope_point(az, el):
    """A point on the canopy envelope in the direction (azimuth, elevation), and its normal."""
    rz = UP_Z if el > 0 else DOWN_Z
    d = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    p = d / math.sqrt((d.x / HALF_W) ** 2 + (d.y / HALF_W) ** 2 + (d.z / rz) ** 2)
    n = Vector((p.x / HALF_W**2, p.y / HALF_W**2, p.z / rz**2)).normalized()
    return Vector((0, 0, CENTRE_Z)) + p, n


def envelope_normal(p):
    """The envelope's normal at the point of it nearest in direction to p."""
    q = p - Vector((0, 0, CENTRE_Z))
    rz = UP_Z if q.z > 0 else DOWN_Z
    return Vector((q.x / HALF_W**2, q.y / HALF_W**2, q.z / rz**2)).normalized()


def clumps(rng):
    """Leaf clumps spread evenly over the envelope: one on top, the rest on a Fibonacci
    spiral down to LOWEST_EL. Each is a cap whose axis leans from the canopy's normal towards
    straight up, so the disc round its pole (the crown) is the clump's upper side: light green
    on the upper clumps, like the light tops of the sprite's scallops; the rest is mid green."""
    out = []
    lo = math.sin(math.radians(LOWEST_EL))
    hi = math.sin(math.radians(70))  # below the top clump
    golden = math.pi * (3 - math.sqrt(5))
    for i in range(N_CLUMPS):
        if i == 0:
            el, az = math.pi / 2, 0.0
        else:
            t = (i - 0.5) / (N_CLUMPS - 1)
            el = math.asin(hi - t * (hi - lo)) + math.radians(rng.uniform(-3, 3))
            az = i * golden + rng.uniform(-0.15, 0.15)
        f = max(0.0, -math.sin(el)) / max(1e-6, -lo)  # 0 at the equator and above, 1 at the bottom
        r = (CLUMP_R + (CLUMP_R_LOW - CLUMP_R) * f) * rng.uniform(0.9, 1.1) * (TOP_R if i == 0 else 1.0)
        p, n = envelope_point(az, el)
        centre = p - n * r * rng.uniform(0.95, 1.05)
        axis = (n + Vector((0, 0, CAP_TILT))).normalized()
        crown = 0 if math.degrees(el) > CROWN_EL + rng.uniform(-CROWN_JITTER, CROWN_JITTER) else 1
        mesh = cap_mesh(axis, CAP_SEGMENTS, CAP_RINGS, turn=rng.uniform(0, math.tau))
        mats = [crown] * CAP_SEGMENTS + [1] * (len(mesh[1]) - CAP_SEGMENTS)
        out.append(
            Solid(
                centre,
                r,
                r * CLUMP_FLAT,
                r * CLUMP_FLAT_LOW,
                mesh,
                mats,
                sag=CAP_SAG,
                lumps=LUMPS,
                seed=rng.uniform(0, 100),
                bend=clump_normal(axis),
            )
        )
    return out


def clump_normal(axis):
    """Shading for a clump's normals: turned further from the cap's axis towards its rim and
    tilted down there, so each clump is lit on its crown and shaded round its edge from any
    side, like the sprite's scallops (light tops, dark rims), whichever way the tree is
    turned and wherever the sun is."""
    down = Vector((0, 0, -1))

    def bend(p, n):
        rim = 1.0 - max(0.0, n.dot(axis))
        n = (n + (n - axis) * ROUNDER + down * (RIM_SHADE * rim)).normalized()
        return n.lerp(envelope_normal(p), AS_ONE).normalized()

    return bend


def core_normal(p, n):
    """The core shows in the gaps between the clumps and as the underside: tilt its normals
    down, so it stays in shade from every side, like the sprite's dark outlines."""
    return (n + Vector((0, 0, -CORE_SHADE))).normalized()


def trunk_mesh():
    """The trunk as (verts, faces, normals): rings of TRUNK_SIDES with three root flares."""
    verts, faces = [], []
    n = TRUNK_SIDES
    for z, r, flare in TRUNK:
        for j in range(n):
            a = math.tau * j / n
            root = max(0.0, math.cos(ROOTS * a)) ** 2
            rr = r + flare * root
            verts.append(Vector((rr * math.cos(a), rr * math.sin(a), z)))
    for i in range(len(TRUNK) - 1):
        for j in range(n):
            a0, a1 = i * n + j, i * n + (j + 1) % n
            faces.append([a0, a1, a1 + n, a0 + n])
    top = len(verts)
    verts.append(Vector((0, 0, TRUNK[-1][0])))
    last = (len(TRUNK) - 1) * n
    for j in range(n):
        faces.append([last + j, last + (j + 1) % n, top])
    # smooth normals: outward, tilted by the profile's slope
    normals = []
    for i, (z, r, flare) in enumerate(TRUNK):
        i0, i1 = max(0, i - 1), min(len(TRUNK) - 1, i + 1)
        for j in range(n):
            a = math.tau * j / n
            p0, p1 = verts[i0 * n + j], verts[i1 * n + j]
            dr = math.hypot(p1.x, p1.y) - math.hypot(p0.x, p0.y)
            dz = p1.z - p0.z
            radial = Vector((math.cos(a), math.sin(a), 0))
            normals.append((radial * dz - Vector((0, 0, 1)) * dr).normalized())
    normals.append(Vector((0, 0, 1)))
    return verts, faces, normals


def build():
    rng = random.Random(SEED)
    solids = clumps(rng)
    core = Solid(
        (0, 0, CENTRE_Z),
        HALF_W - DEPTH,
        UP_Z - DEPTH,
        DOWN_Z - DEPTH * 0.6,
        ico_mesh(CORE_SUBDIV),
        1,
        sag=0.03,
        bend=core_normal,
    )
    parts = [(s, s.verts, s.faces, s.normals, s.mats) for s in solids]
    parts.append((core, core.verts, core.faces, core.normals, core.mats))
    tv, tf, tn = trunk_mesh()
    parts.append((None, tv, tf, tn, [2] * len(tf)))
    blockers = solids + [core]

    verts, normals, faces, mats = [], [], [], []
    for owner, vs, fs, ns, mat in parts:
        others = [b for b in blockers if b is not owner]
        keep, kmats = [], []
        for f, m in zip(fs, mat):
            hidden = any(all(b.inside(vs[i]) for i in f) for b in others)
            if not hidden:
                keep.append(f)
                kmats.append(m)
        used = sorted({i for f in keep for i in f})
        remap = {old: len(verts) + k for k, old in enumerate(used)}
        verts += [vs[i] for i in used]
        normals += [ns[i] for i in used]
        faces += [[remap[i] for i in f] for f in keep]
        mats += kmats

    # a cap is open below its last ring, so that ring must lie inside the core everywhere
    bad = sum(1 for s in solids for p in s.verts[-CAP_SEGMENTS:] if not core.inside(p))
    if bad:
        raise SystemExit(f"tree.py: {bad} cap rim vertices outside the core would leave holes")
    leaves = [p for s in solids for p in s.verts] + core.verts
    width = 2 * max(math.hypot(p.x, p.y) for p in leaves)
    print(
        f"canopy: {width:.2f} across, underside {min(p.z for p in leaves):.2f} "
        f"({core.c.z - core.down:.2f} at the trunk), top {max(p.z for p in leaves):.2f}"
    )
    return verts, normals, faces, mats


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    materials = [
        kit.material("leaf_light", LEAF_LIGHT, rough=0.75),
        kit.material("leaf_dark", LEAF_DARK, rough=0.8),
        kit.material("bark", BARK, rough=0.9),
    ]
    verts, normals, faces, mats = build()
    tree = kit.from_pydata("tree", verts, faces)
    me = tree.data
    for m in materials:
        me.materials.append(m)
    for p, m in zip(me.polygons, mats):
        p.material_index = m
        p.use_smooth = True
    me.normals_split_custom_set_from_vertices([tuple(n) for n in normals])
    kit.export([tree], "tree", out, blend)


main()
