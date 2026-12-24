# The potted plants in Professor Birch's lab (LittlerootTown_ProfessorBirchsLab columns 2,
# 3 and 12), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/potted_plant.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/potted_plant.glb. Tested with Blender 4.5 LTS.
#
# The sprite (16 x 20 px): a spray of long pointed leaves, mid green (#52b542) with light
# (#8ce773) tops and dark outlines, fanning up and out of a round red-brown pot (#ad4239)
# with a few yellow glints on its rim. Here: a leafy houseplant (a dracaena-like rosette of
# broad arching blades) in a low glazed terracotta pot with a rolled rim and dark soil. Plain
# colours, no textures.
#
# Units are tiles. Origin: middle of the pot's foot at floor level. About 0.8 across and
# 0.6 high.
import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

OUT, BLEND = kit.cli()
kit.reset()

POT_R, POT_H = 0.21, 0.22

# one palette material, double-sided for the leaves (the pot is closed, so it doesn't mind)
PAL = kit.Palette(
    "potted_plant",
    {"pot": "#a8423a", "rim": "#c4573f", "soil": "#4a3a2c", "leaf": "#52b542", "leaf_light": "#7fd863"},
    rough=0.5,
    double_sided=True,
)
pot_m, rim_m, soil_m, leaf_m, leaf_light_m = (PAL[k] for k in ("pot", "rim", "soil", "leaf", "leaf_light"))

parts = []
# the pot: tapering in to its foot, a rolled rim, soil a little below the rim
parts.append(
    kit.lathe(
        "pot",
        [
            (0, 0),
            (POT_R * 0.72, 0),
            (POT_R * 0.76, 0.02),
            (POT_R * 0.95, POT_H - 0.05),
            (POT_R, POT_H - 0.04),
            (POT_R, POT_H - 0.01),
            (POT_R * 0.92, POT_H - 0.01),
            (POT_R * 0.9, POT_H - 0.04),
            (0, POT_H - 0.04),
        ],
        (0, 0, 0),
        pot_m,
        segments=28,
    )
)
rim = kit.lathe(
    "rim",
    [
        (POT_R * 0.92, POT_H - 0.045),
        (POT_R + 0.02, POT_H - 0.045),
        (POT_R + 0.028, POT_H - 0.02),
        (POT_R + 0.02, POT_H + 0.005),
        (POT_R * 0.92, POT_H + 0.005),
    ],
    (0, 0, 0),
    rim_m,
    segments=28,
)
kit.smooth(rim, 60)
parts.append(rim)
parts.append(kit.cylinder("soil", POT_R * 0.9, 0.01, (0, 0, POT_H - 0.035), soil_m, segments=24))
kit.smooth(parts[0], 50)


def leaf(name, yaw, rise, length, width, droop, mat):
    """A blade from the pot's middle: it rises at `rise` degrees, arches over and droops,
    widest a third of the way along, pointed at the tip, with a crease down the middle."""
    n = 10
    verts, faces = [], []
    ca, sa = math.cos(yaw), math.sin(yaw)
    for i in range(n + 1):
        t = i / n
        # the centre line in the leaf's own plane (out along u, up along z)
        u = length * sum(math.cos(math.radians(rise) - droop * (k / n) ** 2) for k in range(i)) / n
        z = POT_H - 0.03 + length * sum(math.sin(math.radians(rise) - droop * (k / n) ** 2) for k in range(i)) / n
        w = width * math.sin(math.pi / 2 * min(1.0, t * 3 + 0.15)) ** 0.6 * (1 - t) ** 0.7 if i < n else 0.0
        w = max(w, 0.004 if i < n else 0.0)
        crease = 0.012 * w / width
        # across the leaf: perpendicular to the yaw, in the horizontal plane
        for s in (-1, 0, 1):
            x = u * ca - s * w / 2 * sa
            y = u * sa + s * w / 2 * ca
            zz = z + (crease if s == 0 else 0.0)
            verts.append((x, y, zz))
    for i in range(n):
        a = i * 3
        faces.append((a, a + 1, a + 4, a + 3))
        faces.append((a + 1, a + 2, a + 5, a + 4))
    ob = kit.from_pydata(name, verts, faces, mat)
    kit.smooth(ob, 70)
    return ob


rng = random.Random(3)
# a bushy rosette: an outer ring of broad blades spreading low and wide, an inner ring
# standing up, and a few upright ones in the middle
for ring, (n, rise, length, width, droop) in enumerate(
    (
        (11, (28, 42), (0.44, 0.52), (0.15, 0.19), (70, 100)),
        (8, (50, 64), (0.42, 0.5), (0.14, 0.17), (60, 90)),
        (4, (72, 82), (0.38, 0.44), (0.12, 0.15), (50, 80)),
    )
):
    for i in range(n):
        yaw = 2 * math.pi * (i + 0.5 * ring) / n + rng.uniform(-0.12, 0.12)
        parts.append(
            leaf(
                f"leaf{ring}_{i}",
                yaw,
                rng.uniform(*rise),
                rng.uniform(*length),
                rng.uniform(*width),
                math.radians(rng.uniform(*droop)),
                leaf_light_m if rng.random() < 0.45 else leaf_m,
            )
        )

plant = kit.join(parts, "potted_plant")
sunlit.export([plant], "potted_plant", OUT, BLEND)
