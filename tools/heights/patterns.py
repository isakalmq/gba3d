"""Resolve rock outlines and complete water-object footprints from metatile data."""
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


SIDES = {"n": (0, -1), "e": (1, 0), "s": (0, 1), "w": (-1, 0)}
OPPOSITE = {"n": "s", "s": "n", "e": "w", "w": "e"}


def open_sides(role: str | None) -> set[str]:
    """The sides of a rock piece where its rock goes on, from its height role: a lip or a
    face is the rock's edge on the side it drops or looks toward, an outer corner (high
    ground toward se) its edge on the other two (n and w); flat ground, an inner corner or
    no role at all goes on every way. Roles combine with '+'."""
    closed: set[str] = set()
    for part in (role or "").split("+"):
        kind, _, d = part.rpartition("_")
        if kind in ("lip", "face") and d in SIDES:
            closed.add(d)
        elif kind == "corner_out" and len(d) == 2:
            closed |= {OPPOSITE[d[0]], OPPOSITE[d[1]]}
    return set(SIDES) - closed


def rocks(m, tileset_of, pieces: dict[str, set[int]], water: dict[str, set[int]], is_water,
          role_of=lambda x, y: None, ridges=None) -> list[list[tuple[int, int]]]:
    """Rocks standing in the sea, whatever their size, each as the game draws it. The
    metatiles `pieces` ({tileset: ids}; a rock may be drawn with both of a map's tilesets)
    side by side make a piece of rock, which stands in the sea if water lies beside it on
    every side; corner to corner it may touch other rock, in the sea or not (a rock whose tip
    just touches the corner of a cliff on the shore stays the shore's). Water is a tile
    `is_water(x, y)` says is (surfable), or one of the metatiles `water` (what stands in the
    sea itself: the grey rocks). Past the map's edge counts as water, so a rock across a
    seam is one on both maps.

    A piece in the sea is split into the rocks the game draws: its tiles join where both go
    on toward each other (open_sides() of `role_of(x, y)`, the tile's height role), so two
    rocks side by side, each with its edge toward the other, stay two, and so do rocks that
    touch corner to corner. A rock that touches no water on the map (a ridge drawn on top of
    a bigger rock) is one with the rocks around it. Each rock's tiles, row by row."""
    def on_map(x, y):
        return 0 <= x < m.width and 0 <= y < m.height

    def among(ids, x, y):
        mid = m.metatile(x, y)
        return mid in ids.get(tileset_of(mid), ())

    def piece(x, y):
        return on_map(x, y) and among(pieces, x, y)

    def wet(x, y):
        return not on_map(x, y) or is_water(x, y) or among(water, x, y)

    def grow(start, step):
        seen, todo = {start}, [start]
        while todo:
            a, b = todo.pop()
            for t in step(a, b):
                if t not in seen:
                    seen.add(t)
                    todo.append(t)
        return seen

    sides: dict[tuple[int, int], set[str]] = {}

    def opens(t):
        if t not in sides:
            sides[t] = open_sides(role_of(*t))
        return sides[t]

    def beside(a, b):
        return [(a + dx, b + dy) for dx, dy in SIDES.values() if piece(a + dx, b + dy)]

    corners = ((1, 1), (1, -1), (-1, 1), (-1, -1))
    seen: set[tuple[int, int]] = set()
    out = []
    for y in range(m.height):
        for x in range(m.width):
            if (x, y) in seen or not piece(x, y):
                continue
            blob = grow((x, y), beside)
            seen |= blob
            if not (all(t in blob or wet(*t) for a, b in blob for t in ((a + dx, b + dy) for dx, dy in SIDES.values()))
                    and all(t in blob or wet(*t) or piece(*t) for a, b in blob for t in ((a + dx, b + dy) for dx, dy in corners))):
                continue
            # the rocks the game draws in it
            part: dict[tuple[int, int], int] = {}
            for t0 in sorted(blob, key=lambda p: (p[1], p[0])):
                if t0 in part:
                    continue
                rock = grow(t0, lambda a, b: [(a + SIDES[d][0], b + SIDES[d][1]) for d in opens((a, b))
                                              if (a + SIDES[d][0], b + SIDES[d][1]) in blob
                                              and OPPOSITE[d] in opens((a + SIDES[d][0], b + SIDES[d][1]))])
                index = len(part)
                part.update(dict.fromkeys(rock, index))

            # An outline enclosed by other rock is an upper tier. Connect its
            # surrounding pieces without erasing the outline or joining islands
            # across water. Each component is visited once, even on a full map.
            dry = set(part.values())
            for (a, b), k in part.items():
                if any((a + dx, b + dy) not in blob for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                    dry.discard(k)
            links = {k: set() for k in part.values()}
            for t, k in part.items():
                if k in dry:
                    if ridges is not None:
                        ridges.add(t)
                    for n in beside(*t):
                        links[k].add(part[n])
                        links[part[n]].add(k)
            owner = {}
            for k in sorted(links):
                if k in owner:
                    continue
                owner[k] = k
                todo = [k]
                while todo:
                    for n in links[todo.pop()]:
                        if n not in owner:
                            owner[n] = k
                            todo.append(n)
            by_part = {}
            for t, k in part.items():
                by_part.setdefault(owner[k], []).append(t)
            out += [sorted(ts, key=lambda p: (p[1], p[0])) for _, ts in sorted(by_part.items())]
    return out


def rock_roles(group: list[tuple[int, int]], ridges=frozenset()) -> dict[tuple[int, int], str]:
    """The height roles of a rock's tiles (rocks()): raised a step as a whole, so each tile
    is a lip on the sides that face out of the rock (toward the water, another rock or the
    map's edge), and flat inside it."""
    inside = set(group)
    out = {}
    for x, y in group:
        layer = ridges if (x, y) in ridges else inside
        lips = [f"lip_{d}" for d in "nswe" if (x + SIDES[d][0], y + SIDES[d][1]) not in layer]
        out[(x, y)] = "+".join(lips) or "flat"
    return out
