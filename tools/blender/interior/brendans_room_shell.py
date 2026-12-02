# The shell of Brendan's room (LittlerootTown_BrendansHouse_2F): the plank floor and the
# walls, built from code so it can be tweaked and rebuilt:
#
#   blender -b --factory-startup -P tools/blender/interior/brendans_room_shell.py
#
# writes godot/assets/interior/brendans_room_shell.glb (then run `make godot` to import it).
# Options after `--`: an output directory, and `--blend FILE` to also save the scene.
# tools/blender/interior/preview.py renders it for review. Tested with Blender 4.5 LTS.
#
# Units are map tiles (see tools/blender/interior/README.md). The origin is the north-west
# corner of the 9x8-tile map at floor level, so tile (c, r) is centred on
# (c + 0.5, -(r + 0.5)). On the GBA, rows 0-1 are the back wall seen face-on; here:
#   floor      X [0, 9], Y [-8, -2], top at Z = 0: boards running east-west, two per tile
#              row as on the GBA, with staggered joints, dark gaps and a row of nail heads
#   back wall  inner face at Y = -2, 0.2 thick, 2.5 high, with a 1.4 x 2.0 hole centred on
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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

W = 9.0            # room width (map columns 0..8)
Y_BACK = -2.0      # inner face of the back wall
Y_FRONT = -8.0     # south edge of the floor (bottom of map row 7)
H = 2.5            # wall height
T = 0.2            # wall thickness
HOLE = (6.8, 8.2, 2.0)   # stairs opening: x from, x to, height
CAP = 0.06         # thickness of the dark caps on the cut edges
SLAB = 0.16        # depth of the floor slab under the boards
VOID_NORTH = 3.0   # how far north (room Y) the black panel behind the back wall reaches


# -- colours: sampled from the GBA screen ----------------------------------------------------
FLOOR = (206, 198, 82)       # #cec65a board top (a touch less blue: lit wood reads paler)
GAP = (130, 100, 40)         # #947329 the brown strip between board rows, darkened (shadow)
NAIL = (82, 82, 107)         # #52526b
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
        for i, g in enumerate([(1.0, 1.0, 1.0), (1.07, 1.06, 1.05), (0.92, 0.93, 0.88)])]
gap = kit.material("floor_gap", GAP, rough=0.9)
nail = kit.material("nail", NAIL, rough=0.35, metal=0.6)
plaster = kit.material("wall", tex="room_wall_plaster.jpg", tint=matched_tint("room_wall_plaster.jpg", WALL),
                       rough=0.85, bump=1.5)
wainscot = kit.material("wainscot", WAINSCOT, rough=0.45)
kick = kit.material("kick", KICK, rough=0.5)
trim = kit.material("trim", TRIM, rough=0.35)
section = kit.material("section", SECTION, rough=0.65)
void = kit.material("void", VOID, rough=1.0)


# -- floor --------------------------------------------------------------------------------------
BOARD_W = 0.5      # two board rows per tile row, as on the GBA
ROW_GAP = 0.024     # between board rows: the GBA draws these as bold brown strips
JOINT_GAP = 0.012   # between board ends: the GBA shows none, so keep them fine
BOARD_T = 0.03
LENGTHS = [3.0, 3.5, 4.0, 4.5]
NAIL_X = (0.125, 0.75)   # nail heads per tile along each board's south edge (GBA: px 2 and 12)


def row_joints(rng, prev):
    """Board joints for one row: long boards, the first starting hidden under the west wall,
    no joint within 0.45 of one in the row before."""
    for _ in range(200):
        x = -rng.uniform(0.0, 3.5)
        joints = []
        while True:
            x += rng.choice(LENGTHS)
            if x >= W - 0.3:
                break
            if x > 0.3:
                joints.append(x)
        if all(abs(j - p) >= 0.45 for j in joints for p in prev):
            return joints
    return joints


def nail_head(name, x, y):
    return kit.lathe(name, [(0, -0.003), (0.021, -0.003), (0.02, 0.0015), (0.014, 0.004), (0, 0.005)],
                     loc=(x, y, 0), mat=nail, segments=10)


def floor():
    rng = random.Random(2)
    parts = []
    prev = []
    rows = int(round((Y_BACK - Y_FRONT) / BOARD_W))
    for i in range(rows):
        y_top = Y_BACK - i * BOARD_W
        y_bot = y_top - BOARD_W
        joints = row_joints(rng, prev)
        prev = joints
        edges = [-0.1] + joints + [W + 0.1]
        for k in range(len(edges) - 1):
            x0 = edges[k] + (JOINT_GAP / 2 if k > 0 else 0)
            x1 = edges[k + 1] - (JOINT_GAP / 2 if k < len(edges) - 2 else 0)
            b = kit.box_minmax(f"board_{i}_{k}", (x0, y_bot + ROW_GAP / 2, -BOARD_T), (x1, y_top - ROW_GAP / 2, 0),
                               rng.choice(wood), bevel=0.008, segments=2)
            kit.uv_box(b, scale=2.0, offset=(rng.random(), rng.random()))
            parts.append(b)
        for c in range(int(W)):
            for dx in NAIL_X:
                x = c + dx
                if all(abs(x - j) > 0.07 for j in joints):
                    parts.append(nail_head(f"nail_{i}_{c}_{dx}", x, y_bot + 0.05))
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
