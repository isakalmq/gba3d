"""Cheeks, ears, inset eyes and wire frames in head-local coordinates."""

import math

from mathutils import Vector

from shapes import Part, angles, signed_pow


def eye_layout(recipe):
    """Eye separation, height, white radii, iris scales, all relative to head radius.
    The face atlas shares this layout with the model.
    """
    default = (0.413, -0.256, 0.195, 0.197, 0.67, 0.83)
    ex, ez, w, h, iw, ih = {
        "stout": (0.375, -0.07, 0.147, 0.129, 0.62, 0.69),
        "adult": (0.442, -0.213, 0.235, 0.215, 0.62, 0.69),
        "elder": (0.415, -0.15, 0.20, 0.20, 0.67, 0.80),
        "woman": (0.408, -0.269, 0.202, 0.195, 0.68, 0.88),
    }.get(recipe.get("build"), default)
    style = recipe.get("eyes", {}).get("style")
    if style == "big":
        return 0.455, -0.384, 0.209, 0.226, 0.64, 0.91
    if style == "dot":
        return 0.39, -0.135, 0.098, 0.115, 1, 1
    return ex, ez, w, h, iw, ih


def face_parts(recipe, build, centre):
    """Construct on a superellipsoid. Reuse its depth function for close-fitting lenses."""
    R, height = build["head"], build["aspect"]
    fullness, power, depth = build["jowl"], 0.82, 0.92
    parts = []

    def part(material):
        p = Part(["Head"], material)
        parts.append(p)
        return p

    def point(x, y, z):
        return centre + Vector((x, y, z)) * R

    def radius(z):
        return max(0.001, 1 - abs(z / height) ** (2 / power)) ** (power / 2)

    def cheek(z):
        return 1 - fullness * z / height

    def face_y(x, z):
        return -depth * math.sqrt(max(0.001, radius(z) ** 2 - (x / cheek(z)) ** 2))

    head = part("Skin")
    rows = []
    for i in range(1, 16):
        z = height * signed_pow(-math.cos(math.pi * i / 16), power)
        rows.append(
            [point(radius(z) * cheek(z) * math.sin(a), -radius(z) * depth * math.cos(a), z) for a in angles(32)]
        )
    for f in head.surface(rows):
        c = (f.calc_center_median() - centre) / R
        if c.y < -0.30 and abs(c.x) < 0.88:
            head.face_mat[f] = "Face"

    ex, ez, w, h, iw, ih = eye_layout(recipe)
    style = recipe.get("eyes", {}).get("style", "round")
    for s in (-1, 1):
        # Flared hair is one solid piece that covers the ears.
        if recipe.get("hair", {}).get("style") != "flared":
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
        if style in ("closed", "narrow"):
            continue

        # A single curved inlay. The iris, dark limbal ring and pupil share their
        # edge loops, so the white cannot clip through on oblique views.
        eye = part("Eyes")
        rows, mats = [], []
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
                row.append(point(x, face_y(x, z) - d, z))
            rows.append(row)
            mats.append(mat)
        eye.surface(rows, mats)
        glint = part("Eyes")
        x, z = s * ex + shift + w * iw * 0.27, ez + h * ih * 0.48
        r = w * iw * 0.245
        glint.oval(point(x, face_y(x, z) - 0.044, z), (r * R, r * R * 0.6, r * R), 8, 6)

    if recipe.get("glasses"):
        g = part("Glasses")
        y, radius_g = face_y(ex, ez) - 0.122, 0.315
        for s in (-1, 1):
            g.surface(
                [
                    [
                        point(
                            s * ex + (radius_g + 0.031 * math.cos(b)) * math.cos(a),
                            y + 0.035 * math.sin(b),
                            ez + (radius_g + 0.031 * math.cos(b)) * math.sin(a),
                        )
                        for b in angles(6)
                    ]
                    for a in angles(24)
                ],
                cyclic=True,
            )
            g.sweep(
                [
                    (*point(s * x, d, ez + z), 0.030 * R, 0.047 * R)
                    for x, d, z in (
                        (ex + radius_g - 0.01, y, 0.01),
                        (0.84, y, 0.01),
                        (0.97, -0.64, 0.07),
                        (1.03, -0.25, 0.10),
                        (1.02, 0, 0.01),
                    )
                ],
                8,
            )
        g.sweep([(*point(x, y, ez + 0.048 - 1.6 * x * x), 0.03 * R, 0.035 * R) for x in (-0.15, -0.1, 0, 0.1, 0.15)], 8)

    if recipe.get("beard"):
        beard = part("Hair")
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
                z0 = -0.54 + 0.64 * abs(math.sin(a)) ** 4
                z = z0 * (1 - t) - height * 1.06 * t
                q = r * radius(max(-height * 0.91, z))
                row.append(point(q * math.sin(a), -q * depth * math.cos(a), z))
            rows.append(row)
        beard.surface(rows)

    return parts
