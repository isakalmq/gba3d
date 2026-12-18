"""Metatile graphics from a pokeemerald checkout: each metatile as 16x16 RGB pixels, drawn as
the game draws it (bottom layer, then the top layer over it; colour 0 is transparent on top).
Needs Pillow. Tilesets are named by symbol (gTileset_General)."""

from __future__ import annotations

import re
import struct
from functools import lru_cache
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mapviewer"))
from rom import METATILES_IN_PRIMARY  # noqa: E402  (the game's tile table)

TILES_IN_PRIMARY = 512  # 8x8 tiles a primary tileset holds (NUM_TILES_IN_PRIMARY)


class TileGraphics:
    def __init__(self, root: Path):
        self.root = Path(root)
        src = self.root / "src/data/tilesets"
        pattern = r'const u32 (gTilesetTiles_\w+)\[\] = INC\w+\("([^"]+)"'
        self._graphics = dict(re.findall(pattern, (src / "graphics.h").read_text()))
        self._graphics.update(re.findall(pattern, (self.root / "src/graphics.c").read_text()))
        self._metatiles = dict(
            re.findall(r'const u16 (gMetatiles_\w+)\[\] = INCBIN_U16\("([^"]+)"\)', (src / "metatiles.h").read_text())
        )
        self._headers, self._secondary = {}, set()
        for name, secondary, tiles, metas in re.findall(
            r"const struct Tileset (gTileset_\w+) =\s*\{.*?\.isSecondary = (\w+),.*?\.tiles = (\w+),"
            r".*?\.metatiles = (\w+),",
            (src / "headers.h").read_text(),
            re.S,
        ):
            self._headers[name] = (tiles, metas)
            if secondary == "TRUE":
                self._secondary.add(name)

    def names(self) -> list[str]:
        return sorted(self._headers)

    def is_secondary(self, tileset: str) -> bool:
        return tileset in self._secondary

    @lru_cache(maxsize=None)
    def _load(self, tileset: str):
        from PIL import Image

        tiles_sym, metas_sym = self._headers[tileset]
        folder = (self.root / self._metatiles[metas_sym]).parent
        img = Image.open(self.root / self._graphics[tiles_sym])
        px, cols = img.load(), img.width // 8
        tiles = [
            [[px[t % cols * 8 + x, t // cols * 8 + y] for x in range(8)] for y in range(8)]
            for t in range(cols * (img.height // 8))
        ]
        palettes = []
        for i in range(16):
            lines = (folder / "palettes" / f"{i:02d}.pal").read_text().split("\n")[3:19]
            palettes.append([tuple(int(v) for v in ln.split()) for ln in lines if ln.strip()])
        raw = (self.root / self._metatiles[metas_sym]).read_bytes()
        return tiles, palettes, struct.unpack(f"<{len(raw) // 2}H", raw)

    def metatile(self, primary: str, secondary: str, mid: int, layers: int = 2) -> list[tuple[int, int, int]]:
        """The 256 pixels (row-major) of metatile `mid` of a tileset pair, as the game draws
        it: tiles and palettes 0-5 from the primary tileset, the rest from the secondary.
        With layers=1 only the lower layer: the ground, without what's drawn over people."""
        p_tiles, p_pals, p_metas = self._load(primary)
        s_tiles, s_pals, s_metas = self._load(secondary) if secondary else ([], p_pals, ())
        pals = p_pals[:6] + s_pals[6:]
        metas, i = (p_metas, mid) if mid < METATILES_IN_PRIMARY else (s_metas, mid - METATILES_IN_PRIMARY)
        out = [(0, 0, 0)] * 256
        for layer in range(layers):
            for q in range(4):
                k = i * 8 + layer * 4 + q
                if k >= len(metas):
                    continue
                e = metas[k]
                t, hf, vf, pal = e & 0x3FF, e >> 10 & 1, e >> 11 & 1, pals[e >> 12]
                tile = (
                    p_tiles[t]
                    if t < TILES_IN_PRIMARY
                    else (s_tiles[t - TILES_IN_PRIMARY] if t - TILES_IN_PRIMARY < len(s_tiles) else None)
                )
                if tile is None:
                    continue
                for y in range(8):
                    for x in range(8):
                        c = tile[7 - y if vf else y][7 - x if hf else x]
                        if c == 0 and layer:
                            continue
                        out[(q // 2 * 8 + y) * 16 + q % 2 * 8 + x] = pal[c] if c < len(pal) else (0, 0, 0)
        return out
