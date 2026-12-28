"""Caps, bandanas and hats worn over the hair. Dimensions are fractions of head radius."""

import math

from mathutils import Vector

from shapes import angles, step


class Cap:
    """A cloth cap over the skull, with a band between two sloping edges.

    low(v) and high(v) give the band's edges by direction: v is -1 at the front, 1 at the
    back. The crown and the band are one surface, so the band can't float off the cloth.
    """

    def __init__(self, width, depth, crown, low, high, slouch=0.0, points=()):
        self.width, self.depth, self.crown = width, depth, crown
        self.low, self.high, self.slouch = low, high, slouch
        # Soft points drawn out of the cloth: (longitude, height, pull, radius).
        self.pulls = [(self.point(a, z), Vector(pull), r) for a, z, pull, r in points]

    def point(self, a, z, puff=1.0):
        """On the cap at longitude a (0 is the front) and height z, puffed out from it."""
        c = max(-0.99, min(0.995, z / self.crown))
        r = (1 - abs(c) ** 2.4) ** (1 / 2.4)
        y = -self.depth * math.cos(a) * r * puff + 0.035 + self.slouch * step(0.2, self.crown, z)
        return Vector((self.width * math.sin(a) * r * puff, y, z + (puff - 1) * c * self.crown))

    def on_band(self, a, t, puff=1.0):
        """t runs from the band's top edge (0) to its bottom edge (1)."""
        v = -math.cos(a)
        return self.point(a, self.high(v) + (self.low(v) - self.high(v)) * t, puff)

    def drawn(self, p):
        """Cloth near a point follows it, more and more steeply towards the tip."""
        q = p.copy()
        for foot, pull, r in self.pulls:
            q += pull * max(0.0, 1 - (p - foot).length / r) ** 1.5
        return q

    def surface(self, part, crown_material, band_material, rim=1.035, band_end=math.tau):
        """band_end is how far round from the front (in longitude) the band shows."""
        rows, mats = [], []
        longitudes, crown_rows = angles(40), 8
        if self.pulls:
            # Finer where the points are, at the back.
            longitudes = [math.pi * (i / 24 - 0.28 * math.sin(math.tau * i / 24) / math.pi) for i in range(48)]
            crown_rows = 20
        for i in range(1, crown_rows + 1):
            row = []
            for a in longitudes:
                top = math.acos(min(0.99, self.high(-math.cos(a)) / self.crown))
                row.append(self.point(a, self.crown * math.cos(top * i / crown_rows)))
            rows.append([self.drawn(p) for p in row])
            mats.append(crown_material)
        # The band is a second layer of cloth: a small step out, then a rolled hem.
        for t, puff in ((0.02, rim), (0.35, rim + 0.012), (0.7, rim + 0.012), (0.97, rim), (1.0, 0.98), (0.93, 0.90)):
            rows.append([self.drawn(self.on_band(a, t, puff)) for a in longitudes])
            mats.append(band_material)
        for f in part.surface(rows, mats[:-1]):
            c = f.calc_center_median()
            if abs(math.atan2(c.x, -c.y)) > band_end:
                part.face_mat[f] = crown_material

    def decal(self, part, outline, lift=0.0):
        """A raised patch on the band. outline is (longitude, t) around the patch."""
        ca, ct = (sum(q) / len(q) for q in zip(*outline))
        rows = []
        for scale, puff in ((0.9, 0.99), (1, 1.0), (1, 1.022), (0.93, 1.03), (0.6, 1.03), (0.3, 1.03)):
            rows.append(
                [
                    self.on_band(ca + (a - ca) * scale, ct + (t - ct) * scale, 1.035 + lift + puff - 1)
                    for a, t in outline
                ]
            )
        part.surface(rows)


def half_disc(width, drop, n=14):
    """The lower half of a disc that hangs from the band's top edge."""
    arc = [math.pi * i / n for i in range(n + 1)]
    return [(width * math.cos(b), 0.05 + drop * math.sin(b)) for b in arc] + [
        (width * x, 0.05) for x in (-0.6, -0.2, 0.2, 0.6)
    ]


# Where a knit cap's points sit: one on top, a pair behind it and a ragged row at the hem.
KNIT_POINTS = (
    (2.35, 1.16, (0.12, 0.12, 0.56), 0.50),
    (-2.70, 0.86, (-0.16, 0.50, 0.38), 0.50),
    (2.62, 0.55, (0.26, 0.58, 0.16), 0.48),
    (-2.35, 0.36, (-0.36, 0.44, 0.08), 0.46),
    (3.10, 0.12, (0.02, 0.56, -0.10), 0.44),
    (2.12, 0.05, (0.22, 0.20, -0.20), 0.36),
    (-1.95, 0.02, (-0.16, 0.14, -0.20), 0.34),
    (2.65, -0.12, (0.10, 0.26, -0.30), 0.34),
    (-2.62, -0.12, (-0.10, 0.26, -0.30), 0.34),
)


def knit_cap(part, hat, height):
    """A slouchy knit cap whose back ends in soft points, with a broad band on the brow."""
    cap = Cap(
        1.15,
        1.13,
        height + 0.30,
        lambda v: 0.09 - 0.14 * v,
        lambda v: 0.80 - 0.74 * step(-0.85, 0.72, v),
        slouch=0.06,
        points=KNIT_POINTS if hat.get("points") else (),
    )
    cap.surface(part("Hat"), "Hat", "Band", band_end=1.95)
    if hat.get("emblem"):
        # Half a Poké Ball, cut off by the top of the band.
        cap.decal(part("Emblem"), half_disc(0.60, 0.70))
        cap.decal(part("Band"), half_disc(0.27, 0.32), lift=0.022)


def bandana(part, hat, height):
    """Cloth tied over the crown: a striped front edge and a knot with two tails behind."""
    cap = Cap(
        1.12,
        1.09,
        height + 0.20,
        lambda v: 0.55 - 0.14 * v,
        lambda v: 0.87 - 0.28 * step(-0.6, 0.8, v),
    )
    cap.surface(part("Hat"), "Hat", "Band" if hat.get("band") else "Hat", rim=1.02, band_end=1.9)
    knot = cap.point(math.pi, 0.86, 1.05)
    part("Hat").oval(knot, (0.21, 0.16, 0.18), 14, 8)
    for s, k in ((-1, 0.82), (1, 0.96)):
        # Broad leaves, folded once along the middle. No tie leaves them quite even.
        path = []
        for t, w in ((0, 0.14), (0.12, 0.23), (0.35, 0.35), (0.62, 0.36), (0.84, 0.23), (0.97, 0.06), (1, 0.01)):
            rise = 0.04 + 0.26 * t + 0.26 * t * t
            path.append((knot + Vector((s * (0.06 + 1.04 * t), 0.02 - 0.04 * t, rise)) * k, w * k))
        part("Hat").taper(path, 12, flat=0.34, facing=(0, 0.88, -0.48), crease=0.35)
