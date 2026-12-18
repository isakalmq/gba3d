"""A tiny synthetic ROM image (two maps, one tileset) laid out like the real one, so the map
viewer and its tests run without a ROM. Only the structures the bridge and rom.py read exist."""

import struct

from rom import BASE, GameData


def build(data: GameData | None = None) -> bytes:
    d = data or GameData()
    rom = bytearray(0x500000)

    def w16(a, v):
        struct.pack_into("<H", rom, a - BASE, v & 0xFFFF)

    def w32(a, v):
        struct.pack_into("<I", rom, a - BASE, v)

    code = d.sym["RomHeaderGameCode"] - BASE
    rom[code : code + 4] = d.game_code.encode()
    headers, layouts, map_data = 0x08491000, 0x08492000, 0x08493000
    tileset, tiles, pal, metas, attrs, border = 0x08494000, 0x08494100, 0x08495000, 0x08495200, 0x08495260, 0x08497000
    w32(d.sym["gMapGroups"], headers + 0x100)  # gMapGroups[0] -> group 0's header pointers
    w32(headers + 0x100, headers)
    w32(headers + 0x104, headers + 0x40)

    # tileset (uncompressed): tiles 1-4 are solid colours 1-4, tile 5 a checkerboard
    w32(tileset + 4, tiles)
    w32(tileset + 8, pal)
    w32(tileset + 0xC, metas)
    w32(tileset + 0x10, attrs)
    for t in range(1, 6):
        for p in range(32):
            even = (p // 4 + p) % 2 == 0
            lo, hi = (2, 4) if t == 5 and even else (4, 2) if t == 5 else (t, t)
            rom[tiles - BASE + t * 32 + p] = lo | hi << 4

    def rgb(r, g, b):
        return r | g << 5 | b << 10

    for i, c in enumerate([rgb(4, 6, 8), rgb(10, 24, 8), rgb(6, 12, 28), rgb(20, 14, 8), rgb(14, 14, 16)]):
        w16(pal + 2 * i, c)
    # metatiles: 0 grass, 1 water, 2 wall, 3 path, 4 tall grass, 5 ledge
    tile_for = [1, 2, 4, 3, 5, 3]
    for m in range(6):
        for e in range(8):
            w16(metas + m * 16 + e * 2, tile_for[m] if e < 4 else (5 if m == 4 else 0))
    for meta, name in ((1, "MB_POND_WATER"), (4, "MB_TALL_GRASS"), (5, "MB_JUMP_SOUTH")):
        w16(attrs + 2 * meta, d.behavior_ids[name])

    def layout(at, w, h, data_addr):
        w32(at, w)
        w32(at + 4, h)
        w32(at + 8, border)
        w32(at + 0xC, data_addr)
        w32(at + 0x10, tileset)
        w32(at + 0x14, 0)

    def header(at, lay, section, map_type):
        w32(at, lay)
        rom[at - BASE + 0x14] = section
        rom[at - BASE + 0x17] = d.map_types[map_type]

    # map 0: 24x16 town: wall border, pond, path, tall grass, ledge, raised terrace
    w0, h0 = 24, 16
    layout(layouts, w0, h0, map_data)
    header(headers, layouts, 0, "CITY")
    for y in range(h0):
        for x in range(w0):
            meta, coll, elev = 0, 0, 3
            if x in (0, w0 - 1) or y in (0, h0 - 1):
                meta, coll = 2, 1
            elif 15 <= x <= 20 and 3 <= y <= 8:
                meta = 1
            elif y == 11 or (x == 6 and y >= 6):
                meta = 3
            elif 2 <= x <= 7 and 2 <= y <= 4:
                meta = 4
            elif y == 9 and 9 <= x <= 13:
                meta = 5
            if 9 <= x <= 13 and 2 <= y <= 7:
                elev = 4
                if x == 9 or y == 2:
                    meta, coll = 2, 1
            w16(map_data + 2 * (y * w0 + x), meta | coll << 10 | elev << 12)
    # map 1: 10x8 room
    data1 = map_data + 2 * w0 * h0
    w1, h1 = 10, 8
    layout(layouts + 0x20, w1, h1, data1)
    header(headers + 0x40, layouts + 0x20, 1, "INDOOR")
    for y in range(h1):
        for x in range(w1):
            wall = x in (0, w1 - 1) or y in (0, h1 - 1)
            w16(data1 + 2 * (y * w1 + x), (2 if wall else 3) | int(wall) << 10 | 3 << 12)
    return bytes(rom)
