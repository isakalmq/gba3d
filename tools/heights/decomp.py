"""Maps straight from a pokeemerald checkout (pret's decomp), so the height solver runs on real
maps without a ROM: layouts (data/layouts), the maps that use them (data/maps/*/map.json)
and each tileset's metatile attributes (src/data/tilesets/headers.h, metatiles.h).

Gives the same StaticMap the map viewer reads from a ROM, and the same classify(), so
heights.RoleTable.grid() takes either. Tilesets are named by their symbol (gTileset_General).
"""

from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mapviewer"))
import rom as R  # noqa: E402


class _Data:
    """The parts of rom.GameData that classify() and RoleTable use, with tilesets named."""

    def __init__(self, game: R.GameData, tilesets: list[str]):
        self.behavior_names = game.behavior_names
        self.surfable = game.surfable
        self.tile_classes = game.tile_classes
        self.ledge_corners = game.ledge_corners
        # a StaticMap's tileset "address" is an index into this list (from 1)
        self._tilesets = tilesets

    def tileset_name(self, addr: int) -> str:
        return self._tilesets[addr - 1] if 0 < addr <= len(self._tilesets) else f"0x{addr:08X}"


class DecompMaps:
    def __init__(self, root: Path, game: R.GameData | None = None):
        self.root = Path(root)
        game = game or R.GameData()
        self._layouts = {
            l["id"]: l
            for l in json.loads((self.root / "data/layouts/layouts.json").read_text())["layouts"]
            if "blockdata_filepath" in l
        }
        self._maps: dict[str, str] = {}  # map name (ROUTE104) -> layout id
        for p in sorted((self.root / "data/maps").glob("*/map.json")):
            m = json.loads(p.read_text())
            self._maps[m["id"].removeprefix("MAP_")] = m["layout"]
        self._attr_files = self._tileset_attributes()
        self.data = _Data(game, sorted(self._attr_files))
        self._index = {name: i + 1 for i, name in enumerate(sorted(self._attr_files))}
        self._attrs: dict[str, list[int]] = {}

    def _tileset_attributes(self) -> dict[str, Path]:
        src = self.root / "src/data/tilesets"
        files = dict(
            re.findall(
                r'const u16 (gMetatileAttributes_\w+)\[\] = INCBIN_U16\("([^"]+)"\)', (src / "metatiles.h").read_text()
            )
        )
        out = {}
        for ts, attrs in re.findall(
            r"const struct Tileset (gTileset_\w+) =\s*\{.*?\.metatileAttributes = (\w+)",
            (src / "headers.h").read_text(),
            re.S,
        ):
            if attrs in files:
                out[ts] = self.root / files[attrs]
        return out

    def list(self) -> list[str]:
        return [name for name, lay in self._maps.items() if lay in self._layouts]

    def _attributes(self, ts: str) -> list[int]:
        if ts not in self._attrs:
            p = self._attr_files.get(ts)
            raw = p.read_bytes() if p else b""
            self._attrs[ts] = list(struct.unpack(f"<{len(raw) // 2}H", raw))
        return self._attrs[ts]

    def read(self, name: str) -> R.StaticMap:
        lay = self._layouts[self._maps[name]]
        w, h = lay["width"], lay["height"]
        raw = (self.root / lay["blockdata_filepath"]).read_bytes()
        blocks = list(struct.unpack(f"<{w * h}H", raw[: w * h * 2]))
        pri, sec = self._attributes(lay["primary_tileset"]), self._attributes(lay["secondary_tileset"])

        def behavior(b: int) -> int:
            mid = b & R.METATILE_MASK
            table, i = (pri, mid) if mid < R.METATILES_IN_PRIMARY else (sec, mid - R.METATILES_IN_PRIMARY)
            return table[i] & 0xFF if i < len(table) else 0

        return R.StaticMap(
            0,
            0,
            name,
            "",
            0,
            0,
            w,
            h,
            blocks,
            [behavior(b) for b in blocks],
            self._index.get(lay["primary_tileset"], 0),
            self._index.get(lay["secondary_tileset"], 0),
        )

    def classify(self, m: R.StaticMap, x: int, y: int) -> int:
        return R.RomMaps.classify(self, m, x, y)  # only uses self.data
