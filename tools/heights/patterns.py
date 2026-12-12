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
