"""The worn steps cut in the General tileset's brown rock (0x0e8): Routes 111, 115 and 119.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/rock_stairs.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/rock_stairs.glb.

Read off the sprite, 16 x 16 px, which draws one step for the whole tile, in the rock's own colours: from the
north a dark hollow (#bd948b), the tread (#deb4a4), its pale worn lip (#eed5cd), and a dark band (#9c7373)
below it, the riser. So a tile is one sharp step half a tile high and behind its tread a soft rise to the
next one. Nothing in it is straight: the lip is worn down in the middle.

Units are tiles and the front faces -Y. The origin is the tile's middle at the foot of the cliff, and the flight
is set back into the cliff like stairs.py's, for the same "risers" in native/data/object_types.json. The same
wave runs along the front and the back edge, so that tiles stack.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "lip": "#efc4b2",
    "tread": "#dc9c86",
    "hollow": "#c58c7c",
    "riser": "#966668",
}
RECESS, HALF, BOTTOM, LIFT = 0.35, 0.55, -0.05, 0.01
COLUMNS = 13
# The step from the side, (y from the riser's foot, z, the colour up to the next point), and how much of the
# middle's wear each point takes
PROFILE = [
    (0.0, 0.0, "riser", 0.0),
    (0.03, 0.2, "riser", 0.2),
    (0.045, 0.33, "tread", 0.6),
    (0.065, 0.42, "tread", 1.0),
    (0.1, 0.475, "lip", 1.0),
    (0.14, 0.495, "lip", 1.0),
    (0.22, 0.5, "tread", 1.0),
    (0.33, 0.51, "hollow", 0.8),
    (0.4, 0.57, "hollow", 0.4),
    (0.47, 0.7, "hollow", 0.1),
    (0.53, 0.85, "hollow", 0.0),
    (0.58, 0.95, "tread", 0.0),
    (0.63, 1.012, "tread", 0.0),
    (1.0, 1.006, "tread", 0.0),
]


def wave(x):
    return 0.028 * math.sin(7.3 * x + 0.8) + 0.016 * math.sin(15.1 * x + 2.0)


def build(p):
    verts, faces, cells = [], [], []
    for i in range(COLUMNS):
        x = -HALF + 2 * HALF * i / (COLUMNS - 1)
        worn, bow = 0.05 * (1 - (x / HALF) ** 2), 0.1 * (x / HALF) ** 4
        for k, (y, z, _, wear) in enumerate(PROFILE):
            side = 0.012 * math.sin(2.1 * k) if i in (0, COLUMNS - 1) else 0  # the ends are rough
            verts.append((x + side, RECESS - 0.5 + y + wave(x) + bow * wear, z + LIFT - worn * wear))
        verts += [(x, RECESS + 0.5 + wave(x), BOTTOM), (x, RECESS - 0.5 + wave(x), BOTTOM)]
    n = len(PROFILE) + 2
    colours = [colour for _, _, colour, _ in PROFILE[:-1]] + ["hollow", "hollow", "riser"]
    for i in range(COLUMNS - 1):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            faces.append((a, a + n, b + n, b))
            cells.append(colours[k])
    faces += [tuple(range(n))[::-1], tuple(range((COLUMNS - 1) * n, COLUMNS * n))]
    cells += ["hollow", "hollow"]
    ob = p.add(kit.from_pydata("steps", verts, faces, p.mat("hollow")), 60)
    for colour in COLOURS:
        p.repaint(ob, colour, {i for i, c in enumerate(cells) if c == colour})


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(kit.Palette("rock_stairs", COLOURS, rough=0.9))
    build(p)
    kit.export([kit.join(p.take(), "rock_stairs")], "rock_stairs", out, blend)


main()
