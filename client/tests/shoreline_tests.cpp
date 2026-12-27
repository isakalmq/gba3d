#include <cstring>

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

/// A grid drawn as text: '#' land, anything else water (behaviour 1).
emerald::MapGrid drawn(std::initializer_list<const char*> rows) {
    auto grid = ocean(int(std::strlen(*rows.begin())), int(rows.size()));
    int y = 0;
    for (const char* row : rows) {
        for (int x = 0; row[x]; ++x) grid.behaviors[y * grid.width + x] = row[x] == '#' ? 0 : 1;
        ++y;
    }
    return grid;
}

int distance_byte(const Shoreline& shore, float x, float y, int channel = 0) {
    return shore.pixels.at(2 * (int(y * Shoreline::Samples) * shore.width + int(x * Shoreline::Samples)) + channel);
}

/// The signed distance to the drawn coast, in tiles (to the byte's precision).
float distance(const Shoreline& shore, float x, float y) {
    return distance_byte(shore, x, y) / 255.f * (Shoreline::Reach + Shoreline::Inland) - Shoreline::Inland;
}

int encoded(float tiles) {
    return int(std::lround((tiles + Shoreline::Inland) / (Shoreline::Reach + Shoreline::Inland) * 255));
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

TEST_CASE("a rock with sand on its west side keeps the east side steep") {
    auto grid = drawn({"..#..", "..#..", "..#.."});
    std::vector<Shoreline::Cell> surfaces(15);
    for (int y = 0; y < 3; ++y) surfaces[5 * y + 2] = {emerald::rock_bank(0b0101)};
    Shoreline shore(grid, {1}, surfaces);
    CHECK(distance(shore, 1.875f, 1.5f) < 0);
    CHECK(distance(shore, 3.125f, 1.5f) > 0);
}

TEST_CASE("a beach reaches into the water tiles beside it, and its land is drawn there") {
    auto grid = drawn({"#....", "#....", "#....", "#....", "#...."});
    Shoreline shore(grid, {1});
    float edge = 1 + Shoreline::Spread;
    CHECK(distance(shore, 1, 2.5f) < 0);                 // the land tile's edge is inland now
    CHECK(distance(shore, edge - 0.125f, 2.5f) < 0);
    CHECK(distance(shore, edge + 0.125f, 2.5f) > 0);
    CHECK(distance(shore, edge + 1, 2.5f) == doctest::Approx(1).epsilon(0.03));
    // the depth starts at the drawn coast
    CHECK(distance_byte(shore, edge, 2.5f, 1) <= 3);
    CHECK(distance_byte(shore, 4, 2.5f, 1) > distance_byte(shore, 3, 2.5f, 1));
}

TEST_CASE("a pond's coast is its tiles' edge, with only its inner corners filled") {
    auto grid = drawn({"###", "#..", "#.."});
    std::vector<Shoreline::Cell> cells(9);
    for (int i : {4, 5, 7, 8}) cells[i].banked = true;
    Shoreline pond(grid, {1}, cells), sea(grid, {1});
    CHECK(distance(pond, 1, 2) <= 0.01f);
    CHECK(distance(pond, 1.125f, 2.5f) > 0);
    CHECK(distance(sea, 1.125f, 2.5f) < 0);   // where a beach reaches in
    CHECK(distance(pond, 1, 1) < 0);
    CHECK(distance(pond, 1.25f, 1.25f) > 0);
}

TEST_CASE("a beach's staircase of tile corners is drawn as a curving coast") {
    auto grid = drawn({
        "..####",
        "..####",
        "...###",
        "....##",
        "....##",
    });
    Shoreline shore(grid, {1});
    // An outer corner (land tile (2, 1), its south-west corner at (2, 2)): spread edges
    // alone would meet at (1.75, 2.25); the rounded coast passes inside that.
    CHECK(distance(shore, 1.75f, 2.25f) > 0.05f);
    CHECK(distance(shore, 2.125f, 2.125f) < 0);
    // An inner corner (water tile (2, 2) between land north and east): a fillet fills it.
    CHECK(distance(shore, 2.75f - 0.125f, 2.25f + 0.125f) < 0);
    CHECK(distance(shore, 2.5f, 2.5f) > 0);   // but the tile's middle stays water
}

TEST_CASE("a channel between two beaches keeps most of its width") {
    auto grid = drawn({"#.#", "#.#", "#.#", "#.#"});
    Shoreline shore(grid, {1});
    for (float y : {0.5f, 1.f, 2.f, 3.5f}) {
        CHECK(distance(shore, 1.5f, y) > 0.25f);   // a beach spreading in from both sides would leave 0.25
        CHECK(distance(shore, 1.5f - Shoreline::Channel + 0.125f, y) > 0);
        CHECK(distance(shore, 1.5f + Shoreline::Channel - 0.125f, y) > 0);
        CHECK(distance(shore, 1.0625f, y) < 0);
    }
}

TEST_CASE("depth rounds a projecting cliff corner and saturates offshore") {
    auto grid = ocean(6, 5);
    grid.behaviors[0] = 0;
    std::vector<Shoreline::Cell> surfaces(30);
    surfaces[0] = {Shoreline::Surface::Cliff};
    Shoreline shore(grid, {1}, surfaces);
    CHECK(distance_byte(shore, 1, 1) == encoded(0));
    CHECK(distance_byte(shore, 2, 1) == encoded(1));
    CHECK(distance_byte(shore, 2, 2) == encoded(std::sqrt(2.f)));
    CHECK(distance_byte(shore, 4.5f, 1) == 255);
    CHECK(distance_byte(shore, 6, 5) == 255);
}

TEST_CASE("water objects do not create banks and rock foam follows the mesh in buffer coordinates") {
    auto grid = ocean(3, 3);
    grid.behaviors[4] = 0;
    std::vector<Shoreline::Cell> surfaces(9);
    surfaces[4] = {Shoreline::Surface::Water};
    Shoreline sea(grid, {1}, surfaces);
    CHECK(distance_byte(sea, 1, 1) == 255);
    surfaces[4] = {Shoreline::Surface::Outcrop};
    grid.offset = 1;
    Shoreline shore(grid, {1}, surfaces, {{0, 0.5f, 0.5f, 0}, {0.5f, 0, 1, 0}});
    CHECK(distance_byte(shore, 1, 1) == encoded(std::sqrt(0.125f)));
    CHECK(distance_byte(shore, 1.25f, 1.25f) == encoded(0));
    CHECK(distance_byte(shore, 1.5f, 1) == encoded(0));
    CHECK(distance_byte(shore, 1.875f, 1) == encoded(0));
    CHECK(distance_byte(shore, 1.875f, 1, 1) > 0);
}

TEST_CASE("steep banks stay at the tile edge and reach deep blue sooner") {
    auto grid = ocean(5, 1);
    grid.behaviors[0] = 0;
    Shoreline sand(grid, {1});
    std::vector<Shoreline::Cell> surfaces(5);
    surfaces[0] = {Shoreline::Surface::Cliff};
    Shoreline cliff(grid, {1}, surfaces);
    for (float x : {1.25f, 1.5f, 2.f}) {
        CHECK(distance(cliff, x, 0.5f) == doctest::Approx(x - 1).epsilon(0.03));
        CHECK(distance(sand, x, 0.5f) < distance(cliff, x, 0.5f));
        CHECK(distance_byte(cliff, x, 0.5f, 1) > distance_byte(sand, x, 0.5f, 1));
    }
}

TEST_CASE("a cut through adjoining outcrops has two banks even with no water tile between them") {
    auto grid = ocean(4, 2);
    grid.offset = 0;
    std::vector<Shoreline::Cell> surfaces(8, {Shoreline::Surface::Outcrop});
    Shoreline shore(grid, {1}, surfaces, {{1.75f, 0, 1.75f, 2}, {2.25f, 0, 2.25f, 2}});
    CHECK(distance_byte(shore, 1.75f, 1) == encoded(0));
    CHECK(distance_byte(shore, 2, 1) == encoded(0.25f));
    CHECK(distance_byte(shore, 2.25f, 1) == encoded(0));
}

TEST_CASE(
    "ground drawn as water (a puddle), or a view that can't draw land on the water, keeps the bank at the tile edge") {
    auto grid = drawn({"#....", "#....", "#...."});
    std::vector<Shoreline::Cell> surfaces(15);
    surfaces[0] = surfaces[5] = surfaces[10] = {Shoreline::Surface::Edge};
    Shoreline puddle(grid, {1}, surfaces);
    Shoreline plain(grid, {1}, {}, {}, false);
    for (const Shoreline* shore : {&puddle, &plain})
        for (float x : {1.f, 1.5f, 2.f}) {
            CHECK(distance(*shore, x, 1.5f) == doctest::Approx(x - 1).epsilon(0.03));
            CHECK(distance_byte(*shore, x, 1.5f, 1) == int(std::lround((x - 1) / Shoreline::Reach * 255)));
        }
}

TEST_CASE("a pond at the map's edge has a bank against the land the game draws past it, the open sea has none") {
    // the west column is past the map, where the game draws its border block
    auto grid = ocean(5, 3);
    for (int y = 0; y < 3; ++y) grid.blocks[size_t(y) * 5] = emerald::gen3::GridUndefined;
    grid.border = {1, 1, 1, 1};
    grid.border_behaviors = {0, 0, 0, 0};   // trees
    std::vector<Shoreline::Cell> surfaces(15);
    for (int i = 0; i < 15; ++i) surfaces[size_t(i)].banked = i % 5 != 0;
    CHECK(distance(Shoreline(grid, {1}, surfaces), 1.5f, 1.5f) == doctest::Approx(0.5f).epsilon(0.05));
    const std::vector<Shoreline::Cell> sea(15);
    for (auto pixel : Shoreline(grid, {1}, sea).pixels) CHECK(pixel == 255);
    grid.border_behaviors = {1, 1, 1, 1};   // more of the pond
    for (auto pixel : Shoreline(grid, {1}, surfaces).pixels) CHECK(pixel == 255);
}

TEST_CASE("shallow water is one surface with the sea, a beach on its land side, and stays shallow") {
    // sand, three tiles of wading water (not surfable: behaviour 0), then the sea
    auto grid = drawn({"####.....", "####.....", "####....."});
    std::vector<Shoreline::Cell> surfaces(27);
    for (int y = 0; y < 3; ++y)
        for (int x = 1; x < 4; ++x) surfaces[size_t(y) * 9 + x] = {Shoreline::Surface::Water, true};
    Shoreline shore(grid, {1}, surfaces);
    auto depth = [&](float x) { return distance_byte(shore, x, 1.5f, 1) / 255.f * Shoreline::Reach; };
    // the sand reaches into the shallows as it would into the sea
    CHECK(distance(shore, 1, 1.5f) < 0);
    CHECK(distance(shore, 1 + Shoreline::Spread + 0.15f, 1.5f) > 0);
    // no bank where the shallows meet the sea
    CHECK(distance(shore, 4, 1.5f) > 2.5f);
    // shallow all the way across, deepening only out in the sea
    for (float x : {2.f, 3.f, 3.5f}) CHECK(depth(x) <= Shoreline::ShallowDepth + 0.02f);
    CHECK(depth(5) > depth(4.5f));
    CHECK(depth(6) > Shoreline::ShallowDepth + 1);
}
