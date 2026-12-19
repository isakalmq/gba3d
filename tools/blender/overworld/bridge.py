"""A wooden bridge or dock over water, one frame mesh per connection shape and its planks.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/bridge.py

The `bridge` object type (native/data/object_types.json) draws Route 104's dock by Mr.
Briney's cottage (Rustboro 0x26d, 0x26e) and the bridge over the pond in the north of the
route (0x34e, 0x34f and their ends), and any other bridge mapped to it. Its tiles are drawn as
water; this kit stands at the deck's height on each tile:

- `single`, `end`, `straight`, `corner`, `tee` and `cross`: the frame under the planks, the
  connected kit's six pieces (docs/objects.md). Open edges, where the bridge stops, get an
  edge beam and a post down into the water at their middle; joined edges a joist from the
  centre, so the frame continues into the next tile.
- `planks`: two boards per tile, laid north to south as across a bridge running east to
  west. WorldView3D turns them a quarter for a bridge running north to south (the `across`
  mesh).

The GBA draws two boards a tile, 8 pixels each with a dark gap between them, a light
highlight along one edge and a darker grain (the dock #d5b46a, the pond bridge #bdac6a,
grain #cd9c52), and dark posts under the dock's south edge. The boards' top is DECK above
the origin, the tile's ground, which is the `bridge` type's stand_height: people walk on
the planks. Posts reach POST_FOOT below it, deeper than the water under any of Hoenn's
docks, so the water cuts them wherever it lies.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

DECK = 0.2  # the planks' top above the origin: the bridge type's stand_height
PLANK = 0.06  # the boards' thickness
GAP = 0.05  # between two boards
BEAM = 0.13  # the edge beams and joists, under the boards
BEAM_WIDTH = 0.07
POST = 0.11  # the posts' width
POST_FOOT = -2.2  # how far the posts reach down

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)
board = kit.material("bridge_board", "#d2b068", rough=0.82)
board_alt = kit.material("bridge_board_alt", "#c8a35c", rough=0.84)
beam = kit.material("bridge_beam", "#94704a", rough=0.86)
post = kit.material("bridge_post", "#6c5a4e", rough=0.9)

UNDER = DECK - PLANK  # the boards' underside, where the frame's top is


def planks():
    parts = []
    width = 0.5 - GAP
    for i, x in enumerate((-0.25, 0.25)):
        parts.append(
            kit.box(
                "board",
                (width, 1.0, PLANK),
                (x, 0, DECK - PLANK / 2),
                board if i == 0 else board_alt,
                bevel=0.012,
                segments=1,
            )
        )
    mesh = kit.join(parts, "planks")
    kit.apply_transforms(mesh)
    return mesh


def edge(side):
    """The beam and post along an open edge, side one of E N W S."""
    across = {"E": (1, 0), "N": (0, 1), "W": (-1, 0), "S": (0, -1)}[side]
    ox, oy = across
    out_at = 0.5 - BEAM_WIDTH / 2 - 0.01  # just inside the boards' ends
    size = (BEAM_WIDTH, 1.0, BEAM) if ox else (1.0, BEAM_WIDTH, BEAM)
    yield kit.box("beam", size, (ox * out_at, oy * out_at, UNDER - BEAM / 2), beam, bevel=0.01, segments=1)
    post_at = 0.5 - POST / 2 - 0.015
    height = UNDER - POST_FOOT
    yield kit.box(
        "post",
        (POST, POST, height),
        (ox * post_at, oy * post_at, POST_FOOT + height / 2),
        post,
        bevel=0.015,
        segments=1,
    )


def joist(side):
    """A joist from the tile's centre to a joined edge, under the boards."""
    ox, oy = {"E": (1, 0), "N": (0, 1), "W": (-1, 0), "S": (0, -1)}[side]
    size = (0.5, BEAM_WIDTH, BEAM) if ox else (BEAM_WIDTH, 0.5, BEAM)
    return kit.box("joist", size, (ox * 0.25, oy * 0.25, UNDER - BEAM / 2), beam)


def piece(name, joined):
    parts = [kit.box("hub", (BEAM_WIDTH, BEAM_WIDTH, BEAM), (0, 0, UNDER - BEAM / 2), beam)]
    for side in "ENWS":
        if side in joined:
            parts.append(joist(side))
        else:
            parts.extend(edge(side))
    mesh = kit.join(parts, name)
    kit.apply_transforms(mesh)
    return mesh


# Blender +X is east and +Y is north. WorldView3D turns these shapes for the other directions.
kit.export(
    [
        *(
            piece(name, joined)
            for name, joined in (
                ("single", ""),
                ("end", "E"),
                ("straight", "EW"),
                ("corner", "EN"),
                ("tee", "ENW"),
                ("cross", "ENWS"),
            )
        ),
        planks(),
    ],
    "bridge",
    out,
    blend,
)
