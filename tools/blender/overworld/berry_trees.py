"""The berry trees people plant in soft soil (graphics/object_events/pics/berry_trees), all thirty kinds.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/berry_trees.py \\
        [-- OUTDIR] [--blend FILE] [--only KIND,...]       # -> godot/assets/overworld/berry_<kind>.glb

One GLB per kind with a mesh for each stage the game draws differently: `taller`, `flowering` and `berries`.
berry_early.glb has the two stages all kinds share: `planted`, a heap of soil, and `sprouted`.

Several berries share a kind's picture (NANAB grows on an Iapapa tree): the kinds are the pictures' names. What a
plant is made of comes from interior/plants.py. Flowers and berries are given by where they are in the sprite, seen from the
front, and lie on whatever is there. Units are tiles, the front faces -Y, the origin is the plant's foot.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "interior"))
import kit  # noqa: E402
from plants import UP, Paint, Plant, way  # noqa: E402

STAGES = ("taller", "flowering", "berries")
COLOURS = {
    "silver": ("#65658f", "#9c9cc4", "#c9c9e2", "#e4e4f2"),
    "lavender": ("#5a5c96", "#8587c0", "#a9abdc", "#c9caec"),
    "forest": ("#0c2c0c", "#12451a", "#1f6420", "#2f7d26"),
    "lime": ("#2c6410", "#4f9210", "#7cc212", "#a6dc2c"),
    "rust": ("#4c1408", "#8a3424", "#b85038", "#d2694c"),
    "peach": ("#a85e48", "#dc8c68", "#f7b888", "#ffd2aa"),
    "cream": ("#b87052", "#f0b284", "#ffd6ac", "#ffeed6"),
    "red": ("#66001c", "#b40c30", "#d83244", "#ee6a5e"),
    "aspear": ("#5c0018", "#a80830", "#cc1438", "#dc3450", "#ffc49c"),
    "flame": ("#6a0820", "#b81c38", "#de4450", "#ec6a60", "#ffc498"),
    "crimson": ("#4c0016", "#7a0c24", "#981a34", "#ae2c40"),
    "plum": ("#2c0a18", "#481626", "#622436", "#7a3444"),
    "gold": ("#96580a", "#dc960e", "#fcc41c", "#ffde58"),
    "brown": ("#542a1c", "#7e4a30", "#a56a44", "#c48a60"),
    "tan": ("#8a4a3e", "#cc8e5c", "#f0c084", "#ffd8a4"),
    "oak": ("#6a3c22", "#a06a3e", "#cc9058", "#e2ac74"),
    "pink": ("#96405a", "#d2647c", "#f28a9c", "#ffb0ba"),
    "rose": ("#a04a5c", "#dc7480", "#f69c9c", "#ffcfae"),
    "magenta": ("#5c2450", "#96386e", "#bc5490", "#dc84b0"),
    "wine": ("#3c1a30", "#64284c", "#84385f", "#9c4c74"),
    "sky": ("#2a5488", "#4c86c0", "#74aee6", "#a4d2fa"),
    "blue": ("#1c3c70", "#3c74b4", "#5c9ad8", "#8cc4f4"),
    "navy": ("#101c44", "#1c3268", "#30529a", "#5a82c4"),
    "olive": ("#2c2c16", "#46462a", "#5e5a38", "#787048"),
    "moss": ("#4c4c1e", "#787434", "#a09848", "#beb466"),
    "white": ("#a8a8b8", "#e2e2ea", "#f8f8fa", "#ffffff"),
    "coral": ("#a83c3c", "#dc6454", "#f28470", "#ffaa90"),
    "soil": ("#6a3a30", "#96604a", "#c0846a", "#dc9e80"),
    "peel": ("#e8748c", "#f490a0", "#fcc850", "#ffdc50"),
}


def foot(p, ramp, wide=0.27, high=0.09, lobes=0):
    """What the plant stands on: a flat mound, or roots spreading in `lobes`."""
    if not lobes:
        return p.ball((0, 0, high * 0.35), (wide, wide, high), ramp, shade=(0.1, 0.8), turns=20, rows=8)
    balls = [((0, 0, high * 0.6), (wide * 0.55, wide * 0.55, high))]
    for k in range(lobes):
        out = way(-90 + 180 / lobes + 360 * k / lobes)
        balls.append((tuple(out * wide * 0.62 + UP * high * 0.25), (wide * 0.38, wide * 0.38, high * 0.7)))
    return p.clump(balls, ramp, melt=0.03, shade=(0.15, 0.85), turns=24, rows=8)


def pot(p, ramp, wide=0.25, high=0.15):
    p.ball((0, 0, high * 0.75), (wide, wide, high), ramp, shade=(0.1, 0.9), turns=18, rows=10)


def cluster(p, at, count, wide, size, ramp, **ball):
    """Balls crowded round a place, the middle one in front."""
    at = np.asarray(at, float)
    p.ball(at + (0, -wide * 0.5, wide * 0.25), size, ramp, turns=10, rows=7, **ball)
    for k in range(count):
        out = way(90 + 360 * k / count)
        p.ball(at + (out[0] * wide, 0, out[1] * wide), size, ramp, turns=10, rows=7, **ball)


def cheri(p, stage):
    foot(p, "forest", 0.26, 0.10)
    p.stem([(0, 0, 0), (0, 0, 0.25), (0, 0, 0.70)], [0.13, 0.075, 0.07], "lime", shade=(0.35, 0.75))
    leaf = {"thick": 0.28, "droop": 62}
    p.whorl(7, 0.66, 0.36, 0.26, "lime", lift=-6, turn=25, **leaf)
    p.whorl(7, 0.76, 0.46, 0.32, "silver", lift=6, **leaf)
    p.whorl(7, 0.88, 0.47, 0.29, "lime", lift=18, turn=25, **leaf)
    p.whorl(7, 0.99, 0.42, 0.29, "silver", lift=30, **leaf)
    p.whorl(5, 1.08, 0.33, 0.25, "lime", lift=48, turn=36, **leaf)
    p.whorl(3, 1.10, 0.27, 0.19, "silver", r=0.05, lift=64, droop=-54, turn=60, thick=0.4)
    spots = [(-0.20, 0.86), (0.13, 0.98), (0.27, 0.74)]
    if stage == "flowering":
        p.flowers(spots[:2], 0.21, "white", "red")
    if stage == "berries":
        p.berries(spots, 0.095, "rust")


def chesto(p, stage):
    foot(p, "olive", 0.31, 0.09)
    p.stem([(0, 0, 0), (0, 0, 0.4)], [0.085, 0.07], "moss")
    p.ball((0, 0, 0.78), (0.25, 0.25, 0.42), "pink", shade=(0, 0.4))
    leaf = {"shape": "round", "thick": 0.5, "droop": 70, "shade": (0.05, 1)}
    for k, (z, r) in enumerate(((0.50, 0.15), (0.65, 0.20), (0.80, 0.21), (0.95, 0.18), (1.08, 0.11))):
        p.whorl(9 - (k == 4) * 3, z, 0.24, 0.21, "rose", r=r, turn=20 * (k % 2), lift=12 + 9 * k, uneven=2, **leaf)
    p.ball((0, 0, 1.20), (0.10, 0.10, 0.09), "rose")
    spots = [(-0.18, 0.62), (0.15, 0.90)]
    if stage == "flowering":
        p.flowers(spots, 0.25, "white", "sky", count=4)
    if stage == "berries":
        p.berries(spots, 0.115, "navy")


def pecha(p, stage):
    blade = {"shape": "blade", "edge": "forest", "thick": 0.3, "cup": 0.25, "shade": (0.2, 1)}
    if stage == "taller":
        p.ball((0, 0, 0.10), (0.27, 0.27, 0.20), "forest", shade=(0.1, 0.8))
        p.whorl(7, 0.18, 0.50, 0.17, "silver", r=0.08, lift=38, droop=62, turn=26, **blade)
        p.whorl(5, 0.22, 0.46, 0.17, "silver", r=0.03, lift=68, droop=50, **blade)
        return
    foot(p, "forest", 0.22, 0.15, lobes=5)
    p.stem([(0, 0, 0.1), (0, 0, 0.35), (0, 0, 0.78)], [0.09, 0.065, 0.075], "forest", shade=(0.5, 0.95))
    p.whorl(7, 0.68, 0.50, 0.17, "silver", r=0.03, lift=20, droop=80, turn=26, **blade)
    p.whorl(6, 0.80, 0.50, 0.17, "silver", r=0.02, lift=62, droop=62, turn=30, **blade)
    if stage == "flowering":
        p.flower((-0.03, -0.17, 0.72), (0, -0.8, 0.6), 0.36, "white", "peach", heart_size=0.4)
    else:
        p.ball((-0.02, -0.15, 0.70), 0.125, "peach")


def rawst(p, stage):
    p.whorl(9, 0.06, 0.30, 0.20, "forest", r=0.12, lift=12, droop=30, thick=0.3)
    if stage == "taller":
        p.ball((0, 0, 0.30), (0.25, 0.25, 0.27), "coral", shade=(0, 0.3))
        p.whorl(9, 0.10, 0.66, 0.27, "coral", r=0.13, lift=22, droop=-150, shape="round", uneven=0.3)
    if stage == "flowering":
        p.whorl(5, 0.08, 0.60, 0.36, "coral", r=0.05, lift=42, droop=-14, turn=36, cup=0.35, thick=0.25)
        p.ball((0, 0, 0.16), (0.16, 0.16, 0.10), "forest")
        for x, y, z in ((-0.10, 0.0, 0.33), (0.10, -0.08, 0.29)):
            p.stem([(x * 0.3, y * 0.3, 0.15), (x, y, z)], [0.03, 0.025], "forest")
            p.flower((x, y, z), (x, -0.5, 0.8), 0.24, "lavender", "white")
    if stage == "berries":
        for azimuth, size in ((-152, 0.42), (-78, 0.38), (-12, 0.45), (62, 0.40), (128, 0.44)):
            p.leaf((0, 0, 0.16), azimuth, size, 0.33, "coral", lift=46, droop=66, thick=0.75)
        for azimuth, size in ((-115, 0.40), (-45, 0.42), (25, 0.36), (95, 0.36), (170, 0.40)):
            p.leaf((0, 0, 0.24), azimuth, size, 0.12, "forest", lift=52, droop=130, thick=0.6, shade=(0.4, 1))
        for x, y, z in ((-0.12, -0.12, 0.40), (0.11, -0.01, 0.44)):
            p.ball((x, y, z), (0.085, 0.085, 0.12), "silver", facing=(x, y * 2 - 0.1, 0.6))
            p.whorl(4, z - 0.09, 0.13, 0.10, "lime", at=(x, y), lift=20, droop=-60)


def aspear(p, stage):
    foot(p, "plum", 0.35, 0.10)
    p.stem([(0, 0, 0.02), (0, 0, 0.45)], [0.13, 0.085], "brown")
    p.ball((0, 0, 0.80), (0.20, 0.20, 0.42), "crimson", shade=(0, 0.4))
    # leaves hang over each other in rows, each pale at its tip
    leaf = {"shape": "round", "thick": 0.34, "droop": 78, "shade": (0.1, 1)}
    rows = ((0.51, 0.12, 8, 0.32, 4), (0.66, 0.14, 8, 0.36, 10), (0.82, 0.13, 7, 0.36, 16), (0.97, 0.10, 6, 0.34, 24))
    for k, (z, r, count, length, lift) in enumerate(rows):
        p.whorl(count, z, length, 0.27, "aspear", r=r, turn=(k % 2) * 180 / count, lift=lift, **leaf)
    p.whorl(5, 1.10, 0.28, 0.23, "aspear", r=0.05, lift=40, **leaf)
    p.whorl(3, 1.16, 0.20, 0.19, "aspear", r=0.01, turn=30, lift=52, **leaf)
    spots = [(-0.27, 0.54), (0.27, 0.54)]
    if stage == "flowering":
        p.flowers(spots, 0.27, "white", "gold", heart_size=0.42)
    if stage == "berries":
        p.berries(spots, (0.115, 0.115, 0.105), "gold")


def leppa(p, stage):
    foot(p, "crimson", 0.29, 0.09, lobes=5)
    petal = {"shape": "round", "thick": 0.32, "shade": (0.25, 1)}
    if stage == "taller":  # still closed, its petals curled in over each other
        p.stem([(0, 0, 0.05), (0, 0, 0.36)], [0.12, 0.10], "cream", shade=(0.2, 0.5))
        p.ball((0, 0, 0.66), (0.29, 0.29, 0.27), "crimson")
        p.whorl(7, 0.38, 0.86, 0.40, "cream", r=0.06, lift=0, droop=-165, uneven=0.4, **petal)
        return
    p.stem([(0, 0, 0.05), (0, 0, 0.3), (0, 0, 0.72)], [0.13, 0.08, 0.11], "cream", shade=(0.2, 0.7))
    middle, first = (0, 0, 0.80), len(p.verts)
    p.whorl(7, 0.78, 0.46, 0.40, "cream", r=0.05, lift=24, droop=62, turn=26, **petal)
    p.ball(middle, (0.17, 0.17, 0.08), "crimson", shade=(0.2, 0.9))
    p.tilt(first, middle, 24)
    up = (0, -0.45, 0.9)
    for x, y, z in ((-0.10, -0.03, 0.93), (0.10, -0.13, 0.89)):
        if stage == "flowering":
            p.flower((x, y, z), up, 0.27, "white", "gold", heart_size=0.42)
        else:
            p.ball((x, y, z), 0.115, "red")
            p.ball((x - 0.03, y - 0.05, z + 0.095), 0.028, "gold", turns=8, rows=6)


def oran(p, stage):
    foot(p, "forest", 0.33, 0.09, lobes=5)
    p.stem([(0, 0, 0), (0, 0, 0.45)], [0.075, 0.065], "peach", shade=(0.2, 0.5))
    p.ball((0, 0, 0.50), (0.12, 0.12, 0.12), "rust", shade=(0.3, 0.8))
    petal = {"thick": 0.24, "cup": 0.22, "shade": (0.3, 1)}
    p.whorl(7, 0.47, 0.50, 0.38, "peach", r=0.05, lift=12, droop=-50, **petal)
    p.whorl(6, 0.50, 0.66, 0.43, "peach", r=0.05, lift=31, droop=-56, turn=30, **petal)
    p.whorl(5, 0.56, 0.80, 0.46, "peach", r=0.05, lift=48, droop=-56, **petal)
    p.whorl(4, 0.62, 0.84, 0.44, "peach", r=0.05, lift=66, droop=-52, turn=45, **petal)
    if stage == "flowering":
        p.flowers([(-0.20, 0.95), (0.15, 0.86), (-0.17, 0.66)], 0.19, "white", "sky", count=4)
    if stage == "berries":
        p.berries([(-0.19, 0.67), (0.22, 0.92)], 0.135, "blue")


def persim(p, stage):
    pot(p, "olive", 0.28, 0.13)
    p.ball((0, 0, 0.58), (0.27, 0.27, 0.30), "sky", shade=(0, 0.2))
    leaf = {"thick": 0.34, "droop": 66}
    p.whorl(8, 0.44, 0.36, 0.29, "sky", r=0.10, lift=2, **leaf)
    p.whorl(8, 0.58, 0.41, 0.32, "sky", r=0.10, lift=20, turn=22, **leaf)
    p.whorl(7, 0.69, 0.38, 0.32, "sky", r=0.08, lift=38, **leaf)
    p.whorl(6, 0.77, 0.32, 0.29, "sky", r=0.04, lift=58, turn=30, **leaf)
    p.whorl(3, 0.86, 0.22, 0.21, "sky", r=0.02, lift=70, **leaf)
    spots = [(-0.27, 0.42), (0.27, 0.42)]
    if stage == "flowering":
        p.flowers(spots, 0.21, "white", "pink")
    if stage == "berries":
        p.berries(spots, 0.115, "pink")


def lum(p, stage):
    p.clump(
        [((-0.05, 0, 0.05), (0.24, 0.22, 0.13)), ((-0.17, -0.06, 0.03), (0.14, 0.13, 0.09))]
        + [((0.12, -0.05, 0.03), (0.15, 0.14, 0.09))],
        "rust",
        turns=22,
        rows=8,
    )
    p.stem([(-0.06, 0, 0.08), (0.10, 0, 0.42), (0.14, 0, 0.75), (0.04, 0, 1.0)], [0.11, 0.075, 0.065, 0.06], "rust")
    for x, y, z, size in ((0.02, 0, 1.16, 0.23), (-0.23, -0.06, 0.78, 0.16)):
        p.stem([(0.08, 0, z - 0.22), (x, y, z - 0.08)], [0.04, 0.05], "rust")
        p.ball((x, y, z), size * 0.93, "lavender", shade=(0, 0.5))
        p.whorl(
            6, z - size * 0.75, size * 2.6, size * 1.2, "silver", at=(x, y), r=0.02, lift=0, droop=-182, shape="round"
        )
        p.whorl(
            6,
            z - size * 0.8,
            size * 1.35,
            size * 0.8,
            "forest",
            at=(x, y),
            r=0.03,
            lift=12,
            droop=50,
            turn=30,
            shade=(0.3, 1),
        )
    p.leaf((0.12, -0.02, 0.80), -20, 0.30, 0.19, "forest", lift=25, droop=70, shade=(0.3, 1))
    if stage == "flowering":
        p.flower((-0.10, -0.24, 0.92), (-0.2, -0.8, 0.6), 0.24, "cream", "lime")
        p.flower((0.22, -0.16, 0.82), (0.3, -0.8, 0.6), 0.24, "cream", "lime")
    if stage == "berries":
        cluster(p, (0.22, -0.16, 0.82), 6, 0.09, 0.062, "lime")


def sitrus(p, stage):
    foot(p, "brown", 0.27, 0.09, lobes=4)
    p.stem([(0, 0, 0.03), (0, 0, 0.25), (0, 0, 0.6)], [0.13, 0.095, 0.08], "brown")
    p.skirt(0.88, 0.44, 0.47, "lavender", "forest", narrow=0.16)
    p.skirt(1.14, 0.68, 0.43, "silver", "forest", narrow=0.12, turn=26, shade=(0.1, 0.85))
    p.skirt(1.42, 0.92, 0.38, "silver", "forest", narrow=0.075, flare=1.9)
    p.ball((0, 0, 1.415), (0.078, 0.078, 0.075), "silver", shade=(0.9, 1))
    spots = [(-0.16, 0.88), (0.20, 0.66)]
    if stage == "flowering":
        p.flowers(spots, 0.30, "white", "coral", heart_size=0.5)
    if stage == "berries":
        p.berries(spots, 0.115, "lime")


def figy(p, stage):
    pot(p, "plum", 0.26, 0.12)
    p.stem([(0, 0, 0.15), (0, 0, 0.55)], [0.10, 0.075], "brown")
    leaf = {"thick": 0.36, "shade": (0.05, 1)}
    p.whorl(7, 0.46, 0.48, 0.33, "flame", r=0.03, lift=0, droop=26, turn=25, **leaf)
    p.whorl(7, 0.58, 0.50, 0.32, "flame", r=0.03, lift=22, droop=26, **leaf)
    p.whorl(6, 0.68, 0.48, 0.31, "flame", r=0.03, lift=44, droop=20, turn=30, **leaf)
    p.whorl(4, 0.74, 0.46, 0.28, "flame", r=0.02, lift=74, droop=10, **leaf)
    if stage == "flowering":
        p.flowers([(-0.08, 0.86), (0.15, 0.72)], 0.24, "white", "coral")
    if stage == "berries":
        at, _ = p.spot(0.0, 0.90, -0.02)
        p.whorl(5, at[2] - 0.08, 0.22, 0.13, "white", at=at[:2], lift=40, droop=-60, shape="round", thick=0.6)


def wiki(p, stage):
    p.clump([((0, 0, 0.05), (0.15, 0.15, 0.09)), ((0, 0, 0.16), (0.09, 0.09, 0.16))], "red", turns=16, rows=9)
    p.stem([(0, 0, 0.15), (0, 0, 0.40)], [0.09, 0.075], "red")
    petal = {"shape": "round", "thick": 0.3, "cup": 0.15, "shade": (0.1, 0.95)}
    p.leaf((0, 0.02, 0.38), 90, 0.72, 0.60, "gold", lift=70, droop=34, **petal)
    for azimuth, roll in ((-22, 22), (-158, -22)):
        p.leaf((0, 0, 0.38), azimuth, 0.58, 0.56, "gold", lift=36, droop=62, roll=roll, **petal)
    for x, y, z in ((-0.14, -0.05, 0.70), (0.13, -0.18, 0.56)):
        if stage == "flowering":
            p.ball((x, y, z), (0.15, 0.15, 0.10), "red", facing=(0, -0.7, 0.7))
            p.flower((x, y - 0.065, z + 0.065), (0, -0.7, 0.7), 0.15, "white", "white", count=4)
        if stage == "berries":
            p.ball((x, y, z), 0.145, "brown", shade=(0.05, 0.75))


def mago(p, stage):
    pot(p, "red", 0.18, 0.14)
    p.ball((0, 0, 0.36), (0.10, 0.10, 0.16), "oak", shade=(0, 0.4))
    few = (0, 0.3, 0.65, 0.9, 1)
    for z, lift, count, length, turn in ((0.30, 10, 5, 0.50, 36), (0.38, 50, 5, 0.58, 0), (0.42, 84, 1, 0.62, 180)):
        for k in range(count):
            azimuth = -90 + turn + 360 * k / count
            p.leaf((0, 0, z), azimuth, length, 0.20, "oak", lift=lift, thick=0.3, shape="round")
            for along, spread, size in ((0.34, 72, 0.25), (0.66, 56, 0.20)):
                at = np.array([0, 0, z]) + way(azimuth, lift) * length * along
                for side in (-1, 1):
                    lobe = {"lift": lift * 0.7, "thick": 0.3, "shape": "round", "shade": (0.45, 0.95), "cuts": few}
                    p.leaf(at, azimuth + side * spread, size, 0.14, "oak", **lobe)
    if stage == "flowering":
        p.flowers([(0.15, 0.74), (-0.22, 0.52)], 0.24, "white", "red")
    if stage == "berries":
        p.berries([(0.13, 0.80), (-0.22, 0.58)], 0.125, "peel", shade=(0, 1))


def aguav(p, stage):
    low = stage == "taller"
    top = 0.20 if low else 0.42
    p.stem([(0, 0, 0), (0, 0, top * 0.5), (0, 0, top)], [0.18 if low else 0.21, 0.11, 0.13], "rust")
    p.whorl(6, top - 0.02, 0.46, 0.25, "lavender", r=0.04, lift=34, droop=80, turn=30, cup=0.2)
    p.whorl(5, top, 0.36, 0.23, "lavender", r=0.02, lift=58, droop=70, cup=0.2)
    if stage == "flowering":
        p.ball((0, 0, 0.76), (0.19, 0.19, 0.30), "lime", shade=(0, 0.75))
        for k in range(18):
            azimuth, lift = -90 + 137.5 * k, -20 + 95 * k / 17
            n = way(azimuth, lift)
            p.ball((0, 0, 0.76) + n * (0.18, 0.18, 0.29), (0.032, 0.032, 0.02), "white", turns=7, rows=5, facing=n)
    if stage == "berries":
        for k in range(34):
            tall = k / 33
            n = way(-90 + 137.5 * k)
            wide = 0.15 * (1 - 0.45 * tall)
            p.ball(n * wide + UP * (0.50 + 0.70 * tall), 0.075, "oak", turns=8, rows=6, shade=(0.05, 0.6 + 0.4 * tall))
        p.ball((0, 0, 1.24), 0.075, "oak", turns=8, rows=6)


def iapapa(p, stage):
    if stage == "taller":
        p.stem([(0, 0, 0), (0, 0, 0.35)], [0.06, 0.05], "brown")
        p.whorl(
            3,
            0.10,
            0.56,
            0.24,
            "plum",
            r=0.02,
            lift=70,
            droop=-24,
            uneven=0,
            turn=60,
            cup=0.4,
            thick=0.3,
            shade=(0.1, 1),
        )
        p.whorl(3, 0.36, 0.40, 0.17, "red", r=0.01, lift=78, droop=-20, uneven=0)
        p.ball((0, 0, 0.55), (0.07, 0.07, 0.20), "red")
        return
    if stage == "flowering":
        foot(p, "plum", 0.32, 0.09)
        p.stem([(0, 0, 0.03), (0, 0, 0.45)], [0.13, 0.10], "brown")
        petal = {"shape": "round", "thick": 0.3, "cup": 0.15}
        p.whorl(7, 0.42, 0.48, 0.36, "gold", r=0.05, lift=16, droop=52, shade=(0, 0.75), **petal)
        p.whorl(6, 0.48, 0.45, 0.36, "gold", r=0.05, lift=44, droop=58, turn=30, **petal)
        # the red spike, tapering and bent over to its pale tip
        bend = [(0, 0, 0.44), (0, 0, 0.72), (-0.04, 0, 0.90), (-0.13, -0.01, 1.03)]
        p.stem(bend, [0.15, 0.14, 0.105, 0.05], "red", shade=(0.1, 0.9))
        p.ball((-0.135, -0.01, 1.035), (0.054, 0.05, 0.05), "peach", facing=(-0.7, 0, 0.7))
        return
    p.stem([(0, 0, 0), (0, 0, 0.45)], [0.07, 0.05], "brown")
    for azimuth in (20, 160, 90):
        p.leaf((0, 0, 0.08), azimuth, 0.46, 0.22, "plum", lift=70, droop=-10, cup=0.4, shade=(0.1, 1))
    p.whorl(5, 0.42, 0.28, 0.15, "peach", r=0.05, lift=20, droop=40, turn=36)
    p.whorl(5, 0.40, 0.22, 0.17, "red", r=0.03, lift=50, droop=-30)
    p.ball((0, 0, 0.70), (0.15, 0.15, 0.27), "coral")
    for row in range(8):
        lift = -48 + 18 * row
        n = max(4, round(11 * np.cos(np.radians(lift))))
        for k in range(n):
            out = way(-90 + 360 * (k + 0.5 * (row % 2)) / n, lift)
            ramp = "gold" if (k + row // 2) % 2 else "coral"
            p.ball((0, 0, 0.70) + out * (0.155, 0.155, 0.275), 0.052, ramp, turns=7, rows=5, shade=(0.35, 0.95))
    p.whorl(3, 0.95, 0.13, 0.09, "crimson", lift=80)


def razz(p, stage):
    p.stem([(0, 0, 0), (0.0, 0, 0.12), (0, 0, 0.5), (0, 0, 1.05)], [0.12, 0.07, 0.055, 0.045], "lime")
    for azimuth in (-120, -30, 60, 150):
        p.leaf((0, 0, 0.03), azimuth, 0.19, 0.12, "lime", lift=20, droop=30, thick=0.6)
    leaf = {"thick": 0.3, "cup": 0.1}
    for z, turn in ((0.52, 45), (0.90, 45)):
        p.whorl(4, z, 0.50, 0.22, "lavender", r=0.02, lift=16, droop=30, turn=turn, **leaf)
        p.whorl(4, z - 0.02, 0.22, 0.12, "lime", r=0.02, lift=24, droop=40, turn=0, **leaf)
    p.leaf((0, -0.02, 0.86), -90, 0.34, 0.21, "lavender", lift=-10, droop=50, **leaf)
    p.leaf((0, 0, 0.98), 90, 0.42, 0.20, "lavender", lift=84, droop=10, thick=0.4)
    if stage != "taller":
        p.flower((0, -0.07, 1.0), (0, -0.7, 0.7), 0.30, "white", "lime", count=8, heart_size=0.5)
    if stage == "berries":
        for x, z in ((-0.17, 0.74), (0.18, 0.44)):
            p.stem([(x * 0.3, -0.05, z + 0.12), (x, -0.13, z + 0.08)], [0.02, 0.02], "lime")
            p.ball((x, -0.14, z), 0.10, "rust", shade=(0.3, 1))


def wepear(p, stage):
    p.whorl(9, 0.05, 0.36, 0.24, "olive", r=0.08, lift=10, droop=30, shape="round", shade=(0.3, 1))
    p.whorl(8, 0.15, 0.40, 0.22, "crimson", r=0.05, lift=14, droop=44, turn=22, shade=(0.2, 1))
    p.whorl(8, 0.26, 0.38, 0.22, "moss", r=0.05, lift=16, droop=44)
    p.stem([(0, 0, 0), (0, 0, 0.6)], [0.14, 0.12], "moss", shade=(0.1, 0.4))
    leaf = {"shape": "round", "cup": 0.2}
    p.whorl(7, 0.38, 0.48, 0.30, "peach", r=0.05, lift=26, droop=36, turn=26, shade=(0.1, 1), **leaf)
    p.whorl(6, 0.48, 0.46, 0.30, "peach", r=0.04, lift=54, droop=30, turn=30, shade=(0.1, 1), **leaf)
    p.whorl(4, 0.56, 0.40, 0.27, "peach", r=0.03, lift=78, droop=16, shade=(0.1, 1), **leaf)
    if stage == "flowering":
        for side in (-1, 1):
            for azimuth, lift in ((-35, 20), (-60, 8), (-10, 34)):
                turned = azimuth if side > 0 else -180 - azimuth
                p.leaf((side * 0.10, -0.12, 0.40), turned, 0.36, 0.21, "white", lift=lift, droop=30, shape="round")
            p.ball((side * 0.15, -0.20, 0.46), 0.06, "pink")
    if stage == "berries":
        for x, y, z in (
            (-0.08, -0.12, 0.88),
            (0.10, -0.10, 0.90),
            (0.0, -0.02, 1.02),
            (0.01, -0.21, 0.76),
            (0, 0.1, 0.9),
        ):
            p.ball((x, y, z), 0.105, "olive", shade=(0.1, 0.9), turns=12, rows=8)


def pomeg(p, stage):
    foot(p, "crimson", 0.31, 0.07)
    low = stage == "taller"
    p.stem([(0, 0, 0.03), (0, 0, 0.14), (0, 0, 0.36)], [0.15, 0.085, 0.10], "peach", shade=(0.35, 0.9))
    wide, rim = (0.36, 0.60) if low else (0.45, 0.66)
    sides = [(0, 0.28), (0.12, 0.285), (wide * 0.62, 0.33), (wide * 0.90, 0.43), (wide, 0.53)]
    inside = [(wide * 0.97, rim - 0.03), (wide * 0.88, rim), (wide * 0.76, rim - 0.02), (wide * 0.5, 0.55), (0, 0.52)]
    p.bowl([*sides, *inside], "red", shade=(0.05, 0.75))
    if low:
        p.ball((0, 0, 0.66), (0.20, 0.20, 0.22), "gold", shade=(0, 0.95))
        return
    p.ball((0, 0, 0.70), (0.17, 0.17, 0.30), "gold", shade=(0, 0.9))
    p.stem([(0, 0, 0.90), (0, 0, 1.06)], [0.06, 0.05], "crimson")
    if stage == "flowering":
        p.flower((0, -0.03, 1.10), (0, -0.6, 0.8), 0.40, "white", "gold", count=4, heart_size=0.45, deep=0.45)
    else:
        p.ball((0, 0, 1.14), (0.14, 0.14, 0.15), "red", shade=(0.3, 1))


def kelpsy(p, stage):
    p.stem([(0, 0, 0), (0, 0, 0.2), (0, 0, 0.45)], [0.05, 0.095, 0.12], "pink", shade=(0.35, 0.6))
    petal = {"thick": 0.28, "cup": 0.15, "shade": (0.05, 0.9)}
    p.whorl(5, 0.38, 0.52, 0.31, "pink", r=0.04, lift=12, droop=50, **petal)
    p.whorl(5, 0.42, 0.68, 0.32, "pink", r=0.03, lift=56, droop=44, turn=36, **petal)
    if stage == "flowering":
        for x in (-0.16, 0.16):
            p.flower((x, -0.31, 0.65), (x * 0.5, -0.8, 0.7), 0.30, "white", "pink", count=7, heart_size=0.45)
    if stage == "berries":
        cluster(p, (0, -0.27, 0.66), 6, 0.115, 0.075, "blue")
        p.ball((0, -0.34, 0.69), 0.08, "navy", shade=(0.3, 1), turns=10, rows=7)


def hondew(p, stage):
    leaf = {"thick": 0.3, "shape": "round", "cup": 0.1}
    p.whorl(6, 0.03, 0.28, 0.19, "magenta", r=0.03, lift=22, droop=44, cup=0.2)
    p.whorl(4, 0.05, 0.24, 0.17, "magenta", r=0.01, lift=55, droop=50, turn=45, cup=0.2)
    p.stem([(0, 0, 0), (0.05, 0, 0.35), (0, 0, 0.75), (-0.06, 0, 1.10)], [0.06, 0.045, 0.042, 0.05], "wine")
    for x, z, azimuth, size in ((0.05, 0.36, -15, 0.26), (0.02, 0.62, -160, 0.30), (0.0, 0.74, -40, 0.24)):
        p.leaf((x, 0, z), azimuth, size, size * 0.62, "magenta", lift=34, droop=60, **leaf)
    for azimuth, size in ((-12, 0.46), (-165, 0.30), (-80, 0.30), (90, 0.32)):
        p.leaf((-0.05, 0, 1.06), azimuth, size, size * 0.68, "magenta", lift=34, droop=66, **leaf)
    if stage == "flowering":
        p.ball((-0.06, 0, 1.24), (0.15, 0.15, 0.20), "white")
        for row in range(7):
            lift = -40 + 18 * row
            for k in range(5):
                n = way(-90 + 72 * (k + 0.5 * (row % 2)), lift)
                at = np.array((-0.06, 0, 1.24)) + n * (0.145, 0.145, 0.195)
                size = 0.055 * max(0.45, np.cos(np.radians(lift)))
                p.ball(at, (size, 0.045, 0.02), "magenta", facing=n, turns=8, rows=5, shade=(0.45, 0.9))
        p.whorl(4, 1.36, 0.12, 0.10, "magenta", r=0.03, at=(-0.06, 0), lift=60, droop=-40)
    if stage == "berries":
        for x, y, z in ((-0.06, -0.06, 1.22), (0.13, -0.18, 1.02), (-0.18, -0.16, 0.98)):
            p.ball((x, y, z), 0.12, "peach")


def grepa(p, stage):
    foot(p, "crimson", 0.19, 0.09, lobes=5)
    p.stem([(0.0, 0, 0.03), (0.02, 0, 0.25), (-0.02, 0, 0.55)], [0.10, 0.065, 0.09], "crimson")
    lobes = [((0, 0, 0.66), (0.20, 0.20, 0.17))]
    around = ((-90, 5), (-30, 12), (25, 25), (90, 10), (150, 20), (205, 5), (-60, 62), (60, 66), (190, 60))
    for azimuth, lift in around:
        n = way(azimuth, lift)
        lobes.append((tuple((0, 0, 0.68) + n * (0.24, 0.24, 0.26)), (0.145, 0.145, 0.145)))
    p.clump(lobes, "red", melt=0.018, turns=44, rows=24, shade=(0.05, 1))
    if stage == "flowering":
        spots = [(-0.24, 0.62), (-0.08, 0.86), (0.13, 0.80), (0.24, 0.58), (0.02, 0.56)]
        p.flowers(spots, 0.20, "gold", "gold", count=4, deep=0.4)
    if stage == "berries":
        p.berries([(-0.14, 0.58), (0.13, 0.66), (0.05, 0.42)], 0.125, "gold")


def tamato(p, stage):
    foot(p, "tan", 0.18, 0.08, lobes=5)
    p.stem([(0, 0, 0.02), (0.02, 0, 0.25), (0, 0, 0.6)], [0.09, 0.062, 0.075], "tan")
    lobes = [((0, 0, 0.84), (0.27, 0.27, 0.28))]
    for count, lift, turn in ((7, -30, 0), (7, 8, 26), (5, 48, 0), (1, 90, 0)):
        for k in range(count):
            n = way(-90 + turn + 360 * k / count, lift)
            lobes.append((tuple((0, 0, 0.85) + n * 0.225), (0.165, 0.165, 0.165)))
    p.clump(lobes, "sky", melt=0.022, turns=44, rows=24, shade=(0, 1))
    if stage == "flowering":
        p.flowers([(-0.24, 0.74), (0.18, 0.62)], 0.17, "white", "sky", count=4)
    if stage == "berries":
        p.berries([(-0.24, 0.76), (0.24, 0.62)], 0.125, "pink")


def cornn(p, stage):
    low = stage == "taller"
    z = 0.30 if low else 0.62
    if not low:
        foot(p, "olive", 0.27, 0.10)
        p.stem([(0, 0, 0.03), (0, 0, 0.6)], [0.10, 0.085], "peach", shade=(0.5, 0.9))
    p.ball((0, 0, z), (0.22, 0.22, 0.20), "pink", shade=(0, 0.4))
    leaf = {"thick": 0.55, "shade": (0, 0.9)}
    p.whorl(8, z - 0.10, 0.44, 0.24, "pink", r=0.05, lift=-14, droop=-10, turn=22, **leaf)
    p.whorl(9, z, 0.47, 0.25, "pink", r=0.05, lift=14, droop=0, **leaf)
    p.whorl(7, z + 0.06, 0.48, 0.24, "pink", r=0.05, lift=42, droop=0, turn=22, **leaf)
    p.whorl(4, z + 0.08, 0.50, 0.23, "pink", r=0.02, lift=72, droop=0, turn=45, **leaf)
    for x, y, tall in ((-0.18, -0.36, 0.80), (0.18, -0.40, 0.68)):
        if stage == "flowering":
            p.flower((x, y, tall), (x, -0.8, 0.7), 0.28, "white", "pink", heart_size=0.42)
        if stage == "berries":
            p.ball((x, y, tall), 0.125, "blue")


def rabuta(p, stage):
    pot(p, "rust", 0.23, 0.16)
    p.whorl(8, 0.26, 0.26, 0.18, "forest", r=0.04, lift=20, droop=40, shade=(0.3, 1))
    petal = {"edge": "forest", "thick": 0.16, "cup": 0.2, "shade": (0.0, 0.95)}
    for azimuth, roll in ((24, 50), (156, -50)):
        p.leaf((0, 0.04, 0.24), azimuth, 0.88, 0.56, "lavender", lift=60, droop=-22, roll=roll, **petal)
    p.whorl(5, 0.32, 0.20, 0.12, "navy", r=0.02, lift=58, droop=20, shade=(0.4, 1))
    if stage == "flowering":
        p.flower((-0.08, -0.17, 0.50), (-0.1, -0.8, 0.6), 0.32, "peach", "cream", count=4)
    if stage == "berries":
        for x, y, z in ((-0.13, -0.16, 0.46), (0.05, -0.18, 0.54), (-0.02, -0.22, 0.36), (0.14, -0.16, 0.40)):
            p.ball((x, y, z), 0.095, "lime")


def nomel(p, stage):
    p.stem([(0, 0, 0), (0, 0, 0.4), (0.02, 0, 0.75)], [0.08, 0.055, 0.045], "brown")
    leaf = {"thick": 0.26, "cup": 0.12, "shade": (0.05, 0.95)}
    p.whorl(6, 0.10, 0.44, 0.32, "gold", r=0.02, lift=22, droop=52, turn=30, **leaf)
    p.whorl(5, 0.40, 0.42, 0.30, "gold", r=0.02, lift=30, droop=56, turn=0, **leaf)
    p.whorl(3, 0.62, 0.34, 0.25, "gold", r=0.02, lift=44, droop=50, turn=60, **leaf)
    p.leaf((0.02, 0, 0.72), 50, 0.56, 0.36, "gold", lift=62, droop=30, **leaf)
    p.leaf((0.0, 0, 0.72), 160, 0.30, 0.22, "gold", lift=50, droop=50, **leaf)
    if stage == "flowering":
        p.flowers([(-0.07, 0.62), (0.13, 0.50), (-0.13, 0.40), (0.08, 0.26)], 0.17, "white", "pink")
    if stage == "berries":
        for x, y, z in ((-0.12, -0.17, 0.64), (0.13, -0.20, 0.53), (-0.06, -0.28, 0.40)):
            p.ball((x, y, z), 0.115, "plum", shade=(0.1, 1))


def spelon(p, stage):
    foot(p, "plum", 0.25, 0.13)
    leaf = {"shape": "round", "thick": 0.42, "cup": 0.12, "shade": (0.1, 1)}
    for azimuth in (-38, -142):  # spread at the foot
        p.leaf((0, 0, 0.14), azimuth, 0.52, 0.30, "peach", lift=22, droop=46, **leaf)
    for azimuth in (28, 152):  # and up behind the flower
        p.leaf((0, 0, 0.16), azimuth, 0.54, 0.30, "peach", lift=58, droop=26, **leaf)
    p.whorl(5, 0.16, 0.26, 0.17, "plum", r=0.05, lift=38, droop=20, turn=36, shade=(0.2, 1))
    if stage == "taller":
        p.whorl(3, 0.18, 0.46, 0.17, "crimson", r=0.05, lift=74, droop=-8, shade=(0.2, 1))
        p.ball((0, 0, 0.50), (0.12, 0.12, 0.32), "red", shade=(0.1, 0.9))
    if stage == "flowering":
        p.stem([(0, 0.02, 0.12), (0, 0.12, 0.5), (0, 0.06, 0.84)], [0.09, 0.065, 0.05], "crimson")
        p.stem([(0, 0.02, 0.15), (0, -0.10, 0.42)], [0.08, 0.05], "crimson")
        # each flower is one plump, smooth ring with its small heart down in the middle
        sides = [(0, -0.13), (0.08, -0.13), (0.16, -0.10), (0.215, -0.04), (0.235, 0.03), (0.22, 0.09)]
        inside = [(0.18, 0.135), (0.135, 0.145), (0.095, 0.125), (0.07, 0.085), (0.06, 0.05), (0, 0.04)]
        for at, tip in (((0, 0.04, 0.92), 18), ((0, -0.14, 0.50), 22)):
            first = len(p.verts)
            p.bowl([*sides, *inside], "white", at=at, shade=(0, 1))
            p.ball(np.add(at, (0, 0, 0.075)), (0.07, 0.07, 0.045), "gold", shade=(0, 0.9))
            p.tilt(first, at, tip)
    if stage == "berries":
        p.stem([(0, 0, 0.15), (0, 0, 0.42)], [0.09, 0.08], "red")
        cone = [((0, 0, 0.45), (0.20, 0.20, 0.12)), ((0, 0, 0.60), (0.15, 0.15, 0.15))]
        p.clump([*cone, ((0, 0, 0.78), (0.09, 0.09, 0.13))], "brown", melt=0.03, shade=(0.05, 0.75))
        for k in range(14):
            tall = k / 13
            n = way(-90 + 137.5 * k)
            at = n * (0.20 - 0.13 * tall) + UP * (0.44 + 0.38 * tall)
            p.ball(at, 0.036, "gold", turns=8, rows=6)


def pamtre(p, stage):
    foot(p, "tan", 0.19, 0.08, lobes=4)
    p.stem([(0, 0, 0.02), (0, 0, 0.3), (0, 0, 0.75)], [0.09, 0.062, 0.075], "tan")
    p.clump([((0, 0, 0.90), (0.24, 0.20, 0.13)), ((0, 0, 0.74), (0.13, 0.13, 0.19))], "pink", shade=(0, 0.7))
    # the crown is a heart: leaves over each other to the right and to the left, none in the middle
    for z, lift, size, wide in ((0.84, 26, 0.46, 0.27), (0.90, 54, 0.52, 0.28), (0.95, 80, 0.54, 0.27)):
        for azimuth in (-42, 0, 42):
            for side in (0, 180):
                turned = azimuth if not side else 180 - azimuth
                p.leaf(
                    (0, 0, z),
                    turned,
                    size,
                    wide,
                    "pink",
                    lift=lift,
                    droop=96,
                    thick=0.4,
                    shape="round",
                    shade=(0, 0.95),
                )
    if stage == "flowering":
        p.flowers([(-0.27, 0.86), (0.23, 0.70)], 0.21, "white", "sky")
    if stage == "berries":
        p.berries([(-0.27, 0.86), (0.23, 0.70)], 0.125, "navy", shade=(0.3, 1))


def durin(p, stage):
    foot(p, "brown", 0.21, 0.09, lobes=5)
    p.stem([(0, 0, 0.02), (0, 0, 0.5)], [0.11, 0.085], "brown")
    p.whorl(9, 0.50, 0.36, 0.24, "forest", r=0.10, lift=2, droop=30, shade=(0.2, 1))
    lobes = [((0, 0, 0.80), (0.27, 0.27, 0.28)), ((0, 0, 1.12), (0.18, 0.18, 0.15))]
    for k in range(7):
        lobes.append((tuple(way(-90 + 360 * k / 7) * 0.26 + UP * 0.62), (0.155, 0.155, 0.13)))
    for k in range(6):
        lobes.append((tuple(way(-60 + 60 * k) * 0.22 + UP * 0.86), (0.15, 0.15, 0.13)))
    for k in range(4):
        lobes.append((tuple(way(-90 + 90 * k) * 0.12 + UP * 1.06), (0.13, 0.13, 0.12)))
    p.clump(lobes, "silver", melt=0.014, turns=48, rows=28, shade=(0, 1))
    if stage == "flowering":
        p.flowers([(-0.10, 0.58)], 0.27, "white", "lime")
        p.flowers([(0.22, 0.76)], 0.20, "white", "lime")
    if stage == "berries":
        p.berries([(-0.17, 0.60), (0.20, 0.78)], 0.115, "lime")


def liechi(p, stage):
    blade = {"shape": "blade", "thick": 0.2, "cup": 0.45, "shade": (0.05, 0.95)}
    p.whorl(4, 0.02, 0.18, 0.12, "forest", r=0.02, lift=30, droop=30, turn=45, shade=(0.4, 1))
    if stage == "taller":
        p.leaf((0, 0, 0), 55, 1.15, 0.28, "lime", lift=76, droop=-10, **blade)
        p.leaf((0, 0, 0), 200, 0.66, 0.32, "lime", lift=78, droop=96, shape="round", thick=0.24, cup=0.2)
        return
    p.leaf((0, 0, 0), 48, 1.50, 0.33, "lime", lift=72, droop=-14, **blade)
    p.leaf((0, 0, 0), 138, 1.30, 0.33, "lime", lift=70, droop=-10, **blade)
    p.leaf((0, 0, 0), -90, 0.46, 0.22, "lime", lift=56, droop=30, **blade)
    ramp, size = ("white", 0.078) if stage == "flowering" else ("rust", 0.105)
    cluster(p, (0, -0.03, 0.56), 5, size * 1.25, size, ramp, shade=(0.25, 1))


def lansat(p, stage):
    pot(p, "olive", 0.27, 0.12)
    p.stem([(0, 0, 0.1), (0, 0, 0.35)], [0.10, 0.10], "brown")
    p.whorl(7, 0.44, 0.38, 0.25, "sky", r=0.08, lift=-18, droop=34, shape="round", shade=(0, 0.75))
    body = [((0, 0, 0.55), (0.33, 0.33, 0.24)), ((0, 0, 0.76), (0.23, 0.23, 0.20)), ((0, 0, 0.94), (0.12, 0.12, 0.16))]
    p.clump([*body, ((0, 0.0, 1.08), (0.045, 0.045, 0.12))], "sky", melt=0.05, shade=(0.1, 1))
    p.whorl(5, 0.72, 0.36, 0.26, "sky", r=0.16, lift=-28, droop=34, shape="round", turn=36, shade=(0.3, 0.95))
    spots = [(-0.26, 0.44), (0.26, 0.44)]
    if stage == "flowering":
        p.flowers(spots, 0.19, "white", "pink")
    if stage == "berries":
        p.berries(spots, 0.125, "pink")


# by kind: what draws it, and how large the taller stage is beside the later ones
KINDS = {
    "cheri": (cheri, 0.88),
    "chesto": (chesto, 0.86),
    "pecha": (pecha, 1),
    "rawst": (rawst, 0.95),
    "aspear": (aspear, 0.84),
    "leppa": (leppa, 0.78),
    "oran": (oran, 0.88),
    "persim": (persim, 0.90),
    "lum": (lum, 0.80),
    "sitrus": (sitrus, 0.90),
    "figy": (figy, 0.86),
    "wiki": (wiki, 0.88),
    "mago": (mago, 0.86),
    "aguav": (aguav, 1),
    "iapapa": (iapapa, 1),
    "razz": (razz, 0.86),
    "wepear": (wepear, 0.86),
    "pomeg": (pomeg, 1),
    "kelpsy": (kelpsy, 0.84),
    "hondew": (hondew, 0.80),
    "grepa": (grepa, 0.86),
    "tamato": (tamato, 0.88),
    "cornn": (cornn, 0.95),
    "rabuta": (rabuta, 0.86),
    "nomel": (nomel, 0.88),
    "spelon": (spelon, 0.95),
    "pamtre": (pamtre, 0.90),
    "durin": (durin, 0.86),
    "liechi": (liechi, 1),
    "lansat": (lansat, 0.88),
}


def planted(p):
    lumps = [
        ((0, 0, 0.02), (0.21, 0.20, 0.17)),
        ((-0.14, -0.06, 0), (0.15, 0.14, 0.12)),
        ((0.15, 0.02, 0), (0.14, 0.15, 0.11)),
    ]
    p.clump([*lumps, ((0.03, -0.14, 0), (0.14, 0.12, 0.10))], "soil", melt=0.015, shade=(0.1, 0.95))


def sprouted(p):
    p.clump([((0, 0, 0.0), (0.17, 0.16, 0.08))], "soil", turns=18, rows=8, shade=(0.1, 0.95))
    p.stem([(0, 0, 0.03), (0, 0, 0.20), (0, 0, 0.36)], [0.05, 0.036, 0.04], "lime")
    for azimuth, size in ((-22, 0.38), (-155, 0.35)):
        p.leaf((0, 0, 0.32), azimuth, size, 0.27, "lime", lift=52, droop=62, shape="round", cup=0.2, shade=(0.2, 1))


def export(name, stages, out, blend):
    """One GLB of a mesh per stage, all painted from one texture."""
    paint = Paint(name, COLOURS)
    made = {}
    for stage, draw in stages.items():
        made[stage] = Plant(paint, name)
        draw(made[stage])
    kit.reset()
    material = paint.material()
    kit.export([plant.object(stage, material) for stage, plant in made.items()], name, out, blend)


def build(kind, stage):
    draw, young = KINDS[kind]

    def drawn(p):
        draw(p, stage)
        if stage == "taller":
            p.scale(young)

    return drawn


if __name__ == "__main__":
    only = None
    if "--only" in sys.argv:
        at = sys.argv.index("--only")
        only = sys.argv[at + 1].split(",")
        del sys.argv[at : at + 2]
    folder, blend = kit.cli(kit.OVERWORLD_OUT)
    if not only or "early" in only:
        export("berry_early", {"planted": planted, "sprouted": sprouted}, folder, blend)
    for kind in KINDS:
        if not only or kind in only:
            export(f"berry_{kind}", {stage: build(kind, stage) for stage in STAGES}, folder, blend)
