"""One of Pacifidlog's floating logs, two tiles long, in the parts the game moves.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/floating_logs.py

The walkways of Pacifidlog Town (0x250 to 0x262 of its tileset) are pairs of logs side by side. The GBA
swaps their tiles as somebody walks on them (PacifidlogBridgePerStepCallback): afloat, awash, sunk. Here
each log is a body that the player's weight pushes down and that bobs back up (client/src/floats.hpp), so
it is modelled once, lying north to south, and moved:

- `log`: the log itself, its top at height 0.
- `foam`: along its sides and round its ends, at the water's surface (height 0). It stays there while the log
  moves, drawn in to where the log's sides meet the water.
- `deep`: what is seen of a sunk log, as the water can't be seen through: broken dark streaks. They are low
  mounds, so that they widen as they come up through the surface when the log goes under.

The GBA draws each log 4 px of the tile's 16 wide, pale along its middle and dark at its sides, which is
a round log in one colour, with a pale band cut round it near each end and a dark line behind that. Sunk,
there is only a broken dark streak where it lies. Foam lies along it.

R and AFLOAT are the `girth` and `stand_height` of the type `logs` in native/data/object_types.json.
"""

import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

AFLOAT = 0.13  # how high its top floats over the water
R = 0.155
END = 0.95  # how far it reaches from its middle, where its two tiles meet
BAND = (0.70, 0.79)  # the pale bands, from there
SEGMENTS = 14

COLOURS = {
    "bark": "#a37f76",
    "band": "#dcbaad",
    "cut": "#5b3a44",
    "end": "#c0958a",
    "foam": "#dee6ee",
    "deep": "#2b55b4",
}


def log(p):
    def tube(stations):
        verts = []
        for y, girth in stations:
            for k in range(SEGMENTS):
                a = math.tau * (k + 0.5) / SEGMENTS
                verts.append((R * girth * math.cos(a), y, -R + R * girth * math.sin(a)))
        faces = []
        for i in range(len(stations) - 1):
            for k in range(SEGMENTS):
                n = (k + 1) % SEGMENTS
                quad = (i * SEGMENTS + k, (i + 1) * SEGMENTS + k, (i + 1) * SEGMENTS + n, i * SEGMENTS + n)
                faces.append(quad if stations[-1][0] > stations[0][0] else quad[::-1])
        return verts, faces

    p.add(kit.from_pydata("log", *tube([(-BAND[0] + 0.03, 1), (BAND[0] - 0.03, 1)]), p.mat("bark")), 50)
    for s in (-1, 1):
        rings = [
            ("cut", [(BAND[0] - 0.03, 1), (BAND[0] - 0.03, 0.9), (BAND[0], 0.9)]),
            ("band", [(BAND[0], 0.9), (BAND[0], 1.03), (BAND[1], 1.03), (BAND[1], 0.97)]),
            ("bark", [(BAND[1], 0.97), (END - 0.03, 0.97), (END, 0.85)]),
        ]
        for colour, stations in rings:
            p.add(kit.from_pydata("log", *tube([(s * y, g) for y, g in stations]), p.mat(colour)), 50)
        verts, _ = tube([(s * END, 0.85)])
        cap = tuple(range(SEGMENTS))
        p.add(kit.from_pydata("log", verts, [cap[::-1] if s > 0 else cap], p.mat("end")))
    return done(p, "log")


def foam(p):
    half, corner = math.sqrt(R * R - (R - AFLOAT) ** 2), 0.06
    line = [(half, -END + corner), (half, END - corner), (half - corner, END), (-half + corner, END)]
    line += [(-half, END - corner), (-half, -END + corner), (-half + corner, -END), (half - corner, -END), line[0]]
    p.add(kit.foam_line(line, p.mat("foam"), 3, dash=0.34, gap=0.09, width=0.035))
    return done(p, "foam")


def deep(p):
    r = random.Random(4)
    y = -END + 0.05
    while y < END - 0.15:
        long, w, off = min(r.uniform(0.22, 0.42), END - y), r.uniform(0.07, 0.11), r.uniform(-0.025, 0.025)
        verts, across = [], (-1, -0.6, 0, 0.6, 1)
        stations = ((0, 0.2), (0.2, 0.85), (0.5, 1.0), (0.8, 0.85), (1, 0.2))
        for t, girth in stations:
            for s in across:
                verts.append((off + s * w * girth, y + long * t, 0.004 + 0.034 * girth * (1 - s * s)))
        faces = []
        for i in range(len(stations) - 1):
            for k in range(len(across) - 1):
                a = i * len(across) + k
                faces.append((a, a + 1, a + 1 + len(across), a + len(across)))
        p.add(kit.from_pydata("streak", verts, faces, p.mat("deep")), 80)
        y += long + r.uniform(0.03, 0.08)
    return done(p, "deep")


def done(p, name):
    mesh = kit.join(p.take(), name)
    kit.apply_transforms(mesh)
    return mesh


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(kit.Palette("floating_logs", COLOURS, rough=0.9))
    kit.export([log(p), foam(p), deep(p)], "floating_logs", out, blend)
