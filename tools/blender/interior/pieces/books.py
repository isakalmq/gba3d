# Books in Professor Birch's lab (LittlerootTown_ProfessorBirchsLab), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/books.py -- --variant book_pile
#
# writes godot/assets/interior/<variant>.glb (book_pile by default). Tested with Blender
# 4.5 LTS. The floor piles come in four variants so piles side by side don't repeat: book_pile
# (four flat, a blue one stood up behind), book_pile_tall (six flat, two stood up),
# book_pile_twin (two short stacks side by side, books stood up behind) and book_pile_spill
# (a short stack with a book slid off it and leaning on it). All keep the sprite's blue book
# standing at the back and its white and lavender page edges.
#
# The sprites: on the floor (columns 11-12, rows 2-3, and column 0, rows 10-11) a blue
# book (#6363c6, a band of lighter squares across its top) standing up, its cover to the
# room, at the back of a pile of books lying flat, their page edges white and lavender
# (#e7def7) and one red (#c64a42) cover at the bottom. On the desks: a red book standing up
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

NAME, _ = kit.variant({"book_pile": {}, "book_pile_tall": {}, "book_pile_twin": {}, "book_pile_spill": {},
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
    """Books lying flat one on another: (w, h, t, colour, yaw) from the bottom up. Returns
    the parts and the stack's height."""
    out, z = [], 0.0
    for i, (w, h, t, c, yaw) in enumerate(books):
        out += lying(f"stack{i}", w, h, t, c, x, y, z, yaw, pages2_m if i % 2 else pages_m)
        z += t
    return out, z


def leaning(name, w, h, t, colour, x_foot, y, rest_x, rest_z, yaw=0.0):
    """A book lying on its back with its left edge on the floor at x_foot, tipped up until
    its underside rests on the edge (rest_x, rest_z) of something to its right."""
    a = math.atan2(rest_z, rest_x - x_foot)
    m = (Matrix.Translation((x_foot, y, 0)) @ Matrix.Rotation(math.radians(yaw), 4, "Z")
         @ Matrix.Rotation(-a, 4, "Y") @ Matrix.Translation((w / 2, 0, 0)))
    return place(book(name, w, h, t, colour), m)


parts = []
if NAME == "book_pile":
    # a pile of four lying flat, a little askew, and a big blue book stood up behind it
    z = 0.0
    for i, (w, h, t, c, yaw) in enumerate(((0.5, 0.38, 0.075, "red", 3), (0.46, 0.35, 0.065, "grey", -5),
                                           (0.48, 0.34, 0.07, "cream", 4), (0.42, 0.31, 0.055, "grey", -2))):
        parts += lying(f"pile{i}", w, h, t, c, 0.0, -0.06, z, yaw, pages2_m if i % 2 else pages_m)
        z += t
    parts += standing("blue", 0.42, 0.56, 0.07, "blue", 0.02, 0.2, lean=8)
elif NAME == "book_pile_tall":
    # six flat, more askew, a grey book leaning on the blue one stood up behind
    p, _ = stack(((0.52, 0.38, 0.07, "grey", -4), (0.48, 0.36, 0.06, "red", 6), (0.46, 0.34, 0.075, "cream", -7),
                  (0.44, 0.33, 0.055, "blue", 2), (0.47, 0.35, 0.065, "grey", 9), (0.4, 0.3, 0.05, "green", -3)),
                 0.02, -0.07)
    parts += p
    parts += standing("blue", 0.42, 0.56, 0.07, "blue", -0.06, 0.21, lean=6)
    parts += standing("grey", 0.3, 0.46, 0.06, "grey", 0.2, 0.17, lean=14, pages=pages2_m)
elif NAME == "book_pile_twin":
    # two short stacks side by side, a blue book and a green one stood up behind them
    p, _ = stack(((0.36, 0.3, 0.07, "red", 5), (0.34, 0.28, 0.06, "grey", -6), (0.3, 0.26, 0.06, "cream", 3)), -0.2, -0.08)
    parts += p
    p, _ = stack(((0.34, 0.3, 0.065, "blue", -8), (0.32, 0.27, 0.055, "grey", 4)), 0.2, -0.1)
    parts += p
    parts += standing("blue", 0.4, 0.54, 0.07, "blue", -0.12, 0.2, lean=9)
    parts += standing("green", 0.3, 0.44, 0.06, "green", 0.22, 0.19, lean=4, pages=pages2_m)
elif NAME == "book_pile_spill":
    # a short stack with a book slid off its left side and leaning on it, the blue book
    # stood up behind
    p, hgt = stack(((0.5, 0.38, 0.075, "grey", 2), (0.46, 0.35, 0.07, "red", -5), (0.44, 0.33, 0.06, "cream", 7)),
                   0.1, -0.06)
    parts += p
    parts += leaning("slid", 0.4, 0.32, 0.055, "blue", -0.42, -0.1, -0.13, hgt, yaw=-8)
    parts += lying("flat", 0.36, 0.3, 0.05, "grey", 0.12, -0.08, hgt, yaw=-14, pages=pages2_m)
    parts += standing("blue", 0.42, 0.56, 0.07, "blue", 0.08, 0.21, lean=8)
elif NAME == "desk_papers":
    # a few sheets fanned out on the left, a magnifying glass on them, a red book stood up
    # on the right
    for i, (dx, dy, yaw) in enumerate(((-0.17, -0.02, 8), (-0.14, 0.0, -6), (-0.15, -0.01, 18))):
        s = kit.box_minmax(f"sheet{i}", (-0.105, -0.15, i * 0.0012), (0.105, 0.15, i * 0.0012 + 0.001), paper_m)
        place([s], Matrix.Translation((dx, dy, 0)) @ Matrix.Rotation(math.radians(yaw), 4, "Z"))
        parts.append(s)
    for k in range(5):                                  # lines of writing on the top sheet
        ln = kit.box_minmax(f"line{k}", (-0.08, 0.09 - k * 0.04, 0.0036), (0.05 - (k % 2) * 0.03, 0.098 - k * 0.04, 0.0042),
                            ink_m)
        place([ln], Matrix.Translation((-0.15, -0.01, 0)) @ Matrix.Rotation(math.radians(18), 4, "Z"))
        parts.append(ln)
    lens = kit.cylinder("lens", 0.045, 0.006, (-0.13, -0.06, 0.008), glass_m, segments=24)
    ring = kit.lathe("lens_rim", [(0.044, 0.004), (0.052, 0.004), (0.052, 0.014), (0.044, 0.014)], (-0.13, -0.06, 0),
                     rim_m, segments=24)
    handle = kit.cylinder("lens_handle", 0.011, 0.11, (-0.13 + 0.1, -0.06 - 0.06, 0.012), rim_m, segments=10, axis="X")
    handle.rotation_euler.z = math.radians(-31)
    kit.apply_transforms(handle)
    parts += [lens, ring, handle]
    parts += standing("red", 0.27, 0.36, 0.06, "red", 0.17, 0.02, lean=6)
else:  # desk_books
    parts += lying("red", 0.3, 0.36, 0.06, "red", -0.2, -0.02, 0.0, yaw=-34)
    parts += standing("blue", 0.27, 0.38, 0.065, "blue", 0.25, 0.04, lean=5, pages=pages2_m)

ob = kit.join(parts, NAME)
kit.export([ob], NAME, OUT, BLEND)
