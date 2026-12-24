# The wall clock in Brendan's room (over column 5 of LittlerootTown_BrendansHouse_2F) for
# the 3D layer, built entirely from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/wall_clock.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/wall_clock.glb. Tested with Blender 4.5 LTS.
#
# The sprite, from the outside in: a dark outline, a light-blue notched rim with pink studs
# on the diagonals, a dark inner ring, a white face, dark hands (the long one at 12, the
# short one at about 4). Here the rim is a soft enamel ring with twelve scallops, standing
# on a dark back plate that peeks out round it like the outline; the studs sit in the
# diagonal notches; the face is a generated dial (textures/clock_dial.jpg) with the hands
# and the centre cap as geometry above it.
#
# Units are tiles (1 Blender unit = 1 tile). Origin: on the wall's surface, at floor level,
# centred under the clock; the clock sticks out towards -Y (south) and hangs centred at
# Z_CENTRE. About 0.82 across and 0.075 deep.
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

Z_CENTRE = 1.65
# the sprite's rings are chunky (outline, blue rim and inner ring each a pixel, the face
# only 6 of its 15 pixels across), so the face is kept smaller than on a real clock
R_FACE = 0.249  # the white face (its dial texture reaches DIAL_R, under the ring)
DIAL_R = 0.242
R_RING, RING_TUBE = 0.254, 0.018  # the dark inner ring
R_INNER = 0.259  # rim's inner edge (under the inner ring)
R_NOTCH = 0.366  # rim's outer edge in a notch ...
LOBE = 0.019  # ... and this much more at the top of a scallop
LOBES = 12
PLATE_MARGIN = 0.023  # how far the dark back plate shows round the rim (the outline)
RIM_BACK, RIM_DEPTH = -0.012, 0.062
FACE_Y = -0.044  # the face's front surface

# wall_clock: Brendan's, blue with pink studs; wall_clock_pink: May's, the colours swapped
# (a pink rim, #f7ceef lit and #d67bad shaded, with light-blue studs)
NAME, PALETTE = kit.variant(
    {
        "wall_clock": {
            "rim": "#8cbdf7",  # sprite's light blue (its highlight is #bddeff)
            "navy": "#52526b",  # outline, inner ring, hands
            "pink": "#e48fc4",  # between the sprite's lit #f7ceef and shaded #d67bad
        },
        "wall_clock_pink": {"rim": "#eeaad6", "navy": "#52526b", "pink": "#8cbdf7"},
    }
)


def rim_radius(t, extra=0.0):
    """Outer radius of the scalloped rim at angle t: round scallops with soft notches
    between them, one scallop per hour (tops at 12, 1, 2 ..., notches in between)."""
    c = math.cos(LOBES / 2 * t)
    e = 0.10
    g = (math.sqrt(c * c + e * e) - e) / (math.sqrt(1 + e * e) - e)
    return R_NOTCH + LOBE * g + extra


def squircle(n, p=0.6):
    """A closed loop of n points (s, d) round a rounded rectangle, s and d in 0..1."""
    pts = []
    for k in range(n):
        a = 2 * math.pi * k / n
        c, s = math.cos(a), math.sin(a)
        pts.append((0.5 + 0.5 * math.copysign(abs(c) ** p, c), 0.5 + 0.5 * math.copysign(abs(s) ** p, s)))
    return pts


def rim(mat, around=120, profile=14):
    """The scalloped rim: a squircle cross-section swept round the clock, stretched from
    R_INNER out to the scalloped edge, so it is a closed, softly rounded ring."""
    prof = squircle(profile)
    verts, faces = [], []
    for i in range(around):
        t = 2 * math.pi * i / around
        ro = rim_radius(t)
        for s, d in prof:
            r = R_INNER + s * (ro - R_INNER)
            verts.append((r * math.cos(t), RIM_BACK - d * RIM_DEPTH, Z_CENTRE + r * math.sin(t)))
    for i in range(around):
        for j in range(profile):
            i2, j2 = (i + 1) % around, (j + 1) % profile
            faces.append((i * profile + j, i2 * profile + j, i2 * profile + j2, i * profile + j2))
    ob = kit.from_pydata("rim", verts, faces, mat)
    kit._fix_normals(ob)
    kit.smooth(ob, angle=180)
    return ob


def back_plate(mat, around=144, depth=0.018):
    outline = []
    for i in range(around):
        t = 2 * math.pi * i / around
        r = rim_radius(t, PLATE_MARGIN)
        outline.append((r * math.cos(t), r * math.sin(t)))
    return kit.extrude(
        "plate", outline, depth, plane="XZ", loc=(0, -depth / 2, Z_CENTRE), mat=mat, bevel=0.006, segments=2
    )


def inner_ring(mat, tube=RING_TUBE):
    """A dark round bead between the face and the rim (the sprite's inner outline)."""
    prof = [
        (R_RING + tube * math.cos(2 * math.pi * k / 10), -(FACE_Y - 0.007) + tube * math.sin(2 * math.pi * k / 10))
        for k in range(11)
    ]
    ob = kit.lathe("inner_ring", prof, loc=(0, 0, Z_CENTRE), mat=mat, segments=80, axis="Y")
    kit.smooth(ob, angle=180)
    return ob


def face(mat):
    ob = kit.cylinder("face", R_FACE, 0.02, (0, FACE_Y + 0.01, Z_CENTRE), mat, segments=80, axis="Y")
    kit.uv_fit(
        ob, axis="-Y", faces=kit.faces_where(ob, lambda c, n: n.y < -0.9), rect=(-DIAL_R, -DIAL_R, DIAL_R, DIAL_R)
    )
    return ob


def hand(name, mat, angle, length, w_root, w_tip, tail, y, thick=0.006):
    """A flat hand with a rounded tip, a round boss at the centre and a short tail,
    pointing `angle` degrees clockwise from 12."""
    pts = []
    # right edge from the tail to the tip, the round tip, left edge back, the round tail
    pts += [(w_root / 2, -tail + w_root / 2), (w_tip / 2, length - w_tip / 2)]
    pts += [
        (w_tip / 2 * math.cos(math.radians(a)), length - w_tip / 2 + w_tip / 2 * math.sin(math.radians(a)))
        for a in range(15, 180, 15)
    ]
    pts += [(-w_tip / 2, length - w_tip / 2), (-w_root / 2, -tail + w_root / 2)]
    pts += [
        (w_root / 2 * math.cos(math.radians(a)), -tail + w_root / 2 + w_root / 2 * math.sin(math.radians(a)))
        for a in range(195, 360, 15)
    ]
    th = math.radians(angle)
    outline = [(u * math.cos(th) + v * math.sin(th), -u * math.sin(th) + v * math.cos(th)) for u, v in pts]
    return kit.extrude(name, outline, thick, plane="XZ", loc=(0, y, Z_CENTRE), mat=mat, bevel=0.0018, segments=2)


def main():
    out, blend = kit.cli()
    kit.reset()
    rim_m = kit.material("clock_rim", PALETTE["rim"], rough=0.32)
    navy_m = kit.material("clock_navy", PALETTE["navy"], rough=0.38)
    pink_m = kit.material("clock_pink", PALETTE["pink"], rough=0.18)
    face_m = kit.material("clock_face", tex="clock_dial.jpg", rough=0.42)

    parts = [rim(rim_m), back_plate(navy_m), inner_ring(navy_m), face(face_m)]
    # the hands: minute at 12, hour at 4, as on the sprite
    parts.append(hand("hour_hand", navy_m, 120, 0.133, 0.030, 0.020, 0.032, FACE_Y - 0.004))
    parts.append(hand("minute_hand", navy_m, 0, 0.202, 0.023, 0.014, 0.040, FACE_Y - 0.011))
    parts.append(
        kit.cylinder(
            "cap",
            0.020,
            0.022,
            (0, FACE_Y - 0.011, Z_CENTRE),
            navy_m,
            segments=24,
            axis="Y",
            bevel=0.007,
            bevel_segments=3,
        )
    )
    # pink studs in the four diagonal notches
    for k, a in enumerate((45, 135, 225, 315)):
        t = math.radians(a)
        r = rim_radius(t) - 0.002
        parts.append(
            kit.sphere(
                f"stud{k}",
                0.034,
                (r * math.cos(t), RIM_BACK - 0.62 * RIM_DEPTH, Z_CENTRE + r * math.sin(t)),
                pink_m,
                segments=18,
                rings=10,
                scale=(1, 0.8, 1),
            )
        )
    ob = kit.join(parts, "wall_clock")
    sunlit.export([ob], NAME, out, blend)


main()
