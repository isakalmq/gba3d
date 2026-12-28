"""More haircuts, most of them for one well-known person: what is tied up, and what stands out.

MORE_CUTS has the same form as carved.CUTS, and MORE_EXTRAS what is added on top of them.
"""

import math

from mathutils import Vector

from locks import CROPPED_SIDE, GATHERED_SIDE, JAGGED_FRINGE, PARTED_FRINGE, STRAIGHT_FRINGE, blunt, tuft
from shapes import step

# From a parting on one side, down over the other eye.
VEILED_FRINGE = [(-74, -24, 0.02, -0.06, 0.52, 0.22), (-24, 74, 0.52, -0.20, 0.02, 0.62)]
SWEPT_FRINGE = [(-74, 10, 0.04, 0.02, 0.56, 0.24), (10, 74, 0.56, 0.06, 0.04, 0.72)]

MORE_CUTS = {
    # Blown back from the forehead into a mane of spikes.
    "mane": dict(
        fringe=JAGGED_FRINGE,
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
    # Set hair from the sixties: a short fringe, and a round shape that widens down to a thick curl.
    "bouffant": dict(
        fringe=[(-58, -14, -0.16, 0.14, 0.34, 0.6), (-14, 24, 0.34, 0.24, 0.38, 0.5), (24, 58, 0.38, 0.14, -0.16, 0.4)],
        side=[
            (58, 112, -0.16, -0.70, -0.66, 0.42),
            (112, 180, -0.64, -0.70, -0.68, 0.5),
        ],
        lift=0.24,
        bulge=0.06,
        roll=(-0.24, 1.28, 0.48, 0.45, 0.26),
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
            (104, 140, -0.80, -2.06, -1.96, 0.7),
            (140, 180, -1.96, -2.24, -2.10, 0.6),
        ],
        lift=0.10,
        bulge=0.08,
        flare=(0.04, 0.10),
        sweep=8,
        ears=False,
    ),
    "sidetail": dict(fringe=SWEPT_FRINGE, side=GATHERED_SIDE, lift=0.11, bulge=0.08),
    # A thick bowl cut that is wider than the head.
    "mop": dict(
        # Shorter over the eyes than a plain bowl, as it is so thick.
        fringe=[
            (-74, -36, 0.10, 0.14, 0.28, 0.4),
            (-36, -8, 0.28, 0.24, 0.30, 0.55),
            (-8, 30, 0.30, 0.24, 0.28, 0.5),
            (30, 74, 0.28, 0.14, 0.10, 0.6),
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


def mane(new, height):
    for foot, tip, w in (
        ((-0.30, -0.42, height - 0.10), (-0.62, -0.46, height + 0.48), 0.32),
        ((0.12, -0.46, height - 0.08), (0.06, -0.52, height + 0.58), 0.32),
        ((0.50, -0.34, height - 0.18), (0.86, -0.30, height + 0.42), 0.32),
        ((-0.46, 0.14, height - 0.14), (-0.96, 0.36, height + 0.36), 0.38),
        ((0.06, 0.20, height - 0.06), (0.10, 0.52, height + 0.52), 0.40),
        ((0.52, 0.18, height - 0.16), (1.02, 0.44, height + 0.28), 0.38),
        ((-0.80, 0.18, 0.34), (-1.44, 0.42, 0.30), 0.32),
        ((0.80, 0.18, 0.34), (1.46, 0.40, 0.22), 0.32),
        # Down the back the locks lie over each other, all pointing to the neck.
        ((-0.40, 0.66, 0.66), (-0.92, 1.22, 0.04), 0.42),
        ((0.40, 0.68, 0.64), (0.86, 1.24, -0.04), 0.42),
        ((0.0, 0.76, 0.62), (0.05, 1.42, -0.10), 0.46),
        ((-0.60, 0.70, 0.02), (-0.98, 1.06, -0.66), 0.38),
        ((0.60, 0.70, 0.02), (0.94, 1.08, -0.74), 0.38),
        ((0.0, 0.86, -0.02), (-0.06, 1.24, -0.98), 0.44),
    ):
        tuft(new, foot, tip, w, bend=(0, 0, 0.06), flat=0.8)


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


def ringlets(new, height):
    for s in (-1, 1):
        for lock in (
            (
                (0.88, 0.30, -0.10, 0.12),
                (1.10, 0.26, -0.34, 0.22),
                (1.22, 0.16, -0.60, 0.23),
                (1.12, 0.06, -0.84, 0.19),
                (1.22, 0.00, -1.02, 0.12),
                (1.40, -0.04, -1.04, 0.06),
                (1.50, -0.04, -0.94, 0.012),
            ),
            (
                (0.80, 0.52, -0.24, 0.12),
                (0.92, 0.58, -0.54, 0.21),
                (0.98, 0.52, -0.84, 0.19),
                (0.88, 0.46, -1.06, 0.12),
                (0.94, 0.42, -1.22, 0.012),
            ),
        ):
            curl(new, [(s * x, y, z, r) for x, y, z, r in lock])


def wisps(new, height):
    for lock in (
        (
            (-0.10, -0.40, height - 0.08, 0.16),
            (-0.02, -0.72, height + 0.02, 0.21),
            (0.20, -0.84, height + 0.14, 0.18),
            (0.42, -0.80, height + 0.26, 0.11),
            (0.56, -0.70, height + 0.34, 0.015),
        ),
        (
            (0.16, -0.20, height - 0.04, 0.18),
            (0.36, -0.44, height + 0.08, 0.22),
            (0.62, -0.50, height + 0.16, 0.18),
            (0.84, -0.42, height + 0.26, 0.10),
            (0.98, -0.32, height + 0.34, 0.015),
        ),
    ):
        curl(new, lock, "Accent")


def cowlick(new, height):
    curl(
        new,
        (
            (0.12, 0.16, height - 0.16, 0.56),
            (0.10, 0.12, height + 0.12, 0.47),
            (0.00, 0.04, height + 0.36, 0.34),
            (-0.16, -0.06, height + 0.54, 0.21),
            (-0.32, -0.14, height + 0.62, 0.10),
            (-0.44, -0.18, height + 0.62, 0.015),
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
    """Tied behind one ear, from where it sticks out."""
    new("Accent").oval((0.92, 0.46, -0.16), (0.17, 0.19, 0.19), 12, 8)
    curl(
        new,
        (
            (0.96, 0.48, -0.16, 0.13),
            (1.18, 0.50, -0.18, 0.31),
            (1.46, 0.48, -0.34, 0.35),
            (1.68, 0.44, -0.62, 0.25),
            (1.78, 0.40, -0.92, 0.02),
        ),
    )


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
    "mane": mane,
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
    """A comb of short tufts down the middle of a shaved head, the front one curled forward."""
    for i, (y, rise) in enumerate(
        ((-0.62, 0.34), (-0.40, 0.42), (-0.16, 0.44), (0.10, 0.40), (0.36, 0.34), (0.60, 0.26))
    ):
        foot = height * (1 - abs(y / 0.95) ** 2.4) ** (1 / 2.4) - 0.10
        lean = -0.26 if i == 0 else 0.10
        new().taper(
            [
                (Vector((0, y, foot)), 0.30),
                (Vector((0, y + 0.02, foot + 0.10 + rise * 0.3)), 0.31),
                (Vector((0, y + 0.4 * lean, foot + 0.10 + rise * 0.7)), 0.22),
                (Vector((0, y + lean, foot + 0.10 + rise)), 0.02),
            ],
            12,
            flat=0.72,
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


def frizz(new, height):
    """A mad crown of tufts round a bald forehead."""
    for degrees, z, rise, out in (
        (66, 0.36, 0.34, 0.56),
        (92, 0.52, 0.62, 0.42),
        (120, 0.50, 0.60, 0.50),
        (150, 0.52, 0.66, 0.46),
        (136, 0.78, 0.60, 0.22),
        (168, 0.74, 0.62, 0.30),
        (76, 0.06, -0.06, 0.60),
        (106, 0.08, 0.08, 0.66),
        (134, 0.02, 0.02, 0.68),
        (164, 0.06, 0.06, 0.66),
    ):
        for s in (-1, 1):
            # The two sides are not quite alike.
            a = math.radians(degrees + (4 if s > 0 else -3))
            r = (1 - (max(0, z) / height) ** 2.4) ** (1 / 2.4) - 0.12
            foot = Vector((s * r * math.sin(a), -r * math.cos(a), z))
            k = 1.0 + 0.12 * s * math.cos(3 * a)
            tip = foot + Vector((s * math.sin(a) * out, -math.cos(a) * out, rise)) * k
            blunt(new, foot, tip, 0.36)
    # One in the middle of the back, where the two sides meet.
    blunt(new, (0.0, 0.84, 0.40), (0.05, 1.40, 0.42), 0.48)
    # Over the bald edge of the crown.
    for x, lean in ((-0.44, -0.16), (0.0, 0.05), (0.42, 0.18)):
        blunt(
            new,
            (x, 0.36, height - 0.22 * abs(x) - 0.14),
            (x + lean, 0.46, height + 0.46 - 0.2 * step(0, 0.5, abs(x))),
            0.32,
        )
