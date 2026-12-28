"""Marks that people wear on their clothes and headwear, as raised cloth."""

import math


def magma_mark(part, place):
    """Team Magma's mark: an M like a mountain range, over a round opening.

    Traced from the logo that fills the screen before a battle with them
    (graphics/battle_transitions/team_magma in the decomp), as x from the middle and y from
    the top. place(x, y, lift) puts a point of it, both divided by the mark's width of 204, on
    the cloth.
    """
    ridge = ((-102, 137), (-52, 0), (-21.5, 42), (0, 16), (21.5, 42), (52, 0), (102, 137))

    def top(x):
        for (x0, y0), (x1, y1) in zip(ridge, ridge[1:]):
            if x <= x1:
                return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        return ridge[-1][1]

    def bottom(x):
        # The opening is an oval that narrows again at the foot.
        return 137 if abs(x) >= 34 else 112 - 29 * math.sqrt(1 - (x / 34) ** 2)

    half = [0, 1.5, 11, 20.5, 22.5, 28, 33.5, 35, 44, 50.5, 53.5, 70, 88, 98]
    rows = []
    for x in [-x for x in half[:0:-1]] + half:
        ys = [top(x) + (bottom(x) - top(x)) * t for t in (0, 0.04, 0.35, 0.65, 0.96, 1)]
        lifts = (0.4, 1, 1, 1, 1, 0.4)
        outer = [place(x / 204, y / 204, lift) for y, lift in zip(ys, lifts)]
        rows.append(outer + [place(x / 204, y / 204, -0.5) for y in reversed(ys)])
    part.surface(rows, folded=True)
