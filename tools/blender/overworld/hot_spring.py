"""Lavaridge's hot spring: the pool in its ring of rocks, the duckboards and steps that lead to it
from the Pokémon Center's back door, the heaps of hot sand people lie under, and the steam.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/hot_spring.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all four to godot/assets/overworld, or only --variant's. Read off the Lavaridge tileset, 16 px a tile:

  hot_spring  the ring of rocks and its water, a 6x5 block (0x299-0x29d over 0x2b1-0x2b5). The drawing
              has two courses: pale stones round the water's edge, and before them on the outside a lower
              row in their shade, dark blue. Each stone's sides are darker than its top, so that the ring
              keeps the drawing's contrast, and a nearly black core shows in the gaps.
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
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import bmesh  # noqa: E402
import kit  # noqa: E402

# the tops and the sides of the course round the water and of the one in its shade, and the gaps
STONE, SHADED, CORE = ("#a6a696", "#62636c"), ("#5c6080", "#343a5c"), "#1f2546"
STEEP = 0.68  # a face whose normal rises less than this is a side
WOOD, FRAME = "#d9b862", "#5d4a3c"
SAND = "#ecd184"

# -- the pool ------------------------------------------------------------------------------------
WATER = 0.26  # its surface
SUNK = 0.5  # how far people sit below the ground in the pool: `stand_height` in object_types.json
# the line the stones round the water stand on: half its width, its north and south ends, its corners
RIM = (2.27, 1.90, -1.80, 0.62)
OUT = 0.30  # from there to the outer course
APART = 0.5  # the stones, as drawn: one every 8 px
STONES = ((0.0, 0.265, 0.235, 0.62), (OUT, 0.265, 0.20, 0.37))  # each course: how far out, and a stone's half size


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


def cuts(rng):
    """The planes that make a plump stone with large flat faces, no two alike: a tipped top, four
    broad shoulders and the corners off its sides."""
    planes = [((rng.uniform(-0.22, 0.22), rng.uniform(-0.25, 0.1), 1.0), rng.uniform(0.80, 0.90))]
    start = rng.uniform(0, 90)
    for k in range(4):
        a = math.radians(start + 90 * k + rng.uniform(-16, 16))
        planes.append(((math.cos(a), math.sin(a), rng.uniform(0.7, 1.1)), rng.uniform(0.95, 1.05)))
    for k in range(4):
        a = math.radians(45 + 90 * k + rng.uniform(-12, 12))
        planes.append(((math.cos(a), math.sin(a), rng.uniform(0.0, 0.2)), rng.uniform(1.08, 1.18)))
    return tuple(planes)


def hot_spring(out, blend):
    rng = random.Random(4)
    core, courses = kit.material("core", base=CORE, rough=0.95), []
    for i, (name, colour, (off, along, across, tall)) in enumerate(zip(("stone", "shaded"), (STONE, SHADED), STONES)):
        lumps = []
        for x, y, a in ring(off, APART, i * 0.5):
            wide, deep, high = (v * rng.uniform(0.93, 1.07) for v in (along, across, tall))
            lumps.append(((x, y), (wide, deep, high), cuts(rng), a + math.pi / 2 + rng.uniform(-0.15, 0.15)))
        rocks = kit.rock(lumps, kit.material(name, base=colour[0], rough=0.85))
        rocks.data.materials.append(kit.material(f"{name}_side", base=colour[1], rough=0.85))
        for face in rocks.data.polygons:
            face.material_index = int(face.normal.z < STEEP)
        courses.append(rocks)
    # the core under both courses, from just behind the water's edge
    solid = bmesh.new()
    inner, outer = ring(-0.05), ring(OUT + 0.08)
    loops = [
        [solid.verts.new((x, y, z)) for x, y, _ in line]
        for line, z in ((outer, -0.05), (outer, 0.16), (inner, 0.40), (inner, 0.0))
    ]
    for a, b in zip(loops, loops[1:]):
        for i in range(len(a)):
            j = (i + 1) % len(a)
            solid.faces.new((a[i], a[j], b[j], b[i]))
    model = kit.join([*courses, kit.from_bmesh("core", solid, core)], "hot_spring")
    kit.apply_transforms(model)
    kit.export([model, pool()], "hot_spring", out, blend)


def pool():
    """The water, in rounded rectangles one inside the other so that the UVs give the distance from
    the edge."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    half, north, south, _ = RIM
    insets = (-0.05, 0.12, 0.3, 0.55)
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
