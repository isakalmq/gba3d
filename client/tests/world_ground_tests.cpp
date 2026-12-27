// Where people stand in the 3D view (world_ground.hpp), on a hand-made plan.
#include "doctest/doctest.h"
#include "game.hpp"
#include "world_ground.hpp"

using namespace emerald;
using gba3d::WorldGround;
using gba3d::WorldPlan;

namespace {

/// A flat map of 6 x 6 tiles, all at the game's lowest elevation.
MapGrid flat() {
    MapGrid g;
    g.data = &Game::find("BPEE")->data;
    g.width = 6 + 2 * gen3::MapOffset + 1;
    g.height = 6 + 2 * gen3::MapOffset;
    g.blocks.assign(static_cast<size_t>(g.width) * g.height, 1);
    g.behaviors.assign(g.blocks.size(), 0);
    return g;
}

}  // namespace

TEST_CASE("people walk up onto an object little by little, and swim below it") {
    const MapGrid grid = flat();
    WorldPlan plan;
    plan.stand_heights[{2, 2}] = 0.5f;
    WorldGround ground;
    const float low = ground.under(grid, {2, 2});
    ground.set_plan(&plan);
    CHECK(ground.under(grid, {2, 2}) == doctest::Approx(low + 0.5f));
    CHECK(ground.under(grid, {1.5f, 2}) == doctest::Approx(low + 0.25f));
    CHECK(ground.under(grid, {2, 2.75f}) == doctest::Approx(low + 0.125f));
    CHECK(ground.under(grid, {2, 2}, true) == doctest::Approx(low));
}

TEST_CASE("rings spread on ponds and puddles, not on the soggy ground the game calls a puddle") {
    MapGrid grid = flat();
    auto set = [&](int x, int y, const char* behavior) {
        grid.behaviors[static_cast<size_t>(y + grid.offset) * grid.width + x + grid.offset] =
            static_cast<uint8_t>(grid.data->behavior(behavior));
    };
    set(1, 1, "MB_POND_WATER");
    set(2, 2, "MB_PUDDLE");
    set(4, 2, "MB_PUDDLE");
    WorldPlan plan;
    plan.puddles.insert({2, 2});
    WorldGround ground;
    ground.set_plan(&plan);
    CHECK(ground.wet(grid, 4, 2));   // the plan doesn't know the ground: it may well be water
    plan.ground_textures = true;
    CHECK(ground.wet(grid, 1, 1));
    CHECK(ground.wet(grid, 2, 2));
    CHECK_FALSE(ground.wet(grid, 4, 2));
}

TEST_CASE("who surfs a waterfall is as high as its slope, down to the level water") {
    const MapGrid grid = flat();
    WorldPlan plan;
    plan.stand_heights[{2, 2}] = 0.5f;
    plan.falls.insert({2, 2});
    WorldGround ground;
    ground.set_plan(&plan);
    const float low = ground.at(grid, 2, 2);
    CHECK(ground.under(grid, {2, 2}, true) == doctest::Approx(low + 0.5f));
    CHECK(ground.under(grid, {2, 2.5f}, true) == doctest::Approx(low + 0.25f));
    CHECK(ground.under(grid, {2, 3}, true) == doctest::Approx(low));
}

TEST_CASE("what floats gives under people, but not at rest") {
    const MapGrid grid = flat();
    WorldPlan plan;
    plan.stand_heights[{2, 2}] = 0.5f;
    plan.stand_heights[{4, 2}] = 0.5f;
    WorldGround ground;
    ground.set_plan(&plan);
    const float low = ground.at(grid, 2, 2);
    ground.float_top = [](int x, int) { return x == 2 ? std::optional(0.3f) : std::nullopt; };
    CHECK(ground.under(grid, {2, 2}) == doctest::Approx(low + 0.3f));
    CHECK(ground.under(grid, {2, 2}, false, std::nullopt, true) == doctest::Approx(low + 0.5f));
    CHECK(ground.under(grid, {4, 2}) == doctest::Approx(low + 0.5f));
}

TEST_CASE("a bridge carries those on its level, and the others pass under it") {
    const MapGrid grid = flat();
    WorldPlan plan;
    WorldPlan::Deck deck;
    deck.height = 2;
    deck.under = 3;
    plan.decks[{2, 2}] = deck;
    WorldGround ground;
    ground.set_plan(&plan);
    const float low = ground.at(grid, 2, 2);
    CHECK(ground.under(grid, {2, 2}, false, 4) == doctest::Approx(2));
    CHECK(ground.under(grid, {2, 2}, false, 3) == doctest::Approx(low));
    CHECK(ground.under(grid, {2, 2}) == doctest::Approx(low));
}
