# The shell of Brendan's room (LittlerootTown_BrendansHouse_2F): the plank floor and the
# walls, built from code so it can be tweaked and rebuilt:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/brendans_room_shell.py
#
# writes godot/assets/interior/brendans_room_shell.glb (then run `make godot` to import it).
# Options after `--`: an output directory, and `--blend FILE` to also save the scene.
# tools/blender/interior/preview.py renders it for review. Tested with Blender 4.5 LTS.
#
# Units are map tiles (see tools/blender/interior/README.md). The origin is the north-west
# corner of the 9x8-tile map at floor level, so tile (c, r) is centred on
# (c + 0.5, -(r + 0.5)). On the GBA, rows 0-1 are the back wall seen face-on; here:
#   floor      X [0, 9], Y [-8, -1.5], top at Z = 0: boards running east-west, two per tile
#              row as on the GBA, each one board from wall to wall (no joints, no nails),
#              with brown-stained chamfered grooves between rows
#   back wall  inner face at Y = -1.5 (half a tile into row 1, room for the 3D player), 0.2 thick, 2.5 high, with a 1.4 x 2.0 hole centred on
#              X = 7.5 for the stairs (stairs.py builds the frame and stairwell)
#   side walls inner faces at X = 0 and X = 9, 0.2 thick outwards
# The walls carry the sprite's bands: white crown trim with a grey groove at the top, cream
# wall, a grey-green wainscot and a dark kick strip at the floor. There is no front wall
# (the camera looks from the south); the cut edges (wall tops, the front ends of the side
# walls, the floor's front edge) are capped in dark slate like a dollhouse cutaway. Behind
# the back wall a matt black panel level with the wall top covers rows 0-1 and the
# stairwell (Y up to VOID_NORTH), where the GBA shows black above the wall.
import os
import random
import sys

import bmesh
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

W = 9.0            # room width (map columns 0..8)
Y_BACK = -1.5      # inner face of the back wall: half a tile into map row 1, so the 3D
                  # player in row 3 stands clear of the furniture against it (see README)
Y_FRONT = -8.0     # south edge of the floor (bottom of map row 7)
H = 2.5            # wall height
T = 0.2            # wall thickness
HOLE = (6.8, 8.2, 2.0)   # stairs opening: x from, x to, height
CAP = 0.06         # thickness of the dark caps on the cut edges
SLAB = 0.16        # depth of the floor slab under the boards
VOID_NORTH = 3.0   # how far north (room Y) the black panel behind the back wall reaches


# -- colours: sampled from the GBA screen ----------------------------------------------------
FLOOR = (206, 198, 82)       # #cec65a board top (a touch less blue: lit wood reads paler)
EDGE = (148, 115, 41)        # #947329 the brown strip between board rows
GAP = (110, 84, 34)          # the same, darker: the bottom of the groove
WALL = (214, 214, 181)       # #d6d6b5
WAINSCOT = (181, 181, 165)   # #b5b5a5
KICK = (82, 82, 107)         # #52526b the dark line at the floor
TRIM = (250, 250, 244)       # #ffffff, a touch off-white so it still shades
SECTION = (58, 58, 78)       # dark slate for the cut edges (the GBA's black border)
VOID = (10, 10, 14)          # behind the back wall: the GBA's black void over rows 0-1


def _inv_lin(f):
    return 255 * (12.92 * f if f <= 0.0031308 else 1.055 * f ** (1 / 2.4) - 0.055)


def matched_tint(tex, target, gain=(1.0, 1.0, 1.0)):
    """The tint that makes a texture's average colour come out as `target` (sRGB), so a
    regenerated texture keeps the GBA palette. Returned as sRGB for kit.material()."""
    img = kit.load_image(tex)
    px = np.array(img.pixels[:], dtype=np.float32).reshape(-1, 4)[:, :3]
    lin = np.where(px <= 0.04045, px / 12.92, ((px + 0.055) / 1.055) ** 2.4).mean(0)
    want = kit.rgb(target)
    return tuple(_inv_lin(w / m * g) for w, m, g in zip(want, lin, gain))


WOOD_TEX = "room_floor_wood.jpg"
# three tones so neighbouring boards differ a little, as real boards do
wood = [kit.material(f"floor_board_{i}", tex=WOOD_TEX, tint=matched_tint(WOOD_TEX, FLOOR, g),
                     rough=0.55, bump=2.5)
        for i, g in enumerate([(1.0, 1.0, 1.0), (1.04, 1.035, 1.03), (0.955, 0.96, 0.94)])]
# the stained chamfers along the boards' edges: the GBA's brown strip between rows
edge = kit.material("floor_edge", tex=WOOD_TEX, tint=matched_tint(WOOD_TEX, EDGE), rough=0.6, bump=2.5)
gap = kit.material("floor_gap", GAP, rough=0.9)
plaster = kit.material("wall", tex="room_wall_plaster.jpg", tint=matched_tint("room_wall_plaster.jpg", WALL),
                       rough=0.85, bump=1.5)
wainscot = kit.material("wainscot", WAINSCOT, rough=0.45)
kick = kit.material("kick", KICK, rough=0.5)
trim = kit.material("trim", TRIM, rough=0.35)
section = kit.material("section", SECTION, rough=0.65)
void = kit.material("void", VOID, rough=1.0)


# -- floor --------------------------------------------------------------------------------------
# The GBA draws the floor as rows of boards half a tile wide, each running the full width of
# the room with no joints or nails: a yellow face and a bold two-pixel brown strip below it
# (8 px per board). Here each row is one board from wall to wall; the strip is a narrow
# groove between rows whose edges are chamfered and stained brown, wider on the south edge
# (which faces the camera), so it reads as the GBA's strip without flat colour.
BOARD_W = 0.5      # two board rows per tile row, as on the GBA
ROW_GAP = 0.02     # the open gap at the bottom of the groove
BOARD_T = 0.03
CHAMFER_S = (0.06, 0.014)    # run and drop of the chamfer on a board's south edge
CHAMFER_N = (0.03, 0.014)    # ... and on its north edge
GRAIN = 3.0        # the wood texture repeats every GRAIN units along a board, 2 across it


def board(name, y_s, y_n, mat_top, mat_edge, rng):
    """One board from wall to wall between Y = y_s and y_n, its top at Z = 0."""
    (cs, ds), (cn, dn) = CHAMFER_S, CHAMFER_N
    prof = [(y_s, -BOARD_T), (y_s, -ds), (y_s + cs, 0), (y_n - cn, 0), (y_n, -dn), (y_n, -BOARD_T)]
    n = len(prof)
    x0, x1 = -0.1, W + 0.1          # the ends hide inside the side walls
    verts = [(x0, y, z) for y, z in prof] + [(x1, y, z) for y, z in prof]
    faces = [list(range(n - 1, -1, -1)), list(range(n, 2 * n))]
    faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    ob = kit.from_pydata(name, verts, faces, mat_top)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    # everything but the flat top is the stained edge
    kit.set_material(ob, mat_edge, kit.faces_where(ob, lambda c, nn: nn.z < 0.999))
    kit.smooth(ob, angle=20)        # the shallow chamfers blend into the top
    kit.uv_box(ob, scale=2.0)
    uv = ob.data.uv_layers.active.data
    du, dv = rng.random(), rng.random()
    for d in uv:                     # grain stretched along the board, a fresh patch per row
        d.uv = (d.uv[0] * 2.0 / GRAIN + du, d.uv[1] + dv)
    return ob


def floor():
    rng = random.Random(2)
    parts = []
    rows = int(round((Y_BACK - Y_FRONT) / BOARD_W))
    tone = None
    for i in range(rows):
        y_n = Y_BACK - i * BOARD_W - ROW_GAP / 2
        y_s = Y_BACK - (i + 1) * BOARD_W + ROW_GAP / 2
        tone = rng.choice([t for t in range(len(wood)) if t != tone])   # neighbours differ
        parts.append(board(f"board_{i}", y_s, y_n, wood[tone], edge, rng))
    # the slab under the boards shows dark brown through the gaps; its front is a cut edge
    slab = kit.box_minmax("slab", (-T, Y_FRONT, -SLAB), (W + T, Y_BACK + T, -0.022), gap)
    kit.set_material(slab, section, kit.faces_where(slab, lambda c, n: n.y < -0.9))
    parts.append(slab)
    return kit.join(parts, "floor")


# -- walls --------------------------------------------------------------------------------------
def prism(name, profile, a, b, wall, mat):
    """A moulding: profile [(d, z)] (d = distance out from the wall into the room) swept
    along a wall from a to b. wall: 'back' (along X at Y_BACK), 'west' (along Y at X = 0),
    'east' (along Y at X = W)."""
    def at(s, d, z):
        if wall == "back":
            return (s, Y_BACK - d, z)
        if wall == "west":
            return (d, s, z)
        return (W - d, s, z)

    n = len(profile)
    verts = [at(a, d, z) for d, z in profile] + [at(b, d, z) for d, z in profile]
    faces = [list(range(n)), list(range(2 * n - 1, n - 1, -1))]
    faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    ob = kit.from_pydata(name, verts, faces, mat)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    kit.smooth(ob, angle=35)
    return ob


# profiles (d, z), counter-clockwise doesn't matter: normals are recalculated
KICK_P = [(0, 0), (0.03, 0), (0.03, 0.048), (0.026, 0.058), (0, 0.06)]
PANEL_P = [(0, 0.055), (0.018, 0.055), (0.018, 0.425), (0, 0.425)]
CAP_P = [(0, 0.415), (0.022, 0.415), (0.03, 0.422), (0.034, 0.435), (0.033, 0.45), (0.026, 0.462),
         (0.012, 0.47), (0, 0.47)]
CROWN_P = [(0, 2.2), (0.016, 2.2), (0.022, 2.208), (0.022, 2.262), (0.013, 2.27), (0.013, 2.29),
           (0.026, 2.296), (0.04, 2.315), (0.049, 2.345), (0.052, 2.38), (0.052, H), (0, H)]


def mouldings(wall, a, b, top_only=False):
    out = []
    if not top_only:
        out.append(prism(f"kick_{wall}_{a:.1f}", KICK_P, a, b, wall, kick))
        out.append(prism(f"panel_{wall}_{a:.1f}", PANEL_P, a, b, wall, wainscot))
        out.append(prism(f"cap_{wall}_{a:.1f}", CAP_P, a, b, wall, wainscot))
    out.append(prism(f"crown_{wall}_{a:.1f}", CROWN_P, a, b, wall, trim))
    return out


def walls():
    parts = []
    x0, x1, hh = HOLE
    # plaster: the back wall in three pieces round the stairs opening, then the sides
    for name, lo, hi in [("back_w", (-T, Y_BACK, 0), (x0, Y_BACK + T, H)),
                         ("back_e", (x1, Y_BACK, 0), (W + T, Y_BACK + T, H)),
                         ("back_lintel", (x0, Y_BACK, hh), (x1, Y_BACK + T, H)),
                         ("west", (-T, Y_FRONT, 0), (0, Y_BACK, H)),
                         ("east", (W, Y_FRONT, 0), (W + T, Y_BACK, H))]:
        p = kit.box_minmax(name, lo, hi, plaster)
        kit.uv_box(p, scale=2.0)
        parts.append(p)
    # mouldings; where two walls meet, both run to the other wall's face and their overlap
    # forms the mitre. The wainscot stops at the stairs opening (the stairs' frame covers
    # the ends); the crown runs over it.
    parts += mouldings("back", 0, x0) + mouldings("back", x1, W)
    parts += mouldings("back", x0, x1, top_only=True)
    parts += mouldings("west", Y_FRONT, Y_BACK) + mouldings("east", Y_FRONT, Y_BACK)
    # dark caps on the cut edges: wall tops, the front ends of the side walls and the
    # floor's front edge
    m = 0.06   # caps reach past the mouldings
    caps = [("cap_back", (-T - 0.04, Y_BACK - m, H), (W + T + 0.04, Y_BACK + T + 0.06, H + CAP)),
            ("cap_west", (-T - 0.04, Y_FRONT - 0.02, H), (m, Y_BACK - m, H + CAP)),
            ("cap_east", (W - m, Y_FRONT - 0.02, H), (W + T + 0.04, Y_BACK - m, H + CAP)),
            ("end_west", (-T - 0.04, Y_FRONT - 0.02, -SLAB), (m, Y_FRONT, H)),
            ("end_east", (W - m, Y_FRONT - 0.02, -SLAB), (W + T + 0.04, Y_FRONT, H)),
            ("edge_floor", (m, Y_FRONT - 0.02, -SLAB), (W - m, Y_FRONT, -BOARD_T))]
    for name, lo, hi in caps:
        parts.append(kit.box_minmax(name, lo, hi, section, bevel=0.008, segments=2))
    # the game camera sees over the back wall onto rows 0-1 (and the stairwell behind it),
    # where the GBA shows black: close that off with a matt black panel level with the
    # wall top, reaching far enough north for World3D's camera at its default distance
    parts.append(kit.box_minmax("void", (-T - 0.04, Y_BACK + T, H - 0.06), (W + T + 0.04, VOID_NORTH, H), void))
    return kit.join(parts, "walls")


objs = [floor(), walls()]
kit.export(objs, "brendans_room_shell", OUT, BLEND)
