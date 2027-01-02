"""Stitched seams, and prints, drawn in a texture instead of modelled.

A hat is a lathe shape, so its texture is unrolled: u runs round it and v along the profile,
from the top of the crown down and out over the brim. One panel, a quarter of the way round,
is drawn and repeats four times. The rows are drawn at their true width on the cloth: a double
row beside a seam stays parallel to it up to the top of the crown.
"""

import math

import numpy as np

PANELS = 4
SIZE = (512, 1024)
# In head radii: the thread, one stitch and the gap after it.
THREAD, STITCH, GAP = 0.013, 0.075, 0.045
# How far the rows run from the seam between two panels.
BESIDE = 0.075


class Stitching:
    material = None  # the piece's own

    def __init__(self, thread):
        self.thread = thread
        self.pieces, self.length = [], 0.0
        self.uv = {}

    def cover(self, part, profile, seams=False, rings=(), pole=False):
        """Lay the pattern on a loft. rings are distances from the profile's widest point."""
        points = [(z, (rx + ry) / 2) for z, rx, ry in profile]
        along = [points[0][1] if pole else 0.0]
        for (z0, r0), (z1, r1) in zip(points, points[1:]):
            along.append(along[-1] + math.hypot(z1 - z0, r1 - r0))
        start = self.length
        edge = along[max(range(len(points)), key=lambda i: points[i][1])]
        s, r = ([0.0, *along], [0.0, *(p[1] for p in points)]) if pole else (along, [p[1] for p in points])
        self.pieces.append((start, s, r, seams, [edge + d for d in rings]))
        self.length += along[-1] + 0.1

        part.stitching = self
        part.bm.verts.ensure_lookup_table()
        n = (len(part.bm.verts) - 2) // len(profile)
        place = {}
        for i, v in enumerate(part.bm.verts):
            if i < n * len(profile):
                _, rx, ry = profile[i // n]
                turn = math.atan2(v.co.x / rx, -(v.co.y - 0.02) / ry) / math.tau % 1.0
                place[v] = turn * PANELS, start + along[i // n]
            else:
                # The middle of an end: it has no longitude of its own.
                place[v] = None, start + (0.0 if pole and i == n * len(profile) else along[-1])
        for f in part.bm.faces:
            turns = [place[v][0] for v in f.verts if place[v][0] is not None]
            wraps = max(turns) - min(turns) > PANELS / 2
            turns = [t + PANELS if wraps and t < PANELS / 2 else t for t in turns]
            middle = sum(turns) / len(turns)
            turns = iter(turns)
            self.uv[f] = [(middle if place[v][0] is None else next(turns), place[v][1]) for v in f.verts]

    def corners(self, face):
        return [(u, v / self.length) for u, v in self.uv[face]]

    def draw(self, cloth):
        """The texture as rows of sRGB pixels, from the bottom up."""
        width, tall = SIZE
        u = ((np.arange(width) + 0.5) / width)[None, :]
        v = ((np.arange(tall) + 0.5) / tall * self.length)[:, None]
        thread, dimple, fold = (np.zeros((tall, width)) for _ in range(3))
        pixel = self.length / tall

        def row(across, along, here):
            # Round-ended stitches, and the cloth that they pull in.
            beyond = np.maximum(0, np.abs(along - STITCH / 2) - (STITCH / 2 - THREAD))
            cover = np.clip((THREAD - np.hypot(across, beyond)) / pixel + 0.5, 0, 1)
            np.maximum(thread, cover * here, out=thread)
            np.maximum(dimple, np.exp(-((across / 0.026) ** 2)) * here, out=dimple)

        for start, s, r, seams, rings in self.pieces:
            here = (v >= start - 0.05) & (v < start + s[-1] + 0.05)
            radius = np.interp(v - start, s, r)
            quarter = math.tau / PANELS * radius
            if seams:
                # The seam runs down the middle of the drawn panel, between two of the cloth's.
                across = np.abs(u - 0.5) * quarter
                np.maximum(fold, np.clip((0.007 - across) / pixel + 0.5, 0, 1) * here, out=fold)
                np.maximum(dimple, 0.8 * np.exp(-((across / 0.02) ** 2)) * here, out=dimple)
                row(across - BESIDE, (v - start) % (STITCH + GAP), here)
            for ring in rings:
                round_ = math.tau / PANELS * np.interp(ring, s, r)
                step = round_ / round(round_ / (STITCH + GAP))
                row(v - start - ring, (u * round_) % step, here)

        img = np.ones((tall, width, 4), np.float32)
        cloth, dark = np.array(cloth), np.array(self.thread)
        shade = cloth + (dark - cloth) * (0.38 * dimple)[..., None]
        shade += (dark * 0.8 - shade) * (0.85 * fold)[..., None]
        img[..., :3] = shade + (dark - shade) * thread[..., None]
        return img


class Weave(Stitching):
    """Plaited straw: broad strands that pass over and under each other, all over a hat."""

    STRAND = 0.115  # in head radii

    def draw(self, cloth):
        width, tall = SIZE
        u = ((np.arange(width) + 0.5) / width)[None, :]
        v = ((np.arange(tall) + 0.5) / tall * self.length)[:, None]
        shade = np.zeros((tall, width))
        for start, s, r, _, _ in self.pieces:
            here = (v >= start - 0.05) & (v < start + s[-1] + 0.05)
            along = (v - start) / self.STRAND
            row = np.floor(along)
            # Fewer strands where the hat is narrow, a whole number of them in each panel.
            radius = np.interp((row + 0.5) * self.STRAND, s, r)
            count = np.maximum(1, np.round(math.tau / PANELS * radius / (1.7 * self.STRAND)))
            across = u * count + 0.5 * (row % 2)
            # Dark in the gaps between the strands, and where one dives under the next.
            gap = np.maximum(np.abs(along - row - 0.5), 0.92 * np.abs(across - np.floor(across) - 0.5))
            shade += here * (np.clip((gap - 0.30) / 0.20, 0, 1) ** 2 + 0.16 * (np.floor(across) + row) % 2 * 0.5)
        img = np.ones((tall, width, 4), np.float32)
        cloth, dark = np.array(cloth), np.array(self.thread)
        img[..., :3] = cloth + (dark - cloth) * np.clip(shade, 0, 1)[..., None]
        return img


class Blossoms(Stitching):
    """Big flowers with five petals, printed all over a skirt. thread is their colour."""

    # Each one's place in the panel, how far down the cloth it is, and its size in the model's units.
    FLOWERS = ((0.27, 0.30, 0.115), (0.76, 0.47, 0.135), (0.24, 0.72, 0.145))

    def draw(self, cloth):
        width, tall = 512, 512
        u = ((np.arange(width) + 0.5) / width)[None, :]
        v = ((np.arange(tall) + 0.5) / tall * self.length)[:, None]
        cover = np.zeros((tall, width))
        for start, s, r, _, _ in self.pieces:
            quarter = math.tau / PANELS * np.interp(v - start, s, r)
            for place, down, size in self.FLOWERS:
                x, y = (u - place) * quarter, v - start - down
                petals = 0.42 + 0.58 * np.abs(np.cos(2.5 * np.arctan2(y, x))) ** 0.8
                far = np.hypot(x, y) / size
                flower = np.clip((petals - far) * size / (self.length / tall) + 0.5, 0, 1)
                # The cloth shows again in the eye of the flower.
                np.maximum(cover, flower * np.clip((far - 0.16) * 30, 0, 1), out=cover)
        img = np.ones((tall, width, 4), np.float32)
        img[..., :3] = np.array(cloth) + (np.array(self.thread) - np.array(cloth)) * cover[..., None]
        return img


class BandPrint:
    """Half a Poké Ball on the front of a hat's band, cut off by the band's top edge.

    u runs round the head, as far as REACH to either side, and v from the band's top edge down.
    The texture covers the band's own faces only, which are one material of a bigger piece.
    """

    material = "Band"
    REACH = 1.2  # radians
    SIZE = (1024, 512)
    # Half width in radians, and how far down the band it reaches.
    BALL, BUTTON = (0.60, 0.74), (0.26, 0.34)

    def __init__(self, colour):
        self.colour = colour
        self.uv = {}

    def cover(self, face, places):
        """places are the (longitude, distance down the band) of the face's corners."""
        self.uv[face] = [
            (0.5 + 0.5 * max(-1, min(1, a / self.REACH)), 0.02 + 0.96 * max(0, min(1, t))) for a, t in places
        ]

    def corners(self, face):
        return self.uv.get(face) or [(0, 0)] * len(face.verts)

    def draw(self, cloth):
        width, tall = self.SIZE
        a = (((np.arange(width) + 0.5) / width) * 2 - 1)[None, :] * self.REACH
        t = (((np.arange(tall) + 0.5) / tall - 0.02) / 0.96)[:, None]

        def inside(half, down):
            far = np.hypot(a / half, t / down)
            return np.clip((1 - far) * half * width / (2 * self.REACH) + 0.5, 0, 1)

        cover = inside(*self.BALL) * (1 - inside(*self.BUTTON))
        img = np.ones((tall, width, 4), np.float32)
        img[..., :3] = np.array(cloth) + (np.array(self.colour) - np.array(cloth)) * cover[..., None]
        return img
