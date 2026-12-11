#!/usr/bin/env python3
"""Solve the height of every tile of every outdoor map and write them for the bridge:

  python3 tools/heights/export.py ../pokeemerald            # -> native/data/heights_bpee.json

Maps come from a pokeemerald checkout (decomp.py), roles from roles_bpee.json. Maps that
touch (their map.json connections: up, down, left, right; not dive or emerge) are solved
together, so the overworld shares one height scale and heights agree across each seam.
Warps don't join maps: a building or cave has its own scale. Needs scipy.

The output (never edit it by hand; rerun this) is:

  {"game_code": "BPEE", "units": "half-steps",
   "maps": {"ROUTE103": {"width": 80, "height": 20,
                         "rows": ["0000...", ...],          one digit per tile: 0-9, a-z, A-Z
                         "connections": [{"direction": "down", "offset": 0, "map": "OLDALE_TOWN"}, ...]}}}

Map names are the decomp's ids without MAP_, as bpee.json's "maps" names them. A map's
connections are listed so the bridge can find heights for the edge of the next map, which
the game copies into its map buffer.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decomp  # noqa: E402
import heights as H  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "native/data/heights_bpee.json"
OUTDOOR = {"MAP_TYPE_TOWN", "MAP_TYPE_CITY", "MAP_TYPE_ROUTE", "MAP_TYPE_OCEAN_ROUTE", "MAP_TYPE_UNDERWATER"}
SIDES = ("up", "down", "left", "right")
DIGITS = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"   # a tile's height, 0-61


def map_headers(root: Path) -> dict[str, dict]:
    """map.json of every map, by name (ROUTE103)."""
    out = {}
    for p in sorted((root / "data/maps").glob("*/map.json")):
        m = json.loads(p.read_text())
        out[m["id"].removeprefix("MAP_")] = m
    return out


def connections(header: dict) -> list[dict]:
    return [{"direction": c["direction"], "offset": c["offset"], "map": c["map"].removeprefix("MAP_")}
            for c in header.get("connections") or [] if c["direction"] in SIDES]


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


def export(root: Path, roles: Path = H.ROLES_JSON, only: set[str] | None = None, log=print,
           verbose: bool = False) -> dict:
    maps = decomp.DecompMaps(root)
    headers = map_headers(root)
    have = set(maps.list())
    names = sorted(n for n in have if headers[n]["map_type"] in OUTDOOR and (only is None or n in only))
    table = H.RoleTable(roles)
    statics = {n: maps.read(n) for n in names}
    sizes = {n: (m.width, m.height) for n, m in statics.items()}
    conns = {n: connections(headers[n]) for n in names}
    all_seams = seams(names, sizes, conns)
    out_maps: dict[str, dict] = {}
    for group in components(len(names), [(s.a, s.b) for s in all_seams]):
        local = {g: i for i, g in enumerate(group)}
        grids = [table.grid(maps, statics[names[g]]) for g in group]
        sub = [H.Seam(local[s.a], s.ax, s.ay, local[s.b], s.bx, s.by, s.d) for s in all_seams if s.a in local]
        t0 = time.time()
        results, seam_bends = H.solve_joined(grids, sub)
        hard = sum(1 for r in results for b in r.bends if b.cost >= H.COST["hard"])
        log(f"{len(group):3} map(s), {sum(g.w * g.h for g in grids):6} tiles, {len(sub):4} seam edges: "
            f"{time.time() - t0:5.1f}s, {hard} hard bends inside, {len(seam_bends)} bent on seams"
            + (f" ({names[group[0]]})" if len(group) == 1 else ""))
        for s, b in seam_bends:
            if b.cost >= H.COST["hard"] or verbose:
                log(f"    {names[group[s.a]]} {b.a} -> {names[group[s.b]]} {b.b}: {b.kind}, diff {b.diff:+d}, off by {b.off}")
        for g, r in zip(group, results):
            if max(r.heights, default=0) >= len(DIGITS):
                raise SystemExit(f"{names[g]}: a height of {max(r.heights)} half-steps doesn't fit one digit")
            out_maps[names[g]] = {"width": r.grid.w, "height": r.grid.h, "rows": rows(r),
                                  "connections": [c for c in conns[names[g]] if c["map"] in sizes]}
    return {"game_code": "BPEE", "units": "half-steps",
            "generated_by": "tools/heights/export.py from the pokeemerald decomp and tools/heights/roles_bpee.json",
            "maps": out_maps}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decomp", type=Path, help="a pokeemerald checkout")
    ap.add_argument("--roles", type=Path, default=H.ROLES_JSON)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("-v", "--verbose", action="store_true", help="list every bent seam term, not only hard ones")
    ap.add_argument("--map", help="NAME,NAME: only these maps (and only seams between them); for trying things")
    args = ap.parse_args()
    data = export(args.decomp, args.roles, set(args.map.upper().split(",")) if args.map else None,
                  verbose=args.verbose)
    text = json.dumps(data, indent=1) + "\n"
    args.out.write_text(text, encoding="utf-8")
    print(f"wrote {args.out} ({len(data['maps'])} maps, {len(text) // 1024} KiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
