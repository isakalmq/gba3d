#!/usr/bin/env python3
"""Writes a static, self-contained map viewer site (open index.html straight from disk).

  python3 tools/mapviewer/mapviewer.py --rom emerald.gba --out build/maps

Maps are read by the bridge (`make data-tool` builds the gba3d-data it runs, bridge.py).
    --rom PATH   Emerald (US) ROM; without it a small built-in fake ROM is used (demo)
    --out DIR    output directory (default build/maps)
    --map SEL    only these maps; SEL is NAME (e.g. LITTLEROOT_TOWN), GROUP.NUM or a comma
                 list; repeatable. Default: every map in the ROM

    --roles PATH height role table (default tools/heights/roles_bpee.json)
    --no-heights skip the height solver
    --outdoor    only outdoor maps: towns, cities, routes, ocean routes and underwater
                 maps (the map types the game's IsMapTypeOutdoors counts)
    --3d         render the maps in 3D first, into OUT/3d: the client's own 3D view of each
                 map as the game frames it and from four sides in a 2:1 dimetric projection
                 (client/src/map_renderer.hpp).
                 Needs --rom, `make client` and `make godot`, and Godot (GODOT=, default godot);
                 without a display it runs under xvfb-run. Renders already in OUT/3d are
                 shown whether or not --3d is given, and are only redone when the ROM, the
                 client library or Godot's assets are newer than them.
    --rerender   with --3d: render every chosen map again, up to date or not
    -j, --jobs N how many maps to work on at once: pages, and Godot processes rendering
                 in 3D (default: the number of CPUs)

Each map page also has a 3D mode showing those renders, a Metatiles mode listing every metatile of its tilesets, and a Tile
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
import multiprocessing
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "heights"))
import fake_rom  # noqa: E402
from rom import (
    ELEVATION_SHIFT,
    METATILE_MASK,
    COLLISION_MASK,
    WALK_CLASSES,  # noqa: E402
    RomMaps,
    png,
)

WEB = Path(__file__).resolve().parent / "web"
ROOT = Path(__file__).resolve().parents[2]

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title} - map viewer</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="../viewer.css"></head>
<body class="map-page">
<script src="../maps.js"></script>
<script>window.MAP = {data};</script>
{script}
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
    roles = sorted({r for r in g.roles if r}) + [""]  # "" = unknown, last
    out = {
        "roles": roles,
        "role": [roles.index(r or "") for r in g.roles],
        "sources": list(H.RoleTable.SOURCES),
        "source": [H.RoleTable.SOURCES.index(s) for s in g.sources],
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


def ground_data(maps, m, grounds, roles=None, heights=None) -> dict:
    """The map's ground classes per quarter tile (tools/heights/grounds.py) for the page:
    the class names and colours, each quarter's class as the table knows it (-1: unknown)
    and resolved (the unknown ones filled in from the ground around them)."""
    import grounds as GR

    grid = roles.grid(maps, m) if roles else None
    if grid:
        import overpasses as OV

        m = OV.laid_open(m, grid.overpasses)  # the ground under the bridges, as the grid
    if grid and heights is not None:
        import heights as H

        result = H.Result(grid, heights, [])
        known, resolved, _ = GR.layered_grounds(grounds, maps, m, result, roles.rock_tops)
    else:
        known, resolved = GR.map_grounds(grounds, maps, m, grid.roles if grid else None)
    index = {n: i for i, n in enumerate(grounds.names)}
    return {
        "names": grounds.names,
        "colors": [grounds.classes[n] for n in grounds.names],
        "known": [index[c] if c else -1 for c in known],
        "q": [index[c] for c in resolved],
    }


def render_info(path: Path) -> dict | None:
    """A map's 3D renders (map_renderer.hpp's JSON), with their images' paths from its page."""
    if not path.exists():
        return None
    r = json.loads(path.read_text(encoding="utf-8"))
    for v in r["views"]:
        v["image"] = "../3d/" + v["image"]
    return r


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


def chosen_maps(maps: RomMaps, selectors: list[str], outdoor: bool = False) -> list[tuple[int, int, str]]:
    """The maps the selectors name (all without any), outdoor ones only if `outdoor`."""
    available = maps.list()
    for s in selectors:
        if not any(_matches(m, s) for m in available):
            raise ValueError(f'no map matches "{s}"')
    out = []
    for g, n, name in available:
        if selectors and not any(_matches((g, n, name), s) for s in selectors):
            continue
        m = maps.read(g, n)
        if m is None or (outdoor and m.map_type not in maps.data.outdoor_map_types):
            continue
        out.append((g, n, name))
    return out


def jobs_default() -> int:
    return os.cpu_count() or 1


def render_inputs() -> float:
    """When the renderer last changed: the client library and the Godot project's assets
    (models, shaders, textures). Renders older than this, or than the ROM, are redone."""
    newest = 0.0
    for top in (ROOT / "godot" / "bin", ROOT / "godot" / "assets"):
        for dirpath, _, files in os.walk(top):
            for f in files:
                newest = max(newest, os.stat(os.path.join(dirpath, f)).st_mtime)
    return newest


def stale_renders(rom: Path, out: Path, maps: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    """The maps whose renders in `out` are missing or older than the ROM or the renderer."""
    since = max(render_inputs(), rom.stat().st_mtime)
    stale = []
    for g, n, name in maps:
        info = out / f"{g}_{n}.json"
        if not info.exists() or info.stat().st_mtime < since:
            stale.append((g, n, name))
        else:
            try:
                views = json.loads(info.read_text(encoding="utf-8"))["views"]
                if not all((out / v["image"]).exists() for v in views):
                    stale.append((g, n, name))
            except (ValueError, KeyError):
                stale.append((g, n, name))
    return stale


def render_3d(rom: Path, out: Path, names: list[str], godot: str | None = None, jobs: int = 1) -> None:
    """Render the maps in 3D into `out` with the client (Godot, --render-maps), split over
    `jobs` Godot processes at once."""
    godot = godot or os.environ.get("GODOT", "godot")
    if not names:
        return
    jobs = max(1, min(jobs, len(names)))
    xvfb = not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY")
    if xvfb and not shutil.which("xvfb-run"):
        raise OSError("rendering in 3D needs a display, or xvfb-run")
    print(f"rendering {len(names)} map(s) in 3D into {out}, {jobs} at a time ...")
    # a user folder each: processes that share one race for its shader cache, and maps lose their shadows
    folders = [tempfile.TemporaryDirectory() for _ in range(jobs)]
    procs = []
    for i in range(jobs):
        cmd = [
            godot,
            "--path",
            str(ROOT / "godot"),
            "--rendering-driver",
            "opengl3",
            "--",
            "--render-maps",
            str(out.resolve()),
            "--rom",
            str(rom.resolve()),
            "--maps",
            ",".join(names[i::jobs]),
        ]
        if xvfb:
            cmd = ["xvfb-run", "-a", "-s", "-screen 0 1280x800x24"] + cmd
        env = {**os.environ, "XDG_DATA_HOME": folders[i].name}
        procs.append(subprocess.Popen(cmd, stdin=subprocess.DEVNULL, env=env))
    failed = [p for p in procs if p.wait() != 0]
    for folder in folders:
        folder.cleanup()
    if failed:
        raise OSError("the 3D renderer failed (did `make client` and `make godot` run?)")


# what write_site's worker processes share (set before they fork)
_site: tuple | None = None


def page_data(maps, m, table, grounds) -> dict:
    """What a map's page shows of it, but for the pictures."""
    ids = maps.metatile_ids(m)
    used: dict[int, int] = {}
    for b in m.blocks:
        used[b & METATILE_MASK] = used.get(b & METATILE_MASK, 0) + 1
    attrs = [maps.attribute(m, i) for i in ids]
    solved = height_data(maps, m, table) if table else None
    return {
        "group": m.group,
        "num": m.num,
        "name": m.name,
        "section": m.section,
        "mapType": m.map_type,
        "layoutId": m.layout_id,
        "w": m.width,
        "h": m.height,
        "metatile": [b & METATILE_MASK for b in m.blocks],
        "elevation": [b >> ELEVATION_SHIFT for b in m.blocks],
        "collision": [(b & COLLISION_MASK) >> 10 for b in m.blocks],
        "behavior": m.behaviors,
        "sheet": {
            "cols": 16,
            "ids": ids,
            "behavior": [a & 0xFF for a in attrs],
            "layerType": [a >> 12 for a in attrs],
            "used": [used.get(i, 0) for i in ids],
        },
        "walk": [maps.classify(m, x, y) for y in range(m.height) for x in range(m.width)],
        "height": solved,
        "ground": ground_data(maps, m, grounds, table, solved.get("h") if solved else None) if grounds else None,
    }


def map_entry(m) -> dict:
    """A map in the site's list, with its tilesets as addresses (site_data numbers them)."""
    used = sorted({b & METATILE_MASK for b in m.blocks})
    return {
        "g": m.group,
        "n": m.num,
        "name": m.name,
        "w": m.width,
        "h": m.height,
        "section": m.section,
        "t": [m.primary, m.secondary],
        "u": used,
        "at": sample_places(m, used),
    }


def site_data(maps, entries: list[dict], table) -> dict:
    """What the pages share (maps.js). Numbers the entries' tilesets, which are named by symbol (by
    address if bpee.json doesn't name one): the metatile search finds every map that uses one."""
    tilesets: list[str] = []
    for e in entries:
        names = [maps.data.tileset_name(a) for a in e["t"]]
        tilesets += [n for n in dict.fromkeys(names) if n not in tilesets]
        e["t"] = [tilesets.index(n) for n in names]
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
    return site


def write_page(path: Path, page: dict, script: str) -> None:
    data = json.dumps(page, separators=(",", ":"))
    path.write_text(PAGE.format(title=html.escape(page["name"]), data=data, script=script), encoding="utf-8")


def write_list(path: Path, site: dict) -> None:
    path.write_text("window.SITE = " + json.dumps(site, separators=(",", ":")) + ";\n", encoding="utf-8")


def _write_page(job: tuple[int, int, str]) -> dict:
    """One map's page and images; its entry in the site's map list."""
    maps, out, table, grounds = _site
    g, n, _ = job
    m = maps.read(g, n)
    w, h, rgba = maps.render(m)
    stem = f"{g}_{n}"
    (out / "maps" / f"{stem}.png").write_bytes(png(w, h, rgba))
    page = page_data(maps, m, table, grounds)
    sheet_w, sheet_h, sheet = maps.render_sheet(m, page["sheet"]["ids"])
    (out / "maps" / f"{stem}_metatiles.png").write_bytes(png(sheet_w, sheet_h, sheet))
    page["image"] = f"{stem}.png"
    page["sheet"]["image"] = f"{stem}_metatiles.png"
    page["render3d"] = render_info(out / "3d" / f"{stem}.json")
    write_page(out / "maps" / f"{stem}.html", page, '<script src="../viewer.js"></script>')
    return map_entry(m)


def each_map(work, chosen: list, jobs: int) -> list:
    """`work` on every map, `jobs` at a time; what it shares with its processes is set before they fork."""
    if jobs > 1 and len(chosen) > 1 and "fork" in multiprocessing.get_all_start_methods():
        with multiprocessing.get_context("fork").Pool(min(jobs, len(chosen))) as pool:
            return pool.map(work, chosen, chunksize=1)
    return [work(c) for c in chosen]


def write_site(
    maps: RomMaps,
    out: Path,
    selectors: list[str] | None = None,
    heights: bool = True,
    roles: Path | None = None,
    outdoor: bool = False,
    jobs: int = 1,
) -> int:
    """Writes the site; returns the number of maps written, `jobs` at a time. The 3D renders
    in out/3d (render_3d), where there are any, are shown on their maps' pages."""
    selectors = selectors or []
    table = None
    if heights:
        import heights as H

        table = H.RoleTable(roles) if roles else H.RoleTable()
    chosen = chosen_maps(maps, selectors, outdoor)
    (out / "maps").mkdir(parents=True, exist_ok=True)
    import grounds as GR

    grounds = GR.GroundTable() if GR.GROUNDS_JSON.exists() else None
    global _site
    _site = (maps, out, table, grounds)
    try:
        entries = each_map(_write_page, chosen, jobs)
    finally:
        _site = None
    write_list(out / "maps.js", site_data(maps, entries, table))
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
    ap.add_argument("--3d", dest="render3d", action="store_true")
    ap.add_argument("--rerender", action="store_true")
    ap.add_argument("-j", "--jobs", type=int, default=jobs_default())
    args = ap.parse_args()
    if args.render3d and not args.rom:
        print("--3d needs --rom", file=sys.stderr)
        return 1
    if not args.no_heights:
        try:
            import scipy  # noqa: F401
        except ImportError:
            print(
                f"warning: heights not solved: {sys.executable} has no scipy (pip install scipy);"
                " the pages get height roles only",
                file=sys.stderr,
            )
    try:
        if args.rom:
            rom = args.rom.read_bytes()
        else:
            print("no --rom: using the built-in fake ROM (demo)")
            rom = fake_rom.build()
        sel = [s for part in args.map for s in part.split(",") if s]
        if args.render3d:
            chosen = chosen_maps(RomMaps(rom), sel, args.outdoor)
            todo = chosen if args.rerender else stale_renders(args.rom, args.out / "3d", chosen)
            if len(todo) < len(chosen):
                print(
                    f"{len(chosen) - len(todo)} map(s) already rendered in 3D and up to date (--rerender redoes them)"
                )
            render_3d(args.rom, args.out / "3d", [name for _, _, name in todo], jobs=args.jobs)
        n = write_site(
            RomMaps(rom),
            args.out,
            sel,
            heights=not args.no_heights,
            roles=args.roles,
            outdoor=args.outdoor,
            jobs=args.jobs,
        )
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
