"""Cheeks, ears, inset eyes and wire frames in head-local coordinates."""

import math

from mathutils import Vector

from carved import covers_ears
from shapes import Part, angles, signed_pow, step


# How far the outer corners of the eyes drop, per unit across.
EYE_DROOP = 0.18


# How much taller than wide an open eye is drawn, the white and the iris alike. The game
# camera sees the face about 27 degrees from above, which makes this round.
EYE_ASPECT = 1.12


def eye_layout(recipe):
    """Eye separation, height, white radii, iris scales, all relative to head radius.
    The face atlas shares this layout with the model.
    """
    style = recipe.get("eyes", {}).get("style")
    if style == "dot":
        return 0.39, -0.135, 0.098, 0.115, 1, 1
    default = (0.413, -0.256, 0.196, 0.746)
    grown = (0.442, -0.213, 0.225, 0.654)
    old = (0.415, -0.15, 0.20, 0.732)
    ex, ez, white, iris = {
        "stout": (0.375, -0.07, 0.138, 0.654),
        "slim": grown,
        "adult": grown,
        "broad": grown,
        "wide": grown,
        "elder": old,
        "potbelly": old,
        "woman": (0.408, -0.269, 0.198, 0.774),
    }.get(recipe.get("build"), default)
    if style == "big":
        ex, ez, white, iris = 0.455, -0.384, 0.217, 0.763
    half = math.sqrt(EYE_ASPECT)
    return ex, ez, white / half, white * half, iris, iris


def flowing_beard(point):
    """What a full beard ends in when it is never cut: a broad mass over the whole chest."""
    hang = math.radians(33)
    rows = []
    for z, w, d, y in (
        (-0.44, 0.50, 0.20, -0.66),
        (-0.56, 0.74, 0.30, -0.58),
        (-0.78, 0.86, 0.34, -0.56),
        (-1.06, 0.84, 0.32, -0.62),
        (-1.38, 0.70, 0.27, -0.72),
        (-1.70, 0.48, 0.20, -0.82),
        (-1.96, 0.22, 0.11, -0.88),
        (-2.08, 0.02, 0.02, -0.89),
    ):
        row = []
        for a in angles(36):
            k = 1 + 0.06 * (abs(math.cos(3.5 * a)) ** 0.7 - 0.6) * step(-0.5, -1.0, z)
            dy, dz = y - d * k * math.cos(a) + 0.78, z + 0.56
            turn = hang * step(0.0, -0.3, dz)
            dy, dz = dy * math.cos(turn) - dz * math.sin(turn), dz * math.cos(turn) + dy * math.sin(turn)
            row.append(point(w * k * math.sin(a), dy - 0.78, dz - 0.56))
        rows.append(row)
    beard = Part(["Head"], "Hair")
    beard.surface(rows)
    return beard


def face_parts(recipe, build, centre):
    """Construct on a superellipsoid. Reuse its depth function for close-fitting lenses."""
    R, height = build["head"], build["aspect"]
    fullness, power, depth = build["jowl"], 0.82, 0.92
    square = recipe.get("head") == "square"
    parts = []

    def part(material):
        p = Part(["Head"], material)
        parts.append(p)
        return p

    def point(x, y, z):
        return centre + Vector((x, y, z)) * R

    def radius(z):
        if square and z < 0:
            # Straight down past the cheeks, and round again only at the chin.
            return max(0.001, 1 - abs(z / height) ** 3.6) ** 0.29
        return max(0.001, 1 - abs(z / height) ** (2 / power)) ** (power / 2)

    def cheek(z):
        return 1 - fullness * z / height

    def corner(z):
        """How square the head is from above: 1 is round."""
        return 1 - 0.24 * step(0.30, -0.30, z) if square else 1

    def around(a, z, scale=1.0):
        """On the skin at longitude a (0 is the front), or a little off it."""
        r, k = radius(z), corner(z)
        x, y = r * cheek(z) * signed_pow(math.sin(a), k), -r * depth * signed_pow(math.cos(a), k)
        return point(x * scale, y * scale, z * scale)

    def face_y(x, z):
        if square:
            n = 2 / corner(z)
            r = radius(z)
            return -depth * r * max(0.001, 1 - abs(x / (cheek(z) * r)) ** n) ** (1 / n)
        return -depth * math.sqrt(max(0.001, radius(z) ** 2 - (x / cheek(z)) ** 2))

    head = part("Skin")
    rows = []
    for i in range(1, 16):
        z = height * signed_pow(-math.cos(math.pi * i / 16), power)
        rows.append([around(a, z) for a in angles(32)])
    for f in head.surface(rows):
        c = (f.calc_center_median() - centre) / R
        if c.y < -0.30 and abs(c.x) < 0.88:
            head.face_mat[f] = "Face"

    ex, ez, w, h, iw, ih = eye_layout(recipe)
    style = recipe.get("eyes", {}).get("style", "round")
    for s in (-1, 1):
        if not covers_ears(recipe.get("hair", {}).get("style")) and (recipe.get("hat") or {}).get("style") != "hood":
            # A shallow cup and a soft rolled ear rim.
            ear = part("Skin")
            ear_size = 0.22 if recipe.get("build") == "stout" else 0.27
            ear_y = -0.30 if recipe.get("hair", {}).get("style") in ("twintails", "long") else -0.09
            ear.surface(
                [
                    [
                        point(
                            s * (0.99 + ear_size * (r * math.cos(a) + d * 0.28)),
                            ear_y + d * ear_size,
                            ez - 0.07 + ear_size * r * 1.04 * math.sin(a),
                        )
                        for a in angles(12)
                    ]
                    for r, d in (
                        (0.35, 0.59),
                        (0.88, 0.42),
                        (1.05, 0),
                        (0.96, -0.45),
                        (0.66, -0.58),
                        (0.41, -0.39),
                        (0.14, -0.32),
                    )
                ]
            )
        if recipe.get("earrings"):
            part("Earring").oval(point(s * 1.10, -0.10, ez - 0.42), (0.09 * R, 0.09 * R, 0.10 * R), 10, 6)
        if style in ("closed", "narrow") or recipe.get("lenses"):
            continue

        # A single curved inlay. The iris, dark limbal ring and pupil share their
        # edge loops, so the white cannot clip through on oblique views.
        eye = part("Eyes")
        rows, mats = [], []
        # A lid that hangs over the upper part of the eye, lower towards the nose.
        lid = recipe.get("eyes", {}).get("lid")
        dot = style == "dot"
        lash = style in ("big", "lashes")
        shift = 0 if dot else -0.163 * s * w
        if not dot:
            bands = [
                (1.055, 1.055, -0.038, "Pupil" if lash else "Eyes"),
                (1.035, 1.035, 0.001, "Pupil" if lash else "Eyes"),
                (1, 1, 0.009, "Eyes"),
                (0.91, 0.91, 0.020, "Eyes"),
            ]
        else:
            bands = [(1.04, 1.04, -0.025, "Pupil")]
        for rw, rh, d, mat in bands + [
            (iw, ih, 0.025, "Pupil"),
            (0.91 * iw, 0.91 * ih, 0.030, "Iris"),
            (0.68 * iw, 0.68 * ih, 0.042, "Pupil"),
            (0.33 * iw, 0.33 * ih, 0.048, "Pupil"),
        ]:
            row = []
            for a in angles(20):
                x = s * ex + w * rw * math.cos(a) + (shift if rw <= iw else 0)
                z = ez + h * rh * math.sin(a)
                z += 0.022 * max(0, math.sin(a)) if lash and rw > 1 else 0
                # The head's curve lifts the outer corners as seen from above. Level them.
                z -= EYE_DROOP * (x - s * ex) * s
                if lid:
                    z = min(z, ez + h * (0.42 + 0.30 * (x - s * ex) * s / w) + (0.02 if rw > 1 else 0))
                row.append(point(x, face_y(x, z) - d, z))
            rows.append(row)
            mats.append(mat)
        eye.surface(rows, mats)
        if recipe.get("eyes", {}).get("flicks"):
            # Long lashes at the outer corner.
            for degrees, long in ((14, 0.075), (38, 0.095), (62, 0.075)):
                a = math.radians(degrees)
                path = []
                for t, r in ((-0.3, 0.040), (0.2, 0.036), (0.65, 0.022), (1, 0.005)):
                    x = s * (ex + w * 1.03 * math.cos(a) + long * t * math.cos(a * 0.8))
                    z = ez + h * 1.05 * math.sin(a) + long * (0.75 * t + 0.25 * t * t) * math.sin(a * 0.8 + 0.25)
                    path.append((point(x, face_y(x, z) - 0.030 - 0.045 * t, z), r * R))
                part("Pupil").taper(path, 8)
        glint = part("Eyes")
        x, z = s * ex + shift + w * iw * 0.27, ez + h * ih * 0.48
        r = w * iw * 0.245
        glint.oval(point(x, face_y(x, z) - 0.044, z), (r * R, r * R * 0.6, r * R), 8, 6)

    def lens_y(x, z, out):
        """Where glasses sit: in front of the eyes, and bent round the face about half as much as it."""
        x = min(abs(x), 0.86)
        return min(0.5 * (face_y(ex, ez) + face_y(x, z)), face_y(x, z)) - out

    if recipe.get("glasses"):
        g = part("Glasses")
        lenses = recipe.get("lenses")
        radius_g = 0.325 if lenses else 0.315
        # Dark glasses have squarer rims than round ones.
        corners, high = (1.0, 1.0) if not lenses or recipe.get("round_lenses") else (0.75, 0.87)
        wire = 0.044 if lenses else 0.031
        for s in (-1, 1):
            rim = []
            for a in angles(24):
                u, v = signed_pow(math.cos(a), corners), high * signed_pow(math.sin(a), corners)
                row = []
                for b in angles(6):
                    r = radius_g + wire * math.cos(b)
                    x, z = s * ex + r * u, ez + r * v
                    row.append(point(x, lens_y(x, z, 0.075) + 0.035 * math.sin(b), z))
                rim.append(row)
            g.surface(rim, cyclic=True)
            # The arms hug the temples, back to the ears.
            start = ex + radius_g
            arm = [(start - 0.01, lens_y(start, ez, 0.07), ez + 0.02)]
            for degrees, z in ((62, 0.05), (76, 0.09), (90, 0.10), (100, 0.04)):
                q = radius(ez + z) * 1.035
                a = math.radians(degrees)
                arm.append((max(start, q * cheek(ez + z) * math.sin(a)), -q * depth * math.cos(a), ez + z))
            g.taper([(point(s * x, y, z), 0.036 * R) for x, y, z in arm], 8)
        bridge = (-0.15, -0.1, 0, 0.1, 0.15)
        g.sweep([(*point(x, lens_y(x, ez, 0.075), ez + 0.048 - 1.6 * x * x), 0.03 * R, 0.035 * R) for x in bridge], 8)

    if recipe.get("lenses"):
        # Solid lenses in front of the eyes, set in the frame.
        corners, high = (1.0, 0.31) if recipe.get("round_lenses") else (0.75, 0.27)
        for s in (-1, 1):
            rows = []
            for r, d in ((0.9, 0.02), (1.0, 0.0), (0.97, -0.03), (0.7, -0.05), (0.3, -0.058)):
                row = []
                for a in angles(20):
                    u, v = signed_pow(math.cos(a), corners), signed_pow(math.sin(a), corners)
                    x, z = s * ex + 0.31 * r * u, ez + high * r * v
                    row.append(point(x, lens_y(x, z, 0.07) + d, z))
                rows.append(row)
            part("Lenses").surface(rows)

    if recipe.get("goggles"):
        # Swimming goggles: a thick rubber rim round each lens, on a strap round the head.
        for s in (-1, 1):
            rim, lens = [], []
            for a in angles(20):
                u, v = signed_pow(math.cos(a), 0.7), signed_pow(math.sin(a), 0.7)
                row = []
                for r, d in ((1.0, 0.0), (1.06, 0.07), (0.98, 0.12), (0.84, 0.115), (0.78, 0.06)):
                    x, z = s * ex + 0.36 * r * u, ez + 0.02 + 0.27 * r * v
                    row.append(point(x, max(-0.98, face_y(min(0.8, abs(x)), z)) - d, z))
                rim.append(row)
            part("Goggles").surface(rim, cyclic=True)
            for r, d in ((0.84, 0.05), (0.82, 0.085), (0.55, 0.105), (0.25, 0.11)):
                row = []
                for a in angles(20):
                    u, v = signed_pow(math.cos(a), 0.7), signed_pow(math.sin(a), 0.7)
                    x, z = s * ex + 0.36 * r * u, ez + 0.02 + 0.27 * r * v
                    row.append(point(x, max(-0.98, face_y(min(0.8, abs(x)), z)) - d, z))
                lens.append(row)
            part("Lenses").surface(lens)
        strap = []
        for a in angles(36):
            z = ez + 0.03 + 0.16 * (1 - math.cos(a)) / 2
            q = radius(z)
            # Over the tops of the ears.
            z += 0.17 * abs(math.sin(a)) ** 6
            strap.append(
                [
                    point(q * cheek(z) * k * math.sin(a), -q * depth * k * math.cos(a), z + dz)
                    for k, dz in ((1.0, 0.055), (1.08, 0.05), (1.08, -0.05), (1.0, -0.055))
                ]
            )
        part("Goggles").surface(strap, cyclic=True)

    if recipe.get("beard") == "goatee":
        # A small tuft on the chin.
        rows = []
        for z, w, d in (
            (-0.62, 0.05, 0.03),
            (-0.66, 0.13, 0.07),
            (-0.80, 0.17, 0.10),
            (-0.98, 0.13, 0.10),
            (-1.12, 0.03, 0.03),
        ):
            y = face_y(0, max(z, -0.84 * height)) - 0.02
            rows.append([point(w * math.sin(a), y - d * math.cos(a), z * height) for a in angles(14)])
        part("Hair").surface(rows)
    if recipe.get("moustache"):
        thin = 0.55 if recipe["moustache"] == "thin" else 1
        # Two fat brushes under where the nose would be, drooping to the sides.
        brush = (
            (0.00, 0.02, 0.085, 0.06),
            (0.10, 0.02, 0.115, 0.10),
            (0.24, -0.02, 0.11, 0.10),
            (0.38, -0.09, 0.075, 0.075),
            (0.48, -0.17, 0.012, 0.015),
        )
        if recipe["moustache"] == "large":
            # As wide as the face, with ends that turn up.
            brush = (
                (0.00, 0.00, 0.13, 0.10),
                (0.14, -0.01, 0.19, 0.17),
                (0.34, -0.06, 0.20, 0.18),
                (0.54, -0.10, 0.15, 0.14),
                (0.70, -0.06, 0.08, 0.09),
                (0.80, 0.03, 0.012, 0.015),
            )
        for s in (-1, 1):
            z0 = ez - 0.30
            path = []
            for x, dz, w, d in brush:
                path.append((*point(s * x, face_y(x, z0 + dz) - 0.045, z0 + dz), w * thin * R, d * R))
            part("Hair").sweep(path, 10)

    if recipe.get("beard") == "long":
        # It grows from the chin and hangs down over the chest, also when the face looks up.
        hang = math.radians(36)
        rows = []
        for z, w, d, y in (
            (-0.50, 0.10, 0.06, -0.80),
            (-0.56, 0.34, 0.14, -0.78),
            (-0.72, 0.42, 0.20, -0.72),
            (-0.98, 0.37, 0.19, -0.78),
            (-1.26, 0.26, 0.15, -0.88),
            (-1.50, 0.13, 0.09, -0.95),
            (-1.64, 0.02, 0.02, -0.96),
        ):
            row = []
            for a in angles(20):
                k = 1 + 0.07 * math.cos(5 * a)
                dy, dz = y - d * k * math.cos(a) + 0.78, z + 0.56
                turn = hang * step(0.0, -0.3, dz)
                dy, dz = dy * math.cos(turn) - dz * math.sin(turn), dz * math.cos(turn) + dy * math.sin(turn)
                row.append(point(w * k * math.sin(a), dy - 0.78, dz - 0.56))
            rows.append(row)
        part("Hair").surface(rows)
    elif recipe.get("beard") == "circle":
        # A moustache that runs down round the mouth into a full chin, in one ring.
        rows = []
        for a in angles(36):
            u, v = signed_pow(math.sin(a), 0.85), signed_pow(math.cos(a), 0.85)
            low = max(0.0, -math.cos(a))
            # The moustache dips in the middle, and a tuft grows up under the lip.
            dip = math.exp(-((u / 0.25) ** 2))
            outer = (0.40 * u * (1 - 0.12 * low), -0.48 + (0.30 * v if v < 0 else 0.29 * v - 0.05 * dip))
            inner = (0.25 * u, -0.41 + (0.15 * v + 0.07 * dip if v < 0 else 0.11 * v - 0.025 * dip))
            row = []
            for t, out in ((0, -0.13), (0, 0.035), (0.14, 0.07), (0.5, 0.09), (0.86, 0.07), (1, 0.035), (1, -0.13)):
                x, z = (o + (n - o) * t for o, n in zip(outer, inner))
                z *= height / 0.8
                y = face_y(x, max(z, -0.84 * height)) - out * (0.75 + 0.35 * low)
                row.append(point(x, y, z))
            rows.append(row)
        part("Hair").surface(rows, cyclic=True)
    elif recipe.get("beard") == "thin":
        # A narrow strip along the jaw from ear to ear, a little broader on the chin.
        # (longitude in degrees, upper and lower edge)
        path = (
            (0, -0.68, -1.02),
            (8, -0.74, -1.02),
            (22, -0.77, -1.01),
            (38, -0.71, -0.99),
            (51, -0.60, -0.92),
            (63, -0.45, -0.79),
            (74, -0.28, -0.61),
            (82, -0.12, -0.41),
            (87, 0.02, -0.24),
        )
        rows = []
        for d, high, low in [(-d, high, low) for d, high, low in path[:0:-1]] + list(path):
            middle, half = (high + low) / 2, (high - low) / 2
            rows.append(
                [
                    around(math.radians(d), middle + half * t, k)
                    for t, k in (
                        (0.9, 0.97),
                        (1.0, 1.005),
                        (0.7, 1.05),
                        (0, 1.075),
                        (-0.7, 1.05),
                        (-1.0, 1.005),
                        (-0.9, 0.97),
                    )
                ]
            )
        part("Hair").surface(rows)
    elif recipe.get("beard") and recipe["beard"] != "goatee":
        if recipe["beard"] == "flowing":
            parts.append(flowing_beard(point))
        beard = part("Hair")
        # Along the jaw it leaves the mouth clear.
        front, rise, corner = (-0.84, 0.98, 2.2) if recipe["beard"] == "jaw" else (-0.54, 0.64, 4)
        # Follow the cheeks down to the chin. Keep the eyes clear, even under a brim.
        rows = []
        for t, r in (
            (0, 0.88),
            (0, 1.03),
            (0.08, 1.075),
            (0.45, 1.13),
            (0.8, 1.11),
            (0.97, 1.04),
            (1, 0.64),
            (1, 0.14),
        ):
            row = []
            for a in angles(28):
                z0 = front + rise * abs(math.sin(a)) ** corner
                z = z0 * (1 - t) - height * 1.06 * t
                q = r * radius(max(-height * 0.91, z))
                row.append(point(q * math.sin(a), -q * depth * math.cos(a), z))
            rows.append(row)
        beard.surface(rows)

    return parts
