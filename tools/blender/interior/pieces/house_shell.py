# The shells of the Littleroot interiors: the floor and the walls, built from code so they
# can be tweaked and rebuilt. One variant per map:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/house_shell.py -- --variant NAME
#
#   brendans_room_shell       LittlerootTown_BrendansHouse_2F   9 x 8, stairs down at column 7
#   mays_room_shell           LittlerootTown_MaysHouse_2F       the same, stairs at column 1
#   brendans_house_1f_shell   LittlerootTown_BrendansHouse_1F   11 x 9, the back wall steps
#                             forward a tile over columns 7-10, stairs up at column 8
#   mays_house_1f_shell       LittlerootTown_MaysHouse_1F       its mirror image (stairs at 2)
#   birchs_lab_shell          LittlerootTown_ProfessorBirchsLab 13 x 13, a tiled floor
#   pokemon_center_1f_shell   every town's PokemonCenter_1F layout, 14 x 9: orange panelled
#                             walls and the dotted floor with the Poké Ball in dots
#   house1_shell, house2_shell  the houses most towns share (LAYOUT_HOUSE1 10 x 9, HOUSE2
#                             11 x 8): the Littleroot houses' boards and walls
#   pokemon_center_2f_shell   the first floor (LAYOUT_POKEMON_CENTER_2F), 14 x 10, two door
#                             openings at the back (glass_doorway.py fills them)
#   mart_shell                every town's Mart layout, 11 x 8: white walls with teal and
#                             orange bands, green octagon tiles
#
# writes godot/assets/interior/<variant>.glb (then run `make godot` to import it). Options
# after `--`: an output directory, `--blend FILE` to also save the scene, `--variant`.
# tools/blender/interior/preview.py renders it for review. Tested with Blender 4.5 LTS.
#
# Units are map tiles (see tools/blender/interior/README.md). The origin is the north-west
# corner of the map at floor level, so tile (c, r) is centred on (c + 0.5, -(r + 0.5)). On
# the GBA the top rows are the back wall seen face-on; here:
#   floor      X [0, W], from the back wall to the map's south edge, top at Z = 0. The
#              houses: boards running east-west, two per tile row as on the GBA, each one
#              board from wall to wall (no joints, no nails), with brown-stained chamfered
#              grooves between rows. The lab: half-tile beige tiles with grey grout.
#   back wall  inner face half a tile into the last wall row (Y = -1.5 where the sprite's
#              floor starts at row 2), so the 3D player walking along the furniture stands
#              clear of it; 0.2 thick, 2.5 high. A back wall in steps has a short return
#              wall between them. Stairs get a 1.4 x 2.0 hole (stairs.py builds the frame
#              and stairwell).
#   side walls inner faces at X = 0 and X = W, 0.2 thick outwards
# The walls carry the sprite's bands: white crown trim with a grey groove at the top, cream
# wall, a grey-green wainscot and a dark kick strip at the floor. There is no front wall
# (the camera looks from the south); the cut edges (wall tops, the front ends of the side
# walls, the floor's front edge) are capped in dark slate like a dollhouse cutaway. Behind
# the back wall a matt black panel level with the wall top covers the wall rows and the
# stairwell (Y up to VOID_NORTH), where the GBA shows black above the wall.
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

# variant -> map size (columns, rows), the back wall as runs (x from, x to, Y of its face)
# from west to east, the X of each stairs opening (centred on its tile) and the floor
VARIANTS = {
    # each wall stands where the furniture against it ends on the edge of the first walkable
    # row: the bedrooms' at Y = -1.1, so the TV and the GameCube stay on row 1 (row 2 is
    # walkable); the ground floors' kitchen wall at -2.0, so the counter, fridge and dish
    # cabinet reach into row 2, which the map blocks
    "brendans_room_shell": dict(size=(9, 8), back=[(0, 9, -1.1)], stairs=[7.5], floor="boards"),
    "mays_room_shell": dict(size=(9, 8), back=[(0, 9, -1.1)], stairs=[1.5], floor="boards"),
    # the sprite's back wall comes a tile further forward over the stairs (columns 7-10)
    "brendans_house_1f_shell": dict(size=(11, 9), back=[(0, 7, -2.0), (7, 11, -2.5)], stairs=[8.5], floor="boards"),
    "mays_house_1f_shell": dict(size=(11, 9), back=[(0, 4, -2.5), (4, 11, -2.0)], stairs=[2.5], floor="boards"),
    # the lab's wall stands further back (Y = -1.1) so its 0.85-deep desks fit on row 1, where
    # the map blocks them, and leave row 2 walkable
    "birchs_lab_shell": dict(size=(13, 13), back=[(0, 13, -1.1)], stairs=[], floor="tiles"),
    # the Pokémon Center (LAYOUT_POKEMON_CENTER_1F, shared by every town): its walls are
    # orange wood panels, a tile wide, between a white crown and a darker orange skirting
    "pokemon_center_1f_shell": dict(
        size=(14, 9),
        back=[(0, 14, -1.5)],
        stairs=[],
        floor="pc_dots",
        wall=(246, 180, 115),
        wainscot=(222, 123, 49),
        kick=(189, 82, 32),
        panels=(222, 123, 49),
    ),
    # the houses most towns share (LAYOUT_HOUSE1, LAYOUT_HOUSE2): the Littleroot houses' boards
    # and walls, a plain back wall at Y = -1.1 (row 2 is walkable, as in the bedrooms)
    "house1_shell": dict(size=(10, 9), back=[(0, 10, -1.1)], stairs=[], floor="boards"),
    "house2_shell": dict(size=(11, 8), back=[(0, 11, -1.1)], stairs=[], floor="boards"),
    # the Pokémon Center's first floor (LAYOUT_POKEMON_CENTER_2F, the Cable Club): the ground
    # floor's walls and dots without the Poké Ball, openings for the two doors at the back
    "pokemon_center_2f_shell": dict(
        size=(14, 10),
        back=[(0, 14, -1.5)],
        stairs=[5.5, 9.5],
        floor="pc_dots",
        wall=(246, 180, 115),
        wainscot=(222, 123, 49),
        kick=(189, 82, 32),
        panels=(222, 123, 49),
        emblem=False,
    ),
    # the Poké Mart (LAYOUT_MART): white walls, a teal band under the crown over a navy line,
    # an orange stripe at waist height and a teal wainscot; green octagon floor tiles
    "mart_shell": dict(
        size=(11, 8),
        back=[(0, 11, -1.5)],
        stairs=[],
        floor="octagons",
        wall=(250, 250, 250),
        wainscot=(131, 180, 180),
        kick=(82, 82, 106),
        stripes=[(1.95, 2.2, (139, 213, 222)), (1.87, 1.95, (82, 82, 106)), (0.78, 0.87, (255, 164, 123))],
    ),
}
NAME, V = kit.variant(VARIANTS)

W = float(V["size"][0])  # room width
BACK = V["back"]
Y_BACK = max(y for _, _, y in BACK)  # the northernmost wall face: the floor reaches it
Y_FRONT = -float(V["size"][1])  # south edge of the floor
H = 2.5  # wall height
T = 0.2  # wall thickness
HOLE_W, HOLE_H = 1.4, 2.0  # stairs opening
CAP = 0.06  # thickness of the dark caps on the cut edges
SLAB = 0.16  # depth of the floor slab under the boards
VOID_NORTH = 3.0  # how far north (room Y) the black panel behind the back wall reaches


# -- colours: sampled from the GBA screen ----------------------------------------------------
FLOOR = (206, 198, 82)  # #cec65a board top (a touch less blue: lit wood reads paler)
EDGE = (148, 115, 41)  # #947329 the brown strip between board rows
GAP = (110, 84, 34)  # the same, darker: the bottom of the groove
WALL = V.get("wall", (214, 214, 181))  # #d6d6b5
WAINSCOT = V.get("wainscot", (181, 181, 165))  # #b5b5a5
KICK = V.get("kick", (82, 82, 107))  # #52526b the dark line at the floor
TRIM = (250, 250, 244)  # #ffffff, a touch off-white so it still shades
SECTION = (58, 58, 78)  # dark slate for the cut edges (the GBA's black border)
VOID = (10, 10, 14)  # behind the back wall: the GBA's black void over rows 0-1


matched_tint = kit.matched_tint


WOOD_TEX = "room_floor_wood.jpg"
# three tones so neighbouring boards differ a little, as real boards do
wood = (
    []
    if V["floor"] != "boards"
    else [
        kit.material(f"floor_board_{i}", tex=WOOD_TEX, tint=matched_tint(WOOD_TEX, FLOOR, g), rough=0.55, bump=2.5)
        for i, g in enumerate([(1.0, 1.0, 1.0), (1.04, 1.035, 1.03), (0.955, 0.96, 0.94)])
    ]
)
# the stained chamfers along the boards' edges: the GBA's brown strip between rows
edge = (
    None
    if V["floor"] != "boards"
    else kit.material("floor_edge", tex=WOOD_TEX, tint=matched_tint(WOOD_TEX, EDGE), rough=0.6, bump=2.5)
)
gap = kit.material("floor_gap", GAP, rough=0.9)
plaster = kit.material(
    "wall", tex="room_wall_plaster.jpg", tint=matched_tint("room_wall_plaster.jpg", WALL), rough=0.85, bump=1.5
)
wainscot = kit.material("wainscot", WAINSCOT, rough=0.45)
kick = kit.material("kick", KICK, rough=0.5)
trim = kit.material("trim", TRIM, rough=0.35)
section = kit.material("section", SECTION, rough=0.65)
void = kit.material("void", VOID, rough=1.0)
panel = kit.material("panel", V["panels"], rough=0.6) if V.get("panels") else None
stripe_mats = [kit.material(f"stripe{k}", c, rough=0.5) for k, (_, _, c) in enumerate(V.get("stripes", []))]


# -- floor --------------------------------------------------------------------------------------
# The GBA draws the floor as rows of boards half a tile wide, each running the full width of
# the room with no joints or nails: a yellow face and a bold two-pixel brown strip below it
# (8 px per board). Here each row is one board from wall to wall; the strip is a narrow
# groove between rows whose edges are chamfered and stained brown, wider on the south edge
# (which faces the camera), so it reads as the GBA's strip without flat colour.
BOARD_W = 0.5  # two board rows per tile row, as on the GBA
ROW_GAP = 0.02  # the open gap at the bottom of the groove
BOARD_T = 0.03
CHAMFER_S = (0.06, 0.014)  # run and drop of the chamfer on a board's south edge
CHAMFER_N = (0.03, 0.014)  # ... and on its north edge
GRAIN = 3.0  # the wood texture repeats every GRAIN units along a board, 2 across it


def board(name, y_s, y_n, mat_top, mat_edge, rng):
    """One board from wall to wall between Y = y_s and y_n, its top at Z = 0."""
    (cs, ds), (cn, dn) = CHAMFER_S, CHAMFER_N
    prof = [(y_s, -BOARD_T), (y_s, -ds), (y_s + cs, 0), (y_n - cn, 0), (y_n, -dn), (y_n, -BOARD_T)]
    n = len(prof)
    x0, x1 = -0.1, W + 0.1  # the ends hide inside the side walls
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
    kit.smooth(ob, angle=20)  # the shallow chamfers blend into the top
    kit.uv_box(ob, scale=2.0)
    uv = ob.data.uv_layers.active.data
    du, dv = rng.random(), rng.random()
    for d in uv:  # grain stretched along the board, a fresh patch per row
        d.uv = (d.uv[0] * 2.0 / GRAIN + du, d.uv[1] + dv)
    return ob


def board_floor():
    rng = random.Random(2)
    parts = []
    rows = int(round((Y_BACK - Y_FRONT) / BOARD_W))
    tone = None
    for i in range(rows):
        y_n = Y_BACK - i * BOARD_W - ROW_GAP / 2
        y_s = Y_BACK - (i + 1) * BOARD_W + ROW_GAP / 2
        tone = rng.choice([t for t in range(len(wood)) if t != tone])  # neighbours differ
        parts.append(board(f"board_{i}", y_s, y_n, wood[tone], edge, rng))
    # the slab under the boards shows dark brown through the gaps; its front is a cut edge
    slab = kit.box_minmax("slab", (-T, Y_FRONT, -SLAB), (W + T, Y_BACK + T, -0.022), gap)
    kit.set_material(slab, section, kit.faces_where(slab, lambda c, n: n.y < -0.9))
    parts.append(slab)
    return kit.join(parts, "floor")


# The lab's floor: square tiles half a map tile across (8 px on the GBA), beige (#d6d6b5)
# with a 1 px grey (#b5b5a5) grout line and a darker dot where the lines cross. Drawn here
# as a texture over a flat slab, two map tiles per repeat, with the plaster texture's
# speckle for a glazed-stone surface, a slightly different tone per tile and the grout
# sunk in by the derived normal map.
TILE = (214, 214, 181)
GROUT = (165, 165, 150)  # #b5b5a5, a little darker: it is in shadow in the groove
TILE_PX, TILES = 128, 4  # pixels per floor tile, floor tiles per texture repeat


def tile_texture():
    n = TILE_PX * TILES
    lin = lambda c: np.array(kit.rgb(c), np.float32)
    rng = np.random.default_rng(7)
    tone = 1 + rng.uniform(-0.025, 0.025, (TILES, TILES))
    idx = np.arange(n) // TILE_PX
    img = lin(TILE)[None, None, :] * tone[idx][:, idx][..., None]
    # speckle from the generated plaster, faint
    pl = kit.load_image("room_wall_plaster.jpg")
    pw, ph = pl.size
    p = np.array(pl.pixels[:], np.float32).reshape(ph, pw, 4)[..., :3].mean(-1)
    p = p[np.arange(n) * ph // n][:, np.arange(n) * pw // n]
    img *= (1 + 0.35 * (p - p.mean()))[..., None]
    # grout on each tile's edges (half a line per side, so the repeat is seamless)
    g = np.arange(n) % TILE_PX
    line = (g < 3) | (g >= TILE_PX - 3)
    soft = (g < 5) | (g >= TILE_PX - 5)
    edge_soft = soft[:, None] | soft[None, :]
    img[edge_soft] *= 0.93  # the tiles' bevelled rims
    gm = line[:, None] | line[None, :]
    img[gm] = lin(GROUT)
    img = np.where(img <= 0.0031308, img * 12.92, 1.055 * np.clip(img, 0, 1) ** (1 / 2.4) - 0.055)
    im = bpy.data.images.new("lab_floor_tiles", n, n)
    im.pixels = np.concatenate([img, np.ones((n, n, 1), np.float32)], -1).ravel()
    path = os.path.join(kit._TMP, "lab_floor_tiles.jpg")
    im.filepath_raw = path
    im.file_format = "JPEG"
    im.save(quality=92)
    return path


def tile_floor():
    tiles = kit.material("floor_tiles", tex=tile_texture(), rough=0.35, bump=1.2)
    slab = kit.box_minmax("floor", (-T, Y_FRONT, -SLAB), (W + T, Y_BACK + T, 0), tiles)
    kit.uv_box(slab, scale=TILES * 0.5)
    kit.set_material(slab, section, kit.faces_where(slab, lambda c, n: n.y < -0.9))
    return slab


# The Pokémon Center's floor: half-tile cells, each a cream square with its corners
# clipped (#eedea4) on pale yellow lines (#ffffc5), and in the middle of the room a Poké
# Ball drawn in dots: an orange upper half, a white lower half (cells read off the
# layout's map; the GBA's darker cells along the walls and counter are drawn shadow, left
# to the floor shading). The whole floor is one texture, 32 px per cell.
DOT_BG, DOT = (255, 255, 197), (238, 222, 164)
DOT_COLOURS = {"o": (246, 180, 115), "w": (255, 255, 255)}
# (column, row) of the coloured cells in half tiles from the map's north-west corner
PC_EMBLEM = {
    (13, 9): "o",
    (14, 9): "o",
    (12, 10): "o",
    (13, 10): "o",
    (14, 10): "o",
    (15, 10): "o",
    (11, 11): "o",
    (12, 11): "o",
    (15, 11): "o",
    (16, 11): "o",
    (11, 12): "w",
    (12, 12): "w",
    (15, 12): "w",
    (16, 12): "w",
    (12, 13): "w",
    (13, 13): "w",
    (14, 13): "w",
    (15, 13): "w",
    (13, 14): "w",
    (14, 14): "w",
}
CELL_PX = 32


def dots_floor():
    cols = int(W * 2)
    y_back = Y_BACK + T  # the floor runs under the back wall
    rows = int(round((y_back - Y_FRONT) * 2))
    r0 = int(round(-y_back * 2))  # the half-tile row at the floor's north edge
    n_x, n_y = cols * CELL_PX, rows * CELL_PX
    lin = lambda c: np.array(kit.rgb(c), np.float32)
    rng = np.random.default_rng(5)
    img = np.empty((n_y, n_x, 3), np.float32)
    img[:] = lin(DOT_BG)
    k = np.arange(CELL_PX)
    inside = (k >= 2) & (k < CELL_PX - 2)
    sq = inside[:, None] & inside[None, :]
    corner = ((k < 6)[:, None] | (k >= CELL_PX - 6)[:, None]) & ((k < 6)[None, :] | (k >= CELL_PX - 6)[None, :])
    cut = corner & (np.minimum(k, CELL_PX - 1 - k)[:, None] + np.minimum(k, CELL_PX - 1 - k)[None, :] < 7)
    sq &= ~cut
    for r in range(rows):
        for c in range(cols):
            col = DOT_COLOURS.get(PC_EMBLEM.get((c, r0 + r)), DOT) if V.get("emblem", True) else DOT
            tone = 1 + rng.uniform(-0.015, 0.015)
            cell = img[r * CELL_PX : (r + 1) * CELL_PX, c * CELL_PX : (c + 1) * CELL_PX]
            cell[sq] = lin(col) * tone
    img = img[::-1]  # image rows run south to north in Blender
    img = np.where(img <= 0.0031308, img * 12.92, 1.055 * np.clip(img, 0, 1) ** (1 / 2.4) - 0.055)
    im = bpy.data.images.new("pc_floor_dots", n_x, n_y)
    im.pixels = np.concatenate([img, np.ones((n_y, n_x, 1), np.float32)], -1).ravel()
    path = os.path.join(kit._TMP, "pc_floor_dots.jpg")
    im.filepath_raw = path
    im.file_format = "JPEG"
    im.save(quality=92)
    mat = kit.material("floor_dots", tex=path, rough=0.3, bump=0.8)
    slab = kit.box_minmax("floor", (-T, Y_FRONT, -SLAB), (W + T, y_back, 0), mat)
    kit.apply_transforms(slab)
    kit.uv_fit(slab, axis="+Z", rect=(0, Y_FRONT, W, y_back))
    kit.set_material(slab, section, kit.faces_where(slab, lambda c, n: n.y < -0.9))
    return slab


# The Mart's floor: one octagon per map tile, light green (#a4eebd) with a pale top-left
# highlight (#cdffd5), a white rim and a grey (#b4b4a4) outline, on darker green (#9cd57b)
# where four octagons' corners meet. A texture
# of 2 x 2 tiles, repeated.
OCT_PX = 128


def octagon_texture():
    n = OCT_PX * 2
    lin = lambda c: np.array(kit.rgb(c), np.float32)
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    u = (xx % OCT_PX) / OCT_PX - 0.5  # -0.5 .. 0.5 within each tile
    v = (yy % OCT_PX) / OCT_PX - 0.5
    # octagon distance: max of the axis and diagonal distances
    d = np.maximum(np.maximum(abs(u), abs(v)), (abs(u) + abs(v)) / 1.38)
    img = np.empty((n, n, 3), np.float32)
    img[:] = lin((156, 213, 123))
    img[d < 0.47] = lin((180, 180, 164))
    img[d < 0.455] = lin((255, 255, 255))
    img[d < 0.425] = lin((164, 238, 189))
    hl = (d < 0.425) & (d > 0.36) & (u + v < -0.15)
    img[hl] = lin((205, 255, 213))
    corner = (abs(u) > 0.44) & (abs(v) > 0.44)
    img[corner] = lin((156, 213, 123))
    rng = np.random.default_rng(3)
    t = 1 + rng.uniform(-0.02, 0.02, (2, 2))
    img *= t[(np.arange(n) // OCT_PX)][:, (np.arange(n) // OCT_PX)][..., None]
    img = np.where(img <= 0.0031308, img * 12.92, 1.055 * np.clip(img, 0, 1) ** (1 / 2.4) - 0.055)
    im = bpy.data.images.new("mart_floor", n, n)
    im.pixels = np.concatenate([img, np.ones((n, n, 1), np.float32)], -1).ravel()
    path = os.path.join(kit._TMP, "mart_floor.jpg")
    im.filepath_raw = path
    im.file_format = "JPEG"
    im.save(quality=92)
    return path


def octagon_floor():
    mat = kit.material("floor_octagons", tex=octagon_texture(), rough=0.25, bump=0.8)
    slab = kit.box_minmax("floor", (-T, Y_FRONT, -SLAB), (W + T, Y_BACK + T, 0), mat)
    kit.apply_transforms(slab)
    kit.uv_box(slab, scale=2.0)
    kit.set_material(slab, section, kit.faces_where(slab, lambda c, n: n.y < -0.9))
    return slab


# -- walls --------------------------------------------------------------------------------------
class Run:
    """A straight stretch of wall: its face from p0 to p1 (XY), facing `normal` (into the
    room). ext0/ext1 lengthen the mouldings past the ends at outside corners."""

    def __init__(self, name, p0, p1, normal, ext0=0.0, ext1=0.0):
        self.name, self.p0, self.p1, self.n = name, Vector(p0), Vector(p1), Vector(normal)
        self.ext0, self.ext1 = ext0, ext1
        self.d = (self.p1 - self.p0).normalized()
        self.len = (self.p1 - self.p0).length

    def at(self, s, d, z):
        p = self.p0 + self.d * s + self.n * d
        return (p.x, p.y, z)


def prism(name, profile, run, a, b, mat):
    """A moulding: profile [(d, z)] (d = distance out from the wall into the room) swept
    along a wall run from a to b (distances along it)."""
    n = len(profile)
    verts = [run.at(a, d, z) for d, z in profile] + [run.at(b, d, z) for d, z in profile]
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
CAP_P = [
    (0, 0.415),
    (0.022, 0.415),
    (0.03, 0.422),
    (0.034, 0.435),
    (0.033, 0.45),
    (0.026, 0.462),
    (0.012, 0.47),
    (0, 0.47),
]
CROWN_P = [
    (0, 2.2),
    (0.016, 2.2),
    (0.022, 2.208),
    (0.022, 2.262),
    (0.013, 2.27),
    (0.013, 2.29),
    (0.026, 2.296),
    (0.04, 2.315),
    (0.049, 2.345),
    (0.052, 2.38),
    (0.052, H),
    (0, H),
]
OUT_CORNER = 0.052  # how far mouldings run on past an outside corner (the deepest profile)


def mouldings(run, a, b, top_only=False):
    out = []
    tag = f"{run.name}_{a:.1f}"
    if not top_only:
        out.append(prism(f"kick_{tag}", KICK_P, run, a, b, kick))
        out.append(prism(f"panel_{tag}", PANEL_P, run, a, b, wainscot))
        out.append(prism(f"cap_{tag}", CAP_P, run, a, b, wainscot))
    out.append(prism(f"crown_{tag}", CROWN_P, run, a, b, trim))
    return out


def runs():
    """The wall runs round the room, west to east: the west wall, the back wall's runs
    with a short return wall between two at different depths, the east wall."""
    rs = [Run("west", (0, Y_FRONT), (0, BACK[0][2]), (1, 0))]
    for i, (x0, x1, y) in enumerate(BACK):
        prev_y = BACK[i - 1][2] if i else None
        next_y = BACK[i + 1][2] if i + 1 < len(BACK) else None
        # a run further south than its neighbour turns an outside corner there
        rs.append(
            Run(
                f"back{i}",
                (x0, y),
                (x1, y),
                (0, -1),
                OUT_CORNER if prev_y is not None and y < prev_y else 0.0,
                OUT_CORNER if next_y is not None and y < next_y else 0.0,
            )
        )
        if next_y is not None:
            # the return wall faces the deeper run's side
            if next_y < y:
                rs.append(Run(f"return{i}", (x1, y), (x1, next_y), (-1, 0), 0.0, OUT_CORNER))
            else:
                rs.append(Run(f"return{i}", (x1, y), (x1, next_y), (1, 0), OUT_CORNER, 0.0))
    rs.append(Run("east", (W, BACK[-1][2]), (W, Y_FRONT), (-1, 0)))
    return rs


def plaster_box(name, run, a, b, z0, z1, ext_a=0.0, ext_b=0.0):
    """The wall's body behind run from a to b (lengthened by ext_a/ext_b), T thick."""
    p, q = run.at(a - ext_a, 0, 0), run.at(b + ext_b, -T, 0)
    lo = (min(p[0], q[0]), min(p[1], q[1]), z0)
    hi = (max(p[0], q[0]), max(p[1], q[1]), z1)
    ob = kit.box_minmax(name, lo, hi, plaster)
    kit.uv_box(ob, scale=2.0)
    return ob


def walls():
    parts = []
    rs = runs()
    for r in rs:
        # where the run's end meets another wall's body, run the body on through it
        ext0 = T if r.name.startswith(("back", "return")) else 0.0
        ext1 = T if r.name.startswith(("back", "return")) else 0.0
        holes = []
        if r.name.startswith("back"):
            holes = sorted(
                (x - HOLE_W / 2 - r.p0.x, x + HOLE_W / 2 - r.p0.x) for x in V["stairs"] if r.p0.x < x < r.p1.x
            )
        # plaster round the holes, mouldings stopping at them (the crown runs over)
        s = 0.0
        for i, (h0, h1) in enumerate(holes):
            parts.append(plaster_box(f"{r.name}_p{i}", r, s, h0, 0, H, ext0 if s == 0 else 0))
            parts.append(plaster_box(f"{r.name}_lintel{i}", r, h0, h1, HOLE_H, H))
            parts += mouldings(r, s - (r.ext0 if s == 0 else 0), h0)
            parts += mouldings(r, h0, h1, top_only=True)
            s = h1
        parts.append(plaster_box(f"{r.name}_p", r, s, r.len, 0, H, ext0 if s == 0 else 0, ext1))
        parts += mouldings(r, s - (r.ext0 if s == 0 else 0), r.len + r.ext1)
        for k, (z0, z1, _) in enumerate(V.get("stripes", [])):
            # painted bands along the wall, standing a hair proud of it
            parts.append(
                prism(
                    f"stripe{k}_{r.name}",
                    [(0, z0), (0.006, z0), (0.006, z1), (0, z1)],
                    r,
                    s - (r.ext0 if s == 0 else 0),
                    r.len + r.ext1,
                    stripe_mats[k],
                )
            )
        if V.get("panels"):
            # the joints between the wall's panels, a tile apart: slim darker battens
            for k in range(1, int(r.len)):
                p, q = r.at(k - 0.025, 0.012, 0), r.at(k + 0.025, -0.01, 0)
                parts.append(
                    kit.box_minmax(
                        f"batten_{r.name}{k}",
                        (min(p[0], q[0]), min(p[1], q[1]), 0.47),
                        (max(p[0], q[0]), max(p[1], q[1]), 2.2),
                        panel,
                    )
                )
        # the dark cap on the wall's top, reaching over the mouldings
        p, q = r.at(-ext0 - 0.04, 0.06, 0), r.at(r.len + ext1 + 0.04, -T - 0.04, 0)
        parts.append(
            kit.box_minmax(
                f"cap_{r.name}",
                (min(p[0], q[0]), min(p[1], q[1]), H),
                (max(p[0], q[0]), max(p[1], q[1]), H + CAP),
                section,
                bevel=0.008,
                segments=2,
            )
        )
    # the cut edges at the front: the side walls' ends and the floor's edge
    m = 0.06
    caps = [
        ("end_west", (-T - 0.04, Y_FRONT - 0.02, -SLAB), (m, Y_FRONT, H)),
        ("end_east", (W - m, Y_FRONT - 0.02, -SLAB), (W + T + 0.04, Y_FRONT, H)),
        ("edge_floor", (m, Y_FRONT - 0.02, -SLAB), (W - m, Y_FRONT, -0.03)),
    ]
    for name, lo, hi in caps:
        parts.append(kit.box_minmax(name, lo, hi, section, bevel=0.008, segments=2))
    # the game camera sees over the back wall onto the wall rows (and the stairwell behind
    # it), where the GBA shows black: close that off with a matt black panel level with the
    # wall top behind each back run, reaching far enough north for WorldView3D's camera
    for i, (x0, x1, y) in enumerate(BACK):
        lo_x = x0 - (T + 0.04 if i == 0 else 0)
        hi_x = x1 + (T + 0.04 if i == len(BACK) - 1 else 0)
        parts.append(kit.box_minmax(f"void{i}", (lo_x, y + T, H - 0.06), (hi_x, VOID_NORTH, H), void))
    return kit.join(parts, "walls")


FLOORS = {"boards": board_floor, "tiles": tile_floor, "pc_dots": dots_floor, "octagons": octagon_floor}
objs = [FLOORS[V["floor"]](), walls()]
sunlit.export(objs, NAME, OUT, BLEND, unlit=("void", "floor_gap"))
