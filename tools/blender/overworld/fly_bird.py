# The bird the player flies on (Emerald's Fly: one bird whatever Pokémon knows the move), for the
# 3D layer: it comes out to the player, the player gets on, and it flies off; after the warp it
# flies in and lands. Built from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/fly_bird.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/fly_bird.glb (then run `make godot` to import it);
# tools/blender/interior/preview.py renders it for review (use --outdoor). Conventions are
# in tools/blender/interior/README.md.
#
# Read off the GBA's bird (graphics/field_effects/pics/bird.png): a dark navy bird (#394a7b,
# shaded #293962) with a black outline, wings spread. Here it is a big, rounded, stylised bird
# a rider sits on, with a pale belly and beak so it reads in 3D.
#
# The client flaps the wings and seats the rider on its back, so the GLB holds:
#   body          body, head, beak, tail, eyes and feet: one mesh
#   wing_left     a wing, its origin on its shoulder, flapping about its local Y axis
#   wing_right    the other
#   saddle        an empty on its back, where the rider's hips go
#
# Units are tiles. Origin: under the body at ground level; the head faces -Y (+Z in glTF, the
# way the characters face). About 1.5 long, 2.4 across the wings and 1.0 tall.
import math
import os
import sys

import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)

navy = kit.material("bird_navy", "#394a7b", rough=0.55)
navy_dark = kit.material("bird_navy_dark", "#293962", rough=0.6)
deep = kit.material("bird_deep", "#182952", rough=0.6)
belly = kit.material("bird_belly", "#dee6ee", rough=0.7)
beak = kit.material("bird_beak", "#ffc594", rough=0.4)
black = kit.material("bird_black", "#102039", rough=0.3)
white = kit.material("bird_white", "#ffffff", rough=0.3)

BODY_Z = 0.62  # the body's centre height
parts = []
# body: a fat egg, longer than wide, with a pale belly under it
parts.append(kit.sphere("torso", 0.36, loc=(0, 0.02, BODY_Z), mat=navy, segments=24, rings=14, scale=(1.0, 1.55, 0.92)))
parts.append(
    kit.sphere("belly", 0.30, loc=(0, -0.08, BODY_Z - 0.1), mat=belly, segments=20, rings=12, scale=(0.95, 1.4, 0.8))
)
# neck and head forward and up, with a short pale beak and two eyes
parts.append(
    kit.sphere("neck", 0.2, loc=(0, -0.42, BODY_Z + 0.18), mat=navy, segments=16, rings=10, scale=(1, 1.1, 1.2))
)
HEAD = (0, -0.58, BODY_Z + 0.36)
parts.append(kit.sphere("head", 0.22, loc=HEAD, mat=navy, segments=20, rings=12))
parts.append(
    kit.cylinder(
        "beak", 0.075, 0.2, loc=(0, HEAD[1] - 0.26, HEAD[2] - 0.03), mat=beak, segments=12, radius2=0.005, axis="Y"
    )
)
for sx in (-1, 1):
    eye = (sx * 0.15, HEAD[1] - 0.12, HEAD[2] + 0.05)
    parts.append(kit.sphere("eye", 0.055, loc=eye, mat=white, segments=10, rings=6))
    parts.append(
        kit.sphere(
            "pupil", 0.032, loc=(eye[0] + sx * 0.02, eye[1] - 0.03, eye[2] + 0.005), mat=black, segments=8, rings=5
        )
    )
# a crest of three feathers on the head
for i, a in enumerate((-0.35, 0.0, 0.35)):
    parts.append(
        kit.tube(
            "crest",
            [(0, HEAD[1] + 0.05, HEAD[2] + 0.18), (math.sin(a) * 0.08, HEAD[1] + 0.2, HEAD[2] + 0.32 - abs(a) * 0.1)],
            0.03,
            navy_dark,
            segments=6,
        )
    )
# tail: a fan of dark feathers behind
for a in (-0.4, -0.13, 0.13, 0.4):
    parts.append(
        kit.box(
            "tail",
            (0.12, 0.42, 0.03),
            loc=(math.sin(a) * 0.17, 0.68 + 0.05 * math.cos(a), BODY_Z + 0.02),
            mat=navy_dark,
            bevel=0.012,
            segments=2,
        )
    )
    parts[-1].rotation_euler = (0.12, 0, -a)
# feet tucked under
for sx in (-1, 1):
    parts.append(
        kit.tube("leg", [(sx * 0.13, 0.05, BODY_Z - 0.26), (sx * 0.14, 0.12, BODY_Z - 0.42)], 0.03, beak, segments=6)
    )
body = kit.join(parts, "body")
kit.apply_transforms(body)

SHOULDER = (0.3, -0.08, BODY_Z + 0.12)


def wing(name, side):
    """A wing spread sideways from the origin (its shoulder), a long rounded blade in three
    shades with feathers at its tip, then moved to its shoulder on that side."""
    pieces = []
    pieces.append(kit.box("arm", (0.62, 0.42, 0.06), loc=(0.31, 0.02, 0), mat=navy, bevel=0.03, segments=2))
    pieces.append(kit.box("hand", (0.42, 0.34, 0.05), loc=(0.78, 0.06, 0.02), mat=navy_dark, bevel=0.025, segments=2))
    for i in range(4):
        pieces.append(
            kit.box(
                "primary",
                (0.32, 0.09, 0.03),
                loc=(1.1 + 0.03 * i, -0.06 + 0.09 * i, -0.012),
                mat=deep,
                bevel=0.012,
                segments=2,
            )
        )
        pieces[-1].rotation_euler = (0, 0, -0.18 * i)
    ob = kit.join(pieces, name)
    kit.apply_transforms(ob)
    if side < 0:
        ob.scale = (-1, 1, 1)
        kit.apply_transforms(ob)
    ob.location = (side * SHOULDER[0], SHOULDER[1], SHOULDER[2])
    return ob


left = wing("wing_left", -1)
right = wing("wing_right", 1)

saddle = bpy.data.objects.new("saddle", None)
bpy.context.scene.collection.objects.link(saddle)
saddle.location = (0, 0.12, BODY_Z + 0.31)
kit.export([body, left, right, saddle], "fly_bird", out, blend)
