"""Bridges that carry on over the ground: which tiles they cover, what lies under each, and how
high their deck stands (docs/objects.md, "Bridges with ground under them").

A bridge's metatile says nothing of what it covers, so the ground under it is that of the
map beside it: across the bridge's run, the nearest tile it doesn't cover. laid_open() is the
map with those tiles in the bridge's place, which is what the solver, the ground classes and
the view all work on. The deck is as high as the land it is walked onto from (its ends).

The metatiles are those of the object types with "ground": "overpass" (object_types.json).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace

import patterns as P
import rom as R

SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
MULTI_LEVEL = 15  # the elevation of a tile that is walked over and passed under
ANY_LEVEL = (0, MULTI_LEVEL)  # elevations that join any other


@dataclass
class Overpass:
    """One bridge: for each of its tiles the tile whose ground lies under it, and the tiles
    off it that people step onto it from."""

    under: dict[tuple[int, int], tuple[int, int]] = field(default_factory=dict)
    ends: list[tuple[int, int]] = field(default_factory=list)

    def height(self, at: Callable[[int, int], int]) -> int:
        """The deck's height, given each tile's: that of most of its ends (the higher, of two)."""
        levels = Counter(at(x, y) for x, y in self.ends)
        return max(levels, key=lambda h: (levels[h], h))


def find(maps, m, table) -> list[Overpass]:
    """The bridges of a StaticMap; table is the ObjectTable."""
    tileset = P.tileset_of(maps, m)

    def covers(x: int, y: int) -> bool:
        if not (0 <= x < m.width and 0 <= y < m.height):
            return False
        mid = m.metatile(x, y)
        kind = table.parts.get(tileset(mid), {}).get(mid)
        return kind is not None and table.types[kind].get("ground") == "overpass"

    def beside(x: int, y: int) -> tuple[int, int]:
        """The nearest uncovered tile on the bridge's sides: across its shorter way."""

        def off(dx: int, dy: int) -> int:
            n = 1
            while covers(x + n * dx, y + n * dy):
                n += 1
            return n

        def inside(x: int, y: int) -> bool:
            return 0 <= x < m.width and 0 <= y < m.height

        reach = {(dx, dy): off(dx, dy) for dx, dy in SIDES}
        across = min(((1, 0), (0, 1)), key=lambda d: reach[d] + reach[-d[0], -d[1]])
        ways = sorted(SIDES, key=lambda d: (d not in (across, (-across[0], -across[1])), reach[d]))
        for dx, dy in ways:
            to = (x + reach[dx, dy] * dx, y + reach[dx, dy] * dy)
            if inside(*to):
                return to
        raise ValueError(f"{m.name}: no ground beside the bridge at {x},{y}")

    out, seen = [], set()
    for start in ((x, y) for y in range(m.height) for x in range(m.width)):
        if start in seen or not covers(*start):
            continue
        seen.add(start)
        todo, bridge, ends = [start], Overpass(), set()
        while todo:
            x, y = todo.pop()
            bridge.under[x, y] = beside(x, y)
            level = m.elevation(x, y)
            for n in ((x + dx, y + dy) for dx, dy in SIDES):
                if covers(*n):
                    if n not in seen:
                        seen.add(n)
                        todo.append(n)
                # people step on where the levels join; from beside a tile of two levels they
                # pass under it
                elif (
                    level != MULTI_LEVEL
                    and 0 <= n[0] < m.width
                    and 0 <= n[1] < m.height
                    and maps.classify(m, *n) not in (R.BLOCKED, R.SURFABLE)
                    and (level in ANY_LEVEL or m.elevation(*n) in (level, *ANY_LEVEL))
                ):
                    ends.add(n)
        if not ends:
            raise ValueError(f"{m.name}: nobody can step onto the bridge at {start}")
        bridge.ends = sorted(ends)
        out.append(bridge)
    return out


def tiles(bridges: list[Overpass]) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
    """Every tile of the bridges, with the tile whose ground lies under it."""
    for b in bridges:
        yield from b.under.items()


def laid_open(m, bridges: list[Overpass]):
    """The StaticMap without its bridges: the ground under each of their tiles in its place."""
    if not bridges:
        return m
    blocks, behaviors = list(m.blocks), list(m.behaviors)
    for (x, y), (ux, uy) in tiles(bridges):
        blocks[y * m.width + x] = m.blocks[uy * m.width + ux]
        behaviors[y * m.width + x] = m.behaviors[uy * m.width + ux]
    return replace(m, blocks=blocks, behaviors=behaviors)
