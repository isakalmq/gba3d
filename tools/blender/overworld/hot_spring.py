"""Lavaridge's hot spring: the pool in its ring of rocks, the duckboards and steps that lead to it
from the Pokémon Center's back door, the heaps of hot sand people lie under, and the steam.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/hot_spring.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all four to godot/assets/overworld, or only --variant's. Read off the Lavaridge tileset, 16 px a tile:

  hot_spring  the ring of rocks and its water, a 6x5 block (0x299-0x29d over 0x2b1-0x2b5). The drawing
              has two courses: pale stones round the water's edge, and before them on the outside a lower
              row in their shade, dark blue, with small stones sunk in the notches between the two. The
              stones are rounded and rough, with a paint and a relief of their own (`paint_stones`)
              that go from a pale top to a dark foot and keep the drawing's contrast.
  duckboard   `boards` two racks of slats on a bearer each (0x2ae), `steps` two treads down from them to
              the Center's door (0x29e), `steps_wet` the same into the pool, the lower one just above
              the water (0x29c), and `post` the stub of wood beside the door (0x24a)
  sand_heap   the sand over someone in the sand bath (0x298 and the top of 0x2a0)
  steam       a puff that rises, spreads and breaks up, as the tileset's animation draws it; the shader
              steam.gdshader moves it. `sand_*` starts at the ground, `pool_*` at the pool's water, and
              `*_a` and `*_b` are half a turn of the animation apart.

The slats' light and dark stripes are the light on their edges and the gaps between them, so they are
one colour, as the sand is.

The water is the material `water_spring` (spring.gdshader). Its UV.x is the distance from the rocks in
tiles. In `steam`, UV is where a puff's lobe ends up, east and south, UV2.x how high, and UV2.y its
place in the animation (0-1).

Units are tiles, the front faces -Y, and the origin is on the ground in the middle of the tile, of the
6x5 block (hot_spring) or of the heap.
"""

import math
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import bmesh  # noqa: E402
import bpy  # noqa: E402
import kit  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector, noise  # noqa: E402

# the paint of the stones round the water and of those outside them, which lie in their shade: from
# the hollows and the foot to the top. CORE shows in the gaps.
TONES = {
    "inner": ("#1c2140", "#33374f", "#51535c", "#7c7d74", "#a3a38f"),
    "outer": ("#12172f", "#1f2545", "#303658", "#474d6b", "#666a82"),
    "small": ("#1c2140", "#30344c", "#50535f", "#777872", "#98988a"),
}
TONES = {course: [[int(c[i : i + 2], 16) / 255 for i in (1, 3, 5)] for c in tones] for course, tones in TONES.items()}
CORE = "#1a2040"
CELLS, PIXELS = 6, 128  # how many stones are painted for each course, and how large
LOWEST = math.radians(112)  # how far down from its top a stone goes, to its foot
RIM_UV = 0.84  # how much of its cell a stone's paint fills
SMALL = 0.17  # how far out the small stones between the courses lie
WOOD, FRAME = kit.wood("#d9b862"), kit.wood("#5d4a3c")
SAND = "#ecd184"

# -- the pool ------------------------------------------------------------------------------------
WATER = 0.26  # its surface
SUNK = 0.5  # how far people sit below the ground in the pool: `stand_height` in object_types.json
# the line the stones round the water stand on: half its width, its north and south ends, its corners
RIM = (2.27, 1.90, -1.80, 0.62)
OUT = 0.30  # from there to the outer course
APART = 0.5  # the stones, as drawn: one every 8 px
STONES = ((0.0, 0.31, 0.26, 0.60), (OUT, 0.295, 0.225, 0.37))  # each course: how far out, and a stone's half size


def ring(out, step=None, turn=0.0):
    """The points of the rim's rounded rectangle, `out` further from the water, as (x, y, the way
    out in radians): about `step` apart, or without it just its corners in small steps."""
    half, north, south, radius = RIM
    half, north, south, radius = half + out, north + out, south - out, radius + out
    corners = ((half, south, -90), (half, north, 0), (-half, north, 90), (-half, south, 180))
    line = []
    for x, y, start in corners:
        cx, cy = x - math.copysign(radius, x), y - math.copysign(radius, y - (north + south) / 2)
        for k in range(9):
            a = math.radians(start + 90 * k / 8)
            line.append((cx + radius * math.cos(a), cy + radius * math.sin(a), a))
    if step is None:
        return line
    closed = [*line, line[0]]
    spans = [math.dist(p[:2], q[:2]) for p, q in zip(closed, closed[1:])]
    count = round(sum(spans) / step)
    points = []
    for i in range(count):
        s = (i + turn) % count * sum(spans) / count
        for p, q, span in zip(closed, closed[1:], spans):
            if s <= span:
                t = s / span
                swing = (q[2] - p[2] + math.pi) % math.tau - math.pi
                points.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t, p[2] + swing * t))
                break
            s -= span
    return points


def bumps(way, cell):
    """How far the stones of `cell` stand out in the direction `way`, about -1 to 1: broad lumps with
    rough ones on them."""
    at = Vector((way.x + 7.3 * cell, way.y + 3.1, way.z * 1.5))
    broad = noise.noise(at * 1.5)
    # ridges and hollows with an edge to them, not waves
    rough = sum(k * (1 - 2.4 * abs(noise.noise(at * f))) for f, k in ((2.6, 0.5), (5.5, 0.35), (11, 0.2)))
    return 0.6 * broad + 0.7 * (rough - 0.55)


def paint_stones():
    """The stones' paint, and its relief: a row of CELLS stones for each course in TONES. Each is a
    stone seen from right above and flattened out, its top in the middle and its foot at the rim
    (see `flat`), dark at the foot, pale on top, its hollows darker and its bumps paler."""
    wide, high = CELLS * PIXELS, len(TONES) * PIXELS
    colour, relief = np.ones((high, wide, 4), np.float32), np.ones((high, wide, 4), np.float32)
    for cell in range(CELLS):
        for v in range(PIXELS):
            for u in range(PIXELS):
                x, y = (2 * (u + 0.5) / PIXELS - 1) / RIM_UV, (2 * (v + 0.5) / PIXELS - 1) / RIM_UV
                r = min(math.hypot(x, y), 1.2)
                down = r * LOWEST
                turn = math.atan2(y, x)
                way = Vector((math.sin(down) * math.cos(turn), math.sin(down) * math.sin(turn), math.cos(down)))
                bump = bumps(way, cell)
                grain = noise.noise(way * 22 + Vector((cell, 9, 0)))
                tone = 0.16 + 0.74 * max(way.z, 0) + 0.32 * bump + 0.16 * grain
                for row, tones in enumerate(TONES.values()):
                    at = max(0.0, min(tone, 1.0)) * (len(tones) - 1)
                    k = min(int(at), len(tones) - 2)
                    # steps between the tones rather than an even slope: painted, not photographed
                    t = min(max((at - k - 0.3) / 0.4, 0), 1)
                    colour[row * PIXELS + v, cell * PIXELS + u, :3] = [
                        p + (q - p) * t for p, q in zip(tones[k], tones[k + 1])
                    ]
                    relief[row * PIXELS + v, cell * PIXELS + u, :3] = 0.5 + 0.35 * bump + 0.08 * grain
    paths = []
    for name, pixels in (("hot_spring_stone", colour), ("hot_spring_relief", relief)):
        image = bpy.data.images.new(name, wide, high)
        image.pixels = pixels.ravel()
        image.filepath_raw = os.path.join(kit._TMP, name + ".png")
        image.file_format = "PNG"
        image.save()
        paths.append(image.filepath_raw)
    normal = kit.derived_normal(paths[1], 14.0)
    return kit.material("stone", tex=paths[0], normal=normal.filepath_raw, rough=0.95)


def flat(way, cell, row):
    """Where the direction `way` from a stone's middle lies in the paint of its cell."""
    down = min(math.acos(max(-1, min(way.z, 1))) / LOWEST, 1.15) * RIM_UV / 2
    turn = math.atan2(way.y, way.x)
    return (cell + 0.5 + down * math.cos(turn)) / CELLS, (row + 0.5 + down * math.sin(turn)) / len(TONES)


def boulder(rng, half, row, fine=3):
    """A rough, rounded stone, `half` its size each way, its foot on the ground: a ball pressed a
    little square and flat in places, with the bumps its paint shows."""
    cell = rng.randrange(CELLS)
    presses = [(Vector((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), 1)).normalized(), rng.uniform(0.74, 0.86))]
    for k in range(4):
        a = math.radians(90 * k + rng.uniform(-35, 35))
        way = Vector((math.cos(a), math.sin(a), rng.uniform(0.2, 1.1))).normalized()
        presses.append((way, rng.uniform(0.78, 0.94)))
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=fine, radius=1)
    geom = [*bm.verts, *bm.edges, *bm.faces]
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, math.cos(LOWEST)), plane_no=(0, 0, -1), clear_outer=True)
    ways = {v: v.co.normalized() for v in bm.verts}
    uv = bm.loops.layers.uv.new("UVMap")
    for face in bm.faces:
        for loop in face.loops:
            loop[uv].uv = flat(ways[loop.vert], cell, row)
    low = -math.cos(LOWEST)
    for v, way in ways.items():
        at = way / sum(abs(c) ** 2.7 for c in way) ** (1 / 2.7)
        for normal, distance in presses:
            over = at.dot(normal) - distance
            if over > 0:
                at -= normal * over * 0.95
        at *= 1 + 0.22 * bumps(way, cell)
        v.co = Vector((at.x * half[0], at.y * half[1], (at.z + low) / (1 + low) * half[2]))
    for face in bm.faces:
        face.smooth = True
    return bm


def hot_spring(out, blend):
    rng = random.Random(4)
    stone, core = paint_stones(), kit.material("core", base=CORE, rough=0.95)
    rocks = []

    def lay(row, x, y, foot, half, turn, fine=3):
        ob = kit.from_bmesh("rock", boulder(rng, half, row, fine), stone)
        ob.location, ob.rotation_euler.z = (x, y, foot), turn
        kit.apply_transforms(ob)
        rocks.append(ob)

    for row, (off, *size) in enumerate(STONES):
        for x, y, a in ring(off, APART, row * 0.5):
            half = [v * rng.uniform(0.92, 1.08) for v in size]
            lay(row, x, y, -0.03, half, a + math.pi / 2 + rng.uniform(-0.2, 0.2))
    # small stones in most of the notches between two stones of the inner course, sunk between them and
    # the outer one: one, or a second that is smaller still beside it
    for x, y, a in ring(SMALL, APART, 0.5):
        if rng.random() < 0.8:
            size, side = rng.uniform(0.085, 0.125), rng.choice((-1, 1))
            for scale, along in ((1, 0), (0.62, side * size * 1.75))[: rng.choice((1, 1, 2))]:
                half = [scale * size * k for k in (rng.uniform(1.15, 1.4), rng.uniform(0.9, 1.05), 1.5)]
                at = x - along * math.sin(a), y + along * math.cos(a)
                lay(2, *at, rng.uniform(0.24, 0.28), half, a + math.pi / 2 + rng.uniform(-0.5, 0.5), 2)
    # the core under both courses, from just behind the water's edge
    solid = bmesh.new()
    inner, outer = ring(0.02), ring(OUT + 0.05)
    loops = [
        [solid.verts.new((x, y, z)) for x, y, _ in line]
        for line, z in ((outer, -0.05), (outer, 0.12), (inner, 0.29), (inner, 0.0))
    ]
    for a, b in zip(loops, loops[1:]):
        for i in range(len(a)):
            j = (i + 1) % len(a)
            solid.faces.new((a[i], a[j], b[j], b[i]))
    model = kit.join([*rocks, kit.from_bmesh("core", solid, core)], "hot_spring")
    kit.apply_transforms(model)
    kit.export([model, pool()], "hot_spring", out, blend)


def pool():
    """The water, in rounded rectangles one inside the other so that the UVs give the distance from
    the edge."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    half, north, south, _ = RIM
    insets = (-0.04, 0.12, 0.3, 0.55)
    rows = [[(x, y, d) for x, y, _ in ring(-d)] for d in insets]

    def face(points):
        made = bm.faces.new([bm.verts.new((x, y, WATER)) for x, y, _ in points])
        for loop, (_, _, d) in zip(made.loops, points):
            loop[uv].uv = (max(d, 0.0), 0.0)

    for a, b in zip(rows, rows[1:]):
        for i in range(len(a)):
            j = (i + 1) % len(a)
            face((a[i], a[j], b[j], b[i]))
    face(rows[-1])
    return kit.from_bmesh("pool", bm, kit.material("water_spring", base="#8bcdf6", rough=0.2))


# -- the duckboards --------------------------------------------------------------------------------
def rack(p, x0, x1, y0, y1, top, slats, along):
    """Slats side by side with gaps between, their tops at `top`. `along` is the way the row of them
    runs: "y" for slats that lie east to west, "x" for slats that lie north to south."""
    lo, hi = (y0, y1) if along == "y" else (x0, x1)
    pitch, gap = (hi - lo) / slats, 0.022
    for k in range(slats):
        a, b = lo + k * pitch + gap / 2, lo + (k + 1) * pitch - gap / 2
        corner = ((x0, a), (x1, b)) if along == "y" else ((a, y0), (b, y1))
        p.box("wood", (*corner[0], top - 0.06), (*corner[1], top), 0.012)


def duckboard(out, blend):
    p = kit.Parts(kit.Palette("duckboard", {"wood": WOOD, "frame": FRAME}, rough=0.75))
    pieces = []

    def piece(name):
        pieces.append(kit.join(p.take(), name))
        kit.apply_transforms(pieces[-1])

    # two racks to a tile, 5 px wide between their outlines and 13 long, each on a bearer 3 px wide
    # whose end shows under the front edge
    for x in (-0.25, 0.25):
        p.box("frame", (x - 0.09, -0.42, 0), (x + 0.09, 0.40, 0.08), 0.01)
        rack(p, x - 0.2, x + 0.2, -0.38, 0.42, 0.14, 6, "y")
    piece("boards")

    # two treads 14 px wide; they stand on legs near their ends
    def steps(treads):
        for top, y0, y1 in treads:
            rack(p, -0.45, 0.45, y0, y1, top, 7, "x")
            p.box("frame", (-0.43, y0 + 0.02, top - 0.09), (0.43, y1 - 0.02, top - 0.05))
            for x in (-0.30, 0.30):
                p.box("frame", (x - 0.055, y0 + 0.04, 0), (x + 0.055, y1 - 0.04, top - 0.05), 0.01)

    steps(((0.88, -0.40, -0.04), (0.44, -0.76, -0.43)))
    piece("steps")
    steps(((0.78, -0.27, 0.10), (0.33, -0.66, -0.32)))
    piece("steps_wet")

    p.box("wood", (0.27, 0.12, 0), (0.45, 0.30, 0.44), 0.02)
    p.box("frame", (0.25, 0.10, 0), (0.47, 0.32, 0.05), 0.01)
    piece("post")
    kit.export(pieces, "duckboard", out, blend)


# -- the sand --------------------------------------------------------------------------------------
def sand_heap(out, blend):
    """A long heap, 14 px wide and 15 long, steep at its foot and flat on top."""
    bm = bmesh.new()
    n, profile = 28, ((1.0, -0.02), (0.97, 0.10), (0.88, 0.22), (0.72, 0.31), (0.48, 0.365), (0.22, 0.385))
    rng = random.Random(2)
    wave = [1 + 0.02 * math.sin(3 * t + 0.6) + 0.015 * math.sin(5 * t) for t in (math.tau * i / n for i in range(n))]
    rows = []
    for r, z in profile:
        rows.append([])
        for i in range(n):
            t = math.tau * i / n
            # a little square, as drawn
            x, y = (math.copysign(abs(f) ** 0.86, f) for f in (math.cos(t), math.sin(t)))
            rows[-1].append(bm.verts.new((x * r * wave[i] * 0.43, y * r * wave[i] * 0.49, z + rng.uniform(0, 0.006))))
    for a, b in zip(rows, rows[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(rows[-1])
    heap = kit.from_bmesh("sand_heap", bm, kit.material("sand", base=SAND, rough=0.95))
    kit.smooth(heap, 80)
    kit.apply_transforms(heap)
    kit.export([heap], "sand_heap", out, blend)


# -- the steam -------------------------------------------------------------------------------------
# where a puff's lobes end up (east, south, up from its middle) and their radius
LOBES = (
    (-0.115, 0.02, -0.07, 0.115),
    (0.115, -0.02, -0.07, 0.115),
    (-0.105, -0.03, 0.10, 0.105),
    (0.105, 0.03, 0.10, 0.10),
    (0.0, 0.05, 0.02, 0.10),
)
SPOT = (0.25, 0.22)  # the puff's place in its tile, as drawn: 12 px east and 11.5 px down


def steam(out, blend):
    white = kit.material("steam", base="#ffffff", rough=1.0)
    pieces = []
    for name, foot, phase in (("sand_a", 0.0, 0.0), ("sand_b", 0.0, 0.5), ("pool_a", 1, 0.0), ("pool_b", 1, 0.5)):
        # what stands in the pool is drawn sunk with the people in it, so its steam starts higher
        foot = foot and WATER + SUNK
        bm = bmesh.new()
        places, moves = bm.loops.layers.uv.new("UVMap"), bm.loops.layers.uv.new("Move")
        for east, south, up, radius in LOBES:
            lobe = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=radius)["verts"]
            at = (SPOT[0] + east, -SPOT[1] - south, foot + up)
            for v in lobe:
                v.co.x, v.co.y, v.co.z = (a + b for a, b in zip(v.co, at))
            for face in {f for v in lobe for f in v.link_faces}:
                for loop in face.loops:  # the export turns v over
                    loop[places].uv = (at[0], 1 + at[1])
                    loop[moves].uv = (at[2], 1 - phase)
        pieces.append(kit.from_bmesh(name, bm, white))
        kit.smooth(pieces[-1], 180)
        kit.apply_transforms(pieces[-1])
    kit.export(pieces, "steam", out, blend)


MODELS = {"hot_spring": hot_spring, "duckboard": duckboard, "sand_heap": sand_heap, "steam": steam}


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS):
        kit.reset()
        MODELS[name](out, blend)
