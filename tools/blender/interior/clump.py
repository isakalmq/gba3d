"""Round balls that melt into each other: the crowns of the tree to cut and of some berry trees."""

import math

import numpy as np


class Clump:
    """Balls that melt into each other: each (middle, size), sizes across, deep and up.

    `melt` is how far from each other they start to, `green` the ramp from the clump's underside to its top.
    """

    def __init__(self, balls, melt, green, turns, rows):
        self.middles = np.array([middle for middle, _ in balls], float)
        self.sizes = np.array([size for _, size in balls], float)
        self.melt, self.green, self.turns, self.rows = melt, green, turns, rows

    def outside(self, points):
        """How far each point is outside the clump, below 0 inside it."""
        apart = points[..., None, :] - self.middles
        scaled = np.linalg.norm(apart / self.sizes, axis=-1)
        slope = np.maximum(np.linalg.norm(apart / self.sizes**2, axis=-1), 1e-9)
        far = scaled * (scaled - 1) / slope
        near = far.min(-1, keepdims=True)
        return near[..., 0] - self.melt * np.log(np.exp((near - far) / self.melt).sum(-1))

    def normals(self, points):
        step = 1e-3 * np.eye(3)
        slope = np.stack([self.outside(points + s) - self.outside(points - s) for s in step], -1)
        return slope / np.linalg.norm(slope, axis=-1, keepdims=True)

    def surface(self):
        """Points on it, a row from its top down for each turn: where rays from its middle leave it."""
        polar = np.linspace(0, math.pi, self.rows + 1)[:, None]
        turn = np.arange(self.turns)[None] * math.tau / self.turns
        ways = np.stack([np.sin(polar) * np.cos(turn), np.sin(polar) * np.sin(turn), np.cos(polar) + 0 * turn], axis=-1)
        middle = self.middles.mean(0)
        near, far = np.zeros(ways.shape[:2]), np.ones(ways.shape[:2])
        for _ in range(30):
            half = (near + far) / 2
            inside = self.outside(middle + ways * half[..., None]) < 0
            near, far = np.where(inside, half, near), np.where(inside, far, half)
        return middle + ways * near[..., None]
