"""What a secret base can be made in: the big pointed tree, the wide shrub and the recess in a cliff.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/secret_base.py \\
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all three to godot/assets/overworld, or only --variant's:

  secret_tree   two tiles by two (General 0x01e 0x01f over 0x026 0x027), on seven routes: five storeys
                of pointed sprays, each a star seen from above, wide and dark at the foot and pale
                at the top, on a short trunk
  secret_shrub  three or four tiles wide and one deep (Fortree 0x270 0x271 0x272, with its crown on
                the row behind), on Routes 119 and 120: a long mound of the same leaves, a mesh per
                width, `three` and `four`
  secret_cave   half a tile wide (General 0x1a0, 0x1a8 and 0x1b0, and Fallarbor 0x208 in ash rock), in
                the cliffs of twelve routes: a square cut in the rock face with a smaller, dark
                hole in it. A mesh per kind of rock, `rock` and `ash`

The game draws the plants in the colours of the small evergreens they stand among, so they are built of the
same sprays (evergreen.py). The pale patches on the shrub's top are light on the lumps there, one to
each tile between the ends.

Units are tiles, the front faces -Y. The tree's origin is its trunk's foot, the shrub's the middle of
its westernmost tile. The recess lies on the slope that a cliff's face is in 3D, and its origin is the
slope's foot in the middle of the tile.
"""

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "interior")]
import evergreen  # noqa: E402
import kit  # noqa: E402
from mathutils import Vector  # noqa: E402

# as evergreen.TIERS: height of the branches' foot, radius, drop to the tips, sprays, light at the tips
TREE = (
    (0.92, 0.90, 0.66, 14, 0.40),
    (1.30, 0.97, 0.62, 14, 0.50),
    (1.70, 0.86, 0.58, 12, 0.64),
    (2.06, 0.64, 0.52, 10, 0.84),
    (2.36, 0.38, 0.42, 7, 1.0),
)
# the shrub's, the sprays given as how many tiles lie between them
SHRUB = (
    (0.52, 0.52, 0.52, 0.36, 0.40),
    (0.82, 0.54, 0.50, 0.36, 0.56),
    (1.06, 0.46, 0.44, 0.34, 0.76),
    (1.20, 0.33, 0.34, 0.32, 1.0),
)
SPRIGS = 22  # the pale leaves along its ridge
DEEP = 0.54  # half its depth, at the most

# the recess: how far each ring of it is from the middle, and how far it stands out of the cliff's slope
RECESS = ((0.34, -0.20), (0.25, 0.14), (0.165, 0.14), (0.15, 0.05))
FACE = math.radians(60)  # how steep that slope is halfway up
STONE = {"rock": ("#86646c", "#413141"), "ash": ("#77785a", "#2c2f3c")}  # the rock, and the dark in the hole


def tree():
    kit.reset()
    return [evergreen.build("secret_tree", TREE, blunt=0.34, trunk=1.7)]


def shrub(tiles, mat):
    half = tiles / 2 - 0.04
    flat = half - DEEP  # half the straight stretch of its sides: the ends are round

    def place(angle, radius, height):
        """Round the mound at an even pace: the leaves grow from a line along its middle."""
        side, end = 2 * flat, math.pi * radius
        d = (angle / math.tau % 1) * 2 * (side + end)
        way, d = (1, d) if d < side + end else (-1, d - side - end)
        if d < side:
            x, out = d - flat, Vector((0, -1, 0))
        else:
            t = (d - side) / radius - math.pi / 2
            x, out = flat, Vector((math.cos(t), math.sin(t), 0))
        x *= way
        lump = math.cos(math.tau * (x - (0 if tiles % 2 else 0.5)))
        low = max(0.0, abs(x) - flat + 0.5) / 0.5
        return Vector((x, 0, (0.07 * lump - 0.12 * low * low) * max(0.0, height - 0.5))), way * out

    around = [
        (height, radius, drop, round((4 * flat + math.tau * radius) / apart), light)
        for height, radius, drop, apart, light in SHRUB
    ]
    name = {3: "three", 4: "four"}[tiles]
    model = kit.join([evergreen.build(name, around, place, trunk=0, mat=mat), ridge(place, mat)], name)
    model.location.x = (tiles - 1) / 2  # the game's view puts its origin on the first tile
    kit.apply_transforms(model)
    return model


def ridge(place, mat):
    """What closes the mound's top, where the uppermost leaves of both sides start."""
    height, radius, n = SHRUB[-1][0], SHRUB[-1][1], 2 * SPRIGS
    verts, light = [], []
    for out, down, pale, dark in ((0.72, 0.17, 0.95, 0.40), (0.45, 0.03, 0.95, 0.52), (0.0, -0.015, 0.92, 0.74)):
        for i in range(n):
            start, direction = place(math.tau * i / n, radius, height)
            verts.append(start + direction * radius * out + Vector((0, 0, height - down)))
            light.append(dark if i % 2 else pale)
    faces = [(k + i, k + (i + 1) % n, k + n + (i + 1) % n, k + n + i) for k in (0, n) for i in range(n)]
    top = kit.from_pydata("ridge", verts, faces, mat)
    uv = top.data.uv_layers.new()
    for loop in top.data.loops:
        uv.data[loop.index].uv = ((8 + 112 * light[loop.vertex_index]) / 128, 0.25)
    kit.smooth(top, 80)
    return top


def shrubs():
    kit.reset()
    mat = evergreen.material()
    return [shrub(3, mat), shrub(4, mat)]


def recess(name):
    """Square rings from the rock around it in to the hole, on a plane as steep as the cliff."""
    along, out = Vector((0, math.cos(FACE), math.sin(FACE))), Vector((0, -math.sin(FACE), math.cos(FACE)))
    verts = [
        Vector((u * half, 0, 0.5)) + along * (v * half) + out * proud
        for half, proud in RECESS
        for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    ]
    last = 4 * (len(RECESS) - 1)
    faces = [(k + i, k + (i + 1) % 4, k + 4 + (i + 1) % 4, k + 4 + i) for k in range(0, last, 4) for i in range(4)]
    stone, dark = STONE[name]
    model = kit.from_pydata(
        name, verts, [*faces, tuple(range(last, last + 4))], kit.material(f"{name}_stone", stone, rough=1)
    )
    kit.set_material(model, kit.material(f"{name}_dark", dark, rough=1), [len(faces)])
    kit.add_bevel(model, 0.018, segments=2, angle=30)
    return model


def recesses():
    kit.reset()
    return [recess(name) for name in STONE]


MODELS = {"secret_tree": tree, "secret_shrub": shrubs, "secret_cave": recesses}

if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS):
        kit.export(MODELS[name](), name, out, blend)
