"""A bridge of logs over a river or a path: a tile of it for every way it can stop.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/log_bridge.py

The `bridge.logs` object type (native/data/object_types.json) draws the bridges of Fortree's
tileset, on Routes 119 and 120 (0x210 to 0x21f, 0x285 to 0x29f, 0x2ef to 0x314). The game's
ground carries on under them, and the view stands one of these meshes on each tile, at the
height of the deck: `logs`, and `logs_<edges>` for each set of the tile's edges (`n`, `e`,
`s`, `w`, in that order) where the bridge stops, as modelled for a bridge running east to
west. The view turns a tile a quarter for a bridge running north to south and names the edges
as they lie before the turn.

The GBA lays two logs a tile across the bridge, #bf9187 along the top and #7d5652 at the sides,
#633f52 between them. Near each open end a band is cut round the log (#deb4a4 with a dark line
behind it). Seen from below or beside, two beams along the bridge carry the logs; the game
shows none, but a deck two tiles up in the air needs something to hold it.

The logs' top is DECK above the origin, the bridge type's stand_height: the origin is as high
as the land the bridge is walked onto from.
"""

import itertools
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

DECK = 0.1  # the logs' top above the origin: the bridge type's stand_height
LOGS = (-0.25, 0.25)  # the logs' middles
WIDE, TALL = 0.246, 0.15  # half a log's width and height: flattened, to walk on
BAND = (0.13, 0.21)  # where the band lies, in from an open end
ROUND = 0.05  # how far an open end rounds in
SEGMENTS = 12
BEAM = (0.17, 0.2)  # the beams under the logs, width and height
BEAM_Y = 0.3

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)
bark = kit.material("log_bridge_bark", "#b3857a", rough=0.9)
bark_alt = kit.material("log_bridge_bark_alt", "#a97a70", rough=0.9)
band = kit.material("log_bridge_band", "#e2bbab", rough=0.85)
cut = kit.material("log_bridge_cut", "#7a5350", rough=0.9)
beam = kit.material("log_bridge_beam", "#6a4850", rough=0.9)

CENTRE = DECK - TALL


def tube(name, x, stations, mat, cap=()):
    """A stretch of log along Y through (y, share of the full girth), closed at the ends in cap."""
    verts, faces = [], []
    for y, girth in stations:
        for k in range(SEGMENTS):
            a = math.tau * (k + 0.5) / SEGMENTS
            verts.append((x + WIDE * girth * math.cos(a), y, CENTRE + TALL * girth * math.sin(a)))
    for i in range(len(stations) - 1):
        for k in range(SEGMENTS):
            j, n = i * SEGMENTS, (k + 1) % SEGMENTS
            faces.append((j + k, j + SEGMENTS + k, j + SEGMENTS + n, j + n))
    last = (len(stations) - 1) * SEGMENTS
    if 0 in cap:
        faces.append(tuple(range(SEGMENTS)))
    if 1 in cap:
        faces.append(tuple(last + k for k in reversed(range(SEGMENTS))))
    ob = kit.from_pydata(name, verts, faces, mat)
    kit.smooth(ob, angle=50)
    return ob


def log(x, edges):
    """One log, with a band and a rounded end where the bridge's side is open."""
    mat = bark if x < 0 else bark_alt
    ends = {-1: "s" in edges, 1: "n" in edges}
    body = [0.5 - BAND[1] if ends[s] else 0.5 for s in (-1, 1)]
    yield tube("log", x, [(-body[0], 1), (body[1], 1)], mat)
    for s, open_ in ends.items():
        if not open_:
            continue

        def run(name, stations, mat, cap=False):
            stations = [(s * y, girth) for y, girth in stations]
            return tube(name, x, stations if s > 0 else stations[::-1], mat, ((1,) if s > 0 else (0,)) if cap else ())

        inner, outer = 0.5 - BAND[1], 0.5 - BAND[0]
        yield run("cut", [(inner, 1), (inner + 0.012, 0.9), (inner + 0.03, 0.9)], cut)
        yield run("band", [(inner + 0.03, 0.9), (inner + 0.03, 1.02), (outer, 1.02), (outer, 0.98)], band)
        yield run("end", [(outer, 0.98), (0.5 - ROUND, 0.98), (0.49, 0.82)], mat, cap=True)


def tile(edges):
    parts = [part for x in LOGS for part in log(x, edges)]
    for y in (-BEAM_Y, BEAM_Y):
        at = (0, y, CENTRE - TALL * 0.85 - BEAM[1] / 2)
        parts.append(kit.box("beam", (1.0, *BEAM), at, beam))
    mesh = kit.join(parts, "logs_" + edges if edges else "logs")
    kit.apply_transforms(mesh)
    return mesh


# Blender +X is east and +Y is north. Every set of open edges, named in the order n, e, s, w.
sets = ["".join(c for c in "nesw" if c in combo) for r in range(5) for combo in itertools.combinations("nesw", r)]
kit.export([tile(edges) for edges in sets], "log_bridge", out, blend)
