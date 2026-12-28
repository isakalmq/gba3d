"""The things the game puts on a map as objects of their own, like its people: they go when they are cut,
smashed or picked up.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/field_things.py \\
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all to godot/assets/overworld, or only --variant's:

  cut_tree        (misc/cuttable_tree.png) the small tree Cut fells: a low wide crown of leaves in two storeys,
                  pale at the top and at the tips of the lower one, on a short trunk with its roots spread
  breakable_rock  (misc/breakable_rock.png) the rock Rock Smash breaks: four boulders grown together, the
                  highest at the back
  item_ball       (misc/item_ball.png) a Poké Ball with an item in it, ten pixels across. The game looks down on
                  it, so its band is drawn below the middle; it lies tipped back, its button to the player

Which sprite each is drawn for is data (godot/assets/characters/looks_bpee.json). The white spot on the ball
is light, and the dark green round the tree's foot its shadow.

Units are tiles, the front faces -Y, and the origin is on the ground in the middle of the tile.
"""

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "interior")]
import evergreen  # noqa: E402
import kit  # noqa: E402

# as evergreen.TIERS: height of the branches' foot, radius, drop to the tips, sprays, light at the tips
CROWN = ((0.82, 0.50, 0.33, 10, 0.60), (1.08, 0.42, 0.38, 9, 0.80))
LEAVES = ("#103900", "#285a00", "#417b00", "#5a9c00", "#73bd00", "#8ad01c")
BARK = ("#521000", "#6a2a20", "#7b4141", "#945a50")

STONE = ("#b4a462", "#5b5530")  # the rock's sunlit top and its sides
# as kit.rock's lumps
BOULDERS = (
    (
        (-0.05, 0.10),
        (0.36, 0.30, 0.74),
        (((-0.4, -0.5, 1.0), 0.80), ((0.8, -0.5, 0.7), 0.84), ((-1, 0.1, 0.4), 0.90)),
        0.0,
    ),
    (
        (0.20, -0.02),
        (0.29, 0.30, 0.56),
        (((0.3, -0.5, 1.0), 0.82), ((1, -0.3, 0.3), 0.90), ((-0.3, -1, 0.4), 0.86)),
        0.4,
    ),
    ((-0.20, -0.12), (0.29, 0.27, 0.45), (((-0.2, -0.4, 1.0), 0.82), ((-1, -0.5, 0.3), 0.90)), 0.9),
    ((0.05, -0.22), (0.28, 0.22, 0.33), (((0.1, -0.6, 1.0), 0.84), ((0.6, -1, 0.3), 0.90)), 0.2),
)

BALL = {"red": "#c4503c", "white": "#f4f4f8", "black": "#24222c", "button": "#a9a9c6"}
RADIUS, BAND = 0.31, 0.035  # the ball's radius, and half its band's width
TIPPED = math.radians(24)


def cut_tree():
    return evergreen.build("cut_tree", CROWN, blunt=0.3, trunk=1.15, mat=evergreen.material("cut_tree", LEAVES, BARK))


def breakable_rock():
    model = kit.rock(BOULDERS, kit.stone("breakable_rock", *STONE))
    model.name = model.data.name = "breakable_rock"
    return model


def item_ball():
    p = kit.Parts(kit.Palette("item_ball", BALL, rough=0.35))

    def zone(colour, low, high, r):
        """The part of a ball of radius `r` between two heights, closed."""
        a, b = math.asin(low / r), math.asin(high / r)
        steps = max(1, round((b - a) / 0.2))
        around = [
            (r * math.cos(a + (b - a) * k / steps), r * math.sin(a + (b - a) * k / steps)) for k in range(steps + 1)
        ]
        p.lathe(colour, [(0, low), *around, (0, high)], segments=28)

    zone("red", BAND, RADIUS * 0.9999, RADIUS)
    zone("white", -RADIUS * 0.9999, -BAND, RADIUS)
    zone("black", -BAND - 0.01, BAND + 0.01, RADIUS - 0.012)
    for colour, r, out in (("black", 0.115, 0.004), ("button", 0.075, 0.022)):
        disc = [(r * math.cos(math.tau * k / 20), r * math.sin(math.tau * k / 20)) for k in range(20)]
        p.front(colour, disc, (0, -RADIUS - out, 0), 0.08, 0.008)
    ball = kit.join(p.take(), "item_ball")
    kit.apply_transforms(ball)
    ball.rotation_euler.x = -TIPPED
    ball.location.z = RADIUS - 0.02
    kit.apply_transforms(ball)
    return ball


MODELS = {"cut_tree": cut_tree, "breakable_rock": breakable_rock, "item_ball": item_ball}

if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS):
        kit.reset()
        kit.export([MODELS[name]()], name, out, blend)
