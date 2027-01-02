"""More haircuts, most of them for one well-known person: what is tied up, and what stands out.

MORE_CUTS has the same form as carved.CUTS, and MORE_EXTRAS what is added on top of them.
"""

import math

from mathutils import Vector

from locks import CROPPED_SIDE, GATHERED_SIDE, JAGGED_FRINGE, OPEN_FRINGE, PARTED_FRINGE, STRAIGHT_FRINGE, tuft

# From a parting on one side, down over the other eye.
VEILED_FRINGE = [(-74, -24, 0.02, -0.06, 0.52, 0.22), (-24, 74, 0.52, -0.20, 0.02, 0.62)]
SWEPT_FRINGE = [(-74, 10, 0.04, 0.02, 0.56, 0.24), (10, 74, 0.56, 0.06, 0.04, 0.72)]

MORE_CUTS = {
    # Blown back from the forehead into a mane of spikes.
    "mane": dict(
        fringe=OPEN_FRINGE,
        side=[
            (72, 102, 0.12, -0.24, -0.08, 0.5),
            (102, 134, -0.08, -0.72, -0.48, 0.55),
            (134, 180, -0.48, -0.90, -0.76, 0.6),
        ],
        lift=0.12,
        bulge=0.12,
        flare=(0.08, 0.10),
    ),
    # Tied high on the crown, from where it falls out to all sides.
    "fountain": dict(fringe=VEILED_FRINGE, side=GATHERED_SIDE, lift=0.10, bulge=0.10, sweep=8),
    # Pinned up, with ringlets beside the neck.
    "ringlets": dict(
        fringe=SWEPT_FRINGE,
        side=[
            (74, 106, 0.04, -0.34, -0.22, 0.5),
            (106, 142, -0.22, -0.60, -0.54, 0.6),
            (142, 180, -0.54, -0.68, -0.62, 0.6),
        ],
        lift=0.13,
        bulge=0.10,
        sweep=12,
    ),
    # Combed back, with two loose wisps over the forehead.
    "wisps": dict(
        fringe=[(-66, -22, 0.10, 0.56, 0.64, 0.6), (-22, 22, 0.64, 0.56, 0.64, 0.5), (22, 66, 0.64, 0.56, 0.10, 0.4)],
        side=[
            (66, 104, 0.10, -0.20, -0.06, 0.4),
            (104, 140, -0.06, -0.58, -0.50, 0.6),
            (140, 180, -0.50, -0.68, -0.60, 0.5),
        ],
        lift=0.11,
        bulge=0.08,
    ),
    # Soft and chin-length beside the face, with one thick lock that stands up on the crown.
    "cowlick": dict(
        fringe=[(-66, 10, 0.04, 0.06, 0.56, 0.24), (10, 66, 0.56, 0.08, 0.04, 0.72)],
        side=[
            (66, 104, 0.04, -0.92, -0.56, 0.4),
            (104, 142, -0.56, -0.94, -0.72, 0.55),
            (142, 180, -0.72, -0.96, -0.84, 0.6),
        ],
        lift=0.12,
        bulge=0.10,
        flare=(0.12, 0.10),
        sweep=14,
        ears=False,
    ),
    # Set hair from the sixties: a short fringe, and a round shape with ends that curve in.
    "bouffant": dict(
        fringe=[(-58, 24, -0.22, 0.10, 0.56, 0.26), (24, 58, 0.56, 0.06, -0.22, 0.6)],
        side=[
            (58, 118, -0.16, -0.90, -0.95, 0.5),
            (118, 150, -0.95, -1.00, -0.97, 0.5),
            (150, 180, -0.97, -1.03, -0.98, 0.6),
        ],
        lift=0.24,
        bulge=0.08,
        crown={"groove": 0.7},
        roll=(-0.16, 1.40, 0.36, 0.20, 0.20),
        sweep=4,
        ears=False,
    ),
    # Two big puffs that stand up from the corners of the head.
    "puffs": dict(
        fringe=PARTED_FRINGE,
        side=[
            (74, 106, 0.06, -0.52, -0.36, 0.5),
            (106, 142, -0.36, -0.70, -0.56, 0.5),
            (142, 180, -0.56, -0.74, -0.64, 0.6),
        ],
        flare=(0.06, 0.14),
        ears=False,
    ),
    # Straight hair down to the hips, and a fringe over one eye.
    "cascade": dict(
        fringe=VEILED_FRINGE,
        side=[
            (74, 104, 0.02, -0.92, -0.80, 0.5),
            (104, 126, -0.80, -1.92, -1.66, 0.65),
            (126, 152, -1.66, -2.20, -1.86, 0.5),
            (152, 180, -1.86, -2.30, -2.02, 0.6),
        ],
        lift=0.10,
        bulge=0.13,
        flare=(0.04, 0.10),
        sweep=8,
        ears=False,
    ),
    # Gathered on the crown in a high tail, with a soft fringe (carved.high_tail).
    "ponytail": dict(
        fringe=[(-72, -30, 0.02, -0.04, 0.44, 0.3), (-30, 8, 0.44, 0.26, 0.48, 0.5), (8, 72, 0.48, -0.04, 0.02, 0.8)],
        side=GATHERED_SIDE,
        lift=0.09,
        bulge=0.09,
        crown={"line": (0.0, 0.40, 0.44)},
    ),
    "sidetail": dict(fringe=SWEPT_FRINGE, side=GATHERED_SIDE, lift=0.11, bulge=0.08),
    # A thick bowl cut that is wider than the head.
    "mop": dict(
        # Shorter over the eyes than a plain bowl, as it is so thick.
        fringe=[
            (-74, -36, 0.10, 0.18, 0.40, 0.4),
            (-36, -8, 0.40, 0.34, 0.42, 0.55),
            (-8, 30, 0.42, 0.34, 0.40, 0.5),
            (30, 74, 0.40, 0.18, 0.10, 0.6),
        ],
        side=[
            (74, 106, 0.10, -0.16, -0.10, 0.5),
            (106, 142, -0.10, -0.50, -0.42, 0.5),
            (142, 180, -0.42, -0.60, -0.52, 0.5),
        ],
        lift=0.17,
        bulge=0.13,
        flare=(0.06, 0.26),
        ears=False,
    ),
    "twinbuns": dict(fringe=STRAIGHT_FRINGE, side=GATHERED_SIDE, lift=0.10, bulge=0.07),
    # A knot on the crown with a feather on either side.
    "topknot": dict(fringe=JAGGED_FRINGE, side=CROPPED_SIDE, lift=0.09, bulge=0.07),
    # The same, with a long lock in front of each ear.
    "knotlocks": dict(fringe=JAGGED_FRINGE, side=GATHERED_SIDE, lift=0.09, bulge=0.07),
}


def fountain(new, height):
    """A high tail. Its locks rise from the tie and bend over at the ends."""
    root = Vector((0, 0.18, height + 0.10))
    new("Accent").loft(
        [(root.z + z, r, r) for z, r in ((-0.06, 0.22), (0.02, 0.27), (0.10, 0.27), (0.18, 0.22))], 14, y=root.y
    )
    locks = (
        (0, 0.96, 0.52),
        (38, 1.16, 0.40),
        (74, 1.24, 0.58),
        (112, 1.18, 0.38),
        (150, 1.10, 0.56),
        (188, 1.16, 0.36),
        (226, 1.10, 0.54),
        (262, 1.22, 0.42),
        (296, 1.26, 0.60),
        (330, 1.14, 0.44),
    )
    for degrees, reach, rise in locks:
        a = math.radians(degrees)
        out = Vector((math.sin(a), -math.cos(a), 0))
        path = []
        for t, up, w in (
            (0.02, 0.06, 0.10),
            (0.16, 0.62, 0.17),
            (0.42, 1.0, 0.22),
            (0.70, 0.86, 0.19),
            (0.90, 0.46, 0.10),
            (1, 0.14, 0.012),
        ):
            path.append((root + out * 1.12 * reach * t + Vector((0, 0, 0.10 + 1.25 * rise * up)), 1.45 * w))
        new().taper(path, 10, flat=0.6, facing=(out.x * 0.4, out.y * 0.4, 1))
    tuft(new, root + Vector((0, 0, 0.1)), root + Vector((0.05, -0.05, 0.95)), 0.24, flat=0.9)


def curl(new, points, material="Hair", flat=0.85):
    """A lock through (across, back, height, radius) samples."""
    new(material).taper([(Vector((x, y, z)), r) for x, y, z, r in points], 12, flat=flat)


def ringlet(new, points, turns):
    """A corkscrew of hair: a full lock with a groove that winds round it."""
    centres = [Vector(p[:3]) for p in points]
    rows = []
    steps = 9 * (len(points) - 1)
    for i in range(steps + 1):
        t = i / steps * (len(points) - 1)
        k = min(int(t), len(points) - 2)
        q = t - k
        q = q * q * (3 - 2 * q)
        at = centres[k].lerp(centres[k + 1], t - k)
        r = points[k][3] + (points[k + 1][3] - points[k][3]) * q
        row = []
        for j in range(20):
            a = math.tau * j / 20
            wound = abs(math.sin(0.5 * a + math.pi * turns * i / steps)) ** 0.7
            b = r * (0.72 + 0.36 * wound)
            row.append(at + Vector((b * math.sin(a), -b * math.cos(a), 0.0)))
        rows.append(row)
    new().surface(rows)


def ringlets(new, height):
    """Two full ringlets on each side, and one behind them."""
    for s in (-1, 1):
        for lock, turns in (
            (
                (
                    (0.98, 0.12, 0.02, 0.10),
                    (1.12, 0.12, -0.22, 0.27),
                    (1.22, 0.10, -0.62, 0.31),
                    (1.22, 0.08, -1.02, 0.25),
                    (1.18, 0.06, -1.30, 0.05),
                ),
                3.4,
            ),
            (
                (
                    (0.88, 0.50, -0.16, 0.12),
                    (0.98, 0.56, -0.44, 0.29),
                    (1.02, 0.56, -0.86, 0.30),
                    (0.98, 0.54, -1.22, 0.22),
                    (0.96, 0.54, -1.46, 0.05),
                ),
                3.6,
            ),
            (
                (
                    (0.36, 0.78, -0.30, 0.14),
                    (0.40, 0.84, -0.62, 0.30),
                    (0.40, 0.82, -1.08, 0.28),
                    (0.38, 0.8, -1.48, 0.05),
                ),
                3.4,
            ),
        ):
            ringlet(new, [(s * x, y, z, r) for x, y, z, r in lock], s * turns)


def wisps(new, height):
    """Two pale streaks that lie in the hair, from the forehead back over the crown."""

    def on_top(x, y, out):
        r = min(0.98, math.hypot(x, y) / 1.12)
        return Vector((x, y, (height + 0.12) * (1 - r**2.4) ** (1 / 2.4) + out))

    for lock in (
        ((-0.16, -0.98, 0.02, 0.05), (-0.04, -0.84, 0.06, 0.17), (0.12, -0.52, 0.03, 0.21), (0.32, -0.14, 0.01, 0.17)),
        ((0.28, -0.94, 0.02, 0.04), (0.42, -0.74, 0.05, 0.14), (0.60, -0.42, 0.02, 0.17), (0.76, -0.08, 0.0, 0.13)),
    ):
        path = [(on_top(x, y, out), r) for x, y, out, r in lock]
        x, y, _, _ = lock[-1]
        path.append((on_top(x + 0.10, y + 0.34, -0.03), 0.015))
        new("Accent").taper(path, 12, flat=0.5, facing=(0.2, -0.3, 1))


def cowlick(new, height):
    curl(
        new,
        (
            (0.14, 0.20, height - 0.16, 0.50),
            (0.14, 0.14, height + 0.16, 0.43),
            (0.06, 0.04, height + 0.46, 0.33),
            (-0.10, -0.08, height + 0.72, 0.22),
            (-0.32, -0.18, height + 0.90, 0.11),
            (-0.52, -0.22, height + 0.96, 0.015),
        ),
    )


def puffs(new, height):
    for s in (-1, 1):
        curl(
            new,
            [
                (s * x, y, height + z, r)
                for x, y, z, r in (
                    (0.44, 0.10, -0.14, 0.18),
                    (0.60, 0.12, 0.10, 0.28),
                    (0.84, 0.12, 0.30, 0.38),
                    (1.12, 0.10, 0.40, 0.37),
                    (1.34, 0.08, 0.38, 0.26),
                    (1.46, 0.06, 0.32, 0.10),
                )
            ],
            flat=0.95,
        )


def sidetail(new, height):
    """A full tail, tied high at the back on one side. It rises from the tie and falls to the shoulder."""
    new("Accent").taper(
        [
            (Vector((x, y, z)), r)
            for x, y, z, r in (
                (0.46, 0.74, 0.60, 0.20),
                (0.50, 0.80, 0.63, 0.28),
                (0.57, 0.89, 0.67, 0.28),
                (0.61, 0.94, 0.69, 0.20),
            )
        ],
        14,
    )
    for lock in (
        (
            (0.54, 0.84, 0.64, 0.14),
            (0.72, 1.06, 0.84, 0.32),
            (0.98, 1.26, 0.74, 0.44),
            (1.20, 1.36, 0.34, 0.45),
            (1.28, 1.36, -0.14, 0.34),
            (1.22, 1.30, -0.54, 0.16),
            (1.26, 1.26, -0.74, 0.02),
        ),
        (
            (0.54, 0.84, 0.62, 0.12),
            (0.62, 1.16, 0.68, 0.32),
            (0.78, 1.42, 0.34, 0.38),
            (0.90, 1.46, -0.10, 0.28),
            (0.86, 1.38, -0.46, 0.02),
        ),
    ):
        curl(new, lock, flat=0.9)


def twin_buns(new, height):
    for s in (-1, 1):
        new("Accent").oval((s * 0.66, 0.06, height - 0.10), (0.30, 0.30, 0.20), 14, 8)
        new().oval((s * 0.82, 0.06, height + 0.16), (0.36, 0.35, 0.33), 14, 8)


def top_knot(new, height):
    y = 0.30
    new("Accent").loft(
        [(height + z, r, r) for z, r in ((-0.02, 0.26), (0.05, 0.32), (0.13, 0.32), (0.20, 0.26))], 16, y=y
    )
    new().oval((0, y, height + 0.42), (0.42, 0.42, 0.33), 16, 10)
    for s in (-1, 1):
        # A white feather, folded along the middle.
        root = Vector((s * 0.24, y + 0.10, height + 0.12))
        path = []
        for t, w in ((0, 0.08), (0.2, 0.17), (0.5, 0.23), (0.8, 0.16), (0.96, 0.05), (1, 0.01)):
            path.append((root + Vector((s * 0.80 * t, 0.16 * t, 0.10 * math.sin(math.pi * t) + 0.20 * t)), w))
        new("Accent").taper(path, 12, flat=0.34, facing=(0, 0.6, 0.8), crease=0.3)


def knot_locks(new, height):
    top_knot(new, height)
    for s in (-1, 1):
        curl(
            new,
            [
                (s * x, y, z, r)
                for x, y, z, r in (
                    (0.86, -0.34, 0.10, 0.10),
                    (0.98, -0.40, -0.22, 0.17),
                    (1.00, -0.42, -0.60, 0.18),
                    (0.96, -0.42, -0.92, 0.13),
                    (0.93, -0.42, -1.10, 0.015),
                )
            ],
            flat=0.7,
        )


MORE_EXTRAS = {
    "fountain": fountain,
    "ringlets": ringlets,
    "wisps": wisps,
    "cowlick": cowlick,
    "puffs": puffs,
    "sidetail": sidetail,
    "twinbuns": twin_buns,
    "topknot": top_knot,
    "knotlocks": knot_locks,
}


def mohawk(new, height):
    """A crest of sharp spikes down the middle of a shaved head, all swept back."""
    for y, rise, lean in (
        (-0.70, 0.62, -0.16),
        (-0.46, 0.80, 0.02),
        (-0.18, 0.86, 0.16),
        (0.10, 0.82, 0.28),
        (0.38, 0.72, 0.38),
        (0.62, 0.56, 0.44),
        (0.80, 0.36, 0.44),
    ):
        foot = height * (1 - abs(y / 0.97) ** 2.4) ** (1 / 2.4) - 0.10
        new().taper(
            [
                (Vector((0, y, foot)), 0.24),
                (Vector((0, y + 0.08 * lean, foot + 0.10 + rise * 0.15)), 0.26),
                (Vector((0, y + 0.40 * lean, foot + 0.10 + rise * 0.50)), 0.17),
                (Vector((0, y + 0.80 * lean, foot + 0.10 + rise * 0.85)), 0.06),
                (Vector((0, y + lean, foot + 0.10 + rise)), 0.01),
            ],
            12,
            flat=0.85,
            facing=(1, 0, 0),
        )


def lone_curl(new, height):
    """What is left on a bald crown: one lock that stands up at the back."""
    curl(
        new,
        (
            (0.0, 0.66, 0.62, 0.30),
            (0.02, 0.62, height + 0.02, 0.28),
            (0.10, 0.52, height + 0.34, 0.20),
            (0.24, 0.46, height + 0.56, 0.12),
            (0.44, 0.44, height + 0.62, 0.012),
        ),
    )
