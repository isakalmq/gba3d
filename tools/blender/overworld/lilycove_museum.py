"""The Lilycove Museum: a white-roofed hall with a second storey and a porch, and its flight of steps.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/lilycove_museum.py \
        [-- OUTDIR] [--variant NAME] [--blend FILE]

writes both to godot/assets/overworld, or only --variant's:

  lilycove_museum        the hall
  lilycove_museum_steps  the steps up to its terrace, two tiles long: a mesh for the `upper` one and
                         one for the `lower`

Read off the Lilycove tileset (0x200-0x21f and 0x260-0x281, ten tiles by seven; the steps 0x219-0x224),
whose sun stands in the north west. The roofs are flat: inside the white rim lies a shadow along its upper
and left side, so the field is sunk, and its rings have none, so they are painted. The yellow blocks on the
rim's corners have a darker front and stand up. The yellow pillars have shadows on both sides and stand
out of the wall; the dark lines across them are joints. Below the windows a ledge stands out,
pale on top, and throws a shadow on the foot of the wall, which is set back, with small sunk openings
between its blocks. The porch's roof slopes to the front. Its dark dashes come back as pale ones on the
floor below, so they are slots that let the light through.

Units are tiles and the front faces -Y. The hall's origin is the middle of the footprint's width,
1.5 tiles north of its south edge. The steps' are the middle of each one's own row, on the lower ground.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402

COLOURS = {
    "white": "#f4f3f6",
    "rose": "#ddd3dc",
    "roof": "#eeebf1",
    "blue": "#7394d5",
    "pale": "#acbdf6",
    "light": "#cdd5ee",
    "navy": "#414a6a",
    "slate": "#5b6080",
    "yellow": "#dede7b",
    "cap": "#f2e78c",
    "olive": "#a9a865",
    "step": "#f2f2f4",
    "riser": "#8a8a94",
}
SOUTH = -1.5  # the footprint's south edge
HALF, FRONT, BACK = 4.86, SOUTH + 0.46, SOUTH + 3.12  # the lower storey's walls
UPPER = (2.36, SOUTH + 0.86, SOUTH + 3.02)  # and the upper one's: half its width, its front and back
LEDGE = (1.02, 1.32, 0.3)  # the ledge's height, bottom and top, and how far it stands out
EAVES = (3.72, 5.12)  # the tops of the two roofs' rims
RIM, SUNK = 0.24, 0.1  # the rim's width, and how deep the field lies in it
FASCIA = 0.44  # the rim's height
PILLARS, WINDOWS = (1.75, 3.25, 4.62), (2.5, 3.98)  # from the middle, on either side
HIGH_PILLARS, HIGH_WINDOWS = (-2.2, -0.75, 0.75, 2.2), (-1.475, 0.0, 1.475)
WAY_IN = (1.0, 2.2)  # half its width, and its height
PORCH = (1.5, SOUTH - 0.04, 2.42, 3.1)  # half its width, its front, and its roof's height there and at the wall
PAINT = 0.008


def hall(p):
    x, y0, y1 = HALF, FRONT, BACK
    top = EAVES[0] - FASCIA + 0.02
    p.shell = p.box("pale", (-x, y0, LEDGE[0]), (x, y1, top))
    foot = p.box("slate", (-x, y0, 0), (x, y1, LEDGE[0]))
    w, tall = WAY_IN
    for ob in (p.shell, foot):
        kit.cut(ob, (-w, y0 - 0.5, -0.2), (w, SOUTH + 2.1, tall), p.mat("inside"))
    p.box("inside", (-w, y0, 0), (w, SOUTH + 2.1, 0.02))
    out = LEDGE[2]
    for a, b in ((-x - out, -w - 0.4), (w + 0.4, x + out)):
        p.box("light", (a, y0 - out, LEDGE[1] - 0.05), (b, y0 + 0.05, LEDGE[1]), 0.015)
        p.box("blue", (a, y0 - out + 0.01, LEDGE[0]), (b, y0 + 0.05, LEDGE[1] - 0.04))
    for s in (-1, 1):
        a, b = sorted((s * (x - 0.05), s * (x + 0.12)))
        p.box("light", (a, y0, LEDGE[1] - 0.05), (b, y1, LEDGE[1]), 0.015)
        p.box("blue", (a, y0, LEDGE[0]), (b, y1, LEDGE[1] - 0.04))
    p.box("blue", (-x, y1 - 0.05, LEDGE[0]), (x, y1 + 0.12, LEDGE[1]), 0.015)
    footing(p)
    for s in (-1, 1):
        for u in WINDOWS:
            window(p, s * u, y0, 1.72, 0.92)
        for u in PILLARS:
            pillar(p, s * u, y0, LEDGE[1], 2.84)
        a, b = sorted((s * (w + 0.4), s * (x + PAINT)))
        p.box("blue", (a, y0 - PAINT, LEDGE[1]), (b, y0 + 0.02, 1.56))
    # the band under the roof: yellow blocks, with a small dark opening after every other one
    z0, z1 = 2.98, 3.2
    p.box("pale", (-x - 0.05, y0 - 0.08, z0 - 0.16), (x + 0.05, y1 + 0.05, z0 - 0.02), 0.012)
    count = round(2 * x / 0.25)
    for i in range(count):
        u = -x + 2 * x * (i + 0.5) / count
        if abs(u) < PORCH[0] - 0.1:
            continue
        if i % 2:
            p.box("yellow", (u - 0.07, y0 - 0.05, z0), (u + 0.07, y0 + 0.02, z1))
        elif i % 4:
            p.box("navy", (u - 0.06, y0 - PAINT, z0 + 0.02), (u + 0.06, y0 + 0.02, z1 - 0.02))
    roof(p, x + 0.12, y0 - 0.16, y1 + 0.12, EAVES[0])


def footing(p):
    """The blocks along the wall's foot, and the framed openings between them."""
    y = FRONT
    marks = []
    for s in (-1, 1):
        for i in range(7):
            u = s * (1.62 + 0.5 * i)
            p.box("pale", (u - 0.15, y - 0.12, 0), (u + 0.15, y + 0.02, 0.82), 0.015)
            v = u + s * 0.25
            if i < 6:
                p.box("navy", (v - 0.11, y - 0.03, 0.08), (v + 0.11, y + 0.02, 0.7))
                marks.append(
                    [
                        (v + a, y - 0.03 - PAINT, z)
                        for a, z in ((-0.06, 0.18), (0.06, 0.18), (0.06, 0.58), (-0.06, 0.58))
                    ]
                )
    p.paint("blue", marks)
    for s in (-1, 1):
        a, b = sorted((s * (HALF - 0.05), s * (HALF + 0.04)))
        p.box("pale", (a, y - 0.06, 0), (b, BACK, 0.82), 0.015)
    p.box("pale", (-HALF, BACK - 0.05, 0), (HALF, BACK + 0.04, 0.82), 0.015)


def window(p, x, y, z, tall, trim=None):
    """Two panes in a dark frame, set back into the wall."""
    w = 0.74
    if trim:
        out = [
            (x - w / 2 - 0.07, z - 0.08),
            (x + w / 2 + 0.07, z - 0.08),
            (x + w / 2 + 0.07, z + tall),
            (x - w / 2 - 0.07, z + tall),
        ]
        solids = [p.front(trim, out, (0, y - 0.03, 0), 0.08), p.shell]
    else:
        solids = [p.shell]
    p.recess(solids, "navy", kit.rounded_rect(w, tall, 0.01, 1), (x, y, z + tall / 2), 0.14)
    p.box("glass", (x - w / 2, y + 0.1, z), (x + w / 2, y + 0.15, z + tall))
    front, back = y + 0.04, y + 0.12
    for a, b in ((-w / 2, -w / 2 + 0.06), (w / 2 - 0.06, w / 2), (-0.05, 0.05)):
        p.box("navy", (x + a, front, z), (x + b, back, z + tall))
    for a, b in ((z, z + 0.06), (z + tall - 0.06, z + tall), (z + tall * 0.62, z + tall * 0.62 + 0.06)):
        p.box("navy", (x - w / 2 + 0.01, front + 0.004, a), (x + w / 2 - 0.01, back, b))


def pillar(p, x, y, z0, z1):
    """A square pillar of three blocks, the joints between them dark."""
    w, out, gap = 0.21, 0.14, 0.035
    p.box("olive", (x - w + 0.02, y - out + 0.02, z0), (x + w - 0.02, y + 0.02, z1))
    a, b = z0 + (z1 - z0) * 0.3, z0 + (z1 - z0) * 0.8
    for low, high in ((z0, a), (a + gap, b), (b + gap, z1)):
        p.box("yellow", (x - w, y - out, low), (x + w, y + 0.02, high), 0.02)


def roof(p, half, y0, y1, top):
    """A flat roof: a sunk field with painted rings, a white rim, and a yellow block on each corner."""
    low = top - FASCIA
    p.box("navy", (-half + 0.06, y0 + 0.06, low - 0.03), (half - 0.06, y1 - 0.06, low + 0.05))
    p.box("blue", (-half + 0.03, y0 + 0.03, low), (half - 0.03, y1 - 0.03, low + 0.2))
    field = top - SUNK
    p.box("roof", (-half + 0.1, y0 + 0.1, low + 0.1), (half - 0.1, y1 - 0.1, field))
    for lo, hi in (
        ((-half, y0), (half, y0 + RIM)),
        ((-half, y1 - RIM), (half, y1)),
        ((-half, y0 + RIM - 0.02), (-half + RIM, y1 - RIM + 0.02)),
        ((half - RIM, y0 + RIM - 0.02), (half, y1 - RIM + 0.02)),
    ):
        p.box("white", (*lo, low + 0.17), (*hi, top), 0.025)
    inset, line = RIM * 0.62, 0.05
    marks = []
    for a, b, c, d in (
        (-half + RIM, half - RIM, y0 + inset - line, y0 + inset),
        (-half + RIM, half - RIM, y1 - RIM + inset - line, y1 - RIM + inset),
        (-half + inset - line, -half + inset, y0 + RIM, y1 - RIM),
        (half - RIM + inset - line, half - RIM + inset, y0 + RIM, y1 - RIM),
    ):
        marks.append([(a, c, top + PAINT), (b, c, top + PAINT), (b, d, top + PAINT), (a, d, top + PAINT)])
    p.paint("rose", marks)
    for s in (-1, 1):
        for y in (y0 + RIM / 2, y1 - RIM / 2):
            cap(p, s * (half - RIM / 2), y, low + 0.16, top + 0.06)
    return field


def cap(p, x, y, z0, z1):
    r = RIM / 2 + 0.02
    p.box("cap", (x - r, y - r, z0), (x + r, y + r, z1), 0.02)
    p.paint(
        "olive",
        [[(x + a, y + b, z1 + PAINT) for a, b in ((-0.06, -0.025), (0.06, -0.025), (0.06, 0.025), (-0.06, 0.025))]],
    )


def rings(p, boxes, hidden=None):
    """The painted rings, half a tile apart in rows that are shifted against each other."""
    marks = []
    turns = [math.pi * (k + 0.5) / 4 for k in range(8)]
    for x0, x1, y0, y1, z in boxes:
        rows, columns = int((y1 - y0) / 0.25), int((x1 - x0) / 0.5) + 1
        for j in range(rows):
            for i in range(-columns, columns + 1):
                x, y = (x0 + x1) / 2 + 0.5 * i + 0.25 * (j % 2), y0 + (y1 - y0) * (j + 0.5) / rows
                if not (x0 + 0.13 < x < x1 - 0.13):
                    continue
                for a, b in zip(turns, turns[1:] + turns[:1]):
                    at = ((0.06, a), (0.125, a), (0.125, b), (0.06, b))
                    marks.append([(x + r * math.cos(t), y + r * math.sin(t), z + PAINT) for r, t in at])
    p.paint("rose", marks)


def storey(p):
    """The upper hall, standing on the lower one's roof."""
    x, y0, y1 = UPPER
    foot = EAVES[0] - SUNK - 0.02
    top = EAVES[1] - FASCIA + 0.02
    p.shell = p.box("pale", (-x, y0, foot), (x, y1, top))
    for u in HIGH_WINDOWS:
        window(p, u, y0, foot + 0.42, 0.6, "yellow")
    p.box("blue", (-x - PAINT, y0 - PAINT, foot), (x + PAINT, y0 + 0.02, foot + 0.26))
    for u in HIGH_PILLARS:
        pillar(p, u, y0, foot, top)
        pillar_back = kit.box_minmax(
            "pillar", (u - 0.21, y1 - 0.02, foot), (u + 0.21, y1 + 0.1, top), p.mat("yellow"), 0.02, 1
        )
        p.add(pillar_back)
    roof(p, x + 0.2, y0 - 0.24, y1 + 0.2, EAVES[1])
    # the paint on the fields: what the upper hall leaves of the lower one, and its own
    low, high = EAVES[0] - SUNK, EAVES[1] - SUNK
    inner = RIM + 0.04
    edge, a, b = HALF + 0.12 - inner, FRONT - 0.16 + inner, BACK + 0.12 - inner
    boxes = [(s0, s1, a, b, low) for s0, s1 in ((-edge, -x - 0.1), (x + 0.1, edge))]
    boxes.append((-x - 0.2 + inner, x + 0.2 - inner, y0 - 0.24 + inner, y1 + 0.2 - inner, high))
    rings(p, boxes)


def porch(p):
    half, front, low, high = PORCH
    w, _ = WAY_IN
    back = FRONT + 0.02
    # the floor under it, with the light that falls through the slots, and the wall on either side
    p.box("light", (-w, SOUTH, 0), (w, SOUTH + 1.05, 0.025))
    marks = []
    for j in range(3):
        for i in range(4):
            x, y = (i - 1.5) * 0.47, SOUTH + 0.56 + 0.13 * j
            marks.append(
                [(x + a, y + b, 0.025 + PAINT) for a, b in ((-0.18, -0.03), (0.18, -0.03), (0.18, 0.03), (-0.18, 0.03))]
            )
    p.paint("white", marks)
    for s in (-1, 1):
        x0, x1 = sorted((s * (w - 0.03), s * (w + 0.05)))
        p.box("pale", (x0, FRONT - 0.3, 0), (x1, SOUTH + 1.05, WAY_IN[1]))
        x0, x1 = sorted((s * (w + 0.02), s * (w + 0.46)))
        y = SOUTH + 0.02
        p.box("light", (x0, y, 0.0), (x1, y + 0.44, low - 0.1), 0.02)
        p.box("light", (x0 - 0.03, y - 0.03, 0), (x1 + 0.03, y + 0.47, 0.42), 0.02)
        p.box("navy", (x0 - 0.01, y - 0.01, 0.42), (x1 + 0.01, y + 0.45, 0.46))
    # the roof: a sloping slab with a rim up both sides and along the front
    lean = (high - low) / (back - front)

    def slab(colour, x0, x1, y0, y1, under, over, bevel=0.0):
        z = lambda y: low + (y - front) * lean  # noqa: E731
        outline = [(y0, z(y0) + under), (y1, z(y1) + under), (y1, z(y1) + over), (y0, z(y0) + over)]
        p.side(colour, outline, x0, x1, bevel)
        return z

    z = slab("roof", -half + 0.05, half - 0.05, front + 0.05, back, -0.12, 0)
    for s in (-1, 1):
        x0, x1 = sorted((s * half, s * (half - RIM)))
        slab("white", x0, x1, front, back, -0.16, 0.08, 0.02)
        slab("rose", *sorted((s * (half - 0.13), s * (half - 0.08))), front + RIM, back, 0.07, 0.08 + PAINT)
        cap(p, s * (half - RIM / 2), front + RIM / 2, low - 0.12, low + 0.2)
    p.box("white", (-half, front, low - 0.06), (half, front + 0.18, low + 0.13), 0.02)
    p.box("blue", (-half + 0.03, front + 0.03, low - 0.24), (half - 0.03, back, low - 0.04))
    slots = []
    for j in range(3):
        for i in range(4):
            x, y = (i - 1.5) * 0.56, front + 0.26 + 0.09 * j
            quad = ((-0.22, 0), (0.22, 0), (0.22, 0.045), (-0.22, 0.045))
            slots.append([(x + a, y + b, z(y + b) + PAINT) for a, b in quad])
    p.paint("slate", slots)


def flight(p, name, foot):
    """One tile of the steps, `foot` its height at the front: four steps, and a low wall down each side
    that ends in a ball."""
    w, rise, tread = 1.0, 0.125, 0.25
    for i in range(4):
        y, z = -0.5 + tread * i, foot + rise * (i + 1)
        p.box("riser", (-w, y, 0), (w, 0.5, z - 0.04))
        p.box("step", (-w, y - 0.012, z - 0.04), (w, y + tread + 0.02, z))
    end = -0.5 if foot else -0.5 + 0.02
    high = 0.2
    for s in (-1, 1):
        x0, x1 = sorted((s * (w + 0.02), s * (w + 0.46)))
        slope = [(end, 0), (0.5, 0), (0.5, foot + 0.5 + high), (end, foot + high + 0.02)]
        p.side("light", slope, x0 + 0.03, x1 - 0.03)
        top = [(end, foot + high), (0.5, foot + 0.5 + high), (0.5, foot + 0.5 + high + 0.07), (end, foot + high + 0.07)]
        p.side("white", top, x0, x1)
        if not foot:
            x = (x0 + x1) / 2
            p.box("white", (x0 - 0.02, end - 0.01, 0), (x1 + 0.02, end + 0.42, high + 0.2), 0.02)
            p.add(kit.sphere("ball", 0.17, (x, end + 0.2, high + 0.34), p.mat("step"), 14, 9))
    return kit.join(p.take(), name)


def materials():
    return kit.Parts(
        kit.Palette("lilycove_museum", COLOURS, rough=0.65),
        glass=kit.material("glass", base="#8fb0ec", rough=0.25),
        inside=kit.material("inside", base=kit.DOOR_INSIDE, rough=0.9),
    )


def build(name, out, blend):
    kit.reset()
    p = materials()
    if name == "lilycove_museum_steps":
        made = [flight(p, "upper", 0.5), flight(p, "lower", 0.0)]
    else:
        hall(p)
        storey(p)
        porch(p)
        made = [kit.join(p.take(), name)]
    for ob in made:
        kit.apply_transforms(ob)
    kit.export(made, name, out, blend)


MODELS = {"lilycove_museum": {}, "lilycove_museum_steps": {}}

if __name__ == "__main__":
    out, blend = kit.cli(kit.OVERWORLD_OUT)
    for name in [kit.variant(MODELS)[0]] if "--variant" in sys.argv else list(MODELS):
        build(name, out, blend)
