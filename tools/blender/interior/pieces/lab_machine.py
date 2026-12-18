# The big round machine in Professor Birch's lab (LittlerootTown_ProfessorBirchsLab
# columns 10-11, rows 6-7), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/lab_machine.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/lab_machine.glb. Tested with Blender 4.5 LTS.
#
# The sprite (34 x 32 px): an octagonal grey (#8c8c94, #6b6b73 in the shade) base outlined in
# slate, a white rim round its top, a big red glass dome (#ad4239, #d65242 lit, a white
# glint) in the middle, and at the front a sloped grey console with a row of white keys
# under a lighter plate, grey shapes over the dome's foot. Here: a research machine on an eight-sided steel plinth with a
# white top deck, a glossy red dome over a dark well, and a slanted control desk at the
# front with a keyboard and a panel. Plain colours, no textures.
#
# Units are tiles. Origin: middle of the footprint at floor level, the console towards -Y.
# 1.85 across, 0.97 high.
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

R = 0.92  # the base's outer radius (across the flats it is R * cos(22.5))
BASE_H = 0.56
DOME_R = 0.52

PAL = kit.Palette(
    "lab_machine",
    {
        "steel": "#9a9aa2",
        "dark": "#5a5a66",
        "slate": "#424252",
        "white": "#f6f6f4",
        "light": "#c4c4c8",
        "key": "#f4f4f4",
    },
    rough=0.32,
    metal=0.25,
)
steel_m, dark_m, slate_m, white_m, light_m, key_m = (
    PAL[k] for k in ("steel", "dark", "slate", "white", "light", "key")
)
dome_m = kit.material("machine_dome", "#c2463c", rough=0.08)
lamp_m = kit.material("machine_lamp", "#e05a48", rough=0.3, emission="#ff6a50", emission_strength=1.5)

parts = []
OCT = math.pi / 8  # rotate the octagon so it has flat faces front and back


def octo(name, r0, z0, z1, mat, r1=None, bevel=0.0):
    ob = kit.cylinder(name, r0, z1 - z0, (0, 0, (z0 + z1) / 2), mat, segments=8, radius2=r1)
    ob.rotation_euler.z = OCT
    kit.apply_transforms(ob)
    if bevel:
        kit.add_bevel(ob, bevel, 2, angle=30)
    return ob


# the plinth: a dark recessed skirt, the steel body, a lighter band, the white deck
parts.append(octo("skirt", R * 0.94, 0.0, 0.07, slate_m))
parts.append(octo("body", R, 0.07, BASE_H - 0.1, steel_m, bevel=0.01))
parts.append(octo("band", R * 1.005, BASE_H - 0.22, BASE_H - 0.17, dark_m))
parts.append(octo("deck", R * 0.98, BASE_H - 0.1, BASE_H, white_m, r1=R * 0.92, bevel=0.012))
# the deck's top inside the white rim: grey, as the sprite shows it
parts.append(octo("deck_top", R * 0.84, BASE_H - 0.02, BASE_H + 0.004, light_m))
# a round well in the deck with the dome in it
parts.append(kit.cylinder("well", DOME_R + 0.08, 0.03, (0, 0.05, BASE_H + 0.005), dark_m, segments=40))
parts.append(
    kit.lathe(
        "collar",
        [
            (DOME_R + 0.08, BASE_H),
            (DOME_R + 0.1, BASE_H + 0.02),
            (DOME_R + 0.07, BASE_H + 0.06),
            (DOME_R + 0.01, BASE_H + 0.06),
            (DOME_R + 0.01, BASE_H),
        ],
        (0, 0.05, 0),
        light_m,
        segments=40,
    )
)
dome = kit.sphere("dome", DOME_R, (0, 0.05, BASE_H + 0.04), dome_m, segments=40, rings=20, scale=(1, 1, 0.72))
# keep only the top half
import bmesh  # noqa: E402

bm = bmesh.new()
bm.from_mesh(dome.data)
bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -1e-4], context="VERTS")
bm.to_mesh(dome.data)
bm.free()
kit.smooth(dome, 80)
parts.append(dome)
# a grey housing in front of the dome with two rounded lobes either side (the sprite's
# grey shapes over the dome's foot)
parts.append(
    kit.box_minmax(
        "housing", (-0.2, -DOME_R - 0.06, BASE_H), (0.2, -DOME_R + 0.2, BASE_H + 0.16), light_m, bevel=0.03, segments=3
    )
)
for sx in (-1, 1):
    lobe = kit.sphere(
        f"lobe{sx}", 0.16, (sx * 0.38, -DOME_R + 0.1, BASE_H), steel_m, segments=20, rings=10, scale=(1.2, 0.8, 0.55)
    )
    kit.smooth(lobe, 80)
    parts.append(lobe)

# the control desk at the front: a slanted block standing out of the plinth
F = -R * math.cos(OCT)  # the front flat
cw = 0.78  # its width
desk = kit.from_pydata(
    "console",
    [
        (-cw / 2, F - 0.18, 0.07),
        (cw / 2, F - 0.18, 0.07),
        (cw / 2, F + 0.1, 0.07),
        (-cw / 2, F + 0.1, 0.07),
        (-cw / 2, F - 0.18, 0.3),
        (cw / 2, F - 0.18, 0.3),
        (cw / 2, F + 0.1, BASE_H - 0.06),
        (-cw / 2, F + 0.1, BASE_H - 0.06),
    ],
    [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
    steel_m,
)
kit._fix_normals(desk)
kit.add_bevel(desk, 0.01, 2)
parts.append(desk)
# its sloped face: a lighter panel at the back, two rows of white keys at the front
import mathutils  # noqa: E402

a = mathutils.Vector((0, F - 0.18, 0.3))
b = mathutils.Vector((0, F + 0.1, BASE_H - 0.06))
up = (b - a).normalized()
n = mathutils.Vector((0, -up.z, up.y))  # the slope's outward normal
ang = math.atan2(up.z, up.y)


def on_slope(name, x0, x1, t0, t1, mat, h=0.006):
    """A thin plate lying on the slope between fractions t0..t1 of the way up it."""
    L = (b - a).length
    ob = kit.box(name, (x1 - x0, (t1 - t0) * L, h), (0, 0, 0), mat, bevel=0.002, segments=1)
    ob.rotation_euler.x = ang
    c = a + up * ((t0 + t1) / 2 * L) + n * (h / 2)
    ob.location = ((x0 + x1) / 2, c.y, c.z)
    kit.apply_transforms(ob)
    return ob


parts.append(on_slope("panel", -0.3, 0.3, 0.55, 0.95, light_m))
for row, (t0, t1) in enumerate(((0.12, 0.24), (0.3, 0.42))):
    for k in range(7):
        x = -0.3 + k * 0.1 + (0.03 if row else 0.0)
        if x + 0.07 > 0.33:
            continue
        parts.append(on_slope(f"key{row}{k}", x, x + 0.07, t0, t1, key_m, h=0.014))
# a lamp on each side of the console
for sx in (-1, 1):
    parts.append(
        kit.sphere(f"lamp{sx}", 0.022, (sx * (cw / 2 + 0.08), F - 0.02, BASE_H - 0.16), lamp_m, segments=12, rings=6)
    )
# vents round the sides of the plinth
for i in range(8):
    ang8 = i * math.pi / 4 - math.pi / 2  # the face's outward direction
    if i == 0:  # not behind the console
        continue
    r = R * math.cos(OCT) + 0.003
    for k in range(3):
        v = kit.box(f"vent{i}{k}", (0.3, 0.01, 0.018), (0, 0, 0), slate_m)
        v.rotation_euler.z = ang8 + math.pi / 2
        v.location = (r * math.cos(ang8), r * math.sin(ang8), 0.15 + k * 0.04)
        kit.apply_transforms(v)
        parts.append(v)

machine = kit.join(parts, "lab_machine")
kit.export([machine], "lab_machine", OUT, BLEND)
