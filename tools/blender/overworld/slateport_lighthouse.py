"""Slateport's little white lighthouse on the lawn by the beach.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/slateport_lighthouse.py \
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/slateport_lighthouse.glb

Read off the Slateport tileset (0x246 0x247 over 0x24e-0x25f, two tiles by four), whose sun stands in
the north west. It is all white and all round. The lilac bands lie on the lower side of each part, so they
are shade; the light in the 3D view is too even to draw them, so each part has a lilac lower edge. From the
ground up: a broad round step, a body that swells and narrows to a neck, a gallery as wide as the step with
a low wall round it, a lantern room with a window on every side, set back, and a cap with a ball on it. Over
the step is one small window that narrows downwards.

Units are tiles, the front faces -Y, and the origin is the middle of its foot.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

NAME = "slateport_lighthouse"
COLOURS = {"white": "#f6f5fa", "shade": "#bfaee0", "frame": "#7d8298"}
# Each part is white above a lilac lower edge, and overhangs what is below it: (colour, outline of radius and height)
PARTS = (
    ("shade", ((0, 0), (0.97, 0), (0.97, 0.16), (0, 0.16))),  # the step
    ("white", ((0, 0.14), (0.99, 0.14), (0.99, 0.25), (0.95, 0.30), (0, 0.30))),
    ("shade", ((0, 0.28), (0.82, 0.28), (0.82, 0.37), (0, 0.37))),  # the foot of the body
    ("shade", ((0, 1.50), (0.572, 1.50), (0.58, 1.86), (0, 1.86))),  # the neck, under the gallery
    ("shade", ((0, 1.80), (0.57, 1.80), (0.80, 1.92), (0.97, 2.08), (0.97, 2.22), (0, 2.22))),  # the gallery
    (
        "white",
        ((0, 2.20), (0.99, 2.20), (0.99, 2.36), (0.96, 2.40), (0.86, 2.40), (0.84, 2.37), (0.84, 2.28), (0, 2.28)),
    ),
    ("shade", ((0, 2.88), (0.80, 2.88), (0.82, 2.98), (0, 2.98))),  # the cap's eaves
    ("white", ((0, 2.965), (0.82, 2.965), (0.82, 3.02), (0.74, 3.09), (0.58, 3.16), (0.42, 3.20), (0, 3.21))),
    ("shade", ((0, 3.18), (0.37, 3.18), (0.37, 3.29), (0, 3.29))),  # the ball's collar
    ("white", ((0, 3.27), (0.28, 3.27), (0.32, 3.36), (0.32, 3.46), (0.25, 3.60), (0.13, 3.69), (0, 3.71))),
)
BODY = ((0, 0.35), (0.76, 0.35), (0.77, 0.50), (0.75, 0.72), (0.68, 0.97), (0.6, 1.25), (0.56, 1.6), (0, 1.6))
ROOM = 0.73  # the lantern room's radius
WINDOWS = 8


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(kit.Palette(NAME, COLOURS, rough=0.5), glass=kit.material("glass", base="#343a5c", rough=0.2))
    for colour, outline in PARTS:
        p.lathe(colour, outline, segments=36)
    body = p.lathe("white", BODY, segments=36)
    keyhole = [(-0.1, 0), (0.1, 0), (0.2, 0.18), (0.2, 0.36), (-0.2, 0.36), (-0.2, 0.18)]
    p.recess([body], "frame", keyhole, (0, -0.62, 1.05), 0.05)
    p.recess([body], "glass", [(0.8 * x, 0.03 + 0.85 * z) for x, z in keyhole], (0, -0.62, 1.05), 0.14)
    kit.smooth(body, 35)
    # the lantern room: glass, behind a sill, a lintel and a post between every two windows
    p.lathe("glass", [(0, 2.26), (ROOM - 0.1, 2.26), (ROOM - 0.1, 2.95), (0, 2.95)], segments=32)
    for z0, z1 in ((2.27, 2.44), (2.84, 2.92)):
        p.lathe("white", [(0, z0), (ROOM, z0), (ROOM, z1), (0, z1)], segments=32)
    for i in range(WINDOWS):
        middle = 2 * math.pi * (i + 0.5) / WINDOWS - math.pi / 2
        turns = [middle + d for d in (-0.13, -0.043, 0.043, 0.13)]
        outline = [(ROOM * math.cos(t), ROOM * math.sin(t)) for t in turns]
        outline += [((ROOM - 0.14) * math.cos(t), (ROOM - 0.14) * math.sin(t)) for t in reversed(turns)]
        p.plan("white", outline, 2.4, 2.9)
    kit.export([kit.join(p.take(), NAME)], NAME, out, blend)
