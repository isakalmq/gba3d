# The PokéNav, turning at the left of a phone call's window (DialogueBox), built from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/pokenav.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/pokenav.glb (then run `make godot` to import it).
#
# Read off graphics/pokenav/match_call/nav_icon.png, 8 pictures of it in a full turn: a closed
# orange shell shaped like a flat egg, 18 px wide, 12 px deep and 22 px tall with the grey knob
# on top. In front a red ring round a blue button sits in the middle, with a seam up from it to
# the knob and two red buttons below; on the back is a round lid with two slots.
#
# Units: the whole thing is one tall, centred on the origin, so it turns about its own middle.
# The front faces -Y (+Z in glTF).
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

out, blend = kit.cli(kit.OVERWORLD_OUT)
kit.reset()

PX = 1 / 22  # a pixel of the sprite
W, D, H = 9 * PX, 5.5 * PX, 9.5 * PX  # half the shell's width, depth and height
MID = -1.5 * PX  # the shell's middle: the knob takes the top

shell = kit.material("nav_shell", "#ffb452", rough=0.4)
seam = kit.material("nav_seam", "#ac6229", rough=0.6)
red = kit.material("nav_red", "#e8493c", rough=0.35)
blue = kit.material("nav_blue", "#4a4ae0", rough=0.25)
grey = kit.material("nav_grey", "#b4acac", rough=0.4)


def depth(x, z):
    """How far in front of the middle the shell's surface is at (x, z)."""
    return D * math.sqrt(max(0.0, 1 - (x / W) ** 2 - ((z - MID) / H) ** 2))


def line(points, side=-1, thick=0.011):
    """A seam along the shell through (x, z) points, on the front (side -1) or the back."""
    return kit.tube("seam", [(x, side * depth(x, z), z) for x, z in points], thick, seam, segments=8)


def circle(radius, z, steps=24):
    turn = [2 * math.pi * i / steps for i in range(steps + 1)]
    return [(radius * math.cos(a), z + radius * math.sin(a)) for a in turn]


def disc(name, radius, x, z, mat, out_by, side=-1):
    """A flat round button standing out of the shell by `out_by`."""
    y = side * (depth(x, z) + out_by / 2 - 0.02)
    return kit.cylinder(name, radius, out_by + 0.04, (x, y, z), mat, 28, axis="Y", bevel=0.01, bevel_segments=2)


parts = [kit.sphere("shell", 1.0, (0, 0, MID), shell, 40, 24, scale=(W, D, H))]
# the knob on top, on its collar
top = MID + H
parts.append(kit.cylinder("collar", 2.9 * PX, 1.4 * PX, (0, 0, top - 0.9 * PX), seam, 24, bevel=0.01))
parts.append(kit.cylinder("knob", 2.4 * PX, 4 * PX, (0, 0, top + 0.6 * PX), grey, 24, bevel=0.03))
# the front: the ring and its button, the seam up to the knob and the lid's edge across
parts.append(disc("ring", 3.1 * PX, 0, MID, red, 0.035))
parts.append(disc("button", 1.5 * PX, 0, MID, blue, 0.06))
parts.append(line([(0, MID + z * PX) for z in (3, 4, 5, 6, 7, 8)]))
for sx in (-1, 1):
    parts.append(line([(sx * x * PX, MID + z * PX) for x, z in ((3, 0), (4.5, 0.3), (6, 1.4), (6.8, 3), (6.6, 4.8))]))
    parts.append(disc("key", 1.35 * PX, sx * 4.4 * PX, MID - 4.6 * PX, red, 0.035))
parts.append(line([(x * PX, MID - 6.6 * PX + 0.02 * abs(x)) for x in (-2.5, -1.2, 0, 1.2, 2.5)]))
# the back: a round lid with two slots, and the seam above it
parts.append(line(circle(3.8 * PX, MID - 2 * PX), side=1))
for sx in (-1, 1):
    parts.append(line([(sx * PX, MID - z * PX) for z in (1.2, 2, 2.8)], side=1, thick=0.016))
parts.append(line([(x * PX, MID + 4.6 * PX) for x in (-6, -4, -2, 0, 2, 4, 6)], side=1))

nav = kit.join(parts, "pokenav")
kit.apply_transforms(nav)
kit.export([nav], "pokenav", out, blend)
