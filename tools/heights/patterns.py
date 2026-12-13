"""Blocks of metatiles found whole on a map: the "patterns" of the role table
(roles_<game>.json) and of the style table (styles_<game>.json). A rock drawn by four corner
pieces is one: its pieces mean something as a block that they don't on their own (the same
pieces also make the corners of bigger outcrops).

A pattern names the tileset its ids belong to and its rows, top first: cells separated by
spaces, each a hex metatile id or several joined by | (any of them)."""
from __future__ import annotations


def parse_rows(rows: list[str]) -> list[list[set[int]]]:
    cells = [[{int(i, 16) for i in c.split("|")} for c in row.split()] for row in rows]
    if not cells or len({len(r) for r in cells}) != 1 or not cells[0]:
        raise ValueError(f"pattern {rows}: rows must be a rectangle of cells")
    return cells


def find(m, tileset_of, tileset: str, cells: list[list[set[int]]]) -> list[tuple[int, int]]:
    """The top-left corners of every place on map `m` (a StaticMap) where the block is.
    `tileset_of(mid)` names the tileset metatile `mid` belongs to on this map."""
    h, w = len(cells), len(cells[0])
    if tileset_of(next(iter(cells[0][0]))) != tileset:
        return []
    return [(x, y) for y in range(m.height - h + 1) for x in range(m.width - w + 1)
            if all(m.metatile(x + i, y + j) in cells[j][i] for j in range(h) for i in range(w))]


def tileset_of(maps, m):
    """A map's metatile id -> the name of the tileset it belongs to (maps: decomp.DecompMaps
    or the map viewer's RomMaps)."""
    import rom as R
    pri, sec = maps.data.tileset_name(m.primary), maps.data.tileset_name(m.secondary)
    return lambda mid: pri if mid < R.METATILES_IN_PRIMARY else sec


def parse_ids(by_tileset: dict[str, str]) -> dict[str, set[int]]:
    """{tileset: hex metatile ids separated by spaces} -> {tileset: ids}."""
    return {ts: {int(i, 16) for i in ids.split()} for ts, ids in by_tileset.items()}


def rocks(m, tileset_of, pieces: dict[str, set[int]], water: dict[str, set[int]], is_water) -> list[list[tuple[int, int]]]:
    """Rocks standing in the sea, whatever their size: groups of the metatiles `pieces`
    ({tileset: ids}; a rock may be drawn with both of a map's tilesets) joined side by side
    or corner to corner (rocks touching), with nothing but water around them, diagonals too.
    Water is a tile `is_water(x, y)` says is (surfable), or one of the metatiles `water`
    (what stands in the sea itself: the grey rocks). Past the map's edge counts as water, so
    a rock across a seam is one on both maps. Each group's tiles, row by row."""
    def among(ids, x, y):
        mid = m.metatile(x, y)
        return mid in ids.get(tileset_of(mid), ())

    def piece(x, y):
        return among(pieces, x, y)

    seen: set[tuple[int, int]] = set()
    out = []
    for y in range(m.height):
        for x in range(m.width):
            if (x, y) in seen or not piece(x, y):
                continue
            group, todo = [], [(x, y)]
            seen.add((x, y))
            while todo:
                a, b = todo.pop()
                group.append((a, b))
                for p in ((a + dx, b + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                    if 0 <= p[0] < m.width and 0 <= p[1] < m.height and p not in seen and piece(*p):
                        seen.add(p)
                        todo.append(p)
            inside = set(group)

            def wet(a, b):
                if not (0 <= a < m.width and 0 <= b < m.height) or (a, b) in inside:
                    return True
                return is_water(a, b) or among(water, a, b)

            if all(wet(a + dx, b + dy) for a, b in group for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                out.append(sorted(group, key=lambda p: (p[1], p[0])))
    return out


def rock_roles(group: list[tuple[int, int]]) -> dict[tuple[int, int], str]:
    """The height roles of a rock's tiles (rocks()): raised a step as a whole, so each tile
    is a lip on the sides that face out of the rock, and flat inside it."""
    inside = set(group)
    out = {}
    for x, y in group:
        lips = [f"lip_{d}" for d, (dx, dy) in (("n", (0, -1)), ("s", (0, 1)), ("w", (-1, 0)), ("e", (1, 0)))
                if (x + dx, y + dy) not in inside]
        out[(x, y)] = "+".join(lips) or "flat"
    return out
