"""Resolve rock outlines and complete water-object footprints from metatile data."""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field


def parse_rows(rows: list[str]) -> list[list[set[int]]]:
    cells = [[{int(i, 16) for i in c.split("|")} for c in row.split()] for row in rows]
    if not cells or len({len(r) for r in cells}) != 1 or not cells[0]:
        raise ValueError(f"pattern {rows}: rows must be a rectangle of cells")
    return cells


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


Tile = tuple[int, int, int]  # map index, x, y


@dataclass
class Formation:
    roles: dict[tuple[int, int], str] = field(default_factory=dict)
    tiers: dict[tuple[int, int], int] = field(default_factory=dict)
    cuts: dict[tuple[int, int], int] = field(default_factory=dict)
    groups: dict[int, list[tuple[int, int]]] = field(default_factory=dict)
    # tiles of a formation that also touches land (an island's rock on its beach)
    ashore: set[tuple[int, int]] = field(default_factory=set)


def components(nodes, adjacent):
    """Stable flood fills over tile or outline IDs."""
    remaining = set(nodes)
    for start in sorted(remaining):
        if start not in remaining:
            continue
        remaining.remove(start)
        region, todo = [start], [start]
        while todo:
            for n in adjacent(todo.pop()):
                if n in remaining:
                    remaining.remove(n)
                    region.append(n)
                    todo.append(n)
        yield region


class MapEdges:
    """Follow actual connection offsets without flattening the overworld into one plane."""

    def __init__(self, sizes, seams):
        self.sizes = sizes
        self.links = {}
        for s in seams:
            a, b = (s.a, s.ax, s.ay), (s.b, s.bx, s.by)
            d = s.d.lower()
            self.links[a, d] = b
            self.links[b, OPPOSITE[d]] = a

    def step(self, t, d):
        i, x, y = t
        dx, dy = SIDES[d]
        w, h = self.sizes[i]
        if 0 <= x + dx < w and 0 <= y + dy < h:
            return i, x + dx, y + dy
        return self.links.get((t, d))


IslandLimit = 200   # tiles of land an island's rock may stand on


def formations(edges, outlines, wet, excluded, land=lambda t: False):
    """Classify all connected layouts before projecting tiers and cuts back to each grid.

    A mass of rock pieces is a formation when everything round it is water, or when it
    stands on an island: `land` (ground people walk on: a beach, a cave mouth) with water
    all round the two. Rock in the sea alone
    is split into the rocks the game draws apart by its pieces' outlines. A mass that also
    touches land is one rock however its pieces are drawn: its pieces are land-cliff
    pieces (a face, a cave's corners), whose outlines don't say where one rock ends."""
    result = [Formation() for _ in edges.sizes]
    neighbours = {t: {d: edges.step(t, d) for d in SIDES} for t in outlines}

    # Keep the land-cliff rules where a local mass runs into higher ground. A sea
    # shelf meeting such a cliff at a connection is handled by seam_terms.
    def local(t):
        return (n for n in neighbours[t].values() if n and n[0] == t[0])

    def around(t):
        i, x, y = t
        w, h = edges.sizes[i]
        return [(i, a, b) for a in range(max(x - 1, 0), min(x + 2, w))
                for b in range(max(y - 1, 0), min(y + 2, h))]

    def island(blob):
        """Whether the land round a mass of rock is an island's: the rock and that land
        have water all round (Route 105's cave island), not a coast's cliff edge."""
        shore = {n for t in blob for n in around(t) if n not in outlines and not wet(n)}
        if not shore or not all(land(n) for n in shore):
            return False
        if not any(wet(n) for t in blob for n in around(t)):
            return False
        seen, todo = set(shore), list(shore)
        while todo:
            i, x, y = t = todo.pop()
            w, h = edges.sizes[i]
            if len(seen) > IslandLimit or x in (0, w - 1) or y in (0, h - 1):
                return False   # too big for an island, or it goes on past the map's edge
            for n in around(t):
                if n in seen or n in outlines or wet(n):
                    continue
                if not land(n):
                    return False
                seen.add(n)
                todo.append(n)
        return True

    eligible, ashore = set(), set()
    for blob in components(outlines, local):
        if all(n in outlines or wet(n) for t in blob for n in around(t)):
            eligible.update(blob)
        elif island(blob):
            eligible.update(blob)
            ashore.update(blob)

    # Join only matching open faces, including those on opposite sides of a seam.
    def joins(t):
        for d, n in neighbours[t].items():
            if n in eligible and (t in ashore and n in ashore or
                                  d in outlines[t] and OPPOSITE[d] in outlines[n]):
                yield n

    part = {t: k for k, region in enumerate(components(eligible, joins)) for t in region}
    links = {k: set() for k in part.values()}
    depth = {}
    for t, k in part.items():
        for d, n in neighbours[t].items():
            if n not in part:
                depth[k] = 0
                continue
            if part[n] != k:
                links[k].add(part[n])
            # A diagonal opening also exposes this outline to the sea.
            if any(neighbours[n][side] not in part for side in ("e", "w") if d in ("n", "s")):
                depth[k] = 0

    # Shortest distance through successive closed outlines. Multiple touching
    # shore pieces are all tier zero. A completely closed map has no sea anchor.
    queue = deque(sorted(depth))
    while queue:
        k = queue.popleft()
        for other in links[k]:
            if other not in depth:
                depth[other] = depth[k] + 1
                queue.append(other)

    def shared(k):
        return (n for n in links[k] if n in depth and (depth[k] or depth[n]))

    owner = {k: group for group, region in enumerate(components(depth, shared)) for k in region}
    skip = {owner[part[t]] for t in excluded if t in part and part[t] in owner}
    for t in sorted(part, key=lambda p: (p[0], p[2], p[1])):
        k = part[t]
        if k not in owner or owner[k] in skip:
            continue
        i, x, y = t
        f = result[i]
        f.groups.setdefault(owner[k], []).append((x, y))
        if t in ashore:
            f.ashore.add((x, y))
        f.tiers[x, y] = depth[k]
        lips, cut = [], 0
        for d in "nswe":
            other = part.get(neighbours[t][d])
            if other not in owner or owner[other] != owner[k] or depth[other] < depth[k]:
                lips.append("lip_" + d)
            if other in owner and owner[other] != owner[k] and owner[other] not in skip:
                cut |= 1 << "nesw".index(d)
        f.roles[x, y] = "+".join(lips) or "flat"
        f.cuts[x, y] = cut
    return result


def water_levels(results, edges, shifts):
    """Sample solved shoreline tiles, translating through connection shifts.
    Touching formations share the same sea, including slices without a local shore."""
    levels = [{} for _ in results]
    tiles = {(i, x, y) for i, r in enumerate(results) for x, y in r.grid.formation.tiers}
    for region in components(tiles, lambda t: (edges.step(t, d) for d in SIDES)):
        offsets = {region[0]: 0}
        samples = Counter()
        for t in region:
            i, x, y = t
            for d in SIDES:
                n = edges.step(t, d)
                if n is None:
                    continue
                j, a, b = n
                shift = offsets[t] + (0 if i == j else shifts[i, j])
                if n in tiles:
                    offsets.setdefault(n, shift)
                elif i == j or results[j].grid.at(a, b) in results[j].grid.wet_border:
                    samples[results[j].height(a, b) + shift] += 1
        if not samples:
            raise ValueError(f"no shoreline for sea rock at {region[0]}")
        water = samples.most_common(1)[0][0]
        for t in region:
            i, x, y = t
            levels[i][x, y] = water - offsets[t]
    return levels
