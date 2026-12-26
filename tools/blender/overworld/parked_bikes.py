"""Two of the bicycles that stand on the grass outside Mauville's cycle shop, side by side.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/parked_bikes.py \
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/parked_bikes.glb, one mesh for a row of three tiles, which holds two.

Read off the Mauville tileset (0x298-0x29a): navy tyres round gold rims, a pale blue frame that dips in
the middle, a big pale saddle and a tall handlebar whose white stem faces the viewer. The front wheel
is on the left. Bigger than the bike the player rides (bike.py), as the sprites have it: 1.3 tiles long.

Units are tiles. The origin is the middle of the three tiles, on the ground; the front faces -Y.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "tyre": "#414a6a",
    "rim": kit.metal("#d8b468"),
    "frame": kit.painted_metal("#9cb4de"),
    "stem": kit.painted_metal("#dee6ee"),
    "grip": "#414a6a",
    "saddle": "#e4eaf0",
    "steel": kit.metal("#83838b"),
}
MIDDLES = (-0.8, 0.7)  # of the two bikes, in x
Y = -0.28  # their wheels' line: the drawing has them on the tile's lower edge
R, HUB = 0.25, 0.4  # a wheel's radius and how far its hub is from the middle
TURN = math.radians(12)  # the handlebar is turned a little to the front


def bike(p, x):
    def tube(colour, points, r, segments=8):
        p.add(kit.tube("tube", [(x + u, Y + v, z) for u, v, z in points], r, p.mat(colour), segments), 60)

    for s in (-1, 1):
        at = (x + s * HUB, Y, R)
        for colour, ring, r, sides in (("tyre", R - 0.035, 0.035, 8), ("rim", R - 0.085, 0.024, 6)):
            circle = [
                (ring + r * math.cos(t), r * math.sin(t)) for t in (2 * math.pi * i / sides for i in range(sides + 1))
            ]
            p.add(kit.lathe("wheel", circle, at, p.mat(colour), 24, axis="Y"), 60)
        p.add(kit.cylinder("hub", 0.035, 0.1, at, p.mat("steel"), 8, axis="Y"), 40)
        for i in range(3):
            a = math.pi * i / 3 + 0.3
            u, z = (R - 0.09) * math.cos(a), (R - 0.09) * math.sin(a)
            tube("steel", [(s * HUB - u, 0, R - z), (s * HUB + u, 0, R + z)], 0.007, 4)
        # a mudguard over the wheel
        guard = [(s * HUB + (R + 0.03) * math.cos(t), 0, R + (R + 0.03) * math.sin(t)) for t in arc(0.25, 0.8)]
        tube("tyre", guard, 0.028, 6)
    crank, seat, head = (0.02, 0, 0.2), (0.14, 0, 0.56), (-0.27, 0, 0.62)
    tube("frame", [head, (-0.2, 0, 0.42), (-0.08, 0, 0.27), crank], 0.032)
    tube("frame", [(-0.265, 0, 0.55), (-0.1, 0, 0.44), (0.1, 0, 0.44)], 0.026)
    tube("frame", [crank, seat], 0.03)
    for v in (-0.045, 0.045):
        tube("frame", [(-0.28, v / 2, 0.52), (-HUB, v, R)], 0.02, 6)
        tube("frame", [(0.02, v, 0.2), (HUB, v, R)], 0.018, 6)
        tube("frame", [(0.12, v / 2, 0.5), (HUB, v, R)], 0.016, 6)
    # the stem and the bar across it
    c, n = math.cos(TURN), math.sin(TURN)
    tube("stem", [(-0.265, 0, 0.55), (-0.235, 0, 0.88)], 0.034)
    bar = [(0.09, -0.24, 0.9), (0.02, -0.2, 0.93), (-0.03, -0.08, 0.9), (-0.03, 0.08, 0.9)]
    bar += [(0.02, 0.2, 0.93), (0.09, 0.24, 0.9)]
    bar = [(-0.235 + u * c - v * n, u * n + v * c, z) for u, v, z in bar]
    tube("steel", bar, 0.02, 6)
    for a, b in ((bar[0], bar[1]), (bar[5], bar[4])):
        tube("grip", [a, b], 0.032, 8)
    # the saddle on its post, wide at the back
    tube("steel", [seat, (0.155, 0, 0.66)], 0.022, 6)
    shape = [(-0.13, -0.03), (0.02, -0.06), (0.09, -0.12), (0.2, -0.11), (0.23, 0), (0.2, 0.11), (0.09, 0.12)]
    shape += [(0.02, 0.06), (-0.13, 0.03)]
    p.plan("saddle", [(x + 0.13 + u, Y + v) for u, v in shape], 0.65, 0.76, 0.035)
    # cranks, pedals and the stand it leans on
    p.add(kit.cylinder("ring", 0.075, 0.02, (x + 0.02, Y - 0.05, 0.2), p.mat("steel"), 12, axis="Y"), 40)
    for s in (-1, 1):
        tube("steel", [(0.02, s * 0.06, 0.2), (0.02 + s * 0.08, s * 0.08, 0.2 - s * 0.06)], 0.013, 4)
        end = (x + 0.02 + s * 0.08, Y + s * 0.12, 0.2 - s * 0.06)
        p.box(
            "tyre", [a - b for a, b in zip(end, (0.05, 0.04, 0.012))], [a + b for a, b in zip(end, (0.05, 0.04, 0.012))]
        )
    tube("steel", [(0.08, -0.03, 0.2), (0.12, -0.17, 0.01)], 0.014, 6)


def arc(a, b, steps=8):
    """Angles from a to b half turns."""
    return [math.pi * (a + (b - a) * i / steps) for i in range(steps + 1)]


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    parts = kit.Parts(kit.Palette("parked_bikes", COLOURS, rough=0.45))
    for middle in MIDDLES:
        bike(parts, middle)
    model = kit.join(parts.take(), "parked_bikes")
    kit.apply_transforms(model)
    kit.export([model], "parked_bikes", out, blend)
