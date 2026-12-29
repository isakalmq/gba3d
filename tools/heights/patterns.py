"""Resolve rock outlines and complete water-object footprints from metatile data."""

from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field

import roles as RO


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
    """The water by behaviour (RoleTable.water adds what stands in it): a tile the player surfs on, a tile whose behaviour is a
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
    for kind, d in RO.parts(role):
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


def formations(edges, outlines, wet, excluded):
    """Classify all connected layouts before projecting tiers and cuts back to each grid."""
    result = [Formation() for _ in edges.sizes]
    neighbours = {t: {d: edges.step(t, d) for d in SIDES} for t in outlines}

    # Keep the land-cliff rules where a local mass runs into a beach. A sea
    # shelf meeting such a cliff at a connection is handled by seam_terms.
    def local(t):
        return (n for n in neighbours[t].values() if n and n[0] == t[0])

    def connected(t):
        return (
            n for d, n in neighbours[t].items() if n in outlines and d in outlines[t] and OPPOSITE[d] in outlines[n]
        )

    eligible = set()
    for blob in components(outlines, local):

        def coast(t):
            i, x, y = t
            w, h = edges.sizes[i]
            return all(
                n in outlines or wet(n)
                for a in range(max(x - 1, 0), min(x + 2, w))
                for b in range(max(y - 1, 0), min(y + 2, h))
                for n in [(i, a, b)]
            )

        if all(coast(t) for t in blob):
            eligible.update(blob)
            continue

        # A closed outline can touch a land cliff while standing in water.
        # Only detach it when all joins agree and the full perimeter is
        # visible locally. Partial outlines keep their land and seam rules.
        for region in components(blob, connected):
            cells = set(region)
            if all(coast(t) for t in cells) and all(
                n is not None
                and n[0] == t[0]
                and (d in outlines[t]) == (n in cells)
                and (n not in outlines or (OPPOSITE[d] in outlines[n]) == (n in cells))
                for t in cells
                for d, n in neighbours[t].items()
            ):
                eligible.update(cells)

    # Join only matching open faces, including those on opposite sides of a seam.
    def joins(t):
        return (n for n in connected(t) if n in eligible)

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


def corner(role):
    return any(kind.startswith("corner") for kind, _ in RO.parts(role))


def walled_in(m, x, y):
    """Whether nobody can get onto a tile the game left open: all four beside it are blocked. Mossdeep's
    white cliff corner 0x2a5 is often one such, on Route 126. As in client/src/world_plan.cpp."""
    return all(
        0 <= x + dx < m.width and 0 <= y + dy < m.height and m.collision(x + dx, y + dy) for dx, dy in SIDES.values()
    )


def coastal_rocks(maps, m, result, tops, sand_edges, ground=lambda mid: None):
    """Match the exposed sides of blocked cliff pieces to the facing edges of
    water tiles. Keep the land solver's profile, with a separate lower surface.
    Sea formations already have their own profile and water plane.
    A lip with something on it, such as a lawn, is that ground up to its edge, and no part
    of the rock: `ground` gives a metatile's class per quarter, or None for bare rock.
    A boulder at the water's edge isn't the coast's rock: it stands on the beach (boulder()).
    """
    tileset = tileset_of(maps, m)
    grid = result.grid
    wet = grid.water
    cells = {}
    for y in range(m.height):
        for x in range(m.width):
            if (x, y) in grid.formation.cuts:
                continue
            mid = m.metatile(x, y)
            role = grid.roles[grid.at(x, y)]
            if not m.collision(x, y) and not (corner(role) and walled_in(m, x, y)):
                continue
            if RO.surface_class(role) == RO.LIP and all(ground(mid) or [None]):
                continue
            if RO.is_cliff(role) or mid in tops.get(tileset(mid), ()):
                cells[x, y] = open_sides(role)

    def adjacent(t):
        x, y = t
        for d, (dx, dy) in SIDES.items():
            n = x + dx, y + dy
            if n in cells and d in cells[t] and OPPOSITE[d] in cells[n]:
                yield n

    def sandy(a, b, d):
        """Whether a water tile has a beach on the side facing the rock that looks `d` at it."""
        mid = m.metatile(a, b)
        return OPPOSITE[d] in sand_edges.get(tileset(mid), {}).get(mid, "")

    def boulder(group):
        """Whether a rock is four outer corners with open ground, as high as it stands, beside it, and that or
        a beach along at least half its foot. With beach alone around it, nothing says what it stands on but
        the water's edge, as for the rest of the coast."""
        if len(group) != 4 or not all(corner(grid.roles[grid.at(*t)]) and len(cells[t]) == 2 for t in group):
            return False

        foot = [(t, (t[0] + dx, t[1] + dy), d) for t in group for d, (dx, dy) in SIDES.items() if d not in cells[t]]
        level = [
            (n, d)
            for t, n, d in foot
            if 0 <= n[0] < m.width and 0 <= n[1] < m.height and result.height(*n) == result.height(*t)
        ]
        floors = sum(not wet(*n) and not m.collision(*n) for n, _ in level)
        beach = sum(wet(*n) and sandy(*n, d) for n, d in level)
        return floors > 0 and 2 * (floors + beach) >= len(foot)

    for group in components(cells, adjacent):
        if boulder(group):
            continue
        levels = set()
        beaches = {}
        for t in group:
            x, y = t
            for d, (dx, dy) in SIDES.items():
                a, b = x + dx, y + dy
                if d in cells[t] or not (0 <= a < m.width and 0 <= b < m.height):
                    continue
                if (a, b) in cells or not wet(a, b):
                    continue
                # Collision can cover the beach artwork beside a dock. Hidden
                # water without a visible edge cannot establish a sea level.
                beach = sandy(a, b, d)
                if m.collision(a, b) and not beach:
                    continue
                level = result.height(a, b)
                if level > result.height(x, y):
                    continue
                levels.add(level)
                if beach:
                    beaches.setdefault(t, set()).add(d)
        if len(levels) == 1:
            base = levels.pop()
            for t in group:
                if result.height(*t) >= base:
                    yield t, (base, wet(*t), beaches.get(t, set()))
