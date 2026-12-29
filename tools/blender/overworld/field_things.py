"""The things the game puts on a map as objects of their own, like its people: they go when they are smashed
or picked up (the tree that is cut is cut_tree.py).

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/field_things.py \\
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all to godot/assets/overworld, or only --variant's:

  breakable_rock  (misc/breakable_rock.png) the rock Rock Smash breaks: four boulders grown together, the
                  highest at the back
  fossil          (misc/fossil.png) the fossil that the Mirage Tower leaves in the sand: a lump of dark rock
                  with a rolled-up shell in its side, a claw beside it and the tip of a horn on top
  birch_bag       (misc/birchs_bag.png) the leather bag Professor Birch drops on Route 101: two pockets side by
                  side over a wide one, dark seams, and a long strap that stands in a loop over it
  item_ball       (misc/item_ball.png) a Poké Ball with an item in it, ten pixels across. The game looks down on
                  it, so its band is drawn below the middle; it lies tipped back, its button to the player

Which sprite each is drawn for is data (godot/assets/characters/looks_bpee.json). The white spot on the ball
is light.

Units are tiles, the front faces -Y, and the origin is on the ground in the middle of the tile.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402
from mathutils import Vector  # noqa: E402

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

# the fossil's rock, what is in it, and the groove round the shell
FOSSIL_STONE, BONE = ("#a4955a", "#5c5630"), {"bone": "#f2b48e", "groove": "#7b4141"}
FOSSIL_BOULDERS = (
    (
        (0.02, 0.05),
        (0.44, 0.36, 0.62),
        (((-0.1, -0.7, 0.9), 0.80), ((0.9, -0.3, 0.6), 0.84), ((-0.9, -0.2, 0.7), 0.82)),
        0.0,
    ),
    ((0.12, -0.12), (0.32, 0.26, 0.40), (((0.2, -1, 0.7), 0.76), ((1, -0.4, 0.3), 0.90)), 0.3),
    ((-0.22, -0.08), (0.24, 0.24, 0.36), (((-0.4, -0.8, 0.8), 0.80),), 0.8),
)

BAG = {"leather": "#d98f6c", "seam": "#7b4141", "strap": "#f5bb8c"}
BALL = {"red": "#c4503c", "white": "#f4f4f8", "black": "#24222c", "button": "#a9a9c6"}
RADIUS, BAND = 0.31, 0.035  # the ball's radius, and half its band's width
TIPPED = math.radians(24)


def breakable_rock():
    model = kit.rock(BOULDERS, kit.stone("breakable_rock", *STONE))
    model.name = model.data.name = "breakable_rock"
    return model


def tapered(p, colour, points, segments=12):
    """A round horn along `points` of (x, y, z, radius)."""
    whole = [(Vector(q[:3]), q[3]) for q in points]
    rings = []
    for k, (at, r) in enumerate(whole):
        along = (whole[min(k + 1, len(whole) - 1)][0] - whole[max(k - 1, 0)][0]).normalized()
        across = along.cross(Vector((0.3, 1, 0.2))).normalized()
        up = along.cross(across)
        turns = [math.tau * i / segments for i in range(segments)]
        rings.append([tuple(at + r * (math.cos(t) * across + math.sin(t) * up)) for t in turns])
    ob = p.loft(colour, rings, 60)
    kit._fix_normals(ob)
    return ob


def fossil():
    stone = kit.rock(FOSSIL_BOULDERS, kit.stone("fossil", *FOSSIL_STONE))
    p = kit.Parts(kit.Palette("fossil_bone", BONE, rough=0.8))
    # the shell: a tube that thickens as it unrolls, lying against the rock's side and leaning back with it
    roll = []
    for k in range(43):
        a, t = math.radians(200 + 21 * k), k / 42
        r = 0.018 + 0.135 * t
        roll.append((r * math.cos(a), -0.035 * (1 - t), r * math.sin(a), 0.016 + 0.034 * t))
    shell = [tapered(p, "bone", roll)]
    shell.append(
        p.front("groove", [(0.15 * math.cos(a / 4), 0.15 * math.sin(a / 4)) for a in range(25)], (0, 0, 0), 0.05)
    )
    for ob in shell:
        ob.rotation_euler.x = math.radians(-42)
        ob.location = (0.16, -0.30, 0.285)
        kit.apply_transforms(ob)
    # a claw at the rock's foot, two bent fingers, and the horn on top
    tapered(
        p,
        "bone",
        [
            (-0.20, -0.20, 0.26, 0.055),
            (-0.31, -0.29, 0.25, 0.055),
            (-0.36, -0.36, 0.15, 0.038),
            (-0.33, -0.40, 0.05, 0.012),
        ],
    )
    tapered(
        p,
        "bone",
        [
            (-0.12, -0.24, 0.22, 0.045),
            (-0.17, -0.34, 0.20, 0.045),
            (-0.18, -0.40, 0.11, 0.030),
            (-0.14, -0.42, 0.04, 0.010),
        ],
    )
    tapered(
        p,
        "bone",
        [
            (-0.20, 0.08, 0.40, 0.095),
            (-0.26, 0.08, 0.55, 0.075),
            (-0.31, 0.08, 0.65, 0.045),
            (-0.34, 0.08, 0.70, 0.016),
        ],
    )
    return kit.join([stone, *p.take()], "fossil")


def birch_bag():
    p = kit.Parts(kit.Palette("birch_bag", BAG, rough=0.75))
    wide, deep, tall = 0.33, 0.17, 0.46

    def soft(colour, lo, hi, bevel):
        p.add(kit.box_minmax("soft", lo, hi, p.mat(colour), bevel, 3))

    soft("seam", (-wide, -deep, 0.0), (wide, deep, tall), 0.10)
    # its leather in panels that stand out between the seams: ahead, behind, on the sides and on top
    for y, out in ((-deep, -1), (deep, 1)):
        for x0, x1, z0, z1 in ((-0.27, -0.02, 0.25, 0.42), (0.02, 0.27, 0.25, 0.42), (-0.27, 0.27, 0.05, 0.21)):
            ys = sorted((y - out * 0.03, y + out * 0.028))
            soft("leather", (x0, ys[0], z0), (x1, ys[1], z1), 0.028)
    for x in (-wide, wide):
        soft("leather", (min(x * 0.93, x * 1.05), -0.11, 0.06), (max(x * 0.93, x * 1.05), 0.11, 0.40), 0.02)
    for y0, y1 in ((-0.125, -0.02), (0.02, 0.125)):
        soft("leather", (-0.27, y0, tall - 0.03), (0.27, y1, tall + 0.018), 0.02)
    # the strap, from one side over the bag to the other, leaning back
    loop = []
    for k in range(25):
        a = math.pi * (1 - k / 24)
        loop.append((0.355 * math.cos(a), 0.02 + 0.16 * math.sin(a), 0.34 + 0.40 * math.sin(a) ** 0.8))
    whole = [Vector(q) for q in loop]
    rings = []
    for k, at in enumerate(whole):
        along = (whole[min(k + 1, 24)] - whole[max(k - 1, 0)]).normalized()
        flat = along.cross(Vector((0, 1, 0))).normalized()  # a band: wide from front to back, thin across
        broad = flat.cross(along)
        corners = ((-1, -1), (-0.5, -1.25), (0.5, -1.25), (1, -1), (1, 1), (0.5, 1.25), (-0.5, 1.25), (-1, 1))
        rings.append([tuple(at + broad * 0.045 * u + flat * 0.011 * v) for u, v in corners])
    kit._fix_normals(p.loft("strap", rings, 50))
    for x in (loop[0][0], loop[-1][0]):  # and the tabs that hold its ends
        soft("seam", (x - 0.03, -0.055, 0.24), (x + 0.03, 0.075, 0.37), 0.018)
    bag = kit.join(p.take(), "birch_bag")
    kit.apply_transforms(bag)
    return bag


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


MODELS = {"breakable_rock": breakable_rock, "fossil": fossil, "birch_bag": birch_bag, "item_ball": item_ball}

if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS):
        kit.reset()
        kit.export([MODELS[name]()], name, out, blend)
