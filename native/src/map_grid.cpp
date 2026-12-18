#include "map_grid.hpp"

#include <algorithm>
#include <functional>
#include <tuple>

#include "tiles.hpp"

namespace emerald {

namespace {
/// A block's metatile behaviour, from its tilesets' attributes (GridReader::attributes).
uint8_t behavior_of(const std::vector<uint16_t>& lut, uint16_t block) {
    return static_cast<uint8_t>(lut[std::min<size_t>(block & gen3::GridMetatileMask, lut.size() - 1)] & 0xFF);
}
}  // namespace

int MapGrid::collision(int bx, int by) const {
    if (!inside(bx, by)) return 1;
    int b = block(bx, by);
    return b == gen3::GridUndefined ? 1 : (b & gen3::GridCollisionMask) >> gen3::GridCollisionShift;
}

int MapGrid::elevation(int bx, int by) const {
    if (!inside(bx, by)) return 0;
    int b = block(bx, by);
    return b == gen3::GridUndefined ? 0 : b >> gen3::GridElevationShift;
}

int MapGrid::drawn_metatile(int bx, int by) const {
    int b = inside(bx, by) ? block(bx, by) : gen3::GridUndefined;
    // the border's 2x2 pattern is aligned to the game's buffer, whatever this grid's offset
    if (b == gen3::GridUndefined) {
        int gx = bx - offset + gen3::MapOffset, gy = by - offset + gen3::MapOffset;
        b = border[((gx + 1) & 1) + (((gy + 1) & 1) << 1)];
    }
    return b & gen3::GridMetatileMask;
}

int MapGrid::drawn_behavior(int bx, int by) const {
    if (inside(bx, by) && block(bx, by) != gen3::GridUndefined) return behavior_at(bx, by);
    int gx = bx - offset + gen3::MapOffset, gy = by - offset + gen3::MapOffset;
    return border_behaviors[((gx + 1) & 1) + (((gy + 1) & 1) << 1)];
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
        g.behaviors[i] = behavior_of(lut, g.blocks[i]);
    }
    uint32_t border_ptr = mem.u32(layout + 0x08);
    if (border_ptr >= 0x08000000 && border_ptr < 0x0A000000) {
        auto rb = mem.bytes(border_ptr, 8);
        for (int i = 0; i < 4; i++) {
            g.border[i] = static_cast<uint16_t>(rb[2 * i] | rb[2 * i + 1] << 8);
            g.border_behaviors[i] = behavior_of(lut, g.border[i]);
        }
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
    uint32_t groups = d_.symbols.gMapGroups, size = d_.sizes.gMapGroups;
    if (size && static_cast<uint32_t>(group) >= size / 4) return 0;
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
    g.width = mw + 2 * gen3::MapOffset + 1;   // MAP_OFFSET_W
    g.height = mh + 2 * gen3::MapOffset;      // MAP_OFFSET_H
    g.blocks.assign(static_cast<size_t>(g.width) * g.height, static_cast<uint16_t>(gen3::GridUndefined));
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
    fill(gen3::MapOffset, gen3::MapOffset, layout, 0, 0, mw, mh);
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
            if (dir >= ConnectionSouth && dir <= ConnectionEast)
                g.links.push_back({static_cast<Dir>(dir), offset, rom.u8(c + 8), rom.u8(c + 9), cw, ch});
            if (dir == ConnectionSouth || dir == ConnectionNorth) {
                int x = offset + gen3::MapOffset, x2 = 0, cols;
                if (x < 0) {
                    x2 = -x;
                    x += cw;
                    cols = x < g.width ? x : g.width;
                    x = 0;
                } else {
                    cols = x + cw < g.width ? cw : g.width - x;
                }
                if (dir == ConnectionSouth) fill(x, mh + gen3::MapOffset, ol, x2, 0, cols, gen3::MapOffset);
                else fill(x, 0, ol, x2, ch - gen3::MapOffset, cols, gen3::MapOffset);
                g.connections |= dir == ConnectionSouth ? 1 : 2;
            } else if (dir == ConnectionWest || dir == ConnectionEast) {
                int y = offset + gen3::MapOffset, y2 = 0, rows;
                if (y < 0) {
                    y2 = -y;
                    rows = y + ch < g.height ? y + ch : g.height;
                    y = 0;
                } else {
                    rows = y + ch < g.height ? ch : g.height - y;
                }
                if (dir == ConnectionWest) fill(0, y, ol, cw - gen3::MapOffset, y2, gen3::MapOffset, rows);
                else fill(mw + gen3::MapOffset, y, ol, 0, y2, gen3::MapOffset + 1, rows);
                g.connections |= dir == ConnectionWest ? 4 : 8;
            }
        }
    }
    const auto& lut = attributes(rom, layout);
    g.behaviors.resize(g.blocks.size());
    for (size_t i = 0; i < g.blocks.size(); i++)
        g.behaviors[i] = behavior_of(lut, g.blocks[i]);
    uint32_t border = rom.u32(layout + 0x08);
    if (rom_pointer(border)) {
        auto rb = rom.bytes(border, 8);
        for (int i = 0; i < 4; i++) {
            g.border[i] = static_cast<uint16_t>(rb[2 * i] | rb[2 * i + 1] << 8);
            g.border_behaviors[i] = behavior_of(lut, g.border[i]);
        }
    }
    g.primary_tileset = rom.u32(layout + 0x10);
    g.secondary_tileset = rom.u32(layout + 0x14);
    return g;
}

std::optional<MapGrid> GridReader::widen(Memory& rom, const MapGrid& live, int group, int num, int depth) {
    // a map as widen walks them: its size, blocks and connections
    struct Map {
        int width = 0, height = 0;
        uint32_t blocks = 0;
        std::vector<MapGrid::Link> links;
    };
    std::map<std::pair<int, int>, std::optional<Map>> maps;
    auto map = [&](int g, int n) -> const Map* {
        auto [it, added] = maps.try_emplace({g, n});
        if (added) {
            uint32_t header = map_header(rom, g, n);
            uint32_t layout = header ? rom.u32(header) : 0;
            if (!rom_pointer(layout) || !rom_pointer(rom.u32(layout + 0x0C))) return nullptr;
            Map m{static_cast<int>(rom.u32(layout)), static_cast<int>(rom.u32(layout + 4)), rom.u32(layout + 0x0C), {}};
            uint32_t conns = rom.u32(header + 0x0C);
            if (rom_pointer(conns)) {
                int count = static_cast<int>(rom.u32(conns));
                uint32_t list = rom.u32(conns + 4);
                for (int k = 0; k < count && rom_pointer(list); k++) {
                    uint32_t c = list + 12 * static_cast<uint32_t>(k);
                    int dir = rom.u8(c);
                    uint32_t other = map_header(rom, rom.u8(c + 8), rom.u8(c + 9));
                    if (!other || dir < ConnectionSouth || dir > ConnectionEast || !rom_pointer(rom.u32(other))) continue;
                    uint32_t ol = rom.u32(other);
                    m.links.push_back({static_cast<Dir>(dir), static_cast<int>(rom.u32(c + 4)), rom.u8(c + 8), rom.u8(c + 9),
                                       static_cast<int>(rom.u32(ol)), static_cast<int>(rom.u32(ol + 4))});
                }
            }
            it->second = std::move(m);
        }
        return it->second ? &*it->second : nullptr;
    };
    // the block at (x, y) of map m (its coordinates), across up to `hops` connections
    std::function<std::optional<uint16_t>(const Map&, int, int, int)> block = [&](const Map& m, int x, int y,
                                                                                  int hops) -> std::optional<uint16_t> {
        if (x >= 0 && y >= 0 && x < m.width && y < m.height)
            return rom.u16(m.blocks + 2 * static_cast<uint32_t>(y * m.width + x));
        if (hops == 0) return std::nullopt;
        Dir side = y >= m.height ? Dir::South : y < 0 ? Dir::North : x >= m.width ? Dir::East : Dir::West;
        for (const auto& l : m.links) {
            if (l.direction != side) continue;
            const Map* o = map(l.group, l.num);
            if (!o) continue;
            int ox = x, oy = y;
            switch (side) {
                case Dir::South: ox = x - l.offset, oy = y - m.height; break;
                case Dir::North: ox = x - l.offset, oy = y + o->height; break;
                case Dir::East: ox = x - m.width, oy = y - l.offset; break;
                default: ox = x + o->width, oy = y - l.offset; break;
            }
            // along the edge, only where the other map reaches (the next one may carry on)
            bool along = side == Dir::South || side == Dir::North ? ox >= 0 && ox < o->width : oy >= 0 && oy < o->height;
            if (!along) continue;
            if (auto b = block(*o, ox, oy, hops - 1)) return b;
        }
        return std::nullopt;
    };

    const Map* self = map(group, num);
    auto [mw, mh] = live.map_bounds();
    if (!self || depth < 0 || self->width != mw || self->height != mh) return std::nullopt;
    uint32_t layout = rom.u32(map_header(rom, group, num));
    // the connected maps' blocks mean what the live map's tilesets say, as in the buffer
    const auto& lut = attributes(rom, layout);
    MapGrid g = live;
    g.width = live.width + 2 * depth;
    g.height = live.height + 2 * depth;
    g.offset = live.offset + depth;
    g.links = self->links;
    g.blocks.assign(static_cast<size_t>(g.width) * g.height, static_cast<uint16_t>(gen3::GridUndefined));
    g.behaviors.assign(g.blocks.size(), 0);
    for (int by = 0; by < g.height; by++)
        for (int bx = 0; bx < g.width; bx++) {
            size_t i = static_cast<size_t>(by) * g.width + bx;
            int lx = bx - depth, ly = by - depth;
            if (live.inside(lx, ly)) {
                // inside the game's buffer, the buffer is the truth
                size_t from = static_cast<size_t>(ly) * live.width + lx;
                g.blocks[i] = live.blocks[from];
                g.behaviors[i] = live.behaviors[from];
            } else if (auto b = block(*self, bx - g.offset, by - g.offset, 2)) {
                // past it, the maps connected to this one, and to those
                g.blocks[i] = *b;
                g.behaviors[i] = behavior_of(lut, *b);
            }
        }
    return g;
}

}  // namespace emerald
