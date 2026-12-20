"""Dark passage inside a south-facing cliff recess. The terrain supplies the stone."""

import os
import sys

import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

# Seen from the south, left foot to right foot. Broad, broken planes leave
# headroom at the centre and extend a little way into the adjacent rock.
PROFILE = [
    (-0.65, 0.01),
    (-0.62, 0.30),
    (-0.69, 0.64),
    (-0.56, 1.04),
    (-0.31, 1.38),
    (0.14, 1.43),
    (0.48, 1.24),
    (0.66, 0.81),
    (0.60, 0.49),
    (0.69, 0.01),
]


# Keep the deepest shadow shared. On the ash plateau the exposed facets
# and rubble pick up the grey-green tones of the surrounding cliff.
PALETTES = {
    "rock": ("#191525", "#302339", "#553849", "#925947", "#ce926a"),
    "ash": ("#191525", "#292638", "#4d4a4b", "#938b71", "#cdcda4"),
}


def passage_material(name):
    # A strip of colour from the cool back of the tunnel to sunlit stone.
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


def entrance(name):
    # Break the near wall into irregular planes. The shoulders catch more
    # daylight than the underside of the overhang. The floor slopes gently
    # into shade, with a clear path between the two shoulders.
    n = len(PROFILE)
    front = [(x, 0.46 * z - 0.36, z) for x, z in PROFILE]
    shadow = [(0.72 * x, 0.10 + 0.15 * z, 0.94 * z) for x, z in PROFILE]
    splits = (0.32, 0.52, 0.24, 0.43, 0.22, 0.18, 0.29, 0.55, 0.26, 0.49)
    facets = [
        (x * scale, y + (by - y) * split, z * 0.97)
        for (x, y, z), (_, by, _), split, scale in zip(
            front, shadow, splits, (0.90, 0.94, 0.87, 0.95, 0.89, 0.92, 0.96, 0.86, 0.95, 0.89)
        )
    ]
    rear = [(x, 0.53, 0.92 * z - 0.035) for x, z in PROFILE]
    faces = [tuple(reversed(range(n))), tuple(range(3 * n, 4 * n))]
    for row in range(3):
        for i in range(n):
            a = row * n + i
            b = row * n + (i + 1) % n
            faces.append((a, b, b + n, a + n))

    vertices = shadow + facets + front + rear
    inner = [0.69, 0.42, 0.55, 0.28, 0.11, 0.08, 0.17, 0.51, 0.38, 0.66]
    outer = [0.99, 0.86, 0.98, 0.78, 0.65, 0.55, 0.72, 0.92, 0.66, 0.98]
    light = [0] * n + inner + outer + [0.83, 0.72, 0.95, 0.92, 0.86, 0.82, 0.89, 0.88, 0.82, 0.96]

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
    kit.export([entrance(name) for name in PALETTES], "cave_entrance", out, blend)


main()
