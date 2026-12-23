# The bookshelves in Professor Birch's lab (LittlerootTown_ProfessorBirchsLab: one against
# the back wall over columns 0-1, two free-standing ones over columns 0-1 and 2-3, rows 6-7),
# built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/bookshelf.py -- --variant bookshelf_double
#
# writes godot/assets/interior/<variant>.glb (bookshelf by default). Tested with Blender
# 4.5 LTS.
#
# The sprite (32 px wide): a white top with a screw at each corner, two rows of books
# (blue #6363c6 and #5284bd, green #52b542, red #ad4239 / #d65242) on grey (#8c8c94) shelf
# boards, and two grey (#b5b5a5) bins with a pierced pattern at the bottom, all outlined in
# slate (#424252). Here: a steel lab shelf unit with a white laminate top, books of mixed
# heights and widths, and two pull-out bins. Plain colours, no textures.
#
# bookshelf: against a wall, books on the front only. bookshelf_double: free-standing and
# twice as deep, books on both faces (the lab's room dividers).
#
# Units are tiles. Origin: middle of the footprint at floor level, the back towards +Y.
# 1.9 wide, 0.5 (double: 1.0) deep, 1.85 high (a little over the player, so it fills its
# tiles from the game camera as the sprite does).
import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

NAME, V = kit.variant(
    {
        "bookshelf": dict(depth=0.5, faces=(-1,)),
        "bookshelf_double": dict(depth=1.0, faces=(-1, 1)),
    }
)
OUT, BLEND = kit.cli()
kit.reset()

W, D, H = 1.9, V["depth"], 1.85
SIDE = 0.04  # side panel thickness
TOP_T = 0.05
PLINTH = 0.04
BINS = (PLINTH, 0.40)  # the bins' section
SHELVES = [(0.42, 1.09), (1.11, H - TOP_T)]  # the two book sections: board top .. next board
BOARD = 0.02

# plain colours, all in one palette material (one draw surface)
PAL = kit.Palette(
    NAME,
    {
        "top": "#fbfbf8",
        "steel": "#9a9aa4",
        "back": "#62627a",
        "bin": "#bcbcac",
        "hole": "#5a5a68",
        "screw": "#8c8c94",
        "blue": "#6363c6",
        "lightblue": "#5284bd",
        "green": "#52b542",
        "red": "#ad4239",
        "scarlet": "#d65242",
        "cream": "#e7e2cf",
        "pages": "#f2efe2",
    },
    rough=0.45,
)
white_m, steel_m, back_m, bin_m, hole_m, screw_m, pages_m = (
    PAL[k] for k in ("top", "steel", "back", "bin", "hole", "screw", "pages")
)
book_m = [PAL[k] for k in ("blue", "lightblue", "green", "red", "scarlet", "cream")]
weights = [5, 4, 3, 2, 2, 1]

parts = []
# -- the carcass ---------------------------------------------------------------------------------
for sx in (-1, 1):
    x0, x1 = sorted((sx * W / 2, sx * (W / 2 - SIDE)))
    parts.append(kit.box_minmax(f"side{sx}", (x0, -D / 2, 0), (x1, D / 2, H - TOP_T), steel_m, bevel=0.006, segments=2))
parts.append(kit.box_minmax("plinth", (-W / 2 + SIDE, -D / 2 + 0.03, 0), (W / 2 - SIDE, D / 2 - 0.03, PLINTH), back_m))
for i, z in enumerate([BINS[1]] + [s[1] for s in SHELVES[:-1]] + [PLINTH]):
    parts.append(
        kit.box_minmax(
            f"board{i}", (-W / 2 + SIDE, -D / 2, z - BOARD), (W / 2 - SIDE, D / 2, z), steel_m, bevel=0.004, segments=1
        )
    )
# the back (single) or a middle panel (double), dark like the sprite's shadowed inside
if len(V["faces"]) == 1:
    parts.append(
        kit.box_minmax("back", (-W / 2 + SIDE, D / 2 - 0.02, PLINTH), (W / 2 - SIDE, D / 2, H - TOP_T), back_m)
    )
else:
    parts.append(kit.box_minmax("middle", (-W / 2 + SIDE, -0.01, BINS[1]), (W / 2 - SIDE, 0.01, H - TOP_T), back_m))
# the white top, its edge rounded, a screw head near each corner
parts.append(
    kit.box_minmax(
        "top",
        (-W / 2 - 0.01, -D / 2 - 0.01, H - TOP_T),
        (W / 2 + 0.01, D / 2 + 0.01, H),
        white_m,
        bevel=0.012,
        segments=3,
    )
)
for sx in (-1, 1):
    for sy in (-1, 1):
        parts.append(
            kit.cylinder(
                f"screw{sx}{sy}",
                0.014,
                0.004,
                (sx * (W / 2 - 0.06), sy * (D / 2 - 0.05), H + 0.002),
                screw_m,
                segments=10,
            )
        )

# -- the bins: two per face, each with a row of pierced slots and a finger hole ----------------
for face in V["faces"]:
    yf = face * D / 2  # the face's outer plane
    inward = -face
    for i, (a, b) in enumerate(((-W / 2 + SIDE + 0.01, -0.005), (0.005, W / 2 - SIDE - 0.01))):
        lo = (a, yf + inward * 0.0, BINS[0] + 0.012)
        hi = (b, yf + inward * 0.02, BINS[1] - BOARD - 0.012)
        lo, hi = [tuple(min(p, q) for p, q in zip(lo, hi)), tuple(max(p, q) for p, q in zip(lo, hi))]
        parts.append(kit.box_minmax(f"bin{face}{i}", lo, hi, bin_m, bevel=0.008, segments=2))
        # a small grille of diamond holes high in the middle of the bin (the sprite's pattern)
        cx = (a + b) / 2
        for k in range(8):
            row, col = divmod(k, 4)
            x = cx + (col - 1.5) * 0.045 + (0.0225 if row else 0.0)
            z = BINS[1] - 0.12 - row * 0.04
            s = kit.box(f"slot{face}{i}{k}", (0.026, 0.006, 0.026), (x, yf - face * 0.003, z), hole_m)
            s.rotation_euler.y = math.pi / 4
            kit.apply_transforms(s)
            parts.append(s)
        # finger pull near the top
        y0, y1 = sorted((yf, yf - face * 0.004))
        parts.append(
            kit.box_minmax(
                f"pull{face}{i}",
                ((a + b) / 2 - 0.09, y0 - 0.002, BINS[1] - 0.06),
                ((a + b) / 2 + 0.09, y1 + 0.002, BINS[1] - 0.04),
                hole_m,
                bevel=0.006,
                segments=1,
            )
        )

# -- the books ---------------------------------------------------------------------------------
rng = random.Random(7)
books = []
for face in V["faces"]:
    depth = (D / 2 - 0.03) if len(V["faces"]) == 2 else D - 0.06
    for si, (z0, z1) in enumerate(SHELVES):
        room = z1 - z0 - 0.04
        x = -W / 2 + SIDE + 0.015
        end = W / 2 - SIDE - 0.015
        while True:
            w = rng.uniform(0.035, 0.075)
            if x + w > end:
                break
            h = room * rng.uniform(0.66, 0.92)
            d = depth * rng.uniform(0.7, 0.92)
            mat = rng.choices(book_m, weights)[0]
            # the book's front (spine) just behind the face, a little in or out
            yfront = face * (D / 2 - rng.uniform(0.01, 0.04))
            y0, y1 = sorted((yfront, yfront - face * d))
            bk = kit.box_minmax("book", (x, y0, z0), (x + w, y1, z0 + h), mat, bevel=0.004, segments=1)
            # pages: a cream strip in the top, set in from the covers (shows from above)
            pg = kit.box_minmax(
                "pages", (x + 0.004, y0 + 0.006, z0 + h - 0.002), (x + w - 0.004, y1 - 0.006, z0 + h + 0.0005), pages_m
            )
            books += [bk, pg]
            x += w + rng.uniform(0.0, 0.006)
            if rng.random() < 0.07:
                x += rng.uniform(0.05, 0.12)  # a gap on the shelf
parts += books

shelf = kit.join(parts, NAME)
sunlit.export([shelf], NAME, OUT, BLEND)
