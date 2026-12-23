# The glass-fronted dish cabinet in the Littleroot houses' kitchens (LittlerootTown_BrendansHouse_1F
# over columns 3-4, May's over 6-7, against the back wall), built from code:
#
#   blender -b --factory-startup -P tools/blender/interior/pieces/dish_cabinet.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/interior/dish_cabinet.glb. Tested with Blender 4.5 LTS. Variant
# display_cabinet (--variant): the houses most towns share (LAYOUT_HOUSE1 / HOUSE2), two tiles
# wide, a rust-red case, the drawers down to the floor, as tall as the TV beside it.
#
# The sprite (23 px wide, 1.4 tiles: it sits off the tile grid): a pale yellow top
# (#efef94), a light rosewood body (#b59c84) outlined in slate; two glazed doors showing
# lavender glass (#bdbdf7, #9494c6 in the shade) with white plates and glints behind it; a
# rail, two shallow drawers with yellow knobs; and under them an open shelf on short legs,
# the floor showing through. Here: a hutch in rosewood-tinted grain (desk_wood.jpg) with a
# painted yellow top, glass doors whose texture (drawn here, no image generation) shows the
# plates standing on their shelves, two drawers and a low open shelf on turned legs.
#
# Units are tiles. Origin: middle of the footprint at floor level, the back towards +Y.
# 1.40 wide, 0.46 deep, 1.62 high.
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import kit  # noqa: E402
import sunlit  # noqa: E402

NAME, V = kit.variant(
    {
        "dish_cabinet": dict(
            size=(1.40, 0.46, 1.62), leg=0.22, drawer=(0.30, 0.48), glass=(0.56, 1.46), wood="#b59c84", drawer_wood=None
        ),
        # the display cabinet of the houses most towns share (LAYOUT_HOUSE1 / HOUSE2 columns 0-1):
        # two tiles wide, a rust-red case, glass doors over two olive drawers that reach the floor,
        # as tall as the TV and the chest of drawers beside it, as the sprites are
        "display_cabinet": dict(
            size=(1.90, 0.5, 1.62),
            leg=0.06,
            drawer=(0.1, 0.62),
            glass=(0.68, 1.5),
            wood="#c8643a",
            drawer_wood="#b09040",
        ),
    }
)
OUT, BLEND = kit.cli()
kit.reset()

W, D, H = V["size"]
LEG_H = V["leg"]  # the open shelf's height under the drawers
DRAWER = V["drawer"]  # drawers: bottom and top
GLASS = V["glass"]  # the glazed doors: bottom and top
TOP_T = 0.05
FR = 0.06  # frame width round the doors
WOOD = "desk_wood.jpg"

wood_m = kit.material("cabinet_wood", tex=WOOD, tint=kit.matched_tint(WOOD, V["wood"]), rough=0.45, bump=1.4)
drawer_m = (
    kit.material("cabinet_drawer", tex=WOOD, tint=kit.matched_tint(WOOD, V["drawer_wood"]), rough=0.45, bump=1.4)
    if V["drawer_wood"]
    else wood_m
)
top_m = kit.material("cabinet_top", "#efef94", rough=0.35)
knob_m = kit.material("cabinet_knob", "#efef94", rough=0.25, metal=0.5)


def glass_texture():
    """The doors' glass: lavender, darker under the top rail, with the plates standing on
    two shelves behind it and diagonal glints, as the sprite draws them. One image spans
    both doors (u across the pair, v up)."""
    w, h = 512, 256
    v, u = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = u / w, v / h  # v = 0 at the bottom (Blender's rows run up)
    lin = lambda c: np.array(kit.rgb(c), np.float32)
    img = np.broadcast_to(lin("#bdbdf7"), (h, w, 3)).copy()
    shade = np.clip((v - 0.72) / 0.28, 0, 1)[..., None]  # under the top rail
    img = img * (1 - shade) + lin("#9494c6") * shade
    # plates standing on two shelves behind the glass, two per door and shelf, only a
    # little paler than the glass: seen through it, as the sprite hints at them
    for shelf_v, r in ((0.06, 0.19), (0.53, 0.17)):
        img[(v > shelf_v - 0.025) & (v < shelf_v)] = lin("#a4a4d6")  # the shelf edge
        for door in (0, 1):
            for i in range(2):
                cu = door * 0.5 + 0.14 + i * 0.22
                cv = shelf_v + r
                d = np.sqrt(((u - cu) * w / h) ** 2 + (v - cv) ** 2)
                plate = d < r
                img[plate] = img[plate] * 0.45 + lin("#e4e2f6") * 0.55
                ring = plate & (d > r * 0.6) & (d < r * 0.68)
                img[ring] = img[ring] * 0.6 + lin("#b0aee0") * 0.4
    # glints: two white diagonal streaks across each door
    for door in (0, 1):
        dd = (u - door * 0.5) * 2 - v
        for c, wd in ((0.15, 0.05), (0.32, 0.025)):
            k = np.clip(1 - np.abs(dd - c) / wd, 0, 1)[..., None] ** 0.7
            img = img * (1 - 0.8 * k) + lin("#ffffff") * 0.8 * k
    img = np.where(img <= 0.0031308, img * 12.92, 1.055 * np.clip(img, 0, 1) ** (1 / 2.4) - 0.055)
    im = bpy.data.images.new("cabinet_glass", w, h)
    im.pixels = np.concatenate([img, np.ones((h, w, 1), np.float32)], -1).ravel()
    path = os.path.join(kit._TMP, "cabinet_glass.jpg")
    im.filepath_raw = path
    im.file_format = "JPEG"
    im.save(quality=92)
    return path


glass_m = kit.material("cabinet_glass", tex=glass_texture(), rough=0.12)

parts = []


def wood(ob, rep=0.9):
    kit.uv_box(ob, scale=rep)
    parts.append(ob)
    return ob


F = -D / 2  # front
# the case: sides, back, the bottom of the drawer section, rails between the sections
for sx in (-1, 1):
    x0, x1 = sorted((sx * W / 2, sx * (W / 2 - 0.04)))
    wood(kit.box_minmax(f"side{sx}", (x0, F, 0.0), (x1, D / 2, H - TOP_T), wood_m, bevel=0.006, segments=2))
wood(kit.box_minmax("back", (-W / 2 + 0.04, D / 2 - 0.03, LEG_H), (W / 2 - 0.04, D / 2, H - TOP_T), wood_m))
for name, z0, z1 in (
    ("rail_bottom", LEG_H, DRAWER[0]),
    ("rail_mid", DRAWER[1], GLASS[0]),
    ("rail_top", GLASS[1], H - TOP_T),
):
    wood(
        kit.box_minmax(name, (-W / 2 + 0.04, F, z0), (W / 2 - 0.04, D / 2 - 0.03, z1), wood_m, bevel=0.005, segments=2)
    )
# under the drawers it stands open on its sides, the floor showing through as in the sprite

# the two drawers with yellow knobs
gap = 0.01
for i, (a, b) in enumerate(((-W / 2 + 0.04 + gap, -gap / 2), (gap / 2, W / 2 - 0.04 - gap))):
    wood(
        kit.box_minmax(
            f"drawer{i}",
            (a, F - 0.012, DRAWER[0] + gap),
            (b, F + 0.02, DRAWER[1] - gap),
            drawer_m,
            bevel=0.008,
            segments=2,
        )
    )
    parts.append(
        kit.sphere(
            f"knob{i}",
            0.022,
            ((a + b) / 2, F - 0.028, (DRAWER[0] + DRAWER[1]) / 2),
            knob_m,
            segments=12,
            rings=6,
            scale=(1, 0.8, 1),
        )
    )

# the glazed doors: a frame round each pane, the panes set just behind it
for i, (a, b) in enumerate(((-W / 2 + 0.04, 0.0), (0.0, W / 2 - 0.04))):
    z0, z1 = GLASS
    for name, lo, hi in (
        ("l", (a, F - 0.015, z0), (a + FR, F + 0.015, z1)),
        ("r", (b - FR, F - 0.015, z0), (b, F + 0.015, z1)),
        ("b", (a + FR, F - 0.015, z0), (b - FR, F + 0.015, z0 + FR)),
        ("t", (a + FR, F - 0.015, z1 - FR), (b - FR, F + 0.015, z1)),
    ):
        wood(kit.box_minmax(f"door{i}{name}", lo, hi, wood_m, bevel=0.007, segments=2))
    pane = kit.box_minmax(f"pane{i}", (a + FR, F + 0.0, z0 + FR), (b - FR, F + 0.01, z1 - FR), glass_m)
    kit.apply_transforms(pane)
    kit.uv_fit(pane, "-Y", rect=(-W / 2 + 0.04 + FR, z0 + FR, W / 2 - 0.04 - FR, z1 - FR))
    parts.append(pane)
    # a small knob at the meeting edges
    parts.append(
        kit.sphere(
            f"door_knob{i}",
            0.016,
            ((b - 0.03) if i == 0 else (a + 0.03), F - 0.025, z0 + 0.25),
            knob_m,
            segments=10,
            rings=5,
        )
    )
# the interior behind the panes, so nothing shows round them
wood(kit.box_minmax("inside", (-W / 2 + 0.04, F + 0.01, GLASS[0]), (W / 2 - 0.04, D / 2 - 0.03, GLASS[1]), wood_m))

# the yellow top, overhanging a little with a rounded edge
parts.append(
    kit.box_minmax(
        "top", (-W / 2 - 0.02, F - 0.02, H - TOP_T), (W / 2 + 0.02, D / 2, H), top_m, bevel=0.014, segments=3
    )
)
if LEG_H < 0.1:
    # standing on the floor: a plinth under the drawers instead of the open shelf
    wood(kit.box_minmax("plinth", (-W / 2 + 0.04, F + 0.02, 0.0), (W / 2 - 0.04, D / 2 - 0.03, LEG_H), wood_m))
cabinet = kit.join(parts, NAME)
sunlit.export([cabinet], NAME, OUT, BLEND)
