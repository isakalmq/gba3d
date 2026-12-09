#!/usr/bin/env python3
"""Writes a static, self-contained map viewer site (open index.html straight from disk).

  python3 tools/mapviewer/mapviewer.py --rom emerald.gba --out build/maps
    --rom PATH   Emerald (US) ROM; without it a small built-in fake ROM is used (demo)
    --out DIR    output directory (default build/maps)
    --map SEL    only these maps; SEL is NAME (e.g. LITTLEROOT_TOWN), GROUP.NUM or a comma
                 list; repeatable. Default: every map in the ROM

    --roles PATH height role table (default tools/heights/roles_bpee.json)
    --no-heights skip the height solver
    --outdoor    only outdoor maps: towns, cities, routes, ocean routes and underwater
                 maps (the map types the game's IsMapTypeOutdoors counts)

Each map page also has a Metatiles mode listing every metatile of its tilesets, and a Tile
types mode listing how each metatile was classified for heights (its role and where the
role came from). Each map page draws the real graphics with layers for walkable (incl.
surfable), elevation, behaviours, metatile id, coordinates, a grid, height roles and solved
heights. The viewer itself is pure standard library; the heights need scipy
(tools/heights, docs/height-solver.md), and are left out without it.
"""
from __future__ import annotations

import argparse
import html
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "heights"))
import fake_rom  # noqa: E402
from rom import (ELEVATION_SHIFT, METATILE_MASK, COLLISION_MASK, WALK_CLASSES,  # noqa: E402
                 RomMaps, png)

WEB = Path(__file__).resolve().parent / "web"

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title} - map viewer</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="../viewer.css"></head>
<body class="map-page">
<script src="../maps.js"></script>
<script>window.MAP = {data};</script>
<script src="../viewer.js"></script>
</body></html>
"""


def _matches(m: tuple[int, int, str], sel: str) -> bool:
    return m[2].lower() == sel.lower() or f"{m[0]}.{m[1]}" == sel


def height_data(maps, m, table) -> dict:
    """The height solver's view of a map for the page: per tile its role and the role's
    source (indices into roles/sources), its solved height in half-steps, and the bent
    constraints. Without scipy: only the roles, and a note."""
    import heights as H
    g = table.grid(maps, m)
    roles = sorted({r for r in g.roles if r}) + [""]          # "" = unknown, last
    out = {
        "roles": roles, "role": [roles.index(r or "") for r in g.roles],
        "sources": list(H.RoleTable.SOURCES), "source": [H.RoleTable.SOURCES.index(s) for s in g.sources],
        "walk": [int(w) for w in g.walk],
    }
    try:
        import scipy  # noqa: F401
    except ImportError:
        out["note"] = "heights not solved: the solver needs scipy (pip install scipy)"
        return out
    r = H.solve(g)
    out["h"] = r.heights
    out["cost"] = r.cost
    out["bends"] = [[b.a[0], b.a[1], b.b[0], b.b[1], b.kind, b.diff, b.off, b.cost] for b in r.bends]
    return out


def sample_places(m, ids: list[int]) -> list[int]:
    """For each metatile id the map uses: one tile using it, the one furthest from the map's
    edges (so a 5x5 around it fits), as tile index * 2 + 1 if the metatile is blocked
    anywhere on the map. The viewer shows metatiles of a whole tileset in place with it."""
    best: dict[int, tuple[int, int]] = {}
    blocked: set[int] = set()
    for i, b in enumerate(m.blocks):
        mid, x, y = b & METATILE_MASK, i % m.width, i // m.width
        if b & COLLISION_MASK:
            blocked.add(mid)
        score = min(x, y, m.width - 1 - x, m.height - 1 - y, 2)
        if mid not in best or score > best[mid][0]:
            best[mid] = (score, i)
    return [best[mid][1] * 2 + (mid in blocked) for mid in ids]


def write_site(maps: RomMaps, out: Path, selectors: list[str] | None = None, heights: bool = True,
               roles: Path | None = None, outdoor: bool = False) -> int:
    """Writes the site; returns the number of maps written."""
    selectors = selectors or []
    table = None
    if heights:
        import heights as H
        table = H.RoleTable(roles) if roles else H.RoleTable()
    available = maps.list()
    for s in selectors:
        if not any(_matches(m, s) for m in available):
            raise ValueError(f'no map matches "{s}"')
    chosen = [m for m in available if not selectors or any(_matches(m, s) for s in selectors)]
    (out / "maps").mkdir(parents=True, exist_ok=True)
    entries = []
    # tilesets by symbol (by address if bpee.json doesn't name one); the site's metatile
    # search uses them to find every map that uses a metatile
    tilesets: list[str] = []

    def tileset(addr: int) -> int:
        name = maps.data.tileset_name(addr)
        if name not in tilesets:
            tilesets.append(name)
        return tilesets.index(name)
    for g, n, name in chosen:
        m = maps.read(g, n)
        if m is None or (outdoor and m.map_type not in maps.data.outdoor_map_types):
            continue
        w, h, rgba = maps.render(m)
        stem = f"{g}_{n}"
        (out / "maps" / f"{stem}.png").write_bytes(png(w, h, rgba))
        ids = maps.metatile_ids(m)
        sheet_w, sheet_h, sheet = maps.render_sheet(m, ids)
        (out / "maps" / f"{stem}_metatiles.png").write_bytes(png(sheet_w, sheet_h, sheet))
        used: dict[int, int] = {}
        for b in m.blocks:
            used[b & METATILE_MASK] = used.get(b & METATILE_MASK, 0) + 1
        attrs = [maps.attribute(m, i) for i in ids]
        cells = [(x, y) for y in range(m.height) for x in range(m.width)]
        page = {
            "group": g, "num": n, "name": name, "section": m.section, "mapType": m.map_type,
            "layoutId": m.layout_id, "w": m.width, "h": m.height, "image": f"{stem}.png",
            "metatile": [b & METATILE_MASK for b in m.blocks],
            "elevation": [b >> ELEVATION_SHIFT for b in m.blocks],
            "collision": [(b & COLLISION_MASK) >> 10 for b in m.blocks],
            "behavior": m.behaviors,
            "sheet": {"image": f"{stem}_metatiles.png", "cols": 16, "ids": ids,
                      "behavior": [a & 0xFF for a in attrs], "layerType": [a >> 12 for a in attrs],
                      "used": [used.get(i, 0) for i in ids]},
            "walk": [maps.classify(m, x, y) for x, y in cells],
            "height": height_data(maps, m, table) if table else None,
        }
        (out / "maps" / f"{stem}.html").write_text(
            PAGE.format(title=html.escape(name), data=json.dumps(page, separators=(",", ":"))), encoding="utf-8")
        entries.append({"g": g, "n": n, "name": name, "w": m.width, "h": m.height, "section": m.section,
                        "t": [tileset(m.primary), tileset(m.secondary)], "u": sorted(used),
                        "at": sample_places(m, sorted(used))})
    site = {
        "behaviors": {str(k): v.removeprefix("MB_") for k, v in maps.data.behavior_names.items()},
        "walkClasses": WALK_CLASSES,
        "tilesets": tilesets,
        "maps": entries,
    }
    if table:
        # for editing roles in the Tile types pane: the table as it is, and the role names
        import heights as H
        site["roles"] = {"file": table.path.name, "table": table.raw, "names": list(H.ROLES)}
    (out / "maps.js").write_text("window.SITE = " + json.dumps(site, separators=(",", ":")) + ";\n", encoding="utf-8")
    for f in ("viewer.js", "viewer.css", "index.html"):
        shutil.copyfile(WEB / f, out / f)
    return len(entries)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", type=Path)
    ap.add_argument("--out", type=Path, default=Path("build/maps"))
    ap.add_argument("--map", action="append", default=[])
    ap.add_argument("--roles", type=Path)
    ap.add_argument("--no-heights", action="store_true")
    ap.add_argument("--outdoor", action="store_true")
    args = ap.parse_args()
    if not args.no_heights:
        try:
            import scipy  # noqa: F401
        except ImportError:
            print(f"warning: heights not solved: {sys.executable} has no scipy (pip install scipy);"
                  " the pages get height roles only", file=sys.stderr)
    try:
        if args.rom:
            rom = args.rom.read_bytes()
        else:
            print("no --rom: using the built-in fake ROM (demo)")
            rom = fake_rom.build()
        sel = [s for part in args.map for s in part.split(",") if s]
        n = write_site(RomMaps(rom), args.out, sel, heights=not args.no_heights, roles=args.roles,
                       outdoor=args.outdoor)
    except (OSError, ValueError) as e:
        print(e, file=sys.stderr)
        return 1
    if not n and args.outdoor:
        print("no outdoor maps among the maps chosen (--outdoor)", file=sys.stderr)
        return 1
    print(f"wrote {n} maps to {args.out.resolve()}; open {args.out.resolve() / 'index.html'}")
    return 0 if n else 1


if __name__ == "__main__":
    sys.exit(main())
