#include "map_grid.hpp"

#include <algorithm>
#include <tuple>

#include "tiles.hpp"

namespace emerald {

int MapGrid::collision(int bx, int by) const {
    if (!inside(bx, by)) return 1;
    int b = block(bx, by);
    return b == G::GridUndefined ? 1 : (b & G::GridCollisionMask) >> 10;
}

int MapGrid::elevation(int bx, int by) const {
    if (!inside(bx, by)) return 0;
    int b = block(bx, by);
    return b == G::GridUndefined ? 0 : b >> G::GridElevationShift;
}

int MapGrid::drawn_metatile(int bx, int by) const {
    int b = inside(bx, by) ? block(bx, by) : G::GridUndefined;
    if (b == G::GridUndefined) b = border[((bx + 1) & 1) + (((by + 1) & 1) << 1)];
    return b & G::GridMetatileMask;
}

const std::vector<uint16_t>& GridReader::attributes(Memory& mem, uint32_t layout) {
    uint32_t primary = mem.u32(layout + 0x10), secondary = mem.u32(layout + 0x14);
    auto key = std::make_pair(primary, secondary);
    if (auto it = attr_cache_.find(key); it != attr_cache_.end()) return it->second;
    const Tiles& tiles = Tiles::of(d_);
    const int split = tiles.metatiles_in_primary, total = tiles.metatiles_total;
    std::vector<uint16_t> lut(static_cast<size_t>(total));
    const std::tuple<int, int, uint32_t> sets[] = {{0, split, primary}, {split, total - split, secondary}};
    for (auto [base, count, ts] : sets) {
        if (ts == 0) continue;
        uint32_t attrs = mem.u32(ts + 0x10);
        if (attrs == 0) continue;
        auto raw = mem.bytes(attrs, static_cast<uint32_t>(count) * 2);
        for (int i = 0; i < count; i++) lut[base + i] = static_cast<uint16_t>(raw[2 * i] | raw[2 * i + 1] << 8);
    }
    return attr_cache_[key] = std::move(lut);
}

std::optional<MapGrid> GridReader::read(Memory& mem) {
    uint32_t bml = d_.symbols.gBackupMapLayout;
    uint32_t w = mem.u32(bml), h = mem.u32(bml + 4), ptr = mem.u32(bml + 8);
    if (w == 0 || w > 0x200 || h == 0 || h > 0x200 || ptr < 0x02000000 || ptr >= 0x02040000) return std::nullopt;
    auto raw = mem.bytes(ptr, w * h * 2);
    MapGrid g;
    g.data = &d_;
    g.width = static_cast<int>(w);
    g.height = static_cast<int>(h);
    g.blocks.resize(w * h);
    g.behaviors.resize(w * h);
    uint32_t layout = mem.u32(d_.symbols.gMapHeader);
    const auto& lut = attributes(mem, layout);
    for (size_t i = 0; i < g.blocks.size(); i++) {
        g.blocks[i] = static_cast<uint16_t>(raw[2 * i] | raw[2 * i + 1] << 8);
        g.behaviors[i] = static_cast<uint8_t>(lut[std::min<size_t>(g.blocks[i] & G::GridMetatileMask, lut.size() - 1)] & 0xFF);
    }
    uint32_t border_ptr = mem.u32(layout + 0x08);
    if (border_ptr >= 0x08000000 && border_ptr < 0x0A000000) {
        auto rb = mem.bytes(border_ptr, 8);
        for (int i = 0; i < 4; i++) g.border[i] = static_cast<uint16_t>(rb[2 * i] | rb[2 * i + 1] << 8);
    }
    g.connections = mem.u8(d_.symbols.sMapConnectionFlags);
    g.primary_tileset = mem.u32(layout + 0x10);
    g.secondary_tileset = mem.u32(layout + 0x14);
    return g;
}

// -- the map buffer from ROM data (fieldmap.c: InitMapLayoutData and the Fill*Connection) --
// Emerald's structs: MapHeader {layout 0x00, events 0x04, scripts 0x08, connections 0x0C},
// MapLayout {width 0x00, height 0x04, border 0x08, map 0x0C, primary 0x10, secondary 0x14},
// MapConnections {count 0x00, list 0x04} of MapConnection {direction 0x00, offset 0x04,
// group 0x08, num 0x09}, 12 bytes each.

namespace {

constexpr int ConnectionSouth = 1, ConnectionNorth = 2, ConnectionWest = 3, ConnectionEast = 4;
bool rom_pointer(uint32_t p) { return p >= 0x08000000 && p < 0x0A000000; }

}  // namespace

uint32_t GridReader::map_header(Memory& rom, int group, int num) const {
    if (group < 0 || num < 0) return 0;
    auto it = d_.sym_sizes.find("gMapGroups");
    uint32_t groups = d_.symbol("gMapGroups");
    if (it != d_.sym_sizes.end() && it->second && static_cast<uint32_t>(group) >= it->second / 4) return 0;
    uint32_t list = rom.u32(groups + 4 * static_cast<uint32_t>(group));
    if (!rom_pointer(list) || !d_.maps.contains({group, num})) return 0;
    uint32_t header = rom.u32(list + 4 * static_cast<uint32_t>(num));
    return rom_pointer(header) ? header : 0;
}

std::optional<MapGrid> GridReader::load(Memory& rom, int group, int num) {
    uint32_t header = map_header(rom, group, num);
    if (!header) return std::nullopt;
    uint32_t layout = rom.u32(header);
    if (!rom_pointer(layout)) return std::nullopt;
    int mw = static_cast<int>(rom.u32(layout)), mh = static_cast<int>(rom.u32(layout + 4));
    MapGrid g;
    g.data = &d_;
    g.width = mw + 2 * G::MapOffset + 1;   // MAP_OFFSET_W
    g.height = mh + 2 * G::MapOffset;      // MAP_OFFSET_H
    g.blocks.assign(static_cast<size_t>(g.width) * g.height, static_cast<uint16_t>(G::GridUndefined));
    // copy `rows` rows of `cols` blocks from a layout's (x2, y2) to the buffer's (x, y)
    auto fill = [&](int x, int y, uint32_t from, int x2, int y2, int cols, int rows) {
        int fw = static_cast<int>(rom.u32(from));
        uint32_t map = rom.u32(from + 0x0C);
        for (int j = 0; j < rows; j++) {
            if (y + j < 0 || y + j >= g.height || cols <= 0) continue;
            auto raw = rom.bytes(map + 2 * static_cast<uint32_t>((y2 + j) * fw + x2), static_cast<size_t>(cols) * 2);
            for (int i = 0; i < cols; i++)
                g.blocks[static_cast<size_t>(y + j) * g.width + x + i] = static_cast<uint16_t>(raw[2 * i] | raw[2 * i + 1] << 8);
        }
    };
    fill(G::MapOffset, G::MapOffset, layout, 0, 0, mw, mh);
    uint32_t conns = rom.u32(header + 0x0C);
    if (rom_pointer(conns)) {
        int count = static_cast<int>(rom.u32(conns));
        uint32_t list = rom.u32(conns + 4);
        for (int k = 0; k < count && rom_pointer(list); k++) {
            uint32_t c = list + 12 * static_cast<uint32_t>(k);
            int dir = rom.u8(c), offset = static_cast<int>(rom.u32(c + 4));
            uint32_t other = map_header(rom, rom.u8(c + 8), rom.u8(c + 9));
            if (!other) continue;
            uint32_t ol = rom.u32(other);
            int cw = static_cast<int>(rom.u32(ol)), ch = static_cast<int>(rom.u32(ol + 4));
            if (dir == ConnectionSouth || dir == ConnectionNorth) {
                int x = offset + G::MapOffset, x2 = 0, cols;
                if (x < 0) {
                    x2 = -x;
                    x += cw;
                    cols = x < g.width ? x : g.width;
                    x = 0;
                } else {
                    cols = x + cw < g.width ? cw : g.width - x;
                }
                if (dir == ConnectionSouth) fill(x, mh + G::MapOffset, ol, x2, 0, cols, G::MapOffset);
                else fill(x, 0, ol, x2, ch - G::MapOffset, cols, G::MapOffset);
                g.connections |= dir == ConnectionSouth ? 1 : 2;
            } else if (dir == ConnectionWest || dir == ConnectionEast) {
                int y = offset + G::MapOffset, y2 = 0, rows;
                if (y < 0) {
                    y2 = -y;
                    rows = y + ch < g.height ? y + ch : g.height;
                    y = 0;
                } else {
                    rows = y + ch < g.height ? ch : g.height - y;
                }
                if (dir == ConnectionWest) fill(0, y, ol, cw - G::MapOffset, y2, G::MapOffset, rows);
                else fill(mw + G::MapOffset, y, ol, 0, y2, G::MapOffset + 1, rows);
                g.connections |= dir == ConnectionWest ? 4 : 8;
            }
        }
    }
    const auto& lut = attributes(rom, layout);
    g.behaviors.resize(g.blocks.size());
    for (size_t i = 0; i < g.blocks.size(); i++)
        g.behaviors[i] = static_cast<uint8_t>(lut[std::min<size_t>(g.blocks[i] & G::GridMetatileMask, lut.size() - 1)] & 0xFF);
    uint32_t border = rom.u32(layout + 0x08);
    if (rom_pointer(border)) {
        auto rb = rom.bytes(border, 8);
        for (int i = 0; i < 4; i++) g.border[i] = static_cast<uint16_t>(rb[2 * i] | rb[2 * i + 1] << 8);
    }
    g.primary_tileset = rom.u32(layout + 0x10);
    g.secondary_tileset = rom.u32(layout + 0x14);
    return g;
}

}  // namespace emerald
