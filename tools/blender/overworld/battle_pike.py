"""The Battle Pike: a giant Seviper lying on the ground, whose open mouth is the way in.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/battle_pike.py \\
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/battle_pike.glb.

Read off the Battle Frontier's western tileset (0x3b0-0x3fb, 16 px a tile): not quite four tiles wide. The
dark arcs across the body are drawn where one scale plate lies over the next, so it is made of sections, each
wider at its front. The yellow plates on the back lie flat on it, and the scales at its sides stand out, with
their undersides in shade. The mouth's roof is drawn in full, so its back wall leans away from us. The tongue
is the way in, and the tail stands up behind, leaning back.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of the south edge of the door's row but one: the tongue runs a tile further.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

COLOURS = {
    "grey": "#8a8a94",
    "shade": "#64647e",
    "navy": "#2c3562",
    "yellow": "#ffd22e",
    "olive": "#b79f33",
    "red": "#d2414f",
    "salmon": "#f09a78",
    "band": "#a9655c",
    "purple": "#ac73b4",
    "dark": "#1d2443",
    "white": "#ffffff",
}
N = 40  # points round the body
# the body's sections from the head back: (front y, back y, half width at the front, at the back, the heights)
SECTIONS = [
    (1.6, 3.35, 1.9, 1.74, 2.7, 2.42),
    (2.95, 4.5, 1.86, 1.64, 2.58, 2.2),
    (4.1, 5.6, 1.76, 1.34, 2.36, 1.75),
    (5.2, 6.1, 1.44, 0.5, 1.88, 0.9),
]


def hoop(wide, high, front, top, low=0.0):
    """An upright ring round the body, flat on the ground. It leans: its foot is at y = front, its top
    at y = top. Counter-clockwise as seen from behind, from the snake's left side up."""
    points = []
    for i in range(N):
        a = math.tau * i / N
        c, s = math.cos(a), math.sin(a)
        x = math.copysign(abs(c) ** 0.86, c) * wide
        z = max(low, high * (0.42 + 0.58 * s) if s > 0 else high * 0.42 * (1 + 1.25 * s))
        points.append((x, front + (top - front) * z / high, z))
    return points


def sweep(p, colour, points, radii, flat=1.0, n=12):
    """A tapering horn through `points`, `flat` times as deep as it is wide."""
    points = [Vector(v) for v in points]
    rings = []
    for k, at in enumerate(points):
        on = (points[min(k + 1, len(points) - 1)] - points[max(k - 1, 0)]).normalized()
        across = Vector((1, 0, 0)) - on * on.x
        across.normalize()
        up = on.cross(across)
        r = radii[k]
        rings.append(
            [
                at + across * r * math.cos(math.tau * i / n) + up * r * flat * math.sin(math.tau * i / n)
                for i in range(n)
            ]
        )
    ob = p.loft(colour, rings, 50)
    kit._fix_normals(ob)
    return ob


class Skin:
    """The body's surface, to lay plates and paint on."""

    def __init__(self, solids):
        verts, faces = [], []
        for ob in solids:
            k = len(verts)
            verts += [ob.matrix_basis @ v.co for v in ob.data.vertices]
            faces += [[k + i for i in f.vertices] for f in ob.data.polygons]
        self.tree = BVHTree.FromPolygons(verts, faces)

    def at(self, x, y):
        """The point of the surface above (x, y), and its normal."""
        spot, normal, _, _ = self.tree.ray_cast(Vector((x, y, 9)), Vector((0, 0, -1)))
        return spot, normal

    def plate(self, p, colour, outline, thick, lift=0.0, detail=4):
        """A plate of the (x, y) outline, counter-clockwise, that follows the surface."""
        middle = Vector((sum(x for x, _ in outline) / len(outline), sum(y for _, y in outline) / len(outline)))
        rim = []
        for a, b in zip(outline, outline[1:] + outline[:1]):
            rim += [Vector(a).lerp(Vector(b), k / detail) for k in range(detail)]
        verts, faces, n = [], [], len(rim)
        for t, up in ((1.0, lift - 0.05), (1.0, lift + thick * 0.6), (0.9, lift + thick), (0.45, lift + thick)):
            for q in rim:
                spot, normal = self.at(*middle.lerp(q, t))
                verts.append(spot + normal * up)
        spot, normal = self.at(*middle)
        verts.append(spot + normal * (lift + thick))
        for k in range(3):
            faces += [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for i in range(n)]
        faces += [(3 * n + i, 3 * n + (i + 1) % n, 4 * n) for i in range(n)]
        return p.add(kit.from_pydata("plate", verts, faces, p.mat(colour)), 35)


def tunnel(p, colour, rings, angle=50):
    """A loft without its first and last face, seen from inside: the mouth."""
    n = len(rings[0])
    verts = [v for ring in rings for v in ring]
    faces = [
        (k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i)
        for k in range(len(rings) - 1)
        for i in range(n)
    ]
    return p.add(kit.from_pydata("mouth", verts, faces, p.mat(colour)), angle)


def head(p):
    """The head round the open mouth: its outside, the lips and the inside."""
    outside = [
        hoop(1.88, 2.76, 1.4, 2.4),
        hoop(1.92, 2.78, -0.5, 1.9),
        hoop(1.88, 2.68, -1.25, 1.3),
        hoop(1.78, 2.58, -1.66, 1.02),
    ]
    lips = [hoop(1.66, 2.5, -1.74, 0.86, 0.03), hoop(1.5, 2.38, -1.62, 0.84, 0.06)]
    inside = [
        hoop(1.42, 2.3, -1.42, 0.92, 0.05),
        hoop(1.3, 2.12, -1.1, 0.88, 0.04),
        hoop(1.2, 1.94, -0.75, 0.82, 0.03),
        hoop(1.1, 1.76, -0.4, 0.76, 0.03),
        hoop(1.0, 1.6, -0.1, 0.7, 0.02),
        hoop(0.92, 1.46, 0.15, 0.66, 0.02),
        hoop(0.84, 1.36, 0.6, 1.0, 0.02),
        hoop(0.6, 1.1, 1.6, 1.7, 0.02),
    ]
    rings = [*outside, *lips, *inside]
    skin = tunnel(p, "grey", rings)
    first = len(outside) - 1

    def band(k):  # which ring a face is of, and how far up it is, 0 at the sides and 1 on top
        return range(k * N, (k + 1) * N)

    def upper(i):
        return math.sin(math.tau * (i % N + 0.5) / N)

    paint = {"red": set(), "salmon": set(), "dark": set(), "yellow": set(), "purple": set(), "shade": set()}
    for k in range(len(rings) - 1):
        for f in band(k):
            up, right = upper(f), math.cos(math.tau * (f % N + 0.5) / N) > 0
            if k >= first + 7:
                paint["dark"].add(f)
            elif k >= first + 2:
                arcs = up > 0.35 and k in (first + 4, first + 6)
                gums = -0.55 < up < 0.15 and k == first + 3
                paint["salmon" if arcs or gums else "red"].add(f)
            elif k >= first - 1 and up < 0.12:
                paint["yellow"].add(f)
            elif k >= first - 1 and right:
                paint["purple"].add(f)
            elif k < first - 1 and up < 0.2:
                paint["shade"].add(f)
    for colour, faces in paint.items():
        p.repaint(skin, colour, faces)
    return skin


def body(p):
    solids = []
    for k, (y0, y1, w0, w1, h0, h1) in enumerate(SECTIONS):
        lean = 0.35
        rings = [hoop(w0 - 0.03, h0 - 0.03, y0 - lean, y0 + lean), hoop(w0, h0, y0 + 0.08 - lean, y0 + 0.08 + lean)]
        for t in (0.3, 0.55, 0.8, 1.0):
            bow = math.sin(math.pi / 2 * t) if k == len(SECTIONS) - 1 else t
            w, h = (
                w0 + (w1 - w0) * (1 - math.cos(math.pi / 2 * t) if k == len(SECTIONS) - 1 else bow),
                h0 + (h1 - h0) * t,
            )
            y = y0 + (y1 - y0) * bow
            rings.append(hoop(w, h, y - lean * (1 - t), y + lean * (1 - t)))
        ob = p.loft("grey", rings, 50)
        kit._fix_normals(ob)
        low = {
            2 + k * N + i for k in range(len(rings) - 1) for i in range(N) if math.sin(math.tau * (i + 0.5) / N) < 0.2
        }
        p.repaint(ob, "shade", low)
        p.repaint(ob, "navy", {0, *range(2, 2 + N)})
        solids.append(ob)
    return solids


def face(p, skin):
    """What is on the head: the line down its middle, the eyes and the patch beside one."""
    skin.plate(p, "navy", [(-0.035, 1.12), (0.035, 1.12), (0.035, 2.0), (-0.035, 2.0)], 0.012, 0, 6)
    skin.plate(p, "yellow", [(0.42, 1.42), (0.78, 1.3), (1.12, 1.75), (0.95, 2.2), (0.6, 2.35), (0.44, 2.0)], 0.03)
    for s in (-1, 1):
        shape = [(0.72, 1.62), (1.0, 1.12), (1.34, 0.86), (1.42, 1.3), (1.2, 1.75), (0.95, 1.86)]
        for colour, grow, thick in (("navy", 1.12, 0.04), ("salmon", 0.95, 0.07)):
            cx, cy = 1.1, 1.42
            outline = [(s * (cx + (x - cx) * grow), cy + (y - cy) * grow) for x, y in shape]
            skin.plate(p, colour, outline if s > 0 else outline[::-1], thick)
        for colour, size, dx, up in (("navy", 0.19, 0.0, 0.03), ("white", 0.12, -0.03, 0.11)):
            spot, normal = skin.at(s * 1.1 + dx, 1.38)
            ball = kit.sphere("eye", size, (0, 0, 0), p.mat(colour), 16, 8, (1, 1, 0.45))
            ball.matrix_basis = (
                Matrix.Translation(spot + normal * up) @ normal.to_track_quat("Z", "Y").to_matrix().to_4x4()
            )
            kit.apply_transforms(ball)
            p.add(ball, 40)


def back(p, solids):
    """The yellow plates along the back and the scales at the sides."""
    skin = Skin(solids)
    for y, half, long in ((1.98, 0.6, 0.34), (2.87, 0.66, 0.4), (3.92, 0.66, 0.44), (5.02, 0.58, 0.42)):
        hexagon = [(half, -long / 2), (half, long / 2), (0, long), (-half, long / 2), (-half, -long / 2), (0, -long)]
        for colour, grow, thick in (("navy", 1.08, 0.03), ("yellow", 0.98, 0.075)):
            skin.plate(p, colour, [(x * grow, y + v * grow) for x, v in hexagon], thick)
    for s in (-1, 1):
        for y, x in ((1.35, 1.82), (2.85, 1.78), (4.3, 1.66)):
            scale = kit.sphere("scale", 1.0, (0, 0, 0), p.mat("yellow"), 20, 10, (0.52, 0.42, 0.34))
            p.add(scale, 50)
            p.repaint(scale, "olive", lambda c, n: c.z < 0)
            scale.location = (s * x, y, 0.95)
            scale.rotation_euler = (0.35, 0, 0)
            kit.apply_transforms(scale)


# the tail's blade: its outer and inner curve, and the barb at its foot
OUTER = [
    (1.35, -0.1),
    (1.56, 0.4),
    (1.5, 1.1),
    (1.4, 1.75),
    (1.46, 2.42),
    (1.06, 3.08),
    (0.5, 3.68),
    (-0.3, 4.05),
    (-1.94, 4.1),
]
INNER = [(-1.94, 4.1), (-0.95, 3.72), (-0.45, 3.2), (-0.22, 2.6), (0.0, 1.98)]
BARB = [(0.72, 1.82), (0.9, 1.45), (0.42, 1.06), (0.7, 0.5), (0.8, 0.0)]


def curve(points, steps=5):
    """A smooth curve through `points`."""
    ends = [points[0], *points, points[-1]]
    out = []
    for a, b, c, d in zip(ends, ends[1:], ends[2:], ends[3:]):
        for k in range(steps):
            t = k / steps
            out.append(
                tuple(
                    0.5 * (2 * q + (r - p) * t + (2 * p - 5 * q + 4 * r - s) * t * t + (3 * q - p - 3 * r + s) * t**3)
                    for p, q, r, s in zip(a, b, c, d)
                )
            )
    return [*out, points[-1]]


def tail(p):
    """Upright from the end of the body, leaning back: a blade with a red edge."""
    sweep(
        p, "shade", [(0.2, 5.0, 0.8), (0.75, 5.55, 0.7), (1.1, 5.72, 0.85), (1.15, 5.85, 1.25)], [0.8, 0.62, 0.52, 0.4]
    )
    lean = Matrix.Translation((0, 5.62, 0.55)) @ Matrix.Rotation(math.radians(-25), 4, "X")
    outer = curve(OUTER)
    blade = [*outer, *curve(INNER)[1:], *BARB]
    edge = [*outer[17:36], *curve([outer[35], (0.25, 3.6), (0.8, 2.9), (1.16, 2.2), outer[17]])[1:-1]]
    for colour, shape, deep in (("shade", blade, 0.16), ("red", edge, 0.2)):
        ob = kit.extrude("tail", shape, deep, mat=p.mat(colour), bevel=0.035, segments=2)
        ob.matrix_basis = lean @ ob.matrix_basis
        kit.apply_transforms(ob)
        p.add(ob)


def mouth(p):
    """The two fangs, and the tongue with its bands and its forked tip."""
    for s in (-1, 1):
        points = [
            (s * 1.0, 0.8, 2.08),
            (s * 1.04, 0.6, 1.92),
            (s * 1.02, 0.3, 1.6),
            (s * 0.95, 0.06, 1.15),
            (s * 0.86, -0.1, 0.7),
        ]
        sweep(p, "salmon", points, [0.17, 0.2, 0.18, 0.13, 0.02])
    half = 0.52
    outline = [(-0.66, 0.6), (-0.66, -1.7), (-0.7, -2.1), (-1.18, -2.5), (-0.5, -2.42), (0, -2.42)]
    outline += [(-x, y) for x, y in reversed(outline[:-1])]
    p.plan("red", outline, 0.0, 0.035, 0.01)
    count, y0, y1 = 24, -2.44, 0.5
    for k in range(count):
        a, b = y0 + (y1 - y0) * k / count, y0 + (y1 - y0) * (k + 1) / count
        p.box("salmon" if k % 2 else "band", (-half, a, 0.0), (half, b, 0.075 if k % 2 else 0.055))


def build(name, out, blend):
    kit.reset()
    p = kit.Parts(kit.Palette(name, COLOURS, rough=0.55))
    front = head(p)
    solids = body(p)
    face(p, Skin([front]))
    back(p, [front, *solids])
    tail(p)
    mouth(p)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model], name, out, blend)


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    build("battle_pike", out, blend)
