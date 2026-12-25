"""The object tables (docs/objects.md), for the tools: native/data/object_types.json (the
types and their models, for any game) and native/data/objects_bpee.json (which of
Emerald's metatiles draw which type: patterns of several tiles, single tiles, location
overrides). The bridge reads the same files (native/src/objects.hpp) to find objects on a
map.

  python3 tools/heights/objects.py seed ../pokeemerald     # name the unnamed blocked metatiles "unknown"

`seed` is a starting point to edit by hand, not a classifier: a blocked metatile used on an
outdoor map, with no cliff role and not a waterfall, that no pattern or tile entry names,
is added as a single tile when less than half of its pixels are colours of its terrain
style's cliff tiles: "unknown.plant" when mostly green, else "unknown". Name them by
moving them into a pattern or giving them a type. Metatiles listed under "empty" (plain
ground with nothing on it, such as open sea the game blocks) and ledge corners
(tiles_bpee.json) are never added.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import roles as RO

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mapviewer"))
import rom as R  # noqa: E402  (the game's tile table: where the secondary tileset's ids start)

DATA = Path(__file__).resolve().parents[2] / "native" / "data"
TYPES_JSON = DATA / "object_types.json"
OBJECTS_JSON = DATA / "objects_bpee.json"


def cell_ids(cell: str) -> list[int]:
    """A pattern cell's metatile ids: "1dc|1e4", "?048" (optional), "." (any)."""
    cell = cell.lstrip("?")
    return [] if cell == "." else [int(i, 16) for i in cell.split("|")]


class ObjectTable:
    def __init__(self, path: Path = OBJECTS_JSON, types: Path = TYPES_JSON):
        self.path = Path(path)
        self.types = json.loads(Path(types).read_text(encoding="utf-8"))["types"]
        d = self.raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.patterns = d.get("patterns", [])
        self.tiles = {ts: {int(k, 16): v for k, v in t.items()} for ts, t in d.get("tiles", {}).items()}
        self.overrides = d.get("overrides", [])
        self.empty = {ts: {int(k, 16) for k in ids} for ts, ids in d.get("empty", {}).items()}
        self.parts: dict[str, dict[int, str]] = {}
        self.pieces: dict[str, dict[int, str]] = {}  # the piece (mesh of its type's kit) a metatile is
        for p in self.patterns:
            self._known(p["type"], "pattern")
            widths = {len(r.split()) for r in p["rows"]}
            if len(widths) != 1:
                raise ValueError(f"pattern {p['type']}: rows of different widths")
            for row in p["rows"]:
                for cell in row.split():
                    for mid in cell_ids(cell):
                        ts = p.get("primary") if mid < R.METATILES_IN_PRIMARY else p.get("secondary")
                        if not ts:
                            raise ValueError(f"pattern {p['type']}: name the tileset of {mid:#05x}")
                        if p.get("part", True) and self.types[p["type"]].get("fragments") != "terrain":
                            self.parts.setdefault(ts, {}).setdefault(mid, p["type"])
                            if "piece" in p:
                                self.pieces.setdefault(ts, {}).setdefault(mid, p["piece"])
        for ts, t in self.tiles.items():
            for mid, c in t.items():
                self._known(c, f"{ts} {mid:#05x}")
        for ts, ids in self.empty.items():
            for mid in ids & set(self.tiles.get(ts, {})):
                raise ValueError(f"{ts} {mid:#05x}: an empty metatile can't be an object tile")
        for o in self.overrides:
            self._known(o["use"], f"override at {o['map']}")
            if "type" in o:
                self._known(o["type"], f"override at {o['map']}")

    def _known(self, type_: str, where: str) -> None:
        if type_ not in self.types:
            raise ValueError(f'{where}: unknown object type "{type_}" (known: {", ".join(sorted(self.types))})')

    def of_metatile(self, tileset: str, mid: int) -> str | None:
        """The type a metatile draws (a part of): a pattern's, else the single-tile table's."""
        return self.parts.get(tileset, {}).get(mid) or self.tiles.get(tileset, {}).get(mid)

    def save(self) -> None:
        out = {
            **self.raw,
            "tiles": {
                ts: {f"{mid:#05x}": c for mid, c in sorted(t.items())} for ts, t in sorted(self.tiles.items()) if t
            },
        }
        self.path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def seed(root: Path, table: ObjectTable) -> int:
    """Add the blocked metatiles of outdoor maps that the table doesn't name, as unknowns."""
    import decomp
    import export
    import heights as H
    import rom as R
    import styles as ST
    import tilegfx

    maps = decomp.DecompMaps(root)
    roles = H.RoleTable()
    styles = ST.StyleTable()
    gfx = tilegfx.TileGraphics(root)
    faces, lips = ST.samples(styles, roles.raw.get("tilesets", {}), gfx)
    rock = {n: set(faces[n]) | set(lips[n]) for n in styles.names}
    headers = export.map_headers(root)
    added = 0
    for name in sorted(maps.list()):
        if headers[name]["map_type"] not in export.OUTDOOR:
            continue
        m = maps.read(name)
        g = roles.grid(maps, m)
        pri, sec = maps.data.tileset_name(m.primary), maps.data.tileset_name(m.secondary)
        for y in range(m.height):
            for x in range(m.width):
                if maps.classify(m, x, y) != R.BLOCKED:
                    continue
                mid = m.metatile(x, y)
                ts = pri if mid < R.METATILES_IN_PRIMARY else sec
                beh = maps.data.behavior_names.get(m.behavior(x, y), "")
                if (
                    maps.data.tile_classes.get(beh) == "waterfall"
                    or table.of_metatile(ts, mid)
                    or mid in table.empty.get(ts, ())
                    or mid in maps.data.ledge_corners.get(ts, ())
                ):
                    continue
                if RO.is_cliff(g.roles[y * m.width + x]):
                    continue
                px = gfx.metatile(pri, sec, mid)
                colours = rock[styles.style(name, x, y, mid, ts, beh)]
                if sum(c in colours for c in px) >= len(px) / 2:
                    continue  # rock
                green = sum(1 for c in px if c[1] > c[0] and c[1] > c[2])
                table.tiles.setdefault(ts, {})[mid] = "unknown.plant" if green >= len(px) / 2 else "unknown"
                added += 1
    return added


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed", help="add the blocked metatiles the table doesn't name, as unknowns")
    s.add_argument("decomp", type=Path, help="a pokeemerald checkout")
    s.add_argument("--table", type=Path, default=OBJECTS_JSON)
    args = ap.parse_args()
    table = ObjectTable(args.table)
    n = seed(args.decomp, table)
    table.save()
    print(f"added {n} metatile(s) to {args.table}")
    return 0


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mapviewer"))
    raise SystemExit(main())
