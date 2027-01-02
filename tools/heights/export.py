#!/usr/bin/env python3
"""Solve the height of every tile of every outdoor map and write them for the bridge:

  python3 tools/heights/export.py ../pokeemerald            # -> native/data/heights_bpee.json

Maps come from a pokeemerald checkout (decomp.py), roles from roles_bpee.json, terrain
styles (how cliffs look) from styles_bpee.json, ground classes (grass, sand, paving, ...)
from grounds_bpee.json, their colours and each tile's ground colour from the checkout's
tile graphics (needs Pillow). Maps that touch (their map.json
connections: up, down, left, right; not dive or emerge) are solved together, so heights
agree across each seam, through a shift per connection.
Warps don't join maps: a building or cave has its own scale. Needs scipy.

The output (never edit it by hand; rerun this) is:

  {"game_code": "BPEE", "units": "half-steps",
   "styles": [{"name": "rock", "shape": "creased", "steepness": 1.6, ...,
               "colors": {"top": "#deb4a4", "lip": ..., "face": ..., "crease": ...}}, ...],
   "ground_classes": [{"name": "grass", "color": "#5fb86f"}, ...,     grounds_bpee.json's classes; past a
                      {"name": "water", ..., "fill_last": true},    map's edge the view fills unknown ground
                      {"name": "none", ..., "unknown": true}],      the way grounds.resolve() does, so it
                                                                    needs fill_last, and which are no ground
   "ground_outlines": [["00001...", ...], ...],         the lines between two grounds inside a
                                                        tile: 16 rows of 16 pixels, a digit each,
                                                        an index into "ground_classes" (edges.py)
   "maps": {"ROUTE103": {"width": 80, "height": 20,
                         "rows": ["0000...", ...],          one digit per tile: 0-9, a-z, A-Z
                         "surface_rows": ["0012...", ...], 0 ground, 1 face, 2 lip, 3 corner, 4 unknown
                         "style_rows": ["0011...", ...],    each tile's terrain style, an index into "styles"
                         "rock_rows": ["0g0k...", ...],     each tile of a rock standing in the sea
                                                            (flag 16), and sides meeting
                                                            another (1 n, 2 e, 4 s, 8 w); only on maps
                                                            with such rocks
                         "rock_water_rows": ["0000...", ...], local water levels under those rocks
                         "coastal_rows": ["0012...", ...],  1 + twice the base level + wet bit, zero elsewhere
                         "ground_colors": ["#94c573", ...], the map's ground colours (ground_colours())
                         "ground_rows": ["0a0b...", ...],   each tile's, an index into them
                         "ground_class_rows": ["0011...", ...], each quarter tile's ground class, an
                                                            index into "ground_classes": twice the
                                                            map's size each way (grounds.py: where
                                                            something covers the ground, or a cliff,
                                                            the ground around it)
                         "outlines": [4, 7, ...],           the ground_outlines on this map, and
                         "outline_rows": ["0012...", ...],  each tile's: 0 none, else 1 + its place in
                                                            "outlines"; only on maps with some
                         "decks": [[8, 15, 4, 8, 14], ...], a bridge over the ground (overpasses.py): the
                                                            tile it covers, its deck's height, and the
                                                            tile whose metatile, and so ground, lies
                                                            under it, and on a ramp how much it rises a
                                                            tile east and a tile south; everything above
                                                            is of the ground under it; only on maps with
                                                            some
                         "connections": [{"direction": "down", "offset": 0, "map": "OLDALE_TOWN",
                                          "shift": -2}, ...]}}}

Map names are the decomp's ids without MAP_, as bpee.json's "maps" names them. A map's
connections are listed so the bridge can find heights for the edge of the next map, which
the game copies into its map buffer. Each map has heights of its own, lowest 0; a
connection's shift is what to add to the other map's heights to see them from this one
(heights only agree between neighbours, not across the whole overworld).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decomp  # noqa: E402
import edges as ED  # noqa: E402
import grounds as GR  # noqa: E402
import heights as H  # noqa: E402
import overpasses as OV  # noqa: E402
import patterns as P  # noqa: E402
import roles as RO  # noqa: E402
import styles as ST  # noqa: E402
import tilegfx  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "native/data/heights_bpee.json"
SOLUTIONS = ROOT / "build/height-solutions"  # maps solved before (heights.py)
SIDES = ("up", "down", "left", "right")


def _outdoor_map_types() -> set[str]:
    """The map types the game counts as outdoors (bpee.json's outdoor_map_types), as the
    decomp's map.json names them (MAP_TYPE_ROUTE)."""
    import rom as R

    d = R.GameData()
    return {f"MAP_TYPE_{n}" for n, v in d.map_types.items() if v in d.outdoor_map_types}


OUTDOOR = _outdoor_map_types()
DIGITS = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"  # a tile's height, 0-61


def map_headers(root: Path) -> dict[str, dict]:
    """map.json of every map, by name (ROUTE103)."""
    out = {}
    for p in sorted((root / "data/maps").glob("*/map.json")):
        m = json.loads(p.read_text())
        out[m["id"].removeprefix("MAP_")] = m
    return out


def connections(header: dict) -> list[dict]:
    return [
        {"direction": c["direction"], "offset": c["offset"], "map": c["map"].removeprefix("MAP_")}
        for c in header.get("connections") or []
        if c["direction"] in SIDES
    ]


def seams(names: list[str], sizes: dict[str, tuple[int, int]], conns: dict[str, list[dict]]) -> list[H.Seam]:
    """Every pair of tiles that face each other across a connection, once, with the upper
    or left map first. A connection's offset is where the other map starts along the
    shared edge, in this map's tiles (fieldmap.c: FillSouthConnection and friends)."""
    index = {n: i for i, n in enumerate(names)}
    out: set[H.Seam] = set()
    for a in names:
        wa, ha = sizes[a]
        for c in conns[a]:
            b = c["map"]
            if b not in index:
                continue
            wb, hb, o = *sizes[b], c["offset"]
            if c["direction"] in ("down", "up"):
                for x in range(max(0, o), min(wa, o + wb)):
                    if c["direction"] == "down":
                        out.add(H.Seam(index[a], x, ha - 1, index[b], x - o, 0, H.S))
                    else:
                        out.add(H.Seam(index[b], x - o, hb - 1, index[a], x, 0, H.S))
            else:
                for y in range(max(0, o), min(ha, o + hb)):
                    if c["direction"] == "right":
                        out.add(H.Seam(index[a], wa - 1, y, index[b], 0, y - o, H.E))
                    else:
                        out.add(H.Seam(index[b], wb - 1, y - o, index[a], 0, y, H.E))
    return sorted(out, key=lambda s: (s.a, s.b, s.ay, s.ax))


def rows(r: H.Result) -> list[str]:
    return ["".join(DIGITS[r.height(x, y)] for x in range(r.grid.w)) for y in range(r.grid.h)]


def components(n: int, pairs: list[tuple[int, int]]) -> list[list[int]]:
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in pairs:
        parent[find(a)] = find(b)
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return sorted(groups.values())


def rock_rows(grid, water):
    """Coverage and cuts, plus the actual water elevation in local half-steps."""

    def rows(values):
        return ["".join(DIGITS[values.get((x, y), 0)] for x in range(grid.w)) for y in range(grid.h)]

    if not water:
        return {}
    if min(water.values()) < 0 or max(water.values()) >= len(DIGITS):
        raise ValueError("rock water elevation outside local digit range")
    return {"rock_rows": rows({t: 16 | cut for t, cut in grid.formation.cuts.items()}), "rock_water_rows": rows(water)}


def coastal_rows(m, coast):
    # Zero is ordinary terrain. Each base height has a dry and a wet variant.
    cells = {}
    for t, (base, wet, _) in coast.items():
        code = 1 + 2 * base + wet
        if not 0 < code < len(DIGITS):
            raise ValueError(f"{m.name}: coastal base outside digit range")
        cells[t] = DIGITS[code]
    if not cells:
        return {}
    return {"coastal_rows": ["".join(cells.get((x, y), "0") for x in range(m.width)) for y in range(m.height)]}


def surface_rows(grid) -> dict[str, list[str]]:
    """Retain the artwork's footprint even where several faces share a level. A tile without a
    role (a blocked one the solver inferred) is unknown: it may be ground or anything else."""

    # SurfaceRole's numbers (native/src/heights.hpp)
    digit = {RO.GROUND: "0", RO.FACE: "1", RO.LIP: "2", RO.CORNER: "3"}
    cells = "".join("4" if role is None else digit[RO.surface_class(role)] for role in grid.roles)
    if not cells.strip("04"):
        return {}
    return {"surface_rows": [cells[i : i + grid.w] for i in range(0, len(cells), grid.w)]}


def outline_rows(m, tiles: list[int | None]) -> dict[str, list]:
    """Each tile's ground outline, as a digit indexing the map's own list of them."""
    used = sorted({t for t in tiles if t is not None})
    if not used:
        return {}
    if len(used) >= len(DIGITS):
        raise ValueError(f"{m.name}: {len(used)} ground outlines don't fit one digit")
    digit = {None: DIGITS[0]} | {t: DIGITS[i + 1] for i, t in enumerate(used)}
    cells = "".join(digit[t] for t in tiles)
    return {"outlines": used, "outline_rows": [cells[i : i + m.width] for i in range(0, len(cells), m.width)]}


def deck_rows(r: H.Result) -> dict:
    """The bridges over the ground: the tiles they cover, by rows."""
    decks = [row for bridge in r.grid.overpasses for row in bridge.rows(r.height)]
    return {"decks": sorted(decks, key=lambda d: (d[1], d[0]))} if decks else {}


def style_rows(maps, m, table: ST.StyleTable, index: dict[str, int]) -> list[str]:
    """Each tile's terrain style, as a digit indexing the file's "styles"."""
    import rom as R

    pri, sec = maps.data.tileset_name(m.primary), maps.data.tileset_name(m.secondary)
    out = []
    for y in range(m.height):
        row = []
        for x in range(m.width):
            mid = m.metatile(x, y)
            ts = pri if mid < R.METATILES_IN_PRIMARY else sec
            beh = maps.data.behavior_names.get(m.behavior(x, y), "")
            row.append(DIGITS[index[table.style(m.name, x, y, mid, ts, beh)]])
        out.append("".join(row))
    return out


def ground_colour(gfx, pri: str, sec: str, mid: int, cache: dict) -> tuple[int, int, int]:
    """A metatile's ground colour: its commonest pixel."""
    key = (pri, sec, mid)
    if key not in cache:
        from collections import Counter

        cache[key] = Counter(gfx.metatile(pri, sec, mid)).most_common(1)[0][0]
    return cache[key]


def ground_colours(maps, m, g: H.Grid, gfx, cache: dict) -> list[tuple[int, int, int]]:
    """Each tile's ground colour: its metatile's commonest pixel. A blocked tile with no
    cliff role (a tree, a boulder, a sign) takes the commonest colour of the walkable ground
    around it instead, and so does a walkable tile unlike all four of its neighbours when
    they agree (a flower, a tuft of grass): the 3D view draws those things on the ground."""
    from collections import Counter
    import rom as R

    pri, sec = maps.data.tileset_name(m.primary), maps.data.tileset_name(m.secondary)
    w, h = m.width, m.height
    own = [ground_colour(gfx, pri, sec, m.metatile(x, y), cache) for y in range(h) for x in range(w)]
    kind = [maps.classify(m, x, y) for y in range(h) for x in range(w)]
    ground = lambda i: kind[i] not in (R.BLOCKED, R.SURFABLE)  # noqa: E731
    out = list(own)
    for y in range(h):
        for x in range(w):
            i = y * w + x
            if kind[i] == R.BLOCKED and not RO.is_cliff(g.roles[i]):
                for r in (1, 2, 3, 5):
                    near = Counter(
                        own[yy * w + xx]
                        for yy in range(max(0, y - r), min(h, y + r + 1))
                        for xx in range(max(0, x - r), min(w, x + r + 1))
                        if ground(yy * w + xx)
                    )
                    if near:
                        out[i] = near.most_common(1)[0][0]
                        break
            elif ground(i):
                near = Counter(
                    own[yy * w + xx]
                    for xx, yy in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                    if 0 <= xx < w and 0 <= yy < h
                )
                if near and own[i] not in near and near.most_common(1)[0][1] >= 3:
                    out[i] = near.most_common(1)[0][0]
    return out


def palette(colours: list[tuple[int, int, int]], size: int = len(DIGITS)) -> list[tuple[int, int, int]]:
    """At most `size` colours standing for `colours`: all of them if they fit, else the
    commonest, each rarer one merged into the nearest kept."""
    from collections import Counter

    return [c for c, _ in Counter(colours).most_common(size)]


def nearest(c, pal) -> int:
    return min(range(len(pal)), key=lambda i: sum((a - b) ** 2 for a, b in zip(c, pal[i])))


def export(
    root: Path,
    roles: Path = H.ROLES_JSON,
    only: set[str] | None = None,
    log=print,
    verbose: bool = False,
    styles: Path = ST.STYLES_JSON,
    grounds: Path = GR.GROUNDS_JSON,
) -> dict:
    maps = decomp.DecompMaps(root)
    headers = map_headers(root)
    have = set(maps.list())
    names = sorted(n for n in have if headers[n]["map_type"] in OUTDOOR and (only is None or n in only))
    table = H.RoleTable(roles)
    style_table = ST.StyleTable(styles)
    style_index = {n: i for i, n in enumerate(style_table.names)}
    ground_table = GR.GroundTable(grounds)
    ground_index = {n: i for i, n in enumerate(ground_table.names)}
    gfx = tilegfx.TileGraphics(root)
    outlines = ED.Outlines(ground_table, maps, gfx)
    colours = ST.palettes(style_table, table.raw.get("tilesets", {}), gfx)
    statics = {n: maps.read(n) for n in names}
    sizes = {n: (m.width, m.height) for n, m in statics.items()}
    conns = {n: connections(headers[n]) for n in names}
    all_seams = seams(names, sizes, conns)
    out_maps: dict[str, dict] = {}
    shifts: dict[tuple[str, str], int] = {}
    cache: dict = {}
    for group in components(len(names), [(s.a, s.b) for s in all_seams]):
        local = {g: i for i, g in enumerate(group)}
        sub = [H.Seam(local[s.a], s.ax, s.ay, local[s.b], s.bx, s.by, s.d) for s in all_seams if s.a in local]
        edges = P.MapEdges([sizes[names[g]] for g in group], sub)
        grids = table.joined_grids(maps, [statics[names[g]] for g in group], edges)
        for g, grid in zip(group, grids):  # from here on, the ground under the bridges
            statics[names[g]] = OV.laid_open(statics[names[g]], grid.overpasses)
        t0 = time.time()
        results, pair_shift, seam_bends = H.solve_joined(grids, sub)
        for (la, lb), k in pair_shift.items():  # each connection's shift, both ways
            shifts[(names[group[la]], names[group[lb]])] = k
            shifts[(names[group[lb]], names[group[la]])] = -k
        both = {(b, a): -k for (a, b), k in pair_shift.items()}
        water = P.water_levels(results, edges, pair_shift | both)
        hard = sum(1 for r in results for b in r.bends if b.cost >= H.COST["hard"])
        log(
            f"{len(group):3} map(s), {sum(g.w * g.h for g in grids):6} tiles, {len(sub):4} seam edges: "
            f"{time.time() - t0:5.1f}s, {hard} hard bends inside, {len(seam_bends)} bent on seams"
            + (f" ({names[group[0]]})" if len(group) == 1 else "")
        )
        for s, b in seam_bends:
            if b.cost >= H.COST["hard"] or verbose:
                log(
                    f"    {names[group[s.a]]} {b.a} -> {names[group[s.b]]} {b.b}: {b.kind}, diff {b.diff:+d}, off by {b.off}"
                )
        for g, r in zip(group, results):
            ground = ground_colours(maps, statics[names[g]], r.grid, gfx, cache)
            pal = palette(ground)
            index = {c: nearest(c, pal) for c in set(ground)}
            if max(r.heights, default=0) >= len(DIGITS):
                raise SystemExit(f"{names[g]}: a height of {max(r.heights)} half-steps doesn't fit one digit")
            m = statics[names[g]]
            tile_outlines, sides = outlines.of_map(m, r.grid.roles, r.heights)
            drawn = outlines.drawn(m, tile_outlines, r.grid.roles)
            _, classes, coast = GR.layered_grounds(ground_table, maps, m, r, table.rock_tops, sides, drawn)
            for x, y in coast:  # rock and beach with a ground of their own
                tile_outlines[y * m.width + x] = None
            qw = 2 * r.grid.w
            out_maps[names[g]] = {
                "width": r.grid.w,
                "height": r.grid.h,
                "rows": rows(r),
                "style_rows": style_rows(maps, statics[names[g]], style_table, style_index),
                **surface_rows(r.grid),
                **rock_rows(r.grid, water[local[g]]),
                **coastal_rows(statics[names[g]], coast),
                "ground_colors": ["#%02x%02x%02x" % c for c in pal],
                "ground_rows": [
                    "".join(DIGITS[index[c]] for c in ground[y * r.grid.w : (y + 1) * r.grid.w])
                    for y in range(r.grid.h)
                ],
                "ground_class_rows": [
                    "".join(DIGITS[ground_index[c]] for c in classes[i : i + qw]) for i in range(0, len(classes), qw)
                ],
                **outline_rows(m, tile_outlines),
                **deck_rows(r),
                "connections": [c for c in conns[names[g]] if c["map"] in sizes],
            }
    for name, m in out_maps.items():
        m["connections"] = [{**c, "shift": shifts.get((name, c["map"]), 0)} for c in m["connections"]]
    missing = [n for n in style_table.names if n not in colours]
    if missing:
        raise SystemExit(f"no cliff metatiles to sample colours from for style(s) {', '.join(missing)}")
    return {
        "game_code": "BPEE",
        "units": "half-steps",
        "generated_by": "tools/heights/export.py from the pokeemerald decomp, tools/heights/roles_bpee.json, "
        "styles_bpee.json and grounds_bpee.json",
        "styles": [
            {
                "name": n,
                **{k: v for k, v in style_table.params[n].items() if k not in ("colors", "palette")},
                "colors": {**colours[n], **style_table.params[n].get("colors", {})},
            }
            for n in style_table.names
        ],
        "ground_classes": [
            {
                "name": n,
                "color": ground_table.classes[n],
                **({"fill_last": True} if GR.family(n) in ground_table.fill_last else {}),
                **({"unknown": True} if n in (GR.COVERED, GR.NONE) else {}),
            }
            for n in ground_table.names
        ],
        "ground_outlines": [
            ["".join(DIGITS[ground_index[c]] for c in cells[i : i + ED.SIZE]) for i in range(0, len(cells), ED.SIZE)]
            for cells in outlines.found
        ],
        "maps": out_maps,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decomp", type=Path, help="a pokeemerald checkout")
    ap.add_argument("--roles", type=Path, default=H.ROLES_JSON)
    ap.add_argument("--styles", type=Path, default=ST.STYLES_JSON)
    ap.add_argument("--grounds", type=Path, default=GR.GROUNDS_JSON)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("-v", "--verbose", action="store_true", help="list every bent seam term, not only hard ones")
    ap.add_argument("--map", help="NAME,NAME: only these maps (and only seams between them); for trying things")
    ap.add_argument("--fresh", action="store_true", help="solve every map, using no earlier solutions")
    args = ap.parse_args()
    if not args.fresh:
        H.SOLUTIONS = SOLUTIONS
    data = export(
        args.decomp,
        args.roles,
        set(args.map.upper().split(",")) if args.map else None,
        verbose=args.verbose,
        styles=args.styles,
        grounds=args.grounds,
    )
    text = json.dumps(data, indent=1) + "\n"
    args.out.write_text(text, encoding="utf-8")
    H.drop_old_solutions()
    print(f"wrote {args.out} ({len(data['maps'])} maps, {len(text) // 1024} KiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
