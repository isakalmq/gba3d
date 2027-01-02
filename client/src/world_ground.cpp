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

const WorldPlan::Deck* WorldGround::deck(int x, int y, std::optional<int> level) const {
    if (!plan_ || !level) return nullptr;
    const auto it = plan_->decks.find({x, y});
    return it == plan_->decks.end() || it->second.under == level ? nullptr : &it->second;
}

float WorldGround::stand(int x, int y, bool afloat, bool at_rest) const {
    // other water is level under who swims in it; a waterfall slopes
    if (!plan_ || (afloat && !plan_->falls.contains({x, y}))) return 0;
    const auto it = plan_->stand_heights.find({x, y});
    if (it == plan_->stand_heights.end()) return 0;
    return at_rest || !float_top ? it->second : float_top(x, y).value_or(it->second);
}

const std::vector<float>& WorldGround::risers(int x, int y) const {
    static const std::vector<float> none;
    if (!plan_) return none;
    const auto it = plan_->risers.find({x, y});
    return it == plan_->risers.end() ? none : it->second;
}

static float terrain_offset(const WorldPlan* plan, TileVec pos, bool afloat) {
    return plan && !afloat ? plan->relief.at(pos.x + .5f, pos.y + .5f) : 0;
}

float WorldGround::under(const MapGrid& grid, TileVec pos, bool afloat, std::optional<int> level, bool at_rest) const {
    const int x0 = static_cast<int>(std::floor(pos.x)), y0 = static_cast<int>(std::floor(pos.y));
    const float fx = pos.x - x0, fy = pos.y - y0;
    auto g = [&](int x, int y) {
        if (const auto* on = deck(x, y, level)) return on->height + stand(x, y, afloat, at_rest);
        const bool below_deck = plan_ && plan_->decks.contains({x, y});
        return at(grid, x, y) + (below_deck ? 0.f : stand(x, y, afloat, at_rest));
    };
    // on a bridge's ramp and its ends: the slope under their feet, which bends between the tiles' middles
    auto ramp = [&](int x, int y) {
        const auto* on = deck(x, y, level);
        return on && (on->rise_x != 0 || on->rise_y != 0);
    };
    if (ramp(x0, y0) || (fx > 0 && ramp(x0 + 1, y0)) || (fy > 0 && ramp(x0, y0 + 1))) {
        const int x = x0 + (fx >= 0.5f), y = y0 + (fy >= 0.5f);
        const auto* on = deck(x, y, level);
        return g(x, y) + (on ? on->rise_x * (pos.x - x) + on->rise_y * (pos.y - y) : 0.f);
    }
    auto row = [&](int y) { return g(x0, y) + (fx > 0 ? (g(x0 + 1, y) - g(x0, y)) * fx : 0); };
    const float relief = terrain_offset(plan_, pos, afloat);
    const float top = row(y0) + relief;
    if (fy <= 0) return top;
    const float bottom = row(y0 + 1) + relief;
    if (afloat) return bottom + (top - bottom) * climbed(1 - fy, {}, {});
    const int x = static_cast<int>(std::floor(pos.x + 0.5f));
    return bottom + (top - bottom) * climbed(1 - fy, risers(x, y0 + 1), risers(x, y0));
}

}  // namespace gba3d
