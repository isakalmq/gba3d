"""Caps, bandanas and hats worn over the hair. Dimensions are fractions of head radius."""

import math

from mathutils import Matrix, Vector

from emblems import magma_mark
from locks import tuft
from shapes import angles, hexc, step
from stitching import BandPrint, Stitching, Weave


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

    def surface(self, part, crown_material, band_material, rim=1.035, band_end=math.tau, printed=None):
        """band_end is how far round from the front (in longitude) the band shows, and printed what is on it."""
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
        faces = part.surface(rows, mats[:-1])
        if printed:
            part.stitching = printed
            down = [None] * (crown_rows - 1) + [0.0, 0.02, 0.35, 0.7, 0.97, 1.0, 1.0]
            part.bm.verts.ensure_lookup_table()
            place = {
                part.bm.verts[i * len(longitudes) + j]: (math.remainder(a, math.tau), t)
                for i, t in enumerate(down)
                for j, a in enumerate(longitudes)
            }
            for f in faces:
                if part.face_mat.get(f) == band_material and all(v in place for v in f.verts):
                    printed.cover(f, [place[v] for v in f.verts])
        for f in faces:
            c = f.calc_center_median()
            if abs(math.atan2(c.x, -c.y)) > band_end:
                part.face_mat[f] = crown_material
        return faces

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


# A knit cap's points: one that stands up, one that hangs back, and a shorter one to either side.
# They are far enough apart to stay separate from above and from behind.
KNIT_POINTS = (
    (2.55, 1.02, (0.22, 0.48, 0.58), 0.52),
    (-3.00, 0.66, (-0.10, 0.84, 0.16), 0.50),
    (2.20, 0.30, (0.50, 0.40, 0.02), 0.42),
    (-2.15, 0.34, (-0.54, 0.36, 0.06), 0.42),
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
    printed = BandPrint(hexc(hat["emblem"])) if hat.get("emblem") else None
    cap.surface(part("Hat"), "Hat", "Band", band_end=1.95, printed=printed)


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
        for t, w in ((0, 0.12), (0.12, 0.20), (0.35, 0.30), (0.62, 0.36), (0.86, 0.35), (0.97, 0.24), (1, 0.12)):
            # Thin cloth, cut straight across, that ripples a little.
            rise = 0.04 + 0.22 * t + 0.18 * t * t + 0.05 * math.sin(math.tau * t)
            path.append((knot + Vector((s * (0.06 + 0.92 * t), 0.02 + 0.04 * t, rise)) * k, w * k))
        part("Hat").taper(path, 12, flat=0.17, facing=(0, 0.88, -0.48), crease=0.18)


def straw_hat(part, hat, height):
    """A round crown on a wide brim, with a ribbon round it."""
    base, top = 0.24, height + 0.34
    crown = []
    # Seams need more rings at the top, where they meet.
    for i in ([0.1, 0.35] if hat.get("seams") or hat.get("weave") else []) + list(range(1, 10)):
        b = math.pi / 2 * i / 9
        crown.append((base + (top - base) * math.cos(b), 1.17 * math.sin(b) ** 0.72, 1.13 * math.sin(b) ** 0.72))
    crown.append((base - 0.05, 1.14, 1.10))
    shell = part("Hat")
    shell.loft(crown, 28)
    edge, profile = brim(part, base, 1.56, 1.50, 0.07)
    if hat.get("seams"):
        # Four panels with a stitched seam between each two, and rows of stitches round the brim.
        stitching = Stitching(hexc(hat["seams"]))
        stitching.cover(shell, crown, seams=True, pole=True)
        rows = [0.07 + 0.055 * i for i in range(5)]
        stitching.cover(edge, profile, rings=[-d for d in rows] + rows)
    elif hat.get("weave"):
        straw = Weave(hexc(hat["weave"]))
        straw.cover(shell, crown, pole=True)
        straw.cover(edge, profile)
    ribbon(part, hat, base + 0.05, 0.19, 1.175, 1.135)


def brim(part, z, width, depth, curl):
    profile = [
        (z + 0.03, 0.94, 0.90),
        (z - 0.03, width * 0.84, depth * 0.84),
        (z + curl - 0.03, width * 0.97, depth * 0.97),
        (z + curl + 0.03, width, depth),
        (z + curl + 0.05, width * 0.96, depth * 0.96),
        (z + 0.06, width * 0.84, depth * 0.84),
        (z + 0.08, 1.05, 1.01),
    ]
    edge = part("Hat")
    edge.loft(profile, 28)
    return edge, profile


def ribbon(part, hat, z, tall, width, depth):
    if hat.get("band"):
        part("Band").loft(
            [
                (z, width - 0.1, depth - 0.1),
                (z, width + 0.045, depth + 0.045),
                (z + tall / 2, width + 0.04, depth + 0.04),
                (z + tall, width + 0.015, depth + 0.015),
                (z + tall, width - 0.15, depth - 0.15),
            ],
            28,
        )


def felt_hat(part, hat, height):
    """A tall crown over a brim: pinched and dented for a gentleman, flat for a uniform."""
    flat = hat["style"] == "uniform"
    base, top = 0.30, height + (0.06 if flat else 0.42)

    def dent(p, a, i):
        if not flat and p.z > base + 0.45:
            # A crease from front to back, and a pinch at either side of the front.
            k = step(base + 0.45, top, p.z)
            p.z -= 0.24 * k * math.exp(-((p.x / 0.24) ** 2))
            p.x *= 1 - 0.16 * k * max(0, math.cos(a))

    w = 1.16
    crown = [(base - 0.03, w * 0.98, w * 0.95), (base + 0.20, w, w * 0.97), (base + 0.42, w * 0.97, w * 0.94)]
    if flat:
        crown += [(top - 0.10, w * 1.0, w * 0.97), (top - 0.02, w * 0.97, w * 0.94), (top, w * 0.86, w * 0.84)]
        crown += [(top, w * 0.5, w * 0.48)]
    else:
        crown += [(top - 0.18, w * 0.86, w * 0.86), (top - 0.03, w * 0.76, w * 0.78), (top, w * 0.62, w * 0.66)]
        crown += [(top, w * 0.30, w * 0.36)]
    part("Hat").loft(crown, 32, warp=dent)
    brim(part, base - 0.03, 1.46, 1.44, 0.02 if flat else 0.10)
    ribbon(part, hat, base + 0.05, 0.21, w, w * 0.97)
    if hat.get("emblem"):
        part("Emblem").oval((0, -w * 0.97 - 0.01, base + 0.40), (0.15, 0.06, 0.17), 12, 8)


def peak(shade, cap, length, turned=False, drop=0.0):
    """The visor of a cap: it grows out of the lower edge of the band, over the forehead."""
    facing = math.pi if turned else 0.0
    rows = []
    span = 1.08
    for t, low in ((-0.10, 0.02), (0.15, 0.03), (0.55, 0.02), (0.88, -0.01), (1.0, -0.04)):
        upper, lower = [], []
        for i in range(17):
            q = -1 + i / 8
            root = cap.on_band(facing + span * q, 0.86, 1.02)
            reach = length * t * math.cos(q * math.pi / 2) ** 0.55
            out = Vector((0.30 * math.sin(facing + span * q), -math.cos(facing), 0)) * reach
            p = root + out + Vector((0, 0, low + 0.05 * (1 - q * q) * t - drop * t))
            thick = 0.035 if abs(q) < 0.99 and t < 0.99 else 0.012
            upper.append(p + Vector((0, 0, thick)))
            lower.append(p - Vector((0, 0, thick)))
        rows.append(upper + lower[::-1])
    shade.surface(rows, folded=True)


def visor_cap(part, hat, height):
    """A cap with a visor. Worn backwards, hair shows through the gap over the strap.
    `front` is the colour of the panel over the forehead and of the top.
    """
    turned = hat.get("backwards")
    slope = -0.02 if turned else -0.22
    cap = Cap(1.17, 1.15, height + 0.29, lambda v: 0.25 + slope * v, lambda v: 0.44 + slope * v)
    cloth = part("Hat")
    faces = cap.surface(cloth, "Hat", "Hat", rim=1.012)
    # The faces come in rows from the top down: seven of crown before the band, 40 to a row.
    for i, f in enumerate(faces[:280] if hat.get("front") else ()):
        # Three rows of the top go with it, unless only the front panel has the colour. A low panel
        # is a strip over the visor.
        low = hat.get("panel") == "low"
        if (i < 120 and not hat.get("panel")) or (
            i >= (200 if low else 40) and abs((i % 40 - 0.5 + 20) % 40 - 20) < (8 if low else 6)
        ):
            cloth.face_mat[f] = "Front"
    peak(part("Band" if hat.get("band") else "Hat"), cap, hat.get("peak", 0.60 if turned else 0.46), turned)
    part("Hat").oval((0, 0.035, height + 0.29), (0.10, 0.10, 0.05), 10, 6)
    if turned:
        # A half round gap, with a flat fringe falling out of it, combed to one side.
        gap = [(0.42 * math.cos(b), 1.0 - 0.95 * math.sin(b)) for b in (math.pi * i / 12 for i in range(13))]
        cap.decal(part("Hair"), gap)
        for a, t, dx, drop, w in (
            (-0.20, 0.30, -0.05, 0.19, 0.20),
            (0.18, 0.30, 0.07, 0.17, 0.19),
            (0.0, 0.25, 0.03, 0.25, 0.22),
        ):
            root = cap.on_band(a, t, 1.0)
            tuft(lambda material: part(material), root, root + Vector((dx, -0.05, -drop)), w, bend=(0, -0.05, 0.02))
    elif hat.get("emblem") and hat.get("panel") == "low":
        # Half a Poké Ball that rises from the strip over the visor.
        cap.decal(part("Front"), [(0.42 * x, -0.30 - 1.45 * z) for x, z in half_disc(1.0, 1.0)])
        cap.decal(part("Emblem"), [(0.30 * x, -0.34 - 1.00 * z) for x, z in half_disc(1.0, 1.0)], lift=0.022)
    elif hat.get("emblem"):
        disc = [(0.24 * math.cos(b), -0.35 + 0.62 * math.sin(b)) for b in angles(16)]
        cap.decal(part("Emblem"), disc)


def nurse_cap(part, hat, height):
    """A stiff folded cap on top of the head, with a cross on the front."""
    z0, front = height - 0.02, -0.66

    def box(name, centre, half, lean=0.0, power=0.5):
        x, y, z = centre
        w, d, h = half
        part(name).loft(
            [
                (z + h * t, w * k, d * k, x, y + lean * t)
                for t, k in ((-1, 0.88), (-0.92, 0.98), (0, 1.04), (0.9, 1.10), (1, 1.0))
            ],
            20,
            power=power,
        )

    box("Hat", (0, front + 0.18, z0 + 0.16), (0.50, 0.26, 0.24), lean=0.06)
    y = front - 0.10
    for half in ((0.06, 0.035, 0.16), (0.16, 0.035, 0.06)):
        box("Emblem", (0, y, z0 + 0.19), half, lean=0.03 * half[2] / 0.16)


def sailor_scarf(part, hat, height):
    """A bandana pulled low over the brow and knotted at the side, with the team's mark on the front."""
    cap = Cap(1.17, 1.14, height + 0.24, lambda v: 0.14 - 0.10 * v, lambda v: 0.80 - 0.36 * step(-0.6, 0.8, v))
    cap.surface(part("Hat"), "Hat", "Hat", rim=1.012)
    knot = cap.point(2.35, 0.34, 1.05)
    part("Hat").oval(knot, (0.20, 0.17, 0.18), 12, 8)
    for dx, dz, k in ((0.62, 0.30, 1.0), (0.66, -0.16, 0.9)):
        path = []
        for t, w in ((0, 0.12), (0.2, 0.22), (0.5, 0.27), (0.8, 0.20), (0.96, 0.06), (1, 0.01)):
            path.append((knot + Vector((dx * t * k, 0.42 * t * k, dz * t + 0.10 * math.sin(math.pi * t))), w * k))
        part("Hat").taper(path, 12, flat=0.32, facing=(0.4, -0.9, 0.2), crease=0.3)
    if hat.get("emblem"):
        aqua_logo(part, cap)


def aqua_logo(part, cap):
    """Team Aqua's mark: an A made of a spike, a ring and two legs that end like bones.

    Traced from the logo that fills the screen before a battle with them
    (graphics/battle_transitions/team_aqua in the decomp). There it is 144 pixels wide and
    152 tall; x is from the middle and y from the top.
    """
    size, top = 0.66, -0.24

    def at(x, y):
        return x / 152 * size / 1.10, top + y / 152 * size / 0.56

    def disc(x, y, rx, ry, n=12):
        return [at(x + rx * math.cos(b), y + ry * math.sin(b)) for b in angles(n)]

    rows = []
    for outer, inner in zip(disc(0, 75, 74, 43, 28), disc(0, 75, 36, 17, 28)):
        rows.append(
            [
                cap.on_band(*(o + (i - o) * t for o, i in zip(outer, inner)), puff)
                for t, puff in ((0, 1.0), (0, 1.05), (0.12, 1.066), (0.5, 1.068), (0.88, 1.066), (1, 1.05), (1, 1.0))
            ]
        )
    part("Emblem").surface(rows, cyclic=True)
    cap.decal(
        part("Emblem"), [at(x, y) for x, y in ((-3, 0), (3, 0), (13, 21), (24, 44), (0, 48), (-24, 44), (-13, 21))]
    )
    for s in (-1, 1):
        cap.decal(part("Emblem"), [at(s * x, y) for x, y in ((40, 104), (18, 108), (24, 132), (50, 132))])
        cap.decal(part("Emblem"), disc(s * 51, 135, 15, 14))
        cap.decal(part("Emblem"), disc(s * 27, 141, 14, 13))


def headband(part, hat, height):
    """A strip of cloth round the forehead, knotted behind with two long tails."""
    band = Cap(1.15, 1.12, height + 0.42, lambda v: 0.20 - 0.10 * v, lambda v: 0.50 - 0.10 * v)
    rows = []
    for t, puff in ((0.0, 0.94), (0.0, 1.0), (0.12, 1.035), (0.5, 1.045), (0.88, 1.035), (1.0, 1.0), (1.0, 0.94)):
        rows.append([band.on_band(a, t, puff) for a in angles(36)])
    part("Hat").surface(rows)
    knot = band.point(math.pi, 0.26, 1.07)
    part("Hat").oval(knot, (0.17, 0.13, 0.15), 12, 8)
    for s, drop in ((-1, 0.62), (1, 0.80)):
        path = []
        for t, w in ((0, 0.08), (0.2, 0.13), (0.6, 0.17), (0.94, 0.18), (1.0, 0.10)):
            path.append((knot + Vector((s * 0.52 * t, 0.10 + 0.18 * t, -drop * t * (0.5 + 0.5 * t))), w))
        part("Hat").taper(path, 10, flat=0.3, facing=(0.3 * s, 1, 0.2))


def hood(part, hat, height):
    """Team Magma's hood: down to the shoulders round the face, with two horns and the team's mark."""
    cap = Cap(1.21, 1.19, height + 0.27, lambda v: 0, lambda v: 0)
    edge = math.radians(60)

    def hem(a):
        a = abs(math.remainder(a, math.tau))
        # An arch over the brow, straight down beside the cheeks, and lower at the back.
        if a < edge:
            return -0.20 + 0.60 * math.sqrt(1 - (a / edge) ** 2)
        return -0.92 - 0.10 * step(edge, math.pi, a)

    half = [edge * q for q in (0, 0.2, 0.4, 0.58, 0.73, 0.85, 0.94, 0.985, 1.001, 1.03, 1.15)]
    half += [math.radians(d) for d in range(78, 180, 12)] + [math.pi]
    longitudes = half + [math.tau - a for a in half[-2:0:-1]]
    rows = []
    for i in range(1, 15):
        rows.append([cap.point(a, cap.crown * math.cos(math.acos(hem(a) / cap.crown) * i / 14)) for a in longitudes])
    for puff, rise in ((1.02, -0.02), (0.97, -0.03), (0.90, 0.0), (0.87, 0.10)):
        rows.append([cap.point(a, hem(a) + rise, puff) for a in longitudes])
    part("Hat").surface(rows)
    for s in (-1, 1):
        # Thick horns that bend up and forward.
        root = cap.point(s * 1.75, 0.74 * height, 0.95)
        path = []
        for x, y, z, r in (
            (0.0, 0.0, 0.0, 0.25),
            (0.16, 0.0, 0.05, 0.25),
            (0.33, -0.03, 0.15, 0.21),
            (0.43, -0.08, 0.32, 0.15),
            (0.45, -0.14, 0.47, 0.07),
            (0.44, -0.17, 0.54, 0.012),
        ):
            path.append((root + Vector((s * x, y, z)), r))
        part("Horns").taper(path, 14)
    if hat.get("emblem"):
        size = 0.62
        magma_mark(
            part("Emblem"),
            lambda x, y, lift: cap.point(x * size / 1.05, height * 0.98 - 0.02 - y * size * 1.05, 1 + 0.028 * lift),
        )


def swim_cap(part, hat, height):
    """Smooth rubber, pulled down to the brow and the nape."""
    cap = Cap(1.10, 1.08, height + 0.15, lambda v: 0.10 - 0.22 * v, lambda v: 0.20 - 0.22 * v)
    cap.surface(part("Hat"), "Hat", "Hat", rim=1.012)


def beret(part, hat, height):
    """A soft disc of felt on a narrow band, pulled back and to one side. size is how far it
    stands out over the band.
    """
    cloth = part("Hat")
    top = height + 0.26
    size = hat.get("size", 1.0)

    def wide(w):
        return 1.17 + (w - 1.17) * size if w > 1.17 else w

    rows = [
        (0.44, 1.00, 1.00),
        (0.42, 1.12, 1.09),
        (0.48, 1.16, 1.13),
        (0.56, 1.17, 1.14),
        (0.62, 1.30, 1.26),
        (0.72, 1.45, 1.40),
        (0.86, 1.52, 1.46),
        (0.98, 1.47, 1.42),
        (top - 0.12, 1.30, 1.26),
        (top - 0.03, 1.04, 1.00),
        (top + 0.03, 0.66, 0.64),
        (top + 0.05, 0.20, 0.20),
    ]
    rows = [(z, wide(w), wide(d)) for z, w, d in rows]

    def slouch(p, a, i):
        k = step(0.56, 0.90, p.z)
        # It sags over one ear, and the felt lies in a few soft folds.
        side = math.sin(a - 0.5)
        fold = 1 + 0.025 * k * math.sin(4 * a + 0.8) * step(top + 0.05, top - 0.25, p.z)
        p.x, p.y = p.x * fold + 0.12 * k, p.y * fold + 0.12 * k
        p.z -= 0.10 * k * max(0, side) ** 2

    cloth.loft(rows, 40, warp=slouch)
    cloth.taper([(Vector((0.10, 0.14, top)), 0.07), (Vector((0.12, 0.16, top + 0.18)), 0.05)], 8)
    lean = Matrix.Rotation(math.radians(7), 3, "Y")
    for v in cloth.bm.verts:
        v.co = lean @ v.co


def sailor_hat(part, hat, height):
    """A small round cap that sits on top of the head, inside a stiff brim that is turned up all round."""
    top = height + 0.44
    part("Hat").loft(
        [
            (0.60, 0.90, 0.90),
            (0.60, 1.06, 1.03),
            (0.95, 1.10, 1.07),
            (top - 0.12, 1.07, 1.04),
            (top - 0.02, 0.92, 0.90),
            (top + 0.02, 0.50, 0.50),
        ],
        28,
    )
    part("Band").loft(
        [
            (0.62, 0.98, 0.95),
            (0.55, 1.10, 1.07),
            (0.60, 1.17, 1.14),
            (0.86, 1.24, 1.21),
            (0.91, 1.22, 1.19),
            (0.90, 1.16, 1.13),
            (0.74, 1.06, 1.03),
        ],
        28,
    )


def chef_hat(part, hat, height):
    """A tall straight band under a puffed crown, gathered in soft pleats."""
    part("Hat").loft(
        [(0.46, 0.96, 0.94), (0.44, 1.10, 1.07), (0.48, 1.13, 1.10), (0.94, 1.10, 1.07), (0.98, 1.05, 1.02)], 28
    )
    # A low, wide head gets no lower a hat.
    top = max(height + 0.66, 1.66)

    def pleat(p, a, i):
        # Only where the cloth is gathered into the band. The top is smooth.
        k = 1 + 0.035 * math.cos(12 * a) * step(1.34, 1.06, p.z)
        p.x *= k
        p.y *= k

    part("Hat").loft(
        [
            (0.92, 0.96, 0.93),
            (0.96, 1.08, 1.05),
            (1.03, 1.19, 1.15),
            (1.13, 1.28, 1.24),
            (1.26, 1.33, 1.29),
            (top - 0.24, 1.31, 1.27),
            (top - 0.12, 1.22, 1.18),
            (top - 0.03, 1.05, 1.02),
            (top + 0.03, 0.80, 0.78),
            (top + 0.06, 0.48, 0.46),
            (top + 0.07, 0.16, 0.16),
        ],
        60,
        warp=pleat,
    )


def headdress(part, hat, height):
    """A maid's band over the front of the hair, with a frill that stands up."""
    crown = height + 0.20
    rows = []
    count = 45
    for i in range(count):
        b = math.radians(-66 + 132 * i / (count - 1))
        x, z = 1.10 * math.sin(b), crown * 0.97 * math.cos(b) ** 0.72
        foot, out = Vector((x, -0.50 + 0.30 * abs(math.sin(b)), z - 0.07)), Vector((math.sin(b), -0.30, math.cos(b)))
        ends = min(1.0, 0.25 + min(i, count - 1 - i) / 5)
        tall = (0.30 + 0.045 * math.cos(math.tau * i / 5)) * ends
        ripple = 0.035 * math.sin(math.tau * i / 5) * ends
        rows.append(
            [
                foot + Vector((0, y, 0)) + out * tall * t
                for t, y in (
                    (0, -0.09),
                    (0.42, -0.10),
                    (0.50, -0.045),
                    (0.95, -0.06 + ripple),
                    (1.0, -0.02 + ripple),
                    (0.95, 0.02 + ripple),
                    (0.5, 0.03),
                    (0, 0.09),
                )
            ]
        )
    part("Hat").surface(rows)


def tip_back(parts, degrees=13):
    """Push a hat up from the forehead: the camera looks down on the face."""
    turn = Matrix.Rotation(math.radians(-degrees), 3, "X")
    for p in parts:
        for v in p.bm.verts:
            v.co = turn @ v.co


# Hats that would hide the face from the game camera if they sat level.
TIPPED = {"straw", "felt", "uniform", "beret", "sailor", "chef", "captain", "newsboy", "bucket"}
HATS = {
    "knit": knit_cap,
    "bandana": bandana,
    "straw": straw_hat,
    "felt": felt_hat,
    "uniform": felt_hat,
    "visor": visor_cap,
    "nurse": nurse_cap,
    "scarf": sailor_scarf,
    "headband": headband,
    "swimcap": swim_cap,
    "hood": hood,
    "beret": beret,
    "sailor": sailor_hat,
    "chef": chef_hat,
    "headdress": headdress,
}
