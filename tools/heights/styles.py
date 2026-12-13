"""Terrain styles: how a tile's cliffs and rock look in 3D (styles_<game>.json), and their
colours, sampled from the game's own graphics of each style's cliff metatiles."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import patterns as P

STYLES_JSON = Path(__file__).resolve().parent / "styles_bpee.json"
SHAPES = ("creased", "strata", "rounded", "jagged", "smooth")
CLIFF_ROLES = ("face_", "side_", "corner_", "lip_", "door_")


def parse_ranges(text: str) -> list[tuple[int, int]]:
    """'0x220-0x265,0x2D6' -> [(0x220, 0x265), (0x2D6, 0x2D6)]"""
    out = []
    for part in text.split(","):
        lo, _, hi = part.strip().partition("-")
        out.append((int(lo, 16), int(hi or lo, 16)))
    return out


class StyleTable:
    def __init__(self, path: Path = STYLES_JSON):
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        self.names: list[str] = list(d["styles"])
        self.params: dict[str, dict] = d["styles"]
        self.default: str = d["default"]
        self.behaviors: dict[str, str] = d.get("behaviors", {})
        self.tilesets: dict[str, tuple[str | None, list]] = {}
        for ts, t in d.get("tilesets", {}).items():
            ranges = [(r, style) for k, style in t.items() if k != "default" for r in parse_ranges(k)]
            self.tilesets[ts] = (t.get("default"), ranges)
        self.maps = d.get("maps", {})
        # blocks of metatiles that take a style as a whole (patterns.py): a rock of four pieces
        self.patterns_raw = [(t["tileset"], t["rows"], t["style"]) for t in d.get("patterns", [])]
        self.patterns = [(ts, P.parse_rows(rows), style) for ts, rows, style in self.patterns_raw]
        # rocks standing in the sea, any size (patterns.rocks()): (pieces, water, style)
        self.rocks = [(P.parse_ids(r["pieces"]), P.parse_ids(r.get("water", {})), r.get("water_behaviors", []),
                       r["style"]) for r in d.get("rocks", [])]
        for name, p in self.params.items():
            for k, v in p.get("colors", {}).items():
                if k not in ("top", "lip", "face", "crease") or not (len(v) == 7 and v[0] == "#"):
                    raise ValueError(f'style "{name}": colors are top, lip, face and crease, as "#rrggbb"')
            if p.get("shape") not in SHAPES:
                raise ValueError(f'style "{name}": shape must be one of {", ".join(SHAPES)}')
        used = [self.default, *self.behaviors.values()]
        for default, ranges in self.tilesets.values():
            used += [default] if default else []
            used += [s for _, s in ranges]
        used += [s for _, _, s in self.patterns]
        used += [r[3] for r in self.rocks]
        for m in self.maps.values():
            used += list(m.get("metatiles", {}).values()) + list(m.get("tiles", {}).values())
        for s in used:
            if s not in self.params:
                raise ValueError(f'unknown terrain style "{s}" (known: {", ".join(self.names)})')

    def of_metatile(self, tileset: str, mid: int) -> str | None:
        """The style a tileset gives metatile `mid` (its ranges, then its default)."""
        default, ranges = self.tilesets.get(tileset, (None, []))
        for (lo, hi), style in ranges:
            if lo <= mid <= hi:
                return style
        return default

    def at_patterns(self, m, tileset_of, maps=None) -> dict[tuple[int, int], str]:
        """The style of each tile of map `m` (a StaticMap) that is part of a pattern's block
        or of a rock standing in the sea (`maps`: decomp.DecompMaps or the map viewer's
        RomMaps, which say where the water is; without it, no rocks)."""
        out = {}
        for ts, cells, style in self.patterns:
            for x, y in P.find(m, tileset_of, ts, cells):
                for j in range(len(cells)):
                    for i in range(len(cells[0])):
                        out[(x + i, y + j)] = style
        if maps:
            for pieces, water, behaviors, style in self.rocks:
                for group in P.rocks(m, tileset_of, pieces, water, P.sea(maps, m, behaviors)):
                    out.update({t: style for t in group})
        return out

    def style(self, map_name: str, x: int, y: int, mid: int, tileset: str, behavior: str,
              patterns: dict[tuple[int, int], str] | None = None) -> str:
        """Most specific first: the map's tile, the map's metatile, a pattern's block
        (`patterns`: at_patterns()), the behaviour, the tileset's ranges and default, then
        the table's default."""
        over = self.maps.get(map_name, {})
        if f"{x},{y}" in over.get("tiles", {}):
            return over["tiles"][f"{x},{y}"]
        metas = {int(k, 16): v for k, v in over.get("metatiles", {}).items()}
        if mid in metas:
            return metas[mid]
        if patterns and (x, y) in patterns:
            return patterns[(x, y)]
        if behavior in self.behaviors:
            return self.behaviors[behavior]
        return self.of_metatile(tileset, mid) or self.default


def _lum(c):
    return 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]


def _mean(cs):
    return tuple(round(sum(c[i] for c in cs) / len(cs)) for i in range(3)) if cs else (128, 128, 128)


def _hex(c):
    return "#%02x%02x%02x" % c


PARTNER = "gTileset_General"   # the primary tileset a secondary one's metatiles are drawn with


def samples(table: StyleTable, roles: dict, gfx) -> tuple[dict[str, list], dict[str, list]]:
    """The pixels of each style's cliff metatiles (roles: the role table's "tilesets";
    gfx: tilegfx.TileGraphics), as (faces, lips). A secondary tileset's metatiles are drawn
    with PARTNER as their primary; the palettes their cliffs use are their own. Grass (more
    green than red or blue) is left out, and water too unless the style keeps_blue."""
    face: dict[str, list] = {s: [] for s in table.names}
    lip: dict[str, list] = {s: [] for s in table.names}
    for ts, entries in roles.items():
        if ts not in gfx.names():
            continue
        pri, sec = (PARTNER, ts) if gfx.is_secondary(ts) else (ts, None)
        for k, role in entries.items():
            parts = (role or "").split("+")
            if not any(p.startswith(CLIFF_ROLES) for p in parts):
                continue
            mid = int(k, 16)
            style = table.of_metatile(ts, mid) or table.default
            keep_blue = table.params[style].get("keep_blue", False)
            px = [c for c in gfx.metatile(pri, sec, mid)
                  if not (c[1] > c[0] and c[1] > c[2]) and (keep_blue or not c[2] > c[0] + 20)]
            (lip if any(p.startswith("lip_") for p in parts) else face)[style].extend(px)
    # a pattern's style (a rock of four pieces) samples its block's metatiles: each cell's
    # first, the block's usual look (the others may be drawn against a beach)
    for ts, rows, style in table.patterns_raw:
        if ts not in gfx.names():
            continue
        pri, sec = (PARTNER, ts) if gfx.is_secondary(ts) else (ts, None)
        keep_blue = table.params[style].get("keep_blue", False)
        for mid in sorted({int(c.split("|")[0], 16) for row in rows for c in row.split()}):
            face[style].extend(c for c in gfx.metatile(pri, sec, mid)
                               if not (c[1] > c[0] and c[1] > c[2]) and (keep_blue or not c[2] > c[0] + 20))
    # a rock's style that nothing above sampled (Route 115's olive rocks) samples its pieces
    for pieces, _, _, style in table.rocks:
        if face[style] or lip[style]:
            continue
        keep_blue = table.params[style].get("keep_blue", False)
        for ts, ids in pieces.items():
            if ts not in gfx.names():
                continue
            pri, sec = (PARTNER, ts) if gfx.is_secondary(ts) else (ts, None)
            for mid in sorted(ids):
                face[style].extend(c for c in gfx.metatile(pri, sec, mid)
                                   if not (c[1] > c[0] and c[1] > c[2]) and (keep_blue or not c[2] > c[0] + 20))
    return face, lip


def palettes(table: StyleTable, roles: dict, gfx) -> dict[str, dict[str, str]]:
    """Each style's colours from the pixels of its cliff metatiles (samples): crease: the
    darkest pixels, face: the upper middle, lip: the brightest, top: the commonest colour
    of its lips (or faces)."""
    face, lip = samples(table, roles, gfx)
    out = {}
    for s in table.names:
        f = sorted(face[s] or lip[s], key=_lum)
        n = len(f)
        if not n:
            continue
        both = sorted(f + lip[s], key=_lum)
        out[s] = {"crease": _hex(_mean(f[: max(1, n * 15 // 100)])),
                  "face": _hex(_mean(f[n * 50 // 100: max(n * 50 // 100 + 1, n * 90 // 100)])),
                  "lip": _hex(_mean(both[-max(1, len(both) // 10):])),
                  "top": _hex(Counter(lip[s] or f).most_common(1)[0][0])}
    return out
