"""Small connected control meshes for the character generator. Front is -Y."""

import math

import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def signed_pow(x, p):
    return math.copysign(abs(x) ** p, x)


def hexc(s):
    s = s.lstrip("#")
    return tuple(int(s[i : i + 2], 16) / 255 for i in (0, 2, 4))


def step(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def angles(n):
    return [math.tau * i / n for i in range(n)]


class Part:
    """One skinning rule. Each closed surface may carry several material bands."""

    def __init__(self, bones, material, region=""):
        self.bm = bmesh.new()
        self.bones = bones
        self.material = material
        self.face_mat = {}
        self.region = region
        self.stitching = None
        self.fine = False  # fine enough as it is, without subdivision

    def surface(self, rows, mats=None, folded=False, cyclic=False):
        """Bridge rings of matching samples. End fans are hidden inside rounded lips."""
        bm = self.bm
        rings = [[bm.verts.new(p) for p in row] for row in rows]
        faces = []

        def face(verts, i):
            f = bm.faces.new(verts)
            faces.append(f)
            if mats and mats[i]:
                self.face_mat[f] = mats[i]

        for i, (a, b) in enumerate(zip(rings, rings[1:] + (rings[:1] if cyclic else []))):
            for j in range(len(a)):
                face((a[j - 1], a[j], b[j], b[j - 1]), i)
        for k in () if cyclic else (0, -1):
            row = rings[k]
            if folded:
                # The ring runs out along a piece of fabric and returns on its
                # inside. Join corresponding samples along its narrow edge.
                for j in range(len(row) // 2 - 1):
                    face((row[j], row[j + 1], row[-j - 2], row[-j - 1]), k)
            else:
                mid = bm.verts.new(sum((v.co for v in row), Vector()) / len(row))
                for j in range(len(row)):
                    face((row[j - 1], row[j], mid), k)
        bmesh.ops.recalc_face_normals(bm, faces=faces)
        return faces

    def loft(self, profile, n=14, *, x=0, y=0.02, power=1, mats=None, warp=None):
        """Cross sections from (height, half width, depth [, centre x, centre y])."""
        rows = []
        for i, (z, rx, ry, *offset) in enumerate(profile):
            cx, cy = offset or (x, y)
            row = []
            for a in angles(n):
                u, v = signed_pow(math.sin(a), power), -signed_pow(math.cos(a), power)
                p = Vector((cx + rx * u, cy + ry * v, z))
                if warp:
                    warp(p, a, i)
                row.append(p)
            rows.append(row)
        return self.surface(rows, mats)

    def oval(self, centre, radii, n=12, steps=8):
        x, y, z = centre
        rx, ry, rz = radii
        self.loft(
            [
                (z - rz * math.cos(t), rx * math.sin(t), ry * math.sin(t))
                for t in (math.pi * i / steps for i in range(1, steps))
            ],
            n,
            x=x,
            y=y,
        )

    def sweep(self, path, n=10, *, flutes=0, crown=False):
        """Tapered lock or piping. Path samples are (x,y,z,half width,depth).
        Use the projected tangent so the section stays facing the camera through a curl.
        """
        # Refine only along the curved axis. This rounds the outer radius of
        # tight curls without paying another subdivision level on the whole model.
        if len(path) >= 6:
            dense = [path[0]]
            for i, p in enumerate(path[1:], 1):
                dense.append(tuple((a + b) * 0.5 for a, b in zip(path[i - 1], p)))
                if i < len(path) - 1:
                    dense.append(tuple((a + 6 * b + c) / 8 for a, b, c in zip(path[i - 1], p, path[i + 1])))
            path = dense + [path[-1]]
        centres = [Vector(p[:3]) for p in path]
        rows = []
        for i, c in enumerate(centres):
            t = centres[min(i + 1, len(path) - 1)] - centres[max(0, i - 1)]
            if crown:
                # The root grows toward the camera over the top of the head.
                # Follow the scalp normal there to avoid a twist at the part.
                normal = c.normalized()
                across = normal.cross(t).normalized()
                normal = t.cross(across).normalized()
            else:
                across = Vector((-t.z, 0, t.x)).normalized()
                normal = Vector((0, -1, 0))
            width, depth = path[i][3:]
            row = []
            for a in angles(n):
                # Broad shallow ridges, swept with the flow of the hair.
                r = 1 - 0.098 * math.cos(flutes * a + 0.08 * i) if flutes else 1
                p = c + across * (math.sin(a) * width * r)
                p += normal * (math.cos(a) * depth * r)
                row.append(p)
            rows.append(row)
        self.surface(rows)

    def taper(self, path, n=12, *, flat=1.0, facing=None, crease=0.0):
        """A cone or leaf along (centre, radius) samples, free to point in any direction.
        flat thins it along the side it turns to `facing`; crease folds it down the middle.
        """
        centres = [Vector(c) for c, _ in path]
        rows = []
        for i, (c, (_, r)) in enumerate(zip(centres, path)):
            t = (centres[min(i + 1, len(path) - 1)] - centres[max(0, i - 1)]).normalized()
            up = Vector(facing) if facing else Vector((0, 0, 1) if abs(t.z) < 0.8 else (0, 1, 0))
            normal = (up - t * up.dot(t)).normalized()
            across = t.cross(normal)
            row = []
            for a in angles(n):
                fold = crease * r * (abs(math.sin(a)) - 0.5)
                row.append(c + across * (r * math.sin(a)) + normal * (flat * r * math.cos(a) + fold))
            rows.append(row)
        self.surface(rows)

    def ribbon(self, points, width, thickness, cyclic=False):
        """A flat strap along (position, outward normal) samples, lying on a surface."""
        at, count = [Vector(p) for p, _ in points], len(points)
        rows = []
        for i, (c, (_, normal)) in enumerate(zip(at, points)):
            before = at[i - 1] if i or cyclic else c
            after = at[(i + 1) % count] if i < count - 1 or cyclic else c
            across = (after - before).cross(normal).normalized()
            section = ((-1, -0.6), (-1, 0.55), (-0.86, 1), (0, 1.1), (0.86, 1), (1, 0.55), (1, -0.6), (0, -0.8))
            rows.append([c + across * (u * width / 2) + normal * (v * thickness) for u, v in section])
        self.surface(rows, cyclic=cyclic)


class Surface:
    """Finds places on garments that are already built, to lay straps and trim on them."""

    def __init__(self, *parts):
        self.trees = [BVHTree.FromBMesh(p.bm) for p in parts]

    def hit(self, inside, direction):
        """The outermost (position, normal) seen from `inside`, looking along `direction`."""
        inside, d = Vector(inside), Vector(direction).normalized()
        best = None
        for tree in self.trees:
            p, n, _, distance = tree.ray_cast(inside + d * 4, -d, 4)
            if p is not None and (best is None or distance < best[2]):
                best = (p, n if n.dot(d) > 0 else -n, distance)
        if best is None:
            raise ValueError(f"no garment along {tuple(d)} from {tuple(inside)}")
        return best[:2]

    def front(self, x, z):
        return self.hit((x, 0, z), (0, -1, 0))


def smooth_normals(points, cyclic=False):
    """Facets give each hit its own normal: average the neighbours so a strap lies even."""
    count = len(points)
    out = []
    for i, (p, n) in enumerate(points):
        near = [(i + k) % count if cyclic else min(count - 1, max(0, i + k)) for k in (-2, -1, 1, 2)]
        out.append((p, (n + sum((points[k][1] for k in near), Vector())).normalized()))
    return out
