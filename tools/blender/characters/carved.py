"""Hair carved from one piece, like a vinyl figure's. Dimensions are fractions of head radius.

The hair is a single surface round the head, divided into lobes: broad locks with a groove
between them and an end of their own. Lobes of different widths and lengths keep it from
looking like fluted wood.
"""

import math

from shapes import step


def carved_hair(part, lobes, height, flare, sweep, lift=0.09, bulge=0.115):
    """Each lobe is (from, to, start, tip, end, peak), in order round the head.

    from and to are longitudes in degrees (0 is the front), start and end are the heights of
    the hairline at the grooves on either side, tip is its lowest point and peak is how far
    across the lobe that sits. flare(longitude) is how far the ends kick out, and
    sweep(longitude) how far round the head a lock leans on its way down.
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


def flared_hair(part, height):
    """A fringe swept to the left from a parting, and chin-length sides that flare out."""
    fringe = [
        (-74, -34, 0.06, 0.04, 0.46, 0.18),
        (-34, 8, 0.46, 0.14, 0.32, 0.80),
        (8, 74, 0.32, 0.04, 0.06, 0.86),
    ]
    side = [
        (74, 104, 0.06, -0.84, -0.46, 0.50),
        (104, 124, -0.46, -0.92, -0.44, 0.55),
        (124, 156, -0.44, -0.80, -0.50, 0.45),
        (156, 180, -0.50, -0.70, -0.54, 0.60),
    ]
    other = [(360 - b, 360 - a, end, tip, start, 1 - peak) for a, b, start, tip, end, peak in reversed(side)]

    def flare(a):
        return 0.10 + 0.40 * math.sin(a) ** 2

    def sweep(a):
        # Only the fringe leans. The sides hang straight.
        a = math.remainder(a, math.tau)
        return math.radians(24) * math.exp(-((a / math.radians(38)) ** 2))

    carved_hair(part, fringe + side + other, height, flare, sweep)
