"""Loose stones at the feet of a terrain-generated cave opening."""

import os
import sys

import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

# Keep the deepest shadow shared. On the ash plateau the exposed facets
# and rubble pick up the grey-green tones of the surrounding cliff.
PALETTES = {
    "rock": ("#191525", "#302339", "#553849", "#925947", "#ce926a"),
    "ash": ("#191525", "#292638", "#4d4a4b", "#938b71", "#cdcda4"),
}


def passage_material(name):
    # A strip of colour from shaded facets to sunlit stone.
    stops = [kit.rgb(c) for c in PALETTES[name]]
    image = bpy.data.images.new(f"cave_light_{name}", 4, 64, alpha=False)
    pixels = []
    for row in range(64):
        t = row * (len(stops) - 1) / 63
        i = min(int(t), len(stops) - 2)
        colour = [kit._inv_lin(a + (b - a) * (t - i)) / 255 for a, b in zip(stops[i], stops[i + 1])]
        pixels.extend([*colour, 1] * 4)
    image.pixels = pixels
    image.filepath_raw = os.path.join(kit._TMP, f"{image.name}.png")
    image.file_format = "PNG"
    image.save()
    return kit.material(f"passage_{name}", tex=image.filepath_raw, rough=1)


def rubble(name):
    vertices, faces, light = [], [], []

    # Fallen fragments interrupt the straight threshold at the two feet.
    # Keep the centre clear and sink their undersides into the ground.
    def fragment(x, y, width, depth, height):
        start = len(vertices)
        for u, v, h in [
            (-1, -0.5, 0),
            (0.45, -1, 0),
            (1, 0.3, 0),
            (-0.4, 1, 0),
            (-0.7, -0.15, 0.76),
            (0.21, -0.52, 0.60),
            (0.55, 0.22, 0.92),
            (-0.25, 0.55, 1),
        ]:
            vertices.append((x + width * u, y + depth * v, -0.018 + height * h))
        light.extend([0.41, 0.47, 0.37, 0.35, 0.83, 0.76, 0.96, 0.86])
        for face in [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]:
            faces.append(tuple(start + i for i in face))

    fragment(-0.65, -0.445, 0.17, 0.095, 0.23)
    fragment(-0.43, -0.50, 0.085, 0.075, 0.10)
    fragment(0.61, -0.44, 0.14, 0.078, 0.15)
    ob = kit.from_pydata(name, vertices, faces, passage_material(name))
    kit.smooth(ob, angle=48)
    uv = ob.data.uv_layers.new()
    for loop in ob.data.loops:
        uv.data[loop.index].uv = (0.5, 0.06 + 0.88 * light[loop.vertex_index])
    kit.add_bevel(ob, 0.022, segments=2, angle=30, harden=False)
    return ob


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    kit.export([rubble(name) for name in PALETTES], "cave_entrance", out, blend)


main()
