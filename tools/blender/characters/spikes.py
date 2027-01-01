"""Hair that stands up: flat, pointed locks that lie over each other and all sweep one way.

Dimensions are fractions of head radius. Every function has the form of carved.EXTRAS.
"""

import math

from mathutils import Vector

from shapes import step


def spike(new, foot, tip, width, swell=0.0, flat=0.62, crease=0.0, material="Hair"):
    """A pointed lock, a little flat. swell bends it out from the head on its way."""
    a, b = Vector(foot), Vector(tip)
    # Out from the head halfway along, but never along the lock itself.
    out = Vector((a.x, a.y, 0.55 * a.z)).normalized()
    along = (b - a).normalized()
    out = (out - along * out.dot(along)).normalized()
    path = []
    for t, w in (
        (0, 0.72),
        (0.14, 0.92),
        (0.32, 1.0),
        (0.52, 0.86),
        (0.72, 0.60),
        (0.88, 0.30),
        (0.97, 0.10),
        (1, 0.02),
    ):
        path.append((a.lerp(b, t) + out * (4 * swell * t * (1 - t)), width * w))
    new(material).taper(path, 12, flat=flat, facing=out, crease=crease)


def on_head(degrees, r, height, sink=0.10):
    """A point just under the hair, by longitude (0 is the front) and distance from the crown."""
    a = math.radians(degrees)
    r = min(r, 0.985)
    return Vector((r * math.sin(a), -r * math.cos(a), height * (1 - r**2.4) ** (1 / 2.4) - sink))


def upright(new, height):
    """A rough brush like a flame: one mass that stands up, with points that all lean the same way."""
    y = 0.06
    new().loft(
        [
            (height - 0.42, 0.90, 0.88, 0.0, y),
            (height - 0.10, 0.92, 0.90, 0.02, y),
            (height + 0.12, 0.86, 0.84, 0.05, y + 0.02),
            (height + 0.28, 0.66, 0.64, 0.08, y + 0.04),
            (height + 0.36, 0.34, 0.34, 0.10, y + 0.05),
        ],
        20,
    )
    # Longer from left to right than they are high, so that they show as locks from above as well.
    for degrees, r, rise, lean, width in (
        (-84, 0.86, 0.62, -0.10, 0.36),
        (-46, 0.80, 0.70, 0.10, 0.36),
        (-10, 0.78, 0.62, 0.34, 0.36),
        (28, 0.80, 0.54, 0.44, 0.36),
        (72, 0.84, 0.42, 0.52, 0.36),
        (-124, 0.82, 0.54, 0.04, 0.38),
        (-164, 0.80, 0.44, 0.38, 0.38),
        (152, 0.80, 0.38, 0.52, 0.38),
        (112, 0.82, 0.34, 0.54, 0.38),
        (-90, 0.44, 0.84, 0.36, 0.40),
        (-20, 0.40, 0.80, 0.50, 0.40),
        (170, 0.42, 0.70, 0.60, 0.42),
        (70, 0.30, 0.62, 0.66, 0.40),
    ):
        a = math.radians(degrees)
        root = Vector((r * math.sin(a), y - r * math.cos(a), height - 0.06))
        out = 0.12 * r
        tip = root + Vector((lean + out * math.sin(a), 0.04 - out * math.cos(a), rise))
        spike(new, root, tip, width, swell=0.10, flat=0.55)


def spiked(new, height):
    """Tall points, the longest at the corners of the head, all combed up and a little back."""
    for foot, reach, rise, width in (
        ((-44, 0.74), (-0.36, 0.06), 0.80, 0.36),
        ((46, 0.74), (0.40, 0.06), 0.84, 0.36),
        ((-8, 0.72), (-0.12, 0.02), 0.62, 0.34),
        ((20, 0.70), (0.12, 0.06), 0.72, 0.32),
        ((-90, 0.86), (-0.44, 0.10), 0.52, 0.36),
        ((92, 0.86), (0.46, 0.12), 0.48, 0.36),
        ((-34, 0.30), (-0.16, 0.26), 0.66, 0.40),
        ((60, 0.30), (0.20, 0.28), 0.60, 0.40),
        ((-134, 0.78), (-0.38, 0.44), 0.38, 0.42),
        ((136, 0.78), (0.36, 0.46), 0.34, 0.42),
        ((180, 0.72), (-0.04, 0.54), 0.36, 0.44),
    ):
        root = on_head(*foot, height)
        spike(new, root, root + Vector((*reach, rise)), width, swell=0.08)


def mane(new, height):
    """Swept back from the forehead like a breaking wave, down to the neck."""
    for foot, reach, rise, width in (
        # Up from the hairline, and back over the crown.
        ((-52, 0.80), (-0.20, 0.44), 0.62, 0.40),
        ((-18, 0.74), (-0.08, 0.46), 0.72, 0.40),
        ((18, 0.74), (0.10, 0.48), 0.66, 0.40),
        ((52, 0.80), (0.24, 0.46), 0.56, 0.40),
        ((-20, 0.24), (-0.14, 0.70), 0.48, 0.46),
        ((40, 0.24), (0.24, 0.72), 0.42, 0.46),
        # Out over the ears, pointing back.
        ((-92, 0.92), (-0.46, 0.40), 0.24, 0.40),
        ((92, 0.92), (0.46, 0.42), 0.20, 0.40),
        # Down the back the locks lie over each other.
        ((-136, 0.82), (-0.42, 0.52), 0.06, 0.48),
        ((136, 0.82), (0.40, 0.54), 0.02, 0.48),
        ((180, 0.78), (0.04, 0.70), 0.02, 0.50),
        ((-150, 0.985), (-0.24, 0.42), -0.56, 0.44),
        ((150, 0.985), (0.22, 0.44), -0.62, 0.44),
    ):
        root = on_head(*foot, height)
        spike(new, root, root + Vector((*reach, rise)), width, swell=0.12)


def tousled(new, height):
    """Loose hair that is swept up to one side, in a few big locks."""
    for foot, reach, rise, width in (
        ((-150, 0.86), (-0.34, 0.46), 0.10, 0.40),
        ((160, 0.86), (0.30, 0.52), 0.14, 0.42),
        ((110, 0.88), (0.58, 0.20), 0.18, 0.38),
        ((-100, 0.86), (-0.36, 0.10), 0.26, 0.34),
        ((-168, 0.52), (0.10, 0.54), 0.36, 0.42),
        ((-60, 0.52), (0.34, 0.06), 0.42, 0.38),
        ((70, 0.50), (0.60, 0.04), 0.44, 0.40),
        ((-10, 0.42), (0.60, 0.02), 0.62, 0.40),
    ):
        root = on_head(*foot, height)
        spike(new, root, root + Vector((*reach, rise)), width, swell=0.12)


def windswept(new, height):
    """Long points that are all blown to the same side."""
    for foot, reach, rise, width in (
        ((-164, 0.94), (-0.40, 0.34), -0.26, 0.42),
        ((168, 0.94), (-0.16, 0.46), -0.24, 0.44),
        ((136, 0.94), (0.10, 0.42), -0.24, 0.40),
        ((-124, 0.92), (-0.58, 0.16), -0.10, 0.40),
        ((-92, 0.90), (-0.62, 0.02), 0.06, 0.36),
        ((-150, 0.62), (-0.50, 0.40), 0.22, 0.42),
        ((150, 0.58), (-0.28, 0.44), 0.30, 0.42),
        ((-70, 0.58), (-0.66, 0.02), 0.26, 0.40),
        ((84, 0.62), (-0.10, 0.08), 0.42, 0.36),
        ((10, 0.52), (-0.62, -0.04), 0.40, 0.42),
        ((40, 0.10), (-0.56, 0.12), 0.46, 0.40),
    ):
        root = on_head(*foot, height)
        spike(new, root, root + Vector((*reach, rise)), width, swell=0.12)


def crested(new, height):
    """One lock that curls up on top. At the back everything is combed down and out to the sides."""
    new().taper(
        [
            (Vector((0.26, -0.14, height - 0.12)), 0.40),
            (Vector((0.08, -0.22, height + 0.16)), 0.36),
            (Vector((-0.18, -0.28, height + 0.36)), 0.27),
            (Vector((-0.46, -0.32, height + 0.48)), 0.15),
            (Vector((-0.72, -0.34, height + 0.48)), 0.015),
        ],
        12,
        flat=0.6,
    )
    for foot, reach, rise, width in (
        ((-156, 0.96), (-0.34, 0.32), -0.42, 0.46),
        ((156, 0.96), (0.26, 0.34), -0.42, 0.46),
        ((-116, 0.95), (-0.50, 0.12), -0.24, 0.42),
        ((114, 0.95), (0.50, 0.12), -0.22, 0.42),
        ((-86, 0.92), (-0.56, -0.02), 0.00, 0.34),
        ((86, 0.92), (0.56, 0.0), -0.04, 0.34),
        ((-140, 0.60), (-0.48, 0.38), 0.06, 0.50),
        ((140, 0.58), (0.36, 0.42), 0.08, 0.50),
    ):
        root = on_head(*foot, height)
        spike(new, root, root + Vector((*reach, rise)), width, swell=0.12)


def frizz(new, height):
    """Wild hair round a bald crown, from temple to temple: round tufts in three rows, that lie over each other."""
    first, last = 64, 296

    def ring(points, count, sweep):
        """points is a section through it, as (out, up, out at a point, up at a point)."""
        rows = []
        columns = 12 * count
        for i in range(columns + 1):
            q = i / columns
            u = (q * count) % 1.0
            tuft = math.sin(math.pi * u ** (1.0 if sweep > 0 else 0.8)) ** 0.62
            # No two points are equally long, and they get shorter at the temples.
            lobe = int(min(q * count, count - 1))
            long = tuft * (0.78 + 0.26 * math.cos(2.6 * lobe)) * (0.45 + 0.55 * step(0, 0.2, min(q, 1 - q)))
            thin = step(-0.02, 0.05, min(q, 1 - q))
            row = []
            for out, up, tip_out, tip_up in points:
                r = 0.90 + (out + tip_out * long - 0.90) * (0.35 + 0.65 * thin)
                a = math.radians(first + (last - first) * q + sweep * tip_out * long)
                row.append((r * math.sin(a), -0.98 * r * math.cos(a) + 0.02, up + tip_up * long))
            rows.append(row)
        new().surface(rows)

    # The top row stands up behind the crown, and the lowest falls to the collar.
    ring(
        (
            (0.76, 0.44, 0.00, 0.00),
            (0.88, 0.72, 0.02, 0.14),
            (1.02, 0.82, 0.10, 0.36),
            (1.12, 0.78, 0.26, 0.46),
            (1.20, 0.62, 0.34, 0.32),
            (1.20, 0.40, 0.26, 0.12),
            (1.08, 0.18, 0.06, 0.00),
            (0.84, 0.16, 0.00, 0.00),
        ),
        7,
        10,
    )
    ring(
        (
            (0.80, 0.42, 0.00, 0.00),
            (1.06, 0.46, 0.08, 0.10),
            (1.20, 0.36, 0.30, 0.14),
            (1.24, 0.16, 0.38, 0.02),
            (1.20, -0.02, 0.28, -0.08),
            (1.08, -0.14, 0.08, -0.06),
            (0.82, -0.10, 0.00, 0.00),
        ),
        8,
        -10,
    )
    ring(
        (
            (0.80, 0.02, 0.00, 0.00),
            (1.08, 0.04, 0.08, 0.02),
            (1.18, -0.12, 0.24, -0.02),
            (1.16, -0.32, 0.26, -0.14),
            (1.06, -0.48, 0.14, -0.22),
            (0.90, -0.52, 0.02, -0.12),
            (0.80, -0.34, 0.00, 0.00),
        ),
        7,
        10,
    )
    # Locks over the back of the crown, that keep it from looking shaved from behind. Some lean in.
    for degrees, r, tip, width in (
        (118, 0.80, (0.66, 0.34, height + 0.34), 0.34),
        (146, 0.74, (0.62, 0.86, height + 0.46), 0.40),
        (168, 0.66, (-0.06, 0.36, height + 0.42), 0.40),
        (190, 0.74, (-0.24, 1.02, height + 0.56), 0.42),
        (216, 0.70, (-0.34, 0.30, height + 0.36), 0.38),
        (158, 0.44, (0.22, 0.10, height + 0.36), 0.36),
        (204, 0.42, (-0.16, 0.66, height + 0.50), 0.38),
        (240, 0.80, (-0.92, 0.62, height + 0.40), 0.36),
    ):
        spike(new, on_head(degrees, r, height), tip, width, swell=0.10, flat=0.8)


SPIKES = {
    "mane": mane,
    "spiked": spiked,
    "upright": upright,
    "tousled": tousled,
    "windswept": windswept,
    "crested": crested,
}
