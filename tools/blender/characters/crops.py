"""Everyday haircuts: short ones, bobs and what is worn under a hat. The same form as carved.CUTS."""

from locks import CROPPED_SIDE, OPEN_FRINGE, RAGGED_FRINGE, STRAIGHT_FRINGE

# Where the locks start (carved.CROWN): from a parting on the left, on the right or in the
# middle, or all from the forehead, combed back.
LEFT = {"line": (-0.26, -0.50, 0.34), "dip": 0.07}
RIGHT = {**LEFT, "line": (0.26, -0.50, 0.34)}
MIDDLE = {"line": (0.0, -0.50, 0.40), "dip": 0.08}
BACK = {"line": (0.0, -0.50, -0.42), "lap": 0.3}

CROPS = {
    "bowl": dict(fringe=STRAIGHT_FRINGE, side=CROPPED_SIDE, lift=0.11, bulge=0.09),
    # What shows under a hat: short all round.
    "cropped": dict(fringe=OPEN_FRINGE, side=CROPPED_SIDE, lift=0.06, bulge=0.05),
    # A boy's short hair.
    "tuft": dict(
        fringe=[(-66, -30, 0.16, 0.36, 0.52, 0.6), (-30, 6, 0.52, 0.32, 0.50, 0.55), (6, 66, 0.50, 0.30, 0.16, 0.35)],
        side=CROPPED_SIDE,
        lift=0.08,
        bulge=0.09,
        sweep=10,
    ),
    # The same cut with a knife, in rough locks (spikes.choppy).
    "choppy": dict(
        fringe=RAGGED_FRINGE,
        side=[
            (72, 104, 0.12, -0.10, 0.00, 0.5),
            (104, 130, 0.00, -0.46, -0.30, 0.55),
            (130, 156, -0.30, -0.60, -0.40, 0.5),
            (156, 180, -0.40, -0.62, -0.50, 0.6),
        ],
        lift=0.06,
        bulge=0.08,
        flare=(0.05, 0.06),
        sweep=10,
    ),
    # Soft and thick, from the crown down to the ears and the nape.
    "mushroom": dict(
        fringe=[
            (-74, -44, 0.06, -0.02, 0.24, 0.45),
            (-44, -14, 0.24, 0.10, 0.28, 0.6),
            (-14, 22, 0.28, 0.06, 0.26, 0.6),
            (22, 48, 0.26, 0.10, 0.20, 0.6),
            (48, 74, 0.20, -0.02, 0.06, 0.6),
        ],
        side=[
            (74, 108, 0.06, -0.20, -0.10, 0.5),
            (108, 146, -0.10, -0.52, -0.42, 0.5),
            (146, 180, -0.42, -0.62, -0.54, 0.5),
        ],
        lift=0.15,
        bulge=0.12,
        flare=(0.05, 0.16),
        sweep=10,
    ),
    # Short and close, with a few short locks over a high forehead.
    "fluffy": dict(
        fringe=[
            (-70, -40, 0.12, 0.26, 0.50, 0.5),
            (-40, -4, 0.50, 0.36, 0.52, 0.6),
            (-4, 34, 0.52, 0.34, 0.50, 0.6),
            (34, 70, 0.50, 0.24, 0.12, 0.5),
        ],
        side=CROPPED_SIDE,
        lift=0.08,
        bulge=0.09,
        sweep=8,
    ),
    # Combed over neatly from a parting on the left.
    "combed": dict(
        fringe=[(-70, -22, 0.10, 0.16, 0.58, 0.28), (-22, 24, 0.58, 0.30, 0.40, 0.62), (24, 70, 0.40, 0.10, 0.08, 0.6)],
        side=CROPPED_SIDE,
        lift=0.10,
        bulge=0.10,
        crown=LEFT,
    ),
    # The same with more of it, in waves that reach the tops of the ears.
    "wavy": dict(
        fringe=[(-72, -20, 0.06, 0.04, 0.58, 0.26), (-20, 26, 0.58, 0.28, 0.42, 0.6), (26, 72, 0.42, 0.02, 0.04, 0.6)],
        side=[
            (72, 106, 0.04, -0.20, -0.10, 0.5),
            (106, 142, -0.10, -0.50, -0.40, 0.5),
            (142, 180, -0.40, -0.60, -0.52, 0.5),
        ],
        lift=0.14,
        bulge=0.15,
        flare=(0.05, 0.14),
        crown=LEFT,
    ),
    # A schoolboy's: a parting on the left, and all the hair in front thrown to the other side.
    "thrown": dict(
        fringe=[
            (-72, -30, 0.08, 0.12, 0.62, 0.25),
            (-30, 12, 0.62, 0.34, 0.44, 0.7),
            (12, 46, 0.44, 0.10, 0.26, 0.75),
            (46, 78, 0.26, -0.10, 0.02, 0.7),
        ],
        side=[
            (78, 106, 0.06, -0.12, -0.04, 0.5),
            (106, 140, -0.04, -0.48, -0.42, 0.55),
            (140, 180, -0.42, -0.62, -0.54, 0.5),
        ],
        lift=0.13,
        bulge=0.13,
        flare=(0.04, 0.12),
        sweep=16,
        crown=LEFT,
    ),
    # Long, lank and unkempt, falling from a middle parting past the ears.
    "lank": dict(
        fringe=[
            (-76, -48, 0.00, -0.30, 0.10, 0.4),
            (-48, -6, 0.10, 0.12, 0.72, 0.2),
            (-6, 40, 0.72, 0.16, 0.12, 0.8),
            (40, 76, 0.12, -0.34, 0.00, 0.6),
        ],
        side=[
            (76, 102, 0.00, -0.74, -0.52, 0.55),
            (102, 128, -0.52, -0.94, -0.66, 0.45),
            (128, 154, -0.66, -0.86, -0.70, 0.55),
            (154, 180, -0.70, -1.02, -0.80, 0.5),
        ],
        lift=0.10,
        bulge=0.12,
        flare=(0.08, 0.10),
        crown=MIDDLE,
        ears=False,
    ),
    # What is left round a bald forehead: thick at the sides, combed back over the crown.
    "receding": dict(
        fringe=[(-60, -30, 0.20, 0.44, 0.80, 0.4), (-30, 30, 0.80, 0.78, 0.80, 0.5), (30, 60, 0.80, 0.44, 0.20, 0.6)],
        side=[
            (60, 86, 0.20, 0.02, 0.10, 0.5),
            (86, 108, 0.10, -0.10, -0.02, 0.5),
            (108, 144, -0.02, -0.50, -0.42, 0.6),
            (144, 180, -0.42, -0.58, -0.50, 0.5),
        ],
        lift=0.09,
        bulge=0.13,
        flare=(0.04, 0.12),
        crown=BACK,
    ),
    # Combed back from a widow's peak, with sideburns.
    "slicked": dict(
        fringe=[(-64, -20, 0.20, 0.68, 0.60, 0.6), (-20, 20, 0.60, 0.42, 0.60, 0.5), (20, 64, 0.60, 0.68, 0.20, 0.4)],
        side=[
            (64, 84, 0.20, -0.36, -0.02, 0.5),
            (84, 104, -0.02, -0.03, -0.02, 0.5),
            (104, 140, -0.02, -0.52, -0.52, 0.7),
            (140, 180, -0.52, -0.66, -0.60, 0.5),
        ],
        lift=0.08,
        bulge=0.09,
        crown=BACK,
    ),
    # Combed up from the forehead (carved.quiff).
    "quiff": dict(fringe=OPEN_FRINGE, side=CROPPED_SIDE, bulge=0.08, crown=BACK),
    # Layered, with ends that point everywhere.
    "shaggy": dict(
        fringe=RAGGED_FRINGE,
        side=[
            (72, 100, 0.12, -0.10, 0.00, 0.5),
            (100, 122, 0.00, -0.60, -0.36, 0.55),
            (122, 150, -0.36, -0.76, -0.46, 0.4),
            (150, 180, -0.46, -0.70, -0.60, 0.6),
        ],
        flare=(0.10, 0.10),
        sweep=10,
        over=dict(
            fringe=[
                (-70, -34, 0.34, 0.24, 0.56, 0.4),
                (-34, 0, 0.56, 0.38, 0.58, 0.6),
                (0, 34, 0.58, 0.36, 0.52, 0.7),
                (34, 70, 0.52, 0.22, 0.34, 0.6),
            ],
            side=[
                (70, 104, 0.34, 0.04, 0.24, 0.5),
                (104, 136, 0.24, -0.18, 0.06, 0.4),
                (136, 180, 0.06, -0.30, -0.06, 0.55),
            ],
            lift=0.17,
            bulge=0.12,
            flare=(0.10, 0.14),
        ),
    ),
    # Loose, with locks that stand up on top (spikes.tousled).
    "tousled": dict(
        fringe=RAGGED_FRINGE,
        side=[
            (72, 102, 0.12, -0.08, 0.02, 0.5),
            (102, 128, 0.02, -0.46, -0.20, 0.55),
            (128, 154, -0.20, -0.58, -0.34, 0.5),
            (154, 180, -0.34, -0.60, -0.46, 0.6),
        ],
        lift=0.12,
        bulge=0.13,
        flare=(0.12, 0.10),
        sweep=16,
    ),
    # A cloud of soft waves that covers the ears and stands well off the head.
    "cloud": dict(
        fringe=[
            (-70, -36, -0.10, 0.14, 0.44, 0.5),
            (-36, 4, 0.44, 0.36, 0.50, 0.5),
            (4, 36, 0.50, 0.36, 0.42, 0.5),
            (36, 70, 0.42, 0.12, -0.10, 0.5),
        ],
        side=[
            (70, 100, -0.10, -0.62, -0.34, 0.5),
            (100, 126, -0.34, -0.76, -0.44, 0.5),
            (126, 154, -0.44, -0.78, -0.48, 0.5),
            (154, 180, -0.48, -0.80, -0.56, 0.6),
        ],
        lift=0.13,
        bulge=0.11,
        roll=(-0.10, 1.20, 0.26, 0.11, 0.10),
        crown={"groove": 0.35},
        wave=0.05,
        ears=False,
    ),
    # Chin length, with a straight fringe and ends that curve in.
    "bobbed": dict(
        fringe=[
            (-58, -28, -0.16, 0.12, 0.38, 0.6),
            (-28, -4, 0.38, 0.18, 0.40, 0.55),
            (-4, 26, 0.40, 0.12, 0.38, 0.5),
            (26, 58, 0.38, 0.14, -0.16, 0.4),
        ],
        side=[
            (58, 92, -0.16, -0.70, -0.42, 0.5),
            (92, 132, -0.42, -0.82, -0.52, 0.5),
            (132, 180, -0.52, -0.80, -0.60, 0.5),
        ],
        lift=0.14,
        bulge=0.08,
        roll=(-0.22, 1.10, 0.16, 0.12, 0.10),
        ears=False,
    ),
}
