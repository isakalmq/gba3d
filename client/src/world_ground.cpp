#include "world_ground.hpp"

#include <cmath>
#include <vector>

#include "stair_climb.hpp"

using namespace emerald;

namespace gba3d {

float WorldGround::at(const MapGrid& grid, int x, int y) const {
    static const GroundHeights elevations;
    return (plan_ ? plan_->ground : elevations).at(grid, x, y);
}

bool WorldGround::wet(const MapGrid& grid, int x, int y) const {
    return !plan_ || !plan_->ground_textures || water(grid, x, y);
}

bool WorldGround::water(const MapGrid& grid, int x, int y) const {
    if (!plan_ || !plan_->ground_textures) return false;
    if (plan_->puddles.contains({x, y})) return true;
    return grid.data->surfable.contains(grid.behavior_at(x + grid.offset, y + grid.offset));
}

float WorldGround::under(const MapGrid& grid, TileVec pos, bool afloat, std::optional<int> level, bool at_rest) const {
    int x0 = static_cast<int>(std::floor(pos.x)), y0 = static_cast<int>(std::floor(pos.y));
    float fx = pos.x - x0, fy = pos.y - y0;
    // the deck they're on over a tile, if any
    auto deck = [&](int x, int y) -> const WorldPlan::Deck* {
        if (!plan_ || !level) return nullptr;
        auto it = plan_->decks.find({x, y});
        return it == plan_->decks.end() || it->second.under == level ? nullptr : &it->second;
    };
    auto g = [&](int x, int y) {
        float stand = 0;
        // other water is level under who swims in it; a waterfall slopes
        if (plan_ && (!afloat || plan_->falls.contains({x, y})))
            if (auto it = plan_->stand_heights.find({x, y}); it != plan_->stand_heights.end())
                stand = at_rest || !float_top ? it->second : float_top(x, y).value_or(it->second);
        if (const auto* on = deck(x, y)) return on->height + stand;
        return at(grid, x, y) + (plan_ && plan_->decks.contains({x, y}) ? 0.f : stand);
    };
    // on a bridge's ramp and its ends: the slope under their feet, which bends between the tiles' middles
    auto ramp = [&](int x, int y) {
        const auto* on = deck(x, y);
        return on && (on->rise_x != 0 || on->rise_y != 0);
    };
    if (ramp(x0, y0) || (fx > 0 && ramp(x0 + 1, y0)) || (fy > 0 && ramp(x0, y0 + 1))) {
        const int x = x0 + (fx >= 0.5f), y = y0 + (fy >= 0.5f);
        const auto* on = deck(x, y);
        return g(x, y) + (on ? on->rise_x * (pos.x - x) + on->rise_y * (pos.y - y) : 0.f);
    }
    float top = g(x0, y0) + (fx > 0 ? (g(x0 + 1, y0) - g(x0, y0)) * fx : 0);
    if (fy <= 0) return top;
    float bottom = g(x0, y0 + 1) + (fx > 0 ? (g(x0 + 1, y0 + 1) - g(x0, y0 + 1)) * fx : 0);
    static const std::vector<float> none;
    auto risers = [&](int y) -> const std::vector<float>& {
        if (!plan_ || afloat) return none;
        auto it = plan_->risers.find({static_cast<int>(std::floor(pos.x + 0.5f)), y});
        return it == plan_->risers.end() ? none : it->second;
    };
    return bottom + (top - bottom) * climbed(1 - fy, risers(y0 + 1), risers(y0));
}

}  // namespace gba3d
