"""The Pokémon that stand about outdoors: at the Day Care on Route 117, on other routes and in some rooms.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/route_pokemon.py \\
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes all to godot/assets/overworld, or only --variant's:

  pikachu          (pokemon/pikachu.png) a round body, long ears with black tips, red cheeks, a bolt of a tail
  azumarill        (pokemon/azumarill.png) one blue egg, white below with a bubbly edge, long pink ears and a
                   ball at the end of a thin black tail
  zigzagoon        (pokemon/enemy_zigzagoon.png) brown with cream zigzags, a dark mask and a bushy tail
  zigzagoon_olive  (pokemon/zigzagoon.png) the same, in the olive that most maps draw it in
  poochyena        (pokemon/poochyena.png) grey, its face and legs dark, with yellow eyes and a red nose

Which sprite each is drawn for is data (godot/assets/characters/looks_bpee.json). The sprites' darker rims
and lower halves are shade.

Units are tiles, the front faces -Y, and the origin is on the ground in the middle of the tile.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402
from mathutils import Vector  # noqa: E402
from skin import ball, both, limb, melt, on_skin, patch, stain  # noqa: E402

# the colours of each in the order `stain` needs: a patch lies next to the colour it is on
PIKACHU = {"red": "#e8604e", "yellow": "#f8c71c", "brown": "#8a5230", "black": "#1c1a20", "white": "#ffffff"}
AZUMARILL = {"white": "#f6f9ff", "blue": "#6fa9ea", "pink": "#ffa4b4", "black": "#17202c"}
ZIGZAGOON = {
    "zigzagoon": {"light": "#f7d8c0", "dark": "#a8674f", "mask": "#4a3f4c", "black": "#17151a", "white": "#ffffff"},
    "zigzagoon_olive": {
        "light": "#b9a968",
        "dark": "#7b7341",
        "mask": "#45431f",
        "black": "#17151a",
        "white": "#ffffff",
    },
}
POOCHYENA = {"grey": "#8d8796", "dark": "#3c4150", "red": "#c8443f", "yellow": "#ffc85a", "black": "#17151a"}


def spot(p, colour, at, size, turn=0.0):
    """An ellipsoid of its own colour, tipped forward by `turn`: an eye, a nose."""
    ob = ball(at, size, turn)
    kit.apply_transforms(ob)
    return p.add(p.palette.paint(ob, colour), 180)


def eyes(p, body, at, size, turn, layers):
    """A pair of eyes lying on the skin, seen at `at` (x, z) from ahead, of `layers` from the outside in: a colour
    and its size against the eye's own, with how far it is moved within it, across and up."""
    for s in (-1, 1):
        middle = on_skin(body, s * at[0], at[1])
        out = Vector((0, -math.cos(turn), -math.sin(turn)))
        for k, (colour, part, across, up) in enumerate(layers):
            shift = Vector((across * size[0], 0, up * size[2] * math.cos(turn)))
            shift.y = -shift.z * math.tan(turn)
            shape = (size[0] * part, size[1] * max(part, 0.6), size[2] * part)
            spot(p, colour, middle + shift + out * (0.5 * size[1] * k), shape, turn)


DARK = (("black", 1.0, 0.0, 0.0), ("white", 0.38, 0.25, 0.40))  # a dark eye with a bright spot


def pikachu(p):
    body = melt(
        p,
        "yellow",
        [
            ball((0, 0.03, 0.27), (0.235, 0.205, 0.26)),
            ball((0, -0.03, 0.64), (0.285, 0.245, 0.225)),
            ball((0, -0.12, 0.58), (0.21, 0.17, 0.13)),
            *both([(0.17, -0.06, 0.42, 0.06), (0.21, -0.17, 0.36, 0.055), (0.18, -0.22, 0.37, 0.04)]),
            *both([(0.12, 0.0, 0.08, 0.085), (0.14, -0.14, 0.045, 0.06)]),
            *both([(0.15, 0.02, 0.78, 0.08), (0.24, 0.05, 0.92, 0.075), (0.31, 0.08, 1.04, 0.055)]),
        ],
        5200,
    )

    def field(v):
        cheek = patch(0.072 - (Vector((abs(v.x), v.y, v.z)) - Vector((0.200, -0.200, 0.605))).length)
        stripes = max(0.045 - abs(v.z - z - 0.12 * v.x**2) for z in (0.24, 0.39)) if v.y > 0.05 and v.z < 0.5 else -1
        return 1.5 - cheek + patch(min(stripes, 0.17 - abs(v.x), v.y - 0.08), 0.05)

    stain(p, body, field)
    melt(p, "black", both([(0.285, 0.07, 0.99, 0.063), (0.345, 0.095, 1.085, 0.042), (0.375, 0.11, 1.13, 0.018)]), 500)
    eyes(p, body, (0.120, 0.715), (0.040, 0.020, 0.054), -0.5, DARK)
    spot(p, "black", on_skin(body, 0, 0.635), (0.020, 0.014, 0.013))
    mouth = [on_skin(body, 0.012 * k, 0.560 + 0.018 * abs(math.sin(math.pi * k / 5)) - 0.008) for k in range(-5, 6)]
    p.add(kit.tube("mouth", mouth, 0.007, p.mat("black"), 6))
    # the tail: a bolt, upright behind it, brown where it starts
    bolt = [(0.14, 0.10), (0.36, 0.22), (0.31, 0.36), (0.50, 0.42), (0.44, 0.60), (0.72, 0.78), (0.76, 0.52)]
    bolt += [(0.58, 0.45), (0.61, 0.31), (0.43, 0.25), (0.46, 0.13), (0.18, 0.03)]
    foot = [(0.14, 0.10), (0.33, 0.20), (0.41, 0.10), (0.18, 0.03)]
    for ob in (p.side("yellow", bolt, -0.028, 0.028, 0.018), p.side("brown", foot, -0.034, 0.034, 0.016)):
        ob.rotation_euler.z = 0.6  # turned to its right, so that its flat side shows from ahead too
        kit.apply_transforms(ob)


def azumarill(p):
    body = melt(
        p,
        "blue",
        [
            ball((0, 0, 0.40), (0.345, 0.305, 0.37)),
            ball((0, 0.0, 0.58), (0.29, 0.26, 0.22)),
            *both([(0.28, -0.03, 0.44, 0.075), (0.38, -0.08, 0.40, 0.065), (0.41, -0.09, 0.385, 0.05)]),
            *both([(0.14, -0.03, 0.07, 0.085), (0.15, -0.17, 0.045, 0.060)]),
            *both([(0.17, 0.02, 0.76, 0.06), (0.215, 0.03, 0.92, 0.078), (0.235, 0.04, 1.02, 0.055)]),
        ],
        5200,
        soft=20,
    )

    def field(v):
        # white up to a row of bubbles all round; its feet and arms are blue
        turn = math.atan2(v.x, -v.y)
        edge = 0.375 + 0.05 * abs(math.sin(turn * 5))
        body_only = min(v.z - 0.105, 0.36 - math.hypot(v.x, v.y))
        return 1.5 - patch(min(edge - v.z, body_only), 0.05)

    stain(p, body, field)
    for s in (-1, 1):
        ear = ball((s * 0.212, -0.034, 0.905), (0.040, 0.022, 0.085), -0.07)
        ear.rotation_euler.y = s * 0.24
        kit.apply_transforms(ear)
        p.add(p.palette.paint(ear, "pink"), 180)
    eyes(p, body, (0.125, 0.665), (0.038, 0.020, 0.052), -0.5, DARK)
    spot(p, "black", on_skin(body, 0, 0.600), (0.024, 0.014, 0.014))
    tail = [(0, 0.26, 0.20), (0, 0.33, 0.14), (0, 0.36, 0.24), (0, 0.42, 0.13), (0, 0.45, 0.22), (0, 0.50, 0.13)]
    p.add(kit.tube("tail", tail, 0.016, p.mat("black"), 8))
    spot(p, "blue", (0, 0.555, 0.105), (0.10, 0.10, 0.10))


def zigzagoon(p):
    body = melt(
        p,
        "dark",
        [
            ball((0, 0.10, 0.315), (0.215, 0.33, 0.195)),
            ball((0, -0.23, 0.395), (0.235, 0.205, 0.200)),
            ball((0, -0.405, 0.325), (0.095, 0.115, 0.075)),
            *both([(0.13, -0.14, 0.48, 0.075), (0.185, -0.13, 0.60, 0.045), (0.205, -0.12, 0.66, 0.014)]),
            *both([(0.12, -0.12, 0.18, 0.07), (0.13, -0.15, 0.05, 0.055)]),
            *both([(0.12, 0.30, 0.18, 0.075), (0.13, 0.30, 0.05, 0.055)]),
            # its cheeks and sides end in points
            *both([(0.17, -0.20, 0.34, 0.07), (0.27, -0.12, 0.32, 0.014)]),
            *both([(0.17, 0.02, 0.28, 0.07), (0.27, 0.12, 0.25, 0.014)]),
            *both([(0.17, 0.22, 0.28, 0.07), (0.26, 0.33, 0.25, 0.014)]),
            # and its tail in three
            *limb((0, 0.36, 0.38, 0.12), (0, 0.50, 0.47, 0.125), (0, 0.62, 0.62, 0.018)),
            *limb((0, 0.46, 0.44, 0.09), (0.10, 0.66, 0.50, 0.016)),
            *limb((0, 0.46, 0.44, 0.09), (-0.10, 0.66, 0.50, 0.016)),
        ],
        6000,
        soft=6,
    )

    def field(v):
        around = math.atan2(v.x, v.z - 0.30)
        saw = abs((around * 3.0 / math.pi) % 1.0 - 0.5) * 2  # 0 to 1 and back, six times round
        wave = (v.y + 0.10 * saw + 0.02) / 0.235
        light = 0.10 * math.sin(math.tau * wave) / math.pi + 0.012
        # its head is dark but for the ears' middles, and the feet are dark
        light = min(light, v.y + 0.07, v.z - 0.13)
        mask = 0.5 * (0.165 - math.hypot((abs(v.x) - 0.09) * 0.9, (v.z - 0.415) * 1.9)) if v.y < -0.27 else -1
        return 1.5 - patch(light, 0.05) + patch(mask, 0.05)

    stain(p, body, field)
    sight = (("white", 1.0, 0.0, 0.0), ("black", 0.74, 0.0, 0.05), ("white", 0.28, 0.2, 0.42))
    eyes(p, body, (0.105, 0.470), (0.052, 0.022, 0.052), -0.75, sight)
    spot(p, "black", (0, -0.512, 0.345), (0.040, 0.030, 0.028))


def poochyena(p):
    body = melt(
        p,
        "grey",
        [
            ball((0, 0.10, 0.31), (0.185, 0.27, 0.18)),
            ball((0, -0.18, 0.41), (0.225, 0.195, 0.200)),
            ball((0, -0.345, 0.34), (0.085, 0.11, 0.07)),
            *both([(0.12, -0.10, 0.52, 0.075), (0.165, -0.08, 0.64, 0.045), (0.180, -0.07, 0.71, 0.014)]),
            *both([(0.11, -0.10, 0.18, 0.065), (0.115, -0.13, 0.05, 0.052)]),
            *both([(0.11, 0.25, 0.18, 0.070), (0.115, 0.25, 0.05, 0.052)]),
            *both([(0.16, -0.12, 0.38, 0.07), (0.255, -0.03, 0.36, 0.014)]),
            # the fur on its back stands up, and so does its tail
            *limb((0, 0.02, 0.44, 0.075), (0, 0.12, 0.555, 0.014)),
            *limb((0, 0.16, 0.42, 0.075), (0, 0.26, 0.525, 0.014)),
            *limb((0, 0.30, 0.38, 0.090), (0, 0.41, 0.52, 0.085), (0, 0.46, 0.70, 0.016)),
            *limb((0, 0.40, 0.48, 0.070), (0, 0.55, 0.60, 0.014)),
        ],
        5200,
        soft=6,
    )

    def field(v):
        face = min(-0.20 - v.y + 0.5 * (0.36 - v.z), 0.54 - v.z) + 0.25 * max(0.0, 0.10 - abs(v.x))
        legs = 0.14 - v.z
        return 0.5 + patch(max(face, legs), 0.05)

    stain(p, body, field)
    eyes(p, body, (0.100, 0.485), (0.050, 0.020, 0.040), -0.75, (("yellow", 1.0, 0.0, 0.0), ("black", 0.5, 0.0, 0.0)))
    spot(p, "red", (0, -0.448, 0.360), (0.036, 0.028, 0.026))


MODELS = {
    "pikachu": (pikachu, PIKACHU),
    "azumarill": (azumarill, AZUMARILL),
    "zigzagoon": (zigzagoon, ZIGZAGOON["zigzagoon"]),
    "zigzagoon_olive": (zigzagoon, ZIGZAGOON["zigzagoon_olive"]),
    "poochyena": (poochyena, POOCHYENA),
}


if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS):
        kit.reset()
        make, colours = MODELS[name]
        p = kit.Parts(kit.Palette(name, colours, rough=0.55))
        make(p)
        kit.export([kit.join(p.take(), name)], name, out, blend)
