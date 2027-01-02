"""What haircuts have in common: hairlines, and single locks. Dimensions are fractions of head radius."""

from mathutils import Vector

# Lobes of the hairline, for carved.carved_hair.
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
# Clear of the eyes, with points of different lengths.
RAGGED_FRINGE = [
    (-72, -44, 0.12, 0.06, 0.36, 0.45),
    (-44, -14, 0.36, 0.20, 0.42, 0.65),
    (-14, 18, 0.42, 0.14, 0.42, 0.7),
    (18, 46, 0.42, 0.22, 0.34, 0.65),
    (46, 72, 0.34, 0.06, 0.12, 0.6),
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


def tuft(new, foot, tip, width, bend=(0, 0, 0), flat=0.55, material="Hair"):
    """A soft point that grows out of the hair at foot. bend pushes its middle sideways."""
    a, b, c = Vector(foot), Vector(tip), Vector(bend)
    path = []
    for t, w in ((0, 0.8), (0.2, 1), (0.45, 0.88), (0.7, 0.58), (0.9, 0.24), (1, 0.03)):
        path.append((a.lerp(b, t) + c * (4 * t * (1 - t)), width * w))
    out = Vector((a.x, a.y, 0.25 * a.z))
    new(material).taper(path, 10, flat=flat, facing=out)


def bow(new, at, size, material, tails=0.0, facing=None):
    """Two loops and a knot, facing sideways and back from where it is tied, or the given way."""
    at = Vector(at)
    out = Vector(facing or (at.x, at.y * 0.6, 0)).normalized()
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
