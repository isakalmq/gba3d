# Books in Professor Birch's lab (LittlerootTown_ProfessorBirchsLab), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/books.py -- --variant book_pile
#
# writes godot/assets/interior/<variant>.glb (book_pile by default). Tested with Blender
# 4.5 LTS. The floor piles come in four variants so piles side by side don't repeat, all
# books lying flat one on another as the sprite shows them, untidily (each turned and slid
# off the one below) and a different colour on top of each: book_pile (five, blue on top),
# book_pile_tall (seven, red), book_pile_low (three, green) and book_pile_askew (five, cream,
# the most turned, with a blue book leaning on its side).
#
# The sprites: on the floor (columns 11-12, rows 2-3, and column 0, rows 10-11) a pile of
# books lying flat, a blue one (#6363c6, a band of lighter squares across the top of its
# cover) on top (here only on some piles, so they differ), the page edges below it white and lavender (#e7def7) and one red (#c64a42)
# cover at the bottom. On the desks: a red book standing up
# beside a sheet of paper (desk_papers) and a red book lying askew beside a blue one
# standing up (desk_books). Here: hardcovers with cream page blocks set into their covers,
# a lighter label band near the top of each cover. Plain colours, no textures.
#
# Units are tiles. Origin: middle of the footprint at the bottom (the floor, or the desk
# top for the desk variants, which stand at z = 0.75), the covers facing -Y.
import math
import os
import sys

from mathutils import Matrix

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402

NAME, _ = kit.variant({"book_pile": {}, "book_pile_tall": {}, "book_pile_low": {}, "book_pile_askew": {},
                       "desk_papers": {}, "desk_books": {}})
OUT, BLEND = kit.cli()
kit.reset()

# every plain colour in one palette material; only the magnifier's glass and rim have their own
_COL = {"blue": ("#6363c6", "#6394c6"), "red": ("#c64a42", "#e7744a"), "grey": ("#8c8ca0", "#b4b4c4"),
        "cream": ("#d8d2b8", "#f0ead4"), "green": ("#52a542", "#8cd673")}
PAL = kit.Palette(NAME, {**{f"cover_{c}": v[0] for c, v in _COL.items()}, **{f"label_{c}": v[1] for c, v in _COL.items()},
                         "pages": "#f1eee4", "pages_lavender": "#e7def7", "paper": "#f6f6f2", "ink": "#9a9ab0"}, rough=0.55)
COVERS = {c: PAL[f"cover_{c}"] for c in _COL}
LABELS = {c: PAL[f"label_{c}"] for c in _COL}
pages_m, pages2_m, paper_m, ink_m = PAL["pages"], PAL["pages_lavender"], PAL["paper"], PAL["ink"]
glass_m = kit.material("lens", "#cfd8ee", rough=0.05, metal=0.2)
rim_m = kit.material("lens_rim", "#52526b", rough=0.4, metal=0.5)

CT = 0.007                      # cover board thickness


def book(name, w, h, t, colour, pages=pages_m, label=True):
    """A closed hardcover lying flat: w across (x), h front to back (y, the spine at -x),
    t thick; bottom at z = 0, centred on the origin. Returns its parts."""
    p = []
    for z0 in (0.0, t - CT):
        p.append(kit.box_minmax("board", (-w / 2, -h / 2, z0), (w / 2, h / 2, z0 + CT), COVERS[colour], bevel=0.002,
                                segments=1))
    p.append(kit.box_minmax("spine", (-w / 2, -h / 2, 0), (-w / 2 + CT, h / 2, t), COVERS[colour], bevel=0.002,
                            segments=1))
    p.append(kit.box_minmax("block", (-w / 2 + CT, -h / 2 + 0.006, CT), (w / 2 - 0.006, h / 2 - 0.006, t - CT), pages))
    if label:
        # a lighter band across the top of the front cover (the sprite's light squares)
        p.append(kit.box_minmax("label", (-w / 2 + 0.03, h / 2 - 0.06, t - 0.0005), (w / 2 - 0.03, h / 2 - 0.03, t + 0.0015),
                                LABELS[colour]))
    return p


def place(objs, m):
    for o in objs:
        o.matrix_basis = m @ o.matrix_basis      # (matrix_world is stale until the scene updates)
        kit.apply_transforms(o)
    return objs


def standing(name, w, h, t, colour, x, y, lean=0.0, pages=pages_m):
    """A book stood up on its bottom edge, its front cover facing -Y (as the sprites show
    them), leaning back by `lean` degrees."""
    objs = book(name, w, h, t, colour, pages)
    # lying: cover up (+Z), top of the cover towards +Y. Stand it: rotate +90 about X so
    # the cover faces -Y and the top points up; then lift so the bottom edge sits on z = 0.
    m = (Matrix.Translation((x, y, 0)) @ Matrix.Rotation(math.radians(-lean), 4, "X")
         @ Matrix.Translation((0, 0, h / 2)) @ Matrix.Rotation(math.radians(90), 4, "X")
         @ Matrix.Translation((0, 0, -t / 2)))
    return place(objs, m)


def lying(name, w, h, t, colour, x, y, z, yaw=0.0, pages=pages_m):
    return place(book(name, w, h, t, colour, pages), Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(yaw), 4, "Z"))


def stack(books, x, y):
    """Books lying flat one on another: (w, h, t, colour, yaw[, dx, dy]) from the bottom up,
    dx, dy sliding a book off the pile's middle. Returns the parts and the stack's height."""
    out, z = [], 0.0
    for i, (w, h, t, c, yaw, *d) in enumerate(books):
        dx, dy = d if d else (0.0, 0.0)
        out += lying(f"stack{i}", w, h, t, c, x + dx, y + dy, z, yaw, pages2_m if i % 2 else pages_m)
        z += t
    return out, z


def leaning_on(books, x, y, name, w, h, t, colour, x_foot, yaw=0.0):
    """A book with its left edge on the floor at x_foot, tipped up until its underside rests
    on the pile `books` (as given to stack, at x, y) to its right."""
    a, z = 0.0, 0.0
    for (bw, bh, bt, _, byaw, *d) in books:
        dx = d[0] if d else 0.0
        r = math.radians(byaw)
        left = x + dx - (bw / 2 * math.cos(r) + bh / 2 * abs(math.sin(r))) - 0.01
        z += bt
        a = max(a, math.atan2(z, left - x_foot))      # the book's top-left edge that holds it up
    m = (Matrix.Translation((x_foot, y, 0)) @ Matrix.Rotation(math.radians(yaw), 4, "Z")
         @ Matrix.Rotation(-a, 4, "Y") @ Matrix.Translation((w / 2, 0, 0)))
    return place(book(name, w, h, t, colour), m)


# the floor piles, from the bottom up: (w, h, t, colour, yaw, dx, dy); untidy, each book
# turned and slid a little off the one below, a different colour on top of each
PILES = {
    "book_pile": ((0.56, 0.42, 0.075, "red", 4, 0.0, 0.0), (0.5, 0.38, 0.065, "grey", -11, 0.03, -0.02),
                  (0.54, 0.4, 0.07, "cream", 9, -0.04, 0.02), (0.46, 0.36, 0.06, "grey", -6, 0.05, 0.01),
                  (0.54, 0.42, 0.07, "blue", 16, -0.02, -0.03)),
    "book_pile_tall": ((0.58, 0.44, 0.07, "grey", -3, 0.0, 0.0), (0.54, 0.42, 0.075, "blue", 10, 0.04, 0.02),
                       (0.5, 0.38, 0.06, "cream", -8, -0.03, -0.02), (0.56, 0.41, 0.07, "green", 5, 0.02, 0.03),
                       (0.48, 0.36, 0.055, "grey", 19, -0.05, 0.0), (0.53, 0.4, 0.065, "blue", -7, 0.03, -0.03),
                       (0.5, 0.38, 0.07, "red", -21, 0.0, 0.02)),
    "book_pile_low": ((0.58, 0.44, 0.08, "blue", -2, 0.0, 0.0), (0.52, 0.4, 0.065, "cream", 13, 0.05, -0.02),
                      (0.5, 0.4, 0.07, "green", -24, -0.06, 0.03)),
    "book_pile_askew": ((0.56, 0.42, 0.075, "grey", 0, 0.0, 0.0), (0.52, 0.4, 0.065, "red", 18, 0.05, 0.02),
                        (0.54, 0.41, 0.07, "blue", -14, -0.04, -0.03), (0.48, 0.37, 0.06, "green", 27, 0.03, 0.04),
                        (0.5, 0.39, 0.07, "cream", -33, -0.05, -0.01)),
}
parts = []
if NAME in PILES:
    p, _ = stack(PILES[NAME], 0.0, 0.0)
    parts += p
    if NAME == "book_pile_askew":       # and a blue book leaning on its left side
        parts += leaning_on(PILES[NAME], 0.0, 0.0, "leaning", 0.46, 0.34, 0.06, "blue", -0.58, yaw=-6)
elif NAME == "desk_papers":
    # On the desk over columns 6-7 (origin on the line between them). The red book is one of
    # the map's two "book" interactions, tile (7, 1), so it stands in that tile's middle (+0.5);
    # the papers and the magnifying glass stay on column 6.
    PX = -0.45                                          # the papers' middle
    for i, (dx, dy, yaw) in enumerate(((-0.02, -0.02, 8), (0.01, 0.0, -6), (0.0, -0.01, 18))):
        s = kit.box_minmax(f"sheet{i}", (-0.105, -0.15, i * 0.0012), (0.105, 0.15, i * 0.0012 + 0.001), paper_m)
        place([s], Matrix.Translation((PX + dx, dy, 0)) @ Matrix.Rotation(math.radians(yaw), 4, "Z"))
        parts.append(s)
    for k in range(5):                                  # lines of writing on the top sheet
        ln = kit.box_minmax(f"line{k}", (-0.08, 0.09 - k * 0.04, 0.0036), (0.05 - (k % 2) * 0.03, 0.098 - k * 0.04, 0.0042),
                            ink_m)
        place([ln], Matrix.Translation((PX, -0.01, 0)) @ Matrix.Rotation(math.radians(18), 4, "Z"))
        parts.append(ln)
    LX = PX + 0.02                                      # the lens, on the papers
    lens = kit.cylinder("lens", 0.045, 0.006, (LX, -0.06, 0.008), glass_m, segments=24)
    ring = kit.lathe("lens_rim", [(0.044, 0.004), (0.052, 0.004), (0.052, 0.014), (0.044, 0.014)], (LX, -0.06, 0),
                     rim_m, segments=24)
    handle = kit.cylinder("lens_handle", 0.011, 0.11, (LX + 0.1, -0.06 - 0.06, 0.012), rim_m, segments=10, axis="X")
    handle.rotation_euler.z = math.radians(-31)
    kit.apply_transforms(handle)
    parts += [lens, ring, handle]
    parts += standing("red", 0.27, 0.36, 0.06, "red", 0.5, 0.02, lean=6)
else:  # desk_books
    # On the desk over columns 8-9 (origin on the line between them). The red book lying
    # askew is the map's other "book" interaction, tile (8, 1), so it lies in that tile's
    # middle (-0.5); the blue one stood up beside it is only decoration, on column 9.
    parts += lying("red", 0.3, 0.36, 0.06, "red", -0.5, -0.02, 0.0, yaw=-34)
    parts += standing("blue", 0.27, 0.38, 0.065, "blue", 0.45, 0.04, lean=5, pages=pages2_m)

ob = kit.join(parts, NAME)
kit.export([ob], NAME, OUT, BLEND)
