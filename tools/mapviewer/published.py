#!/usr/bin/env python3
"""Writes the map viewer as part of the public model viewer (docs/model-viewer.md), at OUT:

    python3 tools/mapviewer/published.py --rom build/emerald.gba [--out build/viewer/maps]
        [--renders build/maps/3d] [--map NAME,...] [--jobs N] [--no-render]

The same pages as mapviewer.py's, with every layer and the client's 3D renders, but nothing the
game's own files hold: the original's graphics and the maps' tiles, elevations and behaviours are
read from the visitor's ROM in the browser (web/published.js, with the model viewer's decoder).
Renders the maps in 3D first, those that changed; needs `make client`, `make godot` and Pillow 11.3+."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

from PIL import Image, features

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mapviewer  # noqa: E402
from rom import RomMaps  # noqa: E402

ROOT = mapviewer.ROOT
# of the renders: about 45 MB for every map, where WebP that looks the same takes 100
AVIF = {"quality": 40, "speed": 7, "max_threads": 1}
# what the page reads from the ROM instead (web/published.js)
FROM_ROM = ("metatile", "elevation", "collision", "behavior")
SHEET_FROM_ROM = ("behavior", "layerType", "used")
MODULE = '<script type="module" src="../published.js"></script>'

# what the worker processes share (set before they fork)
_shared: tuple | None = None


def packed_name(source: Path) -> str:
    """A render's file on the site, named after what is in it: rooms that look the same share one."""
    return hashlib.sha1(source.read_bytes() + repr(AVIF).encode()).hexdigest()[:16] + ".avif"


def _pack(job: tuple[Path, Path]) -> None:
    source, target = job
    part = target.with_suffix(".part")  # a run that is stopped leaves no half picture
    Image.open(source).save(part, "AVIF", **AVIF)
    part.replace(target)


def pack_renders(renders: Path, out: Path, stems: list[str], jobs: int, whole: bool) -> dict[str, dict]:
    """Packs the maps' 3D renders into `out`, each picture once; what the pages need to show them, by
    map. `whole`: these are all the maps, so a picture none of them shows is removed."""
    infos = {stem: info for stem in stems if (info := mapviewer.render_info(renders / f"{stem}.json"))}
    views = [view for info in infos.values() for view in info["views"]]
    sources = [renders / Path(view["image"]).name for view in views]
    wanted: dict[str, Path] = {}
    for view, source in zip(views, sources, strict=True):
        name = packed_name(source)
        wanted.setdefault(name, source)
        view["image"] = f"../3d/{name}"
    if wanted and not features.check("avif"):
        raise OSError("packing the renders needs Pillow 11.3 or newer, with AVIF")
    mapviewer.each_map(_pack, [(s, out / name) for name, s in wanted.items() if not (out / name).exists()], jobs)
    if whole:
        for old in [p for p in out.iterdir() if p.name not in wanted]:
            old.unlink()
    return infos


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
    page["render3d"] = renders.get(stem)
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
    packed = pack_renders(renders, out / "3d", [f"{g}_{n}" for g, n, _ in chosen], jobs, whole=not selectors)
    table = H.RoleTable()
    global _shared
    _shared = (maps, out, packed, table, GR.GroundTable(), layouts)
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
