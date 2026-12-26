"""A waterfall: a tile of the sheet of water, the edge it falls over and the foam at its foot.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/waterfall.py [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/waterfall.glb. The General tileset draws it: 0x0b3 (0x0bb and 0x0bc at its
west and east ends) is the edge, 0x0b9 the sheet and 0x0c1 the foam. The map drops a tile per row, so a tile of the
sheet comes down from one tile up at its north edge to its own height at the south one, and the tiles
of a waterfall make one slope.

  brink   the first tile: level where it leaves the pool above, bending over into the slope. A thin
          sheet from it lies over the end of the pool, and fades out there
  brink_w, brink_e
          the same at the fall's ends, where the pool's bank curves out into the cliff
  sheet   the slope
  foam    a tile of white water where the fall lands

The shaders move them (`water_fall`, waterfall.gdshader, `water_fall_pool`, waterfall_pool.gdshader, and
`water_foam`, foam.gdshader) by where they are in the world, so the bands and the foam run on from tile to
tile. UV.y (V as glTF and Godot count it) is how far down the slope a point is, 0 to 1, and over the pool how
near its edge. UV.x is 0 in `sheet`. In the brinks it is 1 and how far the point is from the pool's bank, so
that the shader can draw the bright edge and the bank. In `foam` UV.x is how high the foam stands there (0-1).

Units are tiles, the front faces -Y, and the origin is the middle of the tile, on its ground.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

STEPS = 8  # from north to south
SKIRT = 0.7  # how far the sheet's sides reach down, where a cliff beside it leaves a gap
FOAM = 0.3  # how high the foam stands at the foot of the fall
OVER = 0.7  # how far the brink's thin sheet reaches out over the pool
LIFT = 0.012  # and how high the edge is over the pool's water
FAR = 2  # from the bank: none here
OUT = 0.86  # how far it reaches out over the tile


def slope(name, falls, mat, bank=None, over=None):
    """The sheet, `falls(t)` high at `t` from its north edge to the south one. `bank(x)` is how far `x` is
    from the bank of the pool it comes from, for a brink, and `over` the material of its thin sheet."""
    verts, uvs, faces = [], [], []
    for k in range(STEPS + 1):
        t = k / STEPS
        for x, down in ((-0.5, SKIRT), (-0.5, 0), (0.5, 0), (0.5, SKIRT)):
            verts.append((x, 0.5 - t, falls(t) - down))
            uvs.append((1 + bank(x) if bank else 0, 1 - t))
    for k in range(STEPS):
        for i in range(3):
            a = 4 * k + i
            faces.append((a, a + 4, a + 5, a + 1))
    ob = surface(name, verts, uvs, faces, mat)
    if not bank:
        return ob
    pool = surface(
        name + "_pool",
        [(x, 0.5 + y, falls(0)) for y in (OVER, 0) for x in (-0.5, 0.5)],
        [(1 + bank(x), v) for v in (1, 0) for x in (-0.5, 0.5)],
        [(0, 2, 3, 1)],
        over,
    )
    return kit.join([ob, pool], name)


def foam():
    """A bank of foam along the fall's foot, high against the sheet and thin at its south edge."""
    wide, deep = 8, 8
    verts, uvs, faces = [], [], []
    for j in range(deep + 1):
        t = j / deep
        high = math.cos(t * math.pi / 2) ** 0.8 if j < deep else 0.0
        for i in range(wide + 1):
            verts.append((i / wide - 0.5, 0.62 - t * (OUT + 0.12), FOAM * high + 0.012))
            uvs.append((high, 1 - t))
    for j in range(deep):
        for i in range(wide):
            a = (wide + 1) * j + i
            faces.append((a, a + wide + 1, a + wide + 2, a + 1))
    return surface("foam", verts, uvs, faces, kit.material("water_foam", "#dee6ee", rough=1.0))


def surface(name, verts, uvs, faces, mat):
    ob = kit.from_pydata(name, verts, faces, mat)
    layer = kit.uv_layer(ob.data)
    for loop, at in zip(ob.data.loops, layer.data):
        at.uv = uvs[loop.vertex_index]
    kit.smooth(ob, 60)
    return ob


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    water = kit.material("water_fall", "#8ba4de", rough=1.0)
    # level at the edge, and as steep as the sheet where it goes over into it
    pool = kit.material("water_fall_pool", "#8ba4de", rough=1.0)
    banks = {"brink": lambda x: FAR, "brink_w": lambda x: 0.5 + x, "brink_e": lambda x: 0.5 - x}
    pieces = [
        slope(name, lambda t: 1 + LIFT * (1 - t) - 2 * t * t + t**3, water, bank, pool) for name, bank in banks.items()
    ]
    pieces += [slope("sheet", lambda t: 1 - t, water), foam()]
    kit.export(pieces, "waterfall", out, blend)


main()
