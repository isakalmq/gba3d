"""Things that a character wears over the clothes or carries: wings, a staff, a swimming ring, a ruff."""

import math

from mathutils import Vector

from gear import TORSO
from shapes import Part, angles, smooth_normals

FRONT = Vector((0, -1, 0))


def ruff_part(neck):
    """A wide collar of folded lace round the neck."""
    ruff = Part(["Torso", "Neck"], "Collar")
    rows = []
    for r, z, wave in (
        (1.20, 1.95, 0.0),
        (1.24, 2.02, 0.0),
        (1.60, 2.03, 0.3),
        (2.06, 1.99, 1.0),
        (2.10, 1.95, 1.0),
        (1.60, 1.95, 0.3),
    ):
        row = []
        for a in angles(60):
            q = neck * r * (1 + 0.03 * wave * math.sin(10 * a))
            drop = 0.09 * max(0, math.cos(a)) ** 2 * (r - 1.0)
            row.append((q * math.sin(a), 0.02 - 0.98 * q * math.cos(a), z - drop + 0.035 * wave * math.cos(10 * a)))
        rows.append(row)
    ruff.surface(rows)
    return ruff


def bow_tie(cloth):
    """A big bow tie, without tails."""
    at = cloth.front(0, 1.80)[0] + FRONT * 0.05
    parts = []
    for s in (-1, 1):
        loop = Part(["Torso", "Neck"], "Tie")
        loop.taper(
            [
                (at + Vector((s * x, -0.01, 0.01 * x)), r)
                for x, r in ((0, 0.04), (0.06, 0.075), (0.16, 0.125), (0.25, 0.135), (0.28, 0.06))
            ],
            12,
            flat=0.5,
            facing=FRONT,
        )
        parts.append(loop)
    knot = Part(["Torso", "Neck"], "Tie")
    knot.oval(at + FRONT * 0.03, (0.06, 0.055, 0.065), 10, 6)
    return [*parts, knot]


def edge_parts(cloth, hem, top=1.50):
    """Braid down both edges of an open coat."""
    parts = []
    for s in (-1, 1):
        braid = Part(TORSO, "Edge", "hem")
        points = [cloth.hit((s * 0.205, 0.02, hem + 0.03 + (top - hem) * i / 12), FRONT) for i in range(13)]
        braid.ribbon(smooth_normals(points), 0.055, 0.016)
        parts.append(braid)
    return parts


def wing_parts(depth):
    """Two pairs of thin wings on the back, like an insect's."""
    parts = []
    for s in (-1, 1):
        for tip, width in (((0.98, 0.34, 0.56), 0.20), ((0.92, 0.36, -0.42), 0.17)):
            wing = Part(["Torso"], "Wings")
            root = Vector((s * 0.08, 0.02 + depth * 1.05, 1.66))
            end = Vector((s * tip[0], tip[1], tip[2]))
            path = []
            for t, w in ((0, 0.18), (0.12, 0.35), (0.35, 0.78), (0.62, 1.0), (0.84, 0.80), (0.96, 0.36), (1, 0.05)):
                path.append((root + end * t, width * w))
            wing.taper(path, 12, flat=0.16, facing=(0, 1, 0))
            parts.append(wing)
    return parts


def staff_parts():
    """A walking staff in the right hand, with a stone set in its top."""
    foot, head = Vector((-0.66, -0.36, 0.02)), Vector((-0.62, -0.42, 2.12))
    staff = Part(["Hips"], "Staff")
    staff.taper([(foot.lerp(head, t), r) for t, r in ((0, 0.045), (0.02, 0.055), (0.9, 0.055), (1, 0.07))], 10)
    top = head + Vector((0, 0, 0.12))
    for a in angles(3):
        out = Vector((math.cos(a + 0.5), math.sin(a + 0.5), 0))
        claw = [
            (head + out * x + Vector((0, 0, z)), r)
            for x, z, r in ((0, -0.03, 0.05), (0.12, 0.10, 0.04), (0.10, 0.24, 0.02))
        ]
        staff.taper(claw, 8)
    stone = Part(["Hips"], "Stone")
    stone.oval(top, (0.10, 0.10, 0.13), 12, 8)
    return [staff, stone]


def ring_part(height, inner=0.40, thick=0.205, bones=("Hips", "Abdomen")):
    """An inflated swimming ring round the waist."""
    ring = Part(list(bones), "Ring")
    rows = []
    for a in angles(36):
        row = []
        for b in angles(12):
            r = inner + thick * (1 + math.cos(b))
            row.append((r * math.sin(a), 0.02 - 0.92 * r * math.cos(a), height + 0.88 * thick * math.sin(b)))
        rows.append(row)
    ring.surface(rows, cyclic=True)
    return ring
