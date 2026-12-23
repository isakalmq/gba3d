"""Fortree City's tree houses, their platforms and ladders, and the giant trees they are built in.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/fortree.py \
        [-- OUTDIR] [--variant treehouse|fortree_tree] [--blend FILE]

writes both models to godot/assets/overworld, or only --variant's. Read off the Fortree tileset,
16 px a tile. The town's ground is flat: the houses stand two tiles up (DECK, the types'
deck_height), and the view hangs these meshes at that height, so a platform's top is z = 0.

treehouse.glb is a kit, since the game draws its six houses with one platform in two depths,
with and without a ladder. native/data/objects_bpee.json says which metatiles place each:

  house    the hut in its giant tree, on the door's tile (0x235): brown walls with a window on
           each slanting side, wrapped poles at the front corners and a doorway without a door,
           which is how the game draws it. The tree's crown is its roof, and
           house_b and house_c are the same with other crowns.
  back, middle, front
           a tile's depth of the platform, four tiles wide and half a tile to the right of the
           map's columns. Long boards and short ones, which lie a little lower, take turns, four
           to a tile; the back starts a quarter tile in. A front row has the beam and the posts.
  ramp     the ladder, from the ground up its two tiles to the platform's edge. Its origin is
           over the upper tile's middle, on the way up: three quarters of the way.

fortree_tree.glb is the same giant tree without a house, its trunk notched like a palm's, with
stubs of broken branches: `tall` where the map shows its trunk (0x241), `low` where the crown is
all that shows over the wood (0x25c), and variants of both.

Units are tiles, the front faces -Y.
"""

import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

DECK = 2.0
COLOURS = {
    "wall": "#cf7a58",
    "grain": "#a4614c",
    "frame": "#b2644a",
    "lintel": "#dc9870",
    "pole": "#b8ae36",
    "glass": "#4d5570",
    "window": "#8a5646",
    "inside": "#2c325c",
    "board": "#e0d45e",
    "nail": "#9c9436",
    "beam": "#8d8438",
    "shade": "#5b5a3a",
    "rail": "#b0a63a",
    "rung": "#d8ca52",
    "bark": "#b9be8a",
    "bark_low": "#9aa06a",
    "stub": "#cdd0a0",
}
LEAVES = ["#2a4a08", "#357018", "#41a031", "#4bcb46", "#74e254", "#a8f76a"]

# the hut, from the middle of the door's tile
FRONT, BACK = -0.43, 1.12  # the front wall's face and the back wall's
SIDE = 1.34  # the side walls' faces
CORNER = 0.42  # how much of each front corner is cut off, for the slanting walls
WALL = 1.95  # their height, up into the crown
DOOR = (1.0, 1.5)
BOARD = 0.25  # a board's share of the platform's depth
LONG, SHORT = 1.98, 1.86  # half the boards' lengths
THICK = 0.1
UP = Vector((0, 0, 1))
# the kit's houses and trees that differ in how they grew: a seed each, and for a tree how high its
# lowest leaves hang and how its trunk bows
HOUSES = {"house": 1, "house_b": 2, "house_c": 3}
TREES = {
    "tall": (4, 2.55, (0.16, 0.0)),
    "tall_b": (5, 2.40, (-0.18, 0.05)),
    "low": (6, 1.95, (0.1, 0.0)),
    "low_b": (7, 2.10, (-0.1, 0.0)),
    "low_c": (8, 1.80, (0.0, 0.1)),
}


def radial(angle):
    return Vector((math.cos(angle), math.sin(angle), 0))


# -- the giant tree --------------------------------------------------------------------------
class Crown:
    """A mop of long pointed leaves that hang from the middle in tiers, over a dark core. It grows
    as it likes: no two leaves are as long, as wide or as straight, they bunch and leave gaps, and
    the whole of it is fuller on one side. A seed is a crown of its own."""

    # per tier: where its leaves start (radius, height), where their tips hang, how many, how
    # wide, and how light they are where they start and at the tip
    TIERS = (
        ((0.98, 0.40), (1.40, -0.20), 34, 0.135, (0.12, 0.40)),
        ((0.86, 0.62), (1.56, -0.02), 34, 0.14, (0.10, 0.52)),
        ((0.68, 0.82), (1.64, 0.22), 28, 0.14, (0.14, 0.64)),
        ((0.42, 1.02), (1.48, 0.56), 23, 0.145, (0.22, 0.80)),
        ((0.12, 1.14), (1.12, 0.88), 15, 0.14, (0.42, 1.00)),
        ((-0.08, 1.19), (0.50, 1.18), 7, 0.12, (0.60, 0.95)),
    )
    CORE = ((0, 0.10), (1.16, 0.06), (1.26, 0.28), (1.04, 0.66), (0.60, 0.94), (0, 1.08))
    LEAF = ((0.0, 0.35), (0.30, 0.85), (0.62, 1.0), (0.86, 0.62), (1.0, 0.0))  # along it, its width

    def __init__(self):
        px = np.ones((16, 128, 4), np.float32)
        for c in range(3):
            stops = [int(h[1 + 2 * c : 3 + 2 * c], 16) / 255 for h in LEAVES]
            px[:, :, c] = np.interp(np.arange(128), np.linspace(8, 120, len(stops)), stops)
        img = bpy.data.images.new("fortree_leaves", 128, 16)
        img.pixels.foreach_set(px.ravel())
        img.filepath_raw = os.path.join(kit._TMP, "fortree_leaves.png")
        img.save()
        path = img.filepath_raw
        bpy.data.images.remove(img)
        self.material = kit.material("fortree_leaves", tex=path, rough=0.85, double_sided=True)

    def build(self, z, at=(0.0, 0.0), deep=0.72, seed=0):
        """The crown with its lowest tips about at height z. It is `deep` times as deep as it is
        wide: the sprite's is a wide, low cap, and a round one would hang over the door."""
        rng = random.Random(seed)
        verts, faces, normals, light = [], [], [], []

        def vertex(pos, normal, tone):
            verts.append(Vector((pos.x, pos.y * deep, pos.z)) + Vector((*at, z)))
            normals.append(Vector((normal.x, normal.y / deep, normal.z)).normalized())
            light.append(tone)
            return len(verts) - 1

        rings = []
        for r, h in self.CORE:
            if r == 0:
                rings.append([vertex(UP * h, UP if h > 0.5 else -UP, 0.03)] * 14)
                continue
            rings.append(
                [
                    vertex(radial(math.tau * k / 14) * r + UP * h, radial(math.tau * k / 14) + UP * 0.4, 0.14)
                    for k in range(14)
                ]
            )
        for low, high in zip(rings, rings[1:]):
            for k in range(14):
                quad = (low[k - 1], low[k], high[k], high[k - 1])
                faces.append(tuple(dict.fromkeys(quad)))

        # what makes a crown its own: where it is fuller, and which way its top leans
        lobes = [(k, rng.uniform(0.05, 0.09), rng.uniform(0, math.tau)) for k in (1, 2, 3, 5)]
        lean = radial(rng.uniform(0, math.tau)) * rng.uniform(0.08, 0.16)
        for level, (start, tip, count, wide, tones) in enumerate(self.TIERS):
            turn = rng.uniform(0, math.tau)
            for i in range(count):
                angle = turn + math.tau * (i + rng.uniform(-0.55, 0.55)) / count
                full = 1 + sum(size * math.cos(k * angle + phase) for k, size, phase in lobes)
                out = radial(angle)
                roll = rng.uniform(-0.45, 0.45)  # it lies on one side
                across = UP.cross(out) * math.cos(roll) + UP * math.sin(roll)
                base = out * (start[0] * rng.uniform(0.8, 1.05)) + lean * (level / len(self.TIERS))
                base += UP * (start[1] + rng.uniform(-0.07, 0.07))
                reach = (tip[0] - start[0]) * full * rng.uniform(0.78, 1.16)
                # most hang, some still stand out
                fall = (start[1] - tip[1]) * (rng.uniform(0.35, 0.7) if rng.random() < 0.2 else rng.uniform(0.85, 1.3))
                fall = min(fall, base.z + 0.34)  # clear of the lintel
                lift = rng.uniform(0.04, 0.2)
                bend = UP.cross(out) * reach * rng.uniform(-0.38, 0.38)
                broad = wide * rng.uniform(0.75, 1.3)
                tint = rng.uniform(1.15, 1.35) if rng.random() < 0.22 else rng.uniform(0.75, 1.08)  # some are young
                spine = []
                for t, w in self.LEAF:
                    pos = base + out * (reach * t) + bend * t * t + UP * (lift * t - (fall + lift) * t**2.1)
                    steep = (lift - 2.1 * (fall + lift) * t**1.1) / reach
                    normal = UP - out * steep
                    tone = tint * (tones[0] + (tones[1] - tones[0]) * t**0.8)
                    half = broad * w
                    mid = vertex(pos, normal, tone)
                    if w == 0:
                        spine.append((mid, mid, mid))
                        continue
                    edge = [
                        vertex(pos + across * (s * half) - UP * (0.35 * half), normal + across * (s * 0.7), tone * 0.72)
                        for s in (-1, 1)
                    ]
                    spine.append((edge[0], mid, edge[1]))
                for (a, m, b), (c, n, d) in zip(spine, spine[1:]):
                    faces.append((c, n, m, a) if c != n else (n, m, a))
                    faces.append((n, d, b, m) if d != n else (n, b, m))
        ob = kit.from_pydata("crown", verts, faces, self.material)
        uv = ob.data.uv_layers.new(name="UVMap")
        for lp in ob.data.loops:
            uv.data[lp.index].uv = ((8 + 112 * min(1.0, light[lp.vertex_index])) / 128, 0.5)
        for p in ob.data.polygons:
            p.use_smooth = True
        ob.data.normals_split_custom_set([normals[lp.vertex_index] for lp in ob.data.loops])
        return ob


def trunk(palette, low, high, girth, at=(0.0, 0.0), stubs=(), bow=(0.0, 0.0), seed=0):
    """The trunk from z = low to high: a palm's, in uneven notched lengths of about a quarter tile,
    that spreads into the ground. Its top is over `at`, and it bows out on the way up by `bow`.
    Stubs are (height, angle) of broken branches."""
    rng = random.Random(seed)
    profile = [(0, low - 0.06), (girth * 1.5, low - 0.06), (girth * 1.28, low + 0.09)]
    z = low + 0.22
    while z < high:
        step, thick = rng.uniform(0.19, 0.35), girth * rng.uniform(0.95, 1.05)
        profile += [(thick, z), (thick * 1.1, min(z + step - 0.07, high)), (thick, min(z + step - 0.03, high))]
        z += step
    profile.append((0, high))
    body = kit.lathe("trunk", profile, (*at, 0), palette["bark"], segments=12)
    kit.smooth(body, angle=32)
    parts = [body]
    # the notches run a little askew round it
    askew = [radial(rng.uniform(0, math.tau)) * 0.09 for _ in range(2)]
    for v in body.data.vertices:
        t = min(1.0, max(0.0, (v.co.z - low) / (high - low)))
        side = Vector((v.co.x, v.co.y, 0))
        v.co.z += side.dot(askew[0] * (1 - t) + askew[1] * t) * math.sin(math.pi * t)
        v.co += Vector((*bow, 0)) * (1 - t) ** 2
    for height, angle in stubs:
        out = radial(angle)
        foot = Vector((*at, height)) + out * girth * 0.7 + Vector((*bow, 0)) * (1 - (height - low) / (high - low)) ** 2
        parts.append(
            kit.tube("stub", [foot, foot + out * (girth * 0.3 + 0.13) + UP * 0.05], 0.06, palette["stub"], segments=8)
        )
    return parts


# -- the hut ----------------------------------------------------------------------------------
def wall(palette, a, b, name, openings=()):
    """What stands on a wall from a to b (its foot, seen from outside left to right): a frame to
    place boxes in by (along, out, up)."""
    a, b = Vector((*a, 0)), Vector((*b, 0))
    along = (b - a).normalized()
    turn = math.atan2(along.y, along.x)

    def put(name, lo, hi, colour, bevel=0.0):
        """A box between two corners: along the wall from its middle, out of its face, up."""
        size = [h - l for l, h in zip(lo, hi)]
        mid = [(l + h) / 2 for l, h in zip(lo, hi)]
        out = Vector((along.y, -along.x, 0))
        ob = kit.box(name, size, (a + b) / 2 + along * mid[0] + out * mid[1] + UP * mid[2], palette[colour], bevel, 1)
        ob.rotation_euler.z = turn
        return ob

    return put


def hut(palette):
    c = CORNER
    plan = [
        (-SIDE + c, FRONT),
        (SIDE - c, FRONT),
        (SIDE, FRONT + c),
        (SIDE, BACK - c),
        (SIDE - c, BACK),
        (-SIDE + c, BACK),
        (-SIDE, BACK - c),
        (-SIDE, FRONT + c),
    ]
    half, top = DOOR[0] / 2, DOOR[1]
    # the walls as one skin, the front one in three pieces round the doorway
    verts = [(x, y, z) for z in (0, WALL) for x, y in plan]
    faces = [(i, (i + 1) % 8, 8 + (i + 1) % 8, 8 + i) for i in range(1, 8)]
    faces.append(tuple(range(8, 16)))
    n = len(verts)
    verts += [(-half, FRONT, 0), (-half, FRONT, top), (half, FRONT, top), (half, FRONT, 0)]
    faces += [(0, n, n + 1, 8), (n + 1, n + 2, 9, 8), (n + 3, 1, 9, n + 2)]
    parts = [kit.from_pydata("walls", verts, faces, palette["wall"])]
    # the dark room behind the doorway, a tile deep
    lo, hi = FRONT, FRONT + 1.0
    room = [(x, y, z) for y in (lo, hi) for x, z in ((-half, 0.004), (half, 0.004), (half, top), (-half, top))]
    parts.append(
        kit.from_pydata(
            "room", room, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)], palette["inside"]
        )
    )
    front = wall(palette, plan[0], plan[1], "front")
    parts += [
        front("jamb", (-half - 0.09, -0.05, 0), (-half, 0.035, top + 0.02), "frame", 0.012),
        front("jamb", (half, -0.05, 0), (half + 0.09, 0.035, top + 0.02), "frame", 0.012),
        front("lintel", (-half - 0.13, -0.05, top), (half + 0.13, 0.05, top + 0.15), "lintel", 0.015),
    ]
    # the bark's marks, three a side as the sprite has them
    for s in (-1, 1):
        for along, up, tall in ((0.70, 0.32, 0.17), (0.79, 0.80, 0.15), (0.70, 1.24, 0.17)):
            parts.append(front("mark", (s * along - 0.03, 0.0, up), (s * along + 0.03, 0.006, up + tall), "grain"))
    for i in (7, 1):  # the slanting walls, a window in each
        put = wall(palette, plan[i], plan[(i + 1) % 8], "slant")
        parts += [
            put("window", (-0.20, -0.02, 0.62), (0.20, 0.03, 1.32), "window", 0.012),
            put("glass", (-0.145, 0.0, 0.675), (0.145, 0.036, 1.265), "glass"),
        ]
    for i in (2, 3, 4, 5, 6):  # seams between the boards of the walls behind
        put = wall(palette, plan[i], plan[(i + 1) % 8], "back")
        run = (Vector(plan[i]) - Vector(plan[(i + 1) % 8])).length
        for k in range(1, round(run / 0.3)):
            along = k * run / round(run / 0.3) - run / 2
            parts.append(put("seam", (along - 0.012, 0.0, 0.02), (along + 0.012, 0.005, WALL), "grain"))
    # poles wound with rope at the corners of the front
    wound = [(0, 0)]
    z = 0.0
    while z < WALL - 0.01:
        wound += [(0.060, z), (0.080, z + 0.035), (0.060, z + 0.07)]
        z += 0.075
    wound.append((0, z))
    for s in (-1, 1):
        pole = kit.lathe("pole", wound, (s * (SIDE - c + 0.01), FRONT - 0.02, 0), palette["pole"], segments=8)
        kit.smooth(pole, angle=70)
        parts.append(pole)
    return parts


# -- the platform and the ladder ------------------------------------------------------------------
def boards(palette, rows):
    """Boards along the platform by row, the first at the north edge of the tile; even ones short."""
    parts = []
    for i in rows:
        y = 0.5 - BOARD * (i + 0.5)
        half, drop = (LONG, 0.0) if i % 2 else (SHORT, 0.03)
        parts.append(
            kit.box_minmax(
                "board",
                (-half, y - BOARD / 2 + 0.016, -THICK - drop),
                (half, y + BOARD / 2 - 0.016, -drop),
                palette["board"],
                bevel=0.018,
                segments=1,
            )
        )
        nail = (0.035, 0.075) if i % 2 else (0.06, 0.035)  # half the marks' sizes
        for s in (-1, 1):
            parts.append(
                kit.from_pydata(
                    "nail",
                    [
                        (s * 1.72 + dx * nail[0], y + dy * nail[1], 0.003 - drop)
                        for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))
                    ],
                    [(0, 1, 2, 3)],
                    palette["nail"],
                )
            )
    return parts


def platform(palette, name):
    parts = boards(palette, range(1, 4) if name == "back" else range(4))
    low = -THICK - 0.03
    north = 0.25 if name == "back" else 0.5
    # what shows between the boards: the shade below them
    parts.append(
        kit.box_minmax("shade", (-SHORT + 0.03, -0.5, low - 0.01), (SHORT - 0.03, north, low + 0.02), palette["shade"])
    )
    if name == "front":
        parts.append(kit.box_minmax("edge", (-1.90, -0.47, low - 0.14), (1.90, -0.33, low), palette["beam"], 0.02, 1))
        for s in (-1, 1):
            parts.append(kit.cylinder("post", 0.085, DECK + low, (s * 1.7, -0.4, (low - DECK) / 2), palette["beam"], 8))
    for x in (-1.2, 1.2):  # the joists the boards lie on
        parts.append(kit.box_minmax("joist", (x - 0.07, -0.5, low - 0.13), (x + 0.07, north, low), palette["beam"]))
    return kit.join(parts, name)


def ladder(palette):
    """Two tiles long and as high: a line from (0, 0.5, 0.5) down to (0, -1.5, -1.5)."""
    down = Vector((0, -1, -1)).normalized()
    face = Vector((0, -1, 1)).normalized()  # out of the ladder, towards who climbs it
    top = Vector((0, 0.5, 0.5))
    length = math.hypot(2, 2)

    def bar(name, x0, x1, s0, s1, out0, out1, colour, bevel):
        """A box on the ladder: across it, down it from the top, out of its line."""
        ob = kit.box(name, (x1 - x0, s1 - s0, out1 - out0), (0, 0, 0), palette[colour], bevel, 1)
        ob.location = top + down * ((s0 + s1) / 2) + face * ((out0 + out1) / 2) + Vector(((x0 + x1) / 2, 0, 0))
        ob.rotation_euler.x = math.pi / 4
        return ob

    parts = []
    for s in (-1, 1):
        x = sorted((s * 0.29, s * 0.44))
        parts.append(bar("rail", *x, -0.10, length - 0.04, -0.13, 0.045, "rail", 0.02))
    for k in range(5):
        at = 0.46 + 0.5 * k
        parts.append(bar("rung", -0.30, 0.30, at - 0.06, at + 0.06, -0.09, 0.0, "rung", 0.018))
    # the step from the ladder onto the platform
    parts.append(kit.box_minmax("step", (-0.5, 0.36, 0.42), (0.5, 0.53, 0.512), palette["rung"], 0.02, 1))
    return kit.join(parts, "ramp")


def treehouse():
    palette, crown = kit.Palette("treehouse", COLOURS, rough=0.8), Crown()
    middle = (0.0, (FRONT + BACK) / 2)
    meshes = []
    for name, seed in HOUSES.items():
        parts = hut(palette) + trunk(palette, -DECK, -THICK - 0.03, 0.42, middle, seed=seed)
        parts.append(crown.build(1.95, (0.0, middle[1] + 0.04), seed=seed))
        meshes.append(kit.join(parts, name))
    meshes += [*(platform(palette, n) for n in ("back", "middle", "front")), ladder(palette)]
    for mesh in meshes:
        kit.apply_transforms(mesh)
    return meshes


def fortree_tree():
    palette, crown = kit.Palette("fortree_tree", COLOURS, rough=0.8), Crown()
    trees = []
    for name, (seed, tips, bow) in TREES.items():
        stubs = ((tips - 0.2, -0.35), (tips - 0.6, math.pi + 0.3), (tips - 0.95, -0.5))
        parts = trunk(palette, 0.0, tips + 0.45, 0.33, stubs=stubs, bow=bow, seed=seed)
        parts.append(crown.build(tips, deep=0.8, seed=seed))
        trees.append(kit.join(parts, name))
        kit.apply_transforms(trees[-1])
    return trees


MODELS = {"treehouse": treehouse, "fortree_tree": fortree_tree}
out, blend = kit.cli(kit.OVERWORLD_OUT)
only = sys.argv[sys.argv.index("--variant") + 1] if "--variant" in sys.argv else None
for model in [only] if only else MODELS:
    kit.reset()
    kit.export(MODELS[model](), model, out, blend)
