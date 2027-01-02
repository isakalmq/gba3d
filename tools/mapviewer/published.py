#!/usr/bin/env python3
"""Writes the map viewer as part of the public model viewer (docs/model-viewer.md), at OUT:

    python3 tools/mapviewer/published.py --rom build/emerald.gba [--out build/viewer/maps]
        [--renders build/maps/3d] [--map NAME,...] [--jobs N] [--no-render]

The same pages as mapviewer.py's, with every layer and the client's 3D renders, but nothing the
game's own files hold: the original's graphics and the maps' tiles, elevations and behaviours are
read from the visitor's ROM in the browser (web/published.js, with the model viewer's decoder).
Renders the maps in 3D first, those that changed; needs `make client`, `make godot` and Pillow."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mapviewer  # noqa: E402
from rom import RomMaps  # noqa: E402

ROOT = mapviewer.ROOT
QUALITY = 70  # of the renders' WebP
# what the page reads from the ROM instead (web/published.js)
FROM_ROM = ("metatile", "elevation", "collision", "behavior")
SHEET_FROM_ROM = ("behavior", "layerType", "used")
MODULE = '<script type="module" src="../published.js"></script>'

# what the worker processes share (set before they fork)
_shared: tuple | None = None


def pack_renders(renders: Path, out: Path, stem: str) -> dict | None:
    """Writes a map's 3D renders as WebP, those that changed; what the page needs to show them."""
    info = mapviewer.render_info(renders / f"{stem}.json")
    for view in info["views"] if info else []:
        source = renders / Path(view["image"]).name
        target = out / source.with_suffix(".webp").name
        if not target.exists() or target.stat().st_mtime < source.stat().st_mtime:
            Image.open(source).save(target, "WEBP", quality=QUALITY, method=4)
        view["image"] = f"../3d/{target.name}"
    return info


def _write_page(job: tuple[int, int, str]) -> dict:
    maps, out, renders, table, grounds, layouts = _shared
    m = maps.read(*job[:2])
    stem = f"{m.group}_{m.num}"
    page = mapviewer.page_data(maps, m, table, grounds)
    for key in FROM_ROM:
        del page[key]
    for key in SHEET_FROM_ROM:
        del page["sheet"][key]
    page["layout"] = layouts[m.group, m.num]
    page["render3d"] = pack_renders(renders, out / "3d", stem)
    mapviewer.write_page(out / "maps" / f"{stem}.html", page, MODULE)
    return mapviewer.map_entry(m)


def write(rom: Path, out: Path, renders: Path, selectors: list[str], jobs: int) -> int:
    """Writes the site; the number of maps in it."""
    import bridge
    import grounds as GR
    import heights as H

    maps = RomMaps(rom.read_bytes())
    chosen = mapviewer.chosen_maps(maps, selectors)
    layouts = {(m["group"], m["num"]): m["layout"] for m in bridge.objects(rom)["maps"]}
    for folder in ("maps", "3d"):
        (out / folder).mkdir(parents=True, exist_ok=True)
    table = H.RoleTable()
    global _shared
    _shared = (maps, out, renders, table, GR.GroundTable(), layouts)
    try:
        entries = mapviewer.each_map(_write_page, chosen, jobs)
    finally:
        _shared = None
    site = mapviewer.site_data(maps, entries, table)
    mapviewer.write_list(out / "maps.js", {**site, "published": {"code": maps.data.game_code}})
    for name in ("viewer.js", "published.js", "viewer.css", "index.html"):
        shutil.copyfile(mapviewer.WEB / name, out / name)
    return len(entries)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "build/viewer/maps")
    ap.add_argument("--renders", type=Path, default=ROOT / "build/maps/3d")
    ap.add_argument("--map", default="")
    ap.add_argument("--no-render", action="store_true", help="show the 3D renders there are")
    ap.add_argument("-j", "--jobs", type=int, default=mapviewer.jobs_default())
    args = ap.parse_args()
    selectors = [s for s in args.map.split(",") if s]
    try:
        if not args.no_render:
            chosen = mapviewer.chosen_maps(RomMaps(args.rom.read_bytes()), selectors)
            todo = mapviewer.stale_renders(args.rom, args.renders, chosen)
            mapviewer.render_3d(args.rom, args.renders, [name for _, _, name in todo], jobs=args.jobs)
        n = write(args.rom, args.out, args.renders, selectors, args.jobs)
    except (OSError, ValueError) as e:
        print(e, file=sys.stderr)
        return 1
    size = sum(p.stat().st_size for p in args.out.rglob("*") if p.is_file())
    print(f"{args.out}: {n} maps, {size / 1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
