#include "map_grid.hpp"

#include <algorithm>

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
    std::vector<uint16_t> lut(G::MetatilesTotal);
    const std::pair<int, uint32_t> sets[] = {{0, primary}, {G::MetatilesInPrimary, secondary}};
    for (auto [base, ts] : sets) {
        if (ts == 0) continue;
        uint32_t attrs = mem.u32(ts + 0x10);
        if (attrs == 0) continue;
        auto raw = mem.bytes(attrs, G::MetatilesInPrimary * 2);
        for (int i = 0; i < G::MetatilesInPrimary; i++) lut[base + i] = static_cast<uint16_t>(raw[2 * i] | raw[2 * i + 1] << 8);
    }
    return attr_cache_[key] = std::move(lut);
}

std::optional<MapGrid> GridReader::read(Memory& mem) {
    uint32_t bml = d_.symbol("gBackupMapLayout");
    uint32_t w = mem.u32(bml), h = mem.u32(bml + 4), ptr = mem.u32(bml + 8);
    if (w == 0 || w > 0x200 || h == 0 || h > 0x200 || ptr < 0x02000000 || ptr >= 0x02040000) return std::nullopt;
    auto raw = mem.bytes(ptr, w * h * 2);
    MapGrid g;
    g.data = &d_;
    g.width = static_cast<int>(w);
    g.height = static_cast<int>(h);
    g.blocks.resize(w * h);
    g.behaviors.resize(w * h);
    uint32_t layout = mem.u32(d_.symbol("gMapHeader"));
    const auto& lut = attributes(mem, layout);
    for (size_t i = 0; i < g.blocks.size(); i++) {
        g.blocks[i] = static_cast<uint16_t>(raw[2 * i] | raw[2 * i + 1] << 8);
        g.behaviors[i] = static_cast<uint8_t>(lut[std::min(g.blocks[i] & G::GridMetatileMask, G::MetatilesTotal - 1)] & 0xFF);
    }
    uint32_t border_ptr = mem.u32(layout + 0x08);
    if (border_ptr >= 0x08000000 && border_ptr < 0x0A000000) {
        auto rb = mem.bytes(border_ptr, 8);
        for (int i = 0; i < 4; i++) g.border[i] = static_cast<uint16_t>(rb[2 * i] | rb[2 * i + 1] << 8);
    }
    g.connections = mem.u8(d_.symbol("sMapConnectionFlags"));
    g.primary_tileset = mem.u32(layout + 0x10);
    return g;
}

}  // namespace emerald
