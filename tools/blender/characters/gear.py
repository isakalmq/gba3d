"""Collars, bags, straps and sewn-on trim, laid on garments that are already built."""

import math

from mathutils import Vector

from shapes import Part, angles, signed_pow, smooth_normals

TORSO = ["Hips", "Abdomen", "Torso", "Neck"]


def collar_part(style, neck):
    """An open collar around the neck: "stand" turns up, "points" folds down over the top."""
    collar = Part(["Torso", "Neck"], "Collar")
    # (height, radius, half of the front opening, how much further the front reaches down)
    if style == "stand":
        profile = ((1.90, 1.22, 0.10, 0.16), (1.97, 1.40, 0.16, 0.09), (2.05, 1.55, 0.34, 0.01), (2.11, 1.66, 0.52, 0))
    else:
        profile = (
            (2.03, 1.24, 0.12, 0.10),
            (2.05, 1.42, 0.12, 0.12),
            (2.00, 1.66, 0.13, 0.20),
            (1.94, 1.84, 0.30, 0.28),
        )
    rows = []
    for z, r, gap, drop in profile:
        sweep = [gap + (math.tau - 2 * gap) * i / 20 for i in range(21)]
        row = []
        for thickness, path in ((0, sweep), (0.035, reversed(sweep))):
            for a in path:
                front = max(0, math.cos(a)) ** 3
                q = neck * r - thickness
                row.append((q * math.sin(a), 0.02 - q * 1.06 * math.cos(a), z - drop * front))
        rows.append(row)
    collar.surface(rows, folded=True)
    return collar


def zip_part(cloth, top, bottom):
    """A placket down the middle of the front."""
    strip = Part(TORSO, "Zip", "hem")
    points = [cloth.front(0, top + (bottom - top) * i / 12) for i in range(13)]
    strip.ribbon(smooth_normals(points), 0.062, 0.016)
    return strip


def pocket_parts(cloth, z):
    """The piped rings of two round pockets, open towards the side seams."""
    parts = []
    for s in (-1, 1):
        ring = Part(TORSO, "Zip", "hem")
        points = []
        for i in range(13):
            b = math.radians(70 + 220 * i / 12)
            a = 0.92 + 0.27 * math.cos(b)
            points.append(cloth.hit((0, 0.02, z + 0.105 * math.sin(b)), (s * math.sin(a), -math.cos(a), 0)))
        ring.ribbon(smooth_normals(points), 0.042, 0.014)
        parts.append(ring)
    return parts


def rounded_box(part, centre, half, power=0.55, lean=0.0):
    """A soft-cornered bag. It leans back by `lean` per unit of height."""
    x, y, z = centre
    w, d, h = half
    rows = []
    for t, k in ((-1, 0.62), (-0.93, 0.86), (-0.62, 1), (0, 1.03), (0.62, 0.98), (0.93, 0.80), (1, 0.55)):
        rows.append((z + h * t, w * k, d * k, x, y + lean * t))
    return part.loft(rows, 16, power=power)


def satchel_parts(cloth, waist):
    """A round bag behind the left hip, on a strap over the right shoulder. cloth includes the skirt."""
    out = Vector((0.86, 0.51, 0))
    at = cloth.hit((0, 0.02, waist - 0.24), out)[0] + out * 0.13
    parts = []
    for material, low, high, k in (("Bag", -0.24, 0.10, 1.0), ("BagLid", 0.02, 0.16, 1.10)):
        piece = Part(["Hips", "Abdomen"], material)
        rows = []
        for t, w in ((0, 0.55), (0.06, 0.80), (0.3, 1.0), (0.7, 1.0), (0.94, 0.84), (1, 0.55)):
            z = at.z + low + (high - low) * t
            rows.append(
                [
                    at
                    + Vector((-out.y, out.x, 0)) * (0.28 * k * w * u)
                    + out * (0.15 * k * w * v)
                    + Vector((0, 0, z - at.z))
                    for u, v in ((signed_pow(math.cos(a), 0.7), signed_pow(math.sin(a), 0.7)) for a in angles(18))
                ]
            )
        piece.surface(rows)
        parts.append(piece)
    # The strap is a loop in the slanted plane of the shoulder and the bag.
    middle = Vector((0.03, 0.02, 1.60))
    along = (Vector((-0.25, 0, 2.02)) - middle).normalized()
    loop = [
        cloth.hit(middle, along * math.cos(a) + Vector((0, -math.sin(a), 0)))
        for a in (math.tau * i / 40 for i in range(40))
    ]
    strap = Part(TORSO, "Strap", "hem")
    strap.ribbon(smooth_normals(loop, True), 0.095, 0.028, cyclic=True)
    return [*parts, strap]


def bag_parts(style, cloth, depth, waist):
    if style == "backpack":
        # A tall pack on the shoulder blades: body, lid, outer pocket and buckle.
        back = 0.02 + depth
        body = Part(["Torso"], "Bag")
        rounded_box(body, (0, back + 0.155, 1.53), (0.315, 0.185, 0.35))
        lid = Part(["Torso"], "BagLid")
        rounded_box(lid, (0, back + 0.165, 1.765), (0.335, 0.215, 0.145))
        pocket = Part(["Torso"], "Bag")
        rounded_box(pocket, (0, back + 0.315, 1.41), (0.215, 0.10, 0.165))
        buckle = Part(["Torso"], "BagBuckle")
        rounded_box(buckle, (0, back + 0.375, 1.70), (0.062, 0.03, 0.075))
        # One strap, from the right shoulder across the chest to the left hip and round the
        # back. It is a loop in a slanted plane, seen from the middle of the chest.
        middle = Vector((0.045, 0.02, 1.56))
        along = (Vector((-0.25, 0, 2.02)) - middle).normalized()
        points = []
        for i in range(36):
            a = math.tau * i / 36
            points.append(cloth.hit(middle, along * math.cos(a) + Vector((0, -math.sin(a), 0))))
        strap = Part(TORSO, "Strap", "hem")
        strap.ribbon(smooth_normals(points, True), 0.135, 0.030, cyclic=True)
        return [body, lid, pocket, buckle, strap]

    # A pouch on the back of the belt, with a zipped lid.
    back = 0.02 + depth
    body = Part(["Hips", "Abdomen"], "Bag")
    rounded_box(body, (0, back + 0.13, waist - 0.05), (0.30, 0.155, 0.185))
    lid = Part(["Hips", "Abdomen"], "BagLid")
    rounded_box(lid, (0, back + 0.14, waist + 0.085), (0.315, 0.175, 0.075))
    pocket = Part(["Hips", "Abdomen"], "BagLid")
    rounded_box(pocket, (0, back + 0.265, waist - 0.085), (0.17, 0.05, 0.095))
    return [body, lid, pocket]


def jersey_panel(x, z, width):
    """The jersey's cut: a panel at the shoulders, across the chest and down the middle."""
    u = abs(x) / width
    if z > 1.60 and u < 0.62:
        return False
    if z > 1.47:
        return True
    return u < 0.34


def shoe_material(face, x, depth):
    """Trainers in four pieces: sole, toe cap, tongue and upper."""
    c = face.calc_center_median()
    if c.z < 0.045:
        return "Sole"
    if c.z > 0.15 and c.y < 0.0 and abs(c.x - x) < 0.13:
        return "Tongue"
    if c.y < -0.065 - depth * 0.45 and c.z < 0.11:
        return "Toe"
    return None


def glove_mats(xs, hand, tip, wristband, fingers, rolls=3):
    """Material for each band between arm sections: bare arm, wristband, glove, fingers."""
    mats = []
    for a, b in zip(xs, xs[1:]):
        x = (a + b) / 2
        if x > tip:
            mats.append(fingers)
        elif x > hand:
            mats.append("Glove")
        elif wristband and x > hand - 0.05 * rolls:
            # Every other roll is in the band's own colour: of three, the middle one.
            mats.append("Wristband" if int((hand - x) / 0.05) % 2 else "Wrist")
        else:
            mats.append("Skin")
    return mats
