"""The Battle Tent of Verdanturf, Slateport and Fallarbor: a round hall under an orange canopy.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/battle_tent.py \
        [-- OUTDIR] [--blend FILE]

writes godot/assets/overworld/battle_tent.glb. The sprite (5x5 tiles; Mauville 0x3b2-0x3d6 and
the same drawing in the Slateport and Fallarbor tilesets): a dome of three bands, pale, blue and
white, with a blue disc on top; broad orange arms of cloth that rise out of the ground round it
and curl over the disc like a crown; and a porch with striped red pillars, two sliding glass
doors and the tents' crest on its roof.

Units are tiles and the front faces -Y. The origin is the middle of the 5x5 footprint at ground
level, with the door in the third column of the bottom row.
"""

import math
import sys
from pathlib import Path

import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "navy": "#474f6e",
    "slate": "#75758a",
    "steel": "#9a9aa6",
    "white": "#f6f7fa",
    "pale": "#b9c8e8",
    "blue": "#58a6ee",
    "orange": "#ffb878",
    "coral": "#e2745f",
    "red": "#cc4152",
    "amber": "#f0946c",
}
CENTRE = 0.2  # the hall stands a little north of the footprint's middle, behind the porch
RADIUS, HEIGHT = 1.98, 2.95  # of the dome
BANDS = (("pale", 0.0, 0.55), ("blue", 0.6, 1.3), ("white", 1.35, 2.55))
# the arms of cloth: degrees round from the front, and whether they stop at the porch's roof
ARMS = ((20, True), (56, False), (104, False), (154, False))
FRONT, DOOR_Y, WALL_TOP, ROOF_TOP = -2.42, -2.1, 1.92, 2.14
DOORWAY = (0.5, 1.72)  # half its width, and its height
INSIDE = 1.0  # how far the dark behind the doors goes in

parts = []
palette = None


def box(colour, lo, hi, bevel=0.012, segments=1):
    parts.append(kit.box_minmax("box", lo, hi, palette[colour], bevel, segments))
    return parts[-1]


def radius_at(z):
    """The dome's radius at height z: steep below, round above."""
    return RADIUS * math.sqrt(max(0.0, 1 - (z / HEIGHT) ** 2.5))


def hall(inside):
    """The dome's bands over a dark core that shows in the seams, a doorway cut through."""
    solids = []

    def lathe(colour, profile):
        ob = kit.lathe("hall", profile, loc=(0, CENTRE, 0), mat=palette[colour], segments=48)
        kit.smooth(ob, 40)
        solids.append(ob)

    lathe("slate", [(0, 0), (RADIUS + 0.27, 0), (RADIUS + 0.27, 0.1), (RADIUS + 0.2, 0.15), (0, 0.15)])
    zs = [i * 2.55 / 14 for i in range(15)]
    lathe("navy", [(0, 0.01), *((radius_at(z) - 0.05, z + 0.01) for z in zs), (0, 2.56)])
    for colour, z0, z1 in BANDS:
        n = 3 if z1 < 1.4 else 9
        rows = [z0 + (z1 - z0) * i / n for i in range(n + 1)]
        edge = 0.03  # rounds the band's rims
        ring = [(radius_at(z0) - edge, z0), *((radius_at(z), z) for z in (z0 + edge, *rows[1:-1], z1 - edge))]
        lathe(colour, [(0, z0), *ring, (radius_at(z1) - edge, z1), (0, z1)])
    # The doorway goes through all of them. Their own cut faces would lie on top of each other,
    # so they are dropped for one lining: the sides, the back and the ceiling, facing in.
    w, y0, y1, top = 0.47, DOOR_Y, DOOR_Y + INSIDE, DOORWAY[1]
    for ob in solids:
        kit.cut(ob, (-w, FRONT, -0.2), (w, y1, top), inside)
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        slot = ob.data.materials.find(inside.name)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index == slot], context="FACES")
        bm.to_mesh(ob.data)
        bm.free()
    parts.extend(solids)
    corners = [(x, y, z) for x in (-w, w) for y in (y0, y1) for z in (0, top)]
    parts.append(kit.from_pydata("lining", corners, [(0, 2, 3, 1), (2, 6, 7, 3), (6, 4, 5, 7), (1, 3, 7, 5)], inside))
    # the disc on top, a white cap in its middle
    disc = [(0, 2.43), (0.97, 2.43), (1.02, 2.51), (0.98, 2.61), (0.8, 2.69), (0.5, 2.75), (0, 2.76)]
    cap = [(0, 2.73), (0.47, 2.73), (0.47, 2.78), (0.4, 2.82), (0.2, 2.86), (0, 2.87)]
    rim = [(0, 2.71), (0.53, 2.71), (0.53, 2.76), (0.5, 2.77), (0, 2.77)]
    for colour, profile in (("blue", disc), ("slate", rim), ("white", cap)):
        ob = kit.lathe("disc", profile, loc=(0, CENTRE, 0), mat=palette[colour], segments=40)
        kit.smooth(ob, 40)
        parts.append(ob)


def smoothstep(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def arm(degrees, short):
    """One arm of cloth: a rounded strip swept up the dome. The long ones flare at the ground
    and curl over the disc; the short pair starts at the porch's roof and tucks in under it."""
    path = []  # (distance from the dome's axis, height)
    if short:
        for i in range(10):
            z = 1.85 + i * (2.53 - 1.85) / 9
            path.append((radius_at(z) + 0.1 - 0.08 * smoothstep(2.25, 2.53, z), z))
    else:
        for i in range(12):
            z = i * 2.28 / 11
            path.append((radius_at(z) + 0.12 + 0.16 * (1 - z / 2.28) ** 3, z))
        path += [(1.21, 2.52), (1.13, 2.72), (1.02, 2.86), (0.88, 2.93), (0.75, 2.89), (0.66, 2.77), (0.64, 2.66)]
    n = len(path)
    # the strip's cross-section: across (share of the half width) and out (share of its thickness)
    section = [(-1, -0.2), (-1, 0.35), (-0.9, 0.72), (-0.68, 0.93), (-0.3, 1), (0.2, 1)]
    section += [(0.68, 0.93), (0.9, 0.72), (1, 0.35), (1, -0.2)]
    # orange over most of its width, coral down the side towards the porch
    tones = ["red", "coral", "coral", "coral", "orange", "orange", "orange", "orange", "red", "red"]
    if degrees < 0:
        section = [(-across, up) for across, up in reversed(section)]
        tones = [*reversed(tones[:-1]), "red"]
    k = len(section)
    a = math.radians(degrees)
    out, along = (math.sin(a), -math.cos(a)), (math.cos(a), math.sin(a))
    verts, faces = [], []
    for i, (r, z) in enumerate(path):
        (r0, z0), (r1, z1) = path[max(0, i - 1)], path[min(n - 1, i + 1)]
        length = math.hypot(r1 - r0, z1 - z0)
        nr, nz = (z1 - z0) / length, -(r1 - r0) / length  # away from the dome
        t = i / (n - 1)
        if short:
            half, thick = 0.36 - 0.04 * t, 0.17
        else:
            half, thick = 0.56 - 0.12 * smoothstep(0, 0.45, t) - 0.06 * smoothstep(0.6, 1, t), 0.24
            thick *= 1 - 0.35 * smoothstep(0.85, 1, t)
        for across, up in section:
            d = r + nr * up * thick
            verts.append(
                (
                    out[0] * d + along[0] * across * half,
                    CENTRE + out[1] * d + along[1] * across * half,
                    max(0.0, z + nz * up * thick),
                )
            )
    colours = {}
    for i in range(n - 1):
        for j in range(k):
            m = (j + 1) % k
            colours[len(faces)] = tones[j]
            faces.append((i * k + j, i * k + m, (i + 1) * k + m, (i + 1) * k + j))
    for cap in (tuple(reversed(range(k))), tuple(range((n - 1) * k, n * k))):
        colours[len(faces)] = "red"
        faces.append(cap)
    ob = kit.from_pydata("arm", verts, faces, palette["orange"])
    kit._fix_normals(ob)
    uv = ob.data.uv_layers.active.data
    for p in ob.data.polygons:
        u = (palette.keys.index(colours[p.index]) + 0.5) / len(palette.keys)
        for i in p.loop_indices:
            uv[i].uv = (u, 0.5)
    kit.smooth(ob, 50)
    parts.append(ob)


def porch():
    w, top = DOORWAY
    for s in (-1, 1):
        x0, x1 = sorted((s * 0.6, s * 1.2))
        box("red", (x0, FRONT, 0), (x1, -1.2, WALL_TOP), 0.02, 2)
        # the pillar's face: coral above, amber below, two white stripes, and the same on its
        # inner and outer side
        lo, hi = x0 + 0.1, x1 - 0.1
        for colour, z0, z1 in (
            ("coral", 1.12, 1.76),
            ("amber", 0.84, 1.12),
            ("white", 0.6, 0.84),
            ("amber", 0.44, 0.6),
            ("white", 0.2, 0.44),
            ("amber", 0.07, 0.2),
        ):
            box(colour, (lo, FRONT - 0.02, z0), (hi, FRONT + 0.05, z1), 0)
            a, b = sorted((s * 1.15, s * 1.22))
            box(colour, (a, FRONT + 0.1, z0), (b, -1.55, z1), 0)
        # the frame beside the doors
        a, b = sorted((s * 0.6, s * w))
        box("navy", (a, DOOR_Y - 0.03, 0), (b, -1.2, WALL_TOP), 0)
        a, b = sorted((s * w, s * 0.46))
        box("red", (a, DOOR_Y - 0.015, 0), (b, DOOR_Y + 0.06, top), 0)
    box("red", (-0.62, FRONT + 0.06, top + 0.06), (0.62, -1.2, WALL_TOP), 0.01)
    box("navy", (-0.6, DOOR_Y - 0.03, top), (0.6, DOOR_Y + 0.1, top + 0.07), 0)
    box("white", (-0.62, FRONT - 0.03, 0), (0.62, DOOR_Y - 0.03, 0.05), 0.015)
    box("slate", (-0.6, DOOR_Y - 0.03, 0), (0.6, DOOR_Y + INSIDE, 0.035), 0)
    # the slab over it, with a white lip
    box("steel", (-1.28, FRONT - 0.06, WALL_TOP), (1.28, -1.3, ROOF_TOP), 0.03, 2)
    box("white", (-1.27, FRONT - 0.05, ROOF_TOP - 0.02), (1.27, FRONT + 0.05, ROOF_TOP + 0.05), 0.015)
    for s in (-1, 1):
        a, b = sorted((s * 1.17, s * 1.266))
        box("white", (a, FRONT, ROOF_TOP - 0.02), (b, -1.3, ROOF_TOP + 0.046), 0.015)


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
        a, b = sorted((s * 0.15, s * 0.26))
        box("white", (a, y - 0.024, 0.79), (b, y + 0.05, 0.91), 0)
        leaves.append(kit.door_leaf(parts, "slide_right" if s > 0 else "slide_left", (x1 if s > 0 else x0, y, 0)))
    parts = fixed
    return leaves


def crest():
    """The tents' crest on the porch's roof: three white lobes with blue rings, leaning back."""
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
    r, z0, z1 = 0.47, 0.12, 1.22
    slab("white", [(-r, z0), (r, z0), *((x, z1 - r + z) for x, z in disc(r, turn=180))], 0, 0, 0, 0.16, 0.03)
    for s in (-1, 1):
        slab("white", disc(0.39), s * 0.48, 0.4, 0.006, 0.15, 0.03)
    # two arches, one over the other, each round a dot
    for z, leg in ((0.8, 0.05), (0.47, 0.1)):
        slab("blue", ring((0.25, 0.19), (0.38, 0.31), 0, 180), 0, z, -0.02, 0.1)
        for s in (-1, 1):
            x0, x1 = sorted((s * 0.25, s * 0.38))
            slab("blue", [(x0, -leg), (x1, -leg), (x1, 0), (x0, 0)], 0, z, -0.02, 0.1)
    slab("blue", disc(0.14, 0.11, 180, 10), 0, 0.8, -0.02, 0.1)
    slab("blue", disc(0.1, steps=14), 0, 0.47, -0.02, 0.1)
    # a hook round a dot on each lobe, open towards the middle
    for s in (-1, 1):
        a0, a1 = (-115, 80) if s > 0 else (100, 295)
        slab("blue", ring((0.21, 0.21), (0.32, 0.32), a0, a1), s * 0.48, 0.4, -0.014, 0.1)
        slab("blue", disc(0.1, steps=14), s * 0.5, 0.4, -0.014, 0.1)
    lean = math.radians(24)
    for ob in parts[first:]:
        y, z = ob.location.y, ob.location.z
        ob.location.y = FRONT + 0.05 + y * math.cos(lean) + z * math.sin(lean)
        ob.location.z = ROOF_TOP - 0.02 - y * math.sin(lean) + z * math.cos(lean)
        ob.rotation_euler.x = -lean


def main():
    global palette
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    palette = kit.Palette("battle_tent", COLOURS, rough=0.7)
    inside = kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9)
    hall(inside)
    for degrees, short in ARMS:
        arm(degrees, short)
        arm(-degrees, short)
    porch()
    leaves = doors(kit.material("glass", base="#6db4f0", rough=0.25))
    crest()
    model = kit.join(parts, "battle_tent")
    kit.apply_transforms(model)
    kit.export([model, *leaves], "battle_tent", out, blend)


if __name__ == "__main__":
    main()
