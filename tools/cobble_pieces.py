#!/usr/bin/env python3
"""Draws a paving whose stones lie differently along its edges, as the game's artwork has them, into its cell
of the ground's atlas, godot/assets/terrain/meadow.png (`paving_piece` in ground.gdshaderinc).

    python3 tools/cobble_pieces.py ../pokeemerald  # needs Pillow, numpy and scipy

The paving's metatiles are laid out as a plaza in the shape of a plus, which has every kind of edge and corner
in it. Each patch of the stones' colour in it is one stone: it gets its pixels' outline with the steps rounded
off, a shade of its own and a light upper left side. Then each piece of the plaza goes into the cell, in
GroundPiece's order (client/src/ground_pieces.hpp), with some of what lies around it as a gutter for the mip
levels. As in tools/ground_textures.py only what differs from the mean is kept.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from ground_textures import COBBLE_CELL, COLUMNS
from PIL import Image
from scipy import ndimage
from turf_texture import ATLAS

sys.path.insert(0, str(Path(__file__).resolve().parent / "heights"))
from tilegfx import TileGraphics  # noqa: E402

SIDE = 4  # pieces along a side of the cell
GUTTER = 0.08  # of a piece, on each side (`gutter` in the shader)
PIXELS = 16  # a metatile's side
FINE = 12  # points drawn per pixel of the artwork, along a side
ROUND = 0.6  # pixels: how far the steps of a stone's outline are rounded off
CONTRAST = 0.62  # of the artwork's: the 3D view's light strengthens it

# Slateport's pale cobbles
TILESETS = ("gTileset_General", "gTileset_Slateport")
STONE, JOINT = (205, 205, 222), (230, 230, 238)
# GroundPiece: centre, the edges n s w e, the corners nw ne sw se, the inner corners nw ne sw se, the seam
PIECES = [0x211, 0x209, 0x219, 0x210, 0x212, 0x208, 0x20A, 0x218, 0x21A, 0x232, 0x233, 0x23A, 0x23B, 0x277]
NONE = -1
PLUS = [
    [NONE] * 9,
    [NONE, NONE, NONE, 5, 1, 6, NONE, NONE, NONE],
    [NONE, NONE, NONE, 3, 0, 4, NONE, NONE, NONE],
    [NONE, 5, 1, 9, 0, 10, 1, 6, NONE],
    [NONE, 3, 0, 0, 0, 0, 0, 4, NONE],
    [NONE, 7, 2, 11, 0, 12, 2, 8, NONE],
    [NONE, NONE, NONE, 3, 0, 4, NONE, NONE, NONE],
    [NONE, NONE, NONE, 7, 2, 8, NONE, NONE, NONE],
    [NONE] * 9,
]
SEAM = [[0, 13, 13]] * 3


def stones(layout: list[list[int]], gfx: TileGraphics) -> np.ndarray:
    """The layout drawn FINE times as large: RGB offsets from the joints' colour."""
    is_stone = np.zeros((len(layout) * PIXELS, len(layout[0]) * PIXELS), bool)
    for y, row in enumerate(layout):
        for x, piece in enumerate(row):
            if piece == NONE:
                continue
            tile = np.array(gfx.metatile(*TILESETS, PIECES[piece])).reshape(PIXELS, PIXELS, 3)
            is_stone[y * PIXELS :, x * PIXELS :][:PIXELS, :PIXELS] = (tile == STONE).all(2)
    labels, count = ndimage.label(is_stone)
    centres = np.array(ndimage.center_of_mass(is_stone, labels, range(1, count + 1)))
    colour = np.array(STONE, float) - JOINT
    out = np.zeros((*(n * FINE for n in is_stone.shape), 3))
    # by its place in the tile, or a stone across two tiles would change shade on the way
    table = np.random.default_rng(7).uniform(0.86, 1.14, (PIXELS, PIXELS))
    shades = [table[int(y + 0.51) % PIXELS, int(x + 0.51) % PIXELS] for y, x in centres]
    for i, (rows, columns) in enumerate(ndimage.find_objects(labels)):
        # a window with room for the blur around the stone
        top, left = max(rows.start - 3, 0), max(columns.start - 3, 0)
        window = labels[top : rows.stop + 3, left : columns.stop + 3] == i + 1
        shape = ndimage.gaussian_filter(np.kron(window, np.ones((FINE, FINE))), ROUND * FINE)
        cover = np.clip((shape - 0.45) / 0.10 + 0.5, 0, 1)[..., None]
        # the light from the upper left on its rounded sides
        dy, dx = np.gradient(ndimage.gaussian_filter(shape, 0.5 * FINE))
        light = 1 - np.clip((dx + dy) * FINE, -0.28, 0.28)[..., None]
        area = out[top * FINE :, left * FINE :][: shape.shape[0], : shape.shape[1]]
        area += cover * (colour * shades[i] * light - area)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decomp", type=Path, help="a pokeemerald checkout")
    args = ap.parse_args()
    gfx = TileGraphics(args.decomp)
    atlas = np.array(Image.open(ATLAS).convert("RGBA"))
    if atlas.shape[0] != atlas.shape[1]:
        ap.error("expected a complete square ground atlas")
    cell = atlas.shape[1] / COLUMNS
    left, top = COBBLE_CELL % COLUMNS * cell, (2 + COBBLE_CELL // COLUMNS) * cell
    size = cell / SIDE
    side = PIXELS * FINE
    drawn: dict[int, np.ndarray] = {}
    margin = side // 2
    for layout in (PLUS, SEAM):
        picture = np.pad(stones(layout, gfx), ((margin, margin), (margin, margin), (0, 0)), mode="edge")
        middle = len(layout) // 2, len(layout[0]) // 2
        places = sorted(
            ((x, y) for y in range(len(layout)) for x in range(len(layout[0]))),
            key=lambda at: abs(at[0] - middle[1]) + abs(at[1] - middle[0]),
        )
        for x, y in places:  # the one nearest the middle, whose surroundings are most like the plaza's
            drawn.setdefault(layout[y][x], picture[y * side : (y + 2) * side, x * side : (x + 2) * side])
    if len(PIECES) > SIDE * SIDE or set(drawn) - {NONE} != set(range(len(PIECES))):
        ap.error("paving pieces must fit the atlas and each appear in a layout")
    mean = drawn[0][margin:-margin, margin:-margin].mean((0, 1))
    for piece in range(SIDE * SIDE):
        x0, y0 = left + piece % SIDE * size, top + piece // SIDE * size
        columns = np.arange(int(np.ceil(x0 - 0.5)), int(np.ceil(x0 + size - 0.5)))
        rows = np.arange(int(np.ceil(y0 - 0.5)), int(np.ceil(y0 + size - 0.5)))
        source = drawn.get(piece, drawn[0])
        per_pixel = side / (size * (1 - 2 * GUTTER))
        soft = np.stack([ndimage.gaussian_filter(c, per_pixel / 2.5) for c in np.moveaxis(source, 2, 0)], 2)

        def at(pixels: np.ndarray, start: float) -> np.ndarray:
            return (margin + (((pixels + 0.5 - start) / size - GUTTER) / (1 - 2 * GUTTER)) * side).astype(int)

        values = 128 + CONTRAST * (soft[at(rows, y0)][:, at(columns, x0)] - mean)
        atlas[rows[0] : rows[-1] + 1, columns[0] : columns[-1] + 1, :3] = np.clip(np.round(values), 0, 255)
    Image.fromarray(atlas).save(ATLAS)
    print(f"wrote {len(PIECES)} pieces into {ATLAS} ({ATLAS.stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    main()
