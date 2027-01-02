"""Hair shells, directional locks and headwear. Dimensions are fractions of head radius."""

import math


from carved import CUTS, cut_hair, side_locks, tonsure
from fuse import fuse
from headgear import HEADGEAR
from headwear import HATS, TIPPED, tip_back
from shapes import Part, angles, signed_pow, step
from spikes import frizz, side_points
from updos import lone_curl, mohawk


# The back of long hair, by height: how far it stands from the middle of the head.
# It starts under the locks that run back over the crown.
LONG_BACK = (
    (1.12, 0.02),
    (1.11, 0.15),
    (1.08, 0.31),
    (1.02, 0.56),
    (0.92, 0.80),
    (0.72, 0.98),
    (0.42, 1.12),
    (0.05, 1.21),
    (-0.40, 1.23),
    (-0.85, 1.23),
    (-1.25, 1.27),
    (-1.50, 1.22),
    (-1.64, 1.08),
)
# Its locks, by longitude from the middle of the back. No two are equally wide.
LONG_LOCKS = (-106, -64, -26, 16, 54, 106)


# Where the two locks of the fringe start. Over long hair they run down the back to a point, and hair
# that is tied into tails is smooth behind the crown.
LONG_ROOTS = (
    (
        (0.02, 1.16, 0.10, 0.02, 0.02),
        (0.06, 1.02, 0.52, 0.12, 0.10),
        (0.11, 0.68, 0.86, 0.22, 0.17),
        (0.16, 0.20, 0.98, 0.29, 0.26),
    ),
    (
        (0.44, 1.08, 0.16, 0.02, 0.02),
        (0.46, 0.92, 0.50, 0.12, 0.10),
        (0.48, 0.56, 0.80, 0.22, 0.18),
        (0.52, -0.02, 0.92, 0.31, 0.29),
    ),
)
TIED_ROOTS = (
    ((0.11, 0.54, 0.82, 0.16, 0.18), (0.16, 0.14, 0.99, 0.30, 0.285)),
    ((0.35, 0.43, 0.82, 0.19, 0.22), (0.52, -0.16, 0.92, 0.32, 0.302)),
)


# Hats that lie close round the crown.
OVER_HAIR = {*HATS, *HEADGEAR} - {"headband", "headdress", "nurse", "flowers", "crest"}


def long_back(part):
    """One sheet from the crown down over the shoulders. Its locks part only on the way down."""
    columns = []
    for a0, a1 in zip(LONG_LOCKS, LONG_LOCKS[1:]):
        for i in range(8):
            q = 0.5 - 0.5 * math.cos(math.pi * i / 8)
            columns.append((math.radians(a0 + (a1 - a0) * q), math.sin(math.pi * q) ** 0.6))
    columns.append((math.radians(LONG_LOCKS[-1]), 0.0))

    def at(a, hill, z, r, inward):
        loose = step(1.00, -0.40, z)
        r = r * (0.96 + 0.06 * hill * loose + 0.04 * (1 - loose)) - inward
        # The ends of the locks hang lower than the grooves between them.
        z -= 0.17 * (hill - 0.6) * step(-0.60, -1.60, z)
        return r * signed_pow(math.sin(a), 0.92), 0.03 + 0.95 * r * signed_pow(math.cos(a), 0.92), z

    rows = []
    for z, r in LONG_BACK:
        outer = [at(a, hill, z, r, 0) for a, hill in columns]
        inner = [at(a, hill, z + 0.02 - 0.16 * step(0.5, 1.1, z), r, min(0.16, 0.5 * r)) for a, hill in columns]
        rows.append(outer + inner[::-1])
    part.surface(rows, folded=True)


def hair_parts(recipe, build, centre):
    hair = recipe.get("hair", {})
    style = hair.get("style", "cropped")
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

    def shell(cut, width, depth, crown, ridges):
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
                r *= 1 + 0.023 * math.sin(ridges * a + 1.8 * z) * math.sin(b)
                row.append((width * u * r, depth * v * r + 0.035, z + dz))
            rows.append(row)
        part().surface(rows)

    def cut(u, v):
        temple = -0.76 if style == "bob" else -0.60
        if v > 0:
            return temple + (-0.77 - temple) * step(0, 0.9, v)
        front = {"bob": 0.10, "twintails": 0.578, "long": 0.583}[style]
        front -= hair.get("dip", 0) * math.exp(-((u / 0.34) ** 2))
        return temple + (front - temple) * step(0.24, 0.65, -v)

    if style in CUTS:
        cut_hair(style, part, height, covered=hat == "scarf", hatted=hat in OVER_HAIR)
    elif style in ("tonsure", "tufted", "frizz"):
        tonsure(part, height)
        if style != "tonsure":
            {"tufted": lone_curl, "frizz": frizz}[style](part, height)
    elif style == "mohawk":
        mohawk(part, height)
    elif style == "sidelocks":
        side_locks(part, height)
    elif style != "bald":
        width = 1.14 if style == "twintails" else 1.17
        shell(cut, width, width * 0.95, height + 0.18, 10)

    if style in ("long", "twintails"):
        # Part to temple. One long swept bang and a narrower return, fluted in
        # the direction of growth. Mirror the whole part, including the clip.
        s = side or -1
        behind = LONG_ROOTS if style == "long" else TIED_ROOTS
        lock(
            [
                *behind[0],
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
                *behind[1],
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
                (0.64, 0.98, 0.20, 0.02, 0.02) if style == "long" else (0.30, 0.52, 0.80, 0.05, 0.10),
                (0.42, 0.70, 0.76, 0.12, 0.16) if style == "long" else (0.22, 0.38, 0.88, 0.11, 0.20),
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
        if style in ("twintails", "sweptails"):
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
    if style == "long":
        long_back(part())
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
    if hair.get("points"):
        side_points(part, height, low=hair["points"] == "low")
    if hair.get("fused"):
        loose = [p for p in parts if p.material == "Hair"]
        parts[:] = [p for p in parts if p.material != "Hair"] + [fuse(loose)]
    if hat in HATS or hat in HEADGEAR:
        under = len(parts)
        (HATS.get(hat) or HEADGEAR[hat])(part, recipe["hat"], height)
        if hat in TIPPED:
            tip_back(parts[under:], recipe["hat"].get("tip", 13))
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
    # Long hair hangs straight down from where the head is widest, though the chin is up, or an edge
    # shows across the back. Short hair follows the neck.
    lowest = min((v.co.z for p in parts for v in p.bm.verts), default=0.0)
    long = step(-0.85, -1.15, lowest)

    def hang(z, start, bend):
        """How far below start, bending there little by little."""
        d = max(0.0, start - z)
        return d**2 / (2 * bend) if d < bend else d - bend / 2

    for p in parts:
        for v in p.bm.verts:
            # Behind the shoulders, not into them. A tail that stands out from the head has room as it is.
            behind = step(-0.06, 0.22, v.co.y) * (1 - step(1.15, 1.5, v.co.y))
            short = (0.20 + 0.27 * behind) * hang(v.co.z, 0.15, 1.1)
            v.co.y += short + (0.41 * hang(v.co.z, 0.40, 0.5) - short) * long * behind
            v.co = centre + v.co * R
    return parts
