"""What people lie on and under on Route 109's beach: parasols, sun loungers and air mats.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/beach.py \\
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all three to godot/assets/overworld, or only --variant's:

  parasol      `blue` 0x2e2-0x2f3, `red` 0x2e4-0x2f5 and `green` 0x2e6-0x2f7, two tiles by three
  sun_lounger  0x2e1, 0x2e9, 0x2f1, a tile by three with its head to the north
  air_mat      0x2e0, 0x2e8, 0x2f0, the same

Read off the Slateport tileset. A parasol is a round dome of coloured and white panels, eight on the blue
one and ten on the others. The darker band round it is a hanging flap to each panel, in the shade, with dark
cuts between them that go up to the dome; the brown round on the sand is its shadow, which the game view
casts by itself. The lounger is a white plastic one with slots along it, arm rests and wheels, and the air mat
a blue one of four tubes with a pillow across its end, both after photos of real ones.

Units are tiles. A parasol's origin is the foot of its pole, the others' the middle of the second tile.
"""

import math
import sys
from pathlib import Path

import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

CLOTH = {"white": "#f4f5f8", "red": "#f4724a", "blue": "#5cc3ec", "green": "#90e472", "pole": "#6aa9b2"}
PLASTIC = {"plastic": "#eaeff0", "wheel": "#d3dbdd"}
VINYL = {"tube": "#52aaea"}
PANELS = {"blue": 8, "red": 10, "green": 10}
RIM, TOP, REACH, FLAP = 1.46, 1.88, 0.95, 0.20  # a dome's lower edge, its top, its radius, how far its flaps hang


def rim(colour, turn):
    """The dome's edge at `turn`, in panels from the one that faces the front: its angle and its radius."""
    # half a panel's turn, so that one faces the front: a white one where there are eight, else a coloured one
    angle = math.radians(-90 + 360 / PANELS[colour] * (turn - 0.5))
    return angle, REACH * (0.982 + 0.018 * math.sin(math.pi * (turn % 1)))


def is_coloured(colour, panel):
    return panel % 2 == (1 if colour == "blue" else 0)


def dome(p, colour):
    """The cloth, from the top down over the dome and up again inside."""
    each, thick = 6, 0.025
    turns = PANELS[colour] * each
    outside = [(i / 8, RIM + (TOP - RIM) * (1 - (i / 8) ** 2.1)) for i in range(1, 9)]
    rings = [*outside, *((r - thick, z - thick * 0.6) for r, z in reversed(outside))]
    verts, faces, coloured = [(0, 0, TOP)], [], set()
    for r, z in rings:
        for j in range(turns):
            a, reach = rim(colour, j / each)
            reach = r * (REACH + (reach - REACH) * r)
            verts.append((reach * math.cos(a), reach * math.sin(a), z))
    verts.append((0, 0, TOP - 0.05))
    end = len(verts) - 1

    def face(j, *corners):
        if is_coloured(colour, j // each):
            coloured.add(len(faces))
        faces.append(corners)

    for j in range(turns):
        n = (j + 1) % turns
        face(j, 0, 1 + j, 1 + n)
        for k in range(len(rings) - 1):
            a = 1 + k * turns
            face(j, a + j, a + turns + j, a + turns + n, a + n)
        a = 1 + (len(rings) - 1) * turns
        face(j, a + j, end, a + n)
    ob = kit.from_pydata("dome", verts, faces, p.mat("white"))
    p.add(ob, 32)
    p.repaint(ob, colour, coloured)


def flaps(p, colour):
    """The hanging edge: a flap to each panel, cut apart from its neighbours all the way up to the dome."""
    across, down, thick = 8, 5, 0.022
    width = 2 * math.pi * REACH / PANELS[colour]
    for panel in range(PANELS[colour]):
        verts = []
        for back in (0, 1):
            for k in range(down + 1):
                t = k / down
                # the cut widens downwards, and the lower corners are round
                gap = (0.018 + 0.016 * t + 0.055 * max(0.0, (t - 0.6) / 0.4) ** 2.5) / width
                for i in range(across + 1):
                    u = gap + (1 - 2 * gap) * i / across
                    a, r = rim(colour, panel + u)
                    r += 0.022 * math.sin(math.pi * t / 2) - thick * back
                    z = RIM + 0.004 - FLAP * t - 0.018 * t * math.sin(math.pi * u)
                    verts.append((r * math.cos(a), r * math.sin(a), z))
        row, side = across + 1, (across + 1) * (down + 1)
        faces = []
        for k in range(down):
            for i in range(across):
                a = k * row + i
                faces += [
                    (a, a + row, a + row + 1, a + 1),
                    (side + a, side + a + 1, side + a + row + 1, side + a + row),
                ]
        loop = [*range(row), *(k * row + across for k in range(1, down + 1))]
        loop += [*(down * row + i for i in range(across - 1, -1, -1)), *(k * row for k in range(down - 1, 0, -1))]
        for a, b in zip(loop, loop[1:] + loop[:1]):
            faces.append((a, b, side + b, side + a))
        ob = kit.from_pydata("flap", verts, faces, p.mat(colour if is_coloured(colour, panel) else "white"))
        kit._fix_normals(ob)
        p.add(ob, 40)


def parasol(p, colour):
    dome(p, colour)
    flaps(p, colour)
    p.lathe("pole", [(0, 0), (0.055, 0), (0.05, TOP - 0.06), (0, TOP - 0.06)], segments=14)
    p.lathe("white", [(0, TOP - 0.03), (0.075, TOP - 0.03), (0.07, TOP + 0.05), (0.03, TOP + 0.085), (0, TOP + 0.09)])
    p.lathe("pole", [(0, TOP - 0.04), (0.095, TOP - 0.04), (0.09, TOP + 0.008), (0, TOP + 0.012)])
    for k in range(PANELS[colour]):  # the ribs under the cloth
        a, r = rim(colour, k)[0], REACH * 0.80
        ends = [(0.03, RIM - 0.08), (r, RIM + (TOP - RIM) * 0.32)]
        points = [(x * math.cos(a), x * math.sin(a), z) for x, z in ends]
        p.add(kit.tube("rib", points, 0.012, p.mat("pole"), 5))


def moulded(p, outline, holes, thick, foot, slope, bevel=0.012):
    """A plate of plastic with holes through it, its edges rounded off. `outline` and `holes` are drawn as
    (x, along); `foot` is where along 0 lies, as (y, z) of the upper side, and `slope` how it rises from there."""
    cu = bpy.data.curves.new("plate", "CURVE")
    cu.dimensions, cu.fill_mode = "2D", "BOTH"
    cu.extrude, cu.bevel_depth, cu.offset, cu.bevel_resolution = thick / 2 - bevel, bevel, -bevel, 1
    for shape in (outline, *holes):
        line = cu.splines.new("POLY")
        line.points.add(len(shape) - 1)
        for point, (x, y) in zip(line.points, shape):
            point.co = (x, y, 0, 1)
        line.use_cyclic_u = True
    drawn = bpy.data.objects.new("plate", cu)
    bpy.context.collection.objects.link(drawn)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(drawn.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(drawn)
    c, s = math.cos(slope), math.sin(slope)
    verts = []
    for v in me.vertices:
        along, up = v.co.y, v.co.z - thick / 2
        verts.append((v.co.x, foot[0] + along * c - up * s, foot[1] + along * s + up * c))
    faces = [tuple(f.vertices) for f in me.polygons]
    bpy.data.meshes.remove(me)
    ob = kit.from_pydata("plate", verts, faces, p.mat("plastic"))
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(ob.data)
    bm.free()
    kit._fix_normals(ob)
    p.palette.paint(ob, "plastic")
    return p.add(ob, 50)


def slots(half, ends, count=7, wide=0.034):
    """Slots along a plate, `ends(x)` giving where one at x starts and stops."""
    holes = []
    for k in range(count):
        x = -half + 2 * half * k / (count - 1)
        (a, b), w = ends(x), wide / 2
        e = w * 0.6
        holes.append([(x - w, a + e), (x - e, a), (x + e, a), (x + w, a + e)])
        holes[-1] += [(x + w, b - e), (x + e, b), (x - e, b), (x - w, b - e)]
    return holes


def bar(p, points, thick, x0, x1, colour="plastic"):
    """A flat bar along `points`, as (y, z), `thick` where it is seen from the side."""
    left, right = [], []
    for i, (y, z) in enumerate(points):
        dirs = [math.atan2(b[1] - a[1], b[0] - a[0]) for a, b in zip(points, points[1:])][max(i - 1, 0) : i + 1]
        half = (dirs[-1] - dirs[0]) / 2
        a, reach = dirs[0] + half + math.pi / 2, thick / 2 / math.cos(half)
        left.append((y + reach * math.cos(a), z + reach * math.sin(a)))
        right.append((y - reach * math.cos(a), z - reach * math.sin(a)))
    p.side(colour, right + left[::-1], x0, x1, 0.012)


def lounger(p):
    half, seat, joint, end = 0.36, 0.28, -0.16, -0.73
    hinge, slope = 0.35, math.radians(39)

    def rounded(points, across):  # both sides of an outline given from its lower to its upper end
        return [(across(t), y) for t, y in points] + [(-across(t), y) for t, y in reversed(points)]

    # the back rest: widest above its middle, with a round top, a hole to lift it by and its slots in an oval
    long = 0.68
    shape = [(0.27, 0.0), (0.295, 0.02), (0.325, 0.18), (0.345, 0.34), (0.342, 0.46), (0.318, 0.56)]
    shape += [(0.275, 0.63), (0.20, 0.668), (0.10, long)]
    grip = [(-0.085, 0.588), (-0.07, 0.578), (0.07, 0.578), (0.085, 0.588), (0.06, 0.618), (-0.06, 0.618)]

    def oval(x):
        lean = 1 - (x / 0.30) ** 2
        return 0.17 - 0.10 * lean, 0.40 + 0.13 * lean

    moulded(p, rounded(shape, lambda x: x), [grip, *slots(0.225, oval)], 0.05, (hinge, seat - 0.01), slope)

    # the seat and the foot end, which meet in a curve, each a plate on a deep rim
    def curve(at, bend, count=8):
        xs = [half - 0.02 - 2 * (half - 0.02) * i / count for i in range(count + 1)]
        return [(x, at + bend * (1 - (x / half) ** 2)) for x in xs]

    for far, near, bend_far, bend_near in ((hinge - 0.01, joint, 0.0, -0.035), (joint - 0.014, end, -0.035, -0.05)):
        outline = [(half, near + 0.03), (half, far - 0.02), *curve(far, bend_far)]
        outline += [(-half, far - 0.02), (-half, near + 0.03), *reversed(curve(near, bend_near))]
        ends = lambda x, near=near, far=far, a=bend_near, b=bend_far: (  # noqa: E731
            near + 0.085 + a * (1 - (x / half) ** 2),
            far - 0.075 + b * (1 - (x / half) ** 2),
        )
        moulded(p, outline, slots(0.255, ends), 0.05, (0, seat), 0)
        middle = (near + far) / 2
        inner = [(x * 0.90, middle + (y - middle) * 0.88) for x, y in outline]
        moulded(p, outline, [inner[::-1]], 0.10, (0, seat - 0.02), 0)

    for s in (-1, 1):
        x0, x1 = sorted((s * half, s * (half + 0.065)))
        # the arm rest, whose end folds down into the middle leg
        bar(p, [(0.46, 0.475), (0.10, 0.485), (0.03, 0.455), (-0.07, 0.27), (-0.09, 0.0)], 0.062, x0, x1)
        for y, z in ((0.035, 0.452), (-0.068, 0.27)):
            hub(p, s, half + 0.062, (y, z), 0.022, 0.012)
        # the side runs back and down to the wheel
        i0, i1 = sorted((s * (half - 0.055), s * (half - 0.005)))
        p.side(
            "plastic",
            [(0.60, 0.07), (0.60, 0.15), (0.42, 0.24), (0.22, 0.24), (0.22, 0.17), (0.42, 0.10)],
            i0,
            i1,
            0.01,
        )
        bar(p, [(0.44, 0.17), (0.66, 0.50)], 0.04, i0, i1)
        hub(p, s, half - 0.005, (0.55, 0.105), 0.105, 0.06, "wheel")
        hub(p, s, half + 0.055, (0.55, 0.105), 0.03, 0.012)
        legs = sorted((s * (half - 0.075), s * (half - 0.01)))
        bar(p, [(-0.66, 0.24), (-0.69, 0.0)], 0.07, *legs)
    p.box("plastic", (-half, -0.10, 0.09), (half, -0.06, 0.13), 0.008)
    p.box("plastic", (-half + 0.03, -0.70, 0.08), (half - 0.03, -0.665, 0.12), 0.008)
    p.box("plastic", (-half + 0.03, 0.53, 0.085), (half - 0.03, 0.57, 0.125), 0.008)


def hub(p, s, x, at, radius, deep, colour="plastic"):
    """A round piece on the side `s` of a lounger, from x outwards."""
    r = radius
    ob = kit.lathe(
        "hub", [(0, 0), (r, 0), (r, deep * 0.6), (r * 0.88, deep), (0, deep)], mat=p.mat(colour), segments=20
    )
    ob.rotation_euler.y = s * math.pi / 2
    ob.location = (s * x, *at)
    kit.apply_transforms(ob)
    p.add(ob, 40)


def pillowy(p, colour, lo, hi, height, steps=14, turns=20):
    """A blown-up cushion across the rectangle lo-hi, round over its short side and at its ends."""
    half, middle, long = (hi[1] - lo[1]) / 2, (hi[1] + lo[1]) / 2, hi[0] - lo[0]
    rings = []
    for i in range(steps + 1):
        t = (1 - math.cos(math.pi * i / steps)) / 2
        end = min(t, 1 - t) * long / (half * 0.9)  # 0 at an end, 1 where the end's rounding is over
        size = math.sqrt(max(1 - (1 - min(end, 1)) ** 2, 0.03))
        ring = []
        for k in range(turns):
            a = 2 * math.pi * k / turns
            y = middle + half * (0.72 + 0.28 * size) * math.copysign(abs(math.cos(a)) ** 0.8, math.cos(a))
            ring.append((lo[0] + long * t, y, height / 2 * (1 + math.sin(a) * size)))
        rings.append(ring)
    verts = [v for ring in rings for v in ring]
    faces = [tuple(range(turns)), tuple(range(len(verts) - turns, len(verts)))]
    for i in range(steps):
        for k in range(turns):
            n = (k + 1) % turns
            faces.append((i * turns + k, i * turns + n, (i + 1) * turns + n, (i + 1) * turns + k))
    ob = kit.from_pydata("cushion", verts, faces, p.mat(colour))
    kit._fix_normals(ob)
    p.add(ob, 70)


def welded(p, lo, hi, z, wide=0.022, waves=0.006):
    """The flat seam round a mattress, a little crinkled."""
    path, step = [], 0.022
    corners = [(lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1])]
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        count = round(math.dist((ax, ay), (bx, by)) / step)
        path += [(ax + (bx - ax) * i / count, ay + (by - ay) * i / count) for i in range(count)]
    cx, cy, n, verts = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, len(path), []
    for i, (x, y) in enumerate(path):
        out = wide + waves * math.sin(i * 0.9) + 0.5 * waves * math.sin(i * 0.41)
        dx = math.copysign(1, x - cx) if abs(x - cx) > hi[0] - cx - 1e-6 else 0
        dy = math.copysign(1, y - cy) if abs(y - cy) > hi[1] - cy - 1e-6 else 0
        up = z + waves * math.sin(i * 0.9 + 1)
        inner, outer = (x - dx * 0.05, y - dy * 0.05), (x + dx * out, y + dy * out)
        verts += [(*inner, z + 0.006), (*outer, up + 0.005), (*outer, up - 0.005), (*inner, z - 0.006)]
    faces = []
    for i in range(n):
        a, b = i * 4, (i + 1) % n * 4
        faces += [(a + k, a + (k + 1) % 4, b + (k + 1) % 4, b + k) for k in range(4)]
    ob = kit.from_pydata("seam", verts, faces, p.mat("tube"))
    kit._fix_normals(ob)
    p.add(ob, 60)


def air_mat(p):
    """Four tubes side by side, blown up as one skin with creases between them, and a pillow across the end."""
    half, near, far, tubes, each, steps = 0.40, -0.72, 0.66, 4, 8, 18
    seam, rise = 0.06, 0.13
    verts, faces = [], []
    for side in (1, -1):
        for i in range(steps + 1):
            y = near + (far - near) * (1 - math.cos(math.pi * i / steps)) / 2
            end = min((y - near) / 0.13, (far - y) / 0.16, 1)
            size = math.sqrt(max(0.0, 1 - (1 - end) ** 2))
            for k in range(tubes * each + 1):
                u = k / each
                round_ = abs(math.sin(math.pi * u)) ** 0.7
                edge = k in (0, tubes * each)
                crease = 0.0 if edge else 0.08
                up = (crease + (1 - crease) * round_) * size
                verts.append((-half + 2 * half * u / tubes, y, seam + side * up * (rise if side > 0 else seam)))
    row, under = tubes * each + 1, (tubes * each + 1) * (steps + 1)
    for i in range(steps):
        for k in range(row - 1):
            a = i * row + k
            faces += [
                (a, a + 1, a + row + 1, a + row),
                (under + a, under + a + row, under + a + row + 1, under + a + 1),
            ]
    ob = kit.from_pydata("tubes", verts, faces, p.mat("tube"))
    p.add(ob, 75)
    pillowy(p, "tube", (-0.43, 0.56), (0.43, 0.93), 0.28)
    welded(p, (-0.40, near), (0.40, 0.60), seam)
    welded(p, (-0.425, 0.60), (0.425, 0.925), 0.12)


KINDS = {
    "parasol": ("beach", CLOTH, 0.75, [(c, lambda p, c=c: parasol(p, c)) for c in PANELS]),
    "sun_lounger": ("beach_plastic", PLASTIC, 0.5, [("sun_lounger", lounger)]),
    "air_mat": ("beach_vinyl", VINYL, 0.42, [("air_mat", air_mat)]),
}

if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(KINDS)[0]] if "--variant" in sys.argv else list(KINDS):
        kit.reset()
        material, colours, rough, meshes = KINDS[name]
        parts = kit.Parts(kit.Palette(material, colours, rough=rough))
        models = []
        for mesh, make in meshes:
            make(parts)
            models.append(kit.join(parts.take(), mesh))
            kit.apply_transforms(models[-1])
        kit.export(models, name, out, blend)
