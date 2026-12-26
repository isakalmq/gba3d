// The debug mode's tile facts for the client: emerald::describe_tile for the live grid, kept
// until the grid changes (the tile inspector and the tile layers ask for many tiles a frame),
// and how a tile layer colours them. The facts are the bridge's; this only caches and paints.
#pragma once

#include <map>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include <godot_cpp/variant/color.hpp>

#include "debug_options.hpp"
#include "objects.hpp"
#include "tile_info.hpp"

namespace emerald {
class Game;
}

namespace gba3d {

class TileFacts {
public:
    /// Tile (x, y) (map coordinates) of `grid`, the live grid of map `map` at grid version
    /// `version`.
    const emerald::TileInfo& at(const emerald::MapGrid& grid, const emerald::Game& game, const std::string& map,
                                int version, int x, int y);

private:
    int version_ = -1;
    std::string map_;
    std::vector<emerald::ObjectInstance> objects_;
    std::map<std::pair<int, int>, emerald::TileInfo> cache_;
};

/// A layer's name in the debug panel.
const char* layer_name(TileLayer layer);
/// What a layer says of a tile, as its legend names it ("door", "height 3"); empty where it
/// says nothing (the tile is drawn uncoloured). `quarter` (0-3: NW, NE, SW, SE) for the
/// ground layer, whose classes are per quarter.
std::string layer_value(TileLayer layer, const emerald::TileInfo& t, int quarter = 0);
/// The colour a layer gives a value it says (layer_value), for a tile `t`.
godot::Color layer_colour(TileLayer layer, const std::string& value, const emerald::TileInfo& t,
                          const emerald::Game& game, int quarter = 0);
/// Whether the layer colours quarters rather than whole tiles.
inline bool layer_by_quarter(TileLayer layer) { return layer == TileLayer::Ground; }

}  // namespace gba3d
