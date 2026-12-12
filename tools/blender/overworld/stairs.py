# The outdoor stairs of Hoenn's General tileset: light grey stone steps cut into a south-facing
# cliff (Route 104 down to the beach, Slateport, Lilycove, Mossdeep, Mt Pyre...), a kit of two
# tileable pieces for the 3D layer, built from code like the interior pieces:
#
#   blender -b --factory-startup -P tools/blender/overworld/stairs.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/stairs.glb with one mesh per metatile:
#   stairs       0x0CF, a plain stretch of steps (the middle and the right end of a flight)
#   stairs_left  0x0AF, the left end of a flight: the same steps with a stone cheek along the
#                west edge, the sprite's grey (#a4a4a4) diagonal
# World3D batches each like the props (one MultiMesh per piece), so each piece is ONE mesh
# object, joined with kit.join, with one material (a kit.Palette). Conventions are in
# tools/blender/interior/README.md; tools/blender/interior/preview.py renders it (--outdoor).
#
# The sprite (16 x 16 px per tile, top row north) draws two steps of 8 px each: 4 rows of
# tread (#bdbdbd along its back edge, then #d5d5d5), 1 row of white nosing (#ffffff), 3 rows
# of riser (#83838b, dark and a little blue). 0x0AF's left edge has a grey triangle on each
# tread, 4 px wide at its back and 1 px at the nosing: the inside face of a cheek wall whose
# top runs along the nosings, seen above each tread.
#
# Geometry: the tiles sit in a cliff's face row, where the ground rises one tile. Each piece
# covers its tile, X and Y in [-0.5, 0.5], with its origin at the tile's centre at the foot of
# the cliff (Z = 0); the flight rises northwards (+Y) from Z = 0 at the south edge to Z = 1 at
# the north edge, where the upper ground starts. STEPS steps per tile (4: rise and run a
# quarter tile; the sprite's two would be a third of the player's height each): the first
# riser stands on the south edge, the top tread ends at the north edge. Pieces join side by
# side (the ends are flat and unbevelled, so a flight reads as one) and stack (a flight 2-3
# rows tall: the next row's first riser rises from this one's top tread, and the cheek's
# slope runs on). The treads are TREAD_LIFT proud of their tile's heights so the top one
# doesn't fight the upper ground. Each piece is a closed solid down to Z = BOTTOM, so the
# terrain under it (a level quad at Z = 0, a rock wall on the north edge) is hidden and
# nothing shows through from any side; it stays inside its tile.
#
# The cheek follows the pitch line through the nosings (CHEEK_RISE above it), so it carries
# on from row to row; at the top of a flight it ends a little above the upper ground, like
# the end of a stair's side wall.
#
# Colours follow the sprite, scaled by GAME_EXPOSURE on export. The risers face the sun
# (World3D's comes from the south-south-east), which the GBA's dark risers don't, so their
# colour is lighter than the sprite's to come out about as dark next to the treads.
import os
import sys

import bmesh
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "interior"))
import kit  # noqa: E402

STEPS = 4                # steps per tile (one row of cliff)
TREAD_LIFT = 0.01        # treads proud of the tile's heights (the top one of the upper ground)
BOTTOM = -0.05           # the solid's floor, under the ground
NOSE = 0.022             # the nosing's rounding (bevel width)
NOSE_SEGMENTS = 3
NOSE_TREAD = 0.038       # how far the white nosing reaches onto the tread ...
NOSE_RISER = 0.03        # ... and down the riser (both past the rounding)
TREAD_BACK = 0.035       # the darker band along the back of each tread (the sprite's #bdbdbd)
CHEEK_TOP = 0.045        # stairs_left's cheek along the west edge: its top's width,
CHEEK_RISE = 0.03        # its top above the pitch line through the nosings,
CHEEK_LEAN = 0.8         # how far its inside face leans back per unit down (the sprite's triangles),
CHEEK_DEPTH = 1.0 / STEPS + CHEEK_RISE + 0.04   # how far down that face goes: below the steps everywhere
CHEEK_ROUND = 0.015      # the rounding of its top's long edges

COLOURS = {
    "tread": "#d5d5d5",
    "tread_back": "#bdbdbd",
    "nosing": "#ffffff",
    "riser": "#9a9aa4",      # the sprite's #83838b, lightened: the riser faces the sun
    "end": "#b4b4b8",        # the flat ends of the steps, seen at the end of a flight
    "under": "#83838b",      # the back and the floor (never seen)
    "cheek": "#a0a0a0",      # the sprite's #a4a4a4; its face leans to the sun
}


def step_profile():
    """The steps' side outline in (y, z), counter-clockwise seen from +X (from the south foot
    up the treads, down the back, along the floor), with each segment's colour and the
    indices of the nosing corners to round."""
    run = rise = 1.0 / STEPS
    pts, cells, noses = [(-0.5, BOTTOM)], [], []

    def to(p, cell):
        cells.append(cell)               # the segment from the last point to p
        pts.append(p)

    for k in range(STEPS):
        y, z = -0.5 + k * run, (k + 1) * rise + TREAD_LIFT
        if k > 0:
            to((y, z - rise), "tread_back")                  # the inner corner
        to((y, z - NOSE_RISER), "riser")
        to((y, z), "nosing")
        noses.append(len(pts) - 1)
        to((y + NOSE_TREAD, z), "nosing")
        to((y + run - TREAD_BACK, z), "tread")
    to((0.5, 1.0 + TREAD_LIFT), "tread_back")
    to((0.5, BOTTOM), "under")
    cells.append("under")                # the floor, back to the start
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
    return _solid(name, bm, faces, pal)


def _solid(name, bm, faces, pal):
    """An object from a closed bmesh, each face's UVs on its palette cell."""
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


def steps(name, pal, x0=-0.5, x1=0.5):
    """The steps, their nosings rounded."""
    pts, cells, noses = step_profile()
    ob = prism(name, pts, cells + ["end"], x0, x1, pal)
    corners = {(round(pts[i][0], 6), round(pts[i][1], 6)) for i in noses}
    at_nose = lambda v: (round(v.y, 6), round(v.z, 6)) in corners   # noqa: E731
    return round_edges(ob, lambda v0, v1: v0.x != v1.x and at_nose(v0) and at_nose(v1), NOSE, NOSE_SEGMENTS)


def cheek(name, pal):
    """stairs_left's cheek: a stone curb along the west edge whose top runs CHEEK_RISE above the
    pitch line through the nosings, so it carries on from row to row. Its inside face leans
    back (CHEEK_LEAN across per unit down), so from above it shows over each tread as the
    sprite's grey triangle: wide at the tread's back, where the cheek stands a step above it,
    narrow at the nosing. The face goes down CHEEK_DEPTH below the top, under the steps."""
    top = 0.5 + 1.0 / STEPS + TREAD_LIFT + CHEEK_RISE       # z of its top at y = 0
    xe = -0.5 + CHEEK_TOP + CHEEK_LEAN * CHEEK_DEPTH
    bm = bmesh.new()

    def section(y):
        zt = top + y
        return [bm.verts.new(p) for p in ((-0.5, y, BOTTOM), (-0.5, y, zt), (-0.5 + CHEEK_TOP, y, zt),
                                          (xe, y, zt - CHEEK_DEPTH), (xe, y, BOTTOM))]

    f, b = section(-0.5), section(0.5)
    faces = [(bm.faces.new(f), "cheek"), (bm.faces.new(list(reversed(b))), "cheek")]
    for i in range(5):
        j = (i + 1) % 5
        faces.append((bm.faces.new((f[i], b[i], b[j], f[j])), "cheek"))
    ob = _solid(name, bm, faces, pal)
    # round the two long edges of its top
    ztop = lambda v: abs(v.z - (top + v.y)) < 1e-6                   # noqa: E731
    return round_edges(ob, lambda v0, v1: abs(v0.y - v1.y) > 0.9 and ztop(v0) and ztop(v1), CHEEK_ROUND, 3)


def finish(ob, name):
    """Apply the modifiers and shade: smooth over the roundings, sharp at every corner."""
    ob = kit.join([ob], name)
    kit.smooth(ob, angle=35)
    return ob


def build(pal):
    plain = finish(steps("stairs_steps", pal), "stairs")
    left = steps("stairs_left_steps", pal, x0=-0.5 + CHEEK_TOP / 2)
    c = cheek("stairs_left_cheek", pal)
    md = left.modifiers.new("cheek", "BOOLEAN")
    md.operation, md.solver, md.object = "UNION", "EXACT", c
    left = finish(left, "stairs_left")
    bpy.data.objects.remove(c)
    return [plain, left]


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    pal = kit.Palette("stairs_stone", COLOURS, rough=0.85)
    pieces = build(pal)
    kit.export(pieces, "stairs", out=out)
    if blend:
        pieces[1].location.x = 1.5                          # side by side for a look in Blender
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(blend))


main()
