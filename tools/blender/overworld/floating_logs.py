"""Pacifidlog's walkways: two logs side by side, afloat, a tile of them for each half of the logs.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/floating_logs.py

The logs of Pacifidlog Town (0x250 to 0x262 of its tileset) are two tiles long, and the game changes
a log's two tiles while somebody walks on it (PacifidlogBridgePerStepCallback): it goes down as they
step onto it and comes up behind them. So there is a mesh for each half and each state: `top` and
`bottom` of the logs lying north to south, `left` and `right` of those lying east to west, and the same
with `_half` (awash) and `_sunk` (under water). WorldView3D lays them at the water's surface.

The GBA draws each log 4 px of the tile's 16 wide, pale along its middle and dark at its sides, which is
a round log in one colour, with a pale band cut round it near each end and a dark line behind that. Awash,
only its back shows, 2 px wide; sunk, there is only a broken dark streak where it lies. Foam lies along it.

The logs' tops are AFLOAT, AWASH and SUNK over the water: the stand_height of the types `logs.afloat`,
`logs.awash` and `logs.sunk` in native/data/object_types.json.
"""

import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

AFLOAT, AWASH, SUNK = 0.13, 0.05, -0.05
LOGS = (-0.25, 0.25)  # the logs' middles
R = 0.155
END = 0.95  # how far a log reaches from where its two tiles meet
BAND = (0.70, 0.79)  # the pale band, from there
SEGMENTS = 14

COLOURS = {
    "bark": "#a37f76",
    "band": "#dcbaad",
    "cut": "#5b3a44",
    "end": "#c0958a",
    "foam": "#dee6ee",
    "deep": "#2b55b4",
}


def log(p, x, top):
    """Half a log, from where the tiles meet (y = 0) north to its end."""

    def tube(colour, stations, cap=False):
        verts = []
        for y, girth in stations:
            for k in range(SEGMENTS):
                a = math.tau * (k + 0.5) / SEGMENTS
                verts.append((x + R * girth * math.cos(a), y, top - R + R * girth * math.sin(a)))
        faces = []
        for i in range(len(stations) - 1):
            for k in range(SEGMENTS):
                n = (k + 1) % SEGMENTS
                faces.append((i * SEGMENTS + k, (i + 1) * SEGMENTS + k, (i + 1) * SEGMENTS + n, i * SEGMENTS + n))
        if cap:
            last = (len(stations) - 1) * SEGMENTS
            faces.append(tuple(last + k for k in reversed(range(SEGMENTS))))
        p.add(kit.from_pydata("log", verts, faces, p.mat(colour)), 50)

    tube("bark", [(0, 1), (BAND[0] - 0.03, 1), (BAND[0] - 0.03, 0.9)])
    tube("cut", [(BAND[0] - 0.03, 0.9), (BAND[0], 0.9)])
    tube("band", [(BAND[0], 0.9), (BAND[0], 1.03), (BAND[1], 1.03), (BAND[1], 0.97)])
    tube("bark", [(BAND[1], 0.97), (END - 0.03, 0.97), (END, 0.85)])
    tube("end", [(END, 0.85), (END + 0.001, 0.85)], cap=True)


def waterline(x, top, wider):
    """Round half a log at the water's surface, from its west side about its end to its east side."""
    half = math.sqrt(max(R * R - (R - top) ** 2, 0)) + wider
    end = END + wider
    corner = 0.06
    line = [(x + half, 0), (x + half, end - corner), (x + half - corner, end)]
    return [*line, (x - half + corner, end), (x - half, end - corner), (x - half, 0)]


def streaks(p, x, seed):
    """What shows of a sunk log: broken dark dashes along it, on the water."""
    r = random.Random(seed)
    verts, faces, y = [], [], 0.0
    while y < END - 0.1:
        long = min(r.uniform(0.22, 0.42), END - y)
        w, off = r.uniform(0.07, 0.11), r.uniform(-0.03, 0.03)
        n = len(verts)
        for t, girth in ((0, 0.25), (0.2, 0.9), (0.5, 1.0), (0.8, 0.9), (1, 0.25)):
            verts += [(x + off + s * w * girth, y + long * t, 0.006) for s in (-1, 1)]
        faces += [(n + 2 * k, n + 2 * k + 1, n + 2 * k + 3, n + 2 * k + 2) for k in range(4)]
        y += long + r.uniform(0.03, 0.08)
    p.add(kit.from_pydata("streaks", verts, faces, p.mat("deep")))


def half(p, name, turns, state, top):
    """One tile: the half of the logs that ends north, turned to where it lies and moved so that the
    tile's middle is at the origin."""
    for i, x in enumerate(LOGS):
        seed = 7 * i + turns
        if state == "_sunk":
            streaks(p, x, seed)
            line = waterline(x, 0.02, 0.03)
            p.add(kit.foam_line(line, p.mat("foam"), seed, dash=0.2, gap=0.3, width=0.022))
            continue
        log(p, x, top)
        wide = 0.035 if not state else 0.025
        p.add(kit.foam_line(waterline(x, top, 0), p.mat("foam"), seed, dash=0.34, gap=0.09, width=wide))
    mesh = kit.join(p.take(), name + state)
    kit.apply_transforms(mesh)
    mesh.location.y = -0.5
    kit.apply_transforms(mesh)
    mesh.rotation_euler.z = turns * math.pi / 2
    kit.apply_transforms(mesh)
    return mesh


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    p = kit.Parts(kit.Palette("floating_logs", COLOURS, rough=0.9))
    meshes = [
        half(p, name, turns, state, top)
        for state, top in (("", AFLOAT), ("_half", AWASH), ("_sunk", SUNK))
        for name, turns in (("top", 0), ("left", 1), ("bottom", 2), ("right", 3))
    ]
    kit.export(meshes, "floating_logs", out, blend)
