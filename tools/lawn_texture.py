"""Bake Littleroot's lawn into the grass RGB cell of the shared terrain atlas.

Run with Python, Pillow and numpy. The shader repeats the inner 94% of the
cell over 13 tiles, keeping about 64 texels per tile. The alpha stores turf.
"""

from pathlib import Path
from random import Random

import numpy as np
from PIL import Image, ImageDraw

ATLAS = Path(__file__).resolve().parents[1] / "godot/assets/terrain/meadow.png"


def paint(size: int) -> Image.Image:
    rng = np.random.default_rng(42)
    brush = Random(23)

    def noise(n):
        field = rng.standard_normal((n, n), dtype=np.float32)
        # Wrap the interpolation neighbourhood to keep even the broad patches seamless.
        padded = Image.fromarray(np.pad(field, 2, mode="wrap"))
        return np.asarray(padded.resize((size, size), Image.Resampling.BICUBIC, box=(2, 2, n + 2, n + 2)))

    flecks = noise(round(size / 3.2))
    grain = noise(round(size / 9.85))
    pools = noise(round(size / 91))
    light = noise(round(size / 183)) * 4 + pools * 5 + noise(round(size / 22)) * 3 + grain * 2.6 + flecks * 2.8
    lawn = np.array([158, 200, 165]) + light[..., None] * [0.82, 0.58, 0.46]
    image = Image.fromarray(np.clip(lawn, 0, 255).astype("uint8"))
    draw = ImageDraw.Draw(image, "RGBA")
    # Short paired strokes and warm tips, clustered by the same fields.
    for _ in range(round(37.5 * (size / 64) ** 2)):
        i, j = brush.randrange(size), brush.randrange(size)
        if grain[j, i] > -0.5:
            ink = brush.choice(["#edff9532", "#27794e24", "#feffa32b"])
            h = brush.randint(2, 6)
            # Continue strokes that straddle the join.
            xs = [i, i + size] if i < 3 else [i, i - size] if i + 5 >= size else [i]
            for x in xs:
                for y in [j, j + size] if j < h else [j]:
                    draw.polygon([(x, y), (x - 3, y - h), (x + 2, y)], ink)
                    draw.line((x + 2, y, x + 4, y - h + 1), ink, 2)
    return image


if __name__ == "__main__":
    pixels = np.array(Image.open(ATLAS).convert("RGBA"))
    side = pixels.shape[0] // 2
    gutter = round(0.03 * side)
    lawn = np.asarray(paint(side - 2 * gutter))
    pixels[:side, :side, :3] = np.pad(lawn, ((gutter, gutter), (gutter, gutter), (0, 0)), mode="wrap")
    Image.fromarray(pixels).save(ATLAS)
