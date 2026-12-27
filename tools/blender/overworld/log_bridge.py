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
behind it). The logs are round, the two of them not quite as thick, and show the wood's rings
where they are sawn off. Seen from below or beside, two beams along the bridge carry them; the
game shows none, but a deck two tiles up in the air needs something to hold it.

The logs' top is DECK above the origin, the bridge type's stand_height: the origin is as high
as the land the bridge is walked onto from. They lie on that land's edge with no more than their
underside in it, so people step up onto them.
"""

import itertools
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

DECK = 0.37  # the logs' top above the origin: the bridge type's stand_height
LOGS = (-0.25, 0.25)  # the logs' middles
RADIUS = (0.246, 0.238)  # of the west log and the east one
BAND = (0.13, 0.21)  # where the band lies, in from an open end
ROUND = 0.03  # how far an open end rounds in
RINGS = (
    (0.90, "ring"),
    (0.82, "face"),
    (0.50, "ring"),
    (0.43, "face"),
)  # the sawn end: share of the girth, colour inside
SEGMENTS = 16
BEAM = (0.17, 0.2)  # the beams under the logs, width and height
BEAM_Y = 0.3

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)
COLOURS = {
    "bark": kit.wood("#b3857a"),
    "bark_alt": kit.wood("#a97a70"),
    "band": "#e2bbab",
    "cut": "#7a5350",
    "face": "#d3a996",
    "ring": "#a87a6c",
    "beam": kit.wood("#6a4850"),
}
palette = kit.Palette("log_bridge", COLOURS, rough=0.9)
bark, bark_alt, band, cut, beam = (palette[c] for c in ("bark", "bark_alt", "band", "cut", "beam"))


def radius(x):
    return RADIUS[x > 0]


def tube(name, x, stations, mat, cap=()):
    """A stretch of log along Y through (y, share of the full girth), closed at the ends in cap."""
    r = radius(x)
    verts, faces = [], []
    for y, girth in stations:
        for k in range(SEGMENTS):
            a = math.tau * (k + 0.5) / SEGMENTS
            verts.append((x + r * girth * math.cos(a), y, DECK - r + r * girth * math.sin(a)))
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
        yield run("end", [(outer, 0.98), (0.492 - ROUND, 0.98), (0.492, RINGS[0][0])], mat)
        for i, (girth, colour) in enumerate(RINGS):
            inner_girth = RINGS[i + 1][0] if i + 1 < len(RINGS) else None
            stations = [(0.492, girth), (0.492, inner_girth or 0.001)]
            yield run("sawn", stations, palette[colour], cap=not inner_girth)


def tile(edges):
    parts = [part for x in LOGS for part in log(x, edges)]
    for y in (-BEAM_Y, BEAM_Y):
        at = (0, y, DECK - 1.9 * RADIUS[0] - BEAM[1] / 2)
        parts.append(kit.box("beam", (1.0, *BEAM), at, beam))
    mesh = kit.join(parts, "logs_" + edges if edges else "logs")
    kit.apply_transforms(mesh)
    return mesh


# Blender +X is east and +Y is north. Every set of open edges, named in the order n, e, s, w.
sets = ["".join(c for c in "nesw" if c in combo) for r in range(5) for combo in itertools.combinations("nesw", r)]
kit.export([tile(edges) for edges in sets], "log_bridge", out, blend)
