"""Hair carved from one piece, like a vinyl figure's. Dimensions are fractions of head radius.

The hair is a single surface round the head, divided into lobes: broad locks with a groove
between them and an end of their own. Lobes of different widths and lengths keep it from
looking like fluted wood.
"""

import math

from mathutils import Vector

from crops import CROPS
from locks import (
    CROPPED_SIDE,
    GATHERED_SIDE,
    JAGGED_FRINGE,
    OPEN_FRINGE,
    PARTED_FRINGE,
    STRAIGHT_FRINGE,
    bow,
    tuft,
)
from shapes import signed_pow, step
from spikes import SPIKES, spike
from updos import MORE_CUTS, MORE_EXTRAS


def at_back(a):
    """1 at the back of the head and 0 in front of the ears, by longitude."""
    return step(0.1, -0.45, math.cos(a))


def carved_hair(part, lobes, height, flare, sweep, lift, bulge, tied=False, roll=None, crown=None, wave=0.0, cap=False):
    """Each lobe is (from, to, start, tip, end, peak), in order round the head.

    from and to are longitudes in degrees (0 is the front), start and end are the heights of
    the hairline at the grooves on either side, tip is its lowest point and peak is how far
    across the lobe that sits. flare(longitude) is how far the ends kick out, and
    sweep(longitude) how far round the head a lock leans on its way down. Hair that is tied up
    lies flat against the head along the hairline, with no ends that hang over it. roll is
    (height, above, tuck, out(longitude)): the hair widens to there from that far above, and
    curves back in by tuck on its way down to the neck.

    crown says how the locks leave the top of the head (CROWN). wave is how much they curl.
    Under a cap the hair lies flat, and is itself again below its edge.
    """
    crown = {**CROWN, **(crown or {})}
    flat = 0.15 if cap else 1.0  # how much of its volume it keeps on top
    top = height + lift * flat + 0.03
    square = 2.7 if roll else 2.4  # hair that widens is broader over the crown too
    line_x, line_front, line_back = crown["line"]
    parted = line_back - line_front > 0.1
    columns = []
    for lobe, (a0, a1, start, tip, end, peak) in enumerate(lobes):
        n = max(6, int((a1 - a0) / 5))
        # Locks overlap away from a parting, and at the back away from its middle: both halves are
        # alike there. A fringe without a parting overlaps one way.
        middle = (a0 + a1) / 2 % 360
        fringe = middle < 76 or middle > 284
        lap = crown["lap"] * (-1 if middle > 180 and (parted or not fringe) else 1)
        for i in range(n):
            # Closer together at the grooves, where the surface turns the most.
            q = 0.5 - 0.5 * math.cos(math.pi * i / n)
            if q < peak:
                hem = start + (tip - start) * step(0, 1, q / peak) ** 0.8
            else:
                hem = tip + (end - tip) * step(0, 1, (q - peak) / (1 - peak)) ** 1.25
            a = math.radians(a0 + (a1 - a0) * q)
            high = q ** (1 / (1 + lap)) if lap >= 0 else 1 - (1 - q) ** (1 / (1 - lap))
            # A wide lobe swells no more than a narrow one, or it would hide the eyes.
            hill = math.sin(math.pi * min(1.0, high)) ** 0.6 * min(1.0, 40 / (a1 - a0))
            # At the back the hair is one even sheet down from the crown, with shallow grooves.
            back = at_back(a)
            hill = 1 - (1 - hill) * (1 - (1 - crown["behind"]) * back)
            # Not every groove reaches the top of the head, or it would look like a peeled orange.
            reach = REACH[(lobe + (q > 0.5)) % len(lobes) % len(REACH)]
            columns.append((a, hem, hill, 1 - (1 - hill) * reach * (1 - back), lobe))

    def widened(a, z):
        middle, above, tuck, thick = roll
        if z > middle:
            return thick(a) * max(0, 1 - ((z - middle) / above) ** 2) ** 0.6
        return thick(a) - (thick(a) + tuck) * step(middle, -1.05, z) ** 1.4

    def crest(a):
        """How much of the swell reaches the crown: all of it at the back, or a ledge shows there."""
        return crown["groove"] + (1 - crown["groove"]) * at_back(a)

    def swell(a, hill, high, t):
        """The grooves run up to the crown, shallower there than near the ends."""
        low = step(0, 0.55, t)
        return (high + (hill - high) * low) * (crest(a) + (1 - crest(a)) * low)

    def out(a, hill, high, lobe, z, t):
        kick = flare(a) * step(0.25, -0.95, z) ** 1.2 * (0.8 + 0.2 * hill)
        if tied:
            grown = 1 - t**3
            return (lift + bulge * swell(a, hill, high, 1.8 * t)) * grown - 0.045 * (1 - grown)
        if roll:
            kick += widened(a, z)
        if wave:
            # Every lock has curls of its own, one below the other.
            kick += wave * math.sin(5.2 * z + 2.4 * lobe) * step(0, 0.4, t) * (0.4 + 0.6 * hill)
        free = flat + (1 - flat) * step(0.42, 0.08, z)
        return (lift + bulge * swell(a, hill, high, t)) * free + kick

    def point(a, z, puff):
        r = (1 - max(0, z / top) ** square) ** (1 / square) * (1 + puff)
        return r * math.sin(a), -r * math.cos(a) * 0.98 + 0.02, z

    def over(a, hill, ring):
        """On top of the head. Every lock starts from the line on the crown."""
        z = ring * top
        # At the back it swells outwards alone, as further down, so that no edge shows round the head.
        back = at_back(a)
        puff = (lift + back * bulge * hill) * flat + (widened(a, z) * 0.85 if roll else 0)
        r = (1 - ring**square) ** (1 / square)
        far = r / (1 - 0.76**square) ** (1 / square)
        near = (1 - far) ** 1.1
        x, y, _ = point(a, z, puff)
        x += near * line_x
        y += near * (0.5 * (line_front + line_back) - 0.5 * (line_back - line_front) * math.cos(a))
        rho = min(0.999, math.hypot(x, (y - 0.02) / 0.98) / (1 + puff))
        z = top * (1 - rho**square) ** (1 / square)
        # Swell along the normal, which leans out as the dome curves down.
        rise = flat * bulge * hill * crest(a) * (1 - back) * step(0.12, 0.75, far) - crown["dip"] * (
            1 - step(0, 0.45, far)
        )
        n = Vector((x * rho, y * rho, max(0.15, 1 - rho**2))).normalized()
        return Vector((x, y, z)) + n * rise

    # Over the crown first, then down each lobe to its own end.
    rows = [
        [over(a, high, ring) for a, _, _, high, _ in columns]
        for ring in (0.9993, 0.995, 0.98, 0.955, 0.915, 0.855, 0.79)
    ]
    edge = 0.74 * top
    steps = 22 if roll else 12
    for i in range(steps + 1):
        t = i / steps
        row = []
        for a, hem, hill, high, lobe in columns:
            z = edge + (hem - edge) * t
            row.append(point(a + sweep(a) * step(0, 1, t), z, out(a, hill, high, lobe, z, t)))
        rows.append(row)

    # Roll the ends under and run back up inside, against the head.
    def inside(end, k):
        # Under ends that curve in, there is no room but closer to the neck.
        return end - 0.26 * (1 - k) if roll else end * k - 0.03 * (1 - k)

    for rise, k in ((-0.025, 0.72), (0.03, 0.35), (0.16, 0.12), (0.34, 0.02)):
        rows.append(
            [
                point(a + sweep(a), min(edge, hem + rise), inside(out(a, hill, high, lobe, hem, 1), k))
                for a, hem, hill, high, lobe in columns
            ]
        )
    part.surface(rows)


# How locks leave the top of the head. They start from a line on the crown, from front to back:
# a parting, or hardly more than a point.
#   line    (across, front end, back end) of it
#   dip     how deep it lies
#   groove  how much of the lobes' swell reaches the crown
#   lap     how much each lock lies over the next one
#   behind  how deep the grooves at the back are, compared with the front
# How far up each groove goes, in turn.
REACH = (0.7, 0.1, 0.55, 0.0, 0.4)
CROWN = {"line": (0.0, 0.16, 0.22), "dip": 0.02, "groove": 0.55, "lap": 0.5, "behind": 0.5}


# Haircuts by style name. Lobes are listed from the middle of the forehead round to the back:
# "fringe" runs from temple to temple, "side" is one side and is mirrored for the other.
#   lift     how far the hair stands off the head
#   bulge    how far each lobe swells
#   flare    how far the ends kick out: everywhere, and extra at the sides
#   sweep    degrees that the fringe leans to one side
#   roll     a full, round shape: the height where it is widest, how far above that it starts to
#            widen, how far its ends curve back in, and how far it stands out at the sides and
#            at the back
#   crown    how the locks leave the top of the head, where it isn't as in CROWN
#   wave     how much the locks curl on their way down
#   over     a second, shorter piece over the first: a fringe and side of its own, and what differs
#   tied     True for hair that is pulled up from the hairline
#   ears     False when the hair covers them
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
    "straight": dict(
        fringe=STRAIGHT_FRINGE,
        side=[
            (74, 100, 0.10, -1.02, -0.90, 0.5),
            (100, 124, -0.90, -1.36, -1.22, 0.6),
            (124, 152, -1.22, -1.56, -1.34, 0.5),
            (152, 180, -1.34, -1.54, -1.44, 0.6),
        ],
        lift=0.10,
        bulge=0.09,
        flare=(0.02, 0.04),
        ears=False,
    ),
    "full": dict(
        # Clear of the eyes.
        fringe=[
            (-74, -38, 0.10, 0.16, 0.30, 0.4),
            (-38, -8, 0.30, 0.22, 0.31, 0.55),
            (-8, 32, 0.31, 0.21, 0.30, 0.5),
            (32, 74, 0.30, 0.16, 0.10, 0.6),
        ],
        side=[
            (74, 100, 0.10, -0.96, -0.70, 0.5),
            (100, 124, -0.70, -1.24, -0.86, 0.5),
            (124, 150, -0.86, -1.12, -0.90, 0.5),
            (150, 180, -0.90, -1.36, -1.04, 0.6),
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
            (106, 130, -0.26, -0.66, -0.38, 0.5),
            (130, 154, -0.38, -0.80, -0.46, 0.5),
            (154, 180, -0.46, -0.72, -0.60, 0.6),
        ],
        lift=0.15,
        bulge=0.13,
        flare=(0.16, 0.62),
        ears=False,
    ),
    "pigtails": dict(
        fringe=[(-74, -4, 0.06, 0.02, 0.40, 0.20), (-4, 74, 0.40, 0.02, 0.06, 0.82)], side=GATHERED_SIDE, bulge=0.07
    ),
    # Swept over from a parting and tied in two tails (hair.hair_parts).
    "sweptails": dict(
        fringe=[(-74, -30, 0.04, 0.02, 0.60, 0.24), (-30, 36, 0.60, 0.18, 0.28, 0.66), (36, 74, 0.28, 0.00, 0.04, 0.6)],
        side=GATHERED_SIDE,
        lift=0.10,
        bulge=0.11,
        sweep=12,
        crown={"line": (-0.24, -0.50, 0.10), "dip": 0.05, "behind": 0.0},
    ),
    "loops": dict(fringe=STRAIGHT_FRINGE, side=GATHERED_SIDE, lift=0.11, bulge=0.08),
    "lowtail": dict(fringe=PARTED_FRINGE, side=GATHERED_SIDE, lift=0.11, bulge=0.07),
    "bows": dict(fringe=JAGGED_FRINGE, side=GATHERED_SIDE, bulge=0.07),
    # Short, with every tuft standing straight up.
    "upright": dict(fringe=OPEN_FRINGE, side=CROPPED_SIDE, lift=0.07, bulge=0.06),
    # Long spikes on top, short at the back.
    "spiked": dict(fringe=JAGGED_FRINGE, side=CROPPED_SIDE, lift=0.10, bulge=0.10, flare=(0.05, 0.0)),
    # Long and wavy: most of it is swept across the forehead to one side.
    "sidewave": dict(
        fringe=[(-74, 22, 0.04, 0.10, 0.60, 0.16), (22, 74, 0.60, 0.06, 0.04, 0.82)],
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


def layer(new, height, cut, fringe, covered=False, cap=False):
    """One carved piece, from the crown to its hem."""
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

    roll = None
    if "roll" in cut:
        middle, above, tuck, beside, behind = cut["roll"]

        def thick(a):
            # Nothing over the forehead, where it would hide the eyes.
            begun = step(0.95, 0.10, math.cos(a))
            return (behind + (beside - behind) * step(-0.95, -0.1, math.cos(a))) * begun

        roll = middle, above, tuck, thick
    lift, bulge = cut.get("lift", 0.09), cut.get("bulge", 0.115)
    if covered:
        lift, bulge = 0.7 * lift, 0.7 * bulge
    tied, crown = cut.get("tied", False), cut.get("crown")
    wave = cut.get("wave", 0.0)
    carved_hair(new(), fringe + side + other, height, flare, sweep, lift, bulge, tied, roll, crown, wave, cap)


def cut_hair(style, new, height, covered=False, hatted=False):
    """Everything of a carved haircut: the piece itself, then its tufts, tails and ties.
    A fringe that is covered, by a cloth over the brow, is left out. Under any hat that sits on
    the hair (hatted) there is no room for a second layer.
    """
    cut = CUTS[style]
    layer(new, height, cut, OPEN_FRINGE if covered else cut["fringe"], covered, hatted and not covered)
    if "over" in cut and not hatted:
        # Shorter hair on top of it, that lies over its roots.
        layer(new, height, {**cut, **cut["over"]}, cut["over"]["fringe"])
    if style in EXTRAS:
        EXTRAS[style](new, height)


def quiff(new, height):
    """The fringe itself stands up from the forehead, in locks that bend over to one side."""
    for x, y, z, tip, width in (
        (0.52, -0.62, 0.60, (0.14, -0.62, height + 0.34), 0.40),
        (-0.50, -0.62, 0.60, (-0.92, -0.62, height + 0.18), 0.38),
        (0.22, -0.74, 0.62, (-0.26, -0.74, height + 0.44), 0.44),
        (-0.18, -0.76, 0.62, (-0.72, -0.72, height + 0.42), 0.44),
        (0.18, -0.30, height - 0.10, (-0.40, -0.20, height + 0.36), 0.42),
    ):
        spike(new, (x, y, z), tip, width, swell=0.16)


def pigtails(new, height):
    for s in (-1, 1):
        new("Accent").oval((s * 1.02, 0.34, -0.30), (0.13, 0.17, 0.17), 10, 6)
        tail = (
            (1.00, 0.36, -0.27, 0.13),
            (1.22, 0.38, -0.30, 0.29),
            (1.42, 0.40, -0.50, 0.37),
            (1.46, 0.40, -0.78, 0.33),
            (1.37, 0.38, -1.02, 0.19),
            (1.32, 0.37, -1.14, 0.02),
        )
        new().taper([(Vector((s * x, y, z)), r) for x, y, z, r in tail], 14, flat=0.9)


def side_bows(new, height):
    for s in (-1, 1):
        bow(new, (s * 1.10, 0.10, 0.20), 0.62, "Accent")
        tuft(new, (s * 0.98, 0.34, 0.06), (s * 1.44, 0.46, -0.66), 0.34, bend=(s * 0.14, 0, 0), flat=0.9)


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


def full_tail(new, path):
    """A broad tail behind the head, of five locks with grooves between them. path has its
    (back, height, half width, half thickness) from the tie to the ends.
    """
    rows = []
    for i, (y, z, w, d) in enumerate(path):
        (y0, z0, *_), (y1, z1, *_) = path[max(0, i - 1)], path[min(len(path) - 1, i + 1)]
        away = Vector((0, z0 - z1, y1 - y0)).normalized()
        row = []
        for j in range(48):
            a = math.tau * j / 48
            k = 1 + 0.12 * (abs(math.cos(2.5 * a)) ** 0.6 - 0.7) * min(1, i / 3)
            row.append(Vector((w * k * math.sin(a), y, z)) + away * (d * k * math.cos(a)))
        rows.append(row)
    new().surface(rows)


def high_tail(new, height):
    """Tied high at the back with a ribbon. It springs up from the knot and falls to the shoulders."""
    path = (
        (0.66, 0.80, 0.16, 0.16),
        (0.84, 0.98, 0.20, 0.20),
        (1.04, 1.14, 0.34, 0.30),
        (1.32, 1.14, 0.46, 0.38),
        (1.56, 0.90, 0.52, 0.40),
        (1.66, 0.52, 0.52, 0.38),
        (1.64, 0.10, 0.44, 0.32),
        (1.56, -0.28, 0.30, 0.22),
        (1.52, -0.56, 0.12, 0.10),
        (1.52, -0.66, 0.02, 0.02),
    )
    full_tail(new, path)
    tie = ((0.72, 0.86, 0.20), (0.77, 0.91, 0.31), (0.85, 0.99, 0.33), (0.91, 1.05, 0.30), (0.95, 1.09, 0.20))
    new("Accent").taper([(Vector((0, y, z)), r) for y, z, r in tie], 16, facing=(0, -1, 1))
    bow(new, (0.0, 0.72, height + 0.16), 0.50, "Accent", facing=(0, -1, 0))


def low_tail(new, height):
    """One full tail, tied low behind the head. It stands out far enough to show from above."""
    path = (
        (0.98, 0.16, 0.18, 0.16),
        (1.16, 0.14, 0.30, 0.26),
        (1.36, 0.04, 0.60, 0.40),
        (1.54, -0.18, 0.90, 0.48),
        (1.62, -0.48, 1.02, 0.50),
        (1.58, -0.80, 0.98, 0.46),
        (1.48, -1.08, 0.76, 0.36),
        (1.38, -1.30, 0.42, 0.22),
        (1.32, -1.42, 0.10, 0.06),
    )
    full_tail(new, path)
    tie = [
        (Vector((0, y, z)), r)
        for y, z, r in (
            (0.98, 0.17, 0.24),
            (1.04, 0.17, 0.36),
            (1.14, 0.15, 0.40),
            (1.22, 0.13, 0.36),
            (1.26, 0.12, 0.24),
        )
    ]
    new("Accent").taper(tie, 18, facing=(0, 0, 1))


def bun_tails(new, height):
    """Two round buns on top, and a long tail in a big bow behind each ear."""
    for s in (-1, 1):
        new().oval((s * 0.70, 0.10, height - 0.10), (0.36, 0.38, 0.34), 14, 8)
        bow(new, (s * 1.14, 0.20, -0.02), 0.66, "Accent", facing=(s * 0.55, -0.84, 0))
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
    bow(new, (0.0, 1.14, 0.48), 0.58, "Accent", tails=0.9)


def top_bun(new, height):
    new().loft(
        [(height + z, r, r) for z, r in ((-0.12, 0.30), (0.0, 0.42), (0.20, 0.52), (0.40, 0.43), (0.51, 0.22))],
        16,
        y=0.30,
    )


def flicked(new, height):
    """The side locks themselves turn out at their ends."""
    for s in (-1, 1):
        for lock in (
            (
                (0.92, -0.06, 0.40, 0.16),
                (1.00, -0.04, 0.10, 0.28),
                (1.08, -0.04, -0.14, 0.26),
                (1.24, -0.06, -0.28, 0.18),
                (1.42, -0.08, -0.30, 0.09),
                (1.54, -0.10, -0.24, 0.012),
            ),
            (
                (0.90, 0.28, 0.20, 0.16),
                (0.98, 0.26, -0.18, 0.30),
                (1.06, 0.26, -0.44, 0.28),
                (1.22, 0.26, -0.60, 0.19),
                (1.38, 0.28, -0.63, 0.10),
                (1.50, 0.30, -0.58, 0.012),
            ),
        ):
            new().taper([(Vector((s * x, y, z)), r) for x, y, z, r in lock], 12, flat=0.75, facing=(s, 0, 0.6))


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
            0.05 * step(0.8, 0.2, z) + 0.11 * (lock(a) - 0.6) * step(1.0, 0.1, z) - 0.13 * step(0.0, -0.75, z)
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
        # Broad, and lying over the hair: thin ones look like thorns.
        tuft(new, (s * 0.92, 0.18, 0.06), (s * 1.34, 0.30, -0.36), 0.30, bend=(s * 0.12, 0, 0.02))
        tuft(new, (s * 0.84, 0.34, -0.16), (s * 1.16, 0.48, -0.62), 0.28, bend=(s * 0.10, 0, 0))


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
    """A full bunch beside each ear, tied with a ribbon."""
    for s in (-1, 1):
        bow(new, (s * 1.16, 0.02, 0.16), 0.40, "Accent")
        for lock in (
            (
                (0.98, 0.26, 0.24, 0.16),
                (1.22, 0.26, 0.22, 0.34),
                (1.42, 0.26, -0.02, 0.42),
                (1.44, 0.24, -0.32, 0.36),
                (1.36, 0.22, -0.58, 0.20),
                (1.42, 0.20, -0.74, 0.02),
            ),
            (
                (1.00, 0.36, 0.16, 0.14),
                (1.16, 0.48, 0.02, 0.32),
                (1.24, 0.54, -0.28, 0.34),
                (1.14, 0.52, -0.58, 0.20),
                (1.10, 0.52, -0.76, 0.02),
            ),
        ):
            new().taper([(Vector((s * x, y, z)), r) for x, y, z, r in lock], 14, flat=0.9)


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
    "curtain": curtain,
    "bunches": bunches,
    "sidewave": sidewave,
    "halfup": half_up,
    "topbun": top_bun,
    "flicked": flicked,
    "quiff": quiff,
    "pigtails": pigtails,
    "bows": side_bows,
    "loops": loops,
    "lowtail": low_tail,
    "ponytail": high_tail,
    "buntails": bun_tails,
}
CUTS["buntails"] = dict(fringe=PARTED_FRINGE, side=GATHERED_SIDE, bulge=0.07)
CUTS.update(CROPS)
CUTS.update(MORE_CUTS)
EXTRAS.update(MORE_EXTRAS)
EXTRAS.update(SPIKES)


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
