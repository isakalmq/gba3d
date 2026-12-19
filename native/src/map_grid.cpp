#include "map_grid.hpp"

#include <algorithm>
#include <functional>
#include <tuple>

#include "game.hpp"

namespace emerald {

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
    const Constants& c = d_.consts;
    uint32_t primary = mem.u32(layout + c.MAP_LAYOUT_PRIMARY_TILESET),
             secondary = mem.u32(layout + c.MAP_LAYOUT_SECONDARY_TILESET);
    auto key = std::make_pair(primary, secondary);
    if (auto it = attr_cache_.find(key); it != attr_cache_.end()) return it->second;
    const Tiles& tiles = Game::of(d_).tiles;
    const int split = tiles.metatiles_in_primary, total = tiles.metatiles_total;
    std::vector<uint16_t> lut(static_cast<size_t>(total));
    const std::tuple<int, int, uint32_t> sets[] = {{0, split, primary}, {split, total - split, secondary}};
    for (auto [base, count, ts] : sets) {
        if (ts == 0) continue;
        uint32_t attrs = mem.u32(ts + c.TILESET_METATILE_ATTRIBUTES);
        if (attrs == 0) continue;
        auto raw = mem.bytes(attrs, static_cast<uint32_t>(count) * 2);
        for (int i = 0; i < count; i++) lut[base + i] = static_cast<uint16_t>(raw[2 * i] | raw[2 * i + 1] << 8);
    }
    return attr_cache_[key] = std::move(lut);
}

namespace {

constexpr int ConnectionSouth = 1, ConnectionNorth = 2, ConnectionWest = 3, ConnectionEast = 4;
bool rom_pointer(uint32_t p) { return p >= 0x08000000 && p < 0x0A000000; }

/// A block's metatile behavior, from the layout's metatile attribute table.
uint8_t behavior_of(const std::vector<uint16_t>& lut, uint16_t block) {
    return static_cast<uint8_t>(lut[std::min<size_t>(block & gen3::GridMetatileMask, lut.size() - 1)] & 0xFF);
}

void fill_behaviors(MapGrid& g, const std::vector<uint16_t>& lut) {
    g.behaviors.resize(g.blocks.size());
    for (size_t i = 0; i < g.blocks.size(); i++) g.behaviors[i] = behavior_of(lut, g.blocks[i]);
}

/// The layout's 2x2 border block (with its behaviours) and its tilesets, into g.
void read_layout_extras(Memory& mem, const Constants& c, uint32_t layout, const std::vector<uint16_t>& lut,
                        MapGrid& g) {
    uint32_t border = mem.u32(layout + c.MAP_LAYOUT_BORDER);
    if (rom_pointer(border)) {
        auto rb = mem.bytes(border, 8);
        for (int i = 0; i < 4; i++) {
            g.border[i] = static_cast<uint16_t>(rb[2 * i] | rb[2 * i + 1] << 8);
            g.border_behaviors[i] = behavior_of(lut, g.border[i]);
        }
    }
    g.primary_tileset = mem.u32(layout + c.MAP_LAYOUT_PRIMARY_TILESET);
    g.secondary_tileset = mem.u32(layout + c.MAP_LAYOUT_SECONDARY_TILESET);
}

}  // namespace

std::optional<GridReader::RawBuffer> GridReader::raw_buffer(Memory& mem) const {
    const Constants& c = d_.consts;
    uint32_t bml = d_.symbols.gBackupMapLayout;
    RawBuffer r;
    r.width = mem.u32(bml + c.BACKUP_MAP_LAYOUT_WIDTH), r.height = mem.u32(bml + c.BACKUP_MAP_LAYOUT_HEIGHT);
    r.map = mem.u32(bml + c.BACKUP_MAP_LAYOUT_MAP);
    if (r.width == 0 || r.width > 0x200 || r.height == 0 || r.height > 0x200 || r.map < 0x02000000 ||
        r.map >= 0x02040000)
        return std::nullopt;
    r.bytes = mem.bytes(r.map, r.width * r.height * 2);
    r.layout = mem.u32(d_.symbols.gMapHeader + c.MAPHEADER_MAP_LAYOUT);
    r.connections = mem.u8(d_.symbols.sMapConnectionFlags);
    return r;
}

bool GridReader::changed(Memory& mem) { return raw_buffer(mem) != last_; }

std::optional<MapGrid> GridReader::read(Memory& mem) {
    last_ = raw_buffer(mem);
    if (!last_) return std::nullopt;
    const RawBuffer& raw = *last_;
    MapGrid g;
    g.data = &d_;
    g.width = static_cast<int>(raw.width);
    g.height = static_cast<int>(raw.height);
    g.blocks.resize(static_cast<size_t>(raw.width) * raw.height);
    for (size_t i = 0; i < g.blocks.size(); i++)
        g.blocks[i] = static_cast<uint16_t>(raw.bytes[2 * i] | raw.bytes[2 * i + 1] << 8);
    const auto& lut = attributes(mem, raw.layout);
    fill_behaviors(g, lut);
    read_layout_extras(mem, d_.consts, raw.layout, lut, g);
    g.connections = raw.connections;
    return g;
}

// -- the map buffer from ROM data (fieldmap.c: InitMapLayoutData and the Fill*Connection) --
// The structs' field offsets are the data's (MAPHEADER_*, MAP_LAYOUT_*, MAP_CONNECTION*).

uint32_t GridReader::map_header(Memory& rom, int group, int num) const {
    if (group < 0 || num < 0) return 0;
    uint32_t groups = d_.symbols.gMapGroups, size = d_.sizes.gMapGroups;
    if (size && static_cast<uint32_t>(group) >= size / 4) return 0;
    uint32_t list = rom.u32(groups + 4 * static_cast<uint32_t>(group));
    if (!rom_pointer(list) || !d_.maps.contains({group, num})) return 0;
    uint32_t header = rom.u32(list + 4 * static_cast<uint32_t>(num));
    return rom_pointer(header) ? header : 0;
}

std::optional<GridReader::HeaderInfo> GridReader::header(Memory& rom, int group, int num) const {
    const Constants& c = d_.consts;
    uint32_t h = map_header(rom, group, num);
    if (!h) return std::nullopt;
    return HeaderInfo{rom.u16(h + c.MAPHEADER_MAP_LAYOUT_ID), rom.u8(h + c.MAPHEADER_REGION_MAP_SECTION),
                      rom.u8(h + c.MAPHEADER_MAP_TYPE), rom.u32(h + c.MAPHEADER_MAP_LAYOUT)};
}

std::optional<GridReader::RomMap> GridReader::rom_map(Memory& rom, int group, int num) const {
    const Constants& c = d_.consts;
    uint32_t header = map_header(rom, group, num);
    if (!header) return std::nullopt;
    RomMap m;
    m.layout = rom.u32(header + c.MAPHEADER_MAP_LAYOUT);
    if (!rom_pointer(m.layout)) return std::nullopt;
    m.width = static_cast<int>(rom.u32(m.layout + c.MAP_LAYOUT_WIDTH));
    m.height = static_cast<int>(rom.u32(m.layout + c.MAP_LAYOUT_HEIGHT));
    m.blocks = rom.u32(m.layout + c.MAP_LAYOUT_MAP);
    if (!rom_pointer(m.blocks)) return std::nullopt;
    uint32_t conns = rom.u32(header + c.MAPHEADER_CONNECTIONS);
    if (!rom_pointer(conns)) return m;
    int count = static_cast<int>(rom.u32(conns + c.MAP_CONNECTIONS_COUNT));
    uint32_t list = rom.u32(conns + c.MAP_CONNECTIONS_LIST);
    for (int k = 0; k < count && rom_pointer(list); k++) {
        uint32_t e = list + static_cast<uint32_t>(c.MAP_CONNECTION_SIZE * k);
        int dir = rom.u8(e + c.MAP_CONNECTION_DIRECTION);
        int og = rom.u8(e + c.MAP_CONNECTION_GROUP), on = rom.u8(e + c.MAP_CONNECTION_NUM);
        uint32_t other = map_header(rom, og, on);
        if (!other || dir < ConnectionSouth || dir > ConnectionEast) continue;
        uint32_t ol = rom.u32(other + c.MAPHEADER_MAP_LAYOUT);
        if (!rom_pointer(ol)) continue;
        m.links.push_back({static_cast<Dir>(dir), static_cast<int>(rom.u32(e + c.MAP_CONNECTION_OFFSET)), og, on,
                           static_cast<int>(rom.u32(ol + c.MAP_LAYOUT_WIDTH)),
                           static_cast<int>(rom.u32(ol + c.MAP_LAYOUT_HEIGHT)), ol});
    }
    return m;
}

std::optional<MapGrid> GridReader::load(Memory& rom, int group, int num) {
    const Constants& c = d_.consts;
    auto self = rom_map(rom, group, num);
    if (!self) return std::nullopt;
    const int mw = self->width, mh = self->height;
    MapGrid g;
    g.data = &d_;
    g.width = mw + 2 * gen3::MapOffset + 1;   // MAP_OFFSET_W
    g.height = mh + 2 * gen3::MapOffset;      // MAP_OFFSET_H
    g.blocks.assign(static_cast<size_t>(g.width) * g.height, static_cast<uint16_t>(gen3::GridUndefined));
    // copy `rows` rows of `cols` blocks from a layout's (x2, y2) to the buffer's (x, y)
    auto fill = [&](int x, int y, uint32_t from, int x2, int y2, int cols, int rows) {
        int fw = static_cast<int>(rom.u32(from + c.MAP_LAYOUT_WIDTH));
        uint32_t map = rom.u32(from + c.MAP_LAYOUT_MAP);
        for (int j = 0; j < rows; j++) {
            if (y + j < 0 || y + j >= g.height || cols <= 0) continue;
            auto raw = rom.bytes(map + 2 * static_cast<uint32_t>((y2 + j) * fw + x2), static_cast<size_t>(cols) * 2);
            for (int i = 0; i < cols; i++)
                g.blocks[static_cast<size_t>(y + j) * g.width + x + i] =
                    static_cast<uint16_t>(raw[2 * i] | raw[2 * i + 1] << 8);
        }
    };
    fill(gen3::MapOffset, gen3::MapOffset, self->layout, 0, 0, mw, mh);
    for (const auto& l : self->links) {
        const int cw = l.width, ch = l.height;
        if (l.direction == Dir::South || l.direction == Dir::North) {
            int x = l.offset + gen3::MapOffset, x2 = 0, cols;
            if (x < 0) {
                x2 = -x;
                x += cw;
                cols = x < g.width ? x : g.width;
                x = 0;
            } else {
                cols = x + cw < g.width ? cw : g.width - x;
            }
            if (l.direction == Dir::South) fill(x, mh + gen3::MapOffset, l.layout, x2, 0, cols, gen3::MapOffset);
            else fill(x, 0, l.layout, x2, ch - gen3::MapOffset, cols, gen3::MapOffset);
            g.connections |= l.direction == Dir::South ? 1 : 2;
        } else {
            int y = l.offset + gen3::MapOffset, y2 = 0, rows;
            if (y < 0) {
                y2 = -y;
                rows = y + ch < g.height ? y + ch : g.height;
                y = 0;
            } else {
                rows = y + ch < g.height ? ch : g.height - y;
            }
            if (l.direction == Dir::West) fill(0, y, l.layout, cw - gen3::MapOffset, y2, gen3::MapOffset, rows);
            else fill(mw + gen3::MapOffset, y, l.layout, 0, y2, gen3::MapOffset + 1, rows);
            g.connections |= l.direction == Dir::West ? 4 : 8;
        }
        g.links.push_back(l);
    }
    const auto& lut = attributes(rom, self->layout);
    fill_behaviors(g, lut);
    read_layout_extras(rom, c, self->layout, lut, g);
    return g;
}

std::optional<MapGrid> GridReader::widen(Memory& rom, const MapGrid& live, int group, int num, int depth) {
    std::map<std::pair<int, int>, std::optional<RomMap>> maps;
    auto map = [&](int g, int n) -> const RomMap* {
        auto [it, added] = maps.try_emplace({g, n});
        if (added) it->second = rom_map(rom, g, n);
        return it->second ? &*it->second : nullptr;
    };
    // the block at (x, y) of map m (its coordinates), across up to `hops` connections
    std::function<std::optional<uint16_t>(const RomMap&, int, int, int)> block =
        [&](const RomMap& m, int x, int y, int hops) -> std::optional<uint16_t> {
        if (x >= 0 && y >= 0 && x < m.width && y < m.height)
            return rom.u16(m.blocks + 2 * static_cast<uint32_t>(y * m.width + x));
        if (hops == 0) return std::nullopt;
        Dir side = gen3::side_past(x, y, m.width, m.height);
        for (const auto& l : m.links) {
            if (l.direction != side) continue;
            const RomMap* o = map(l.group, l.num);
            if (!o) continue;
            auto at = gen3::across(x, y, m.width, m.height, side, l.offset, o->width, o->height);
            if (!at) continue;
            if (auto b = block(*o, at->first, at->second, hops - 1)) return b;
        }
        return std::nullopt;
    };

    const RomMap* self = map(group, num);
    auto [mw, mh] = live.map_bounds();
    if (!self || depth < 0 || self->width != mw || self->height != mh) return std::nullopt;
    // the connected maps' blocks mean what the live map's tilesets say, as in the buffer
    const auto& lut = attributes(rom, self->layout);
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
