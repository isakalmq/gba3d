"""More headwear: uniforms, helmets and ornaments. Dimensions are fractions of head radius."""

import math

from mathutils import Vector

from carved import full_tail
from headwear import Cap, half_disc, peak, ribbon
from shapes import Surface, angles, smooth_normals, step


def flowers(part, hat, height):
    """Big flowers over both ears, a second pair behind them."""
    for s in (-1, 1):
        for at, out, size in (
            ((0.98, -0.14, 0.44), (0.80, -0.55, 0.35), 0.62),
            ((1.10, 0.34, 0.04), (0.92, 0.10, 0.25), 0.56),
            ((0.80, 0.62, 0.66), (0.62, 0.66, 0.60), 0.52),
        ):
            normal = Vector((s * out[0], out[1], out[2])).normalized()
            centre = Vector((s * at[0], at[1], at[2])) + normal * 0.07
            across = normal.cross(Vector((0, 0, 1))).normalized()
            up = across.cross(normal)
            for i in range(5):
                a = math.tau * (i + 0.25) / 5
                d = across * math.cos(a) + up * math.sin(a)
                path = []
                for t, w, lift in (
                    (0, 0.10, 0.02),
                    (0.25, 0.26, 0.07),
                    (0.6, 0.38, 0.13),
                    (0.88, 0.32, 0.12),
                    (1.0, 0.14, 0.07),
                ):
                    path.append((centre + (d * t + normal * lift) * size, w * size))
                part("Hat").taper(path, 10, flat=0.35, facing=normal)
            part("Band").oval(centre + normal * 0.14 * size, (0.15 * size, 0.15 * size, 0.15 * size), 10, 6)


def captain_hat(part, hat, height):
    """A ship's captain's cap: a stiff band, a wide white top that rises to the front, and a dark visor."""
    band = Cap(1.17, 1.15, height + 1.2, lambda v: 0.32 - 0.02 * v, lambda v: 0.58 - 0.02 * v)
    part("Band").loft(
        [(0.30, 0.98, 0.96), (0.30, 1.16, 1.14), (0.44, 1.18, 1.16), (0.58, 1.17, 1.15), (0.58, 0.98, 0.96)], 32
    )

    def rise(p, a, i):
        p.z += 0.16 * max(0, math.cos(a)) * step(0.55, 0.95, p.z)

    part("Hat").loft(
        [
            (0.56, 1.05, 1.03),
            (0.58, 1.20, 1.18),
            (0.74, 1.36, 1.34),
            (0.90, 1.46, 1.45),
            (1.02, 1.46, 1.45),
            (1.12, 1.34, 1.34),
            (1.21, 1.02, 1.02),
            (1.24, 0.50, 0.50),
        ],
        36,
        warp=rise,
    )
    peak(part("Band"), band, 0.34, drop=0.02)
    if hat.get("emblem"):
        y = -1.16
        part("Emblem").oval((0, y - 0.05, 0.56), (0.17, 0.07, 0.19), 12, 8)
        for s in (-1, 1):
            leaf = [
                (Vector((s * x, y - 0.04, z)), r)
                for x, z, r in ((0.08, 0.42, 0.05), (0.24, 0.46, 0.09), (0.36, 0.58, 0.07), (0.42, 0.70, 0.01))
            ]
            part("Emblem").taper(leaf, 8, flat=0.6, facing=(0, -1, 0))


def newsboy_cap(part, hat, height):
    """A soft, full cap with a button on top and a short visor."""
    top = height + 0.36
    base = Cap(1.17, 1.15, height + 1.2, lambda v: 0.24 - 0.05 * v, lambda v: 0.44 - 0.05 * v)

    def panels(p, a, i):
        k = 1 + 0.022 * abs(math.cos(4 * a)) * step(0.40, 0.70, p.z)
        p.x *= k
        p.y *= k
        p.y -= 0.06 * step(0.40, 0.70, p.z)

    part("Hat").loft(
        [
            (0.26, 0.98, 0.96),
            (0.24, 1.15, 1.13),
            (0.32, 1.20, 1.18),
            (0.42, 1.21, 1.19),
            (0.54, 1.28, 1.26),
            (0.72, 1.33, 1.31),
            (0.92, 1.28, 1.26),
            (top - 0.12, 1.04, 1.02),
            (top - 0.02, 0.66, 0.64),
            (top, 0.28, 0.28),
        ],
        40,
        warp=panels,
    )
    part("Hat").oval((0, -0.04, top + 0.02), (0.13, 0.13, 0.07), 10, 6)
    peak(part("Band" if hat.get("band") else "Hat"), base, 0.46, drop=0.02)


def bucket_hat(part, hat, height):
    """A flat-topped crown with a short brim that slopes down all round."""
    top = height + 0.34
    part("Hat").loft(
        [
            (0.34, 1.16, 1.13),
            (0.60, 1.18, 1.15),
            (top - 0.14, 1.10, 1.07),
            (top - 0.03, 0.98, 0.95),
            (top, 0.76, 0.74),
            (top + 0.01, 0.30, 0.30),
        ],
        32,
    )
    part("Hat").loft(
        [
            (0.42, 1.08, 1.05),
            (0.26, 1.34, 1.30),
            (0.20, 1.43, 1.38),
            (0.23, 1.47, 1.42),
            (0.29, 1.43, 1.38),
            (0.44, 1.24, 1.21),
            (0.52, 1.12, 1.09),
        ],
        32,
    )
    ribbon(part, hat, 0.42, 0.15, 1.18, 1.15)
    if hat.get("emblem"):
        # Half a Poké Ball that rises from the ribbon.
        cap = Cap(1.18, 1.15, top + 1.0, lambda v: 0.56, lambda v: 0.98)
        cap.decal(part("Emblem"), [(0.44 * x, 1 - 0.78 * z) for x, z in half_disc(1.0, 1.0)])
        cap.decal(part("Hat"), [(0.17 * x, 1 - 0.32 * z) for x, z in half_disc(1.0, 1.0)], lift=0.03)


def cycle_helmet(part, hat, height):
    """A racing helmet, long at the back, with raised ridges over the top."""
    cap = Cap(1.22, 1.24, height + 0.30, lambda v: 0.26 - 0.12 * v, lambda v: 0.38 - 0.12 * v, slouch=0.10)
    shell = part("Hat")
    cap.surface(shell, "Hat", "Hat", rim=1.02)
    cloth = Surface(shell)
    for x, reach in ((0, 1.0), (-0.44, 0.92), (0.44, 0.92)):
        points = []
        for i in range(15):
            a = math.radians((-72 + 150 * i / 14) * reach)
            points.append(cloth.hit((x, 0.10, 0.30), (x * 0.45, math.sin(a), math.cos(a))))
        ridge = part("Front")
        ridge.ribbon(smooth_normals(points), 0.22, 0.045)


def crest(part, hat, height):
    """A metal band that rises to a tall plate over the forehead."""
    band = Cap(
        1.17,
        1.15,
        height + 0.34,
        lambda v: 0.34 - 0.06 * v,
        lambda v: 0.52 + 0.58 * step(-0.55, -1.0, v),
    )
    rows = []
    for t, puff in ((0.0, 0.92), (0.0, 1.0), (0.08, 1.04), (0.5, 1.055), (0.92, 1.04), (1.0, 1.0), (1.0, 0.92)):
        rows.append([band.on_band(a, t, puff) for a in angles(48)])
    part("Hat").surface(rows)
    if hat.get("emblem"):
        part("Emblem").oval(band.on_band(0, 0.45, 1.06), (0.15, 0.07, 0.19), 12, 8)


def winged_helmet(part, hat, height):
    """A close hood with cheek pieces. Plumes of hair stand out over the ears, and a long tail hangs behind."""
    cap = Cap(1.18, 1.16, height + 0.22, lambda v: 0, lambda v: 0)
    edge = math.radians(58)

    def hem(a):
        a = abs(math.remainder(a, math.tau))
        if a < edge:
            return -0.10 + 0.58 * math.sqrt(1 - (a / edge) ** 2)
        # Down to the jaw in front of the ears, and up again to the nape.
        return -0.66 + 0.10 * step(edge * 1.3, math.pi, a)

    half = [edge * q for q in (0, 0.2, 0.4, 0.58, 0.73, 0.85, 0.94, 0.985, 1.001, 1.03, 1.15)]
    half += [math.radians(d) for d in range(78, 180, 12)] + [math.pi]
    longitudes = half + [math.tau - a for a in half[-2:0:-1]]
    rows = []
    for i in range(1, 15):
        rows.append([cap.point(a, cap.crown * math.cos(math.acos(hem(a) / cap.crown) * i / 14)) for a in longitudes])
    for puff, rise in ((1.02, -0.02), (0.97, -0.03), (0.90, 0.0), (0.87, 0.10)):
        rows.append([cap.point(a, hem(a) + rise, puff) for a in longitudes])
    shell = part("Hat")
    shell.surface(rows)

    def feather(root, tip, width, bend, facing):
        a, b = Vector(root), Vector(tip)
        path = []
        for t, w in ((0, 0.35), (0.2, 0.75), (0.5, 1.0), (0.75, 0.82), (0.93, 0.35), (1, 0.04)):
            path.append((a.lerp(b, t) + Vector(bend) * (4 * t * (1 - t)), width * w))
        part("Hair").taper(path, 10, flat=0.42, facing=facing)

    for s in (-1, 1):
        for tip, w in (((1.62, 0.02, 1.22), 0.22), ((1.86, 0.10, 0.88), 0.21), ((1.78, 0.18, 0.52), 0.18)):
            feather((s * 0.90, 0.02, 0.52), (s * tip[0], tip[1], tip[2]), w, (0, 0, -0.06), (0, -1, 0.2))
    # A crest runs over the top from the brow to the nape.
    cloth = Surface(shell)
    ridge = []
    for i in range(21):
        a = math.radians(-66 + 158 * i / 20)
        at = cloth.hit((0, 0.05, 0.30), (0, math.sin(a), math.cos(a)))[0]
        ridge.append((at, 0.13 * math.sin(math.pi * (0.06 + 0.88 * i / 20)) ** 0.5))
    part("Band").taper(ridge, 12, flat=0.8, facing=(1, 0, 0))
    # The hair falls out below it, tied at the nape.
    tie = [(Vector((0, y, z)), r) for y, z, r in ((0.94, -0.28, 0.20), (1.06, -0.32, 0.28), (1.18, -0.38, 0.20))]
    part("Band").taper(tie, 14, facing=(0, 0, 1))
    full_tail(
        lambda: part("Hair"),
        (
            (1.04, -0.34, 0.16, 0.14),
            (1.22, -0.40, 0.30, 0.24),
            (1.38, -0.58, 0.50, 0.32),
            (1.44, -0.88, 0.62, 0.36),
            (1.44, -1.30, 0.62, 0.36),
            (1.42, -1.74, 0.54, 0.32),
            (1.44, -2.14, 0.40, 0.25),
            (1.54, -2.46, 0.22, 0.15),
            (1.68, -2.66, 0.04, 0.03),
        ),
    )


HEADGEAR = {
    "flowers": flowers,
    "captain": captain_hat,
    "newsboy": newsboy_cap,
    "bucket": bucket_hat,
    "helmet": cycle_helmet,
    "crest": crest,
    "winged": winged_helmet,
}
