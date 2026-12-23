"""Bridges that carry on over the ground: which tiles they cover, what lies under each, and how
high their deck stands (docs/objects.md, "Bridges with ground under them").

A bridge's metatile says nothing of what it covers, so the ground under it is that of the
map beside it: across the bridge's run, the nearest tile it doesn't cover. laid_open() is the
map with those tiles in the bridge's place, which is what the solver, the ground classes and
the view all work on. The deck is as high as the land it is walked onto from (its ends), or
its type's "deck_height" tiles higher, with ramps (the pieces "ramp") from there up to it.

The metatiles are those of the object types with "ground": "overpass" (object_types.json). The
ones people stand on are a connected kit or say so ("deck": a tree house's platform); the others
are what the game draws round it (rails, pillars, a shadow).
"""

from __future__ import annotations

import sys
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mapviewer"))
import patterns as P  # noqa: E402
import rom as R  # noqa: E402

SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
MULTI_LEVEL = 15  # the elevation of a tile that is walked over and passed under
ANY_LEVEL = (0, MULTI_LEVEL)  # elevations that join any other


@dataclass
class Overpass:
    """One bridge: for each of its tiles the tile whose ground lies under it, the tiles off it
    that people step onto it from, how far its deck is above those (half-steps), and for each
    tile of its ramps the way up and how far up the ramp it starts and ends, from 0 to 1."""

    under: dict[tuple[int, int], tuple[int, int]] = field(default_factory=dict)
    ends: list[tuple[int, int]] = field(default_factory=list)
    rise: int = 0
    ramps: dict[tuple[int, int], tuple[tuple[int, int], float, float]] = field(default_factory=dict)

    def land(self, at: Callable[[int, int], int]) -> int:
        """The height it starts from, given each tile's: that of most of its ends (the higher,
        of two)."""
        levels = Counter(at(x, y) for x, y in self.ends)
        return max(levels, key=lambda h: (levels[h], h))

    def rows(self, at: Callable[[int, int], int]) -> Iterator[list]:
        """Each tile's row of "decks" (export.py): x, y, the deck's height in its middle, the
        tile under it and, on a ramp, how much it rises a tile east and a tile south."""
        land = self.land(at)
        for (x, y), under in self.under.items():
            if (x, y) not in self.ramps:
                yield [x, y, land + self.rise, *under]
                continue
            (dx, dy), low, high = self.ramps[x, y]
            middle, slope = land + self.rise * (low + high) / 2, self.rise * (high - low)
            yield [x, y, round(middle, 3), *under, round(dx * slope, 3), round(dy * slope, 3)]


def find(maps, m, table) -> list[Overpass]:
    """The bridges of a StaticMap; table is the ObjectTable."""
    tileset = P.tileset_of(maps, m)

    def part(x: int, y: int) -> dict | None:
        """The object type of a bridge's tile."""
        if not (0 <= x < m.width and 0 <= y < m.height):
            return None
        mid = m.metatile(x, y)
        kind = table.parts.get(tileset(mid), {}).get(mid)
        for o in table.overrides:  # as ObjectMap::overridden
            if o["map"] == m.name and o.get("at", [x, y]) == [x, y] and o.get("type", kind) == kind:
                kind = o["use"]
                break
        return table.types[kind] if kind and table.types[kind].get("ground") == "overpass" else None

    def covers(x: int, y: int) -> bool:
        return part(x, y) is not None

    def deck(x: int, y: int) -> bool:
        """People stand on it: not a rail, a pillar or a shadow."""
        kind = part(x, y) or {}
        return kind.get("deck", (kind.get("model") or {}).get("connected", False))

    def ramp(x: int, y: int) -> bool:
        mid = m.metatile(x, y) if deck(x, y) else None
        return mid is not None and table.pieces.get(tileset(mid), {}).get(mid) == "ramp"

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

    def slope(x: int, y: int, ends: set[tuple[int, int]]) -> tuple[tuple[int, int], float, float]:
        """The way up a ramp, from the end it starts at, and the stretch of it this tile is."""

        def run(dx: int, dy: int) -> int:
            n = 1
            while ramp(x + n * dx, y + n * dy):
                n += 1
            return n

        for dx, dy in SIDES:
            down, up = run(-dx, -dy), run(dx, dy)
            if (x - down * dx, y - down * dy) in ends:
                length = down + up - 1
                return (dx, dy), (down - 1) / length, down / length
        raise ValueError(f"{m.name}: the ramp at {x},{y} doesn't lead to an end of its bridge")

    out, seen = [], set()
    for start in ((x, y) for y in range(m.height) for x in range(m.width)):
        if start in seen or not covers(*start):
            continue
        seen.add(start)
        todo, bridge, ends = [start], Overpass(), set()
        while todo:
            x, y = todo.pop()
            bridge.under[x, y] = beside(x, y)
            bridge.rise = max(bridge.rise, round(2 * part(x, y).get("deck_height", 0)))
            level = m.elevation(x, y)
            for n in ((x + dx, y + dy) for dx, dy in SIDES):
                if covers(*n):
                    if n not in seen:
                        seen.add(n)
                        todo.append(n)
                # people step on where the levels join; from beside a tile of two levels they
                # pass under it
                elif (
                    deck(x, y)
                    and level != MULTI_LEVEL
                    and 0 <= n[0] < m.width
                    and 0 <= n[1] < m.height
                    and maps.classify(m, *n) not in (R.BLOCKED, R.SURFABLE)
                    and (level in ANY_LEVEL or m.elevation(*n) in (level, *ANY_LEVEL))
                ):
                    ends.add(n)
        if not ends:
            raise ValueError(f"{m.name}: nobody can step onto the bridge at {start}")
        bridge.ends = sorted(ends)
        for x, y in bridge.under:
            if ramp(x, y):
                bridge.ramps[x, y] = slope(x, y, ends)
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
