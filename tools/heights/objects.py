"""Object classes: which metatiles show a thing standing on the ground (a tree, a fence, a
boulder, a building) rather than the ground or rock itself (objects_<game>.json).

The 3D terrain shapes every blocked tile as rock unless the table gives its metatile a
class; the view then models the object, or marks it as blocked. The table is data, by
tileset and metatile id, like the role table; an object classifier will fill it later.

  python3 tools/heights/objects.py seed ../pokeemerald     # add guesses for unlisted metatiles

`seed` is a starting point to edit by hand, not a classifier: a blocked metatile used on an
outdoor map, with no cliff role and not a waterfall, is guessed an object when less than
half of its pixels are colours of its terrain style's cliff tiles; "tree" when mostly
green, else "object" (unnamed). Entries already in the table are kept.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

OBJECTS_JSON = Path(__file__).resolve().parent / "objects_bpee.json"
# tree: our tree models; object: something blocked, not yet named
CLASSES = ("tree", "fence", "boulder", "building", "sign", "lava", "object")


class ObjectTable:
    def __init__(self, path: Path = OBJECTS_JSON):
        self.path = Path(path)
        d = self.raw = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.tilesets = {ts: {int(k, 16): v for k, v in t.items()} for ts, t in d.get("tilesets", {}).items()}
        for ts, t in self.tilesets.items():
            for mid, c in t.items():
                if c not in CLASSES:
                    raise ValueError(f'{ts} {mid:#05x}: unknown object class "{c}" (known: {", ".join(CLASSES)})')

    def of_metatile(self, tileset: str, mid: int) -> str | None:
        return self.tilesets.get(tileset, {}).get(mid)

    def save(self) -> None:
        out = {"_doc": self.raw.get("_doc", "Object classes of Emerald's metatiles (tools/heights/objects.py): "
                                            "tileset symbol -> metatile id -> class. Unlisted blocked tiles are rock."),
               "tilesets": {ts: {f"{mid:#05x}": c for mid, c in sorted(t.items())}
                            for ts, t in sorted(self.tilesets.items()) if t}}
        self.path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")


def seed(root: Path, table: ObjectTable) -> int:
    """Guess classes for the blocked metatiles of outdoor maps that the table doesn't list."""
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
                if beh == "MB_WATERFALL" or mid in table.tilesets.get(ts, {}):
                    continue
                if any(p.startswith(ST.CLIFF_ROLES) for p in (g.roles[y * m.width + x] or "").split("+")):
                    continue
                px = gfx.metatile(pri, sec, mid)
                colours = rock[styles.style(name, x, y, mid, ts, beh)]
                if sum(c in colours for c in px) >= len(px) / 2:
                    continue   # rock
                green = sum(1 for c in px if c[1] > c[0] and c[1] > c[2])
                table.tilesets.setdefault(ts, {})[mid] = "tree" if green >= len(px) / 2 else "object"
                added += 1
    return added


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed", help="add guesses for blocked metatiles the table doesn't list")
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
