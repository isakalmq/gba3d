"""Verdanturf Town's log houses: yellow boards, round posts and a roof of green barrel tiles.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/verdanturf_house.py \
        [-- OUTDIR] [--variant verdanturf_house|verdanturf_house_wide] [--blend FILE]

writes both sizes to godot/assets/overworld, or only --variant's. Read off the Mauville
tileset (0x388-0x3a1, 16 px a tile): four tiles wide with the door in the second column and
a window right of it, or five with the door in the middle between two windows. The shapes the
drawing leaves open come from a generated reference picture: a
symmetric gable on thick brown beams, three rolls of tiles to a map tile with darker tiles
lying between them, and a post at each corner, front and back. The yellow log along the ridge
is the drawing's. Units are tiles and the front faces -Y. The origin is the middle of the
footprint's width, 1.5 tiles north of its south edge, as for the Petalburg houses. The
footprint's top row is roof the player walks behind.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

# width, the door's middle, the windows' middles
HOUSES = {
    "verdanturf_house": (4, -0.5, (0.5,)),
    "verdanturf_house_wide": (5, 0.0, (-1.0, 1.0)),
}
COLOURS = {
    "roll": "#55b069",
    "pan": "#3a9152",
    "seam": "#b57c3a",
    "plinth": "#cad8ee",
    "grey": "#8b8a94",
    "steel": "#b9c0d6",
    "foot": "#7d5547",
    "board": kit.wood("#f1d47c"),
    "post": kit.wood("#e8c063"),
    "beam": kit.wood("#d2974f"),
    "log": kit.wood("#f4e19a"),
    "frame": kit.wood("#dcab5a"),
    "trim": kit.wood("#f5e6a6"),
}
# the wall's face and the back wall's, with the ridge midway between them
FRONT, BACK = -1.36, 0.96
RIDGE = (FRONT + BACK) / 2
# the roof beams: their underside's height at the walls, slope, reach from the ridge and thickness
WALL_TOP, PITCH, RUN, BEAM = 2.68, math.radians(34.5), 1.42, 0.17
SLOPE = math.tan(PITCH)
TOP = WALL_TOP + (BACK - RIDGE) * SLOPE + BEAM / math.cos(PITCH)  # the beams' upper side at the ridge
LENGTH = RUN / math.cos(PITCH) - 0.08  # of the tiled slope
PLINTH, BOARDS, BOARD = 0.55, 5, 0.41  # the footing's height, the boards of a wall and a board's height
SEAM, ROUND = 0.06, 0.055  # between two boards, and how far a board swells out of the wall
LAP = ROUND + 0.015  # how far the front and back boards reach over the ends of the end walls' boards
SKIN = 0.14  # the front wall in front of the house's core, as deep as the windows go
POST, POST_IN = 0.2, 0.72  # a post's radius, and how far inside the footprint's ends it stands
DOOR, JAMB = (0.86, 2.0), 0.07  # the opening, and the frame round it
BACKSET = 0.1  # how far behind the wall's face the door stands
INSIDE = 1.0  # how far the dark behind the door goes in
WINDOW = 0.42  # half a window's width; it is three boards high
ROLLS, COURSES = 3, 5  # rolls of tiles to a map tile, tiles in a roll


def seam(i):
    """The height of the seam under board `i`."""
    return PLINTH + i * BOARD


def underside(y):
    return TOP - abs(y - RIDGE) * SLOPE - BEAM / math.cos(PITCH)


def board(p, lo, hi, place, ends):
    """A board with a rounded face from `lo` to `hi`. `place(along, out, z)` puts a point of it in space,
    `ends(z)` says where along the wall it starts and stops at that height."""
    lo, hi = lo + SEAM / 2, hi - SEAM / 2
    tall = hi - lo
    face = [(-0.02, 0), (ROUND * 0.55, 0), (ROUND, 0.22), (ROUND, 0.78), (ROUND * 0.55, 1), (-0.02, 1)]
    n = len(face)
    verts = [place(ends(lo + t * tall)[k], out, lo + t * tall) for k in (0, 1) for out, t in face]
    faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
    ob = kit.from_pydata("board", verts, faces, p.mat("board"))
    kit._fix_normals(ob)
    p.add(ob, 50)


def walls(p, width, door_x, windows):
    end = width / 2 - 0.13 - ROUND  # the end walls' faces
    gable = [(FRONT + SKIN, 0.02), (BACK, 0.02), (BACK, underside(BACK) + 0.05)]
    gable += [(RIDGE, underside(RIDGE) + 0.05), (FRONT + SKIN, underside(FRONT + SKIN) + 0.05)]
    core = p.side("seam", gable, -end, end)
    half = DOOR[0] / 2 + JAMB
    kit.cut(core, (door_x - DOOR[0] / 2, FRONT, -0.2), (door_x + DOOR[0] / 2, FRONT + INSIDE, DOOR[1]), p.mat("inside"))

    # the front wall row by row, leaving out the door and the windows
    door_hole = (door_x - half, door_x + half)
    window_holes = [(x - WINDOW, x + WINDOW) for x in windows]

    def row(holes):
        edges = [-end, *(x for hole in sorted(holes) for x in hole), end]
        return list(zip(edges[::2], edges[1::2]))

    for x0, x1 in row([door_hole]):
        p.box("plinth", (x0, FRONT, 0), (x1, FRONT + SKIN + 0.01, PLINTH), 0.012)
    for i in range(BOARDS):
        holes = [door_hole] if i < BOARDS - 1 else []
        holes += window_holes if 0 < i < BOARDS - 1 else []
        for x0, x1 in row(holes):
            p.box("seam", (x0, FRONT, seam(i)), (x1, FRONT + SKIN + 0.01, seam(i + 1)))
            # the outer ends reach over the end walls' boards
            x0, x1 = x0 - LAP * (x0 == -end), x1 + LAP * (x1 == end)
            board(p, seam(i), seam(i + 1), lambda x, out, z: (x, FRONT - out, z), lambda z, a=x0, b=x1: (a, b))
    p.box("frame", (-end, FRONT - 0.03, seam(BOARDS)), (end, FRONT + SKIN, underside(FRONT) + 0.06))

    p.box("plinth", (-end - 0.02, FRONT + 0.02, 0), (-end + 0.1, BACK, PLINTH), 0.012)
    p.box("plinth", (end - 0.1, FRONT + 0.02, 0), (end + 0.02, BACK, PLINTH), 0.012)
    p.box("plinth", (-end, BACK - 0.1, 0), (end, BACK + 0.02, PLINTH), 0.012)
    p.box("frame", (-end, BACK - 0.1, seam(BOARDS)), (end, BACK + 0.03, underside(BACK) + 0.06))
    for i in range(BOARDS):
        reach = end + LAP
        board(p, seam(i), seam(i + 1), lambda x, out, z: (x, BACK + out, z), lambda z: (-reach, reach))

    # the end walls' boards run on up between the beams, cut to their slope
    def across(z):
        far = min(BACK - RIDGE, (underside(RIDGE) + 0.04 - z) / SLOPE)
        return RIDGE - far, RIDGE + far

    for i in range(20):
        if across(seam(i + 1))[1] - RIDGE < 0.12:
            peak = [(y, seam(i) + SEAM / 2) for y in across(seam(i))] + [(RIDGE, underside(RIDGE) + 0.04)]
            for s in (-1, 1):
                p.side("board", peak, *sorted((s * (end - 0.02), s * (end + ROUND))))
            break
        for s in (-1, 1):
            board(p, seam(i), seam(i + 1), lambda y, out, z, s=s: (s * (end + out), y, z), across)

    # a post near each corner carries the eaves
    for x in (POST_IN - width / 2, width / 2 - POST_IN):
        for y in (FRONT - 0.04, BACK + 0.04):
            top = underside(y) + 0.1
            p.add(kit.cylinder("post", POST, top - 0.05, (x, y, (top + 0.05) / 2), p.mat("post"), 20), 40)
            foot = kit.cylinder(
                "foot", POST + 0.015, 0.12, (x, y, 0.06), p.mat("foot"), 20, bevel=0.012, bevel_segments=1
            )
            p.add(foot, 40)


def frame(p, colour, x, z, half, tall, y, wide, back, bevel=0.0):
    """A square frame standing on `z`, its face at `y` and `wide` broad."""
    for s in (-1, 1):
        a, b = sorted((x + s * half, x + s * (half - wide)))
        p.box(colour, (a, y, z), (b, back, z + tall), bevel)
    for z0 in (z, z + tall - wide):
        p.box(colour, (x - half + wide, y, z0), (x + half - wide, back, z0 + wide), bevel)


def window(p, x):
    """Two panes in a pale sash, each frame set further back than the one round it."""
    z, tall, back = seam(1), seam(BOARDS - 1) - seam(1), FRONT + SKIN + 0.01
    frame(p, "grey", x, z, WINDOW, tall, FRONT - 0.02, 0.06, back)
    frame(p, "frame", x, z + 0.06, WINDOW - 0.06, tall - 0.12, FRONT + 0.03, 0.075, back, 0.008)
    frame(p, "trim", x, z + 0.135, WINDOW - 0.135, tall - 0.27, FRONT + 0.06, 0.055, back, 0.008)
    half, mid = WINDOW - 0.18, z + tall / 2
    p.box("glass", (x - half, FRONT + 0.1, z + 0.18), (x + half, back, z + tall - 0.18))
    p.box("frame", (x - WINDOW + 0.13, FRONT + 0.045, mid - 0.045), (x + WINDOW - 0.13, back, mid + 0.045), 0.008)


def door(p, x):
    """A yellow door round one big pane, hinged on the right as in the game's own frames."""
    w, top, y = DOOR[0] / 2, DOOR[1], FRONT + BACKSET
    for x0, x1 in ((x - w - JAMB, x - w), (x + w, x + w + JAMB)):
        p.box("frame", (x0, FRONT - 0.04, 0), (x1, FRONT + SKIN + 0.01, top), 0.01)
    p.box("frame", (x - w - JAMB, FRONT - 0.04, top), (x + w + JAMB, FRONT + SKIN + 0.01, seam(BOARDS - 1)), 0.01)
    p.box("plinth", (x - w, FRONT - 0.03, 0), (x + w, FRONT + INSIDE, 0.03))
    fixed = p.take()
    p.box("trim", (x - w + 0.005, y, 0.035), (x + w - 0.005, y + 0.05, top - 0.005), 0.01)
    frame(p, "grey", x, 0.36, w - 0.12, top - 0.52, y - 0.025, 0.055, y + 0.02, 0.006)
    p.box("glass", (x - w + 0.17, y - 0.008, 0.41), (x + w - 0.17, y + 0.02, top - 0.21))
    p.box("grey", (x - w + 0.02, y - 0.02, 0.76), (x - w + 0.12, y + 0.02, 1.0), 0.006)
    p.add(kit.sphere("knob", 0.045, (x - w + 0.075, y - 0.045, 0.88), p.mat("steel"), segments=10, rings=6), 40)
    leaf = kit.door_leaf(p.take(), "swing_right", (x + w - 0.005, y, 0))
    p.made = fixed
    return leaf


def roof(p, width):
    half = width / 2 - 0.02
    out, up = math.sin(PITCH), math.cos(PITCH)

    def on_slope(side, x, down, high):
        """A point `down` the slope from the ridge and `high` off the beams."""
        return (x, RIDGE + side * (down * up + high * out), TOP - down * out + high * up)

    # the beams: a plate under the tiles, and a board along each gable a little in front of it
    tip = RUN / up
    for x0, x1, foot, d in (
        (-half, half, 0.0, tip),
        (-half - 0.02, -half + 0.1, 0.02, tip + 0.02),
        (half - 0.1, half + 0.02, 0.02, tip + 0.02),
    ):
        low = BEAM + foot
        for side in (-1, 1):
            outline = [on_slope(side, 0, d, 0)[1:], on_slope(side, 0, d, -low)[1:]]
            outline += [(RIDGE, TOP - low / up), (RIDGE, TOP)]
            p.side("beam", outline if side < 0 else outline[::-1], x0, x1, 0.012)

    # the darker tiles between the rolls: courses right across, half a tile out of step with them
    long = LENGTH / COURSES
    downs = [0.0, *((i + 0.5) * long for i in range(COURSES)), LENGTH]
    for side in (-1, 1):
        for d0, d1 in zip(downs, downs[1:]):
            corners = [(-half + 0.01, d0), (half - 0.01, d0), (half - 0.01, d1), (-half + 0.01, d1)]
            foot = [on_slope(side, x, d, 0) for x, d in corners]
            upper = [on_slope(side, x, d, 0.012 if d == d0 else 0.045) for x, d in corners]
            faces = [(0, 1, 2, 3), (4, 5, 6, 7), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7), (0, 1, 5, 4)]
            ob = kit.from_pydata("pan", foot + upper, faces, p.mat("pan"))
            kit._fix_normals(ob)
            p.add(ob)

    # the rolls, each tile's wider foot lying over the head of the next
    n, count = 8, width * ROLLS
    turn = [(math.cos(math.pi * i / n), math.sin(math.pi * i / n)) for i in range(n + 1)]
    for side in (-1, 1):
        for column in range(count):
            x = (half - 0.115) * (2 * column / (count - 1) - 1)
            verts, faces = [], []
            for i in range(COURSES):
                k = len(verts)
                for d, r in ((i * long, 0.092), ((i + 1) * long, 0.108)):
                    verts += [on_slope(side, x + r * c, d, r * 1.15 * s) for c, s in turn]
                faces += [(k + j, k + j + 1, k + n + 2 + j, k + n + 1 + j) for j in range(n)]
                faces += [tuple(range(k + n + 1, k + 2 * n + 2))]
                if side > 0:
                    faces[-n - 1 :] = [f[::-1] for f in faces[-n - 1 :]]
            p.add(kit.from_pydata("roll", verts, faces, p.mat("roll")), 40)

    # the log along the ridge, its ends showing past the tiles
    at = (0, RIDGE, TOP + 0.07)
    log = kit.cylinder("ridge", 0.155, 2 * half + 0.12, at, p.mat("log"), 20, axis="X", bevel=0.02, bevel_segments=1)
    p.add(log, 40)


def build(name, out, blend):
    width, door_x, windows = HOUSES[name]
    kit.reset()
    inside = kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9)
    p = kit.Parts(kit.Palette("verdanturf_house", COLOURS, rough=0.75), glass=kit.glass("#6db4f0"), inside=inside)
    walls(p, width, door_x, windows)
    for x in windows:
        window(p, x)
    leaf = door(p, door_x)
    roof(p, width)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model, leaf], name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    names = [kit.variant(HOUSES)[0]] if "--variant" in sys.argv else list(HOUSES)
    for name in names:
        build(name, out, blend)
