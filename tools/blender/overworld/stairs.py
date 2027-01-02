# The outdoor stairs of Hoenn's General tileset: light grey stone steps cut into a south-facing
# cliff (Route 104 down to the beach, Slateport, Lilycove, Mossdeep, Mt Pyre...), a tileable
# piece for the 3D layer, built from code like the interior pieces:
#
#   blender -b --factory-startup -P tools/blender/overworld/stairs.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/stairs.glb with one mesh, `stairs`, which WorldView3D draws for
# both of the stairs' metatiles: 0x0AF (the left end of a flight) and 0x0CF (the rest of it).
# It batches it like the props (one MultiMesh), so the piece is ONE mesh object, joined with
# kit.join, with one material (a kit.Palette). Conventions are in
# tools/blender/interior/README.md; tools/blender/interior/preview.py renders it (--outdoor).
#
# The sprite (16 x 16 px per tile, top row north) draws two steps of 8 px each: 4 rows of
# tread (#bdbdbd along its back edge, then #d5d5d5), 1 row of white nosing (#ffffff), 3 rows
# of riser (#83838b). Keep the two pale edges legible at gameplay distance. Cut shallow
# joints where tiles meet, and let the middle of the tread wear down towards its lip.
#
# The flight rises north (+Y) from the foot of the cliff. RECESS and STEP set the riser
# positions used by native/data/object_types.json. The top rests just above the landing.
# End profiles match across columns and the last tread runs under the next row.
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "interior"))
import kit  # noqa: E402

STEPS = 2  # steps per tile (one row of cliff), as the sprite draws them
TREAD_LIFT = 0.01  # treads proud of the tile's heights (the top one of the upper ground)
BOTTOM = -0.05  # the solid's floor, under the ground
RECESS = 0.35  # how far the flight stands back from its tile's south edge, into the cliff
STEP = 1.0 / STEPS  # a step's rise and run
COLOURS = {
    "tread": "#c0bdb0",
    "back": "#a29e94",
    "lip": "#e6dec8",
    "bevel": "#d2cbbb",
    "riser": "#918883",
    "foot": "#736e70",
    "end": "#827d78",
    "joint": "#928c81",
}

# Run, height, face going to the next point, and how much the lip wears here.
PROFILE = [
    (0, 0, "foot", 0),
    (0.008, 0.13, "riser", 0),
    (0.028, 0.80, "riser", 0.4),
    (0.006, 0.87, "bevel", 0.8),
    (0.022, 0.95, "lip", 1),
    (0.088, 1, "lip", 1),
    (0.18, 1, "tread", 0.8),
    (0.79, 1, "back", 0),
]
# A chip on each riser, offset between the two courses. Zero wear at the joints.
COLUMNS = [
    (-0.5, 0, 0),
    (-0.465, 0, 0),
    (-0.35, 0.2, 0),
    (-0.26, 0.42, 0.035),
    (-0.20, 0.50, 0),
    (0.06, 1, 0),
    (0.32, 0.26, 0),
    (0.465, 0, 0),
    (0.5, 0, 0),
]


def section(i, south):
    points, cells = [], []
    for row in range(STEPS):
        x, wear, chip = COLUMNS[i] if row == 0 else COLUMNS[-1 - i]
        if row:
            x = -x
        for run, rise, colour, weight in PROFILE:
            y = south + STEP * (row + run) + weight * (0.024 * wear + chip)
            # The upper floor starts 0.15 tile behind the riser. Keep the
            # tread above it even at the deepest chip.
            sag = weight if run < 0.18 else 0
            z = STEP * (row + rise) + TREAD_LIFT - sag * (0.017 * wear + chip)
            if abs(x) == 0.5:
                y += 0.012 * weight
                z -= 0.018 * sag
            points.append((x, y, z))
            cells.append(colour)
    x = COLUMNS[i][0]
    points.extend([(x, south + 1, 1 + TREAD_LIFT), (x, south + 1, BOTTOM), (x, south, BOTTOM)])
    return points, cells + ["end", "end", "end"]


def build(pal):
    parts = kit.Parts(pal)
    verts, faces, colours = [], [], []
    for i in range(len(COLUMNS)):
        points, cells = section(i, RECESS - 0.5)
        verts.extend(points)
        n = len(points)
        if i == 0:
            continue
        for k, colour in enumerate(cells):
            a, b = (i - 1) * n + k, (i - 1) * n + (k + 1) % n
            faces.append((a, a + n, b + n, b))
            joint = i in (1, len(COLUMNS) - 1) and colour in ("tread", "bevel", "lip")
            colours.append("joint" if joint else colour)
    faces.extend([tuple(reversed(range(n))), tuple(range(len(verts) - n, len(verts)))])
    ob = parts.add(kit.from_pydata("stairs", verts, faces, parts.mat("end")), 38)
    for colour in COLOURS:
        parts.repaint(ob, colour, {i for i, c in enumerate(colours) if c == colour})
    return kit.join(parts.take(), "stairs")


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    pal = kit.Palette("stairs_stone", COLOURS, rough=0.85)
    kit.export([build(pal)], "stairs", out=out, blend=blend)


main()
