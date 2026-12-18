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
dots = kit.material("Stamped gold", "#e7ae54")


def box(name, size, pos, mat, radius=0.012, segments=2):
    parts.append(kit.box(name, size, pos, mat, bevel=radius, segments=segments))


def badge(x, y, z, r):
    # Layered enamel medallion. The same mark appears beside the clerestory.
    for i, (radius, mat) in enumerate([(1, navy), (0.75, white), (0.54, steel)]):
        parts.append(kit.cylinder("Medallion", radius*r, 0.018, (x, y-i*0.012, z),
                                  mat, segments=24, axis="Y"))
    box("Wings", (2.38*r, 0.018, 0.27*r), (x, y-0.012, z), navy, 0.006, 1)


def letters(x, y, z, h):
    # Chunky cut letters keep their counters open at gameplay distance.
    glyphs = [
        [(1, .7), (.72, .7), (.72, .76), (.28, .76), (.28, .24), (.72, .24),
         (.72, .38), (.52, .38), (.52, .56), (1, .56), (1, .14), (.86, 0),
         (.14, 0), (0, .14), (0, .86), (.14, 1), (.86, 1), (1, .86)],
        [(0, 1), (.32, 1), (.5, .61), (.68, 1), (1, 1), (.65, .35),
         (.65, 0), (.35, 0), (.35, .35)],
        [(0, 0), (0, 1), (.28, 1), (.5, .58), (.72, 1), (1, 1), (1, 0),
         (.73, 0), (.73, .52), (.56, .22), (.44, .22), (.27, .52), (.27, 0)],
    ]
    for i, glyph in enumerate(glyphs):
        outline = [((u-.5+(i-1)*1.18)*h*.9, (v-.5)*h) for u, v in reversed(glyph)]
        parts.append(kit.extrude("GYM"[i], outline, .014, loc=(x, y, z), mat=red))


def sign():
    # The post stands on the event tile. Tilt the face towards the elevated camera.
    box("Foot", (.35, .33, .10), (0, 0, .05), navy, .035)
    box("Post", (.16, .16, .69), (0, 0, .37), steel, .024)
    board = len(parts)
    box("Rim", (.89, .14, 1.07), (0, 0, 0), navy, .066, 3)
    box("Liner", (.84, .09, 1.02), (0, -.047, 0), silver, .042)
    box("Face", (.77, .05, .95), (0, -.078, 0), white, .024)
    badge(0, -.11, .13, .285)
    letters(0, -.11, -.30, .218)
    tilt = Matrix.Translation((0, .1, .887)) @ Matrix.Rotation(math.radians(-24), 4, "X")
    for part in parts[board:]:
        part.matrix_basis = tilt @ part.matrix_basis


def roof():
    # One continuous stepped outline keeps the eave unbroken across the entrance.
    for z, h, inset, radius, mat in [
        (2.49, .15, .09, .04, navy), (2.61, .22, 0, .065, steel),
        (2.81, .10, .01, .033, silver), (2.88, .14, .065, .04, amber),
        (2.98, .10, .085, .046, gold),
    ]:
        w, d, front = 2.98-inset, 1.105-inset, 1.94-inset
        outline = [(-w, -d), (.5-d, -d), (.5-d, -front), (.5+d, -front),
                   (.5+d, -d), (w, -d), (w, 2.09-inset), (-w, 2.09-inset)]
        parts.append(kit.extrude("Fascia", outline, h, "XY", (0, 0, z), mat, radius, 3))

    # Low-contrast square impressions on the broad panels, all in one mesh.
    verts, faces = [], []
    for row in range(-6, 9):
        for col in range(-11, 12):
            if row < -3 and not -1 <= col <= 5:
                continue
            x, y = col*.24, row*.24-.1
            base = len(verts)
            verts.extend((x+u*.049, y+v*.049, 3.084) for u, v in [(-1,-1), (1,-1), (1,1), (-1,1)])
            faces.append(tuple(range(base, base+4)))
    parts.append(kit.from_pydata("Stamps", verts, faces, dots))


def window(x):
    box("Reveal", (.95, .10, .56), (x, -.934, 1.91), silver, .039)
    box("Gasket", (.84, .06, .46), (x, -.974, 1.91), navy, .025)
    box("Pane", (.73, .035, .35), (x, -.997, 1.91), glass, .015)
    for dx, w in [(-.3, .15), (-.09, .05)]:
        shape = [(dx, -.17), (dx+w, -.17), (dx+w+.22, .17), (dx+.22, .17)]
        parts.append(kit.extrude("Sky", shape, .009, loc=(x, -1.016, 1.91), mat=glint))


def entrance():
    # Splayed cheeks step out from the hall, with the doors half a tile east of centre.
    for z, h, y, mat in [(0, .29, -1.88, steel), (.25, 2.12, -1.85, white),
                          (2.34, .24, -1.88, silver)]:
        shape = [(-.15, y), (1.15, y), (1.51, -1.31), (1.51, -.81),
                 (-.51, -.81), (-.51, -1.31)]
        parts.append(kit.extrude("Lobby", shape, h, "XY", (0, 0, z), mat, .046, 3))
    box("Entry frame", (1.19, .13, 2.12), (.5, -1.862, 1.106), navy, .033)
    box("Threshold", (1.33, .24, .085), (.5, -1.911, .043), silver, .021)
    for s in (-1, 1):
        x = .5+s*.266
        box("Sliding door", (.50, .045, 1.96), (x, -1.923, 1.087), glass)
        box("Kick plate", (.50, .04, .21), (x, -1.935, .218), silver)
        box("Safety stripe", (.50, .018, .072), (x, -1.948, .85), glint, .005)
        box("Top reflection", (.49, .018, .17), (x, -1.948, 1.965), glint, .005)
    box("Lintel", (1.34, .18, .13), (.5, -1.857, 2.227), steel, .032)
    box("Door sensor", (.28, .04, .074), (.5, -1.951, 2.22), navy, .014)


def gym():
    box("Hall", (5.66, 2.83, 2.48), (0, .505, 1.32), wall, .095, 3)
    for z, h, mat in [(.14, .28, steel), (.43, .105, white), (.52, .085, steel)]:
        box("Foundation", (5.70, 2.88, h), (0, .505, z), mat, .024)
    for s in (-1, 1):
        for y in (-.777, 1.76):
            box("Pier", (.34, .34, 2.56), (s*2.675, y, 1.28), steel, .06, 3)
            for base, height in [(.06, .227), (.33, .227), (.6, .227), (.87, .78), (1.70, .83)]:
                box("Cladding", (.29, .38, height), (s*2.675, y, base+height/2), silver, .034)
        for y in (-.31, .49, 1.29):
            box("Side light", (.075, .69, .50), (s*2.826, y, 1.91), steel, .029)
            box("Side glass", (.037, .57, .36), (s*2.865, y, 1.91), glass)
    for x in (-2.03, -1.03, 2.02):
        window(x)
    badge(-2.20, -.924, 1.073, .24)
    box("Wall plaque", (1.33, .089, .47), (-1.229, -.923, 1.073), white, .041)
    letters(-1.39, -.973, 1.073, .282)
    for x in (-.91, -.79, -.67):
        box("Ticks", (.072, .023, .074), (x, -.973, .971), steel, .008, 1)
    entrance()
    roof()


name, build = kit.variant({"gym": gym, "gym_sign": sign})
build()
model = kit.join(parts, name)
kit.apply_transforms(model)
kit.export([model], name, out, blend)
