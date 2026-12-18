"""Static Emerald map access: reads maps straight out of a ROM image (no emulator),
renders their graphics, and classifies tiles for walking. Data comes from
native/data/bpee.json (generated from the decomp), structs follow pokeemerald
(struct MapHeader, MapLayout, Tileset)."""

from __future__ import annotations

import json
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path

BASE = 0x08000000
DATA_JSON = Path(__file__).resolve().parents[2] / "native/data/bpee.json"

METATILE_MASK, COLLISION_MASK, ELEVATION_SHIFT = 0x03FF, 0x0C00, 12
# the game's tile table (native/data/tiles_<game>.json, docs/game-data.md): where a map's
# metatile ids switch from the primary tileset to the secondary
METATILES_IN_PRIMARY = json.loads((DATA_JSON.parent / "tiles_bpee.json").read_text(encoding="utf-8"))["metatiles"][
    "primary"
]
NUM_PALS_IN_PRIMARY = 6
METATILE_PX = 16

WALK_CLASSES = ["Blocked", "Walkable", "Surfable", "Ledge", "Partial"]
BLOCKED, WALKABLE, SURFABLE, LEDGE, PARTIAL = range(5)


class GameData:
    def __init__(self, path: Path = DATA_JSON):
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        self.game_code: str = d["game_code"]
        self.sym = {k: v["addr"] for k, v in d["symbols"].items()}
        self.behavior_ids: dict[str, int] = d["metatile_behaviors"]
        self.behavior_names: dict[int, str] = {}
        for name, v in d["metatile_behaviors"].items():
            self.behavior_names.setdefault(v, name)
        self.surfable = set(d["surfable_behaviors"])
        self.maps = {tuple(int(p) for p in k.split(".")): v for k, v in d["maps"].items()}
        self.map_sections: list[str] = d["map_sections"]
        # MapHeader.mapType values the game counts as outdoors (IsMapTypeOutdoors)
        self.outdoor_map_types = set(d.get("outdoor_map_types", []))
        self.map_types: dict[str, int] = d.get("map_types", {})
        # struct Tileset addresses by symbol (gTileset_General); older bpee.json lacks them
        self._tileset_names = {addr: name for name, addr in d.get("tilesets", {}).items()}
        # what the game's behaviors mean (tiles_<game>.json beside it): MB_JUMP_SOUTH -> ledge_s
        tiles = Path(path).parent / f"tiles_{Path(path).stem}.json"
        self.tile_classes: dict[str, str] = (
            json.loads(tiles.read_text(encoding="utf-8"))["behaviors"] if tiles.exists() else {}
        )

    def tileset_name(self, addr: int) -> str:
        """A tileset's symbol (gTileset_Fallarbor), or its address as 0x0833ABCD if unknown."""
        return self._tileset_names.get(addr, f"0x{addr:08X}")


class Rom:
    def __init__(self, data: bytes):
        self.data = data

    def contains(self, addr: int, n: int = 1) -> bool:
        return addr >= BASE and addr - BASE + n <= len(self.data)

    def u8(self, a: int) -> int:
        return self.data[a - BASE] if self.contains(a) else 0

    def u16(self, a: int) -> int:
        return struct.unpack_from("<H", self.data, a - BASE)[0] if self.contains(a, 2) else 0

    def u32(self, a: int) -> int:
        return struct.unpack_from("<I", self.data, a - BASE)[0] if self.contains(a, 4) else 0

    def u16s(self, a: int, count: int) -> list[int]:
        count = max(0, min(count, (len(self.data) - (a - BASE)) // 2)) if a >= BASE else 0
        return list(struct.unpack_from(f"<{count}H", self.data, a - BASE)) if count else []


@dataclass
class StaticMap:
    group: int
    num: int
    name: str
    section: str
    map_type: int
    layout_id: int
    width: int
    height: int
    blocks: list[int]  # metatile | collision << 10 | elevation << 12, row-major
    behaviors: list[int]
    primary: int
    secondary: int
    border: list[int] = field(default_factory=list)

    def metatile(self, x: int, y: int) -> int:
        return self.blocks[y * self.width + x] & METATILE_MASK

    def collision(self, x: int, y: int) -> int:
        return (self.blocks[y * self.width + x] & COLLISION_MASK) >> 10

    def elevation(self, x: int, y: int) -> int:
        return self.blocks[y * self.width + x] >> ELEVATION_SHIFT

    def behavior(self, x: int, y: int) -> int:
        return self.behaviors[y * self.width + x]


class RomMaps:
    def __init__(self, rom: bytes, data: GameData | None = None):
        self.data = data or GameData()
        self.rom = Rom(rom)
        code = bytes(self.rom.u8(self.data.sym["RomHeaderGameCode"] + i) for i in range(4)).decode("latin-1")
        if code != self.data.game_code:
            raise ValueError(f'not a {self.data.game_code} ROM (game code "{code}")')
        self._attrs: dict[tuple[int, int], list[int]] = {}
        self._tilesets: dict[int, "_Tileset | None"] = {}

    def _header(self, group: int, num: int) -> int:
        table = self.rom.u32(self.data.sym["gMapGroups"] + 4 * group)
        if not self.rom.contains(table, 4):
            return 0
        h = self.rom.u32(table + 4 * num)
        return h if self.rom.contains(h, 0x1C) else 0

    def list(self) -> list[tuple[int, int, str]]:
        """Every map the ROM has a header for, in group order."""
        return [(g, n, name) for (g, n), name in sorted(self.data.maps.items()) if self._header(g, n)]

    def _attributes(self, primary: int, secondary: int) -> list[int]:
        key = (primary, secondary)
        if key not in self._attrs:
            lut = [0] * 1024
            for base, ts in ((0, primary), (METATILES_IN_PRIMARY, secondary)):
                attrs = self.rom.u32(ts + 0x10) if ts else 0
                if attrs:
                    for i, v in enumerate(self.rom.u16s(attrs, METATILES_IN_PRIMARY)):
                        lut[base + i] = v
            self._attrs[key] = lut
        return self._attrs[key]

    def read(self, group: int, num: int) -> StaticMap | None:
        r = self.rom
        h = self._header(group, num)
        if not h:
            return None
        layout = r.u32(h)
        if not r.contains(layout, 0x18):
            return None
        w, ht, data = r.u32(layout), r.u32(layout + 4), r.u32(layout + 0xC)
        if not (0 < w <= 0x200 and 0 < ht <= 0x200) or not r.contains(data, w * ht * 2):
            return None
        primary, secondary = r.u32(layout + 0x10), r.u32(layout + 0x14)
        lut = self._attributes(primary, secondary)
        blocks = r.u16s(data, w * ht)
        behaviors = [lut[b & METATILE_MASK] & 0xFF for b in blocks]
        bp = r.u32(layout + 8)
        border = r.u16s(bp, 4) if r.contains(bp, 8) else []
        sec = r.u8(h + 0x14)
        sections = self.data.map_sections
        return StaticMap(
            group,
            num,
            self.data.maps.get((group, num), f"MAP_{group}_{num}"),
            sections[sec] if sec < len(sections) else f"MAPSEC_{sec}",
            r.u8(h + 0x17),
            r.u16(h + 0x12),
            w,
            ht,
            blocks,
            behaviors,
            primary,
            secondary,
            border,
        )

    def classify(self, m: StaticMap, x: int, y: int) -> int:
        """What a tile means for walking: blocked, walkable, surfable, one-way ledge, or
        blocked from some sides only. Ledge tiles carry the collision bit in the map data
        (Route 114), so the behavior is checked first."""
        b = m.behavior(x, y)
        name = self.data.behavior_names.get(b, "")
        if name.startswith("MB_JUMP_"):
            return LEDGE
        if m.collision(x, y):
            return BLOCKED
        if name.startswith("MB_IMPASSABLE_"):
            return PARTIAL
        return SURFABLE if b in self.data.surfable else WALKABLE

    def metatile_ids(self, m: StaticMap) -> list[int]:
        """Every metatile id the map's two tilesets define (plus any the map uses beyond
        that), primary then secondary. A tileset's metatile count isn't stored; the
        metatile table is followed by its attribute table, so the gap between them gives it."""
        r = self.rom
        ids: list[int] = []
        for base, ts in ((0, m.primary), (METATILES_IN_PRIMARY, m.secondary)):
            if not r.contains(ts, 0x18):
                continue
            metas, attrs = r.u32(ts + 0xC), r.u32(ts + 0x10)
            n = (attrs - metas) // 16 if metas < attrs else METATILES_IN_PRIMARY
            ids += range(base, base + min(METATILES_IN_PRIMARY, max(0, n)))
        return sorted(set(ids) | {b & METATILE_MASK for b in m.blocks})

    def attribute(self, m: StaticMap, mid: int) -> int:
        return self._attributes(m.primary, m.secondary)[mid]

    def render_sheet(self, m: StaticMap, ids: list[int], cols: int = 16) -> tuple[int, int, bytes]:
        """The given metatiles in a grid, row-major, `cols` per row."""
        pri, sec = self._tileset(m.primary), self._tileset(m.secondary)
        rows = (len(ids) + cols - 1) // cols
        blank = bytes((20, 20, 24, 255)) * (METATILE_PX * METATILE_PX)
        out = bytearray()
        stride = METATILE_PX * 4
        for row in range(rows):
            tiles = [
                self._metatile(pri, sec, i) if i is not None else blank
                for i in (ids[row * cols + c] if row * cols + c < len(ids) else None for c in range(cols))
            ]
            for y in range(METATILE_PX):
                out += b"".join(t[y * stride : (y + 1) * stride] for t in tiles)
        return cols * METATILE_PX, rows * METATILE_PX, bytes(out)

    # -- graphics -----------------------------------------------------------------
    def _lz77(self, addr: int) -> bytes:
        r = self.rom
        if not r.contains(addr, 4) or r.u8(addr) != 0x10:
            return b""
        size = r.u8(addr + 1) | r.u8(addr + 2) << 8 | r.u8(addr + 3) << 16
        out = bytearray()
        p = addr + 4
        while len(out) < size:
            flags = r.u8(p)
            p += 1
            for _ in range(8):
                if len(out) >= size:
                    break
                if not flags & 0x80:
                    out.append(r.u8(p))
                    p += 1
                else:
                    b0, b1 = r.u8(p), r.u8(p + 1)
                    p += 2
                    length, disp = (b0 >> 4) + 3, ((b0 & 0xF) << 8 | b1) + 1
                    for _ in range(length):
                        if len(out) >= size:
                            break
                        out.append(out[-disp] if len(out) >= disp else 0)
                flags <<= 1
        return bytes(out)

    def _tileset(self, addr: int) -> "_Tileset | None":
        if addr in self._tilesets:
            return self._tilesets[addr]
        r = self.rom
        ts = None
        if r.contains(addr, 0x18):
            tiles, pals, metas = r.u32(addr + 4), r.u32(addr + 8), r.u32(addr + 0xC)
            if r.u8(addr):
                raw = self._lz77(tiles)
            else:
                lo = tiles - BASE
                raw = r.data[lo : lo + 512 * 32] if r.contains(tiles) else b""
            palette = []
            for c in r.u16s(pals, 256):
                palette.append(((c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31))
            palette += [(0, 0, 0)] * (256 - len(palette))
            ts = _Tileset(raw, palette, r.u16s(metas, 512 * 8))
        self._tilesets[addr] = ts
        return ts

    def _metatile(self, pri, sec, mid: int) -> bytes:
        px = bytearray(METATILE_PX * METATILE_PX * 4)
        bg = pri.palette[0] if pri else (0, 0, 0)
        px[:] = bytes((*bg, 255)) * (METATILE_PX * METATILE_PX)
        s = pri if mid < METATILES_IN_PRIMARY else sec
        local = mid if mid < METATILES_IN_PRIMARY else mid - METATILES_IN_PRIMARY
        if s is None or (local + 1) * 8 > len(s.metatiles):
            return bytes(px)
        for layer in range(2):
            for q in range(4):
                e = s.metatiles[local * 8 + layer * 4 + q]
                tile, pal = e & 0x3FF, e >> 12
                hf, vf = bool(e & 0x400), bool(e & 0x800)
                ts = pri if tile < 512 else sec
                ti = tile if tile < 512 else tile - 512
                pset = pri if pal < NUM_PALS_IN_PRIMARY else sec
                if ts is None or pset is None or (ti + 1) * 32 > len(ts.tiles):
                    continue
                base = ti * 32
                for y in range(8):
                    sy = 7 - y if vf else y
                    for x in range(8):
                        sx = 7 - x if hf else x
                        byte = ts.tiles[base + sy * 4 + sx // 2]
                        c = byte >> 4 if sx & 1 else byte & 0xF
                        if c:
                            o = ((q // 2 * 8 + y) * METATILE_PX + q % 2 * 8 + x) * 4
                            px[o : o + 3] = bytes(pset.palette[pal * 16 + c])
        return bytes(px)

    def render(self, m: StaticMap) -> tuple[int, int, bytes]:
        """The map's graphics as RGBA8, 16 pixels per tile."""
        pri, sec = self._tileset(m.primary), self._tileset(m.secondary)
        cache: dict[int, bytes] = {}
        rows = bytearray()
        stride = METATILE_PX * 4
        for my in range(m.height):
            tiles = []
            for mx in range(m.width):
                mid = m.metatile(mx, my)
                if mid not in cache:
                    cache[mid] = self._metatile(pri, sec, mid)
                tiles.append(cache[mid])
            for y in range(METATILE_PX):
                rows += b"".join(t[y * stride : (y + 1) * stride] for t in tiles)
        return m.width * METATILE_PX, m.height * METATILE_PX, bytes(rows)


@dataclass
class _Tileset:
    tiles: bytes
    palette: list
    metatiles: list


def png(width: int, height: int, rgba: bytes) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    raw = b"".join(b"\0" + rgba[y * width * 4 : (y + 1) * width * 4] for y in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )
