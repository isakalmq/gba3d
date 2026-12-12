// Live map grid from the game's map buffer (gBackupMapLayout): per tile the metatile,
// collision bits, elevation and metatile behavior. Views build their world from it; it is
// re-read every frame, so runtime changes (doors, cut trees, setmetatile) show up at once.
#pragma once

#include <array>
#include <cstdint>
#include <map>
#include <optional>
#include <utility>
#include <vector>

#include "data.hpp"
#include "memory.hpp"

namespace emerald {

struct MapGrid {
    std::vector<uint16_t> blocks;     // height x width, buffer coords
    std::vector<uint8_t> behaviors;
    int width = 0, height = 0;
    int connections = 0;              // bit0 south, bit1 north, bit2 west, bit3 east
    /// ROM address of the map's primary tileset (metatile ids below 512 come from it).
    uint32_t primary_tileset = 0;
    /// ROM address of its secondary tileset (metatile ids from 512).
    uint32_t secondary_tileset = 0;
    /// The layout's 2x2 border block, drawn by the game wherever the buffer has no map
    /// (GetBorderBlockAt); for most towns that's forest.
    std::array<uint16_t, 4> border{G::GridUndefined, G::GridUndefined, G::GridUndefined, G::GridUndefined};
    const Data* data = nullptr;

    // -- cell queries (buffer coords) --
    bool inside(int bx, int by) const { return bx >= 0 && bx < width && by >= 0 && by < height; }
    uint16_t block(int bx, int by) const { return blocks[static_cast<size_t>(by) * width + bx]; }
    int collision(int bx, int by) const;
    int elevation(int bx, int by) const;
    int behavior_at(int bx, int by) const { return inside(bx, by) ? behaviors[static_cast<size_t>(by) * width + bx] : 0; }
    int metatile(int bx, int by) const { return inside(bx, by) ? block(bx, by) & G::GridMetatileMask : G::GridUndefined; }
    /// The metatile the game draws at (bx, by): the map buffer, or the border block outside
    /// it (GetMapGridBlockAt / GetBorderBlockAt in fieldmap.c).
    int drawn_metatile(int bx, int by) const;
    bool defined(int bx, int by) const { return inside(bx, by) && block(bx, by) != G::GridUndefined; }

    /// (width, height) of the map proper, in map coordinates.
    std::pair<int, int> map_bounds() const { return {width - 2 * G::MapOffset - 1, height - 2 * G::MapOffset}; }

    // map-coordinate conveniences
    int drawn_metatile_at(int x, int y) const { return drawn_metatile(x + G::MapOffset, y + G::MapOffset); }
};

/// Reads MapGrid from memory, caching the metatile attribute table per tileset pair.
class GridReader {
public:
    explicit GridReader(const Data& d) : d_(d) {}
    /// The grid, or nothing while the map buffer doesn't hold a map.
    std::optional<MapGrid> read(Memory& mem);
    /// The grid the game builds when it loads map (group, num), from the ROM's map data
    /// alone, without loading it: the map's layout in the middle of the buffer and the edges
    /// of its connected maps around it, as fieldmap.c's InitMapLayoutData lays them out.
    /// What map scripts change once the map is loaded (setmetatile) isn't there. Nothing if
    /// the ROM has no such map. For drawing maps offline (the map viewer's 3D renders);
    /// the views read the live grid.
    std::optional<MapGrid> load(Memory& rom, int group, int num);

private:
    const std::vector<uint16_t>& attributes(Memory& mem, uint32_t layout);
    uint32_t map_header(Memory& rom, int group, int num) const;
    const Data& d_;
    std::map<std::pair<uint32_t, uint32_t>, std::vector<uint16_t>> attr_cache_;
};

}  // namespace emerald
