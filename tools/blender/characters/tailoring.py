"""Jackets, aprons, neckwear and other pieces sewn over a shirt or dress.

Everything here is laid on a garment that is already built (shapes.Surface), so it fits
any build. Positions are across the body and up from the ground, before re-proportioning.
"""

import math

from mathutils import Vector

from emblems import magma_mark
from gear import TORSO
from shapes import Part, angles, signed_pow, smooth_normals, step

# An apron strap, from the bib up to where it goes under the collar.
STRAP = ((0.185, 1.62), (0.18, 1.70), (0.17, 1.78), (0.15, 1.85), (0.125, 1.89))
FRONT, BACK = Vector((0, -1, 0)), Vector((0, 1, 0))


def panel(cloth, material, outline, thickness=0.022, n=9, side=FRONT, centre=0.0):
    """Cloth lying on cloth. outline lists (height, half width) from the top down."""
    piece = Part(TORSO, material, "hem")
    rows = []
    for z, half in outline:
        outer, inner = [], []
        for i in range(n):
            x = centre + half * (2 * i / (n - 1) - 1)
            p, normal = cloth.hit((x, 0.02, z), side)
            outer.append(p + (side + normal).normalized() * thickness)
            inner.append(p - side * 0.02)
        rows.append(outer + inner[::-1])
    piece.surface(rows, folded=True)
    return piece


def jacket_parts(width, depth, jacket, hem):
    """An open jacket, or a suit that is buttoned at the waist and opens into lapels."""
    suit = jacket.get("style") == "suit"
    coat = Part(TORSO, "Coat", "hem")
    chest = 1.44
    # (height, width, depth, half of the front opening)
    profile = [
        (hem, 1.12, 1.17, 0.06 if suit else 0.17),
        (hem + 0.01, 1.17, 1.24, 0.04 if suit else 0.16),
        (hem + 0.10, 1.17, 1.25, 0.03 if suit else 0.15),
        # A broad hem, set off by a groove.
        (hem + 0.112, 1.135, 1.215, 0.03 if suit else 0.15),
        (hem + 0.13, 1.165, 1.25, 0.03 if suit else 0.148),
        (hem + 0.5 * (chest - hem), 1.13, 1.24, 0.012 if suit else 0.14),
        (chest, 1.12, 1.24, 0.012 if suit else 0.14),
        (1.62, 1.12, 1.23, 0.085 if suit else 0.15),
        (1.665, 1.12, 1.227, 0.10 if suit else 0.155),
        (1.675, 1.12, 1.227, 0.10 if suit else 0.155),
        (1.78, 1.12, 1.22, 0.15 if suit else 0.17),
        (1.93, 0.96, 1.10, 0.21),
        (1.99, 0.65, 0.92, 0.20),
    ]
    rows = []
    for z, w, d, gap in profile:
        rx, ry = w * width, d * depth
        start = math.asin(min(0.9, gap / rx))
        samples = [start, start + 0.07] + [start + (math.tau - 2 * start) * i / 28 for i in range(1, 28)]
        samples += [math.tau - start - 0.07, math.tau - start]
        row = []
        for offset, path in ((0, samples), (0.045, reversed(samples))):
            for a in path:
                # A pleat down the middle of the back, and soft folds towards the hem.
                loose = step(1.62, hem + 0.2, z)
                k = 1 - 0.035 * math.exp(-(((a - math.pi) / 0.14) ** 2)) * step(1.70, 1.60, z)
                k += 0.014 * loose * math.cos(6 * a)
                row.append(((rx - offset) * k * math.sin(a), 0.02 - (ry - offset) * k * math.cos(a), z))
        rows.append(row)
    for face in coat.surface(rows, folded=True):
        if jacket.get("yoke") and face.calc_center_median().z > 1.67:
            coat.face_mat[face] = "Yoke"
        elif jacket.get("hem_colour") and face.calc_center_median().z < hem + 0.106:
            coat.face_mat[face] = "HemBand"
    return [coat]


def lapel_parts(cloth, suit, material="Coat"):
    """Folded collar and lapels along the opening of a jacket."""
    parts = []
    low = 1.44 if suit else 1.56
    for s in (-1, 1):
        fold = Part(TORSO, material, "hem")
        rows = []
        # Inner edge along the opening, outer edge a notch further out.
        for z, a, b in (
            (1.93, 0.215, 0.30),
            (1.86, 0.19, 0.345),
            (1.79, 0.165, 0.315),
            (1.77, 0.16, 0.335),
            (1.64, 0.105 if suit else 0.165, 0.265),
            (low + 0.05, 0.035 if suit else 0.16, 0.10 if suit else 0.19),
            (low, 0.02 if suit else 0.155, 0.03 if suit else 0.165),
        ):
            outer, inner = [], []
            for i in range(4):
                x = s * (a + (b - a) * i / 3)
                p, _ = cloth.hit((x, 0.02, z), FRONT)
                # Flat at the neck, where a shirt collar lies over it.
                outer.append(p + FRONT * (0.004 + 0.026 * step(1.90, 1.80, z)))
                inner.append(p - FRONT * 0.02)
            rows.append(outer + inner[::-1])
        fold.surface(rows, folded=True)
        parts.append(fold)
    return parts


def neckwear_parts(cloth, style):
    """A tie, a cravat or a ribbon, hung from the front of the collar."""
    top = 1.80
    if style == "skinny":
        # Narrow all the way down, over the buttons of the shirt.
        knot = panel(cloth, "Tie", [(top + 0.03, 0.040), (top + 0.01, 0.044), (top - 0.05, 0.030)], 0.045, 4)
        outline = [
            (top - 0.04, 0.024),
            (top - 0.2, 0.032),
            (top - 0.50, 0.040),
            (top - 0.55, 0.036),
            (top - 0.60, 0.006),
        ]
        return [knot, panel(cloth, "Tie", outline, 0.030, 4)]
    if style == "tucked":
        # Only the top shows: the rest is inside a sweater.
        knot = panel(cloth, "Tie", [(top + 0.04, 0.050), (top + 0.02, 0.056), (top - 0.06, 0.038)], 0.05, 4)
        return [
            knot,
            panel(
                cloth,
                "Tie",
                [(top - 0.05, 0.033), (top - 0.15, 0.046), (top - 0.27, 0.040), (top - 0.34, 0.012)],
                0.032,
                4,
            ),
        ]
    if style == "tie":
        knot = panel(cloth, "Tie", [(top + 0.04, 0.055), (top + 0.02, 0.062), (top - 0.06, 0.042)], 0.05, 4)
        outline = [
            (top - 0.05, 0.036),
            (top - 0.17, 0.056),
            (top - 0.33, 0.074),
            (top - 0.40, 0.066),
            (top - 0.47, 0.01),
        ]
        return [knot, panel(cloth, "Tie", outline, 0.034, 4)]
    parts = []
    at = cloth.front(0, top - 0.02)[0]

    def oval(x, z, rx, ry, rz, out=0.03):
        p = Part(["Torso", "Neck"], "Tie")
        p.oval((at.x + x, at.y - out, z), (rx, ry, rz), 12, 8)
        parts.append(p)

    if style == "cravat":
        # Soft folds that puff out of the collar.
        oval(0, top - 0.02, 0.085, 0.065, 0.055)
        for x, z, turn, w in ((-0.075, -0.13, -0.14, 0.085), (0.075, -0.13, 0.14, 0.085), (0.0, -0.17, 0.0, 0.10)):
            fold = Part(["Torso", "Neck"], "Tie")
            tip = at + Vector((x + turn * 0.5, -0.035, z - 0.10))
            root = at + Vector((x * 0.2, -0.04, 0.0))
            path = [(root.lerp(tip, t), w * k) for t, k in ((0, 0.45), (0.3, 0.9), (0.65, 1.1), (0.92, 0.95), (1, 0.4))]
            fold.taper(path, 12, flat=0.45, facing=FRONT)
            parts.append(fold)
        return parts
    for s in (-1, 1):
        # A ribbon: two loops, two tails and the knot between them.
        loop = Part(["Torso", "Neck"], "Tie")
        loop.taper(
            [
                (at + Vector((s * u, -0.045, dz)), w)
                for u, dz, w in (
                    (0, 0, 0.03),
                    (0.05, 0.01, 0.065),
                    (0.13, 0.03, 0.095),
                    (0.19, 0.035, 0.08),
                    (0.21, 0.035, 0.03),
                )
            ],
            10,
            flat=0.45,
            facing=FRONT,
        )
        parts.append(loop)
        parts.append(
            panel(
                cloth,
                "Tie",
                [(top - 0.03, 0.02), (top - 0.12, 0.036), (top - 0.25, 0.045), (top - 0.26, 0.03)],
                0.035,
                3,
                centre=s * 0.055,
            )
        )
    oval(0, at.z, 0.045, 0.05, 0.05, 0.05)
    return parts


def apron_parts(cloth, style, waist, hem, width):
    """The white front of a dress or skirt: "full" has a bib and straps, "half" hangs from the waist."""
    skirt = [(waist - 0.02, width * 0.50), (waist - 0.2, width * 0.66), (waist - 0.42, width * 0.76)]
    low = hem + 0.09
    skirt += [(z, width * 0.80) for z in (waist - 0.56, low + 0.03) if z > low] + [(low, width * 0.70)]
    parts = [panel(cloth, "Trim", skirt, 0.034, 11)]
    if style == "full":
        parts.append(panel(cloth, "Trim", [(1.70, 0.17), (1.68, 0.20), (1.50, 0.215), (waist - 0.03, 0.235)], 0.026, 9))
        for s in (-1, 1):
            for side in (FRONT, BACK):
                # At the back the straps run down to the bow.
                path = STRAP if side is FRONT else ((0.10, waist + 0.04), (0.14, 1.45), *STRAP)
                points = [cloth.hit((s * x, 0.02, z), side) for x, z in path]
                strap = Part(TORSO, "Trim", "hem")
                strap.ribbon(smooth_normals(points), 0.085, 0.026)
                parts.append(strap)
    return parts + back_bow(cloth, "Trim", waist)


def bib_parts(cloth, waist):
    """The bib of a long apron, and straps over the shoulders that cross to the bow at the back."""
    parts = [panel(cloth, "Trim", [(1.66, 0.20), (1.64, 0.235), (1.40, 0.26), (waist + 0.02, 0.30)], 0.030, 9)]
    for s in (-1, 1):
        for side in (FRONT, BACK):
            path = ((0.20, 1.62), (0.215, 1.74), (0.215, 1.84), (0.20, 1.90))
            if side is BACK:
                path = ((-0.12, waist + 0.06), (0.0, 1.40), (0.10, 1.58), (0.18, 1.74), (0.20, 1.86), (0.20, 1.90))
            points = [cloth.hit((s * x, 0.02, z), side) for x, z in path]
            strap = Part(TORSO, "Trim", "hem")
            strap.ribbon(smooth_normals(points), 0.09, 0.026)
            parts.append(strap)
    return parts


def number_parts(cloth):
    """A runner's number, a 7, pinned to the front and to the back."""
    parts = []
    for side, s in ((FRONT, 1), (BACK, -1)):
        parts.append(
            panel(cloth, "Number", [(1.60, 0.15), (1.585, 0.165), (1.275, 0.165), (1.26, 0.15)], 0.020, 7, side)
        )
        digit = Part(TORSO, "Digit", "hem")
        path = ((-0.07, 1.52), (0.0, 1.52), (0.07, 1.52), (0.035, 1.43), (0.0, 1.33))
        points = [cloth.hit((s * x, 0.02, z), side) for x, z in path]
        digit.ribbon([(p + side * 0.022, n) for p, n in points], 0.05, 0.008)
        parts.append(digit)
    return parts


def back_bow(cloth, material, waist):
    """An apron or a sash, tied in a bow at the back."""
    parts = []
    at = cloth.hit((0, 0.02, waist + 0.02), BACK)[0]
    for s in (-1, 1):
        for end, w in (((0.30, 0.05, 0.07), 0.115), ((0.17, 0.05, -0.30), 0.06)):
            leaf = Part(["Hips", "Abdomen"], material)
            tip = at + Vector((s * end[0], end[1], end[2]))
            leaf.taper(
                [
                    (at.lerp(tip, t) + Vector((0, 0.035, 0)), w * k)
                    for t, k in ((0, 0.3), (0.25, 0.75), (0.6, 1), (0.92, 0.85), (1.0, 0.3))
                ],
                10,
                flat=0.4,
                facing=BACK,
            )
            parts.append(leaf)
    return parts


def vneck_parts(cloth):
    """A sweater's V neck: the shirt that shows inside it, edged with a ribbed band."""
    deep, high, wide = 1.44, 1.88, 0.18
    inside = [(z, wide * (z - deep) / (high - deep)) for z in (high, 1.84, 1.78, 1.70, 1.62, 1.54, 1.48)]
    parts = [panel(cloth, "Inside", inside, 0.012, 7)]
    points = [cloth.hit((x, 0.02, z), FRONT) for z, x in inside] + [cloth.hit((0, 0.02, deep), FRONT)]
    points += [cloth.hit((-x, 0.02, z), FRONT) for z, x in inside[::-1]]
    edge = Part(TORSO, "Rib", "hem")
    edge.ribbon(smooth_normals(points), 0.06, 0.028)
    return parts + [edge]


def crossed_collar(cloth, waist):
    """The overlapping edges of a training robe."""
    parts = []
    # The edges meet on the chest, and the upper one carries on to the belt.
    low = waist + 0.10
    neck = ((0.215, 1.92), (0.13, 1.72), (0.02, 1.54))
    for s, lift, path in ((1, 0.020, neck), (-1, 0.034, (*neck, (-0.10, (1.54 + low) / 2), (-0.17, low)))):
        edge = Part(TORSO, "Collar", "hem")
        line = [path[-1]]
        for (x0, z0), (x1, z1) in zip(path, path[1:]):
            line[-1:-1] = [(x0 + (x1 - x0) * t, z0 + (z1 - z0) * t) for t in (0, 0.25, 0.5, 0.75)]
        points = [cloth.hit((s * x, 0.02, z), FRONT) for x, z in line]
        edge.ribbon(smooth_normals(points), 0.085, lift)
        parts.append(edge)
    return parts


def knot_parts(belt, material, waist):
    """The knot of a cloth belt, with its two ends hanging down in front."""
    at = belt.hit((0, 0.02, waist), FRONT)[0]
    knot = Part(["Hips", "Abdomen"], material)
    knot.oval(at + FRONT * 0.02, (0.075, 0.055, 0.075), 12, 8)
    for s, long in ((-1, 0.30), (1, 0.25)):
        tip = Vector((s * 0.20, -0.06, -long))
        path = [
            (at + FRONT * 0.03 + tip * t, w) for t, w in ((0, 0.03), (0.2, 0.05), (0.6, 0.06), (0.95, 0.062), (1, 0.03))
        ]
        knot.taper(path, 10, flat=0.36, facing=FRONT)
    return [knot]


def hip_knot(cloth, waist):
    """What holds a wrap skirt: a knot with two ends at the left hip."""
    side = Vector((0.86, -0.5, 0))
    at = cloth.hit((0, 0.02, waist - 0.05), side)[0]
    knot = Part(["Hips", "Abdomen"], "Pants")
    knot.oval(at + side * 0.03, (0.085, 0.085, 0.075), 12, 8)
    for turn, long in ((-0.16, 0.34), (0.14, 0.26)):
        tip = Vector((turn * 0.5, turn * 0.86, -long)) + side * 0.15
        widths = ((0, 0.04), (0.25, 0.07), (0.65, 0.085), (0.94, 0.07), (1, 0.02))
        knot.taper([(at + side * 0.04 + tip * t, w) for t, w in widths], 10, flat=0.36, facing=side)
    return knot


def buckle_part(belt, waist):
    """A square plate on the front of a belt."""
    at = belt.hit((0, 0.02, waist), FRONT)[0]
    plate = Part(["Hips", "Abdomen"], "Buckle")
    rows = []
    for k, out in ((0.9, -0.02), (1, 0.0), (1, 0.022), (0.86, 0.034)):
        row = []
        for a in angles(16):
            u, v = signed_pow(math.cos(a), 0.45), signed_pow(math.sin(a), 0.45)
            row.append(at + Vector((0.085 * k * u, -out, 0.072 * k * v)))
        rows.append(row)
    plate.surface(rows)
    return plate


def chest_mark(cloth, waist, jacket=False):
    """Team Magma's mark on the front of a shirt, above the belt."""
    mark = Part(TORSO, "Mark", "hem")
    size, top = (0.46, 1.70) if waist < 1.1 else (0.37, 1.74)
    if jacket:
        # Small enough to show between the edges of an open coat.
        size, top = 0.25, 1.66
    magma_mark(mark, lambda x, y, lift: cloth.hit((x * size, 0.02, top - y * size), FRONT)[0] + FRONT * (0.018 * lift))
    return mark


def cowl_part():
    """The loose foot of a hood, in folds round the neck and over the shoulders."""
    cowl = Part(["Torso", "Neck"], "Hat")
    cowl.loft(
        [
            (1.90, 0.20, 0.20),
            (2.06, 0.25, 0.25),
            (2.09, 0.34, 0.31),
            (2.03, 0.42, 0.36),
            (1.95, 0.46, 0.38),
            (1.88, 0.47, 0.385),
            (1.83, 0.44, 0.36),
            (1.86, 0.30, 0.27),
        ],
        24,
    )
    return cowl


def kerchief_parts():
    """A cloth rolled round the neck and knotted in front, with two short ends."""
    parts = []
    roll = Part(["Torso", "Neck"], "Tie")
    rows = []
    for a in angles(24):
        drop = 0.10 * max(0, math.cos(a)) ** 2
        r = 0.075
        ring = []
        for b in angles(8):
            q = 0.285 + r * math.cos(b)
            ring.append((q * math.sin(a), 0.02 - q * 0.98 * math.cos(a), 1.985 - drop + r * 0.8 * math.sin(b)))
        rows.append(ring)
    roll.surface(rows, cyclic=True)
    parts.append(roll)
    at = Vector((0, -0.335, 1.86))
    knot = Part(["Torso", "Neck"], "Tie")
    knot.oval(at, (0.07, 0.06, 0.065), 12, 8)
    for s in (-1, 1):
        tip = Vector((s * 0.15, -0.035, -0.24))
        path = [(at + tip * t, w) for t, w in ((0, 0.03), (0.25, 0.075), (0.6, 0.085), (0.9, 0.045), (1, 0.01))]
        knot.taper(path, 10, flat=0.35, facing=FRONT)
    parts.append(knot)
    return parts


def necklace_parts(cloth):
    """A heavy twisted chain that comes out of the collar and hangs over the shirt, with a medallion."""
    count, low = 64, 1.60
    points = []
    for i in range(count + 1):
        a = math.radians(-92 + 184 * i / count)
        points.append(cloth.hit((0.235 * math.sin(a), 0.02, low + 0.31 * (1 - math.cos(a))), FRONT))
    points = smooth_normals(points)
    # Both ends dive in under the collar.
    ends = [[(p + Vector((0, 0.06 * k, -0.015 * k)), n) for k in (1, 2)] for p, n in (points[0], points[-1])]
    points = ends[0][::-1] + points + ends[1]
    chain = Part(TORSO, "Necklace", "hem")
    rows = []
    for i, (p, n) in enumerate(points):
        along = points[min(len(points) - 1, i + 1)][0] - points[max(0, i - 1)][0]
        across = along.cross(n).normalized()
        row = []
        for j in range(8):
            # Two strands, wound round each other.
            b = math.tau * j / 8
            r = 0.034 + 0.013 * math.cos(2 * (b - math.tau * i / 16))
            row.append(p + n * (0.016 + r * math.cos(b)) + across * (r * math.sin(b)))
        rows.append(row)
    chain.surface(rows)
    # A disc with a raised rim.
    at, n = cloth.hit((0, 0.02, low - 0.10), FRONT)
    up = (Vector((0, 0, 1)) - n * n.z).normalized()
    across = up.cross(n)
    medal = Part(TORSO, "Necklace", "hem")
    medal.surface(
        [
            [at + n * out + across * (r * math.sin(a)) + up * (r * math.cos(a)) for a in angles(20)]
            for r, out in ((0.09, 0.0), (0.108, 0.02), (0.102, 0.048), (0.082, 0.048), (0.070, 0.030), (0.03, 0.036))
        ]
    )
    return [chain, medal]


def vest_pockets(cloth, material="Pocket", rows=2):
    """Two flapped pockets on either side of an open vest, or only the upper ones on a shirt."""
    parts = []
    for s in (-1, 1):
        for z, tall in ((1.60, 0.16), (1.24, 0.19))[:rows]:
            pocket = [(z, 0.085), (z - 0.02, 0.092), (z - tall + 0.03, 0.092), (z - tall, 0.075)]
            parts.append(panel(cloth, material, pocket, 0.024, 5, centre=s * (0.30 if rows > 1 else 0.21)))
    return parts


def sailor_collar(cloth, tie):
    """A sailor's wide collar: from a V in front, over the shoulders, to a square on the back.
    Two stripes follow its edge, and a scarf comes out from under it and is knotted below the V.
    """
    middle = Vector((0, 0.02, 1.72))
    # The neckline and the outer edge, from the V round one shoulder to the middle of the back.
    # The last number is how far the edge stands up there, to lie over the sleeve.
    pairs = (
        ((0.015, -0.40, 1.49), (0.05, -0.40, 1.44), 0),
        ((0.060, -0.38, 1.59), (0.23, -0.38, 1.515), 0),
        ((0.115, -0.35, 1.71), (0.42, -0.34, 1.61), 0),
        ((0.205, -0.28, 1.86), (0.54, -0.25, 1.74), 0.02),
        ((0.285, -0.17, 1.97), (0.575, -0.12, 1.87), 0.13),
        ((0.300, -0.02, 2.00), (0.575, 0.04, 1.90), 0.16),
        ((0.275, 0.15, 2.00), (0.570, 0.19, 1.86), 0.13),
        ((0.215, 0.24, 2.00), (0.520, 0.32, 1.74), 0.02),
        ((0.175, 0.28, 2.00), (0.455, 0.37, 1.58), 0),
        ((0.135, 0.30, 2.00), (0.420, 0.39, 1.435), 0),
        ((0.090, 0.31, 2.00), (0.260, 0.40, 1.42), 0),
        ((0.000, 0.32, 2.00), (0.000, 0.40, 1.42), 0),
    )
    line = [(Vector(a), Vector(b), rise) for a, b, rise in pairs]

    def flip(v):
        return Vector((-v.x, v.y, v.z))

    line = [(flip(a), flip(b), rise) for a, b, rise in line] + line[-2::-1]

    def lay(t):
        """The collar's course at t: 0 is the neckline and 1 the outer edge."""
        course = smooth_normals([cloth.hit(middle, a.lerp(b, t) - middle) for a, b, _ in line])
        return [(p + Vector((0, 0, rise * step(0.2, 0.9, t))), n) for (p, n), (_, _, rise) in zip(course, line)]

    collar = Part(TORSO, "Collar", "hem")
    courses = [(lay(t), 0.036 + 0.028 * t) for t in (0, 0.25, 0.5, 0.75, 0.94, 1.0)]
    rows = []
    for i in range(len(line)):
        top = [course[i][0] + course[i][1] * lift for course, lift in courses]
        under = [course[i][0] - course[i][1] * 0.02 for course, _ in courses]
        rows.append(top + under[::-1])
    collar.surface(rows, folded=True)
    parts = [collar]
    for t in (0.62, 0.85):
        stripe = Part(TORSO, "Piping", "hem")
        # It lies on the collar, which is a little thicker towards its edge.
        points = [(p + n * (0.036 + 0.028 * t), n) for p, n in lay(t)]
        stripe.ribbon(points, 0.036, 0.012)
        parts.append(stripe)
    if tie:
        for s in (-1, 1):
            band = Part(TORSO, "Tie", "hem")
            path = ((0.34, 1.68), (0.255, 1.58), (0.14, 1.475), (0.0, 1.405))
            band.ribbon(smooth_normals([cloth.hit((s * x, 0.02, z), FRONT) for x, z in path]), 0.105, 0.034)
            parts.append(band)
        at = cloth.hit((0, 0.02, 1.415), FRONT)[0]
        knot = Part(TORSO, "Tie", "hem")
        knot.oval(at + FRONT * 0.045, (0.068, 0.055, 0.066), 12, 8)
        for s, long in ((-1, 0.24), (1, 0.30)):
            tip = Vector((s * 0.15, -0.05, -long))
            leaf = [(at + FRONT * 0.035 + tip * t, w) for t, w in ((0, 0.03), (0.3, 0.075), (0.8, 0.105), (1, 0.05))]
            knot.taper(leaf, 10, flat=0.34, facing=FRONT)
        parts.append(knot)
    return parts


def long_apron(width, depth, waist, hem, forward=0.0):
    """A cook's apron over trousers, tied round the waist and open behind."""
    apron = Part(TORSO, "Trim", "hem" if forward else "apron")
    rows = []
    # Over a big belly it is tied higher and lies closer.
    rise = 0.13 if forward else 0
    for z, wide, reach in (
        (waist + 0.09 + rise, 1.05 if forward else 1.09, 100),
        (waist + 0.08 + rise, 1.08 if forward else 1.12, 104),
        (waist - 0.02, 1.13, 104),
        (waist - 0.05, 1.12, 96),
        (0.72, 1.17, 84),
        (hem + 0.03, 1.22, 78),
        (hem, 1.21, 74),
    ):
        row = []
        if forward:
            reach *= 0.84
        turns = [math.radians(reach * (i / 10 - 1)) for i in range(21)]
        for thickness, path in ((0, turns), (0.03, reversed(turns))):
            for a in path:
                # A big belly needs no more flare below it.
                flare = min(wide, 1.13) if forward else wide
                rx, ry = width * flare - thickness, depth * flare * (1.03 if forward else 1.07) - thickness
                row.append((rx * math.sin(a), 0.02 - forward - ry * math.cos(a), z))
        rows.append(row)
    apron.surface(rows, folded=True)
    return [apron]


def microphone_parts():
    """A microphone in the right hand, held up to the mouth."""
    foot, head = Vector((-0.12, -0.70, 1.60)), Vector((-0.05, -0.80, 2.03))
    handle = Part(["Torso"], "Mic")
    handle.taper([(foot.lerp(head, t), r) for t, r in ((0, 0.035), (0.06, 0.05), (0.7, 0.062), (0.9, 0.08))], 12)
    ball = Part(["Torso"], "MicHead")
    ball.oval(head, (0.105, 0.105, 0.115), 14, 8)
    return [handle, ball]


def camera_parts():
    """A television camera on the left shoulder, in front of the eye that looks through it."""
    parts = []
    x, z = 0.24, 2.24

    def tube(material, sections, power=1.0, n=20):
        """Cross sections from the back to the front: (y, half width, half height[, up])."""
        piece = Part(["Torso"], material)
        rows = []
        for y, w, h, *up in sections:
            row = []
            for a in angles(n):
                u, v = signed_pow(math.cos(a), power), signed_pow(math.sin(a), power)
                row.append((x + w * u, y, z + (up[0] if up else 0) + h * v))
            rows.append(row)
        piece.surface(rows)
        parts.append(piece)

    body = ((-0.56, 0.13, 0.15), (-0.58, 0.17, 0.19), (-0.80, 0.18, 0.20), (-1.02, 0.17, 0.19), (-1.04, 0.13, 0.15))
    tube("Camera", body, 0.4)
    tube(
        "Camera",
        ((-1.00, 0.12, 0.12), (-1.16, 0.12, 0.12), (-1.17, 0.155, 0.155), (-1.28, 0.165, 0.165), (-1.28, 0.12, 0.12)),
    )
    tube("Lens", ((-1.24, 0.12, 0.12), (-1.285, 0.118, 0.118), (-1.30, 0.07, 0.07)))
    # The grip on top.
    tube(
        "Grip",
        ((-0.64, 0.10, 0.03, 0.23), (-0.66, 0.12, 0.05, 0.23), (-0.96, 0.12, 0.05, 0.23), (-0.98, 0.10, 0.03, 0.23)),
        0.6,
        12,
    )
    return parts


def button_parts(cloth, spots):
    parts = []
    for x, z in spots:
        p, _ = cloth.hit((x, 0.02, z), FRONT)
        button = Part(TORSO, "Buttons", "hem")
        button.oval(p + FRONT * 0.012, (0.034, 0.024, 0.034), 10, 6)
        parts.append(button)
    return parts


def striped(profile, mats, count, waist):
    """Split the chest of a shirt's profile into bands: `count` stripes, evenly spaced."""
    top, bottom = 1.70, waist + 0.10
    size = (top - bottom) / (2 * count + 1)
    cuts = [top - size * (i + 1) for i in range(2 * count)]
    out, bands = [], []
    for i, row in enumerate(profile):
        out.append(row)
        if i == len(profile) - 1:
            break
        z0, z1 = row[0], profile[i + 1][0]
        inside = [z for z in cuts if z1 + 0.004 < z < z0 - 0.004] if i >= 2 else []
        for z in inside:
            t = (z - z0) / (z1 - z0)
            mixed = tuple(a + (b - a) * t for a, b in zip(row, profile[i + 1]))
            # Two rows close together keep the edge crisp through the subdivision.
            out += [(z + 0.004, *mixed[1:]), (z - 0.004, *mixed[1:])]
        bands += [mats[i]] * (1 + 2 * len(inside))
    for i in range(len(bands)):
        z = (out[i][0] + out[i + 1][0]) / 2
        for j in range(count):
            if i >= 2 and cuts[2 * j + 1] < z < cuts[2 * j]:
                bands[i] = "Stripe"
    return out, bands


def console_parts(depth):
    """A handheld console in front of the chest, screen towards the face."""
    parts = []
    middle, tilt = Vector((0, 0.02 - depth - 0.33, 1.54)), 0.85
    across = Vector((1, 0, 0))
    # The screen looks up and back at the player who holds it.
    out = Vector((0, math.cos(tilt), math.sin(tilt)))
    up = Vector((0, -math.sin(tilt), math.cos(tilt)))

    def slab(material, centre, half, low, high, n=16):
        p = Part(["Torso"], material)
        rows = []
        for k, h in ((0.86, low), (1, low + 0.012), (1, high - 0.012), (0.88, high)):
            row = []
            for a in angles(n):
                u = math.copysign(abs(math.cos(a)) ** 0.5, math.cos(a)) * half[0] * k
                v = math.copysign(abs(math.sin(a)) ** 0.5, math.sin(a)) * half[1] * k
                row.append(middle + across * (centre[0] + u) + up * (centre[1] + v) + out * h)
            rows.append(row)
        p.surface(rows)
        parts.append(p)

    slab("Console", (0, 0), (0.36, 0.215), -0.05, 0.05)
    slab("Screen", (0, 0.012), (0.185, 0.145), 0.03, 0.063)
    for x, y in ((-0.27, 0.02), (0.245, -0.03), (0.30, 0.04)):
        slab("Screen", (x, y), (0.034, 0.034), 0.03, 0.068, 10)
    return parts
