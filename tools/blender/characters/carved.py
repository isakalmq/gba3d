"""Hair carved from one piece, like a vinyl figure's. Dimensions are fractions of head radius.

The hair is a single surface round the head, divided into lobes: broad locks with a groove
between them and an end of their own. Lobes of different widths and lengths keep it from
looking like fluted wood.
"""

import math

from mathutils import Vector

from shapes import signed_pow, step


def carved_hair(part, lobes, height, flare, sweep, lift, bulge, tied=False):
    """Each lobe is (from, to, start, tip, end, peak), in order round the head.

    from and to are longitudes in degrees (0 is the front), start and end are the heights of
    the hairline at the grooves on either side, tip is its lowest point and peak is how far
    across the lobe that sits. flare(longitude) is how far the ends kick out, and
    sweep(longitude) how far round the head a lock leans on its way down. Hair that is tied up
    lies flat against the head along the hairline, with no ends that hang over it.
    """
    crown = height + lift + 0.03
    columns = []
    for a0, a1, start, tip, end, peak in lobes:
        n = max(6, int((a1 - a0) / 5))
        for i in range(n):
            # Closer together at the grooves, where the surface turns the most.
            q = 0.5 - 0.5 * math.cos(math.pi * i / n)
            if q < peak:
                hem = start + (tip - start) * step(0, 1, q / peak) ** 0.8
            else:
                hem = tip + (end - tip) * step(0, 1, (q - peak) / (1 - peak)) ** 1.25
            a = math.radians(a0 + (a1 - a0) * q)
            # A wide lobe swells no more than a narrow one, or it would hide the eyes.
            hill = math.sin(math.pi * q) ** 0.6 * min(1.0, 40 / (a1 - a0))
            columns.append((a, hem, hill))

    def out(a, hill, z, t):
        kick = flare(a) * step(0.25, -0.95, z) ** 1.2 * (0.8 + 0.2 * hill)
        if tied:
            grown = 1 - t**3
            return (lift + bulge * hill * step(0, 0.3, t)) * grown - 0.045 * (1 - grown)
        return lift + bulge * hill * step(0, 0.55, t) + kick

    def point(a, z, puff):
        r = (1 - max(0, z / crown) ** 2.4) ** (1 / 2.4) * (1 + puff)
        return r * math.sin(a), -r * math.cos(a) * 0.98 + 0.02, z

    # Over the crown first, then down each lobe to its own end.
    rows = [[point(a, z * crown, lift) for a, _, _ in columns] for z in (0.998, 0.98, 0.93, 0.85)]
    top = 0.76 * crown
    for i in range(11):
        t = i / 10
        row = []
        for a, hem, hill in columns:
            z = top + (hem - top) * t
            row.append(point(a + sweep(a) * step(0, 1, t), z, out(a, hill, z, t)))
        rows.append(row)
    # Roll the ends under and run back up inside, against the head.
    for rise, k in ((-0.025, 0.72), (0.03, 0.35), (0.16, 0.12), (0.34, 0.02)):
        rows.append(
            [
                point(a + sweep(a), min(top, hem + rise), out(a, hill, hem, 1) * k - 0.03 * (1 - k))
                for a, hem, hill in columns
            ]
        )
    part.surface(rows)


# Haircuts by style name. Lobes are listed from the middle of the forehead round to the back:
# "fringe" runs from temple to temple, "side" is one side and is mirrored for the other.
#   lift     how far the hair stands off the head
#   bulge    how far each lobe swells
#   flare    how far the ends kick out: everywhere, and extra at the sides
#   sweep    degrees that the fringe leans to one side
#   tied     True for hair that is pulled up from the hairline
#   ears     False when the hair covers them
OPEN_FRINGE = [(-72, -40, 0.12, 0.02, 0.60, 0.16), (-40, 40, 0.60, 0.57, 0.60, 0.5), (40, 72, 0.60, 0.02, 0.12, 0.84)]
STRAIGHT_FRINGE = [
    (-74, -36, 0.10, 0.06, 0.14, 0.4),
    (-36, -8, 0.14, 0.08, 0.15, 0.55),
    (-8, 30, 0.15, 0.08, 0.14, 0.5),
    (30, 74, 0.14, 0.06, 0.10, 0.6),
]
PARTED_FRINGE = [(-74, -4, 0.06, 0.04, 0.52, 0.18), (-4, 74, 0.52, 0.04, 0.06, 0.84)]
JAGGED_FRINGE = [
    (-72, -46, 0.12, 0.00, 0.30, 0.4),
    (-46, -16, 0.30, 0.06, 0.34, 0.65),
    (-16, 16, 0.34, 0.03, 0.36, 0.7),
    (16, 44, 0.36, 0.08, 0.28, 0.65),
    (44, 72, 0.28, 0.00, 0.12, 0.6),
]
# Short at the back, clear of the ears.
CROPPED_SIDE = [
    (72, 104, 0.12, -0.03, 0.00, 0.5),
    (104, 138, 0.00, -0.44, -0.42, 0.6),
    (138, 180, -0.42, -0.60, -0.54, 0.5),
]
# Gathered back into tails: it hugs the head down to the nape.
GATHERED_SIDE = [
    (74, 104, 0.06, -0.04, -0.02, 0.5),
    (104, 140, -0.02, -0.52, -0.56, 0.7),
    (140, 180, -0.56, -0.70, -0.66, 0.6),
]

CUTS = {
    # A fringe swept to the left from a parting, and chin-length sides that flare out.
    "flared": dict(
        fringe=[(-74, -34, 0.06, 0.04, 0.46, 0.18), (-34, 8, 0.46, 0.14, 0.32, 0.80), (8, 74, 0.32, 0.04, 0.06, 0.86)],
        side=[
            (74, 104, 0.06, -0.84, -0.46, 0.50),
            (104, 124, -0.46, -0.92, -0.44, 0.55),
            (124, 156, -0.44, -0.80, -0.50, 0.45),
            (156, 180, -0.50, -0.70, -0.54, 0.60),
        ],
        flare=(0.10, 0.40),
        sweep=24,
        ears=False,
    ),
    "bowl": dict(fringe=STRAIGHT_FRINGE, side=CROPPED_SIDE, lift=0.11, bulge=0.08),
    "shaggy": dict(
        fringe=JAGGED_FRINGE,
        side=[
            (72, 102, 0.12, -0.05, 0.00, 0.5),
            (102, 124, 0.00, -0.66, -0.40, 0.55),
            (124, 150, -0.40, -0.78, -0.48, 0.5),
            (150, 180, -0.48, -0.72, -0.62, 0.6),
        ],
        flare=(0.10, 0.10),
        sweep=8,
    ),
    "tousled": dict(
        fringe=JAGGED_FRINGE,
        side=[
            (72, 102, 0.12, -0.08, 0.02, 0.5),
            (102, 128, 0.02, -0.46, -0.20, 0.55),
            (128, 154, -0.20, -0.58, -0.34, 0.5),
            (154, 180, -0.34, -0.60, -0.46, 0.6),
        ],
        lift=0.12,
        bulge=0.13,
        flare=(0.12, 0.10),
        sweep=16,
    ),
    "quiff": dict(fringe=OPEN_FRINGE, side=CROPPED_SIDE, bulge=0.05),
    # Combed back from a widow's peak, with sideburns.
    "slicked": dict(
        fringe=[(-64, -20, 0.20, 0.68, 0.60, 0.6), (-20, 20, 0.60, 0.42, 0.60, 0.5), (20, 64, 0.60, 0.68, 0.20, 0.4)],
        side=[
            (64, 84, 0.20, -0.36, -0.02, 0.5),
            (84, 104, -0.02, -0.03, -0.02, 0.5),
            (104, 140, -0.02, -0.52, -0.52, 0.7),
            (140, 180, -0.52, -0.66, -0.60, 0.5),
        ],
        lift=0.08,
        bulge=0.05,
    ),
    "straight": dict(
        fringe=STRAIGHT_FRINGE,
        side=[
            (74, 100, 0.10, -1.02, -0.90, 0.5),
            (100, 132, -0.90, -1.42, -1.40, 0.7),
            (132, 180, -1.40, -1.50, -1.46, 0.6),
        ],
        lift=0.10,
        bulge=0.05,
        flare=(0.02, 0.04),
        ears=False,
    ),
    "full": dict(
        fringe=STRAIGHT_FRINGE,
        side=[
            (74, 106, 0.10, -0.96, -0.74, 0.5),
            (106, 138, -0.74, -1.18, -0.92, 0.5),
            (138, 180, -0.92, -1.22, -1.06, 0.6),
        ],
        lift=0.18,
        bulge=0.15,
        flare=(0.10, 0.12),
        ears=False,
    ),
    # Shoulder length, with ends that turn up.
    "flipped": dict(
        fringe=JAGGED_FRINGE,
        side=[
            (72, 104, 0.12, -0.94, -0.70, 0.5),
            (104, 134, -0.70, -1.04, -0.74, 0.5),
            (134, 180, -0.74, -0.94, -0.80, 0.5),
        ],
        flare=(0.12, 0.26),
        ears=False,
    ),
    # Short waves that flip out wide beside the face.
    "waved": dict(
        fringe=PARTED_FRINGE,
        side=[
            (74, 106, 0.06, -0.50, -0.26, 0.5),
            (106, 136, -0.26, -0.66, -0.40, 0.5),
            (136, 180, -0.40, -0.74, -0.60, 0.5),
        ],
        lift=0.15,
        bulge=0.13,
        flare=(0.16, 0.62),
        ears=False,
    ),
    "pigtails": dict(fringe=PARTED_FRINGE, side=GATHERED_SIDE, bulge=0.07),
    "loops": dict(fringe=STRAIGHT_FRINGE, side=GATHERED_SIDE, lift=0.11, bulge=0.08),
    "lowtail": dict(fringe=PARTED_FRINGE, side=GATHERED_SIDE, lift=0.11, bulge=0.07),
    "bows": dict(fringe=JAGGED_FRINGE, side=GATHERED_SIDE, bulge=0.07),
    # Short, with every tuft standing straight up.
    "upright": dict(fringe=OPEN_FRINGE, side=CROPPED_SIDE, lift=0.07, bulge=0.06),
    # Long spikes on top, short at the back.
    "spiked": dict(fringe=JAGGED_FRINGE, side=CROPPED_SIDE, lift=0.10, bulge=0.10, flare=(0.05, 0.0)),
    # Long and wavy: most of it is swept across the forehead to one side.
    "sidewave": dict(
        fringe=[(-74, 22, 0.02, -0.10, 0.58, 0.16), (22, 74, 0.58, 0.02, 0.04, 0.82)],
        side=[
            (74, 102, 0.03, -0.96, -0.66, 0.5),
            (102, 128, -0.66, -1.18, -0.80, 0.5),
            (128, 154, -0.80, -1.30, -0.90, 0.5),
            (154, 180, -0.90, -1.34, -1.06, 0.6),
        ],
        lift=0.13,
        bulge=0.13,
        flare=(0.12, 0.30),
        sweep=10,
        ears=False,
    ),
    # Long and straight, half of it tied up at the back with a bow.
    "halfup": dict(
        fringe=[
            (-74, -28, 0.02, -0.02, 0.32, 0.25),
            (-28, 14, 0.32, 0.10, 0.36, 0.42),
            (14, 74, 0.36, -0.02, 0.02, 0.78),
        ],
        side=[
            (74, 104, 0.02, -1.20, -1.04, 0.5),
            (104, 142, -1.04, -1.46, -1.36, 0.5),
            (142, 180, -1.36, -1.52, -1.30, 0.5),
        ],
        lift=0.11,
        bulge=0.09,
        flare=(0.05, 0.20),
        ears=False,
    ),
    # Combed up into a bun on top of the head, tight to the skull and clear of the neck.
    "topbun": dict(
        fringe=[(-70, 0, 0.08, 0.34, 0.60, 0.45), (0, 70, 0.60, 0.34, 0.08, 0.55)],
        side=[
            (70, 98, 0.08, 0.06, 0.02, 0.5),
            (98, 126, 0.02, -0.10, -0.16, 0.5),
            (126, 154, -0.16, -0.24, -0.27, 0.5),
            (154, 180, -0.27, -0.30, -0.30, 0.5),
        ],
        lift=0.07,
        bulge=0.07,
        tied=True,
    ),
    # Short and neat: two broad locks from a parting on one side.
    "neat": dict(
        fringe=[(-72, -16, 0.10, 0.10, 0.48, 0.30), (-16, 72, 0.48, 0.12, 0.10, 0.50)],
        side=CROPPED_SIDE,
        lift=0.10,
        bulge=0.08,
    ),
    # Blown to one side, with points on both sides of the face.
    "windswept": dict(
        fringe=[
            (-72, -30, 0.10, 0.02, 0.36, 0.3),
            (-30, 6, 0.36, 0.04, 0.34, 0.35),
            (6, 40, 0.34, 0.06, 0.28, 0.35),
            (40, 72, 0.28, 0.02, 0.10, 0.4),
        ],
        side=[
            (72, 104, 0.10, -0.28, -0.10, 0.5),
            (104, 140, -0.10, -0.60, -0.42, 0.55),
            (140, 180, -0.42, -0.68, -0.56, 0.6),
        ],
        lift=0.12,
        bulge=0.13,
        flare=(0.10, 0.12),
        sweep=22,
    ),
    # Layered points that stand off the head, and one lock that curls up on top.
    "crested": dict(
        fringe=[(-74, 16, 0.06, 0.00, 0.54, 0.24), (16, 46, 0.54, 0.16, 0.36, 0.55), (46, 74, 0.36, 0.02, 0.08, 0.6)],
        side=[
            (74, 104, 0.08, -0.36, -0.14, 0.5),
            (104, 140, -0.14, -0.62, -0.40, 0.5),
            (140, 180, -0.40, -0.70, -0.56, 0.6),
        ],
        lift=0.12,
        bulge=0.13,
        flare=(0.12, 0.16),
        sweep=12,
    ),
    # Very long and straight, parted in the middle, with two curtains in front of the shoulders.
    "curtain": dict(
        fringe=[(-74, -20, 0.02, -0.06, 0.34, 0.3), (-20, 4, 0.34, 0.14, 0.46, 0.4), (4, 74, 0.46, -0.06, 0.02, 0.76)],
        side=[
            (74, 106, 0.02, -1.46, -1.30, 0.45),
            (106, 142, -1.30, -1.66, -1.56, 0.5),
            (142, 180, -1.56, -1.72, -1.62, 0.5),
        ],
        lift=0.11,
        bulge=0.08,
        flare=(0.06, 0.18),
        ears=False,
    ),
    # Two round bunches beside the face.
    "bunches": dict(fringe=JAGGED_FRINGE, side=GATHERED_SIDE, lift=0.10, bulge=0.08),
    # Parted in the middle and combed out to both sides, with points in front of the ears.
    "parted": dict(
        fringe=[
            (-72, -52, 0.10, -0.02, 0.34, 0.45),
            (-52, -34, 0.34, 0.26, 0.62, 0.35),
            (-34, 0, 0.62, 0.60, 0.70, 0.4),
            (0, 34, 0.70, 0.60, 0.62, 0.6),
            (34, 52, 0.62, 0.26, 0.34, 0.65),
            (52, 72, 0.34, -0.02, 0.10, 0.55),
        ],
        # Short behind the ears, where the mop on top reaches down to the nape.
        side=[(72, 104, 0.12, -0.03, 0.00, 0.5), (104, 140, 0.00, 0.10, 0.20, 0.6), (140, 180, 0.20, 0.18, 0.20, 0.5)],
        lift=0.10,
        bulge=0.08,
    ),
    # Combed back from a peak on the forehead, down to the jaw beside the face.
    "sleek": dict(
        fringe=[
            (-74, -30, 0.06, 0.02, 0.74, 0.12),
            (-30, 0, 0.74, 0.62, 0.66, 0.6),
            (0, 30, 0.66, 0.62, 0.74, 0.4),
            (30, 74, 0.74, 0.02, 0.06, 0.88),
        ],
        side=[
            (74, 106, 0.06, -0.66, -0.52, 0.45),
            (106, 142, -0.52, -0.86, -0.74, 0.5),
            (142, 180, -0.74, -0.92, -0.82, 0.6),
        ],
        lift=0.09,
        bulge=0.09,
        flare=(0.05, 0.16),
        ears=False,
    ),
    # One long lock that falls over half of an eye, and ends that curl up beside the jaw.
    "veil": dict(
        fringe=[(-74, -26, 0.04, -0.02, 0.52, 0.22), (-26, 74, 0.52, -0.24, 0.02, 0.70)],
        side=[
            (74, 106, 0.02, -0.56, -0.40, 0.5),
            (106, 142, -0.40, -0.80, -0.66, 0.5),
            (142, 180, -0.66, -0.86, -0.74, 0.6),
        ],
        lift=0.08,
        bulge=0.10,
        flare=(0.05, 0.14),
        sweep=12,
        ears=False,
    ),
    # Short, with ends that flick out beside the cheeks.
    "flicked": dict(
        fringe=JAGGED_FRINGE,
        side=[
            (72, 104, 0.10, -0.52, -0.34, 0.5),
            (104, 140, -0.34, -0.72, -0.52, 0.5),
            (140, 180, -0.52, -0.74, -0.62, 0.6),
        ],
        lift=0.12,
        bulge=0.11,
        flare=(0.08, 0.16),
        sweep=10,
        ears=False,
    ),
}


def covers_ears(style):
    return style in CUTS and not CUTS[style].get("ears", True)


def cut_hair(style, new, height, covered=False):
    """Everything of a carved haircut: the piece itself, then its tufts, tails and ties.
    A fringe that is covered, by a cloth over the brow, is left out.
    """
    cut = CUTS[style]
    fringe = OPEN_FRINGE if covered else cut["fringe"]
    side = cut["side"]
    other = [(360 - b, 360 - a, end, tip, start, 1 - peak) for a, b, start, tip, end, peak in reversed(side)]
    everywhere, sides = cut.get("flare", (0.0, 0.0))
    lean = math.radians(cut.get("sweep", 0))

    def flare(a):
        return everywhere + sides * math.sin(a) ** 2

    def sweep(a):
        # Only the fringe leans. The sides hang straight.
        a = math.remainder(a, math.tau)
        return lean * math.exp(-((a / math.radians(38)) ** 2))

    lift, bulge = cut.get("lift", 0.09), cut.get("bulge", 0.115)
    if covered:
        lift, bulge = 0.7 * lift, 0.7 * bulge
    carved_hair(new(), fringe + side + other, height, flare, sweep, lift, bulge, cut.get("tied", False))
    if style in EXTRAS:
        EXTRAS[style](new, height)


def tuft(new, foot, tip, width, bend=(0, 0, 0), flat=0.55, material="Hair"):
    """A soft point that grows out of the hair at foot. bend pushes its middle sideways."""
    a, b, c = Vector(foot), Vector(tip), Vector(bend)
    path = []
    for t, w in ((0, 0.8), (0.2, 1), (0.45, 0.88), (0.7, 0.58), (0.9, 0.24), (1, 0.03)):
        path.append((a.lerp(b, t) + c * (4 * t * (1 - t)), width * w))
    out = Vector((a.x, a.y, 0.25 * a.z))
    new(material).taper(path, 10, flat=flat, facing=out)


def bow(new, at, size, material, tails=0.0):
    """Two loops and a knot, facing sideways and back from where it is tied."""
    at = Vector(at)
    out = Vector((at.x, at.y * 0.6, 0)).normalized()
    along = Vector((-out.y, out.x, 0))
    for s in (-1, 1):
        loop = [
            (at + along * (s * size * u) + Vector((0, 0, size * v)), size * w)
            for u, v, w in (
                (0.0, 0, 0.14),
                (0.25, 0.08, 0.34),
                (0.62, 0.20, 0.50),
                (0.92, 0.26, 0.42),
                (1.02, 0.27, 0.16),
            )
        ]
        new(material).taper(loop, 10, flat=0.45, facing=out)
        if tails:
            end = at + along * (s * size * 0.45) + Vector((0, 0, -size * tails))
            tuft(new, at, end, size * 0.20, material=material)
    new(material).oval(at + out * size * 0.12, (size * 0.22, size * 0.22, size * 0.24), 10, 6)


def quiff(new, height):
    """The front rolls up and over to the right, and ends in a point."""
    new().sweep(
        [
            (0.70, -0.50, 0.52, 0.12, 0.16),
            (0.45, -0.72, 0.72, 0.21, 0.22),
            (0.05, -0.76, 0.88, 0.27, 0.27),
            (-0.38, -0.66, 0.98, 0.27, 0.30),
            (-0.72, -0.50, 1.08, 0.20, 0.27),
            (-0.94, -0.38, 1.22, 0.02, 0.05),
        ],
        12,
        flutes=4,
    )


def tousled(new, height):
    for foot, tip, w in (
        ((0.05, -0.30, height), (0.62, -0.42, height + 0.62), 0.27),
        ((0.42, 0.05, height - 0.08), (1.06, -0.02, height + 0.34), 0.27),
        ((-0.35, 0.05, height), (-0.42, 0.10, height + 0.40), 0.25),
        ((-0.72, 0.05, height - 0.35), (-1.24, 0.12, height - 0.16), 0.24),
        ((0.84, 0.18, height - 0.55), (1.40, 0.30, height - 0.55), 0.24),
        ((-0.10, 0.62, height - 0.20), (-0.20, 1.06, height + 0.14), 0.27),
        ((0.35, 0.78, height - 0.55), (0.52, 1.36, height - 0.48), 0.26),
        ((-0.52, 0.72, height - 0.70), (-0.80, 1.26, height - 0.78), 0.25),
    ):
        tuft(new, foot, tip, w, bend=(0, 0, 0.07))


def shaggy(new, height):
    for s in (-1, 1):
        tuft(new, (s * 0.88, 0.12, 0.26), (s * 1.44, 0.10, 0.02), 0.22, bend=(0, 0, 0.09))


def pigtails(new, height):
    for s in (-1, 1):
        new("Accent").oval((s * 1.02, 0.34, -0.30), (0.13, 0.17, 0.17), 10, 6)
        tuft(new, (s * 1.0, 0.36, -0.30), (s * 1.62, 0.40, -0.66), 0.27, bend=(0.0, 0, 0.12), flat=0.9)


def side_bows(new, height):
    for s in (-1, 1):
        bow(new, (s * 1.08, 0.18, 0.12), 0.42, "Accent")
        tuft(new, (s * 0.98, 0.34, 0.02), (s * 1.44, 0.46, -0.58), 0.27, bend=(s * 0.12, 0, 0), flat=0.9)


def loops(new, height):
    """Hair tied back in two big rings."""
    for s in (-1, 1):
        ring = []
        for i in range(16):
            a = math.tau * i / 16
            # Thicker below, where the hair hangs.
            r = 0.215 + 0.045 * math.cos(a)
            centre = Vector((s * (1.10 + 0.31 * math.sin(a)), 0.46 + 0.06 * math.sin(a), -0.44 - 0.33 * math.cos(a)))
            out = Vector((s * math.sin(a), 0.2 * math.sin(a), -math.cos(a))).normalized()
            row = []
            for j in range(9):
                b = math.tau * j / 9
                row.append(centre + out * (r * math.cos(b)) + Vector((0, 1.15 * r * math.sin(b), 0)))
            ring.append(row)
        new().surface(ring, cyclic=True)


def low_tail(new, height):
    """A broad tail tied at the nape, wide enough to show on both sides of the face."""
    rows = []
    for z, w, d, y in (
        (-0.22, 0.20, 0.14, 0.98),
        (-0.32, 0.34, 0.20, 1.06),
        (-0.52, 0.98, 0.30, 0.98),
        (-0.78, 1.26, 0.34, 0.94),
        (-1.00, 1.22, 0.32, 0.94),
        (-1.16, 0.92, 0.24, 0.96),
        (-1.24, 0.40, 0.12, 0.98),
    ):
        row = []
        for i in range(28):
            a = math.tau * i / 28
            k = 1 + 0.05 * math.cos(7 * a) * step(-0.3, -0.8, z)
            u, v = signed_pow(math.sin(a), 0.85), signed_pow(math.cos(a), 0.85)
            row.append((w * k * u, y - d * k * v - 0.20 * u * u * step(-0.3, -0.8, z), z))
        rows.append(row)
    new().surface(rows)
    new("Accent").oval((0, 1.10, -0.22), (0.38, 0.22, 0.13), 14, 8)


def bun_tails(new, height):
    """Two round buns on top, and a long tail in a big bow behind each ear."""
    for s in (-1, 1):
        new().oval((s * 0.70, 0.10, height - 0.10), (0.36, 0.38, 0.34), 14, 8)
        bow(new, (s * 1.06, 0.34, -0.02), 0.52, "Accent")
        new().taper(
            [
                (Vector((s * 1.02, 0.44, -0.02)), 0.14),
                (Vector((s * 1.16, 0.50, -0.24)), 0.26),
                (Vector((s * 1.26, 0.52, -0.58)), 0.29),
                (Vector((s * 1.26, 0.50, -0.94)), 0.24),
                (Vector((s * 1.20, 0.46, -1.24)), 0.13),
                (Vector((s * 1.16, 0.44, -1.38)), 0.02),
            ],
            12,
            flat=0.8,
            facing=(s, 0.3, 0),
        )


def upright(new, height):
    """Tufts that stand straight up, the outer ones leaning out a little."""
    for x, y, rise, w in (
        (-0.62, -0.30, 0.44, 0.38),
        (-0.20, -0.50, 0.56, 0.38),
        (0.24, -0.50, 0.48, 0.38),
        (0.64, -0.30, 0.54, 0.38),
        (-0.56, 0.26, 0.50, 0.42),
        (0.02, 0.12, 0.60, 0.46),
        (0.58, 0.28, 0.46, 0.42),
        (-0.24, 0.62, 0.40, 0.42),
        (0.30, 0.62, 0.46, 0.42),
    ):
        foot = height * (1 - math.hypot(x, y) ** 2.4) ** (1 / 2.4) - 0.14
        blunt(new, (x, y, foot), (x * 1.16, y * 1.12, height + rise), w)


def blunt(new, foot, tip, width):
    """A thick tuft that narrows late, like a brush."""
    a, b = Vector(foot), Vector(tip)
    path = [
        (a.lerp(b, t), width * w) for t, w in ((0, 1), (0.35, 0.94), (0.6, 0.76), (0.8, 0.50), (0.94, 0.24), (1, 0.07))
    ]
    new().taper(path, 10, flat=0.9)


def spiked(new, height):
    """Two tall spikes at the corners, and shorter ones between, behind and beside them."""
    for foot, tip, w in (
        ((-0.50, -0.20, height - 0.16), (-0.98, -0.34, height + 0.42), 0.36),
        ((0.50, -0.20, height - 0.16), (0.98, -0.30, height + 0.46), 0.36),
        ((-0.10, -0.42, height - 0.08), (-0.26, -0.70, height + 0.34), 0.32),
        ((0.20, -0.30, height - 0.04), (0.34, -0.50, height + 0.40), 0.32),
        ((-0.34, 0.34, height - 0.16), (-0.62, 0.70, height + 0.34), 0.42),
        ((0.38, 0.38, height - 0.16), (0.66, 0.78, height + 0.28), 0.42),
        ((-0.82, 0.02, 0.44), (-1.42, 0.06, 0.62), 0.30),
        ((0.82, 0.02, 0.44), (1.42, 0.10, 0.58), 0.30),
        ((-0.56, 0.62, 0.56), (-1.02, 1.12, 0.50), 0.38),
        ((0.56, 0.62, 0.56), (0.98, 1.16, 0.44), 0.38),
        ((0.02, 0.76, 0.62), (0.04, 1.40, 0.46), 0.42),
    ):
        tuft(new, foot, tip, w, bend=(0, 0, 0.05), flat=0.8)


def sidewave(new, height):
    """The ends curl out and up again."""
    for x, y, z, dx, dy, dz, w in (
        (0.94, 0.10, -0.62, 0.78, -0.08, 0.10, 0.27),
        (0.84, 0.50, -0.92, 0.70, 0.24, 0.02, 0.30),
        (0.40, 0.84, -1.04, 0.42, 0.62, -0.04, 0.32),
    ):
        for s, k in ((-1, 0.9), (1, 1.0)):
            tip = (s * (x + dx * k), y + dy * k, z + dz)
            tuft(new, (s * x, y, z), tip, w, bend=(0, 0, -0.20), flat=0.75)


def half_up(new, height):
    bow(new, (0.0, 1.06, 0.66), 0.58, "Accent", tails=0.9)


def top_bun(new, height):
    new().loft(
        [(height + z, r, r) for z, r in ((-0.12, 0.30), (0.0, 0.42), (0.20, 0.52), (0.40, 0.43), (0.51, 0.22))],
        16,
        y=0.30,
    )


def flicked(new, height):
    for s in (-1, 1):
        tuft(new, (s * 0.96, 0.02, -0.16), (s * 1.52, -0.04, -0.12), 0.20, bend=(0, 0, -0.07))
        tuft(new, (s * 0.94, 0.16, -0.42), (s * 1.50, 0.16, -0.44), 0.21, bend=(0, 0, -0.08))


def parted(new, height):
    """A thick mop on top, in two waves with a parting between them, and points behind the ears.
    At the back it runs on in one piece, down to the nape.
    """
    crown = height + 0.27
    # The locks at the back, by longitude. No two are equally wide.
    locks = (104, 146, 208, 256)

    def lock(a):
        """0 in a groove between two locks and 1 in the middle of one."""
        for a0, a1 in zip(locks, locks[1:]):
            if a0 < a < a1:
                return math.sin(math.pi * (a - a0) / (a1 - a0)) ** 0.6
        return 0

    def hem(a):
        # Clear of the forehead, down over the temples, and to the nape behind the ears.
        side = min(a, 360 - a)
        return 0.70 - 0.42 * step(34, 62, side) - step(94, 114, side) * (0.80 + 0.14 * lock(a))

    def behind(a, z):
        """How much thicker it is at the back, to cover the hair below it."""
        side = step(94, 114, min(a, 360 - a))
        return side * (
            0.05 * step(0.8, 0.2, z) + 0.06 * (lock(a) - 0.6) * step(0.5, -0.4, z) - 0.13 * step(0.0, -0.75, z)
        )

    rows = []
    longitudes = [math.tau * i / 60 for i in range(60)]
    for i in range(1, 15):
        row = []
        for a in longitudes:
            turn = math.degrees(a)
            b = math.acos(hem(turn) / crown) * i / 14
            z = crown * math.cos(b)
            r = 1.17 * (1 - max(0, z / crown) ** 2.8) ** (1 / 2.8) * (1 + behind(turn, z))
            x, y = r * signed_pow(math.sin(a), 0.86), -0.97 * r * signed_pow(math.cos(a), 0.86) + 0.02
            split = math.exp(-((x / 0.13) ** 2)) * step(0.75, -0.35, y)
            wave = math.exp(-(((abs(x) - 0.52) / 0.34) ** 2)) * step(0.55, 1.05, z)
            row.append((x, y * (1 - 0.13 * split) - 0.05 * wave * step(0.2, -0.8, y), z - 0.17 * split + 0.10 * wave))
        rows.append(row)
    # Roll the edge under.
    for puff, rise in ((0.95, -0.04), (0.88, 0.02), (0.84, 0.14)):
        rows.append([(x * puff, y * puff, z + rise) for x, y, z in rows[13]])
    new().surface(rows)
    for s in (-1, 1):
        tuft(new, (s * 0.90, 0.16, -0.12), (s * 1.50, 0.12, -0.20), 0.20, bend=(0, 0, -0.05))
        tuft(new, (s * 0.84, 0.26, -0.34), (s * 1.36, 0.24, -0.46), 0.19, bend=(0, 0, -0.05))


def sleek(new, height):
    """The ends turn out at the jaw."""
    for s in (-1, 1):
        tuft(new, (s * 0.96, -0.10, -0.36), (s * 1.46, -0.22, -0.66), 0.22, bend=(0, 0, -0.10))
        tuft(new, (s * 0.90, 0.24, -0.52), (s * 1.40, 0.24, -0.86), 0.25, bend=(0, 0, -0.10))


def veil(new, height):
    """A curl on each side that turns up at its end, over a shorter one."""
    for s in (-1, 1):
        new().taper(
            [
                (Vector((s * 0.98, -0.16, -0.14)), 0.12),
                (Vector((s * 1.12, -0.22, -0.40)), 0.17),
                (Vector((s * 1.30, -0.26, -0.54)), 0.15),
                (Vector((s * 1.50, -0.28, -0.50)), 0.09),
                (Vector((s * 1.60, -0.28, -0.36)), 0.015),
            ],
            10,
            flat=0.8,
        )
        tuft(new, (s * 0.92, 0.22, -0.46), (s * 1.40, 0.24, -0.74), 0.23, bend=(0, 0, -0.12))


def windswept(new, height):
    """Long points that all lean the same way."""
    for foot, tip, w in (
        ((-0.10, -0.34, height - 0.06), (-0.84, -0.52, height + 0.24), 0.34),
        ((0.44, -0.16, height - 0.12), (-0.02, -0.24, height + 0.34), 0.34),
        ((0.05, 0.38, height - 0.10), (-0.60, 0.52, height + 0.28), 0.38),
        ((0.62, 0.44, 0.62), (0.98, 0.72, height + 0.04), 0.34),
        ((-0.84, -0.02, 0.26), (-1.52, -0.10, 0.20), 0.30),
        ((-0.86, 0.20, -0.06), (-1.42, 0.24, -0.26), 0.27),
        ((0.86, 0.02, 0.10), (1.50, 0.06, -0.06), 0.30),
        ((0.56, 0.70, 0.34), (0.94, 1.08, -0.26), 0.40),
        ((-0.44, 0.80, 0.40), (-0.92, 1.12, -0.16), 0.40),
        ((0.10, 0.84, 0.30), (-0.14, 1.28, -0.30), 0.42),
    ):
        tuft(new, foot, tip, w, bend=(0, 0, 0.08), flat=0.8)


def crested(new, height):
    new().taper(
        [
            (Vector((0.16, -0.10, height - 0.12)), 0.42),
            (Vector((0.00, -0.18, height + 0.20)), 0.35),
            (Vector((-0.26, -0.26, height + 0.44)), 0.24),
            (Vector((-0.54, -0.32, height + 0.56)), 0.12),
            (Vector((-0.76, -0.36, height + 0.54)), 0.015),
        ],
        12,
        flat=0.7,
    )
    for foot, tip, w in (
        ((0.36, -0.10, height - 0.10), (0.92, -0.20, height + 0.16), 0.32),
        ((0.10, 0.46, height - 0.16), (0.26, 0.98, height + 0.16), 0.38),
        ((-0.40, 0.36, height - 0.14), (-0.88, 0.66, height + 0.10), 0.34),
        ((-0.86, 0.02, 0.22), (-1.50, 0.00, 0.10), 0.29),
        ((0.86, 0.02, 0.22), (1.52, 0.02, 0.12), 0.29),
        ((-0.84, 0.22, -0.12), (-1.36, 0.28, -0.40), 0.27),
        ((0.84, 0.22, -0.12), (1.38, 0.28, -0.38), 0.27),
        ((0.46, 0.76, 0.40), (0.84, 1.12, -0.20), 0.40),
        ((-0.46, 0.76, 0.40), (-0.86, 1.12, -0.22), 0.40),
        ((0.0, 0.86, 0.28), (0.04, 1.28, -0.34), 0.42),
    ):
        tuft(new, foot, tip, w, bend=(0, 0, 0.07), flat=0.8)


def curtain(new, height):
    for s in (-1, 1):
        new().taper(
            [
                (Vector((s * 0.84, -0.26, 0.12)), 0.16),
                (Vector((s * 1.00, -0.34, -0.30)), 0.25),
                (Vector((s * 1.02, -0.42, -0.80)), 0.27),
                (Vector((s * 0.96, -0.46, -1.24)), 0.22),
                (Vector((s * 0.90, -0.46, -1.52)), 0.10),
                (Vector((s * 0.87, -0.46, -1.62)), 0.02),
            ],
            12,
            flat=0.62,
            facing=(s * 0.7, -0.7, 0),
        )


def bunches(new, height):
    for s in (-1, 1):
        new("Accent").oval((s * 0.96, 0.24, 0.24), (0.17, 0.21, 0.20), 12, 8)
        profile = [
            (z, w, w * 0.92, s * x, 0.22)
            for z, w, x in (
                (0.40, 0.16, 1.10),
                (0.33, 0.28, 1.16),
                (0.12, 0.38, 1.26),
                (-0.10, 0.38, 1.28),
                (-0.30, 0.28, 1.20),
                (-0.44, 0.15, 1.10),
                (-0.52, 0.03, 1.02),
            )
        ]
        new().loft(profile, 16)


def side_locks(new, height):
    """Long hair that shows only where it falls out of a hood, on both sides of the face."""
    # (across, back, height, radius), the long lock first and then a shorter one in front of it.
    long = (
        (0.90, -0.28, 0.30, 0.08),
        (0.94, -0.28, -0.10, 0.17),
        (0.90, -0.20, -0.60, 0.25),
        (0.86, -0.16, -1.00, 0.30),
        (0.89, -0.17, -1.35, 0.29),
        (0.93, -0.18, -1.66, 0.18),
        (0.95, -0.18, -1.84, 0.03),
    )
    short = (
        (0.86, -0.46, 0.20, 0.06),
        (0.87, -0.48, -0.20, 0.13),
        (0.82, -0.46, -0.65, 0.19),
        (0.78, -0.46, -1.00, 0.20),
        (0.78, -0.47, -1.26, 0.13),
        (0.80, -0.48, -1.42, 0.02),
    )
    for s in (-1, 1):
        for lock in (long, short):
            new().taper([(Vector((s * x, y, z)), r) for x, y, z, r in lock], 14, flat=0.8, facing=(s, 0, 0))


EXTRAS = {
    "parted": parted,
    "sleek": sleek,
    "veil": veil,
    "windswept": windswept,
    "crested": crested,
    "curtain": curtain,
    "bunches": bunches,
    "upright": upright,
    "spiked": spiked,
    "sidewave": sidewave,
    "halfup": half_up,
    "topbun": top_bun,
    "flicked": flicked,
    "quiff": quiff,
    "tousled": tousled,
    "shaggy": shaggy,
    "pigtails": pigtails,
    "bows": side_bows,
    "loops": loops,
    "lowtail": low_tail,
    "buntails": bun_tails,
}
CUTS["buntails"] = dict(fringe=PARTED_FRINGE, side=GATHERED_SIDE, bulge=0.07)


def tonsure(new, height):
    """Bald on top: a fringe of hair from temple to temple round the back."""
    rows = []
    for t, out in ((0, -0.03), (0.0, 0.05), (0.14, 0.13), (0.5, 0.17), (0.86, 0.14), (1, 0.06), (1, -0.03)):
        row = []
        for i in range(29):
            a = math.radians(54 + 252 * i / 28)
            back = step(100, 125, 180 - abs(180 - math.degrees(a)))
            # Clear of the ears, down to the nape, and higher at the back of the crown.
            hem = 0.0 - 0.56 * back
            top = 0.62 - 0.04 * back
            # Round off the two ends at the temples.
            q = min(1, 0.02 + min(i, 28 - i) / 6)
            ends = math.sqrt(1 - (1 - q) ** 2)
            middle = 0.24 if back < 0.5 else (top + hem) / 2
            top, hem = middle + (top - middle) * ends, middle + (hem - middle) * ends
            z = top + (hem - top) * t
            r = (1 - max(0, z / height) ** 2.4) ** (1 / 2.4) + out * ends
            row.append((r * math.sin(a), 0.02 - r * 0.98 * math.cos(a), z))
        rows.append(row)
    # Close the strip into a tube: down the outside and up the inside.
    new().surface([[row[i] for row in rows] for i in range(29)])
