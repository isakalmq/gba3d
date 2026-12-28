"""Hair shells, directional locks and headwear. Dimensions are fractions of head radius."""

import math


from headwear import bandana, knit_cap
from shapes import Part, angles, signed_pow, step


def hair_parts(recipe, build, centre):
    hair = recipe.get("hair", {})
    style = hair.get("style", "short")
    hat = (recipe.get("hat") or {}).get("style")
    R, height = build["head"], build["aspect"]
    side = {"left": -1, "right": 1}.get(hair.get("part"), 0)
    parts = []

    def part(material="Hair"):
        p = Part(["Head"], material)
        parts.append(p)
        return p

    def lock(profile, s=1, grooves=0, material="Hair", crown=False):
        part(material).sweep(
            [(s * x, y, z, w, d) for x, y, z, w, d in profile], 16 if grooves else 10, flutes=grooves, crown=crown
        )

    def shell(material, cut, width, depth, crown, ridges=0):
        """Longitude columns ending in a rolled edge at the hairline.
        Sample from the pole by angle so even the crown has a smooth silhouette.
        """
        rows = []
        steps = [(i / 10, 0, 1) for i in range(1, 11)]
        for t, dz, scale in steps + [(1, -0.035, 0.96), (1, -0.02, 0.85), (1, 0.05, 0.72)]:
            row = []
            for a in angles(40):
                u, v = math.sin(a), -math.cos(a)
                end = math.acos(max(-0.99, min(0.99, cut(u, v) / crown)))
                b = end * t
                z = crown * math.cos(b)
                r = (1 - abs(z / crown) ** 2.4) ** (1 / 2.4) * scale
                if ridges:
                    r *= 1 + 0.023 * math.sin(ridges * a + 1.8 * z) * math.sin(b)
                # Slouch the beanie to one side with a crease in the crown.
                if material == "Hat" and hat == "beanie":
                    r *= 1 + 0.038 * math.sin(5 * a + 3 * z) * step(0.35, 1.2, z)
                    u_shift = 0.21 * step(0.54, 1.33, z)
                else:
                    u_shift = 0
                row.append((width * u * r + u_shift, depth * v * r + 0.035, z + dz))
            rows.append(row)
        part(material).surface(rows)

    def cut(u, v):
        temple = -0.20 + hair.get("sides", 0)
        if style in ("long", "twintails", "bob"):
            temple = -0.60 if style != "bob" else -0.76
        elif style == "flared":
            temple = -0.45
        if v > 0:
            return temple + (-0.77 - temple) * step(0, 0.9, v)
        front = {
            "short": 0.43,
            "receding": 0.71,
            "swept": 0.66,
            "bob": 0.10,
            "spiky": 0.40,
            "twintails": 0.578,
            "long": 0.583,
            "flared": 0.60,
        }.get(style, 0.42)
        if style == "short":
            front += 0.21 * side * u
        front -= hair.get("dip", 0) * math.exp(-((u / 0.34) ** 2))
        return temple + (front - temple) * step(0.24, 0.65, -v)

    if style != "bald":
        width = {"afro": 1.30, "short": 1.055, "bob": 1.17, "long": 1.17, "twintails": 1.14, "flared": 1.06}.get(
            style, 1.10
        )
        lift = 0.095 if style == "short" else 0.18
        if style == "afro":
            lift = 0.35
        elif style == "flared":
            lift = 0.13
        shell("Hair", cut, width, width * 0.95, height + lift, 0 if style == "short" else 10)

    if style in ("long", "twintails"):
        # Part to temple. One long swept bang and a narrower return, fluted in
        # the direction of growth. Mirror the whole part, including the clip.
        s = side or -1
        lock(
            [
                (0.11, 0.54, 0.82, 0.16, 0.18),
                (0.16, 0.14, 0.99, 0.30, 0.285),
                (0.165, -0.46, 0.93, 0.306, 0.312),
                (0.052, -0.75, 0.75, 0.389, 0.356),
                (-0.18, -0.84, 0.52, 0.393, 0.335),
                (-0.54, -0.77, 0.36, 0.30, 0.30),
                (-0.83, -0.61, 0.16, 0.24, 0.23),
                (-0.99, -0.46, 0.015, 0.115, 0.13),
                (-1.015, -0.43, -0.10, 0.012, 0.025),
            ],
            s,
            7,
            crown=True,
        )
        lock(
            [
                (0.35, 0.43, 0.82, 0.19, 0.22),
                (0.52, -0.16, 0.92, 0.32, 0.302),
                (0.62, -0.56, 0.68, 0.35, 0.37),
                (0.72, -0.68, 0.43, 0.31, 0.30),
                (0.81, -0.66, 0.19, 0.24, 0.23),
                (0.96, -0.48, -0.03, 0.13, 0.15),
                (1, -0.36, -0.17, 0.014, 0.012),
            ],
            s,
            6,
            crown=True,
        )
        # A second fan overlaps the crown and runs all the way to the side.
        lock(
            [
                (0.22, 0.38, 0.88, 0.11, 0.20),
                (0.11, 0.09, 1.038, 0.23, 0.46),
                (-0.25, -0.10, 1.01, 0.28, 0.54),
                (-0.66, -0.25, 0.82, 0.31, 0.50),
                (-0.94, -0.26, 0.54, 0.27, 0.38),
                (-1.09, -0.21, 0.14, 0.12, 0.30),
                (-1.04, -0.18, -0.22, 0.03, 0.13),
            ],
            s,
            7,
        )
        if style == "twintails":
            lock(
                [
                    (0.27, -0.59, 0.79, 0.10, 0.25),
                    (0.25, -0.91, 0.58, 0.19, 0.21),
                    (0.11, -0.95, 0.35, 0.12, 0.16),
                    (-0.05, -0.96, 0.17, 0.08, 0.08),
                    (-0.19, -0.94, 0.115, 0.01, 0.015),
                ],
                s,
            )
        if hair.get("clip"):
            lock(
                [
                    (-0.98, -0.83, 0.57, 0.044, 0.05),
                    (-0.94, -0.88, 0.54, 0.09, 0.09),
                    (-0.71, -1.05, 0.28, 0.09, 0.095),
                    (-0.67, -1.06, 0.24, 0.05, 0.055),
                ],
                s,
                material="Clip",
            )

    for s in (-1, 1):
        if style == "twintails":
            # Keep the inside of the bend smaller than its radius of curvature.
            lock(
                [
                    (0.86, 0.35, -0.20, 0.14, 0.16),
                    (1.10, 0.29, -0.38, 0.26, 0.30),
                    (1.23, 0.15, -0.56, 0.33, 0.32),
                    (1.26, 0.06, -0.74, 0.30, 0.31),
                    (1.12, -0.04, -0.97, 0.235, 0.28),
                    (1.10, -0.10, -1.15, 0.204, 0.22),
                    (1.23, -0.15, -1.30, 0.18, 0.20),
                    (1.42, -0.18, -1.31, 0.16, 0.17),
                    (1.55, -0.19, -1.19, 0.14, 0.15),
                    (1.55, -0.18, -1.04, 0.092, 0.09),
                    (1.49, -0.17, -0.98, 0.018, 0.018),
                ],
                s,
                5,
            )
            if hair.get("ties"):
                part("Accent").oval((s * 1.01, 0.32, -0.30), (0.20, 0.31, 0.14))
        elif style == "long":
            for j in range(2):
                # Stagger the waves to leave room for the shoulders and ears.
                d, a = j * 0.40, j * 0.13
                lock(
                    [
                        (0.84, 0.05 + d, 0.65, 0.14, 0.24),
                        (1, -0.08 + d, 0.22, 0.23, 0.40),
                        (0.95, 0.085 + d, -0.28, 0.249, 0.28),
                        (0.90 + a, -0.10 + d, -0.57, 0.22, 0.26),
                        (0.96 + a, -0.24 + d, -0.84, 0.25, 0.32),
                        (1.14 + a, -0.31 + d, -1.09, 0.29, 0.36),
                        (1.09 + a, -0.36 + d, -1.33, 0.268, 0.29),
                        (0.86 + a, -0.30 + d, -1.53, 0.20, 0.18),
                        (0.93 + a, -0.20 + d, -1.66, 0.032, 0.042),
                    ],
                    s,
                    6,
                )
            lock(
                [
                    (0.88, -0.10, 0.14, 0.11, 0.18),
                    (0.92, -0.23, -0.54, 0.14, 0.19),
                    (0.89, -0.37, -0.77, 0.13, 0.21),
                    (1.002, -0.53, -1.02, 0.20, 0.20),
                    (0.97, -0.57, -1.32, 0.19, 0.20),
                    (0.85, -0.43, -1.54, 0.12, 0.14),
                    (0.95, -0.40, -1.69, 0.02, 0.025),
                ],
                s,
                5,
            )
        elif style == "bob":
            lock(
                [
                    (0.58, 0, 0.84, 0.17, 0.24),
                    (0.89, -0.08, 0.52, 0.26, 0.51),
                    (1.02, -0.11, 0.13, 0.30, 0.59),
                    (1.10, -0.08, -0.39, 0.32, 0.65),
                    (1.03, -0.05, -0.69, 0.30, 0.56),
                    (0.87, 0, -0.86, 0.23, 0.40),
                    (0.67, 0.04, -0.97, 0.04, 0.14),
                ],
                s,
                8,
            )
        elif style == "flared":
            # Chin-length locks swept back over the ears that kick out into split ends, so
            # the cheek shows from the side. Each is (sideways, back, how low it ends,
            # thickness) from the first one, and how far in its root sits under a hat.
            for dx, dy, low, k, tuck in (
                (0, 0.36, 0, 0.92, 0.02),
                (0.08, 0.56, 0.10, 0.93, 0.10),
                (-0.05, 0.73, 0.20, 0.86, 0.17),
            ):
                lock(
                    [
                        (0.70 - tuck, -0.22 + dy - tuck, 0.58, 0.17 * k, 0.22),
                        (0.93 - tuck, -0.18 + dy - tuck, 0.28, 0.25 * k, 0.28),
                        (1.09 + dx * 0.5, -0.12 + dy, -0.12, 0.28 * k, 0.29),
                        (1.19 + dx, -0.08 + dy, -0.46 + low * 0.5, 0.29 * k, 0.29),
                        (1.32 + dx, -0.06 + dy, -0.74 + low, 0.22 * k, 0.22),
                        (1.45 + dx, -0.05 + dy, -0.91 + low, 0.10 * k, 0.11),
                        (1.53 + dx, -0.04 + dy, -0.98 + low, 0.012, 0.016),
                    ],
                    s,
                    5,
                )
            lock(
                [
                    (1.02, 0.18, -0.30, 0.16, 0.19),
                    (1.06, 0.17, -0.62, 0.19, 0.20),
                    (1.07, 0.18, -0.86, 0.13, 0.14),
                    (1.12, 0.20, -1.03, 0.012, 0.016),
                ],
                s,
            )
        elif style == "swept":
            lock(
                [
                    (0.32, -0.10, 0.89, 0.21, 0.26),
                    (0.66, -0.37, 0.78, 0.32, 0.45),
                    (0.91, -0.42, 0.51, 0.30, 0.39),
                    (0.98, -0.30, 0.18, 0.20, 0.26),
                    (1.0, -0.18, -0.13, 0.045, 0.08),
                ],
                s,
            )
    if style == "long":

        def wave(p, a, i):
            p.y += 0.045 * math.cos(10 * a + i * 0.66)
            p.z += 0.055 * math.sin(8 * a) if i < 2 else 0

        part().loft(
            [
                (-1.62, 0.82, 0.20),
                (-1.56, 1.07, 0.45),
                (-1.20, 1.21, 0.54),
                (-0.84, 1.06, 0.49),
                (-0.40, 1.11, 0.57),
                (0.10, 1.00, 0.48),
                (0.57, 0.77, 0.31),
            ],
            32,
            y=0.56,
            warp=wave,
        )
    elif style == "flared":
        # Two swept bangs from the parting, a short lock between them, and the nape's ends.
        for s, reach in ((side or 1, 0.10), (-(side or 1), 0)):
            lock(
                [
                    (0.04, -0.46, 0.80, 0.15, 0.13),
                    (0.20 - reach, -0.72, 0.62, 0.25, 0.17),
                    (0.47, -0.80, 0.43, 0.27, 0.20),
                    (0.74, -0.67, 0.23, 0.23, 0.20),
                    (0.91, -0.49, 0.02, 0.15, 0.16),
                    (0.99, -0.36, -0.16, 0.02, 0.03),
                ],
                s,
                6,
            )
        lock(
            [
                (0.02, -0.68, 0.66, 0.12, 0.13),
                (0.05, -0.88, 0.47, 0.17, 0.13),
                (0.02, -0.97, 0.28, 0.12, 0.11),
                (-0.05, -0.99, 0.13, 0.015, 0.02),
            ],
            side or 1,
        )
    elif style == "bob":
        # Overlapping tapered bangs with a common sweep and varied tips.
        for x in (-0.78, -0.49, -0.19, 0.12, 0.43, 0.72):
            d = x * x
            lock(
                [
                    (0.38 * x, -0.32, 1.00, 0.17, 0.20),
                    (0.7 * x - 0.09, -0.64 + 0.22 * d, 0.76, 0.30, 0.32),
                    (x - 0.07, -0.88 + 0.38 * d, 0.46, 0.30, 0.28),
                    (x, -0.94 + 0.40 * d, 0.19, 0.22, 0.22),
                    (x + 0.12, -0.94 + 0.45 * d, 0.04 - 0.08 * d, 0.12, 0.13),
                    (x + 0.205, -0.93 + 0.54 * d, -0.035 - 0.10 * d, 0.01, 0.025),
                ]
            )
    elif style == "swept":
        lock(
            [
                (0.88, -0.41, 0.50, 0.14, 0.20),
                (0.69, -0.62, 0.77, 0.28, 0.35),
                (0.36, -0.67, 0.87, 0.31, 0.41),
                (-0.05, -0.70, 0.88, 0.34, 0.42),
                (-0.48, -0.73, 0.81, 0.33, 0.34),
                (-0.75, -0.66, 0.62, 0.30, 0.28),
                (-0.91, -0.46, 0.31, 0.18, 0.20),
                (-1, -0.30, 0.03, 0.035, 0.07),
            ],
            side or 1,
        )
    elif style == "spiky":
        for s in (-1, 1):
            for x, z in ((0.24, 1.0), (0.66, 0.77), (0.87, 0.46)):
                lock(
                    [
                        (0.44 * x, 0.12, z - 0.26, 0.23, 0.35),
                        (x, 0.10, z, 0.28, 0.36),
                        (x + 0.23, 0.11, z + 0.08, 0.14, 0.20),
                        (x + 0.31, 0.18, z + 0.23, 0.01, 0.02),
                    ],
                    s,
                )
    elif style == "bun":
        if hair.get("ties"):
            part("Accent").oval((0, 0.52, 1.01), (0.49, 0.44, 0.14))
            part("Trim").oval((0, 0.53, 1.18), (0.34, 0.30, 0.18))
        part().oval((0, 0.60, 0.88), (0.45, 0.41, 0.38), 16, 10)
    elif style == "ponytail":
        lock(
            [
                (0, 0.83, 0.58, 0.18, 0.19),
                (0, 1.20, 0.28, 0.40, 0.40),
                (0.10, 1.32, -0.56, 0.28, 0.30),
                (-0.12, 1.29, -1.01, 0.06, 0.08),
            ],
            grooves=6,
        )

    if hat == "knit":
        knit_cap(part, recipe["hat"], height)
    elif hat == "bandana":
        bandana(part, recipe["hat"], height)
    if hat in ("beanie", "cap", "sunhat"):
        shell("Hat", lambda u, v: 0.23, 1.19, 1.13, height + 0.33)
        if hat == "cap":
            part("Hat").oval((0, -0.96, 0.23), (0.85, 0.56, 0.085), 20)
        elif hat == "sunhat":
            part("Hat").loft(
                [
                    (0.19, 0.94, 0.90),
                    (0.16, 1.40, 1.36),
                    (0.23, 1.63, 1.57),
                    (0.30, 1.65, 1.58),
                    (0.30, 1.44, 1.40),
                    (0.27, 1.08, 1.03),
                ],
                28,
            )
    if hat in ("beanie", "band"):
        r = 1.40 if hat == "band" else 1.205
        part("Hat" if hat == "band" else "Accent").loft(
            [
                (0.23, r - 0.12, r - 0.15),
                (0.23, r, r - 0.02),
                (0.27, r + 0.02, r + 0.01),
                (0.45, r - 0.02, r - 0.025),
                (0.48, r - 0.05, r - 0.05),
                (0.48, r - 0.13, r - 0.14),
            ],
            28,
        )

    if hat in ("beanie", "band") and recipe.get("trim"):
        # A two-leaf embroidered badge.
        for s in (-1, 1):
            lock(
                [
                    (0, -r, 0.30, 0.027, 0.045),
                    (0.092, -r, 0.35, 0.07, 0.042),
                    (0.165, -r + 0.01, 0.42, 0.059, 0.03),
                    (0.212, -r + 0.02, 0.465, 0.01, 0.02),
                ],
                s,
                material="Trim",
            )
    if hat == "band":
        for s in (-1, 1):
            lock(
                [
                    (0.55, 0.43, 0.61, 0.17, 0.22),
                    (0.80, 0.39, 0.91, 0.25, 0.17),
                    (1.07, 0.46, 1.17, 0.20, 0.12),
                    (1.22, 0.47, 1.19, 0.02, 0.02),
                ],
                s,
                material="Hat",
            )
    if hat == "bow":
        # Fold the ribbon into a pinched waist, puffing out to softly squared ends.
        z = height + 0.34
        for s in (-1, 1):
            rows = []
            for x, h, d in (
                (0.09, 0.14, 0.08),
                (0.20, 0.20, 0.16),
                (0.36, 0.37, 0.20),
                (0.75, 0.55, 0.24),
                (0.95, 0.51, 0.23),
                (1.02, 0.31, 0.14),
                (1.02, 0.10, 0.08),
            ):
                row = []
                for a in angles(20):
                    fold = (1 - x) * 0.56 * math.cos(6 * a)
                    row.append(
                        (
                            s * x,
                            -0.18 - d * signed_pow(math.cos(a), 0.65) * (1 + fold),
                            z + h * signed_pow(math.sin(a), 0.68) + x * 0.07,
                        )
                    )
                rows.append(row)
            part("Hat").surface(rows)
        part("Hat").loft(
            [(z + dz, r, r) for dz, r in ((-0.225, 0.10), (-0.20, 0.21), (0, 0.22), (0.21, 0.21), (0.235, 0.11))],
            y=-0.205,
            power=0.70,
        )
    for p in parts:
        for v in p.bm.verts:
            if style == "long":
                # Keep the curtain of hair behind the shoulders as the chin lifts.
                v.co.y += 0.48 * step(-0.3, -1.35, v.co.z) * step(-0.06, 0.22, v.co.y)
            v.co = centre + v.co * R
    return parts
