"""What lies on Fallarbor's ash soil: sprouts, grey-green rocks and the small crater.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/fallarbor_ground.py \
        [-- OUTDIR] [--variant sprout|olive_stone|crater] [--blend FILE]

writes all three to godot/assets/overworld, or only --variant's. Read off the Fallarbor tileset,
16 px a tile; the origin is the middle of the footprint on the ground.

  sprout       four round leaves in a cross, half a tile across: in the tile's north-east quarter
               (`ne`, 0x29f), its south-west one (`sw`, 0x2a7) or in both (`both`, 0x29b)
  olive_stone  `stone` a chiselled boulder that fills its tile (0x219, 0x223), `pair` a smaller one
               with two pebbles before it (0x21a)
  crater       where something fell, 3x3 tiles (0x325-0x337): a low ring thrown up round a hollow,
               with scorched streaks away from it. The dug soil round it is a ground class.

People walk over the sprouts and the crater, so those stay low.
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
STONE = {"stone": "#a3a37e", "top": "#d2d2ad", "foot": "#7d7d58"}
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
def boulder(palette, at, radius, height, seed, sides=8):
    """A cut stone: flat facets round a flat top, each its own plane."""
    rng = random.Random(seed)
    turns = [math.tau * (i + rng.uniform(-0.2, 0.2)) / sides for i in range(sides)]
    levels = ((1.0, -0.04), (1.04, 0.34), (0.82, 0.74), (0.5, 1.0))
    lean = Vector((rng.uniform(-0.08, 0.08), 0.06, 0)) * radius
    bm = bmesh.new()
    rings = []
    for share, z in levels:
        ring = []
        for turn in turns:
            r = radius * share * (1 + rng.uniform(-0.035, 0.035))
            up = height * z + (rng.uniform(-0.04, 0.04) * height if 0 < z < 1 else 0)
            ring.append(bm.verts.new(Vector((math.cos(turn) * r, math.sin(turn) * r, up)) + lean * z))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for i in range(sides):
            bm.faces.new((a[i], a[(i + 1) % sides], b[(i + 1) % sides], b[i]))
    bm.faces.new(rings[-1])
    bmesh.ops.translate(bm, verts=bm.verts, vec=(*at, 0))
    body = kit.from_bmesh("stone", bm, palette["stone"])
    # the top catches the light and the lowest facets are dull, as on the grey rocks in the sea
    for face in body.data.polygons:
        ring = face.index // sides
        colour = ("foot", "stone", "stone", "top")[ring]
        u = (palette.keys.index(colour) + 0.5) / len(palette.keys)
        for k in face.loop_indices:
            body.data.uv_layers.active.data[k].uv = (u, 0.5)
    kit.add_bevel(body, 0.02 * radius / 0.45, 1, 12)
    return body


def stones():
    kit.reset()
    palette = kit.Palette("olive_stone", STONE, rough=0.9)
    pieces = []
    for name, rocks in (
        ("stone", (((0, 0), 0.45, 0.52, 4),)),
        ("pair", (((0.03, 0.14), 0.32, 0.36, 9), ((-0.21, -0.25), 0.19, 0.21, 5), ((0.27, -0.24), 0.10, 0.11, 7))),
    ):
        piece = kit.join([boulder(palette, *rock) for rock in rocks], name)
        kit.apply_transforms(piece)
        pieces.append(piece)
    return pieces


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


MODELS = {"sprout": sprouts, "olive_stone": stones, "crater": crater}

if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    names = [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS)
    for name in names:
        kit.export(MODELS[name](), name, out, blend)
