"""Slateport's little white lighthouse on the lawn by the beach.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/slateport_lighthouse.py \
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/slateport_lighthouse.glb

Read off the Slateport tileset (0x246 0x247 over 0x24e-0x25f, two tiles by four), whose sun stands in
the north west. It is all white and all round: the lilac bands lie on the lower, south eastern side of each
part, so they are shade. From the ground up: a broad round step, a body that swells and narrows
to a neck, a gallery as wide as the step, a lantern room with a window on every side, set
back, and a cap with a ball on it. Over the step is one small window that narrows downwards.

Units are tiles, the front faces -Y, and the origin is the middle of its foot.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

NAME = "slateport_lighthouse"
COLOURS = {"white": "#f1eff7", "frame": "#7d8298"}
STEP = ((0, 0), (0.92, 0), (0.97, 0.05), (0.97, 0.2), (0.93, 0.27), (0.84, 0.3), (0, 0.3))
BODY = (
    (0, 0.28),
    (0.72, 0.28),
    (0.76, 0.45),
    (0.75, 0.68),
    (0.68, 0.95),
    (0.6, 1.25),
    (0.56, 1.6),
    (0.57, 1.85),
    (0, 1.85),
)
GALLERY = (
    (0, 1.78),
    (0.58, 1.78),
    (0.78, 1.9),
    (0.93, 2.06),
    (0.98, 2.2),
    (0.96, 2.32),
    (0.9, 2.38),
    (0.76, 2.4),
    (0, 2.4),
)
CAP = ((0, 2.92), (0.72, 2.92), (0.73, 2.97), (0.69, 3.04), (0.56, 3.13), (0.4, 3.18), (0.3, 3.2), (0, 3.2))
BALL = ((0, 3.18), (0.29, 3.18), (0.325, 3.28), (0.32, 3.42), (0.25, 3.57), (0.13, 3.66), (0, 3.68))
ROOM = 0.73  # the lantern room's radius
WINDOWS = 8


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(kit.Palette(NAME, COLOURS, rough=0.5), glass=kit.material("glass", base="#343a5c", rough=0.2))
    p.lathe("white", STEP, segments=36)
    body = p.lathe("white", BODY, segments=36)
    p.lathe("white", GALLERY, segments=36)
    p.lathe("white", CAP, segments=36)
    p.lathe("white", BALL, segments=24)
    keyhole = [(-0.1, 0), (0.1, 0), (0.2, 0.18), (0.2, 0.36), (-0.2, 0.36), (-0.2, 0.18)]
    p.recess([body], "frame", keyhole, (0, -0.62, 1.05), 0.05)
    p.recess([body], "glass", [(0.8 * x, 0.03 + 0.85 * z) for x, z in keyhole], (0, -0.62, 1.05), 0.14)
    kit.smooth(body, 35)
    # the lantern room: glass, behind a sill, a lintel and a post between every two windows
    p.lathe("glass", [(0, 2.38), (ROOM - 0.1, 2.38), (ROOM - 0.1, 2.95), (0, 2.95)], segments=32)
    for z0, z1 in ((2.38, 2.46), (2.86, 2.94)):
        p.lathe("white", [(0, z0), (ROOM, z0), (ROOM, z1), (0, z1)], segments=32)
    for i in range(WINDOWS):
        middle = 2 * math.pi * (i + 0.5) / WINDOWS - math.pi / 2
        turns = [middle + d for d in (-0.13, -0.043, 0.043, 0.13)]
        outline = [(ROOM * math.cos(t), ROOM * math.sin(t)) for t in turns]
        outline += [((ROOM - 0.14) * math.cos(t), (ROOM - 0.14) * math.sin(t)) for t in reversed(turns)]
        p.plan("white", outline, 2.42, 2.9)
    kit.export([kit.join(p.take(), NAME)], NAME, out, blend)
