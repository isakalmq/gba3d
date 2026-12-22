// What the views dress that the game marks by metatile behavior, in any tileset: tall grass
// and ledges (ledges.hpp), by the behaviors' classes in the game's tiles_<game>.json. Objects drawn by their metatiles (trees, signs, buildings, ...)
// are objects.hpp's, from data.
#pragma once

#include <optional>
#include <vector>

#include "map_grid.hpp"

namespace emerald {

enum class FeatureKind : int { TallGrass, LongGrass, AshGrass, Ledge };

/// Which piece of a ledge a tile is, seen from its low side (see ledges.hpp).
enum class LedgeShape : int { Straight, EndLeft, EndRight, Single, OuterCorner, InnerCorner };

/// A feature at map coordinates. A ledge tile has its piece and turn.
struct MapFeature {
    FeatureKind kind{};
    int x = 0, y = 0;
    Dir facing = Dir::None;
    LedgeShape ledge = LedgeShape::Straight;
    bool operator==(const MapFeature&) const = default;
};

namespace features {
/// The kind of tall grass (tall_grass, long_grass and ash_grass in the game's tiles_<game>.json),
/// or nothing.
std::optional<FeatureKind> grass_kind(const Data& d, int behavior);
/// Plain grass the views dress with tufts (tiles_<game>.json "grass_tufts"), at map
/// coordinates.
bool is_plain_grass(const MapGrid& g, int x, int y);

/// Tall grass and ledges in the map buffer (the map plus the 7-tile margin of connected maps) and,
/// outside it, in the border block the game draws there, out to `margin` tiles beyond the
/// buffer. Map coordinates.
std::vector<MapFeature> find(const MapGrid& g, int margin = 0);
} // namespace features

} // namespace emerald
