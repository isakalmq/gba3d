"""Ground outlines: where two grounds meet, the line between them as the artwork draws it.

A ground class per quarter tile (grounds.py) says what the ground is, but the game draws a
path's edge a pixel or two inside its tile, with corners rounded over a few more. For the
metatiles that show such an edge this gives a class per pixel instead: an outline.

grounds_<game>.json's "edges" says which classes have one, and against what:

  "edges": {"sand": ["grass"], ...}    metatiles of sand can show grass along their sides

The pixels of the ground outside (grass) are those in its colour (the commonest pixel of its
`examples`) joined to the tile's side in a patch of MIN_PATCH or more: the outer ground's
colour is also used for lone specks on the inner ground, and in the gaps of its dotted rim.
The rest of the tile keeps the class of its quarter, except for marks the outer ground has of its
own (the ash soil's dashes): patches up to MAX_MARK that are cut off from the rest. A ground
whose edge fades out in dots of another colour names it in "fades"; it counts as outside too.

Under a cliff's foot the edge is left out (run_on): the artwork ends the sand a pixel before the
rock, where the face covers it, and in 3D that pixel would be a strip of lawn along the rock.

To give more grounds outlines, add them to "edges" (and how the 3D view draws the line, to
native/data/ground_looks.json), then rerun export.py.
"""

from __future__ import annotations

from collections import Counter

SIZE = 16  # a metatile's pixels each way
MIN_PATCH = 4  # pixels; fewer are specks of the inner ground, or gaps in its rim
EDGE = 4  # pixels; the most an edge along a tile's side takes of it
# The halves (0 west, 1 east) of a cliff piece's south side its rock stands along, by its height
# role: a corner's other half is rounded off.
FEET = {("face", "s"): (0, 1), ("corner_out", "ne"): (1,), ("corner_out", "nw"): (0,)}
MAX_MARK = 12  # pixels; the most a mark on the outer ground has


def patches(among: set[int]) -> list[list[int]]:
    """The pixels `among` (indices, row-major) in patches joined side by side."""
    out, left = [], set(among)
    for start in sorted(among):
        if start not in left:
            continue
        left.discard(start)
        patch, todo = [], [start]
        while todo:
            i = todo.pop()
            patch.append(i)
            x, y = i % SIZE, i // SIZE
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                j = ny * SIZE + nx
                if 0 <= nx < SIZE and 0 <= ny < SIZE and j in left:
                    left.discard(j)
                    todo.append(j)
        out.append(patch)
    return out


def outside(pixels: list, colours: set, min_patch: int = MIN_PATCH) -> set[int]:
    """The pixels (indices, row-major) in one of `colours` that are joined, side by side, to
    the edge of the tile in a patch of at least `min_patch`, and the outer ground's own marks
    among them."""
    at_side = {i for i in range(SIZE * SIZE) if i % SIZE in (0, SIZE - 1) or i // SIZE in (0, SIZE - 1)}
    out: set[int] = set()
    for patch in patches({i for i, c in enumerate(pixels) if c in colours}):
        if len(patch) >= min_patch and at_side.intersection(patch):
            out.update(patch)
    if out:
        rest = sorted(patches(set(range(SIZE * SIZE)) - out), key=len)
        out.update(i for patch in rest[:-1] if len(patch) <= MAX_MARK for i in patch)
    return out


def per_pixel(quarters: list[str | None], main: str) -> list[str]:
    """Each pixel's class where a metatile's quarters say it all, `main` for an unknown one."""
    half = SIZE // 2
    return [quarters[y // half * 2 + x // half] or main for y in range(SIZE) for x in range(SIZE)]


def outline(pixels: list, quarters: list[str | None], others: dict[str, set]) -> list[str] | None:
    """A class per pixel of a metatile whose quarters are of the classes `quarters`, where
    `others` gives the colours of each ground it can show along its sides. None if it shows
    none of them."""
    known = [q for q in quarters if q is not None]
    if not known:
        return None
    main = Counter(known).most_common(1)[0][0]
    cells = per_pixel(quarters, main)
    shown = False
    for name, colours in others.items():
        for i in outside(pixels, colours):
            cells[i] = name
            shown = True
    return cells if shown else None


def outer_sides(pixels: list, quarters: list[str | None], inner: dict[str, set], others: dict[str, set]) -> list:
    """The ground past each quarter's outer sides, where the artwork shows the quarter's own
    ground ending there: for nw, ne, sw, se, (past its west or east side, past its north or
    south side), None where its own goes on. A side ends in another ground when more of its
    pixels are of that ground's colours than of the quarter's own (`inner`), which holds for
    a dotted rim too."""
    half = SIZE // 2
    out = []
    for q, cls in enumerate(quarters):
        left, top = q % 2 * half, q // 2 * half
        column = [pixels[(top + k) * SIZE + (SIZE - 1 if left else 0)] for k in range(half)]
        row = [pixels[(SIZE - 1 if top else 0) * SIZE + left + k] for k in range(half)]
        past = []
        for side in (column, row):
            own = sum(c in inner.get(cls, ()) for c in side)
            most = max(sorted(others), key=lambda o: sum(c in others[o] for c in side))
            past.append(most if sum(c in others[most] for c in side) > own else None)
        out.append(tuple(past))
    return out


def run_on(cells: list[str], feet: frozenset[int]) -> list[str]:
    """An outline (outline()) with the ground running on under a cliff's foot north of the tile, in
    those of its two halves (0 west, 1 east) the rock stands along (`feet`): a narrow edge of
    another ground there gives way to what lies south of it. Under a corner of the rock only where
    the tile's ground goes on along the foot: the end of a path stays round."""
    middle = SIZE // 2 * SIZE
    if len(feet) == 1 and cells[middle + (SIZE - 1) * min(feet)] != cells[middle + SIZE // 2]:
        return cells
    out = list(cells)
    for x in range(SIZE):
        below = [out[y * SIZE + x] for y in range(EDGE, SIZE // 2 + 1)]
        if x // (SIZE // 2) in feet and len(set(below)) == 1:
            for y in range(EDGE):
                out[y * SIZE + x] = below[0]
    return out


class Outlines:
    """The outlines of a set of maps, each different one kept once (`found`)."""

    def __init__(self, table, maps, gfx):
        self.table, self.maps, self.gfx = table, maps, gfx
        self.found: list[tuple[str, ...]] = []
        self._index: dict[tuple[str, ...], int] = {}
        self._metatiles: dict[tuple, tuple] = {}
        meet = sorted(set(table.edges) | {o for others in table.edges.values() for o in others})
        for o in meet:
            if not table.examples.get(o):
                raise ValueError(f'edges: "{o}" has no examples to take its colour from')
        self._colours = {o: self._colours_of(o) for o in meet}

    def _ground(self, pri: str, sec: str, mid: int) -> list:
        """A metatile's pixels under people."""
        import grounds as GR
        import rom as R

        attrs = self.maps._attributes(pri if mid < R.METATILES_IN_PRIMARY else sec)
        return GR.under_people(self.gfx, attrs, pri, sec, mid)

    def _colours_of(self, cls: str) -> set:
        """What a ground is mostly drawn in: the commonest pixel of each of its examples."""
        import grounds as GR
        import rom as R

        found = set()
        for example in self.table.examples[cls]:
            ts, mid, quarters = GR.parse_example(example)
            pri, sec = (ts, "") if mid < R.METATILES_IN_PRIMARY else (self._primary_with(ts), ts)
            pixels = self._ground(pri, sec, mid)
            found.add(Counter(c for q in quarters for c in GR.quarter_pixels(pixels, q)).most_common(1)[0][0])
        return found

    def _primary_with(self, secondary: str) -> str:
        """The primary tileset of a map that uses this secondary one."""
        for name in self.maps.list():
            m = self.maps.read(name)
            if self.maps.data.tileset_name(m.secondary) == secondary:
                return self.maps.data.tileset_name(m.primary)
        raise ValueError(f"no map uses {secondary}")

    def of_metatile(self, m, mid: int, feet: frozenset[int] = frozenset()) -> tuple[int | None, list | None]:
        """Metatile `mid` on map `m`: its outline (an index into `found`) and its
        outer_sides(), None for those it hasn't. `feet`: see run_on()."""
        import grounds as GR
        import rom as R

        pri, sec = self.maps.data.tileset_name(m.primary), self.maps.data.tileset_name(m.secondary)
        quarters = self.table.of_metatile(pri if mid < R.METATILES_IN_PRIMARY else sec, mid, m.name)
        if quarters is None:
            return None, None
        quarters = [None if q == GR.COVERED else q for q in quarters]
        others = sorted({o for q in quarters if q for o in self.table.edges.get(q, ())})
        if not others:
            return None, None
        key = (pri, sec, mid, tuple(quarters), feet)
        if key not in self._metatiles:
            pixels, colours = self._ground(pri, sec, mid), {o: self._colours[o] for o in others}
            fades = set().union(*(self.table.fades.get(q, ()) for q in quarters if q))
            cells = outline(pixels, quarters, {o: c | fades for o, c in colours.items()})
            main = Counter(q for q in quarters if q).most_common(1)[0][0]
            sides = outer_sides(pixels, [q or main for q in quarters], self._colours, colours)
            if feet:
                cells = cells and run_on(cells, feet)
                # an edge too thin for an outline has its outer sides too
                top = (cells or per_pixel(quarters, main))[:SIZE]
                for q in feet:
                    along = top[q * SIZE // 2 : (q + 1) * SIZE // 2]
                    sides[q] = (sides[q][0], Counter(along).most_common(1)[0][0])
            index = None
            if cells is not None:
                index = self._index.setdefault(tuple(cells), len(self.found))
                if index == len(self.found):
                    self.found.append(tuple(cells))
            self._metatiles[key] = index, sides
        return self._metatiles[key]

    def drawn(self, m, tiles: list[int | None]) -> list[str | None]:
        """What each quarter of a map's tiles mostly is by their outlines (of_map's), None for tiles
        without: a grid as grounds.tile_quarters()'s."""
        half, out = SIZE // 2, [None] * (4 * len(tiles))
        for i, index in enumerate(tiles):
            if index is None:
                continue
            for q in range(4):
                left, top = q % 2 * half, q // 2 * half
                cells = [self.found[index][(top + b) * SIZE + left + a] for b in range(half) for a in range(half)]
                x, y = 2 * (i % m.width) + q % 2, 2 * (i // m.width) + q // 2
                out[y * 2 * m.width + x] = Counter(cells).most_common(1)[0][0]
        return out

    def of_map(self, m, roles, heights) -> tuple[list[int | None], list]:
        """Each tile's outline and outer sides, row-major. Blocked tiles and cliffs have none:
        their ground is the ground around them."""
        import roles as RO
        import rom as R

        def feet(x: int, y: int) -> frozenset[int]:
            """The halves of a tile's north side that a cliff's foot stands along, on its own level."""
            north = (y - 1) * m.width + x
            if y == 0 or heights[north] != heights[north + m.width]:
                return frozenset()
            return frozenset(q for part in RO.parts(roles[north]) for q in FEET.get(part, ()))

        tiles = []
        for y in range(m.height):
            for x in range(m.width):
                bare = self.maps.classify(m, x, y) == R.BLOCKED or RO.is_cliff(roles[len(tiles)])
                tiles.append((None, None) if bare else self.of_metatile(m, m.metatile(x, y), feet(x, y)))
        return [t[0] for t in tiles], [t[1] for t in tiles]
