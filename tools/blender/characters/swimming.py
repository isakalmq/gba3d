"""Swimmers: what shows above the water, and the foam round them.

The game's sea is opaque and it only draws a swimmer's head and arms, so nothing is built
further down. The model's origin is on the surface of the water (generate.main).
"""

import math

from gear import TORSO
from props import ring_part
from shapes import Part, Surface, angles, smooth_normals
from wardrobe import arm_parts

# The surface of the water on the body, in the rig's units before re-proportioning.
WATERLINE = 1.60


def swimmer_parts(recipe, build):
    body, top = recipe.get("build", "teen"), recipe.get("top", {})
    width, depth = (0.45, 0.30) if body == "adult" else (0.375, 0.28)
    neck = 0.210
    suit = top.get("style") == "swimsuit"
    torso = Part(TORSO, "Skin")
    profile = [
        (WATERLINE - 0.09, width * 0.90, depth * 0.94),
        (WATERLINE - 0.03, width * 0.97, depth),
        (1.715, width * 0.985, depth * 1.03),
        (1.725, width * 0.985, depth * 1.03),
        (1.80, width * 0.96, depth),
        (1.91, width * 0.84, depth * 0.88),
        (1.965, width * 0.62, depth * 0.76),
        (1.985, neck * 1.05, neck * 1.05),
        (2.12, neck * 1.20, neck * 1.18),
    ]
    torso.loft(profile, 20, mats=["Shirt"] * 2 + ["Skin"] * 6 if suit else None)
    parts = [torso]
    if suit:
        cloth = Surface(torso)
        for s in (-1, 1):
            line = [cloth.hit((s * x, 0.02, z), (0, -1, 0)) for x, z in ((0.20, 1.69), (0.19, 1.76), (0.17, 1.84))]
            line += [cloth.hit((s * 0.17, 0.02, 1.80), (0, y, 1)) for y in (-0.6, 0, 0.6)]
            line += [cloth.hit((s * x, 0.02, z), (0, 1, 0)) for x, z in ((0.17, 1.84), (0.19, 1.76), (0.20, 1.69))]
            strap = Part(TORSO, "Shirt")
            strap.ribbon(smooth_normals(line), 0.075, 0.018)
            parts.append(strap)
    if recipe.get("ring"):
        parts += ring_part(WATERLINE + 0.08, recipe.get("ring_stripes"), bones=TORSO)
        width, depth = 0.56, 0.44
    for s, side in ((1, "L"), (-1, "R")):
        parts += arm_parts(s, side, "none", None, body, top, None)
    return parts + [foam_part(width, depth)]


def foam_part(width, depth):
    """A lumpy ring of foam that floats on the water while the swimmer moves in it."""
    foam = Part(["Bone"], "Foam")
    rows = []
    for a in angles(40):
        lump = 0.5 + 0.28 * math.cos(7 * a + 0.6) + 0.22 * math.cos(11 * a)
        inner, outer = 0.90, 1.42 + 0.22 * lump
        # Reach round the hands in front.
        front = 0.20 * max(0, math.cos(a))
        row = []
        for t, z in ((0, -0.05), (0, 0.045), (0.25, 0.075), (0.6, 0.065), (0.9, 0.03), (1, -0.01), (0.9, -0.05)):
            r = inner + (outer - inner) * t
            y = -(depth * r + (front + 0.09) * t) * math.cos(a)
            row.append(((width * r + 0.05 * t) * math.sin(a), 0.02 + y, WATERLINE + z * (0.8 + 0.4 * lump)))
        rows.append(row)
    foam.surface(rows, cyclic=True)
    return foam
