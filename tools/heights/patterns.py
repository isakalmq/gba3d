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
    """{tileset: hex metatile ids or ranges (172-176) separated by spaces} -> {tileset: ids}."""
    out: dict[str, set[int]] = {}
    for ts, ids in by_tileset.items():
        out[ts] = set()
        for part in ids.split():
            lo, _, hi = part.partition("-")
            out[ts].update(range(int(lo, 16), int(hi or lo, 16) + 1))
    return out


def sea(maps, m, behaviors=()):
    """is_water for rocks(): a tile the player surfs on, a tile whose behaviour is a
    surfable one whatever its collision (the sea walled off at a map's edge), or one of the
    behaviours named in `behaviors` (shallow water, which the player wades through)."""
    import rom as R
    names = maps.data.behavior_names
    wet = set(maps.data.surfable) | {b for b, n in names.items() if n in behaviors}
    return lambda x, y: maps.classify(m, x, y) == R.SURFABLE or m.behavior(x, y) in wet


def rocks(m, tileset_of, pieces: dict[str, set[int]], water: dict[str, set[int]], is_water) -> list[list[tuple[int, int]]]:
    """Rocks standing in the sea, whatever their size: groups of the metatiles `pieces`
    ({tileset: ids}; a rock may be drawn with both of a map's tilesets) with nothing but
    water around them. Water is a tile `is_water(x, y)` says is (surfable), or one of the
    metatiles `water` (what stands in the sea itself: the grey rocks). Past the map's edge
    counts as water, so a rock across a seam is one on both maps.

    Pieces joined side by side make one piece of rock. It stands in the sea if water lies
    beside it on every side; corner to corner it may touch other rock, whether that rock
    stands in the sea (rocks touching, which make one rock) or not (a rock whose tip just
    touches the corner of a cliff on the shore, which stays the shore's). Each rock's
    tiles, row by row."""
    def on_map(x, y):
        return 0 <= x < m.width and 0 <= y < m.height

    def among(ids, x, y):
        mid = m.metatile(x, y)
        return mid in ids.get(tileset_of(mid), ())

    def piece(x, y):
        return on_map(x, y) and among(pieces, x, y)

    def wet(x, y):
        return not on_map(x, y) or is_water(x, y) or among(water, x, y)

    def grow(start, steps, keep):
        seen, todo = {start}, [start]
        while todo:
            a, b = todo.pop()
            for p in ((a + dx, b + dy) for dx, dy in steps):
                if p not in seen and keep(p):
                    seen.add(p)
                    todo.append(p)
        return seen

    sides = ((1, 0), (-1, 0), (0, 1), (0, -1))
    corners = ((1, 1), (1, -1), (-1, 1), (-1, -1))
    # the pieces of rock (side by side), and which stand in the sea
    blob_of: dict[tuple[int, int], int] = {}
    in_sea: list[bool] = []
    for y in range(m.height):
        for x in range(m.width):
            if (x, y) in blob_of or not piece(x, y):
                continue
            blob = grow((x, y), sides, lambda p: piece(*p))
            for t in blob:
                blob_of[t] = len(in_sea)
            in_sea.append(all((a + dx, b + dy) in blob or wet(a + dx, b + dy) for a, b in blob for dx, dy in sides)
                          and all((a + dx, b + dy) in blob or wet(a + dx, b + dy) or piece(a + dx, b + dy)
                                  for a, b in blob for dx, dy in corners))
    # rocks: the pieces in the sea that touch, corners too
    seen: set[tuple[int, int]] = set()
    out = []
    for y in range(m.height):
        for x in range(m.width):
            if (x, y) in seen or (x, y) not in blob_of or not in_sea[blob_of[(x, y)]]:
                continue
            group = grow((x, y), sides + corners, lambda p: p in blob_of and in_sea[blob_of[p]])
            seen |= group
            out.append(sorted(group, key=lambda p: (p[1], p[0])))
    return out


def rock_roles(group: list[tuple[int, int]], rise: int = 1) -> dict[tuple[int, int], str]:
    """The height roles of a rock's tiles (rocks()). Its edge is a step above the water and
    each ring further in a step higher, up to `rise` steps: a tile is a lip on each side
    where a neighbour is lower (outside the rock or a ring further out), and flat if none
    is. The map's edge counts as water, as in rocks(), so a rock across a seam is a step
    high at the seam on both maps and they meet level (a saddle in a big one)."""
    inside = set(group)
    ring: dict[tuple[int, int], int] = {}
    todo = [t for t in group
            if any((t[0] + dx, t[1] + dy) not in inside for dx in (-1, 0, 1) for dy in (-1, 0, 1))]
    for t in todo:
        ring[t] = 1
    while todo:                       # the rings, breadth first, corners too
        nxt = []
        for x, y in todo:
            for t in ((x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                if t in inside and t not in ring:
                    ring[t] = ring[(x, y)] + 1
                    nxt.append(t)
        todo = nxt
    out = {}
    for x, y in group:
        k = min(ring[(x, y)], rise)
        lips = [f"lip_{d}" for d, (dx, dy) in (("n", (0, -1)), ("s", (0, 1)), ("w", (-1, 0)), ("e", (1, 0)))
                if (x + dx, y + dy) not in inside or min(ring[(x + dx, y + dy)], rise) < k]
        out[(x, y)] = "+".join(lips) or "flat"
    return out
