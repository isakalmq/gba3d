"""The white beacon on Lilycove's cape: two bulbs of plaster under a yellow lamp.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/beacon.py \
        [-- OUTDIR] [--blend FILE]                       # -> godot/assets/overworld/beacon.glb

Read off the Lilycove tileset (0x240 over 0x2a2), whose sun stands in the north west: both bulbs go from
white on top to mauve on their right and lower sides, so they are round and one white. The lamp is a
short yellow cylinder with a rounded top. The dark line between the bulbs is a narrow neck.

Units are tiles, the front faces -Y and the origin is the middle of its foot.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

NAME = "beacon"
COLOURS = {
    "white": kit.painted_metal("#eceaf8"),
    "neck": kit.painted_metal("#7d819f"),
    "lamp": "#f5ea58",
    "foot": "#8a8a94",
}

if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(kit.Palette(NAME, COLOURS, rough=0.45))
    p.lathe("foot", [(0, 0), (0.46, 0), (0.46, 0.05), (0, 0.05)])
    base = [(0, 0.04), (0.38, 0.04), (0.43, 0.16), (0.43, 0.32), (0.37, 0.48), (0.25, 0.6), (0, 0.62)]
    p.lathe("white", base, segments=28, angle=50)
    p.lathe("neck", [(0, 0.58), (0.2, 0.58), (0.17, 0.68), (0.2, 0.78), (0, 0.78)])
    bowl = [(0, 0.74), (0.2, 0.75), (0.35, 0.88), (0.45, 1.06), (0.47, 1.22), (0.42, 1.4), (0.3, 1.53), (0, 1.56)]
    p.lathe("white", bowl, segments=28, angle=50)
    p.lathe("neck", [(0, 1.5), (0.23, 1.5), (0.23, 1.6), (0, 1.6)])
    p.lathe("lamp", [(0, 1.58), (0.2, 1.58), (0.21, 1.74), (0.18, 1.88), (0.1, 1.96), (0, 1.98)], segments=20, angle=50)
    kit.export([kit.join(p.take(), NAME)], NAME, out, blend)
