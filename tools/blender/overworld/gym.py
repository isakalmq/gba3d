"""Town gym and freestanding sign. Build with Blender -P gym.py -- --variant gym|gym_sign.

The 6x5 pattern starts three tiles west and three north of the origin. Its rear
row can be walked behind, and only the vestibule extends into the last row.
"""

import math
import os
import sys

from mathutils import Matrix

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)
parts = []
doors = []  # the two sliding doors, meshes of their own

navy = kit.material("Ink", "#444e70")
steel = kit.material("Steel", "#788aae")
silver = kit.material("Silver", "#c5d5ed")
white = kit.material("Enamel", "#f7faff")
red = kit.material("Lettering", "#de3849")
wall = kit.material("Periwinkle", "#a0b9dc")
glass = kit.material("Sky glass", "#519fea", rough=0.28)
glint = kit.material("Reflection", "#a6defe")
gold = kit.material("Honey", "#f6c465")
amber = kit.material("Amber", "#d99640")
inside = kit.material("Inside", kit.DOOR_INSIDE, rough=0.9)
dots = kit.material("Stamped gold", "#e7ae54")


def box(name, size, pos, mat, radius=0.012, segments=2):
    parts.append(kit.box(name, size, pos, mat, bevel=radius, segments=segments))


def badge(x, y, z, r):
    # Layered enamel medallion. The same mark appears beside the clerestory.
    for i, (radius, mat) in enumerate([(1, navy), (0.75, white), (0.54, steel)]):
        parts.append(kit.cylinder("Medallion", radius * r, 0.018, (x, y - i * 0.012, z), mat, segments=24, axis="Y"))
    box("Wings", (2.38 * r, 0.018, 0.27 * r), (x, y - 0.012, z), navy, 0.006, 1)


def letters(x, y, z, h):
    # Chunky cut letters keep their counters open at gameplay distance.
    glyphs = [
        [
            (1, 0.7),
            (0.72, 0.7),
            (0.72, 0.76),
            (0.28, 0.76),
            (0.28, 0.24),
            (0.72, 0.24),
            (0.72, 0.38),
            (0.52, 0.38),
            (0.52, 0.56),
            (1, 0.56),
            (1, 0.14),
            (0.86, 0),
            (0.14, 0),
            (0, 0.14),
            (0, 0.86),
            (0.14, 1),
            (0.86, 1),
            (1, 0.86),
        ],
        [(0, 1), (0.32, 1), (0.5, 0.61), (0.68, 1), (1, 1), (0.65, 0.35), (0.65, 0), (0.35, 0), (0.35, 0.35)],
        [
            (0, 0),
            (0, 1),
            (0.28, 1),
            (0.5, 0.58),
            (0.72, 1),
            (1, 1),
            (1, 0),
            (0.73, 0),
            (0.73, 0.52),
            (0.56, 0.22),
            (0.44, 0.22),
            (0.27, 0.52),
            (0.27, 0),
        ],
    ]
    for i, glyph in enumerate(glyphs):
        outline = [((u - 0.5 + (i - 1) * 1.18) * h * 0.9, (v - 0.5) * h) for u, v in reversed(glyph)]
        parts.append(kit.extrude("GYM"[i], outline, 0.014, loc=(x, y, z), mat=red))


def sign():
    # The post stands on the event tile. Tilt the face towards the elevated camera.
    box("Foot", (0.35, 0.33, 0.10), (0, 0, 0.05), navy, 0.035)
    box("Post", (0.16, 0.16, 0.69), (0, 0, 0.37), steel, 0.024)
    board = len(parts)
    box("Rim", (0.89, 0.14, 1.07), (0, 0, 0), navy, 0.066, 3)
    box("Liner", (0.84, 0.09, 1.02), (0, -0.047, 0), silver, 0.042)
    box("Face", (0.77, 0.05, 0.95), (0, -0.078, 0), white, 0.024)
    badge(0, -0.11, 0.13, 0.285)
    letters(0, -0.11, -0.30, 0.218)
    tilt = Matrix.Translation((0, 0.1, 0.887)) @ Matrix.Rotation(math.radians(-24), 4, "X")
    for part in parts[board:]:
        part.matrix_basis = tilt @ part.matrix_basis


def roof():
    # One continuous stepped outline keeps the eave unbroken across the entrance.
    for z, h, inset, radius, mat in [
        (2.49, 0.15, 0.09, 0.04, navy),
        (2.61, 0.22, 0, 0.065, steel),
        (2.81, 0.10, 0.01, 0.033, silver),
        (2.88, 0.14, 0.065, 0.04, amber),
        (2.98, 0.10, 0.085, 0.046, gold),
    ]:
        w, d, front = 2.98 - inset, 1.105 - inset, 1.94 - inset
        outline = [
            (-w, -d),
            (0.5 - d, -d),
            (0.5 - d, -front),
            (0.5 + d, -front),
            (0.5 + d, -d),
            (w, -d),
            (w, 2.09 - inset),
            (-w, 2.09 - inset),
        ]
        parts.append(kit.extrude("Fascia", outline, h, "XY", (0, 0, z), mat, radius, 3))

    # Low-contrast square impressions on the broad panels, all in one mesh.
    verts, faces = [], []
    for row in range(-6, 9):
        for col in range(-11, 12):
            if row < -3 and not -1 <= col <= 5:
                continue
            x, y = col * 0.24, row * 0.24 - 0.1
            base = len(verts)
            verts.extend((x + u * 0.049, y + v * 0.049, 3.084) for u, v in [(-1, -1), (1, -1), (1, 1), (-1, 1)])
            faces.append(tuple(range(base, base + 4)))
    parts.append(kit.from_pydata("Stamps", verts, faces, dots))


def window(x):
    box("Reveal", (0.95, 0.10, 0.56), (x, -0.934, 1.91), silver, 0.039)
    box("Gasket", (0.84, 0.06, 0.46), (x, -0.974, 1.91), navy, 0.025)
    box("Pane", (0.73, 0.035, 0.35), (x, -0.997, 1.91), glass, 0.015)
    for dx, w in [(-0.3, 0.15), (-0.09, 0.05)]:
        shape = [(dx, -0.17), (dx + w, -0.17), (dx + w + 0.22, 0.17), (dx + 0.22, 0.17)]
        parts.append(kit.extrude("Sky", shape, 0.009, loc=(x, -1.016, 1.91), mat=glint))


def entrance():
    # Splayed cheeks step out from the hall, with the doors half a tile east of centre.
    first = len(parts)
    for z, h, y, mat in [(0, 0.29, -1.88, steel), (0.25, 2.12, -1.85, white), (2.34, 0.24, -1.88, silver)]:
        shape = [(-0.15, y), (1.15, y), (1.51, -1.31), (1.51, -0.81), (-0.51, -0.81), (-0.51, -1.31)]
        parts.append(kit.extrude("Lobby", shape, h, "XY", (0, 0, z), mat, 0.046, 3))
    box("Entry frame", (1.19, 0.13, 2.12), (0.5, -1.862, 1.106), navy, 0.033)
    box("Threshold", (1.33, 0.24, 0.085), (0.5, -1.911, 0.043), silver, 0.021)
    # A dark doorway behind the doors, for the player to walk into
    for solid in parts[first:]:
        if not solid.name.startswith("Threshold"):
            kit.cut(solid, (-0.02, -2.1, -0.2), (1.02, -0.95, 2.07), inside)
    box("Doorway floor", (1.04, 0.9, 0.03), (0.5, -1.40, 0.015), steel, 0)
    # The doors part. The lobby is too narrow to take them, so they narrow into its cheeks.
    for s, side in ((-1, "left"), (1, "right")):
        x, w = 0.5 + s * 0.2625, 0.515
        leaf = [
            kit.box("Sliding door", (w, 0.045, 2.03), (x, -1.875, 1.055), glass),
            kit.box("Kick plate", (w, 0.012, 0.21), (x, -1.903, 0.218), silver),
            kit.box("Safety stripe", (w, 0.012, 0.072), (x, -1.903, 0.85), glint),
            kit.box("Top reflection", (w, 0.012, 0.17), (x, -1.903, 1.965), glint),
        ]
        doors.append(kit.door_leaf(leaf, f"narrow_{side}", (x + s * w / 2, -1.875, 0)))
    box("Lintel", (1.34, 0.18, 0.13), (0.5, -1.857, 2.227), steel, 0.032)
    box("Door sensor", (0.28, 0.04, 0.074), (0.5, -1.951, 2.22), navy, 0.014)


def gym():
    box("Hall", (5.66, 2.83, 2.48), (0, 0.505, 1.32), wall, 0.095, 3)
    for z, h, mat in [(0.14, 0.28, steel), (0.43, 0.105, white), (0.52, 0.085, steel)]:
        box("Foundation", (5.70, 2.88, h), (0, 0.505, z), mat, 0.024)
    for s in (-1, 1):
        for y in (-0.777, 1.76):
            box("Pier", (0.34, 0.34, 2.56), (s * 2.675, y, 1.28), steel, 0.06, 3)
            for base, height in [(0.06, 0.227), (0.33, 0.227), (0.6, 0.227), (0.87, 0.78), (1.70, 0.83)]:
                box("Cladding", (0.29, 0.38, height), (s * 2.675, y, base + height / 2), silver, 0.034)
        for y in (-0.31, 0.49, 1.29):
            box("Side light", (0.075, 0.69, 0.50), (s * 2.826, y, 1.91), steel, 0.029)
            box("Side glass", (0.037, 0.57, 0.36), (s * 2.865, y, 1.91), glass)
    for x in (-2.03, -1.03, 2.02):
        window(x)
    badge(-2.20, -0.924, 1.073, 0.24)
    box("Wall plaque", (1.33, 0.089, 0.47), (-1.229, -0.923, 1.073), white, 0.041)
    letters(-1.39, -0.973, 1.073, 0.282)
    for x in (-0.91, -0.79, -0.67):
        box("Ticks", (0.072, 0.023, 0.074), (x, -0.973, 0.971), steel, 0.008, 1)
    entrance()
    roof()


name, build = kit.variant({"gym": gym, "gym_sign": sign})
build()
model = kit.join(parts, name)
kit.apply_transforms(model)
kit.export([model, *doors], name, out, blend)
