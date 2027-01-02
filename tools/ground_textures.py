#!/usr/bin/env python3
"""Puts a painted ground into its cell of the ground's atlas, godot/assets/terrain/meadow.png, where the
3D view's painted patterns read it (`painted` in ground.gdshaderinc).

    python3 tools/blender/interior/texgen.py $SCRATCH/ash.png "$PROMPT" --size 768x768 --tileable
    python3 tools/ground_textures.py ash $SCRATCH/ash.png

The atlas's lower half has four by two cells, each a picture that repeats every four tiles (the last one
holds the cobbles' pieces, tools/cobble_pieces.py). A cell keeps only what differs from the picture's mean,
around grey: the colour is the ground class's own (native/data/ground_looks.json). The atlas is used rather than textures of their own, as the water's shader,
which draws the ground too, has few texture units left in a browser.

To add a ground: a name at the end of CELLS, the same in GroundLook::Pattern (native/src/heights.hpp) and
parse_ground_looks, and a `pattern` in ground_looks.json.

The committed ones came from Muse Image 2. Each prompt ended with:

    Hand-painted, clean, stylised like a modern Nintendo game, soft edges. Flat even lighting, no big light
    or dark patches, no shadows across it, no vignette. Even in density everywhere, no focal point. The
    pattern fills the whole square.

and began with "Seamless tileable game ground texture":

    ash: , a close-up of settled volcanic ash seen straight from above. A smooth powdery olive-grey surface
        #acac8b, covered in large soft round flecks and shallow dimples, clearly visible: about sixteen
        across the picture and sixteen down, each about a fortieth of the picture wide, scattered evenly but
        not in rows. Two flecks in three are pale #cdcda4, one in three is brownish #948b73. No fine grain,
        no plants, no cracks, no large stones.
    loose_cobbles: of small rounded grey cobblestones set loosely in a green lawn, seen straight from above.
        About fourteen stones across the picture, each a smooth flattened pebble of similar size, close
        together in irregular clusters, with short mint-green grass showing in the gaps between them; about
        two thirds stone, one third grass. Stones in light greys #d5d5d5, #bdbdbd and #a4a4a4, grass #73c5a4.
        No soil, no flowers, no leaves.
    trodden_grass: of a pale worn path of very short trodden grass, seen from above. A smooth pale mint
        surface #a4d5c5 nearly everywhere, with many tiny short diagonal blades and flecks sparsely and
        evenly scattered over it, in soft green #73c5a4 and a few in yellow-green #b4ff83. Calm and low in
        contrast. No tall grass, no tufts, no stones, no soil, no flowers, no leaves.
    ripples: of desert sand with wind ripples, seen straight from above. About eight gently wavy ripple lines
        running horizontally from the left edge to the right edge, evenly spaced from top to bottom, each a
        soft low ridge with a pale crest. Smooth fine sand between them. Only three close colours: sand
        #decd83, pale crests #eee6a4, slightly darker troughs #d5b46a. Low in contrast. No stones, no plants,
        no footprints, no dunes.
    dug_soil: of freshly dug garden soil, seen straight from above. A smooth dark reddish brown surface
        #835a5a. Scattered evenly over it, small loose crumbs and clods of earth with darker hollows #6a4152
        beside them, and a few small pale crumbs #bd8b83. Calm and low in contrast. No plants, no stones, no
        rows or furrows, no cracks.
    dirt_path: of a sandy dirt path with tiny pebbles, seen straight from above. Smooth warm orange-tan earth
        #eeb47b, with chunky small flat pebbles in pale cream #ffdea4 and a few in slightly darker tan
        #dea46a, set flush in it, spread loosely and evenly with bare earth between them. Low in contrast. No
        plants, no big stones, no cracks, no ripples, no footprints.
        The picture repeated a small patch; that patch was laid out 9 x 10 times, for smaller pebbles.
    bed_soil (the berry beds, soil.gdshader): of loose, freshly dug garden soil, a close-up seen straight
        from above. Mauve-brown earth #9c7373 broken into soft crumbs and small rounded clods of uneven size,
        about sixteen across the picture, lit tops #b58a84, darker damp hollows #6f4b55 between them, and a
        few small pale crumbs #c9a299. No plants, no grass, no leaves, no cracks.

Needs Pillow and numpy.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from turf_texture import ATLAS, GUTTER, smooth

COLUMNS = 4  # cells across the atlas, whose lower half has two rows of them
COBBLE_CELL = 7  # reserved for the paving pieces in the last cell of the lower half
TILE = 48  # pixels a tile is drawn at, about, when its contrast is measured
TILES = 4  # that a picture covers (`tiles` in the shader)
# Each ground, in GroundLook::Pattern's order: its contrast (the standard deviation, 0-255, at TILE), the
# size in pixels of the light and dark patches to even out, which would show how it repeats (0: none), and how
# many times the picture fits across the cell (more: smaller grains)
CELLS = {
    "ash": (4.5, 40, 2),
    "loose_cobbles": (14.0, 0, 1),
    "trodden_grass": (5.0, 24, 1),
    "ripples": (4.0, 0, 1),
    "dug_soil": (4.0, 0, 1),
    "dirt_path": (3.2, 24, 1),
    "bed_soil": (4.5, 40, 3),
}


def detail(path: Path, contrast: float, patch: float, times: int) -> np.ndarray:
    """The picture's differences from its mean, on 0-255, with this contrast at the size it is seen."""
    image = Image.open(path).convert("RGB")
    if image.width != image.height:
        raise ValueError(f"{path} must be square")
    a = np.asarray(image).astype(np.float64)
    seen = np.asarray(image.resize((TILE * TILES // times,) * 2, Image.LANCZOS)).astype(np.float64)
    out = np.stack([c - (smooth(c, patch) if patch else c.mean()) for c in np.moveaxis(a, 2, 0)], 2)
    spread = seen.std((0, 1)).mean()
    if not spread:
        raise ValueError(f"{path} has no contrast at gameplay size")
    return out * contrast / spread


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ground", choices=CELLS)
    ap.add_argument("texture", type=Path, help="a square picture that repeats")
    args = ap.parse_args()
    if len(CELLS) > COBBLE_CELL:
        ap.error("painted grounds overlap the reserved cobble cell")
    atlas = np.array(Image.open(ATLAS).convert("RGBA"))
    width = atlas.shape[1]
    if atlas.shape[0] == width // 2:  # only the upper half yet
        atlas = np.concatenate([atlas, np.full_like(atlas, 128)])
    if atlas.shape[0] != width:
        ap.error("expected a square atlas or its upper half")
    square = detail(args.texture, *CELLS[args.ground])
    side = square.shape[0]
    times = CELLS[args.ground][2]
    index = list(CELLS).index(args.ground)
    left, top = (round(k * width / COLUMNS) for k in (index % COLUMNS, 2 + index // COLUMNS))
    right, bottom = (round((k + 1) * width / COLUMNS) for k in (index % COLUMNS, 2 + index // COLUMNS))

    def axis(first: int, last: int) -> np.ndarray:
        """Which row or column of the picture each of the cell's pixels shows, past its edge in the gutter."""
        cell = width / COLUMNS
        at = ((np.arange(first, last) + 0.5) / cell) % 1
        return ((at - GUTTER) / (1 - 2 * GUTTER) * times * side).astype(int) % side

    # average over about a pixel of the cell, or a sharp picture would glitter
    small = np.stack([smooth(c, times * side / (right - left) / 2) for c in np.moveaxis(square, 2, 0)], 2)
    cell = small[axis(top, bottom)][:, axis(left, right)]
    atlas[top:bottom, left:right, :3] = np.clip(np.round(128 + cell), 0, 255).astype(np.uint8)
    Image.fromarray(atlas).save(ATLAS)
    print(f"wrote {args.ground} into {ATLAS} ({ATLAS.stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    main()
