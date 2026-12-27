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
    /// A map connected to this one (MapConnection), as GridReader::load and widen read it.
    struct Link {
        Dir direction = Dir::None;   // where the other map lies
        int offset = 0;              // where it starts along the shared edge, in this map's tiles
        int group = 0, num = 0;      // the other map
        int width = 0, height = 0;   // its size
        uint32_t layout = 0;         // its MapLayout's ROM address
    };

    std::vector<uint16_t> blocks;     // height x width, buffer coords
    std::vector<uint8_t> behaviors;
    int width = 0, height = 0;
    /// Buffer coords = map coords + offset: gen3::MapOffset in the game's buffer, more in a grid
    /// widened for drawing (GridReader::widen).
    int offset = gen3::MapOffset;
    int connections = 0;              // bit0 south, bit1 north, bit2 west, bit3 east
    /// ROM address of the map's primary tileset (metatile ids below 512 come from it).
    uint32_t primary_tileset = 0;
    /// ROM address of its secondary tileset (metatile ids from 512).
    uint32_t secondary_tileset = 0;
    /// The layout's 2x2 border block, drawn by the game wherever the buffer has no map
    /// (GetBorderBlockAt); for most towns that's forest.
    std::array<uint16_t, 4> border{gen3::GridUndefined, gen3::GridUndefined, gen3::GridUndefined, gen3::GridUndefined};
    /// The behaviours of the border block's four metatiles (as in `behaviors`).
    std::array<uint8_t, 4> border_behaviors{};
    const Data* data = nullptr;
    /// The connected maps; only GridReader::load and widen fill it in.
    std::vector<Link> links;

    // -- cell queries (buffer coords) --
    bool inside(int bx, int by) const { return bx >= 0 && bx < width && by >= 0 && by < height; }
    uint16_t block(int bx, int by) const { return blocks[static_cast<size_t>(by) * width + bx]; }
    int collision(int bx, int by) const;
    int elevation(int bx, int by) const;
    int behavior_at(int bx, int by) const {
        return inside(bx, by) ? behaviors[static_cast<size_t>(by) * width + bx] : 0;
    }
    int metatile(int bx, int by) const {
        return inside(bx, by) ? block(bx, by) & gen3::GridMetatileMask : gen3::GridUndefined;
    }
    /// The metatile the game draws at (bx, by): the map buffer, or the border block outside
    /// it (GetMapGridBlockAt / GetBorderBlockAt in fieldmap.c).
    int drawn_metatile(int bx, int by) const;
    /// The behaviour of the metatile the game draws at (bx, by): the buffer's, or the border
    /// block's outside it (MapGridGetMetatileBehaviorAt).
    int drawn_behavior(int bx, int by) const;
    /// Whether the game draws anything past the map (the border block).
    bool has_border() const { return border[0] != gen3::GridUndefined; }
    bool defined(int bx, int by) const { return inside(bx, by) && block(bx, by) != gen3::GridUndefined; }

    /// (width, height) of the map proper, in map coordinates.
    std::pair<int, int> map_bounds() const { return {width - 2 * offset - 1, height - 2 * offset}; }

    // map-coordinate conveniences
    int drawn_metatile_at(int x, int y) const { return drawn_metatile(x + offset, y + offset); }
};

/// Reads MapGrid from memory, caching the metatile attribute table per tileset pair.
class GridReader {
public:
    explicit GridReader(const Data& d) : d_(d) {}
    /// The grid, or nothing while the map buffer doesn't hold a map.
    std::optional<MapGrid> read(Memory& mem);
    /// Whether the map buffer differs from what read() last decoded (its bytes, size, layout or
    /// connections): one compare of raw bytes, so a caller can skip decoding an unchanged
    /// grid, which is almost every frame.
    bool changed(Memory& mem);
    /// Forget what read() last decoded, so changed() says yes (its grid wasn't kept).
    void forget() { last_.reset(); }
    /// The grid the game builds when it loads map (group, num), from the ROM's map data
    /// alone, without loading it: the map's layout in the middle of the buffer and the edges
    /// of its connected maps around it, as fieldmap.c's InitMapLayoutData lays them out.
    /// What map scripts change once the map is loaded (setmetatile) isn't there. Nothing if
    /// the ROM has no such map. For drawing maps offline (the map viewer's 3D renders);
    /// the views read the live grid.
    std::optional<MapGrid> load(Memory& rom, int group, int num);
    /// The live grid of map (group, num) with `depth` more tiles on every side, where the
    /// maps connected to it carry on past the game's buffer (which holds gen3::MapOffset tiles
    /// of them), read from the ROM's map data, and the maps connected to those past them;
    /// where no map reaches, as in the buffer, the border. For
    /// the 3D view, whose camera sees further than the GBA's screen: walking across a
    /// connection then shows the same world from the next map. Nothing if the ROM has no
    /// map (group, num), or it isn't the size of the grid's map.
    std::optional<MapGrid> widen(Memory& rom, const MapGrid& live, int group, int num, int depth);

    /// What a map's header says besides its layout, for tools that list and show maps.
    struct HeaderInfo {
        int layout_id = 0;   // MapHeader.mapLayoutId
        int section = 0;     // regionMapSectionId: an index into Data::map_sections
        int map_type = 0;    // mapType (MAP_TYPE_TOWN...)
        uint32_t layout = 0; // its MapLayout's ROM address
    };
    /// Map (group, num)'s header, or nothing if the ROM has no such map.
    std::optional<HeaderInfo> header(Memory& rom, int group, int num) const;
    /// The metatile attributes of a layout's two tilesets, by metatile id (the behaviour in the
    /// low byte); cached per pair of tilesets.
    const std::vector<uint16_t>& attributes(Memory& mem, uint32_t layout);

private:
    /// A map as the ROM's map data has it: its layout, size, blocks and connected maps.
    struct RomMap {
        uint32_t layout = 0, blocks = 0;
        int width = 0, height = 0;
        std::vector<MapGrid::Link> links;
    };
    std::optional<RomMap> rom_map(Memory& rom, int group, int num) const;
    uint32_t map_header(Memory& rom, int group, int num) const;
    /// What the map buffer held when read() last decoded it.
    struct RawBuffer {
        uint32_t width = 0, height = 0, map = 0, layout = 0;
        int connections = 0;
        std::vector<uint8_t> bytes;
        bool operator==(const RawBuffer&) const = default;
    };
    /// The buffer as it is now; nothing while it doesn't hold a map.
    std::optional<RawBuffer> raw_buffer(Memory& mem) const;

    const Data& d_;
    std::map<std::pair<uint32_t, uint32_t>, std::vector<uint16_t>> attr_cache_;
    std::optional<RawBuffer> last_;
};

}  // namespace emerald
