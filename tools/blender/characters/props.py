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
                for x, r in ((0, 0.05), (0.07, 0.10), (0.19, 0.165), (0.30, 0.18), (0.335, 0.08))
            ],
            12,
            flat=0.5,
            facing=FRONT,
        )
        parts.append(loop)
    knot = Part(["Torso", "Neck"], "Tie")
    knot.oval(at + FRONT * 0.03, (0.075, 0.07, 0.08), 10, 6)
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


def pole(foot, head, material, thick):
    stick = Part(["Torso"], material)
    foot, head = Vector(foot), Vector(head)
    stick.taper([(foot.lerp(head, t), r * thick) for t, r in ((0, 0.8), (0.02, 1), (0.6, 0.95), (1, 0.7))], 10)
    return stick


def net_parts():
    """A butterfly net on a long stick, carried upright in the right hand."""
    foot, head = Vector((-0.60, -0.52, 0.98)), Vector((-1.04, -0.10, 2.20))
    along = (head - foot).normalized()
    centre = head + along * 0.30
    facing = Vector((0.25, -1, 0.35))
    facing = (facing - along * facing.dot(along)).normalized()
    side = along.cross(facing)
    hoop = Part(["Torso"], "Pole")
    rows = []
    for a in angles(28):
        out = side * math.cos(a) + along * math.sin(a)
        rows.append([centre + out * (0.30 + 0.035 * math.cos(b)) + facing * 0.035 * math.sin(b) for b in angles(8)])
    hoop.surface(rows, cyclic=True)
    bag = Part(["Torso"], "Net")
    rows = []
    for t, r in ((0, 0.285), (0.25, 0.27), (0.55, 0.21), (0.85, 0.12), (1.0, 0.04)):
        # It hangs down behind the hoop.
        at = centre - facing * 0.44 * t - Vector((0, 0, 0.12 * t * t))
        rows.append([at + (side * math.cos(a) + along * math.sin(a)) * r for a in angles(20)])
    bag.surface(rows)
    return [pole(foot, head, "Pole", 0.045), hoop, bag]


def rod_parts():
    """A fishing rod in the right hand, with a reel and a line to a float."""
    foot, head = Vector((-0.62, -0.44, 0.94)), Vector((-1.22, -0.62, 2.62))
    grip = Part(["Torso"], "Grip")
    grip.taper([(foot.lerp(head, t), r) for t, r in ((-0.02, 0.04), (0, 0.055), (0.26, 0.055), (0.28, 0.04))], 10)
    reel = Part(["Torso"], "Grip")
    reel.oval(foot.lerp(head, 0.34) + Vector((0.05, -0.08, 0)), (0.085, 0.07, 0.085), 12, 8)
    line = Part(["Torso"], "Line")
    end = head + Vector((-0.04, -0.10, -0.86))
    line.taper([(head.lerp(end, t), 0.012) for t in (0, 0.33, 0.66, 1)], 6)
    top, low = Part(["Torso"], "Float"), Part(["Torso"], "Line")
    top.oval(end, (0.075, 0.075, 0.085), 12, 8)
    low.oval(end - Vector((0, 0, 0.045)), (0.066, 0.066, 0.075), 12, 8)
    return [pole(foot, head, "Pole", 0.036), grip, reel, line, top, low]


def ring_part(height, stripes=None, inner=0.40, thick=0.205, bones=("Hips", "Abdomen")):
    """An inflated swimming ring round the waist, with broad stripes across it."""
    ring = Part(list(bones), "Ring")
    rows = []
    count = 48 if stripes else 36
    for a in angles(count):
        row = []
        for b in angles(12):
            r = inner + thick * (1 + math.cos(b))
            row.append((r * math.sin(a), 0.02 - 0.92 * r * math.cos(a), height + 0.88 * thick * math.sin(b)))
        rows.append(row)
    faces = ring.surface(rows, cyclic=True)
    for i, face in enumerate(faces if stripes else ()):
        # Six of them, a little narrower than the gaps between them.
        if i // 12 % 8 < 3:
            ring.face_mat[face] = "RingStripe"
    return [ring]
