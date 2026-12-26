"""The Battle Frontier's red and orange buildings: the houses and lounges, the Exchange Service Corner,
the Ranking Hall and the reception gate.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/frontier_building.py \\
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes godot/assets/overworld/<name>.glb for every building in BUILDINGS, or only --variant's.

Read off the two Battle Frontier tilesets (0x358-0x39b, 16 px a tile), whose sun stands in the north
west. All of them are one kit:

  the walls  pale blue between white corners, which are drawn pale to dark across: round. Two dark lines
             run round the corners: joints in their panels.
  the roof   orange and level on top, with a red bolt near each corner. Its sides are drawn darker and end
             in a curve: they bend down. The red front is a slope of its own colour, with an orange line
             along its foot. The back is the same as the front.
  the bays   the side panes run down towards the middle one, so it stands further out: a bay window under a
             small orange roof. A lounge's middle pane is its sliding door.
  the vault  over the middle of the big ones, with the Frontier's emblem on its front.

Units are tiles and the front faces -Y. The origin is the middle of the footprint's width, 1.5 tiles
north of its south edge.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

COLOURS = {
    "wall": "#c3d0e8",
    "white": "#f4f6fa",
    "slate": "#62627b",
    "navy": "#414a6a",
    "grey": "#8b8b96",
    "orange": "#fcb680",
    "peach": "#ee9473",
    "red": "#cd4a55",
    "coral": "#e06a62",
    "pale": "#dee6ee",
}
EMBLEM = {"emblem_white": "#ffffff", "emblem_blue": "#5aa4ee", "emblem_edge": "#62627b"}
FRONT = -1.34  # the walls' face; the bays stand further out
EAVE, TOP = 2.05, 2.75  # the roof's lower edge and its level top
ROUND = 0.44  # the radius of the corners
LEAN, BEND = 0.36, 0.5  # how far the roof's front leans back, and how far its sides bend in
DOOR, DOOR_TOP = 0.43, 1.62
SET = 0.1  # how far the doors and windows stand back
INSIDE = 1.0
PAINT = 0.008
# half the width, the back wall, and what stands along the front: (kind, middle, half its width)
BUILDINGS = {
    "frontier_house": dict(half=1.47, back=0.8, front=[("door", 0, DOOR)]),
    "frontier_house_wide": dict(half=2.97, back=0.8, front=[("door", -1.5, DOOR)]),
    "frontier_lounge": dict(half=1.47, back=0.3, front=[("entrance", 0, 0.98)]),
    "exchange_corner": dict(
        half=3.45, back=0.8, vault=True, front=[("bay", -1.78, 1.2), ("door", 0, DOOR), ("bay", 1.78, 1.2)]
    ),
    "ranking_hall": dict(half=3.45, back=0.8, vault=True, front=[("portico", 0, 0.95)]),
    "reception_gate": dict(
        half=3.45, back=0.8, vault=True, front=[("bay", -2.0, 0.98), ("passage", 0, 0.5), ("bay", 2.0, 0.98)]
    ),
}


def parts(name):
    return kit.Parts(
        kit.Palette(name, COLOURS | EMBLEM, rough=0.6),
        glass=kit.material("glass", base="#62acee", rough=0.15),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )


def build(name, out, blend):
    kit.reset()
    p, b, leaves = parts(name), BUILDINGS[name], []
    half, back = b["half"], b["back"]
    body = walls(p, half, back)
    for kind, middle, wide in b["front"]:
        leaves += FRONTS[kind](p, body, middle, wide) or []
    roof(p, half, back)
    if b.get("vault"):
        vault(p, back)
    model = kit.join(p.take(), name)
    kit.apply_transforms(model)
    kit.export([model, *leaves], name, out, blend)


def ring(half, back, z, side=0.0, ends=0.0, radius=ROUND):
    """The outline of the walls at height z, moved in by `side` at the sides, `ends` at front and back."""
    wide, deep = 2 * (half - side), back - FRONT - 2 * ends
    return [(x, y + (FRONT + back) / 2, z) for x, y in kit.rounded_rect(wide, deep, radius, 6)]


def walls(p, half, back):
    body = p.loft("white", [ring(half, back, 0), ring(half, back, EAVE + 0.02)], 40)
    p.loft("slate", [ring(half, back, 0, -0.025, -0.025), ring(half, back, 0.09, -0.025, -0.025)], 40)
    inner = half - ROUND
    for z in (0.5, EAVE - 0.26):
        joint = p.loft("grey", [ring(half, back, z, -0.006, -0.006), ring(half, back, z + 0.035, -0.006, -0.006)], 40)
        kit.cut(joint, (-inner, FRONT - 1, 0), (inner, FRONT + 0.3, EAVE), p.mat("grey"))
    # the blue wall between the corners lies back a little
    p.recess([body], "wall", kit.rounded_rect(2 * inner, EAVE - 0.1, 0.01, 1), (0, FRONT, EAVE / 2 + 0.05), 0.05)
    p.box("wall", (-inner, FRONT + 0.03, 0), (inner, FRONT + 0.3, 0.34))
    p.box("navy", (-inner, FRONT + 0.02, 0.34), (inner, FRONT + 0.3, 0.375))
    return body


def roof(p, half, back):
    """A lip all round, then the front and back lean in while the sides bend."""
    rings = [ring(half, back, EAVE, -0.03, -0.04), ring(half, back, EAVE + 0.06, -0.06, -0.08)]
    rings.append(ring(half, back, EAVE + 0.1, -0.05, -0.07))
    steps = 7
    for k in range(1, steps + 1):
        t = k / steps
        side = BEND * (1 - math.cos(math.pi / 2 * t))
        up = math.sin(math.pi / 2 * t)
        rings.append(ring(half, back, EAVE + 0.1 + (TOP - EAVE - 0.1) * up, side - 0.05, LEAN * up - 0.07, ROUND))
    top = p.loft("orange", rings, 28)
    # red from the middle of one corner to the middle of the next, at the front and at the back
    n, corner = len(rings[0]), len(rings[0]) // 4
    red = {i for i in range(n) if (i - corner // 2) % (2 * corner) < corner}
    p.repaint(top, "red", {2 + n * k + i for k in range(len(rings) - 1) for i in red})
    p.repaint(top, "slate", lambda c, n: n.z < -0.9)
    # the orange line along the foot of the slope
    z = EAVE + 0.17
    out = -0.07 + LEAN * (z - EAVE - 0.1) / (TOP - EAVE - 0.1) - 0.012
    line = p.loft("red", [ring(half, back, z, 0.0, out), ring(half, back, z + 0.045, 0.02, out + 0.025)], 28)
    p.repaint(line, "orange", lambda c, n: abs(n.y) > 0.3)
    x, y0, y1 = half - BEND - 0.14, FRONT + LEAN + 0.18, back - LEAN - 0.18
    for s in (-1, 1):
        for y in (y0, y1):
            p.lathe(
                "red", [(0, TOP - 0.02), (0.085, TOP - 0.02), (0.085, TOP + 0.02), (0, TOP + 0.045)], (s * x, y, 0), 8
            )


def door(p, body, x, half):
    """The red door, hinged on the right, under its grey lintel."""
    y = FRONT + 0.05
    for solid in [body, *[o for o in p.made if o.name.startswith("box")]]:
        kit.cut(solid, (x - half, FRONT - 0.5, 0.05), (x + half, y + INSIDE, DOOR_TOP), p.mat("inside"))
    p.box("grey", (x - half - 0.04, y - 0.1, DOOR_TOP + 0.05), (x + half + 0.04, y + 0.02, DOOR_TOP + 0.26), 0.015)
    frame(p, x, half, y)
    kept, p.made = p.made, []
    y += SET
    p.box("red", (x - half + 0.01, y, 0.06), (x + half - 0.01, y + 0.06, DOOR_TOP - 0.01), 0.012)
    p.box("coral", (x - half + 0.08, y - 0.02, 0.78), (x + half - 0.08, y + 0.02, DOOR_TOP - 0.09), 0.01)
    p.box("slate", (x - 0.25, y - 0.035, 1.02), (x + 0.25, y, 1.42), 0.01)
    p.box("glass", (x - 0.2, y - 0.045, 1.07), (x + 0.2, y, 1.37))
    p.add(kit.sphere("knob", 0.055, (x - half + 0.1, y - 0.05, 0.8), p.mat("pale"), 10, 6))
    leaf = kit.door_leaf(p.take(), "swing_right", (x + half - 0.01, y + 0.03, 0))
    p.made = kept
    return [leaf]


def frame(p, x, half, y):
    for s in (-1, 1):
        a, b = sorted((x + s * half, x + s * (half + 0.06)))
        p.box("navy", (a, y - 0.04, 0), (b, y + 0.12, DOOR_TOP + 0.05))
    p.box("navy", (x - half - 0.06, y - 0.04, DOOR_TOP), (x + half + 0.06, y + 0.12, DOOR_TOP + 0.06))


def entrance(p, body, x, half):
    """The bay whose middle pane is a sliding door."""
    return bay(p, body, x, half, True)


def bay(p, body, x, half, opens=False):
    """A bay window under its own little roof: `half` its width at the wall."""
    out, wall = FRONT - 0.12, FRONT + 0.06
    mid = 0.5 if opens else half - 0.42
    low, high = (0.07 if opens else 0.42), DOOR_TOP

    def plan(z, more=0.0, front=0.0):
        """The bay's outline at height z, larger all round by `more`."""
        far = wall + 0.1
        points = [(x - half - more, far), (x - half - more, wall - more), (x - mid - more / 2, out - more - front)]
        points += [(x + mid + more / 2, out - more - front), (x + half + more, wall - more), (x + half + more, far)]
        return [(a, b, z) for a, b in points]

    if opens:
        solids = [body, *[o for o in p.made if o.name.startswith("box")]]
        for solid in solids:
            kit.cut(solid, (x - DOOR, FRONT - 0.5, 0.05), (x + DOOR, out + SET + INSIDE, high), p.mat("inside"))
        p.box("grey", (x - mid - 0.02, out - 0.06, 0), (x + mid + 0.02, FRONT + 0.1, 0.055), 0.01)
    # the foot, the panes with a post at each bend, and the roof
    foot = p.loft("coral", [plan(0.0, 0.03), plan(low + 0.0 if not opens else 0.3, 0.03)])
    if opens:
        kit.cut(foot, (x - mid, out - 0.4, -0.1), (x + mid, wall + 0.3, 1), p.mat("inside"))
    corners = [(p1[0], p1[1]) for p1 in plan(0)][1:5]
    for k, ((ax, ay), (bx, by)) in enumerate(zip(corners, corners[1:])):
        if k == 1 and opens:
            continue
        z0 = 0.3 if opens else low
        nx, ny = (by - ay), (ax - bx)
        size = math.hypot(nx, ny)
        nx, ny = nx / size * 0.04, ny / size * 0.04
        quad = [(ax, ay), (bx, by), (bx - nx, by - ny), (ax - nx, ay - ny)]
        p.loft("glass", [[(u - nx, v - ny, z) for u, v in quad] for z in (z0, high)])
    for cx, cy in corners:
        p.box("navy", (cx - 0.035, cy - 0.02, 0.02), (cx + 0.035, cy + 0.05, high + 0.02))
    if not opens:
        p.box("pale", (x - mid + 0.04, out + 0.03, low), (x + mid - 0.04, out + 0.05, low + 0.22))
    p.loft("red", [plan(high, 0.03), plan(high + 0.13, 0.05)])
    hood = [plan(high + 0.13, 0.07), plan(high + 0.17, 0.07)]
    hood.append([(a, max(b, FRONT - 0.02), EAVE + 0.02) for a, b, _ in plan(0, -0.04)])
    p.loft("peach", hood)
    if not opens:
        return []
    y = out + SET
    for s in (-1, 1):
        a, b = sorted((x + s * DOOR, x + s * mid))
        p.box("navy", (a, out - 0.01, 0), (b, y + 0.08, high))
    p.box("navy", (x - DOOR, out - 0.01, high - 0.05), (x + DOOR, y + 0.08, high))
    kept, p.made = p.made, []
    p.box("glass", (x - DOOR, y, 0.06), (x + DOOR, y + 0.05, high - 0.05))
    p.box("pale", (x - DOOR + 0.02, y - 0.006, 0.07), (x + DOOR - 0.02, y + 0.02, 0.42))
    for s in (-1, 1):
        a, b = sorted((x + s * DOOR, x + s * (DOOR - 0.04)))
        p.box("slate", (a, y - 0.012, 0.06), (b, y + 0.05, high - 0.05))
    leaf = kit.door_leaf(p.take(), "slide_right", (x, y, 0))
    p.made = kept
    return [leaf]


def portico(p, body, x, half):
    """The Ranking Hall's front: pilasters, two dark slits in each field between them, and an orange
    canopy on two white posts over the open way in."""
    y = FRONT + 0.05
    for s in (-1, 1):
        for at in (2.78, 1.86):
            a, b = sorted((s * at - 0.19, s * at + 0.19))
            p.box("pale", (a, y - 0.09, 0), (b, y + 0.02, EAVE), 0.02)
            p.box("wall", (a - 0.02, y - 0.11, 0), (b + 0.02, y + 0.02, 0.2), 0.01)
        for middle in (2.32, 1.36):
            for k in (-1, 1):
                u = s * middle + k * 0.12
                hole = kit.rounded_rect(0.13, 0.52, 0.02, 1)
                p.recess([body], "navy", hole, (u, y, 1.12), 0.1)
    for solid in [body, *[o for o in p.made if o.name.startswith("box")]]:
        kit.cut(solid, (x - 0.5, FRONT - 0.5, 0.05), (x + 0.5, y + INSIDE, 1.7), p.mat("inside"))
    front = -1.6
    for s in (-1, 1):
        at = (x + s * (half - 0.21), front + 0.02, 0)
        p.lathe("slate", [(0, 0), (0.24, 0), (0.24, 0.05), (0, 0.05)], at, 16)
        p.lathe("white", [(0, 0.05), (0.2, 0.05), (0.2, 1.75), (0, 1.75)], at, 16)
    outline = [(front - 0.24, 1.72), (FRONT + 0.2, 1.72), (FRONT + 0.2, EAVE + 0.3), (front - 0.05, EAVE + 0.05)]
    outline.append((front - 0.24, EAVE - 0.12))
    p.side("orange", outline, x - half, x + half, 0.025)
    p.box("coral", (x - half - 0.015, front - 0.255, 1.7), (x + half + 0.015, FRONT + 0.1, 1.86), 0.012)


def passage(p, body, x, half):
    """The way through the reception gate: a dark opening between white pillars, under a red awning."""
    for solid in [body, *[o for o in p.made if o.name.startswith("box")]]:
        kit.cut(solid, (x - half, FRONT - 0.5, 0.05), (x + half, FRONT + 1.3, 1.75), p.mat("inside"))
    for s in (-1, 1):
        at = (x + s * (half + 0.24), FRONT + 0.2, 0)
        p.lathe("white", [(0, 0), (0.26, 0), (0.26, EAVE), (0, EAVE)], at, 20)
        p.lathe("slate", [(0, 0), (0.285, 0), (0.285, 0.09), (0, 0.09)], at, 20)
        for z in (0.5, EAVE - 0.26):
            p.lathe("grey", [(0, z), (0.266, z), (0.266, z + 0.035), (0, z + 0.035)], at, 20)
    wide = half + 0.4
    rows = [(1.74, 0.16, 0.0), (1.9, 0.24, 0.0), (2.06, 0.2, 0.06), (2.22, 0.08, 0.16), (2.3, -0.06, 0.26)]
    rings = []
    for z, out, side in rows:
        w = 2 * (wide - side)
        rings.append(
            [(x + a, FRONT + 0.2 - (b + 0.5) * (0.2 + out), z) for a, b in kit.rounded_rect(w, 1, 0.12, 4)][::-1]
        )
    awning = p.loft("red", rings, 35)
    p.repaint(awning, "coral", lambda c, n: n.z > 0.75 or c.z < 1.88)


def vault(p, back):
    """The raised middle of the roof, a flat arch from front to back, with the emblem on its front, which
    leans back to be seen from above."""
    half, foot, spring, crown = 0.95, EAVE + 0.09, TOP - 0.02, TOP + 0.42
    arch = [(half, foot), (half, spring), (half - 0.03, spring + 0.13), (half - 0.13, spring + 0.27)]
    arch += [(half - 0.28, crown - 0.06), (half - 0.45, crown)]
    arch += [(-x, z) for x, z in reversed(arch)]

    def front(z):
        return FRONT - 0.12 + 0.52 * (z - foot) / (crown - foot)

    n = len(arch)
    verts = [(x, front(z), z) for x, z in arch] + [(x, back - LEAN + 0.02, z) for x, z in arch]
    faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    solid = kit.from_pydata("vault", verts, faces, p.mat("orange"))
    kit._fix_normals(solid)
    p.add(solid, 35)
    p.repaint(solid, "peach", lambda c, n: abs(n.x) > 0.25 or n.y < -0.5)
    # the seams along its sides
    for s in (-1, 1):
        for x, z in (arch[3], arch[4]):
            y0, y1 = front(z) + 0.02, back - LEAN + 0.03
            p.box("coral", (s * x - 0.022, y0, z - 0.02), (s * x + 0.022, y1, z + 0.018))
    slope = math.atan2(0.52, crown - foot)
    at = Vector((0, front(foot + 0.57), foot + 0.57))
    emblem(p, at, 1.13, slope)


def emblem(p, at, tall, lean=0.0, depth=0.05):
    """The Battle Frontier's emblem: three discs grown together, with a blue ring and a dot in each and an
    arch between them. `at` is its middle, `lean` how far it leans back (radians)."""
    s = tall / 2
    place = Matrix.Translation(at) @ Matrix.Rotation(-lean, 4, "X")
    top, low = (0, 0.36), (0.55, -0.47)  # the discs' middles; the lower ones on both sides

    def outline(grow):
        """The three discs' common outline, with soft necks between them, counter-clockwise."""
        points = []
        for middle, r, a0, a1 in ((low, 0.5, -112, 62), (top, 0.62, -12, 192), ((-low[0], low[1]), 0.5, 118, 292)):
            r += grow
            for k in range(13):
                t = math.radians(a0 + (a1 - a0) * k / 12)
                points.append((middle[0] + r * math.cos(t), middle[1] + r * math.sin(t)))
        return points

    def solid(colour, points, y0, y1):
        ob = kit.extrude(
            "emblem", [(x * s, z * s) for x, z in points], y1 - y0, loc=(0, (y0 + y1) / 2, 0), mat=p.mat(colour)
        )
        kit.apply_transforms(ob)
        ob.data.transform(place)
        return p.add(ob)

    solid("emblem_edge", outline(0.05), -depth * 0.7, 0.03)
    solid("emblem_white", outline(-0.03), -depth, 0.02)

    def band(middle, r, wide, a0, a1):
        steps = 12
        t = [math.radians(a0 + (a1 - a0) * k / steps) for k in range(steps + 1)]
        cx, cz = middle
        shapes = []
        for a, b in zip(t, t[1:]):
            points = [(a, r), (b, r), (b, r - wide), (a, r - wide)]
            shapes.append([(cx + q * math.cos(u), cz + q * math.sin(u)) for u, q in points])
        return shapes

    def dot(middle, r):
        return [
            [
                (middle[0] + r * math.cos(k * math.tau / 14), middle[1] + r * math.sin(k * math.tau / 14))
                for k in range(14)
            ]
        ]

    marks = band(top, 0.46, 0.13, -8, 188) + dot((0, 0.55), 0.11)
    marks += band((0, -0.08), 0.46, 0.14, 8, 172) + dot((0, 0.04), 0.14)
    for side in (-1, 1):
        a = (-128, 62) if side > 0 else (118, 308)
        marks += band((side * low[0], low[1]), 0.36, 0.12, *a) + dot((side * 0.5, -0.45), 0.12)
    y = -depth - 0.006
    flat = [[tuple(place @ Vector((x * s, y, z * s))) for x, z in shape] for shape in marks]
    p.paint("emblem_blue", [f if faces_front(f) else f[::-1] for f in flat])


def faces_front(shape):
    a, b, c = (Vector(q) for q in shape[:3])
    return (b - a).cross(c - a).y < 0


FRONTS = {"door": door, "entrance": entrance, "bay": bay, "portico": portico, "passage": passage}


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(BUILDINGS)[0]] if "--variant" in sys.argv else list(BUILDINGS):
        build(name, out, blend)
