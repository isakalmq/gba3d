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

    # A softly worn wishbone from the three thresholds. The northern trail
    # stays grassy and disappears before the Route 101 connection.
    a = x + rough
    b = z + 0.09 * noise(36) + 0.045 * grain + 0.035 * flecks
    across = np.abs(b - 10.65 + 0.072 * (a - 10) ** 2 + 0.12 * np.sin(2 * a))
    across = np.hypot(across, np.maximum(0, np.abs(a - 10) - 4.4))
    north = np.hypot(a - 10 - 0.26 * np.sin(b * 0.82), np.maximum(0, b - 10.4))
    south = np.hypot(a - 10.9 - 0.25 * np.sin(b), np.maximum(0, np.abs(b - 13.6) - 3.1))
    lab = np.hypot(np.maximum(0, np.abs(a - 9) - 1.46), b - 17.65 + 0.19 * (a - 8) ** 2)
    wear = np.minimum.reduce([across, north + ramp((11 - z) / 8) * 0.74, south + 0.17, lab])
    doors = np.minimum.reduce([np.hypot(x - u, z - v) for u, v in [(5.5, 9.2), (14.5, 9.2), (7.5, 17.2)]])
    dirt = np.maximum(0.59 * ramp((0.72 - wear) * 1.8), ramp((0.93 - doors + rough) * 2.7))
    dry = ramp((1.36 - wear) * 0.92)
    edge = np.minimum.reduce([x, 20 - x, 20 - z, np.maximum(z - 2, 2.3 - abs(x - 10))])
    shade = ramp((3.0 - edge + pools * 0.48 + rough) / 2.5)
    for u, v, w in [(4.5, 9, 2.5), (15.5, 9, 2.5), (6.5, 17, 3.5)]:
        dist = np.hypot(np.maximum(0, abs(x - u) - w), np.maximum(0, abs(z - v + 1.8) - 1.8))
        shade = np.maximum(shade, 0.88 * ramp((1.12 - dist + rough) * 0.96))
    light = noise(7) * 4 + pools * 5 + noise(58) * 3 + grain * 2.6 + flecks * 2.8
    lawn = np.array([158, 200, 165]) + light[..., None] * [0.82, 0.58, 0.46]
    lawn += dry[..., None] * [18, 3, -5]
    lawn -= shade[..., None] * [33, 30, 13]
    lawn += dirt[..., None] * [57, 2, -15]
    image = Image.fromarray(np.clip(lawn, 0, 255).astype("uint8"))
    draw = ImageDraw.Draw(image, "RGBA")
    # Short paired strokes, warm tips and tiny stones, clustered by the same fields.
    for _ in range(15000):
        i, j = brush.randrange(SIZE), brush.randrange(SIZE)
        if dirt[j, i] > 0.46:
            r = brush.uniform(0.6, 1.85)
            draw.ellipse((i - r, j, i + r, j + r), brush.choice(["#ac6b4236", "#fff6b346"]))
        elif grain[j, i] > -0.5:
            ink = brush.choice(["#edff9532", "#27794e24", "#feffa32b"])
            h = brush.randint(2, 6)
            draw.polygon([(i, j), (i - 3, j - h), (i + 2, j)], ink)
            draw.line((i + 2, j, i + 4, j - h + 1), ink, 2)
    image.save(TARGET)


if __name__ == "__main__":
    paint()
