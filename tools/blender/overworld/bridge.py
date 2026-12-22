"""A wooden bridge or dock over water: a tile of planks for every way a bridge can stop.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/bridge.py

The `bridge` object type (native/data/object_types.json) draws Route 104's dock by Mr.
Briney's cottage (Rustboro 0x26d, 0x26e) and the bridge over the pond in the north of the
route (0x34e, 0x34f and their ends), and any other bridge mapped to it. Its tiles are drawn
as water; WorldView3D lays one of these meshes on each, at the deck's height:

- `planks`, and `planks_<edges>` for each set of the tile's edges (`n`, `e`, `s`, `w`, in that
  order) where the bridge stops: two boards laid north to south, as across a bridge running
  east to west. WorldView3D turns a tile a quarter for a bridge running north to south and
  names the edges as they lie before the turn. Where the boards' ends are open (`n`, `s`: the
  sides of the bridge) a side board runs under them, a nail holds each board's end, and a
  post goes down into the water behind the side board. Where the bridge ends (`e`, `w`: a dock's front, the end of
  a bridge on the bank) a side board runs under the last board and there is no post.
- `planks_low` and `planks_low_<edges>`: the same without posts, for a bridge low over the
  water (the pond bridge), where posts would hardly show.
- `ripples_<edges>`, for each of those with a post: where the posts meet the water, a band of
  green weed on each and a ring of foam. WorldView3D lays them at the surface of the water
  under the tile (the `waterline` mesh), wherever it lies.
- `planks_half_<edges>`, `planks_low_half_<edges>` and `ripples_half_<edges>`: the same with
  one board, the one away from the open end (`e` or `w`): the tip of Route 104's dock (0x33d,
  0x345), whose artwork starts halfway into its tile.

The GBA draws two boards a tile (#d5b46a on the dock, #bdac6a on the pond bridge, a light
edge #decd83 and darker grain #cd9c52) with a dark gap between them, ending in a nail (a
2x2 #eee6a4 and #83838b head near each end). Under the dock's side a dark brown board
(#6a5a5a, #413931) runs below the boards' ends, and one post a tile, 4 of 16 pixels wide,
stands in the water with green weed (#73c5a4, #41b483) at its foot. Isak placed the posts
behind the side board (2026-12-19), under every other board from the dock's tip: the east one
of each tile, as the tip has only that one.
The boards' top is DECK above the origin, the tile's ground, which is the `bridge` type's
stand_height: people walk on the planks. Posts reach POST_FOOT below it, deeper than the
water under any of Hoenn's docks, so the water cuts them wherever it lies. The boards' ends
are square and unbevelled, so boards on neighbouring tiles read as one board.
"""

import itertools
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

DECK = 0.2  # the planks' top above the origin: the bridge type's stand_height
PLANK = 0.06  # the boards' thickness
GAP = 0.05  # between two boards
BOARDS = (-0.25, 0.25)  # the boards' middles
SIDE = 0.16  # the side boards' height, under the boards' ends
SIDE_THICK = 0.06
POST_R = 0.13  # the posts' radius: 0.26 wide, the GBA's 4 of 16 pixels
POST_X = -0.09  # from the middle of the board it stands under
POST_IN = SIDE_THICK + POST_R  # the post's middle in from the side: right behind the side board
POST_FOOT = -2.2  # how far the posts reach down
NAIL_R = 0.032
SEGMENTS = 10

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)
board = kit.material("bridge_board", "#d2b068", rough=0.82)
board_alt = kit.material("bridge_board_alt", "#c8a35c", rough=0.84)
side = kit.material("bridge_side", "#7a5c48", rough=0.86)
post = kit.material("bridge_post", "#6c5a4e", rough=0.9)
nail = kit.material("bridge_nail", "#c9c6bc", rough=0.45, metal=0.4)
weed = kit.material("bridge_weed", "#3fae80", rough=0.8)
foam = kit.material("bridge_foam", "#dee6ee", rough=0.6)

UNDER = DECK - PLANK  # the boards' underside


def kept(edges, half):
    """The middles of a tile's boards: both, or on a half tile the one away from its open end."""
    return tuple(x for x in BOARDS if not half or (x > 0) == ("w" in edges))


def boards(middles):
    """The boards, their long top edges chamfered and their ends square."""
    h, c = (0.5 - GAP) / 2, 0.012
    profile = [(-h, UNDER), (h, UNDER), (h, DECK - c), (h - c, DECK), (-h + c, DECK), (-h, DECK - c)]
    for x in middles:
        outline = [(u + x, v) for u, v in profile]
        yield kit.extrude("board", outline, 1.0, plane="XZ", mat=board if x < 0 else board_alt)


def plank_end(sy, posts, middles):
    """The side board under the boards' ends, their nails and the post, at the north (sy = 1)
    or south (sy = -1) side; no post on a low bridge."""
    edge = sy * (0.5 - SIDE_THICK / 2)
    at = (sum(middles) / len(middles), edge, UNDER - SIDE / 2)
    yield kit.box("side", (0.5 * len(middles), SIDE_THICK, SIDE), at, side, bevel=0.01, segments=1)
    for x in middles:
        at = (x - 0.11, sy * (0.5 - 0.08), DECK + 0.004)
        yield kit.cylinder("nail", NAIL_R, 0.014, at, nail, segments=8)
    if posts:
        height = UNDER - POST_FOOT
        at = (middles[-1] + POST_X, sy * (0.5 - POST_IN), POST_FOOT + height / 2)
        yield kit.cylinder("post", POST_R, height, at, post, segments=SEGMENTS)


def bridge_end(sx, middles):
    """The side board under the last board where the bridge ends, east (sx = 1) or west."""
    end = max(sx * x for x in middles) + 0.25
    at = (sx * (end - SIDE_THICK / 2), 0, UNDER - SIDE / 2)
    yield kit.box("end", (SIDE_THICK, 1.0, SIDE), at, side, bevel=0.01, segments=1)


def planks(edges, low=False, half=False):
    middles = kept(edges, half)
    parts = list(boards(middles))
    for edge, s in (("n", 1), ("s", -1)):
        if edge in edges:
            parts.extend(plank_end(s, not low, middles))
    for edge, s in (("e", 1), ("w", -1)):
        if edge in edges:
            parts.extend(bridge_end(s, middles))
    name = ("planks_low" if low else "planks") + ("_half" if half else "")
    mesh = kit.join(parts, name + "_" + edges if edges else name)
    kit.apply_transforms(mesh)
    return mesh


def foam_ring(cx, cy, radius, dashes, width, turn=0.0):
    """Dashes of foam round a post at the water's surface (z = 0), thinning outwards."""
    verts, faces = [], []
    steps = 4
    for i in range(dashes):
        a0 = turn + math.tau * (i + 0.15 * math.sin(i * 2.3)) / dashes
        span = math.tau / dashes * 0.68
        start = len(verts)
        for k in range(steps + 1):
            a = a0 + span * k / steps
            taper = 0.35 + 0.65 * math.sin(math.pi * k / steps)
            dx, dy = math.cos(a), math.sin(a)
            for r, z in ((radius - 0.01, 0.014 * taper + 0.006), (radius + width * taper, 0.006)):
                verts.append((cx + dx * r, cy + dy * r, z))
        for k in range(steps):
            i0 = start + 2 * k
            faces.append((i0, i0 + 1, i0 + 3, i0 + 2))
    return kit.from_pydata("foam", verts, faces, foam)


def ripples(edges, half=False):
    parts = []
    cx = kept(edges, half)[-1] + POST_X
    for edge, s in (("n", 1), ("s", -1)):
        if edge in edges:
            cy = s * (0.5 - POST_IN)
            parts.append(kit.cylinder("weed", POST_R + 0.012, 0.14, (cx, cy, 0.03), weed, segments=SEGMENTS))
            # a thin, broken ring of foam at the post
            parts.append(foam_ring(cx, cy, POST_R + 0.02, dashes=5, width=0.035))
    mesh = kit.join(parts, "ripples_" + ("half_" if half else "") + edges)
    kit.apply_transforms(mesh)
    return mesh


# Blender +X is east and +Y is north. Every set of open edges, named in the order n, e, s, w.
sets = ["".join(c for c in "nesw" if c in combo) for r in range(5) for combo in itertools.combinations("nesw", r)]
meshes = [planks(edges) for edges in sets] + [planks(edges, low=True) for edges in sets]
meshes += [ripples(edges) for edges in sets if "n" in edges or "s" in edges]
halves = [edges for edges in sets if ("e" in edges) != ("w" in edges)]
meshes += [planks(edges, low, half=True) for low in (False, True) for edges in halves]
meshes += [ripples(edges, half=True) for edges in halves if "n" in edges or "s" in edges]
kit.export(meshes, "bridge", out, blend)
