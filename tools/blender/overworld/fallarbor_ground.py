"""What lies on Fallarbor's ash soil: sprouts, grey-green rocks and the small crater,
and the pale rocks by the cliffs south of it.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/fallarbor_ground.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes them all to godot/assets/overworld, or only --variant's. Read off the Fallarbor tileset,
16 px a tile; the origin is the middle of the footprint on the ground.

  sprout       four round leaves in a cross, half a tile across: in the tile's north-east quarter
               (`ne`, 0x29f), its south-west one (`sw`, 0x2a7) or in both (`both`, 0x29b)
  olive_stone  `stone` a single boulder, a tile across (0x219, 0x223),
               `pair` a smaller one with two more before it (0x21a)
  pale_stone   a rock broken off the pale cliffs of Routes 114 and 115, a tile across (0x255 on their
               stone, 0x26f on grass)
  ash_heap     ash piled up on Route 113, a low heap a tile across (0x229): items lie in some and
               Ninja Boys hide in others
  crater       where something fell, 3x3 tiles (0x325-0x337): a low ring thrown up round a hollow,
               with scorched streaks away from it. The dug soil round it is a ground class.

People walk over the sprouts and the crater and through the heaps, so those stay low.
"""

import math
import os
import random
import sys

import bmesh
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

SPROUT = {"leaf": "#97bd5a", "tip": "#ccf79c", "heart": "#5f7430"}
STONE = ("#bdba90", "#74724e")  # its sunlit top and its sides
PALE_STONE = ("#d3d3ab", "#7f7d55")
ASH = {"ash": "#b7b29a"}  # loose and a shade paler than the trodden ground
CRATER = {"rim": "#bf968e", "slope": "#966b69", "floor": "#a07674", "scorch": "#684857", "pebble": "#c9a69d"}


def add_bmesh(parts, bm, mat, angle=60):
    parts.append(kit.from_bmesh("part", bm, mat))
    kit.smooth(parts[-1], angle)


# -- sprouts -----------------------------------------------------------------------------------
def leaf(turn, length, width):
    """A plump leaf that lies outwards from the middle and curls up a little, as (body, tip):
    a closed body and the light patch on it."""
    body, tip = bmesh.new(), bmesh.new()
    stations = ((0.0, 0.25, 0.02), (0.3, 0.8, 0.075), (0.65, 1.0, 0.115), (0.9, 0.62, 0.13), (1.0, 0.2, 0.128))
    rings = []
    for along, share, z in stations:
        w = width / 2 * share
        rings.append(
            [
                body.verts.new((along * length, w, z + 0.012)),
                body.verts.new((along * length, 0, z + 0.03)),
                body.verts.new((along * length, -w, z + 0.012)),
                body.verts.new((along * length, 0, z - 0.03)),
            ]
        )
    for a, b in zip(rings, rings[1:]):
        for i in range(4):
            body.faces.new((a[i], a[(i + 1) % 4], b[(i + 1) % 4], b[i]))
    body.faces.new(rings[0])
    body.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(body, faces=body.faces)
    mark = [(0.55, 0.0, 0.142), (0.72, -0.26, 0.146), (0.92, 0.0, 0.166), (0.72, 0.26, 0.146)]
    tip.faces.new([tip.verts.new((x * length, y * width, z)) for x, y, z in mark])
    for bm in (body, tip):
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(turn, 3, "Z"))
    return body, tip


def sprout(palette, x, y, seed):
    rng = random.Random(seed)
    parts = []
    for i in range(4):
        turn = math.radians(45 + 90 * i + rng.uniform(-6, 6))
        body, tip = leaf(turn, 0.31 * rng.uniform(0.94, 1.06), 0.23)
        add_bmesh(parts, body, palette["leaf"], 80)
        add_bmesh(parts, tip, palette["tip"])
    parts.append(kit.sphere("heart", 0.05, (0, 0, 0.035), palette["heart"], 8, 5))
    for part in parts:
        part.location.x += x
        part.location.y += y
    return parts


def sprouts():
    kit.reset()
    palette = kit.Palette("sprout", SPROUT, rough=0.7)
    ne, sw = (0.25, 0.25, 1), (-0.25, -0.25, 2)
    pieces = []
    for name, spots in (("ne", (ne,)), ("sw", (sw,)), ("both", (ne, sw))):
        piece = kit.join([p for spot in spots for p in sprout(palette, *spot)], name)
        kit.apply_transforms(piece)
        pieces.append(piece)
    return pieces


# -- rocks -------------------------------------------------------------------------------------
# Round boulders worn flatter along a few planes (kit.rock). A cut is (direction, distance from the
# middle) in a rock whose half size is 1 each way.
BOULDER = (
    ((-0.12, 0.22, 1.0), 0.72),  # the blunt top
    ((0.06, -0.62, 1.0), 0.74),  # the broad face to the sun and the viewer
    ((0.80, 0.30, 0.70), 0.78),  # its far right side, which slopes away
    ((-0.95, -0.20, 0.55), 0.80),  # the left shoulder
    ((-1.0, -0.70, -0.05), 0.86),  # and the face under it, turned from the sun
    ((0.16, -1.0, -0.04), 0.86),  # the front
    ((1.0, -0.50, 0.12), 0.88),
    ((-0.50, 1.0, 0.35), 0.86),
)
CHIP = (
    ((0.35, -0.20, 1.0), 0.80),
    ((-1.0, -0.50, 0.10), 0.86),
    ((0.50, -1.0, 0.25), 0.88),
    ((1.0, 0.50, 0.30), 0.90),
    ((-0.35, 1.0, 0.40), 0.88),
)
PALE = (
    ((-0.42, -0.55, 0.80), 0.74),  # the broad pale face, up to the left and the viewer
    ((0.10, 0.45, 1.0), 0.84),  # the top behind it
    ((0.95, -0.35, 0.45), 0.80),  # the right side, which falls away from a ridge
    ((0.30, -1.0, 0.12), 0.84),
    ((-1.0, -0.25, 0.05), 0.90),
    ((-0.60, 0.95, 0.30), 0.88),
    ((0.80, 0.90, 0.20), 0.88),
)
# each piece's rocks: (middle, half its size each way, its cuts, turn)
ROCKS = {
    "stone": (((0.0, 0.0), (0.45, 0.42, 0.64), BOULDER, 0.0),),
    "pair": (
        ((0.05, 0.16), (0.33, 0.28, 0.48), BOULDER, 0.15),
        ((-0.24, -0.20), (0.20, 0.19, 0.27), CHIP, 0.3),
        ((0.27, -0.23), (0.15, 0.14, 0.19), CHIP, -0.35),
    ),
}


def stones():
    kit.reset()
    mat = kit.stone("olive_stone", *STONE)
    pieces = []
    for name, lumps in ROCKS.items():
        piece = kit.rock(lumps, mat)
        piece.name = piece.data.name = name
        pieces.append(piece)
    return pieces


def pale_stone():
    kit.reset()
    piece = kit.rock((((0.0, 0.0), (0.47, 0.44, 0.60), PALE, 0.0),), kit.stone("pale_stone", *PALE_STONE))
    piece.name = piece.data.name = "pale_stone"
    return [piece]


# -- heaps of ash -------------------------------------------------------------------------------
def ash_heap():
    kit.reset()
    palette = kit.Palette("ash_heap", ASH, rough=1.0)
    n, rings, top, reach = 32, 10, 0.42, 0.46
    verts, faces = [(-0.02, 0.04, top)], []
    for k in range(1, rings + 1):
        r = k / rings
        for i in range(n):
            a = math.tau * i / n
            wide = reach * (1 + 0.07 * math.sin(2 * a + 0.6) + 0.05 * math.sin(3 * a + 2) + 0.02 * math.sin(7 * a))
            # round on top, with steep sides where the ash has run down in soft folds, level at the ground
            fold = 0.03 * math.sin(5 * a + 3 * r) + 0.015 * math.sin(9 * a + 1)
            z = top * (1 - r**1.7) ** 1.5 + fold * 6.75 * r * r * (1 - r) - 0.004 * r
            verts.append((-0.02 * (1 - r) + wide * r * math.cos(a), 0.04 * (1 - r) + wide * r * math.sin(a) * 0.92, z))
    for i in range(n):
        j = (i + 1) % n
        faces.append((0, 1 + i, 1 + j))
        for k in range(rings - 1):
            a, b = 1 + k * n, 1 + (k + 1) * n
            faces.append((a + i, b + i, b + j, a + j))
    piece = kit.from_pydata("ash_heap", verts, faces, palette["ash"])
    kit.smooth(piece, 180)
    piece = kit.join([piece], "ash_heap")
    return [piece]


# -- the crater ----------------------------------------------------------------------------------
def crater():
    kit.reset()
    palette = kit.Palette("crater", CRATER, rough=0.95)
    rng = random.Random(6)
    n = 40
    wave = [1 + 0.035 * math.sin(3 * t + 1) + 0.03 * math.sin(7 * t) for t in (math.tau * i / n for i in range(n))]
    # (radius, height): the slope outside, the ring's crest, the drop inside and the floor
    profile = ((1.02, 0.004), (0.84, 0.07), (0.70, 0.15), (0.62, 0.15), (0.52, 0.03), (0.34, 0.012))
    colours = ("slope", "slope", "rim", "slope", "floor")
    deep = 0.86  # its depth as a share of its width, as drawn
    rings = [
        [
            Vector((math.cos(math.tau * i / n) * r * wave[i], math.sin(math.tau * i / n) * r * wave[i] * deep, z))
            for i in range(n)
        ]
        for r, z in profile
    ]
    parts = []
    for colour in dict.fromkeys(colours):
        bm = bmesh.new()
        for (a, b), own in zip(zip(rings, rings[1:]), colours):
            if own != colour:
                continue
            for i in range(n):
                j = (i + 1) % n
                bm.faces.new([bm.verts.new(p) for p in (a[i], a[j], b[j], b[i])])
        if colour == "floor":
            bm.faces.new([bm.verts.new(p) for p in rings[-1]])
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        add_bmesh(parts, bm, palette[colour], 50)
    # streaks scorched away from the ring, wide at its foot and ending in a point
    streaks = bmesh.new()
    for i in range(11):
        turn = math.tau * (i + rng.uniform(-0.25, 0.25)) / 11
        d, side = Vector((math.cos(turn), math.sin(turn) * deep, 0)), Vector((-math.sin(turn), math.cos(turn), 0))
        start, stop, wide = 0.80, rng.uniform(1.05, 1.24), rng.uniform(0.07, 0.12)
        points = [
            d * start - side * wide,
            d * 1.0 - side * wide * 0.8,
            d * stop,
            d * 1.0 + side * wide * 0.8,
            d * start + side * wide,
        ]
        heights = [0.092, 0.020, 0.010, 0.020, 0.092]
        streaks.faces.new([streaks.verts.new((p.x, p.y, z)) for p, z in zip(points, heights, strict=True)])
    add_bmesh(parts, streaks, palette["scorch"], 80)
    for x, y, r in (
        (-0.20, 0.10, 0.06),
        (0.24, -0.02, 0.055),
        (-0.10, -0.22, 0.05),
        (1.10, -0.36, 0.06),
        (-1.06, 0.34, 0.05),
    ):
        parts.append(kit.sphere("pebble", r, (x, y, 0.02), palette["pebble"], 7, 5, (1.25, 1, 0.7)))
    piece = kit.join(parts, "crater")
    kit.apply_transforms(piece)
    return [piece]


MODELS = {"sprout": sprouts, "olive_stone": stones, "pale_stone": pale_stone, "ash_heap": ash_heap, "crater": crater}

if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    names = [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS)
    for name in names:
        kit.export(MODELS[name](), name, out, blend)
