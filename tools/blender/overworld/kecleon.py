"""Kecleon, the Pokémon that stands about on some routes, unseen until the Devon Scope shows it.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/kecleon.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/kecleon.glb. Read off its sprite (pokemon/kecleon.png, 14 pixels across and
15 high): a big green head with a blunt snout, a pale ridge round each eye that runs up and back into a
horn, a green spike beside each, a pale lip, small arms, pale fingers and toes, a red zigzag across its
belly and a tail rolled up behind it. The sprite's darker greens are its shaded side.

Units are tiles, the front faces -Y, and the origin is on the ground in the middle of the tile.
"""

import math
import sys
from pathlib import Path

from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {"green": "#6fb018", "pale": "#ffcf94", "red": "#c0452f", "black": "#15161c"}


def ball(at, size, turn=0.0):
    """An ellipsoid of half sizes `size`, tipped forward by `turn`."""
    ob = kit.sphere("ball", 1, at, None, 24, 14, size)
    ob.rotation_euler.x = turn
    return ob


def limb(*points):
    """Balls along a bent line of (x, y, z, radius), close enough to melt into one limb."""
    balls = []
    for p, q in zip(points, points[1:]):
        steps = max(2, math.ceil((Vector(q[:3]) - Vector(p[:3])).length / (0.35 * min(p[3], q[3]))))
        balls += [[a + (b - a) * k / steps for a, b in zip(p, q)] for k in range(steps)]
    return [ball(b[:3], [b[3]] * 3) for b in [*balls, points[-1]]]


def both(points):
    """`limb` on either side of the body."""
    return [b for s in (-1, 1) for b in limb(*[(s * x, y, z, r) for x, y, z, r in points])]


def melt(p, colour, balls, faces, voxel=0.013, soft=8):
    """One smooth skin of about `faces` triangles over all the `balls`."""
    ob = kit.join(balls, "skin")
    kit.apply_transforms(ob)
    remesh = ob.modifiers.new("Melt", "REMESH")
    remesh.mode, remesh.voxel_size = "VOXEL", voxel
    smooth = ob.modifiers.new("Soft", "SMOOTH")
    smooth.factor, smooth.iterations = 0.5, soft
    ob = kit.join([ob], "skin")
    fewer = ob.modifiers.new("Fewer", "DECIMATE")
    fewer.ratio = min(1.0, faces / (2 * len(ob.data.polygons)))
    ob = kit.join([ob], "skin")
    p.palette.paint(ob, colour)
    return p.add(ob, 180)


def kecleon():
    p = kit.Parts(kit.Palette("kecleon", COLOURS, rough=0.55))
    head = [
        ball((0, 0.02, 0.68), (0.285, 0.26, 0.225)),
        ball((0, -0.16, 0.635), (0.215, 0.18, 0.14)),  # its snout
        ball((0, 0.08, 0.76), (0.17, 0.20, 0.17), -0.4),  # its brow, up to the back of the head
    ]
    body = [
        ball((0, 0.05, 0.29), (0.205, 0.185, 0.23)),
        ball((0, 0.03, 0.44), (0.15, 0.14, 0.15)),
    ]
    spikes = both([(0.20, 0.08, 0.76, 0.080), (0.30, 0.11, 0.83, 0.050), (0.375, 0.13, 0.88, 0.022)])
    arms = both([(0.13, 0.0, 0.41, 0.060), (0.225, -0.06, 0.34, 0.052), (0.235, -0.14, 0.345, 0.050)])
    legs = both([(0.12, 0.05, 0.17, 0.100), (0.15, 0.0, 0.07, 0.075), (0.155, -0.08, 0.05, 0.055)])
    skin = melt(p, "green", head + body + spikes + arms + legs, 3000, soft=14)

    # the tail leaves the body low, and is rolled up and forwards behind it
    roll, middle = [(0, 0.16, 0.20, 0.085), (0, 0.27, 0.13, 0.075)], (0.40, 0.32)
    for k in range(33):
        a, r = math.radians(-115 + 25 * k), 0.21 - 0.0066 * k
        roll.append((0.02 * math.sin(a), middle[0] + r * math.cos(a), middle[1] + r * math.sin(a), 0.062 - 0.0010 * k))
    melt(p, "green", limb(*roll), 1100, 0.012, 3)

    # the eyes stand out, looking ahead and up, each in a pale ridge that ends in a horn
    ridge = [
        (0.185, -0.160, 0.745, 0.084),
        (0.195, -0.100, 0.805, 0.064),
        (0.180, 0.000, 0.880, 0.054),
        (0.160, 0.095, 0.935, 0.038),
        (0.150, 0.170, 0.970, 0.020),
    ]
    melt(p, "pale", both(ridge), 900, 0.011, 5)
    for s in (-1, 1):
        eye = ball((s * 0.196, -0.212, 0.787), (0.038, 0.030, 0.066), -0.75)
        kit.apply_transforms(eye)
        p.add(p.palette.paint(eye, "black"), 180)
        for x in (-0.026, 0.026):  # its fingers and toes
            for at, r in (((s * 0.235 + x, -0.182, 0.34), 0.024), ((s * 0.157 + x * 1.15, -0.128, 0.035), 0.030)):
                p.add(kit.sphere("toe", r, at, p.mat("pale"), 10, 6), 180)

    # what lies on its skin: a point ahead of it at (x, z) is moved back onto it
    def on_skin(x, z, out):
        hit, at, normal, _ = skin.ray_cast((x, -1, z), (0, 1, 0))
        if not hit:
            sys.exit(f"nothing of its skin at {x}, {z}")
        return at + normal * out

    lip = [on_skin(0.017 * k, 0.585 + 0.055 * (k / 11) ** 2, 0.0) for k in range(-11, 12)]
    p.add(kit.tube("lip", lip, 0.021, p.mat("pale"), 8))
    corners = [(-0.165, 0.33), (-0.11, 0.265), (-0.055, 0.33), (0, 0.265), (0.055, 0.33), (0.11, 0.265), (0.165, 0.33)]
    zigzag = [
        (a[0] + (b[0] - a[0]) * t / 4, a[1] + (b[1] - a[1]) * t / 4)
        for a, b in zip(corners, corners[1:])
        for t in range(4)
    ]
    p.add(kit.tube("zigzag", [on_skin(x, z, 0.0) for x, z in [*zigzag, corners[-1]]], 0.019, p.mat("red"), 8))
    return p


def main():
    kit.reset()
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    p = kecleon()
    kit.export([kit.join(p.take(), "kecleon")], "kecleon", out, blend)


if __name__ == "__main__":
    main()
