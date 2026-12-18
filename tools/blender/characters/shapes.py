"""Small connected control meshes for the character generator. Front is -Y."""

import math

import bmesh
from mathutils import Vector


def signed_pow(x, p):
    return math.copysign(abs(x) ** p, x)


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
