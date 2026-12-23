"""The Battle Tent of Verdanturf, Slateport and Fallarbor: a round hall under an orange canopy.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/battle_tent.py \
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/battle_tent.glb. What the sprite shows (5x5 tiles; Mauville
0x3b2-0x3d6 and the same drawing in the Slateport and Fallarbor tilesets):

  the hall    a squat dome with broad shoulders in three puffed bands, pale, blue and white,
              on a grey eight-sided plinth, and a wide blue top with a flat white cap
  the canopy  padded orange cloth that lies round the blue top like a horseshoe, open to the
              front: one piece behind the top, with two humps, and one over each shoulder,
              which forks into two legs with the white dome showing in the fork. The legs
              fall steeply to the ground at the footprint's edge. Two short straps come out
              from under the blue top and end on the porch
  its shading light orange on top, coral on the side of a leg towards the porch and down its
              foot, dark red where the cloth turns in to the blue top and on the rear legs
  the porch   a grey slab with a white edge on two red pillars, striped white, whose inner
              sides slant in to the doors, and the tents' crest in front of the slab

Units are tiles and the front faces -Y. The origin is the middle of the 5x5 footprint at ground
level, with the door in the third column of the bottom row.
"""

import math
import os
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "navy": "#474f6e",
    "slate": "#6b6b80",
    "steel": "#94949e",
    "white": "#f8f9fb",
    "pale": "#bccbe8",
    "blue": "#5caaf0",
    "sky": "#7cc2fa",
    "coral": "#e2705f",
    "red": "#cc4152",
    "amber": "#f0946c",
}
# the cloth's shades from dark to light, and where along the ramp each one starts and ends
SHADES = (("#cc4152", 0.0, 0.16), ("#e2705f", 0.24, 0.46), ("#f0946c", 0.52, 0.62), ("#ffbd80", 0.70, 1.0))
CENTRE = -0.08  # the hall stands a little south of the footprint's middle, close to the porch
RADIUS = 1.95
WHITE = (1.42, 2.74)  # where the dome's white band starts, and where it would close
FRONT, DOOR_Y, WALL_TOP, ROOF_TOP = -2.42, -2.08, 1.86, 2.16
DOORWAY = (0.5, 1.7)  # half its width, and its height
CREST = 0.92  # the crest's size
INSIDE = 1.0  # how far the dark behind the doors goes in

parts = []
palette = None
cloth = None


def box(colour, lo, hi, bevel=0.012, segments=1):
    parts.append(kit.box_minmax("box", lo, hi, palette[colour], bevel, segments))
    return parts[-1]


def smoothstep(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


# -- the hall ------------------------------------------------------------------------------
def radius_at(z):
    """The white band's radius at height z: full at the shoulder, closing fast near the top."""
    t = min(1.0, max(0.0, (z - WHITE[0]) / (WHITE[1] - WHITE[0])))
    return RADIUS * (1 - t**2.8) ** 0.46


def puff(r, z0, z1, bulge, n=5):
    """A band's profile, swelling by `bulge` between its two seams."""
    return [(r - bulge + bulge * math.sin(math.pi * i / n) ** 0.6, lerp(z0, z1, i / n)) for i in range(n + 1)]


def hall(inside):
    solids = []

    def lathe(colour, profile, segments=48, angle=40):
        ob = kit.lathe("hall", profile, loc=(0, CENTRE, 0), mat=palette[colour], segments=segments)
        kit.smooth(ob, angle)
        solids.append(ob)
        return ob

    plinth = lathe("slate", [(0, 0), (2.42, 0), (2.42, 0.1), (0, 0.1)], 8, 1)
    top = lathe("steel", [(0, 0.05), (2.38, 0.05), (2.38, 0.17), (0, 0.17)], 8, 1)
    for ob in (plinth, top):  # a flat side to the front, not a corner
        ob.rotation_euler.z = math.pi / 8
    # a dark core shows in the seams between the bands
    core = [(1.88, 0.1), (1.88, 1.42), *((radius_at(z) - 0.08, z) for z in (1.6, 1.9, 2.2, 2.45))]
    lathe("navy", [(0, 0.1), *core, (0, 2.45)])
    lathe("pale", [(0, 0.12), *puff(1.99, 0.12, 0.68, 0.07), (0, 0.68)])
    lathe("blue", [(0, 0.73), *puff(2.01, 0.73, 1.4, 0.08), (0, 1.4)])
    zs = [WHITE[0] + 0.03 + i * 1.13 / 12 for i in range(13)]
    lathe("white", [(0, zs[0]), (RADIUS - 0.09, zs[0]), *((radius_at(z), z) for z in zs[1:]), (0, zs[-1])])
    # The doorway goes through all of them. Their own cut faces would lie on top of each other,
    # so they are dropped for one lining: the sides, the back and the ceiling, facing in.
    w, y0, y1, height = 0.47, DOOR_Y, DOOR_Y + INSIDE, DOORWAY[1]
    for ob in solids:
        kit.apply_transforms(ob)
        half = 0.9 if ob in (plinth, top) else w  # the plinth also stops short of the pillars
        kit.cut(ob, (-half, FRONT, -0.2), (half, y1, height), inside)
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        slot = ob.data.materials.find(inside.name)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index == slot], context="FACES")
        bm.to_mesh(ob.data)
        bm.free()
    parts.extend(solids)
    corners = [(x, y, z) for x in (-w, w) for y in (y0, y1) for z in (0, height)]
    parts.append(kit.from_pydata("lining", corners, [(0, 2, 3, 1), (2, 6, 7, 3), (6, 4, 5, 7), (1, 3, 7, 5)], inside))
    # the wide blue top: a rolled edge, a pale ring round it, and the flat white cap
    ring = [(0, 2.4), (1.2, 2.4), (1.27, 2.47), (1.24, 2.56), (1.1, 2.6), (0, 2.6)]
    disc = [(0, 2.45), (1.1, 2.45), (1.17, 2.54), (1.17, 2.62), (1.1, 2.72), (0.9, 2.81), (0.7, 2.86)]
    middle = [(0, 2.78), (0.86, 2.78), (0.8, 2.85), (0.62, 2.885), (0, 2.89)]
    rim = [(0, 2.8), (0.55, 2.8), (0.55, 2.92), (0.52, 2.94), (0, 2.94)]
    cap = [(0, 2.85), (0.49, 2.85), (0.49, 2.95), (0.4, 2.985), (0.2, 3.005), (0, 3.01)]
    for colour, profile in (("pale", ring), ("blue", disc), ("sky", middle), ("steel", rim), ("white", cap)):
        # squeezed front to back, as the sprite draws it, so the dome shows before and behind it
        ob = kit.lathe("top", profile, loc=(0, CENTRE + 0.12, 0), mat=palette[colour], segments=48)
        ob.scale.y = 0.78
        kit.smooth(ob, 50)
        parts.append(ob)


# -- the canopy ----------------------------------------------------------------------------
def cloth_colours(tone):
    """The cloth's colour for an array of shades, 0 to 1."""
    rgb = [[int(c[i : i + 2], 16) / 255 for i in (1, 3, 5)] for c, _, _ in SHADES]
    xs = [x for _, a, b in SHADES for x in (a, b)]
    return np.stack([np.interp(tone, xs, [c[k] for c in rgb for _ in (0, 1)]) for k in range(3)], -1)


def cloth_material(pieces):
    """One picture for the cloth: a column for each kind of piece, across the piece from left to
    right and from the blue top at its lower end to the ground at its upper end. Painted, the
    lines between two shades stay clean whatever the mesh under them."""
    n, rows = 128, 512
    px = np.ones((rows, n * len(pieces), 4), np.float32)
    across = np.clip(((np.arange(n) + 0.5) / n - 0.5) * 2 / COLUMN, -1, 1)
    for k, (path, tone) in enumerate(pieces):
        along = np.linspace(0, 1, rows)
        z = np.interp(along, np.linspace(0, 1, len(path)), [p[2] for p in path])
        px[:, k * n : (k + 1) * n, :3] = cloth_colours(tone(across[None, :], z[:, None], along[:, None]))
    img = bpy.data.images.new("battle_tent_cloth", n * len(pieces), rows)
    img.pixels = px.ravel()
    img.filepath_raw = os.path.join(kit._TMP, "battle_tent_cloth.png")
    img.file_format = "PNG"
    img.save()
    path = img.filepath_raw
    bpy.data.images.remove(img)
    return kit.material("battle_tent_cloth", tex=path, rough=0.7)


def resample(stations, n):
    """n points evenly along the stations (Catmull-Rom), each a tuple of the same numbers."""
    pts = np.array(stations, float)
    ext = np.vstack([2 * pts[0] - pts[1], pts, 2 * pts[-1] - pts[-2]])
    fine = []
    for i in range(len(pts) - 1):
        p0, p1, p2, p3 = ext[i : i + 4]
        for t in np.linspace(0, 1, 12, endpoint=False):
            square, cube = 2 * p0 - 5 * p1 + 4 * p2 - p3, 3 * p1 - p0 - 3 * p2 + p3
            fine.append(0.5 * (2 * p1 + (p2 - p0) * t + square * t**2 + cube * t**3))
    fine.append(pts[-1])
    fine = np.array(fine)
    length = np.concatenate([[0], np.cumsum(np.hypot(np.diff(fine[:, 1]), np.diff(fine[:, 2])))])
    at = np.linspace(0, length[-1], n)
    return [tuple(np.interp(v, length, fine[:, k]) for k in range(pts.shape[1])) for v in at]


def strip(path, column, columns, side):
    """A padded piece of cloth. `path` runs from the blue top outwards and down, each point
    (degrees round from the front, radius, height, half width, thickness); `side` -1 mirrors it.
    Its colours are column `column` of the cloth's picture."""
    n = len(path)
    us = [math.sin(math.pi / 2 * t) for t in np.linspace(-1, 1, 13)]
    section = [(u, (1 - abs(u) ** 2.6) ** 0.5) for u in us] + [(u, -0.35) for u in (0.96, 0.5, 0, -0.5, -0.96)]
    k = len(section)
    verts, faces, uvs = [], [], []
    for i, (deg, r, z, half, thick) in enumerate(path):
        (_, r0, z0, _, _), (_, r1, z1, _, _) = path[max(0, i - 1)], path[min(n - 1, i + 1)]
        length = math.hypot(r1 - r0, z1 - z0)
        nr, nz = (z0 - z1) / length, (r1 - r0) / length  # away from the hall
        for u, up in section:
            a = math.radians(deg) + u * half / max(r, 1.0)
            out = (up - 1) * thick
            rr, zz = r + nr * out, max(0.0, z + nz * out)
            # the two humps behind the blue top, with a dip between them
            zz += (
                0.26
                * math.exp(-(((math.degrees(a) - 149) / 17) ** 2))
                * smoothstep(1.3, 1.7, r)
                * smoothstep(1.6, 2.9, zz)
            )
            verts.append((side * rr * math.sin(a), CENTRE - rr * math.cos(a), zz))
            uvs.append(((column + 0.5 + u * COLUMN / 2) / columns, 0.004 + 0.992 * i / (n - 1)))
    for i in range(n - 1):
        for j in range(k):
            m = (j + 1) % k
            faces.append((i * k + j, i * k + m, (i + 1) * k + m, (i + 1) * k + j))
    faces += [tuple(range(k)), tuple(range((n - 1) * k, n * k))]
    ob = kit.from_pydata("cloth", verts, faces, cloth)
    layer = ob.data.uv_layers.new(name="UVMap").data
    for loop in ob.data.loops:
        layer[loop.index].uv = uvs[loop.vertex_index]
    kit._fix_normals(ob)
    kit.smooth(ob, 55)
    parts.append(ob)


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def least(*shades):
    out = shades[0]
    for v in shades[1:]:
        out = np.minimum(out, v)
    return out


def leg(turn, half, reach=1.0):
    """The path of a big piece: `turn` and `half` (its width) are given where it leaves the blue
    top, on the shoulder where the pieces still touch, below the fork, and at the ground."""
    at = (0, 5, 8, 11)
    thick = (0.1, 0.14, 0.2, 0.27)  # thin at first, where the cloth bends sharply
    out = []
    for i, (r, z) in enumerate(OUTSIDE):
        foot = 1 - smoothstep(0.0, 2.4, z)
        deep = thick[i] if i < len(thick) else 0.34
        out.append((np.interp(i, at, turn), r * lerp(1, reach, foot), z, np.interp(i, at, half), deep))
    return resample(out, 26)


# radius and height of the cloth's outside: up from its inner wall round the blue top, over the
# shoulder and down to the ground
OUTSIDE = [(1.22, 2.3), (1.18, 2.8), (1.27, 2.98), (1.47, 3.07), (1.74, 3.01), (1.98, 2.82)]
OUTSIDE += [(2.15, 2.5), (2.25, 2.05), (2.31, 1.5), (2.36, 0.95), (2.41, 0.45), (2.45, 0.0)]
COLUMN = 0.94  # how much of a column of the cloth's picture a piece takes


def canopy():
    global cloth

    def inner(along):  # dark where the cloth turns in to the blue top
        return 0.05 + 0.95 * step(0.13, 0.155, along)

    def front_leg(across, z, along):
        # the line between orange and coral leaves the shoulder's front edge and runs down
        edge = lerp(-1.25, -0.28, 1 - step(1.5, 3.05, z))
        light = 0.36 + 0.64 * step(edge - 0.1, edge + 0.1, across)
        fork = np.where(across > lerp(0.84, 1.1, step(2.4, 2.9, z)), 0.36, 1.0)
        return least(light, fork, 0.36 + 0.64 * step(1.0, 1.75, z - 0.2 * across), inner(along))

    def rear_leg(across, z, along):
        fork = np.where(np.abs(across) > lerp(0.6, 1.1, step(2.55, 2.95, z)), 0.08, 1.0)
        return least(0.08 + 0.92 * step(2.0, 2.75, z), fork, inner(along))

    def back(across, z, along):
        return least(0.08 + 0.92 * step(0.9, 1.9, z), inner(along))

    def strap(across, z, along):
        return np.where(across > 0.72, 0.36, np.where(across < -0.6, 0.57, 1.0)) + 0 * z

    # the short straps come from under the blue top and lie on the porch, out to its front
    run = [(1.0, 2.6), (1.24, 2.62), (1.5, 2.56), (1.8, 2.46), (2.1, 2.36), (2.35, 2.28), (2.47, 2.2)]
    straps = [(lerp(22, 17.5, i / 6), r, z + 0.06, lerp(0.27, 0.31, i / 6), 0.17) for i, (r, z) in enumerate(run)]
    pieces = [
        (leg((73, 65, 59, 60), (0.56, 0.62, 0.45, 0.42), 1.07), front_leg),
        (leg((97, 100, 107, 110), (0.56, 0.62, 0.36, 0.36), 1.06), rear_leg),
        (leg((150, 151, 152, 150), (1.05, 1.32, 0.6, 0.42)), back),
        (resample(straps, 12), strap),
    ]
    cloth = cloth_material(pieces)
    for side in (-1, 1):
        for column, (path, _) in enumerate(pieces):
            strip(path, column, len(pieces), side)


# -- the porch -----------------------------------------------------------------------------
def porch():
    w, top = DOORWAY
    stripes = (  # each pillar's bands from the ground: red, amber, white, amber, white, amber, coral, red
        ("red", 0.0, 0.07),
        ("amber", 0.07, 0.22),
        ("white", 0.22, 0.5),
        ("amber", 0.5, 0.66),
        ("white", 0.66, 0.94),
        ("amber", 0.94, 1.24),
        ("coral", 1.24, 1.64),
        ("red", 1.64, WALL_TOP),
    )
    for s in (-1, 1):
        # seen from above: the front, the outer side, and an inner side that slants to the doors
        plan = [(0.77, FRONT), (1.11, FRONT), (1.11, -1.2), (0.6, -1.2), (0.6, DOOR_Y - 0.04)]
        plan = [(s * x, y) for x, y in (plan if s > 0 else reversed(plan))]
        for colour, z0, z1 in stripes:
            parts.append(kit.extrude("pillar", plan, z1 - z0, plane="XY", loc=(0, 0, z0), mat=palette[colour]))
        for x0, x1 in ((0.73, 0.8), (1.07, 1.14)):  # the red edges of its front
            a, b = sorted((s * x0, s * x1))
            box("red", (a, FRONT - 0.03, 0), (b, FRONT + 0.05, WALL_TOP), 0.01)
        a, b = sorted((s * 0.62, s * w))
        box("slate", (a, DOOR_Y - 0.03, 0), (b, -1.2, WALL_TOP), 0)
        a, b = sorted((s * w, s * 0.455))
        box("red", (a, DOOR_Y - 0.015, 0), (b, DOOR_Y + 0.06, top), 0)
    box("red", (-0.64, DOOR_Y - 0.05, top + 0.05), (0.64, -1.2, WALL_TOP), 0)
    box("navy", (-0.6, DOOR_Y - 0.035, top - 0.005), (0.6, DOOR_Y + 0.1, top + 0.055), 0)
    box("white", (-0.72, FRONT - 0.04, 0), (0.72, DOOR_Y - 0.03, 0.05), 0.015)
    box("slate", (-0.6, DOOR_Y - 0.03, 0), (0.6, DOOR_Y + INSIDE, 0.035), 0)
    # the slab over it: grey, with a white edge along its top
    box("steel", (-1.17, FRONT - 0.03, WALL_TOP), (1.17, -1.3, ROOF_TOP), 0.02)
    box("pale", (-1.12, FRONT, ROOF_TOP - 0.02), (1.12, -1.3, ROOF_TOP + 0.015), 0)
    box("navy", (-1.12, FRONT - 0.035, WALL_TOP - 0.05), (1.12, -1.3, WALL_TOP + 0.01), 0)
    box("white", (-1.19, FRONT - 0.05, ROOF_TOP - 0.05), (1.19, FRONT + 0.04, ROOF_TOP + 0.04), 0.012)
    for s in (-1, 1):
        a, b = sorted((s * 1.08, s * 1.185))
        box("white", (a, FRONT, ROOF_TOP - 0.04), (b, -1.3, ROOF_TOP + 0.036), 0.012)


def doors(glass):
    """Two glass panes that part, each sliding its own width into the pillar beside it."""
    global parts
    leaves, fixed = [], parts
    for s in (-1, 1):
        parts = []
        x0, x1 = sorted((s * 0.002, s * 0.46))
        y, z0, z1 = DOOR_Y, 0.04, DOORWAY[1] - 0.005
        parts.append(kit.box_minmax("pane", (x0, y, z0), (x1, y + 0.05, z1), glass))
        a, b = sorted((s * 0.002, s * 0.06))
        box("slate", (a, y - 0.012, z0), (b, y + 0.05, z1), 0)
        for lo, hi in ((z0, z0 + 0.07), (z1 - 0.07, z1)):
            box("slate", (x0, y - 0.008, lo), (x1, y + 0.05, hi), 0)
        a, b = sorted((s * 0.12, s * 0.46))
        box("coral", (a, y - 0.014, 0.72), (b, y + 0.05, 0.98), 0)
        a, b = sorted((s * 0.15, s * 0.28))
        box("white", (a, y - 0.024, 0.78), (b, y + 0.05, 0.92), 0)
        leaves.append(kit.door_leaf(parts, "slide_right" if s > 0 else "slide_left", (x1 if s > 0 else x0, y, 0)))
    parts = fixed
    return leaves


# -- the crest -----------------------------------------------------------------------------
def crest():
    """The tents' crest, 25 by 23 px in the sprite: its foot covers the slab's front and it
    stands well above it. Here it leans back, so the camera sees it whole."""
    first = len(parts)

    def slab(colour, outline, x, z, front, depth, bevel=0.0):
        ob = kit.extrude("crest", outline, depth, loc=(x, front + depth / 2, z), mat=palette[colour], bevel=bevel)
        if bevel:
            ob.modifiers[-1].segments = 2
        parts.append(ob)

    def ring(inner, outer, a0, a1, steps=14):
        """A band between two ellipses (their half axes), from a0 to a1 degrees."""
        angles = [math.radians(a0 + (a1 - a0) * i / steps) for i in range(steps + 1)]
        band = [(outer[0] * math.cos(a), outer[1] * math.sin(a)) for a in angles]
        return band + [(inner[0] * math.cos(a), inner[1] * math.sin(a)) for a in reversed(angles)]

    def disc(rx, rz=None, turn=360, steps=20):
        angles = [math.radians(turn * i / steps) for i in range(steps + (turn < 360))]
        return [(rx * math.cos(a), (rz or rx) * math.sin(a)) for a in angles]

    # the white plate: a round-topped middle between two round lobes
    r, z0, z1 = 0.5, 0.1, 1.46
    slab("white", [(-r, z0), (r, z0), *((x, z1 - 0.46 + z) for x, z in disc(r, 0.46, 180))], 0, 0, 0, 0.16, 0.03)
    for s in (-1, 1):
        slab("white", disc(0.41), s * 0.4, 0.4, 0.006, 0.15, 0.03)
    # two arches, one over the other, each round a dot; the lower one has the stouter feet
    for z, inner, outer, foot in ((1.06, (0.3, 0.2), (0.43, 0.33), 0.1), (0.72, (0.25, 0.23), (0.43, 0.35), 0.08)):
        slab("blue", ring(inner, outer, 0, 180), 0, z, -0.02, 0.1)
        for s in (-1, 1):
            a, b = sorted((s * inner[0], s * outer[0]))
            slab("blue", [(a, -foot), (b, -foot), (b, 0), (a, 0)], 0, z, -0.02, 0.1)
    slab("blue", disc(0.15, 0.11, 180, 10), 0, 1.13, -0.02, 0.1)
    slab("blue", disc(0.13, steps=16), 0, 0.78, -0.02, 0.1)
    # a hook round a dot on each lobe: over the outside and along the foot
    for s in (-1, 1):
        a0, a1 = (-130, 72) if s > 0 else (108, 310)
        slab("blue", ring((0.23, 0.23), (0.35, 0.35), a0, a1), s * 0.4, 0.4, -0.014, 0.1)
        slab("blue", disc(0.125, steps=16), s * 0.42, 0.4, -0.014, 0.1)
    lean = math.radians(28)
    for ob in parts[first:]:
        y, z = ob.location.y, ob.location.z
        ob.scale = (CREST, 1, CREST)
        ob.location.x *= CREST
        ob.location.y = FRONT - 0.23 + y * math.cos(lean) + CREST * z * math.sin(lean)
        ob.location.z = WALL_TOP + 0.13 - y * math.sin(lean) + CREST * z * math.cos(lean)
        ob.rotation_euler.x = -lean


def main():
    global palette
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    palette = kit.Palette("battle_tent", COLOURS, rough=0.7)
    inside = kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9)
    hall(inside)
    canopy()
    porch()
    leaves = doors(kit.material("glass", base="#6db4f0", rough=0.25))
    crest()
    model = kit.join(parts, "battle_tent")
    kit.apply_transforms(model)
    kit.export([model, *leaves], "battle_tent", out, blend)


if __name__ == "__main__":
    main()
