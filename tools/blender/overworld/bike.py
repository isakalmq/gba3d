# The player's bike (Emerald's Mach Bike and Acro Bike), for the 3D layer: the player rides
# it, seated, while the game says they are on a bike. Built from code:
#
#   blender -b --factory-startup -P tools/blender/overworld/bike.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/overworld/bike.glb (then run `make godot` to import it);
# tools/blender/interior/preview.py renders it for review (use --outdoor). Conventions are
# in tools/blender/interior/README.md.
#
# Read off the player's bike sprites (graphics/object_events/pics/people/brendan/mach_bike.png
# and acro_bike.png, the side views): a red frame (#c54141, shaded #7b4141), black tyres with
# a navy edge (#102039, #293962) round light rims (#dee6ee), a dark saddle and handlebar. Both
# bikes are drawn alike there, so one model serves both.
#
# The client spins the wheels as the bike rolls and seats the rider on the saddle, so the
# GLB holds:
#   frame         the frame, fork, handlebar, saddle and cranks: one mesh
#   wheel_front   a wheel, its origin on its hub, spinning about its local X axis
#   wheel_back    the other
#   cranks        the cranks and chainring, turning about their local X axis
#   pedal_left, pedal_right   a pedal, its origin in its middle, carried round by the cranks
#   saddle        an empty on the top of the saddle, where the rider's hips go
#   grips         an empty between the handlebar's grips, where the rider's hands go
#
# Units are tiles. Origin: the middle of the tile at ground level, between the wheels; the
# front faces -Y (+Z in glTF, the way the characters face). The bike is about 0.95 long and
# 0.55 tall: a child's bike next to a 1.5-tile player, as the sprite has it.
import math
import os
import sys

import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
import kit  # noqa: E402

kit.reset()
out, blend = kit.cli(kit.OVERWORLD_OUT)

# -- dimensions (y forward is negative, z up) ------------------------------------------------
R = 0.175  # wheel radius to the outside of the tyre
TYRE = 0.032  # the tyre's tube radius
HUB_Y = 0.31  # hubs at y = -HUB_Y (front) and +HUB_Y (back)
BB = (0.03, 0.16)  # the bottom bracket (y, z), where the cranks turn
SEAT = (0.15, 0.40)  # the top of the seat tube
HEAD_TOP = (-0.21, 0.42)  # the head tube, top and bottom
HEAD_BOT = (-0.245, 0.31)
TUBE = 0.022  # frame tube radius
FORK_X = 0.04  # half the gap between the fork's (and stays') legs
BAR_Z = 0.52  # the handlebar's height
BAR_W = 0.17  # half its width

palette = kit.Palette(
    "bike",
    {"red": kit.painted_metal("#c54141"), "red_dark": kit.painted_metal("#7b4141"), "rim": kit.metal("#dee6ee")},
)
red, red_dark, rim = (palette[colour] for colour in ("red", "red_dark", "rim"))
black = kit.material("bike_black", "#102039", rough=0.7)
navy = kit.material("bike_navy", "#293962", rough=0.5)


def p(y, z, x=0.0):
    return (x, y, z)


frame = []
# the main triangle and the stays, in red
frame.append(kit.tube("top_tube", [p(*SEAT), p(*HEAD_TOP)], TUBE, red))
frame.append(kit.tube("down_tube", [p(*BB), p(*HEAD_BOT)], TUBE * 1.15, red))
frame.append(kit.tube("seat_tube", [p(*BB), p(SEAT[0], SEAT[1] + 0.01)], TUBE, red))
frame.append(kit.tube("head_tube", [p(*HEAD_BOT), p(*HEAD_TOP)], TUBE * 1.3, red))
for sx in (-1, 1):
    frame.append(
        kit.tube("chain_stay", [p(BB[0], BB[1], sx * 0.02), p(HUB_Y, R - TYRE, sx * FORK_X)], TUBE * 0.8, red_dark)
    )
    frame.append(
        kit.tube(
            "seat_stay",
            [p(SEAT[0] - 0.01, SEAT[1] - 0.04, sx * 0.015), p(HUB_Y, R - TYRE, sx * FORK_X)],
            TUBE * 0.75,
            red_dark,
        )
    )
    # the fork's legs, from the head tube down to the front hub
    frame.append(
        kit.tube(
            "fork",
            [
                p(HEAD_BOT[0], HEAD_BOT[1], sx * 0.02),
                p(-HUB_Y + 0.02, R + 0.02, sx * FORK_X),
                p(-HUB_Y, R - TYRE, sx * FORK_X),
            ],
            TUBE * 0.8,
            red,
        )
    )
# handlebar: a stem up from the head tube and a bar across with dark grips
stem_top = p(HEAD_TOP[0] - 0.015, BAR_Z)
frame.append(kit.tube("stem", [p(*HEAD_TOP), stem_top], TUBE * 0.9, navy))
frame.append(
    kit.tube(
        "bar",
        [
            p(stem_top[1] + 0.03, BAR_Z, -BAR_W),
            p(stem_top[1], BAR_Z, -0.05),
            p(stem_top[1], BAR_Z, 0.05),
            p(stem_top[1] + 0.03, BAR_Z, BAR_W),
        ],
        TUBE * 0.8,
        navy,
    )
)
for sx in (-1, 1):
    frame.append(
        kit.cylinder(
            "grip", 0.022, 0.07, loc=(sx * (BAR_W - 0.03), stem_top[1] + 0.028, BAR_Z), mat=black, segments=10, axis="X"
        )
    )
# saddle: a dark rounded wedge on a short post
frame.append(kit.tube("seat_post", [p(SEAT[0], SEAT[1]), p(SEAT[0] + 0.01, SEAT[1] + 0.035)], TUBE * 0.8, navy))
saddle = kit.box(
    "saddle_pad", (0.085, 0.16, 0.035), loc=(0, SEAT[0] + 0.005, SEAT[1] + 0.05), mat=navy, bevel=0.015, segments=2
)
frame.append(saddle)
frame = kit.join(frame, "frame")
kit.apply_transforms(frame)


# cranks, level fore and aft, and the pedals at their ends: a pedal stays level as they turn
CRANK = 0.075
cranks = [kit.cylinder("chainring", 0.045, 0.012, loc=(0.03, 0, 0), mat=red_dark, segments=16, axis="X")]
for sx, y in ((-1, CRANK), (1, -CRANK)):
    cranks.append(kit.tube("crank", [(sx * 0.035, 0, 0), (sx * 0.045, y, 0)], 0.012, navy))
cranks = kit.join(cranks, "cranks")
kit.apply_transforms(cranks)
cranks.location = p(*BB)
pedals = []
for name, x, y in (("pedal_right", -0.08, CRANK), ("pedal_left", 0.08, -CRANK)):
    pedal = kit.box(name, (0.07, 0.05, 0.014), mat=black)
    kit.apply_transforms(pedal)
    pedal.location = (x, BB[0] + y, BB[1])
    pedals.append(pedal)


def wheel(name, y):
    """A wheel at the origin (tyre, rim, hub and spokes), then moved to its hub at (0, y, R)."""
    parts = []
    circle = [(R - TYRE + TYRE * math.cos(a), TYRE * math.sin(a)) for a in (2 * math.pi * i / 10 for i in range(11))]
    parts.append(kit.lathe("tyre", circle, mat=black, segments=36, axis="X"))
    rim_r = R - 2 * TYRE + 0.004
    ring = [(rim_r + 0.012 * math.cos(a), 0.012 * math.sin(a)) for a in (2 * math.pi * i / 6 for i in range(7))]
    parts.append(kit.lathe("rim", ring, mat=rim, segments=36, axis="X"))
    parts.append(kit.cylinder("hub", 0.025, 0.09, mat=rim, segments=12, axis="X"))
    for i in range(6):
        a = 2 * math.pi * i / 6
        parts.append(
            kit.tube("spoke", [(0, 0, 0), (0, rim_r * math.cos(a), rim_r * math.sin(a))], 0.005, rim, segments=4)
        )
    ob = kit.join(parts, name)
    kit.apply_transforms(ob)
    ob.location = (0, y, R)
    return ob


front = wheel("wheel_front", -HUB_Y)
back = wheel("wheel_back", HUB_Y)


def empty(name, loc):
    ob = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    return ob


marks = [empty("saddle", (0, SEAT[0] + 0.005, SEAT[1] + 0.068)), empty("grips", (0, stem_top[1] + 0.03, BAR_Z))]
kit.export([frame, cranks, *pedals, front, back] + marks, "bike", out, blend)
