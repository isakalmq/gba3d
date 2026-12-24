# The Pokémon Center's front counter (LAYOUT_POKEMON_CENTER_1F, columns 4-9, rows 1-3,
# the same in every town), with the two Poké Balls on it and the white pad in the middle,
# built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/pc_counter.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/pc_counter.glb. Flat colours, no textures. Variants
# (--variant): counter_run_1, _2, _3, straight runs 1-3 tiles long, and counter_gate, the
# low grey gate between them, for the first floor (LAYOUT_POKEMON_CENTER_2F).
#
# Read off the sprite (96 x 64 px): a U of cream counter (#ffffc5, a light orange edge line
# #f6b473 under the top) running from the back wall down both ends (columns 4 and 9) and
# across the front (row 3), the nurse's space inside it; the front is lavender (#b4acde)
# with a row of darker scallops along the foot (#9494a4) and a dark kick (#52526a). A
# Poké Ball (red top #de4a31, white bottom) sits on each front corner, and a white pad
# (#ffffff on a pale rim) in the middle of the front.
#
# Origin: the middle of the footprint at floor level: X [-2.9, 2.9] (columns 4.1-9.9 in the
# room), Y [-1.15, 1.15] (its back against the wall). The top is 0.95 high: from the game
# camera the front then shows about as tall as the sprite's (half a tile).
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

NAME, V = kit.variant(
    {
        "pc_counter": dict(width=5.8, wings=True),
        # straight runs of the same counter, 0.8 deep, for the first floor's Cable Club desks
        # (LAYOUT_POKEMON_CENTER_2F row 3) and its low grey gates
        "counter_run_1": dict(width=1.05, wings=False),
        "counter_run_2": dict(width=2.0, wings=False),
        "counter_run_3": dict(width=3.0, wings=False),
        "counter_gate": dict(width=0.95, wings=False, gate=True),
    }
)
OUT, BLEND = kit.cli()
kit.reset()

M = {
    k: kit.material(k, base=c, rough=r)
    for k, (c, r) in {
        "top": ("#fffbd0", 0.35),
        "edge": ("#f6b473", 0.5),
        "front": ("#b4acde", 0.5),
        "scallop": ("#9494a4", 0.6),
        "kick": ("#52526a", 0.6),
        "inner": ("#e6dca8", 0.7),
        "red": ("#e0402c", 0.25),
        "white": ("#f8f8f8", 0.25),
        "band": ("#33333f", 0.4),
        "pad": ("#ffffff", 0.4),
        "pad_rim": ("#d8d8cc", 0.5),
    }.items()
}

X0, X1 = -V["width"] / 2, V["width"] / 2
YF, YB = (-1.15, 1.15) if V["wings"] else (-0.4, 0.4)  # front and back
BAR = 0.75  # depth of the front bar, width of the side wings
H = 0.95  # top height
TOP_T = 0.07  # the top's thickness, overhanging by OH
OH = 0.05
B = kit.box_minmax
parts = []


def block(name, x0, y0, x1, y1):
    """A run of counter: lavender body, dark kick, scallops along the front's foot, cream top."""
    out = [
        B(name, (x0, y0, 0.0), (x1, y1, H - TOP_T), M["front"]),
        B(name + "_kick", (x0 + 0.02, y0 - 0.01, 0.0), (x1 - 0.02, y1 - 0.02, 0.08), M["kick"]),
        B(
            name + "_top",
            (x0 - OH, y0 - OH, H - TOP_T),
            (x1 + OH, y1 + (0 if y1 >= YB - 1e-6 else OH), H),
            M["top"],
            bevel=0.02,
            segments=2,
        ),
        B(
            name + "_edge",
            (x0 - OH + 0.01, y0 - OH - 0.005, H - TOP_T - 0.03),
            (x1 + OH - 0.01, y1, H - TOP_T),
            M["edge"],
        ),
    ]
    return out


if V.get("gate"):
    # a low grey gate: a frame of two posts and a rail, closed by a panel
    gate = kit.material("gate", base="#b4b4c4", rough=0.35, metal=0.3)
    parts += [
        B("post_l", (X0, YF, 0), (X0 + 0.1, YB, 0.75), M["kick"]),
        B("post_r", (X1 - 0.1, YF, 0), (X1, YB, 0.75), M["kick"]),
        B("panel", (X0 + 0.1, -0.08, 0.1), (X1 - 0.1, 0.08, 0.62), gate),
        B("rail", (X0, YF + 0.05, 0.62), (X1, YB - 0.05, 0.7), gate, bevel=0.02, segments=2),
    ]
    ob = kit.join(parts, NAME)
    sunlit.export([ob], NAME, OUT, BLEND)
    sys.exit(0)
parts += block("bar", X0, YF, X1, min(YF + BAR, YB))
if V["wings"]:
    parts += block("wing_l", X0, YF + BAR, X0 + BAR, YB)
    parts += block("wing_r", X1 - BAR, YF + BAR, X1, YB)
# scallops: shallow dark recesses along the foot of the front, a tile apart
n = max(1, round(V["width"]))
for i in range(n):
    cx = X0 + (X1 - X0) * (i + 0.5) / n
    parts.append(kit.cylinder(f"scallop{i}", 0.13, 0.02, (cx, YF - 0.006, 0.21), M["scallop"], segments=16, axis="Y"))
# the nurse's floor inside the U is the room's; the inner faces of the bar get a lighter tone
for ob in parts[:4]:
    kit.set_material(ob, M["inner"], kit.faces_where(ob, lambda c, nn: nn.y > 0.9 and c.z < H - TOP_T - 0.01))

# the Poké Balls on the front corners and the pad in the middle
for sx in (-1, 1) if V["wings"] else ():
    cx, cy = sx * (X1 - 0.4), YF + 0.32
    r = 0.25
    top = kit.sphere(f"ball_top{sx}", r, (cx, cy, H + r * 0.92), M["red"], segments=20, rings=10)
    kit.set_material(top, M["white"], kit.faces_where(top, lambda c, nn: c.z < 0))
    parts.append(top)
    parts.append(kit.cylinder(f"ball_band{sx}", r * 1.01, 0.03, (cx, cy, H + r * 0.92), M["band"], segments=20))
    parts.append(
        kit.cylinder(
            f"ball_button{sx}", r * 0.3, 0.04, (cx, cy - r * 0.98, H + r * 0.92), M["white"], segments=12, axis="Y"
        )
    )
if V["wings"]:
    parts.append(B("pad_rim", (-0.36, YF + 0.18, H), (0.36, YF + 0.5, H + 0.015), M["pad_rim"], bevel=0.01, segments=2))
    parts.append(
        B("pad", (-0.32, YF + 0.21, H + 0.01), (0.32, YF + 0.47, H + 0.022), M["pad"], bevel=0.008, segments=2)
    )

ob = kit.join(parts, NAME)
sunlit.export([ob], NAME, OUT, BLEND)
