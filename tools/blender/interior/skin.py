"""Smooth round bodies for Pokémon: balls and limbs melted into one skin, painted with soft-edged patches.

The outdoor models use it (../overworld/kecleon.py, route_pokemon.py). The front faces -Y, as kit's does.
"""

import math

import kit
from mathutils import Vector


def ball(at, size, turn=0.0):
    """An ellipsoid of half sizes `size`, tipped forward by `turn`."""
    ob = kit.sphere("ball", 1, at, None, 24, 14, size)
    ob.rotation_euler.x = turn
    return ob


def limb(*points):
    """Balls along a bent line of (x, y, z, radius), close enough to melt into one limb."""
    balls = []
    for p, q in zip(points, points[1:]):
        steps = max(2, math.ceil((Vector(q[:3]) - Vector(p[:3])).length / (0.35 * min(p[3], q[3]))))
        balls += [[a + (b - a) * k / steps for a, b in zip(p, q)] for k in range(steps)]
    return [ball(b[:3], [b[3]] * 3) for b in [*balls, points[-1]]]


def both(points):
    """`limb` on either side of the body."""
    return [b for s in (-1, 1) for b in limb(*[(s * x, y, z, r) for x, y, z, r in points])]


def melt(p, colour, balls, faces, voxel=0.013, soft=8):
    """One smooth skin of about `faces` triangles over all the `balls`."""
    ob = kit.join(balls, "skin")
    kit.apply_transforms(ob)
    remesh = ob.modifiers.new("Melt", "REMESH")
    remesh.mode, remesh.voxel_size = "VOXEL", voxel
    smooth = ob.modifiers.new("Soft", "SMOOTH")
    smooth.factor, smooth.iterations = 0.5, soft
    ob = kit.join([ob], "skin")
    fewer = ob.modifiers.new("Fewer", "DECIMATE")
    fewer.ratio = min(1.0, faces / (2 * len(ob.data.polygons)))
    ob = kit.join([ob], "skin")
    p.palette.paint(ob, colour)
    return p.add(ob, 180)


def stain(p, ob, field):
    """Paint a melted `ob` in the palette's colours, taken as a row of cells: `field(point)` says where on the
    row a point lies, k + 0.5 being the middle of colour k. A patch's edge runs where the field crosses a whole
    number, smoothly across the triangles, so a patch only borders the colours next to its own."""
    uv, count = kit.uv_layer(ob.data), len(p.palette.keys)
    along = [min(max(field(v.co), 0.5), count - 0.5) / count for v in ob.data.vertices]
    for loop in ob.data.loops:
        uv.data[loop.index].uv = (along[loop.vertex_index], 0.5)
    return ob


def patch(inside, soft=0.07):
    """How far a point is into a patch for `stain`, from 0 well outside to 1 well inside, its edge at a half,
    by how deep `inside` it is in tiles (negative outside)."""
    return min(1.0, max(0.0, 0.5 + inside / (2 * soft)))


def on_skin(ob, x, z, out=0.0, behind=False):
    """The point of `ob` that is seen at (x, z) from ahead, or from behind, moved `out` of it."""
    way = -1 if behind else 1
    hit, at, normal, _ = ob.ray_cast((x, -2 * way, z), (0, way, 0))
    if not hit:
        raise ValueError(f"nothing of the skin at {x}, {z}")
    return at + normal * out
