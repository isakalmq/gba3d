// How high the ground stands where people walk on the map built last.
#pragma once

#include <functional>
#include <optional>
#include <vector>

#include "map_grid.hpp"
#include "presentation.hpp"
#include "world_plan.hpp"

namespace gba3d {

class WorldGround {
public:
    /// The plan the world was built from (kept by the caller), or null: the ground is then the
    /// game's elevations.
    void set_plan(const WorldPlan* plan) { plan_ = plan; }
    /// How high what floats over tile (x, y) is just now (Presentation::float_top), when it is not at rest.
    std::function<std::optional<float>(int x, int y)> float_top;

    /// How high the ground of tile (x, y) (map coordinates) stands: its solved height where
    /// the map has them, else from the game's elevation.
    float at(const emerald::MapGrid& grid, int x, int y) const;
    /// The ground under a point between tiles (tile coordinates, as tracks give them),
    /// blended between the tiles around it, so people walk smoothly up and down. On an
    /// object people stand higher on (ObjectType::stand_height: stairs, a bridge's deck), that
    /// much higher, unless they are `afloat` (surfing beneath a bridge). Where a bridge people
    /// also pass under covers the ground (WorldPlan::decks), `level` says which they are on
    /// (Presentation::Track::level); none: the ground below.
    /// What gives under them is as high as it is just now (float_top), or, `at_rest`,
    /// as with nobody on it.
    float under(const emerald::MapGrid& grid, TileVec pos, bool afloat = false, std::optional<int> level = std::nullopt,
                bool at_rest = false) const;
    /// Whether tile (x, y) is drawn as water: surfable, or a puddle. The game also calls soggy ground a
    /// puddle (Route 120's marsh), which is drawn as grass. True of any tile where the map's ground isn't known.
    bool wet(const emerald::MapGrid& grid, int x, int y) const;
    /// The same, but false where the map's ground isn't known.
    bool water(const emerald::MapGrid& grid, int x, int y) const;
    /// Whether what stands on tile (x, y) is stood on above its ground: a deck, a floating log.
    bool raised(int x, int y) const { return plan_ && plan_->stand_heights.contains({x, y}); }
    /// The grid of the ground below the bridges people also pass under.
    const emerald::MapGrid& below(const emerald::MapGrid& grid) const {
        return plan_ && plan_->under_decks ? *plan_->under_decks : grid;
    }

private:
    /// The deck someone on `level` is on over a tile, if any.
    const WorldPlan::Deck* deck(int x, int y, std::optional<int> level) const;
    /// How much higher than the ground people stand on a tile.
    float stand(int x, int y, bool afloat, bool at_rest) const;
    /// Where the steps of a tile's stairs rise.
    const std::vector<float>& risers(int x, int y) const;

    const WorldPlan* plan_ = nullptr;
};

}  // namespace gba3d
