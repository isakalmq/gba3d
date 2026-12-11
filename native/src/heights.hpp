// How high every tile of a map stands, as solved ahead of time by tools/heights (see
// docs/height-solver.md) and compiled in from native/data/heights_<game>.json. Heights are
// in half-steps: a cliff (a south face row) is a step, two half-steps; a ledge is mostly half
// a step. Maps that touch share one scale, so heights agree across their seams. Only maps
// the generator covered (the outdoor ones) have heights.
#pragma once

#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

#include "data.hpp"

namespace emerald {

struct MapHeights {
    struct Connection {
        Dir direction = Dir::None;   // where the other map lies: South for the game's "down"
        int offset = 0;              // where it starts along the shared edge, in this map's tiles
        std::string map;
    };
    int width = 0, height = 0;
    std::vector<uint8_t> heights;    // row-major, half-steps (in the file one digit each: 0-9, a-z, A-Z)
    std::vector<Connection> connections;

    bool inside(int x, int y) const { return x >= 0 && y >= 0 && x < width && y < height; }
    int at(int x, int y) const { return heights[static_cast<size_t>(y) * width + x]; }
};

class Heights {
public:
    /// Parse heights_<game>.json's text. Throws std::runtime_error (or nlohmann's errors)
    /// if it isn't valid.
    static Heights parse(std::string_view json);

    std::string game_code;
    std::map<std::string, MapHeights> maps;   // by map name, as Data::maps names them

    const MapHeights* map(const std::string& name) const;

    /// The height of tile (x, y), in map coordinates of `map`. Past the map's edge it reads
    /// the map connected on that side, as far as that map reaches (the game copies its edge
    /// into the map buffer, G::MapOffset tiles deep). Nothing for a map without heights, or
    /// a tile no map covers (the corners past two edges, or beyond a side without a
    /// connection).
    std::optional<int> at(const std::string& map, int x, int y) const;
};

}  // namespace emerald
