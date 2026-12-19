"""Dark passage inside a south-facing cliff recess. The terrain supplies the stone."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

# Seen from the south, left foot to right foot. Broad, broken planes leave
# headroom at the centre and extend a little way into the adjacent rock.
PROFILE = [
    (-0.65, 0.01),
    (-0.62, 0.30),
    (-0.69, 0.64),
    (-0.56, 1.04),
    (-0.31, 1.29),
    (0.14, 1.32),
    (0.48, 1.17),
    (0.66, 0.81),
    (0.60, 0.49),
    (0.69, 0.01),
]


def entrance():
    # The outline follows the slope. Set the shadow back into the cliff,
    # with a short floor leading into it and no separate frame.
    n = len(PROFILE)
    front = [(x, 0.45 * z - 0.36, z) for x, z in PROFILE]
    shadow = [(0.90 * x, 0.10 + 0.15 * z, 0.96 * z) for x, z in PROFILE]
    rear = [(x, 0.70, z - 0.05) for x, z in PROFILE]
    faces = [tuple(reversed(range(n))), tuple(range(2 * n, 3 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, j + n, i + n))
        faces.append((i + n, j + n, j + 2 * n, i + 2 * n))
    ob = kit.from_pydata("cave_entrance", shadow + front + rear, faces, kit.material("depth", "#191525", rough=1))
    ob.data.materials.append(kit.material("passage", "#211c30", rough=1))
    for p in ob.data.polygons[1:]:
        p.material_index = 1
    kit.smooth(ob, angle=55)
    kit.add_bevel(ob, 0.035, segments=2, angle=28, harden=False)
    return ob


def main():
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    kit.reset()
    kit.export([entrance()], "cave_entrance", out, blend)


main()
