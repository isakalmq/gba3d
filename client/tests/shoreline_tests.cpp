#include "doctest/doctest.h"
#include "shoreline.hpp"

using gba3d::Shoreline;

namespace {

emerald::MapGrid ocean(int width, int height) {
    emerald::MapGrid grid;
    grid.width = width;
    grid.height = height;
    grid.blocks.assign(width * height, 0);
    grid.behaviors.assign(width * height, 1);
    return grid;
}

int distance_byte(const Shoreline& shore, float x, float y, int channel = 0) {
    return shore.pixels.at(2 * (int(y * Shoreline::Samples) * shore.width + int(x * Shoreline::Samples)) + channel);
}

}  // namespace

TEST_CASE("water continues across surfable behaviour changes and undefined buffer edges") {
    auto grid = ocean(4, 3);
    grid.blocks[0] = emerald::gen3::GridUndefined;
    grid.behaviors[0] = 0;
    grid.behaviors[1] = 2;
    Shoreline shore(grid, {1, 2});
    for (auto pixel : shore.pixels) CHECK(pixel == 255);
}

TEST_CASE("a narrow channel has two banks and stays shallow between them") {
    auto grid = ocean(3, 1);
    grid.behaviors = {0, 1, 0};
    Shoreline shore(grid, {1});
    CHECK(distance_byte(shore, 1, 0.5f) == 0);
    CHECK(distance_byte(shore, 2, 0.5f) == 0);
    CHECK(distance_byte(shore, 1.5f, 0.5f) == 43);
    CHECK(distance_byte(shore, 1.25f, 0.5f) == distance_byte(shore, 1.75f, 0.5f));
}

TEST_CASE("depth rounds a projecting corner and saturates offshore") {
    auto grid = ocean(6, 5);
    grid.behaviors[0] = 0;
    Shoreline shore(grid, {1});
    CHECK(distance_byte(shore, 1, 1) == 0);
    CHECK(distance_byte(shore, 2, 1) == 85);
    CHECK(distance_byte(shore, 2, 2) == 120);
    CHECK(distance_byte(shore, 4, 1) == 255);
    CHECK(distance_byte(shore, 6, 5) == 255);
}

TEST_CASE("water objects do not create banks and rock foam follows the mesh in buffer coordinates") {
    auto grid = ocean(3, 3);
    grid.behaviors[4] = 0;
    std::vector<Shoreline::Surface> surfaces(9);
    surfaces[4] = Shoreline::Surface::Water;
    Shoreline sea(grid, {1}, surfaces);
    CHECK(distance_byte(sea, 1, 1) == 255);
    surfaces[4] = Shoreline::Surface::Outcrop;
    grid.offset = 1;
    Shoreline shore(grid, {1}, surfaces, {{0, 0.5f, 0.5f, 0}, {0.5f, 0, 1, 0}});
    CHECK(distance_byte(shore, 1, 1) == 30);
    CHECK(distance_byte(shore, 1.25f, 1.25f) == 0);
    CHECK(distance_byte(shore, 1.5f, 1) == 0);
    CHECK(distance_byte(shore, 1.875f, 1) == 0);
    CHECK(distance_byte(shore, 1.875f, 1, 1) > 0);
}

TEST_CASE("steep banks reach deep blue sooner without shifting foam or changing beaches") {
    auto grid = ocean(5, 1);
    grid.behaviors[0] = 0;
    Shoreline sand(grid, {1});
    std::vector<Shoreline::Surface> surfaces(5);
    surfaces[0] = Shoreline::Surface::Cliff;
    Shoreline cliff(grid, {1}, surfaces);
    for (float x : {1.f, 1.25f, 1.5f, 2.f}) {
        CHECK(distance_byte(sand, x, 0.5f) == distance_byte(cliff, x, 0.5f));
        CHECK(distance_byte(sand, x, 0.5f, 1) == distance_byte(sand, x, 0.5f));
        CHECK(distance_byte(cliff, x, 0.5f, 1) > distance_byte(sand, x, 0.5f, 1));
    }
}

TEST_CASE("a cut through adjoining outcrops has two banks even with no water tile between them") {
    auto grid = ocean(4, 2);
    grid.offset = 0;
    std::vector<Shoreline::Surface> surfaces(8, Shoreline::Surface::Outcrop);
    Shoreline shore(grid, {1}, surfaces, {{1.75f, 0, 1.75f, 2}, {2.25f, 0, 2.25f, 2}});
    CHECK(distance_byte(shore, 1.75f, 1) == 0);
    CHECK(distance_byte(shore, 2, 1) == 21);
    CHECK(distance_byte(shore, 2.25f, 1) == 0);
}
