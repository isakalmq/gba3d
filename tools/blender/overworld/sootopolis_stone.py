"""The stonework of Sootopolis City's terraces: the low walls along them, the steps between them, and
the gate and round-headed posts in front of the Cave of Origin.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/sootopolis_stone.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all four to godot/assets/overworld, or only --variant's:

  sootopolis_wall   a mesh per tile of wall (WALLS below; 0x240-0x242, 0x246, 0x247, 0x24e-0x26f)
  sootopolis_steps  a tile of the flights cut into the cliffs (0x244, 0x245)
  sootopolis_gate   the cave's gate, its middle the middle of the row its front legs stand on (0x228-0x232)
  sootopolis_post   two posts side by side (0x280)

Read off the Sootopolis tileset, 16 px a tile, whose sun stands in the north west:

- A wall's pale strip is its top and the dark one below it its south side, with a shadow at its foot: one
  stone. It isn't in the middle of its tile: a wall from west to east stands a little south of it, one from
  north to south east or west of it, as the terrace it belongs to lies west or east. Beside a flight of
  steps the wall ends a little way out over them.
- The gate is a ring of stone lying level on legs, seen from above: all its pale parts are its top, with a
  dark side below the front and the back bar, and the front legs show below it. People walk
  under the front bar. The back legs are hidden behind it, so they are made up.
- A post's head is a half-round block, whose front hangs over the post: hence the dark arch and the shadow
  under it.

Units are tiles and the front faces -Y.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "cream": "#eeeed5",
    "wall": "#c3c3a1",
    "tread": "#dedeb4",
    "white": "#fbfbf4",
    "riser": "#bdbd9a",
}
TOP = 0.5  # how high a wall is
COPING = 0.09  # its coping's thickness, and how far that stands out
LIP = 0.025
HALF = 0.155  # half its thickness
ROW = -0.155  # the y of a wall from west to east
WEST, EAST = -0.25, 0.27  # the x of one from north to south
JOIN = 0.54  # where a wall that carries on ends: a little inside the next tile
END = 0.47  # and where one stops
FOOT = -0.12  # how far the stone goes into the ground
# Each piece: the x of its run north to south (or None), its end north or south, then the ends of its run
# from west to east (or None). An end is JOIN where the wall carries on into the next tile.
WALLS = {
    "end_w": (None, None, (-END, JOIN)),
    "middle": (None, None, (-JOIN, JOIN)),
    "end_e": (None, None, (-JOIN, END)),
    "west": (WEST, (-JOIN, JOIN), None),
    "east": (EAST, (-JOIN, JOIN), None),
    "end_s": (EAST, (-0.4, JOIN), None),
    "nw_west": (WEST, (-JOIN, None), (None, JOIN)),
    "nw_west_end": (WEST, (-JOIN, None), (None, END)),
    "nw_east": (EAST, (-JOIN, None), (None, JOIN)),
    "ne_west": (WEST, (-JOIN, None), (-JOIN, None)),
    "ne_east": (EAST, (-JOIN, None), (-JOIN, None)),
    "ne_east_end": (EAST, (-JOIN, None), (-END, None)),
    "sw_east": (EAST, (None, JOIN), (None, JOIN)),
    "se_west": (WEST, (None, JOIN), (-JOIN, None)),
    # The wall's end beside a flight of steps, on the cliff's own tile: its heights count from the
    # ground above the cliff, and its foot reaches the ground below
    "steps_west": (WEST, (0.12, JOIN), None),
    "steps_east": (EAST, (0.12, JOIN), None),
}
STEPS = 2  # a tile of a flight, one tile high
RECESS = 0.35  # how far a flight is set back into its cliff, as stairs.py's
RING = (1.94, 0.33)  # half the gate's width, and its bars' width
GATE = (-0.3, 2.1)  # its front and its back
BARS = (1.74, 2.12)  # the height of its bars


def outline(piece):
    """A wall's outline from above, counter-clockwise."""
    x, run, across = WALLS[piece]
    if across is None:
        return [(x - HALF, run[0]), (x + HALF, run[0]), (x + HALF, run[1]), (x - HALF, run[1])]
    if x is None:
        return [(across[0], ROW - HALF), (across[1], ROW - HALF), (across[1], ROW + HALF), (across[0], ROW + HALF)]
    south = run[1] is None  # which way it turns: it goes on to the south, and to the east
    east = across[0] is None
    sy, sx = (-1 if south else 1), (1 if east else -1)
    far_y, far_x = (run[0] if south else run[1]), (across[1] if east else across[0])
    points = [
        (x - sx * HALF, ROW - sy * HALF),
        (far_x, ROW - sy * HALF),
        (far_x, ROW + sy * HALF),
        (x + sx * HALF, ROW + sy * HALF),
        (x + sx * HALF, far_y),
        (x - sx * HALF, far_y),
    ]
    return points if sx * sy > 0 else points[::-1]


def grown(points, by):
    """An outline of right angles, moved out by `by` except where it carries on into the next tile."""
    out = []
    for before, (x, y), after in zip(points[-1:] + points, points, points[1:] + points[:1]):
        for a, b in ((before, (x, y)), ((x, y), after)):
            dx, dy = b[0] - a[0], b[1] - a[1]
            if abs(dy) > abs(dx):  # a side facing east or west
                if abs(a[0]) < JOIN - 1e-6:
                    new_x = a[0] + math.copysign(by, dy)
                else:
                    new_x = a[0]
            elif abs(a[1]) < JOIN - 1e-6:
                new_y = a[1] - math.copysign(by, dx)
            else:
                new_y = a[1]
        out.append((new_x, new_y))
    return out


def layers(p, colour, rings):
    """A solid from outlines at heights, [(outline, z), ...], from its foot to its top."""
    n = len(rings[0][0])
    verts = [(x, y, z) for points, z in rings for x, y in points]
    faces = [
        (k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i)
        for k in range(len(rings) - 1)
        for i in range(n)
    ]
    faces += [tuple(range(n))[::-1], tuple(range((len(rings) - 1) * n, len(rings) * n))]
    p.add(kit.from_pydata("stone", verts, faces, p.mat(colour)))


def wall(p, out, blend):
    pieces = []
    for name in WALLS:
        points = outline(name)
        foot = FOOT - 1 if name.startswith("steps") else FOOT
        low = TOP - COPING
        layers(p, "wall", [(points, foot), (points, low + 0.01)])
        coping = [(grown(points, 0), low), (grown(points, LIP), low + 0.012), (grown(points, LIP), TOP - 0.025)]
        layers(p, "cream", [*coping, (grown(points, LIP - 0.03), TOP)])
        pieces.append(kit.join(p.take(), name))
        kit.apply_transforms(pieces[-1])
    kit.export(pieces, "sootopolis_wall", out, blend)


def steps(p, out, blend):
    """Two steps a tile, their pale edges rounded. The flight's sides are flat, so tiles join. Its risers
    stand where "risers" in native/data/object_types.json says, for people to step up there."""
    size = 1 / STEPS
    back = 0.5 + RECESS
    for k in range(STEPS):
        y, z = RECESS - 0.5 + k * size, (k + 1) * size + 0.01
        p.box("riser", (-0.5, y + 0.012, -0.05), (0.5, back, z - 0.04))
        p.side("tread", [(y + 0.05, z - 0.05), (back, z - 0.05), (back, z), (y + 0.05, z)], -0.5, 0.5)
        nose = [(y + 0.09, z - 0.06), (y + 0.09, z + 0.002), (y + 0.02, z + 0.002), (y, z - 0.018), (y, z - 0.06)]
        p.side("white", nose, -0.5, 0.5)
    model = kit.join(p.take(), "sootopolis_steps")
    kit.apply_transforms(model)
    kit.export([model], "sootopolis_steps", out, blend)


def gate(p, out, blend):
    half, bar = RING
    (y0, y1), (z0, z1) = GATE, BARS
    ring = p.plan("cream", [(-half, y0), (half, y0), (half, y1), (-half, y1)], z0, z1, 0.03)
    kit.cut(ring, (-half + bar, y0 + bar, 0), (half - bar, y1 - bar, 3), p.mat("cream"))
    for s in (-1, 1):
        x0, x1 = sorted((s * (half - 0.02), s * (half - bar + 0.02)))
        for a, b in ((y0 + 0.02, y0 + bar - 0.02), (y1 - bar + 0.02, y1 - 0.02)):
            p.box("wall", (x0, a, FOOT), (x1, b, z0 + 0.02), 0.03)
            p.box("wall", (x0 - 0.04, a - 0.04, FOOT), (x1 + 0.04, b + 0.04, 0.12), 0.03)
    model = kit.join(p.take(), "sootopolis_gate")
    kit.apply_transforms(model)
    kit.export([model], "sootopolis_gate", out, blend)


def post(p, out, blend):
    for x in (-0.26, 0.26):
        p.box("wall", (x - 0.165, -0.37, FOOT), (x + 0.165, -0.03, 0.62), 0.03)
        turns = [math.pi * k / 10 for k in range(11)]
        head = [(-0.2, -0.08), (0.2, -0.08), *((0.2 * math.cos(t), 0.2 * math.sin(t)) for t in turns)]
        kit.smooth(p.front("cream", head, (x, -0.43, 0.68), 0.44, 0.025), 40)
    model = kit.join(p.take(), "sootopolis_post")
    kit.apply_transforms(model)
    kit.export([model], "sootopolis_post", out, blend)


MODELS = {"sootopolis_wall": wall, "sootopolis_steps": steps, "sootopolis_gate": gate, "sootopolis_post": post}


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS):
        kit.reset()
        MODELS[name](kit.Parts(kit.Palette("sootopolis_stone", COLOURS, rough=0.8)), out, blend)
