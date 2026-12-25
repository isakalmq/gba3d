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
# of riser (#83838b, dark and a little blue). The grey triangles on 0x0AF's left edge, one
# per tread, are the cliff's shadow on the steps, not part of them: they are left to the
# lighting.
#
# Geometry: the tiles sit in a cliff's face row, where the ground rises one tile. The piece is
# a tile wide and deep, with its origin at the tile's centre at the foot of the cliff (Z = 0);
# the flight rises northwards (+Y) from Z = 0 to Z = 1, the upper ground. It is set back into
# the cliff by RECESS: the walls beside it stand forward of it, a strip of the lower ground
# shows in front of the first riser, and the top tread is let into the upper ground. That
# also puts the tile's centre, where people stop, well onto the first tread. The game's
# data knows where the risers stand ("risers" in native/data/object_types.json), so that people
# step up at them. STEPS steps per tile, two as the sprite draws them (rise and run half a
# tile). From WorldView3D's camera (60 degrees down) a step's tread and riser
# then take about the sprite's 5 : 3 of its height on screen, and the white nosing and the
# darker band at the back of the tread are sized as fractions of the step to take about one
# of its 8 rows each, so they keep their look if STEPS changes. Pieces join side by
# side (the ends are flat and unbevelled, so a flight reads as one) and stack (a flight 2-3
# rows tall: the next row's first riser rises from this one's top tread). At the ends of a
# flight, and on a tile alone, the steps' flat ends show: the stairs' profile in plain stone,
# a little darker than the treads. The treads are TREAD_LIFT proud of their tile's heights so
# the top one doesn't fight the upper ground. The piece is a closed solid down to Z = BOTTOM,
# so the terrain under it (a level quad at Z = 0, a rock wall on the north edge) is hidden
# and nothing shows through from any side.
#
# Colours follow the sprite, scaled by GAME_EXPOSURE on export. The risers face the sun
# (WorldView3D's comes from the south-south-east), which the GBA's dark risers don't, so their
# colour is lighter than the sprite's to come out about as dark next to the treads.
import os
import sys

import bmesh

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "interior"))
import kit  # noqa: E402

STEPS = 2  # steps per tile (one row of cliff), as the sprite draws them
TREAD_LIFT = 0.01  # treads proud of the tile's heights (the top one of the upper ground)
BOTTOM = -0.05  # the solid's floor, under the ground
RECESS = 0.35  # how far the flight stands back from its tile's south edge, into the cliff
STEP = 1.0 / STEPS  # a step's rise and run
# Seen from the game camera a step is STEP * (sin 60 + cos 60) high on screen; the sprite gives
# the white nosing and the tread's darker back row one of its 8 rows each.
NOSE = 0.07 * STEP  # the nosing's rounding (bevel width)
NOSE_SEGMENTS = 3
NOSE_TREAD = 0.14 * STEP  # how far the white nosing reaches onto the tread ...
NOSE_RISER = 0.09 * STEP  # ... and down the riser (both past the rounding)
TREAD_BACK = 0.18 * STEP  # the darker band along the back of each tread (the sprite's #bdbdbd)

COLOURS = {
    "tread": "#d5d5d5",
    "tread_back": "#bdbdbd",
    "nosing": "#ffffff",
    "riser": "#9a9aa4",  # the sprite's #83838b, lightened: the riser faces the sun
    "end": "#b4b4b8",  # the flat ends of the steps, seen at the ends of a flight
    "under": "#83838b",  # the back and the floor (never seen)
}


def step_profile():
    """The steps' side outline in (y, z), counter-clockwise seen from +X (from the south foot
    up the treads, down the back, along the floor), with each segment's colour and the
    indices of the nosing corners to round."""
    run = rise = STEP
    south, north = RECESS - 0.5, RECESS + 0.5
    pts, cells, noses = [(south, BOTTOM)], [], []

    def to(p, cell):
        cells.append(cell)  # the segment from the last point to p
        pts.append(p)

    for k in range(STEPS):
        y, z = south + k * run, (k + 1) * rise + TREAD_LIFT
        if k > 0:
            to((y, z - rise), "tread_back")  # the inner corner
        to((y, z - NOSE_RISER), "riser")
        to((y, z), "nosing")
        noses.append(len(pts) - 1)
        to((y + NOSE_TREAD, z), "nosing")
        to((y + run - TREAD_BACK, z), "tread")
    to((north, 1.0 + TREAD_LIFT), "tread_back")
    to((north, BOTTOM), "under")
    cells.append("under")  # the floor, back to the start
    return pts, cells, noses


def prism(name, pts, cells, x0, x1, pal):
    """A closed solid: the (y, z) outline `pts` (counter-clockwise from +X) extruded from x0
    to x1. Segment i (pts[i] -> pts[i + 1], the last one closing the outline) gets palette
    cell cells[i]; the two flat ends get cells[len(pts)]."""
    bm = bmesh.new()
    a = [bm.verts.new((x0, y, z)) for y, z in pts]
    b = [bm.verts.new((x1, y, z)) for y, z in pts]
    n = len(pts)
    faces = [(bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i])), cells[i]) for i in range(n)]
    faces += [(bm.faces.new(list(reversed(a))), cells[n]), (bm.faces.new(b), cells[n])]
    uv = bm.loops.layers.uv.new("UVMap")
    for f, cell in faces:
        u = (pal.keys.index(cell) + 0.5) / len(pal.keys)
        for loop in f.loops:
            loop[uv].uv = (u, 0.5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = kit.from_bmesh(name, bm)
    ob.data.materials.append(pal.material)
    return ob


def round_edges(ob, pick, width, segments):
    """Round the edges pick(v0, v1) chooses (a bevel, applied when the piece is joined); the
    rest stay sharp, so the flat ends stay flat where pieces meet."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    weight = bm.edges.layers.float.new("bevel_weight_edge")
    for e in bm.edges:
        if pick(*(v.co for v in e.verts)):
            e[weight] = 1.0
    bm.to_mesh(me)
    bm.free()
    md = ob.modifiers.new("Bevel", "BEVEL")
    md.limit_method = "WEIGHT"
    md.width = width
    md.segments = segments
    md.use_clamp_overlap = True
    return ob


def steps(name, pal):
    """The steps across the whole tile, their nosings rounded; the flat ends stay sharp."""
    pts, cells, noses = step_profile()
    ob = prism(name, pts, cells + ["end"], -0.5, 0.5, pal)
    corners = {(round(pts[i][0], 6), round(pts[i][1], 6)) for i in noses}
    at_nose = lambda v: (round(v.y, 6), round(v.z, 6)) in corners  # noqa: E731
    return round_edges(ob, lambda v0, v1: v0.x != v1.x and at_nose(v0) and at_nose(v1), NOSE, NOSE_SEGMENTS)


def finish(ob, name):
    """Apply the modifiers and shade: smooth over the roundings, sharp at every corner."""
    ob = kit.join([ob], name)
    kit.smooth(ob, angle=35)
    return ob


def build(pal):
    return finish(steps("stairs_steps", pal), "stairs")


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    pal = kit.Palette("stairs_stone", COLOURS, rough=0.85)
    kit.export([build(pal)], "stairs", out=out, blend=blend)


main()
