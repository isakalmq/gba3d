# The shell of a sunlit room: honey plank floor, cream walls with oak skirting and crown, and
# wall tops that fade into the dark round the room. Built from code, one variant per map:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/sunlit_shell.py -- --variant NAME
#
#   sunlit_brendans_house_1f_shell   LittlerootTown_BrendansHouse_1F, 11 x 9
#
# writes godot/assets/interior/<variant>.glb. It stands where house_shell.py's room does (the
# same origin, size and wall lines), so the room file's placements fit both. Two objects, as
# the light map has a place for each: `floor`, laid out from above, and `walls`.
#
#   floor      planks half a tile deep, as the GBA's, but cut to random lengths, with a thin
#              chamfered seam round each; two rows run on under the exit mat and fade out
#   walls      single faces: nobody sees them from behind, and the light bakes the same
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

NAME, V = kit.variant(
    {
        "sunlit_brendans_house_1f_shell": dict(
            size=(11, 9), back=[(0, 7, -2.0), (7, 11, -2.5)], stairs=[8.5], exit=(8, 10)
        ),
    }
)
OUT, BLEND = kit.cli()
kit.reset()

W, FRONT = float(V["size"][0]), -float(V["size"][1])
BACK = V["back"]
NORTH = max(y for _, _, y in BACK)
H = 2.5  # wall height
HOLE_W, HOLE_H = 1.2, 1.85  # the stairs' opening (stairs_oak.py)
CROWN, SKIRT = 2.24, 0.22  # the crown's foot and the skirting's top
CAP_IN, CAP_W, FADE_W = 0.05, 0.16, 0.24  # the wall's top: into the room, out of it, fading out

wall_m = kit.material("wall", sunlit.WALL, rough=0.9)
trim_m = sunlit.wood("trim", sunlit.TRIM)
cap_m = sunlit.wood("wall_cap", sunlit.CAP)
fade_m = sunlit.fade("wall_fade", sunlit.CAP)
end_m = sunlit.fade("wall_end", "#8d7f76", (0.0, 0.7))
edge_m = sunlit.fade("floor_edge", "#8a5a30", (0.0, 0.9))
seam_m = kit.material("floor_seam", sunlit.FLOOR_SEAM, rough=0.8)
plank_ms = [
    sunlit.wood(f"plank{i}", sunlit.FLOOR, rough=0.4, strength=1.3, tone=t) for i, t in enumerate((1.0, 0.93, 1.05))
]
gone_m = sunlit.fade("plank_fade", sunlit.FLOOR, (0.05, 1.0))

# -- floor --------------------------------------------------------------------------------------
ROW = 0.5
SEAM, DROP = 0.013, 0.01  # the chamfer round a plank


def plank(x0, x1, y0, y1, mat, rng, fades=False):
    """A plank's top and the chamfers down to the seam round it."""
    s = SEAM
    outer = [(x0, y0, -DROP), (x1, y0, -DROP), (x1, y1, -DROP), (x0, y1, -DROP)]
    inner = [(x0 + s, y0 + s, 0), (x1 - s, y0 + s, 0), (x1 - s, y1 - s, 0), (x0 + s, y1 - s, 0)]
    faces = [(4, 5, 6, 7)] + [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)]
    ob = kit.from_pydata("plank", outer + inner, faces, mat)
    if fades:
        kit.uv_fit(ob, "+Z", rect=(x0, y1, x0 + 2, y0))  # V runs south, into the dark
        for d in ob.data.uv_layers.active.data:
            d.uv.y = sunlit.fade_v(d.uv.y)
    else:
        kit.uv_grain(ob, 2.0, (rng.random(), rng.random()))
        kit.set_material(ob, seam_m, {1, 2, 3, 4})
    return ob


def row(y1, x0, x1, last, rng, fades=False):
    """A row of planks from x0 to x1 below y1, none ending near where one of the last row's did."""
    ends = [x0]
    while x1 - ends[-1] > 5.2:
        options = [ends[-1] + 2.2 + 0.2 * k for k in range(14)]
        free = [x for x in options if x1 - x > 1.2 and all(abs(x - e) > 0.7 for e in last)]
        ends.append(rng.choice(free or options[:4]))
    ends.append(x1)
    tone = None
    out = []
    for a, b in zip(ends, ends[1:]):
        tone = rng.choice([m for m in plank_ms if m is not tone])
        out.append(plank(a, b, y1 - ROW, y1, gone_m if fades else tone, rng, fades))
    return out, ends[1:-1]


rng = random.Random(4)
planks, last = [], []
for i in range(round((NORTH - FRONT) / ROW)):
    made, last = row(NORTH - i * ROW, 0, W, last, rng)
    planks += made
planks += row(FRONT, *V["exit"], [], rng)[0] + row(FRONT - ROW, *V["exit"], [], rng, fades=True)[0]
floor = kit.join(planks, "floor")

# -- walls --------------------------------------------------------------------------------------
# The walls' foot from the south-west corner round to the south-east one, the room to its right.
line = [(0.0, FRONT)]
for x0, x1, y in BACK:
    line += [(float(x0), y), (float(x1), y)]
line.append((W, FRONT))
parts = []


def right_of(p, q):
    """The way into the room from the wall that runs from p to q (along an axis)."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    n = abs(dx) + abs(dy)
    return dy / n, -dx / n


def sweep(name, profile, path, mat, fit=False, rep=2.0):
    """A moulding along `path`, mitred at its corners: `profile` is [(d, z)], d into the room,
    drawn from the wall's foot upwards and then outwards over its top. U runs along the wall and
    V along the profile (into the dark over it with `fit`)."""
    normals = [right_of(p, q) for p, q in zip(path, path[1:])]
    verts, faces, uvs = [], [], []
    along = 0.0
    lengths = [0.0]
    for (d0, z0), (d1, z1) in zip(profile, profile[1:]):
        lengths.append(lengths[-1] + ((d1 - d0) ** 2 + (z1 - z0) ** 2) ** 0.5)
    v_of = [sunlit.fade_v(v / lengths[-1]) if fit else v / rep for v in lengths]
    n = len(profile)
    corners = []
    for i, p in enumerate(path):
        near = [normals[j] for j in (i - 1, i) if 0 <= j < len(normals)]
        nx, ny = (sum(c) for c in zip(*set(near)))
        corners.append([(p[0] + nx * d, p[1] + ny * d, z) for d, z in profile])
    for i, (p, q) in enumerate(zip(path, path[1:])):
        length = abs(q[0] - p[0]) + abs(q[1] - p[1])
        at = len(verts)  # each stretch of wall on its own, so the light map can lay it straight
        verts += corners[i] + corners[i + 1]
        for k in range(n - 1):
            faces.append((at + k, at + n + k, at + n + k + 1, at + k + 1))
            a, b = along / rep, (along + length) / rep
            uvs += [(a, v_of[k]), (b, v_of[k]), (b, v_of[k + 1]), (a, v_of[k + 1])]
        along += length
    ob = kit.from_pydata(name, verts, faces, mat)
    for d, c in zip(kit.uv_layer(ob.data).data, uvs):
        d.uv = c
    kit.smooth(ob, 50)
    parts.append(ob)


def quad(name, a, b, z0, z1, mat, sideways=False):
    """An upright face from a to b (its right hand side showing), fading out downwards or, with
    `sideways`, towards b."""
    ob = kit.from_pydata(name, [(*a, z0), (*b, z0), (*b, z1), (*a, z1)], [(0, 1, 2, 3)], mat)
    uvs = [(0, 0), (0, 1), (0, 1), (0, 0)] if sideways else [(0, 1), (1, 1), (1, 0), (0, 0)]
    for d, (u, v) in zip(kit.uv_layer(ob.data).data, uvs):
        d.uv = u, sunlit.fade_v(v)
    parts.append(ob)


# the stretches between the openings: the skirting stops at each
stretches, now = [], [line[0]]
for p, q in zip(line, line[1:]):
    holes = [x for x in V["stairs"] if p[1] == q[1] and p[0] < x < q[0]]
    for x in holes:
        a, b = (x - HOLE_W / 2, p[1]), (x + HOLE_W / 2, p[1])
        stretches.append(now + [a])
        now = [b]
        quad("lintel", a, b, HOLE_H, H, wall_m)
    now.append(q)
stretches.append(now)
for i, path in enumerate(stretches):
    sweep(f"plaster{i}", [(0, 0), (0, H)], path, wall_m)
    sweep(f"skirting{i}", [(0.05, 0), (0.05, SKIRT - 0.03), (0.04, SKIRT - 0.008), (0, SKIRT)], path, trim_m)
sweep("crown", [(0, CROWN), (0.035, CROWN), (0.05, CROWN + 0.02), (CAP_IN, H)], line, trim_m)
r = 0.018
sweep(
    "cap", [(CAP_IN, H - 0.004), (CAP_IN + 0.006, H + 0.012), (CAP_IN - r, H + 0.03), (-CAP_W, H + 0.03)], line, cap_m
)
sweep("cap_fade", [(-CAP_W, H + 0.03), (-CAP_W - FADE_W, H + 0.03)], line, fade_m, fit=True)
# the side walls' cut ends and the floor's front edge
OUTER = CAP_W + FADE_W
quad("end_west", (0, FRONT), (-OUTER, FRONT), -0.2, H, end_m, sideways=True)
quad("end_east", (W, FRONT), (W + OUTER, FRONT), -0.2, H, end_m, sideways=True)
for ob in parts[-2:]:
    if ob.data.polygons[0].normal.y > 0:
        ob.data.flip_normals()
quad("edge", (0, FRONT), (W, FRONT), -0.24, 0, edge_m)
walls = kit.join(parts, "walls")

sunlit.export([floor, walls], NAME, OUT, BLEND, flat=("floor",))
