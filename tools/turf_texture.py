#!/usr/bin/env python3
"""Puts a texture of short grass into the alpha of the upper half of the ground's atlas, godot/assets/terrain/meadow.png,
where the 3D view's `turf` pattern reads it (ground.gdshaderinc).

    python3 tools/blender/interior/texgen.py $SCRATCH/turf.png "$PROMPT" --size 768x768 --tileable
    python3 tools/turf_texture.py $SCRATCH/turf.png

Only the blades' light and dark are kept, as grey around the middle: the colour is the ground class's own
(native/data/ground_looks.json). Broad light and dark patches are evened out, because they would show how the
texture repeats. The atlas's alpha is used rather than a texture of its own, as the water's shader, which draws
the ground too, has few texture units left in a browser.

The committed one came from Muse Image 2 with this prompt:

    Seamless tileable game ground texture of a thick, soft, freshly mown lawn, seen from above at a slight
    angle. Dense short grass all over: many small upright blades and little tufts in overlapping rows, evenly
    spread, no bare spots, no flowers, no stones, no leaves, no paths. Hand-painted, clean, stylised like a
    modern Nintendo game, soft edges. Only three close greens: mid green #41b483, lighter mint #73c5a4 on the
    blade tips, deeper green #18a46a between the blades. Flat even lighting, no big light or dark patches, no
    shadows, no vignette. The pattern fills the whole square.

Needs Pillow and numpy.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

ATLAS = Path(__file__).resolve().parents[1] / "godot/assets/terrain/meadow.png"
GUTTER = 0.03  # of the atlas on each side, where the grass goes on for mip filtering (turf() in the shader)
PATCH = 14  # pixels: light and dark broader than about this are evened out
CONTRAST = 0.17  # the blades' standard deviation in the alpha


def smooth(a: np.ndarray, radius: float) -> np.ndarray:
    """`a` blurred by a Gaussian as if it repeated."""
    y, x = (np.fft.fftfreq(n)[: n if i == 0 else n // 2 + 1] for i, n in enumerate(a.shape))
    keep = np.exp(-2 * (np.pi * radius) ** 2 * (y[:, None] ** 2 + x**2))
    return np.fft.irfft2(np.fft.rfft2(a) * keep, a.shape)


def blades(path: Path) -> np.ndarray:
    grey = np.asarray(Image.open(path).convert("RGB")).astype(np.float32) @ np.float32([0.3, 0.5, 0.2])
    fine = grey - smooth(grey, PATCH)
    fine /= np.sqrt(smooth(fine * fine, PATCH * 2)) + 1.0
    return np.clip(0.5 + CONTRAST * fine / fine.std(), 0.02, 1.0)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("texture", type=Path, help="a square picture of grass that repeats")
    args = ap.parse_args()
    atlas = Image.open(ATLAS).convert("RGBA")
    square = blades(args.texture)
    side = square.shape[0]
    # two of it side by side in the atlas's upper half, which is twice as wide as high
    width, height = atlas.width, atlas.width // 2
    u = ((np.arange(width) + 0.5) / width - GUTTER) / (1 - 2 * GUTTER) * 2
    v = ((np.arange(height) + 0.5) / height - GUTTER) / (1 - 2 * GUTTER)
    x, y = u * side - 0.5, v * side - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - x0, (y - y0)[:, None]
    rows = [
        square[(y0 + k) % side][:, x0 % side] * (1 - fx) + square[(y0 + k) % side][:, (x0 + 1) % side] * fx
        for k in (0, 1)
    ]
    alpha = rows[0] * (1 - fy) + rows[1] * fy
    pixels = np.array(atlas)
    pixels[:height, :, 3] = np.round(alpha * 255).astype(np.uint8)
    atlas = Image.fromarray(pixels)
    atlas.save(ATLAS)
    print(f"wrote {ATLAS} ({ATLAS.stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    main()
