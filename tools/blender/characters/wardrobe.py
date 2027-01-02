"""Tailored clothing and continuous limb profiles for the overworld rig."""

import math

from gear import (
    TORSO,
    bag_parts,
    collar_part,
    glove_mats,
    jersey_panel,
    pocket_parts,
    satchel_parts,
    shoe_material,
    zip_part,
)
from props import bow_tie, edge_parts, net_parts, ring_part, rod_parts, ruff_part, staff_parts, wing_parts
from shapes import Part, Surface, angles, hexc, signed_pow, step
from stitching import Blossoms
from tailoring import (
    BACK,
    apron_parts,
    back_bow,
    bib_parts,
    buckle_part,
    button_parts,
    camera_parts,
    chest_mark,
    console_parts,
    cowl_part,
    crossed_collar,
    hip_knot,
    jacket_parts,
    kerchief_parts,
    lapel_parts,
    long_apron,
    microphone_parts,
    knot_parts,
    necklace_parts,
    neckwear_parts,
    number_parts,
    panel,
    sailor_collar,
    striped,
    vest_pockets,
    vneck_parts,
)


# The seam of a yoke: the cloth over the shoulders, front and back.
YOKE = 1.68


def cut_at(profile, bands, z):
    """Two rows close together where another colour starts, which keeps the edge crisp."""
    for i in range(3, len(profile) - 1):
        (z0, *a), (z1, *b) = profile[i], profile[i + 1]
        if z1 < z < z0:
            t = (z - z0) / (z1 - z0)
            mixed = [p + (q - p) * t for p, q in zip(a, b)]
            rows = [(z + 0.004, *mixed), (z - 0.004, *mixed)]
            return profile[: i + 1] + rows + profile[i + 1 :], bands[: i + 1] + [bands[i]] * 2 + bands[i + 1 :]
    return profile, bands


def pot_belly(parts, size=1.0):
    """Push the front of the finished clothes out over the belt, trim and all."""
    for part in parts:
        if not set(part.bones) & {"Torso", "Abdomen", "Hips"}:
            continue
        for v in part.bm.verts:
            x, y, z = v.co
            full = step(0.86, 1.16, z) * step(1.88, 1.36, z)
            v.co.x *= 1 + 0.14 * size * full
            # The sides turn into the belly, and the back stays straight.
            v.co.y -= 0.32 * size * full * step(0.10, -0.32, y) * (1 - 0.35 * min(1, abs(x) / 0.5) ** 2)


def clothing_parts(recipe, build):
    parts = []
    top, bottom = recipe.get("top", {}), recipe.get("bottom", {})
    style = top.get("style", "tshirt")
    # A tunic is a short sleeveless dress over shorts.
    tunic = style == "tunic"
    dress = style == "dress" or tunic
    skirt = dress or bottom.get("style") in ("skirt", "longskirt")
    coat, jacket = recipe.get("coat"), recipe.get("jacket")
    body = recipe.get("build", "teen")
    stout, child = body == "stout", body == "child"
    shorts = bottom.get("style") == "shorts"
    sleeve = top.get(
        "sleeves", {"tank": "none", "tunic": "none", "bandeau": "none", "longsleeve": "long"}.get(style, "short")
    )
    width = {
        "adult": 0.44,
        "slim": 0.395,
        "broad": 0.525,
        "wide": 0.605,
        "elder": 0.43,
        "potbelly": 0.46,
        "woman": 0.386,
        "stout": 0.84,
        "plump": 0.56,
    }.get(body, 0.37)
    depth = {"stout": 0.57, "plump": 0.40, "broad": 0.345, "wide": 0.33, "potbelly": 0.33}.get(body, 0.29)
    if shorts:
        width = max(width, 0.402)
    waist = 0.963 if stout else (1.285 if skirt else 0.97)
    neck = 0.24 if stout or child or body in ("broad", "wide") else 0.210
    skin = Part(["Torso", "Neck"], "Skin")
    skin.loft(
        [
            # It fills the neckline of a shirt, so that no gap shows round it from above.
            (1.62, neck * 1.20, min(neck, depth * 0.76)),
            (1.80, neck * 1.24, neck * 1.22),
            (1.93, neck * 1.13, neck * 1.15),
            (2.00, neck * 1.04, neck * 1.06),
            (2.12, neck * 1.26, neck * 1.22),
        ],
        16,
    )
    parts.append(skin)

    if tunic or not skirt:
        seat = Part(["Hips"], "Pants", "seat")
        seat.loft(
            [
                (0.62, 0.46 * width, 0.46 * depth),
                (0.66, 0.88 * width, 0.91 * depth),
                (0.81, width * 0.975, depth * 0.96),
                ((1.04 if tunic else waist + 0.07), 0.98 * width, 0.97 * depth),
                ((1.10 if tunic else waist + 0.13), 0.86 * width, 0.85 * depth),
            ],
            18,
        )
        parts.append(seat)

    # Roll the cloth into the scoop of the neck. Continue dresses into a single
    # bell, including any stripes in that same surface so they cannot float.
    shirt = Part(TORSO, "Shirt", "pullover" if stout else "hem")
    last = 0.88 if stout else 1.0
    profile = [
        (1.83, neck * 0.82, neck * 0.82),
        (1.991, neck * 1.11, neck * 1.15),
        (2.001, width * 0.83, depth * 0.78),
        (1.927, width * last, depth * 0.96),
        (1.71, width * 0.98, depth),
        (1.46, width, depth * 1.06),
    ]
    mats = ["Shirt"] * (len(profile) - 1)

    def shape(p, a, i):
        if i in (0, 1, 2):
            p.z -= (0.11 if i == 2 else 0.224) * max(0, math.cos(a)) ** 2
        if top.get("fitted"):
            k = 1 - 0.17 * step(1.62, 1.26, p.z) * step(0.98, 1.16, p.z)
            p.x *= k
            p.y *= 1 - 0.6 * (1 - k)
        if stout:
            p.y -= 0.06 * step(1.84, 1.10, p.z)
            p.z -= 0.075 * step(1.4, 0.955, p.z) * math.cos(a)

    if stout:
        # Narrower at the shoulders than at the belly.
        profile[3:6] = [
            (1.927, width * 0.79, depth * 0.88),
            (1.76, width * 0.86, depth * 0.98),
            (1.52, width * 0.97, depth * 1.06),
            (1.24, width * 1.05, depth * 1.12),
        ]
    if coat or jacket:
        profile = [
            (z - 0.036, rx * 0.83, ry * 0.89) if i < 4 else (z, rx * 0.89, ry * 0.96)
            for i, (z, rx, ry) in enumerate(profile)
        ]
    if not dress:
        # Above a skirt, which starts higher, the cloth ends higher too.
        crop = 1.51 if style == "bandeau" and skirt else 1.34
        cropped = top.get("crop") or style == "bandeau"
        if cropped:
            # It ends above the waist.
            profile += [
                (crop, width * 1.02, depth * 1.08),
                (crop - 0.012, width * 0.94, depth * 0.99),
                (crop, width * 0.87, depth * 0.92),
                (crop - 0.08, width * 0.88, depth * 0.92),
                (waist, width * 0.90, depth * 0.94),
            ]
        else:
            # A broad hem, a little wider than the cloth above it.
            profile += [
                (waist + 0.155, width * 1.015, depth * 1.075),
                (waist + 0.145, width * 1.045, depth * 1.105),
                (waist + 0.06, width * 1.055, depth * 1.115),
                (waist, width * 1.045, depth * 1.105),
                (waist - 0.01, width * 0.93, depth * 0.98),
            ]
        if body == "potbelly" or top.get("fitted") or recipe.get("belly") and not stout:
            # Rows for the curve of the belly, or of the waist.
            profile[5:6] = [(z, width, depth * 1.06) for z in (1.58, 1.46, 1.34, 1.23, 1.13)]
        bands = ["Shirt"] * (len(profile) - 1)
        if top.get("hem_colour") and not cropped:
            bands[-4:] = ["HemBand"] * 4
        if cropped:
            bands[-2:] = ["Skin"] * 2
        if style == "bandeau":
            # Bare shoulders: the cloth starts below the arms.
            profile[4:4] = [(1.725, width * 0.975, depth * 0.995)]
            bands = ["Skin"] * 4 + bands[3:]
        if top.get("collar") is True:
            bands[0:2] = ["Accent", "Accent"]
        # On wide shoulders, and under a wide collar, only the V itself shows what is inside.
        bare = top.get("vneck") and (body == "wide" or top.get("collar") == "sailor")
        if top.get("vneck") and not bare:
            bands[0:2] = ["Inside", "Inside"]
        if top.get("panels"):
            # Rows along the panel's edges keep its cut crisp.
            profile[4:6] = [
                (1.71, width * 0.98, depth),
                (1.615, width * 0.985, depth * 1.02),
                (1.585, width * 0.988, depth * 1.03),
                (1.48, width, depth * 1.055),
                (1.45, width, depth * 1.06),
            ]
            bands = bands[:2] + ["Shirt"] * (len(profile) - 3)
        if top.get("stripe"):
            profile, bands = striped(profile, bands, top.get("stripes", 2), crop - 0.06 if top.get("crop") else waist)
        if top.get("yoke"):
            profile, bands = cut_at(profile, bands, YOKE)
        panels = shirt.loft(profile, 20, warp=shape, mats=bands)
        if top.get("vneck"):
            # The lip of the neckline, between the points of the collar.
            for face in panels:
                c = face.calc_center_median()
                if abs(c.x) < (0.20 if bare else 0.12) and c.y < 0 and c.z > (1.70 if bare else 1.78):
                    shirt.face_mat[face] = "Inside"
        if top.get("yoke"):
            for face in panels:
                if face.calc_center_median().z > YOKE and face not in shirt.face_mat:
                    shirt.face_mat[face] = "Yoke"
        if top.get("panels"):
            for face in panels:
                x, _, z = face.calc_center_median()
                if jersey_panel(x, z, width):
                    shirt.face_mat[face] = "Panel"
        if top.get("apron"):
            # Sew the bib and straps into the shirt so they deform with it.
            for face in panels:
                x, y, z = face.calc_center_median()
                if y < 0 and (z < 1.46 or (z < 1.71 and abs(x) < width * 0.75) or width * 0.4 < abs(x) < width * 0.75):
                    shirt.face_mat[face] = "Trim"
        parts.append(shirt)

    if skirt:
        cloth = shirt if dress else Part(TORSO, "Pants", "hem")
        if not dress:
            profile, mats = [(waist + 0.07, width * 0.88, depth * 0.89)], []
        z0 = bottom.get("hem_at", 0.33 if bottom.get("style") == "longskirt" else 0.55)
        flare = 0.689 if child else 0.72 if body == "plump" else 0.57
        if tunic:
            z0, flare = 0.80, 0.52
        stripes = top.get("hem") or bottom.get("hem") or []

        def bell(z):
            t = (start - z) / (start - z0)
            r = width + (flare - width) * (t + (0.01 if child else 0.184) * math.sin(math.pi * t))
            return z, r, depth + (r - width) * 0.89

        if child and dress:
            # Sleeveless A-line falls from the shoulders, with no waist seam.
            profile = profile[:4]
            mats = mats[:3]
        start = 1.82 if child and dress else waist
        for z in (start, start - 0.13, (start + z0) / 2, z0 + 0.035 + 0.14 * len(stripes)):
            profile.append(bell(z))
            mats.append(cloth.material)
        for i in reversed(range(len(stripes))):
            profile.append(bell(z0 + 0.14 * (i + 1)))
            mats.append(mats[-1])
            profile.append(bell(z0 + 0.14 * i + 0.025))
            mats.append("Hem" + str(i))
        profile += [
            bell(z0),
            (z0, flare - 0.04, bell(z0)[2] - 0.04),
            (z0 + 0.11, flare - 0.059, bell(z0)[2] - 0.06),
            (waist, width * 0.84, depth * 0.86),
        ]
        mats += [mats[-1]] * 2 + [cloth.material] * 2

        def drape(p, a, i):
            if dress:
                shape(p, a, i)
                if p.z < start - 0.2:
                    k = 1 + 0.030 * step(start - 0.2, z0, p.z) * math.cos(7 * a)
                    p.x *= k
                    p.y *= k
            elif p.z <= waist:
                k = 1 + 0.040 * step(waist, z0, p.z) * math.cos(8 * a)
                p.x *= k
                p.y *= k

        cloth.loft(profile, 24, mats=mats, warp=drape)
        if bottom.get("print"):
            Blossoms(hexc(bottom["print"])).cover(cloth, [row[:3] for row in profile])
            parts.append(hip_knot(Surface(cloth), waist))
        parts.append(cloth)
    # Straps and trim lie on the finished garment.
    fabric = Surface(shirt)
    layers = [cloth] if skirt else []
    if apron := (top if dress else bottom).get("apron") if skirt else None:
        parts += apron_parts(Surface(shirt, *layers), apron, waist, z0, flare)
    if top.get("crossed"):
        parts += crossed_collar(fabric, waist)
    if top.get("vneck"):
        parts += vneck_parts(fabric)
    if top.get("necklace"):
        parts += necklace_parts(fabric)
    if top.get("buttons"):
        columns = (-0.27 * width, 0.27 * width) if top.get("breasted") else (0,)
        parts += button_parts(
            fabric, [(x, z) for x in columns for z in ((1.68, 1.51, 1.34) if stout else (1.62, 1.42, 1.22))]
        )
    if jacket:
        made = jacket_parts(width, depth, jacket, waist - 0.05 if skirt else jacket.get("hem", 0.93))
        parts += made
        if jacket.get("sleeves") != "none":
            lapel = "Lapel" if jacket.get("lapels") else "Coat"
            parts += lapel_parts(Surface(shirt, *made), jacket.get("style") == "suit", lapel)
        if jacket.get("pockets"):
            parts += vest_pockets(Surface(*made))
        if jacket.get("edge"):
            parts += edge_parts(Surface(*made), jacket.get("hem", 0.93))
    if top.get("collar") == "ruff":
        parts.append(ruff_part(neck))
    if top.get("collar") in ("stand", "points"):
        parts.append(collar_part(top["collar"], neck * (1.32 if body == "plump" else 1)))
    if top.get("mark"):
        parts.append(chest_mark(fabric, waist, bool(jacket)))
    if top.get("collar") == "sailor":
        parts += sailor_collar(fabric, recipe.get("neckwear"))
    if bottom.get("apron") and not skirt:
        parts += long_apron(width, depth, waist, 0.42, 0.06 if stout else 0)
        if bottom["apron"] == "bib":
            parts += bib_parts(fabric, waist)
            parts += back_bow(fabric, "Trim", waist)
    if top.get("pockets") and not dress:
        parts += vest_pockets(fabric, "Pocket", 1)
    if top.get("number"):
        parts += number_parts(fabric)
    if (recipe.get("hat") or {}).get("cowl"):
        parts.append(cowl_part())
    if recipe.get("neckwear", {}).get("style") == "kerchief":
        parts += kerchief_parts()
    elif recipe.get("neckwear", {}).get("style") == "bow":
        parts += bow_tie(fabric)
    elif recipe.get("neckwear") and top.get("collar") != "sailor":
        parts += neckwear_parts(fabric, recipe["neckwear"]["style"])
    if recipe.get("holds") == "console":
        parts += console_parts(depth)
    elif recipe.get("holds") == "microphone":
        parts += microphone_parts()
    elif recipe.get("holds") == "camera":
        parts += camera_parts()
    elif recipe.get("holds") == "staff":
        parts += staff_parts()
    elif recipe.get("holds") == "net":
        parts += net_parts()
    elif recipe.get("holds") == "rod":
        parts += rod_parts()
    if recipe.get("wings"):
        parts += wing_parts(depth)
    if recipe.get("ring"):
        parts += ring_part(1.28, recipe.get("ring_stripes"))
    if top.get("zip"):
        parts.append(zip_part(fabric, 1.80, 0.83 if dress else waist + 0.02))
        if top.get("pockets"):
            # A stout build's low waist would put them below the hem.
            parts += pocket_parts(fabric, max(waist - 0.23, z0 + 0.125) if dress else waist - 0.23)
    if (recipe.get("bag") or {}).get("style") == "satchel":
        parts += satchel_parts(Surface(shirt, *layers), waist)
    elif recipe.get("bag"):
        parts += bag_parts(recipe["bag"]["style"], fabric, depth, waist)
    if recipe.get("belt"):
        band = Part(TORSO, "Belt" if isinstance(recipe["belt"], str) else "Accent")
        band.loft(
            [
                (waist + z, width * r, depth * r * 1.05)
                for z, r in ((-0.08, 0.91), (-0.08, 1.135), (-0.055, 1.15), (0.057, 1.08), (0.079, 1.06), (0.079, 0.93))
            ],
            18,
        )
        parts.append(band)
        if recipe.get("buckle"):
            parts.append(buckle_part(Surface(band), waist))
        if recipe.get("belt_knot"):
            parts += knot_parts(Surface(band), band.material, waist)
        if recipe.get("belt_bow"):
            parts += back_bow(Surface(band), band.material, waist)
        if recipe.get("pouch"):
            bag = Part(["Hips", "Abdomen"], "Trim")
            bag.loft(
                [
                    (waist + z, w, d)
                    for z, w, d in (
                        (-0.103, 0.143, 0.06),
                        (-0.08, 0.19, 0.08),
                        (0.046, 0.19, 0.09),
                        (0.064, 0.202, 0.098),
                        (0.105, 0.176, 0.075),
                        (0.11, 0.131, 0.05),
                    )
                ],
                x=0.052,
                y=-depth,
                power=0.63,
            )
            parts.append(bag)

    if body == "potbelly" or recipe.get("belly"):
        pot_belly(parts, recipe.get("belly", 1.0))
    for s, side in ((1, "L"), (-1, "R")):
        folded = recipe.get("arms") in ("front", "back")
        parts += arm_parts(
            s, side, sleeve, coat or jacket, body, top, recipe.get("gloves"), folded, recipe.get("brawn", 1.0)
        )
        parts += leg_parts(
            s,
            side,
            build["stance"],
            body,
            skirt and not tunic,
            bottom,
            recipe.get("trainers"),
            recipe.get("barefoot"),
            recipe.get("sandals"),
        )
    if coat:
        parts += coat_parts(width, depth)
    return parts


def arm_parts(s, side, sleeve, coat, body, top, gloves, folded=False, brawn=1.0):
    """The rig's X axis points down the arm. Turn the thumb in toward the hip."""
    arm = Part(["UpperArm." + side, "LowerArm." + side], "Skin", "arm")
    stout = body == "stout"
    size = 1.42 if stout else (1.14 if coat or body in ("plump", "broad", "wide") else 1.0)
    size *= brawn
    end = 1.30 if not stout else 1.326
    if body == "child":
        end = 1.16
    reach = 0.118 if stout else (0.052 if coat else 0.141)

    def ring(x, offset, r, front=0, thickness=1.0):
        row = []
        offset -= 0.033 * (1 - step(0.32, 0.60, x))
        for a in angles(12):
            # The rig twists the forearm about 55 degrees in the idle pose.
            out = offset + size * r * math.cos(a)
            f = front + size * r * thickness * math.sin(a)
            row.append((s * x, 0.018 + 0.84 * out - 0.54 * f, 1.87 + 0.54 * out + 0.84 * f))
        return row

    if coat and coat.get("sleeves") == "none":
        coat = None  # a vest, over the shirt's own sleeves

    rows = [ring(0.189, 0, 0.049), ring(0.248, 0, 0.122), ring(0.35, 0, 0.152)]
    mats = []
    if coat or sleeve != "none":
        if coat:
            sleeve = coat.get("sleeves", "long")
        cuff = end - 0.26 if sleeve == "long" else 0.621
        for x, r in ((0.48, 0.154), (cuff - 0.05, 0.152), (cuff, 0.147), (cuff + 0.01, 0.136), (cuff + 0.012, 0.115)):
            rows.append(ring(x, reach * step(0.43, end - 0.17, x), r))
        cloth = "Coat" if coat else "Panel" if top.get("panels") else "Sleeves" if top.get("sleeve_colour") else "Shirt"
        mats = [cloth] * (len(rows) - 1)
        if top.get("cuffs"):
            mats[-3:] = ["Cuffs" if top.get("cuff_colour") else "Accent"] * 3
    else:
        cuff = 0.35
    for x, r in ((0.55, 0.115), (0.76, 0.11), (0.91, 0.115)):
        if x > cuff + 0.035 and x < end - (0.45 if gloves else 0.23):
            rows.append(ring(x, reach * step(0.43, end - 0.17, x), r))
    extra = []
    if coat and coat.get("bands"):
        # A metal band round the upper arm.
        band = Part(arm.bones, "Armband", "arm")
        band.surface(
            [
                ring(x, reach * step(0.43, end - 0.17, x), r)
                for x, r in ((0.50, 0.14), (0.50, 0.170), (0.515, 0.178), (0.585, 0.178), (0.60, 0.170), (0.60, 0.14))
            ]
        )
        extra.append(band)
    if gloves:
        return [arm, *gloved_hand(arm, ring, rows, mats, end, reach, gloves, cuff + 0.02)]
    if folded:
        # A rounder hand after a narrow wrist, so that two of them together still read as hands.
        rows += [
            ring(x, reach + off, r)
            for x, off, r in (
                (end - 0.27, 0.0, 0.092),
                (end - 0.235, 0.0, 0.098),
                (end - 0.18, 0.0, 0.132),
                (end - 0.10, 0.008, 0.146),
                (end - 0.02, 0.008, 0.128),
                (end + 0.03, 0.004, 0.084),
                (end + 0.045, 0.0, 0.03),
            )
        ]
        grow = 1.3 * size
    else:
        rows += [
            ring(end - 0.23, reach, 0.103),
            ring(end - 0.16, reach, 0.112),
            ring(end - 0.085, reach + 0.014, 0.105),
            ring(end - 0.025, reach + 0.009, 0.075),
            ring(end, reach - 0.01, 0.04),
        ]
        grow = size
    arm.surface(rows, mats + ["Skin"] * (len(rows) - 1 - len(mats)))
    arm.surface(
        [
            ring(end + x * grow, reach + off * grow, r * grow / size, f * grow, 0.90)
            for x, off, r, f in (
                (-0.226, -0.022, 0.052, 0.003),
                (-0.167, -0.043, 0.070, 0.030),
                (-0.115, -0.063, 0.058, 0.052),
                (-0.064, -0.086, 0.044, 0.058),
                (-0.045, -0.084, 0.017, 0.057),
            )
        ]
    )
    return [arm, *extra]


def gloved_hand(arm, ring, rows, mats, end, reach, gloves, start):
    """Finish an arm with a wristband and a mitten in two colours; returns the thumb.
    What would lie above `start`, under a long sleeve, is left out.
    """
    fingers = "Fingers" if gloves.get("fingers") else "Skin"
    hand, tip = end - 0.225, end - 0.085
    rolls = gloves.get("rolls", 3)
    sections = [(hand - 0.05 * rolls - 0.045, 0.105)]
    if gloves.get("wrist"):
        for i in range(rolls):
            # Rolls, pinched where they meet.
            x = hand - 0.05 * rolls + 0.05 * i
            sections += [(x + 0.004, 0.118), (x + 0.025, 0.134), (x + 0.046, 0.118)]
    sections += [
        (hand + 0.012, 0.116),
        (hand + 0.03, 0.128),
        (end - 0.15, 0.130),
        (tip - 0.006, 0.120),
        (tip + 0.006, 0.112),
        (end - 0.03, 0.082),
        (end, 0.042),
    ]
    sections = [section for section in sections if section[0] > start]
    joint = len(rows)
    for x, r in sections:
        rows.append(ring(x, reach + (0.012 if x > tip - 0.01 else 0), r))
    xs = [x for x, _ in sections]
    mats += ["Skin"] * (joint - len(mats)) + glove_mats(xs, hand, tip, gloves.get("wrist"), fingers, rolls)
    arm.surface(rows, mats)
    thumb = Part(arm.bones, "Glove", "arm")
    thumb.surface(
        [
            ring(end + x, reach + off, r, f, 0.90)
            for x, off, r, f in (
                (-0.226, -0.022, 0.058, 0.003),
                (-0.167, -0.043, 0.078, 0.034),
                (-0.115, -0.063, 0.066, 0.060),
                (-0.108, -0.066, 0.058, 0.061),
                (-0.060, -0.088, 0.046, 0.066),
                (-0.040, -0.086, 0.018, 0.065),
            )
        ],
        ["Glove", "Glove", fingers, fingers, fingers],
    )
    return [thumb]


def side_panel(leg, faces, s, x, bottom):
    """A stripe in another colour down the outside of the leg."""
    for f in faces if bottom.get("side") else ():
        c = f.calc_center_median()
        if c.z > (0.42 if bottom.get("style") in ("cropped", "shorts") else 0.22):
            if s * (c.x - x) > 0.09 and abs(c.y - 0.02) < 0.16:
                leg.face_mat[f] = "Side"


def leg_parts(s, side, stance, body, skirt, bottom, trainers, barefoot=False, sandals=False):
    stout = body == "stout"
    shorts = bottom.get("style")
    x = s * (0.255 + stance)
    leg = Part(["UpperLeg." + side, "LowerLeg." + side], "Skin" if skirt else "Pants")
    if skirt and bottom.get("leggings"):
        leg.material = "Leggings"
    if stout:
        leg.region = "trousers"
    if skirt:
        leg.loft([(0.14, 0.14, 0.14), (0.39, 0.147, 0.15), (0.65, 0.153, 0.155), (0.94, 0.17, 0.18)], x=x)
    elif shorts == "cropped":
        # Wide knee-length legs over tight leggings, with a lighter panel down the side.
        faces = leg.loft(
            [
                (0.16, 0.146, 0.152),
                (0.40, 0.150, 0.158),
                (0.41, 0.196, 0.205),
                (0.40, 0.226, 0.238),
                (0.45, 0.232, 0.246),
                (0.64, 0.215, 0.240),
                (0.80, 0.190, 0.222),
                (0.96, 0.144, 0.179, x * 0.81, 0.02),
            ],
            16,
            x=x,
            mats=["Leggings"] * 2 + ["Pants"] * 5,
        )
        side_panel(leg, faces, s, x, bottom)
    elif shorts == "bikeshorts":
        leg.loft(
            [
                (0.16, 0.140, 0.146),
                (0.36, 0.142, 0.148),
                (0.545, 0.150, 0.158),
                (0.55, 0.166, 0.176),
                (0.57, 0.172, 0.184),
                (0.76, 0.172, 0.190),
                (0.96, 0.144, 0.179, x * 0.81, 0.02),
            ],
            x=x,
            mats=["Skin"] * 2 + ["Pants"] * 4,
        )
    elif shorts == "briefs":
        leg.loft(
            [
                (0.16, 0.144, 0.15),
                (0.44, 0.15, 0.158),
                (0.66, 0.158, 0.172),
                (0.665, 0.180, 0.196),
                (0.69, 0.186, 0.206),
                (0.80, 0.180, 0.210),
                (0.96, 0.144, 0.179, x * 0.81, 0.02),
            ],
            x=x,
            mats=["Skin"] * 2 + ["Pants"] * 4,
        )
    elif shorts == "shorts":
        faces = leg.loft(
            [
                (0.16, 0.144, 0.15),
                (0.44, 0.15, 0.158),
                (0.48, 0.15, 0.16),
                (0.49, 0.205, 0.21),
                (0.53, 0.21, 0.23),
                (0.72, 0.192, 0.225),
                (0.96, 0.144, 0.179, x * 0.81, 0.02),
            ],
            x=x,
            mats=["Skin"] * 2 + ["Pants"] * 4,
        )
        side_panel(leg, faces, s, x, bottom)
    else:
        r = {"stout": 0.301, "plump": 0.245, "broad": 0.236, "wide": 0.245}.get(body, 0.211)
        # Wide trousers gather over the shoe. Flared ones are narrow at the thigh.
        wide = {"wide": 0.16, "flared": 0.48}.get(shorts, 0.0)
        r *= 0.92 if shorts == "flared" else 1
        faces = leg.loft(
            [
                (z, r * (w + wide * step(0.9, 0.4, z)), r * (d + wide * step(0.9, 0.4, z)))
                for z, w, d in (
                    (0.23, 0.88, 0.90),
                    (0.24, 1.01, 1.04),
                    (0.28, 1.02, 1.05),
                    (0.35, 0.98, 1),
                    (0.57, 1.20 if stout else 0.99, 1.1),
                    (0.74, 1.265 if stout else 1.06, 1.10),
                    (0.89, 0.99, 0.89),
                    (0.96, 0.68, 0.68),
                )
            ],
            x=x,
            power=0.90,
            mats=["Ankles"] * 3 + ["Pants"] * 4 if bottom.get("cuff_colour") else None,
        )
        side_panel(leg, faces, s, x, bottom)

    extra = []
    if bottom.get("warmers"):
        # Thick knitted tubes, in three rolls.
        tube = Part(["LowerLeg." + side], "Warmers")
        rolls = [(0.17, 0.12)]
        for z in (0.19, 0.28, 0.37, 0.46, 0.55)[: bottom.get("rolls", 3)]:
            rolls += [(z, 0.176), (z + 0.03, 0.196), (z + 0.06, 0.196), (z + 0.085, 0.178)]
        tube.loft([(z, r, r * 1.03) for z, r in [*rolls, (rolls[-1][0] + 0.005, 0.12)]], x=x)
        extra.append(tube)
    if bottom.get("socks"):
        # On the shin, so that the ankle can bend out of it. The shoe's collar hides the end.
        sock = Part(["LowerLeg." + side], "Socks")
        sock.loft(
            [
                (0.20, 0.10, 0.10),
                (0.20, 0.158, 0.164),
                (0.365, 0.160, 0.166),
                (0.385, 0.156, 0.162),
                (0.385, 0.10, 0.10),
            ],
            x=x,
        )
        extra.append(sock)
    if bottom.get("anklets"):
        ring = Part(["LowerLeg." + side], "Anklets")
        ring.loft([(z, r, r) for z, r in ((0.27, 0.12), (0.27, 0.175), (0.30, 0.19), (0.34, 0.175), (0.34, 0.12))], x=x)
        extra.append(ring)
    if sandals:
        return [leg, *extra, foot_part(side, x), sandal_part(side, x)]
    if barefoot:
        return [leg, *extra, foot_part(side, x)]
    pieces = isinstance(trainers, dict)
    shoe = Part(["Foot." + side], "Shoes", "feet")
    w = 0.294 if stout else (0.213 if not skirt else 0.18)
    depth = 0.36 if stout else 0.27
    faces = shoe.loft(
        [
            (h, w * r, depth * d, x, y)
            for h, r, d, y in (
                (-0.015, 0.71, 0.72, -0.065),
                (-0.012, 0.91, 0.90, -0.065),
                (0.017, 0.98, 0.98, -0.065),
                (0.071, 1, 1, -0.065),
                (0.135, 0.956, 0.938, -0.059),
                (0.19, 0.865, 0.73, -0.017),
                (0.214, 0.765, 0.61, 0.02),
                (0.212, 0.64, 0.48, 0.02),
            )
        ],
        16,
        power=0.81,
        mats=["Accent"] * 3 + ["Shoes"] * 4 if trainers and not pieces else None,
    )
    if pieces:
        for f in faces:
            if piece := shoe_material(f, x, depth):
                shoe.face_mat[f] = piece
    if trainers:
        strap = Part(shoe.bones, "Lace" if pieces else "Accent", "feet")
        strap.sweep(
            [
                (x + u, y, z, 0.032, 0.04)
                for u, y, z in (
                    (-0.15, -0.155, 0.12),
                    (-0.11, -0.216, 0.15),
                    (0, -0.234, 0.17),
                    (0.11, -0.216, 0.15),
                    (0.15, -0.155, 0.12),
                )
            ]
        )
        extra.append(strap)
    return [leg, shoe, *extra]


def foot_part(side, x):
    """A bare foot, with a big toe on the inside."""
    foot = Part(["Foot." + side], "Skin", "feet")
    foot.loft(
        [
            (h, 0.185 * r, 0.25 * d, x, y)
            for h, r, d, y in (
                (-0.015, 0.74, 0.76, -0.05),
                (0.0, 0.94, 0.95, -0.05),
                (0.05, 1, 1, -0.05),
                (0.10, 0.93, 0.90, -0.03),
                (0.16, 0.82, 0.70, 0.02),
                (0.24, 0.72, 0.50, 0.01),
                (0.30, 0.66, 0.44, 0.01),
            )
        ],
        16,
        power=0.88,
    )
    inside = -math.copysign(1, x)
    for u, y, r in ((0.105, -0.285, 0.062), (0.025, -0.300, 0.048), (-0.050, -0.285, 0.044), (-0.115, -0.250, 0.040)):
        foot.oval((x + inside * u, y, 0.045), (r, r * 1.15, r), 8, 6)
    return foot


def sandal_part(side, x):
    """A sole that stands out round a bare foot, with a broad strap over it and one behind the heel."""
    sandal = Part(["Foot." + side], "Shoes", "feet")
    sandal.loft(
        [
            (h, 0.215 * k, 0.295 * k, x, -0.06)
            for h, k in ((-0.02, 0.90), (-0.012, 0.98), (0.02, 1.0), (0.035, 0.96), (0.035, 0.6))
        ],
        16,
        power=0.85,
    )
    for y, high, wide in ((-0.17, 0.13, 0.075), (0.02, 0.235, 0.045)):
        rows = []
        for i in range(13):
            a = math.pi * (i / 12)
            u, v = math.cos(a), signed_pow(math.sin(a), 0.7)
            rows.append(
                [
                    (x + (0.195 + out) * u, y + dy, 0.01 + (high + out) * v)
                    for out, dy in ((0.0, -wide), (0.03, -wide * 0.9), (0.03, wide * 0.9), (0.0, wide))
                ]
            )
        sandal.surface(rows)
    return sandal


def coat_parts(w, d):
    """Open front with a return on the inside of both edges, not a cut cylinder."""
    coat = Part(TORSO, "Coat", "hem")
    rows = []
    for z, width, depth, gap in (
        (0.55, 1.27, 1.35, 0.18),
        (0.56, 1.30, 1.38, 0.17),
        (0.61, 1.30, 1.38, 0.17),
        (1, 1.23, 1.33, 0.15),
        (1.40, 1.16, 1.29, 0.15),
        (1.75, 1.13, 1.25, 0.18),
        (1.93, 0.96, 1.1, 0.23),
        (1.99, 0.65, 0.92, 0.21),
    ):
        rx, ry = width * w, depth * d
        start = math.asin(gap / rx)
        samples = [start, start + 0.07] + [start + (math.tau - 2 * start) * i / 20 for i in range(1, 20)]
        samples += [math.tau - start - 0.07, math.tau - start]
        row = []
        for offset, path in ((0, samples), (0.045, reversed(samples))):
            for a in path:
                row.append(((rx - offset) * math.sin(a), 0.02 - (ry - offset) * math.cos(a), z))
        rows.append(row)
    coat.surface(rows, folded=True)
    parts = [coat]

    def patch(outline, s):
        # A rounded welt all the way around the pattern, following the coat.
        piece = Part(TORSO, "Coat", "hem")
        cx, cz = (sum(q) / len(q) for q in zip(*outline))
        border = []
        for i, p in enumerate(outline):
            for other in (outline[i - 1], outline[(i + 1) % len(outline)]):
                border.append(tuple(0.90 * a + 0.10 * b for a, b in zip(p, other)))
        rings = []
        for scale, offset in ((0.75, -0.023), (1, -0.008), (1, 0.032), (0.90, 0.04), (0.47, 0.04)):
            row = []
            for u, v in border:
                x, z = cx + (u - cx) * scale, cz + (v - cz) * scale
                rx = w * (1.30 - 0.18 * step(0.52, 1.69, z) - 0.25 * step(1.86, 2, z))
                ry = d * (1.38 - 0.13 * step(0.52, 1.69, z) - 0.28 * step(1.86, 2, z))
                y = 0.02 - ry * math.sqrt(max(0.12, 1 - (x / rx) ** 2))
                row.append((s * x, y - offset, z))
            rings.append(row)
        piece.surface(rings)
        parts.append(piece)

    for s in (-1, 1):
        patch([(0.31, 1.97), (0.40, 1.77), (0.29, 1.73), (0.20, 1.78), (0.186, 1.98)], s)
        patch([(0.19, 1.82), (0.36, 1.64), (0.16, 1.20), (0.142, 1.42)], s)
        patch([(0.30, 1.03), (0.503, 1.03), (0.51, 0.72), (0.29, 0.72)], s)
    # A half belt on the back, with a button at both ends.
    back = Surface(coat)
    parts.append(panel(back, "Coat", [(1.20, 0.25), (1.18, 0.27), (1.08, 0.27), (1.06, 0.25)], 0.028, 7, BACK))
    for s in (-1, 1):
        button = Part(TORSO, "Coat", "hem")
        button.oval(back.hit((s * 0.21, 0.02, 1.13), BACK)[0] + BACK * 0.035, (0.034, 0.02, 0.034), 10, 6)
        parts.append(button)
    return parts
