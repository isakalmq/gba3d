"""Bake the Littleroot lawn at 64 texels per tile. Run with Python, Pillow and numpy."""

from pathlib import Path
from random import Random

import numpy as np
from PIL import Image, ImageDraw

SIZE = 1280
TARGET = Path(__file__).resolve().parents[1] / "godot/assets/landscape/LITTLEROOT_TOWN.png"


def paint():
    rng = np.random.default_rng(42)
    brush = Random(23)

    def noise(n):
        field = rng.standard_normal((n, n), dtype=np.float32)
        return np.asarray(Image.fromarray(field).resize((SIZE, SIZE), Image.Resampling.BICUBIC))

    def ramp(v):
        t = np.clip(v, 0, 1)
        return t * t * (3 - 2 * t)

    z, x = np.mgrid[:SIZE, :SIZE].astype(np.float32) / 64
    flecks = noise(400)
    grain = noise(130)
    pools = noise(14)
    rough = 0.08 * grain + 0.04 * flecks + 0.10 * noise(35)

    edge = np.minimum.reduce([x, 20 - x, 20 - z, np.maximum(z - 2, 2.3 - abs(x - 10))])
    shade = ramp((3.0 - edge + pools * 0.48 + rough) / 2.5)
    for u, v, w in [(4.5, 9, 2.5), (15.5, 9, 2.5), (6.5, 17, 3.5)]:
        dist = np.hypot(np.maximum(0, abs(x - u) - w), np.maximum(0, abs(z - v + 1.8) - 1.8))
        shade = np.maximum(shade, 0.88 * ramp((1.12 - dist + rough) * 0.96))
    light = noise(7) * 4 + pools * 5 + noise(58) * 3 + grain * 2.6 + flecks * 2.8
    lawn = np.array([158, 200, 165]) + light[..., None] * [0.82, 0.58, 0.46]
    lawn -= shade[..., None] * [33, 30, 13]
    image = Image.fromarray(np.clip(lawn, 0, 255).astype("uint8"))
    draw = ImageDraw.Draw(image, "RGBA")
    # Short paired strokes and warm tips, clustered by the same fields.
    for _ in range(15000):
        i, j = brush.randrange(SIZE), brush.randrange(SIZE)
        if grain[j, i] > -0.5:
            ink = brush.choice(["#edff9532", "#27794e24", "#feffa32b"])
            h = brush.randint(2, 6)
            draw.polygon([(i, j), (i - 3, j - h), (i + 2, j)], ink)
            draw.line((i + 2, j, i + 4, j - h + 1), ink, 2)
    # Reveal the original ground at the three thresholds. Feather only outside
    # the doorstep tiles so the game still draws their irregular sand edges.
    mask = np.ones_like(x)
    for u, v in [(5.5, 9.5), (14.5, 9.5), (7.5, 17.5)]:
        distance = np.maximum(abs(x - u), abs(z - v))
        mask = np.minimum(mask, ramp((distance - 0.5) / 0.32))
    image.putalpha(Image.fromarray((mask * 255).astype("uint8")))
    image.save(TARGET)


if __name__ == "__main__":
    paint()
