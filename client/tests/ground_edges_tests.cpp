// The lines between grounds (ground_edges.hpp).
#include <vector>

#include "doctest/doctest.h"
#include "game.hpp"
#include "ground_edges.hpp"

using emerald::GroundEdge;
using emerald::GroundLook;
using emerald::GroundOutline;
using gba3d::GroundEdges;

namespace {

constexpr int Grass = 0, Sand = 1, Stone = 2;

/// Sand ends in a line against grass; the other grounds blend.
std::vector<GroundLook> looks() {
    std::vector<GroundLook> l(3);
    l[Sand].edges[Grass] = {{0.5f, 0.5f, 0.5f}, {1, 1, 1}};
    return l;
}

/// 2 x 1 tiles, each all of one class.
std::vector<int> two_tiles(int left, int right) { return {left, left, right, right, left, left, right, right}; }

struct Texel {
    int over, other, share, line;
};
Texel at(const GroundEdges& e, int x, int y) {
    const uint8_t* t = &e.texels[4 * (static_cast<size_t>(y) * e.width + x)];
    return {t[0], t[1], t[2], t[3]};
}

const GroundOutline* no_outline(int, int) { return nullptr; }

}  // namespace

TEST_CASE("the line between two grounds runs where their quarters meet when there is no outline") {
    auto e = gba3d::ground_edges(2, 1, two_tiles(Grass, Sand), {0, 0}, no_outline, looks());
    REQUIRE(e.width == 2 * GroundEdges::Samples);
    // either side of the tiles' border, the same two grounds, sand first: it has the line
    Texel left = at(e, 7, 4), right = at(e, 8, 4);
    for (const Texel& t : {left, right}) {
        CHECK(t.over == Sand);
        CHECK(t.other == Grass);
        CHECK(t.line == 1);
    }
    CHECK(left.share < 127);
    CHECK(left.share + right.share == doctest::Approx(255).epsilon(0.01));
    // half a tile away the ground is left to the blend, between them it is one ground's own
    CHECK(at(e, 0, 4).line == GroundEdges::Blended);
    CHECK(at(e, 12, 4).line == GroundEdges::Blended);
    CHECK(at(e, 11, 4).line == GroundEdges::Plain);
    CHECK(at(e, 11, 4).over == Sand);
}

TEST_CASE("a tile's outline moves the line to where the artwork has it") {
    GroundOutline o;
    for (int i = 0; i < 256; i++) o.classes[static_cast<size_t>(i)] = i % 16 < 4 ? Grass : Sand;
    auto e = gba3d::ground_edges(
        2, 1, two_tiles(Grass, Sand), {0, 0}, [&](int x, int) { return x == 1 ? &o : nullptr; }, looks());
    // four pixels, two texels, into the sand's tile
    CHECK(at(e, 9, 4).share < 127);
    CHECK(at(e, 10, 4).share > 127);
    CHECK(at(e, 9, 4).share + at(e, 10, 4).share == doctest::Approx(255).epsilon(0.01));
}

TEST_CASE("a three-way outline breaks equal shares by class and clears them for the next filter") {
    GroundOutline o;
    o.classes.fill(Stone);
    // The filter centred at (7, 7) sees sand first, then grass at the same distance.
    o.classes[6 * 16 + 6] = Sand;
    o.classes[6 * 16 + 7] = Grass;
    auto e = gba3d::ground_edges(1, 1, {Stone, Stone, Stone, Stone}, {0}, [&](int, int) { return &o; }, looks());
    const auto middle = at(e, 3, 3);
    CHECK(middle.line == GroundEdges::Plain);
    CHECK(middle.over == Grass);
    CHECK(middle.other == Stone);
    const auto corner = at(e, 7, 7);
    CHECK(corner.over == Stone);
    CHECK(corner.other == Stone);
    CHECK(corner.share == 255);
}

TEST_CASE("grounds without a line between them, or on other levels, keep the blend") {
    auto stone = gba3d::ground_edges(2, 1, two_tiles(Stone, Sand), {0, 0}, no_outline, looks());
    for (int x = 0; x < stone.width; x++) CHECK(at(stone, x, 4).line == GroundEdges::Blended);
    auto step = gba3d::ground_edges(2, 1, two_tiles(Grass, Sand), {1, 0}, no_outline, looks());
    for (int x = 0; x < step.width; x++) CHECK(at(step, x, 4).line == GroundEdges::Blended);
}

TEST_CASE("the palette holds each ground's colour and look, and each line's rim") {
    auto l = looks();
    l[Sand].sand = 1;
    l[Sand].stones = 0.5f;
    int width = 0;
    auto p = gba3d::ground_palette(l, [](int c) { return emerald::Colour{c == Sand ? 1.f : 0.f, 0, 0}; }, width);
    REQUIRE(width == 3);
    REQUIRE(p.size() == 4 * 4 * 3);
    CHECK(p[4 * Sand] == 255);
    CHECK(p[4 * Grass] == 0);
    CHECK(p[4 * (3 + Sand) + 1] == 255);   // row 1: the look's sand
    CHECK(p[4 * (3 + Sand) + 3] == 128);   // and its stones
    CHECK(p[4 * (3 + Grass) + 3] == 0);
    CHECK(p[4 * 6] == 128);                // row 2: line 0's rim
    CHECK(p[4 * 6 + 3] == 255);
}

TEST_CASE("a rim lighter than its ground is stored as a share, its inverse in alpha") {
    auto l = looks();
    for (auto& [other, edge] : l[Sand].edges) edge.rim = {1.25f, 1.f, 0.5f};
    int width = 0;
    auto p = gba3d::ground_palette(l, [](int) { return emerald::Colour{}; }, width);
    const uint8_t* rim = &p[4 * 2 * static_cast<size_t>(width)];
    CHECK(rim[0] == 255);
    CHECK(rim[1] == 204);   // 1 / 1.25
    CHECK(rim[2] == 102);
    CHECK(rim[3] == 204);
}

TEST_CASE("Rustboro's silver path turns on paving and ends in grass") {
    const auto& game = *emerald::Game::find("BPEE");
    const auto& heights = game.heights;
    // The top left of the bend by the Mart (0x2f8) and the southern end (0x110).
    const auto* bend = heights.outline_at("RUSTBORO_CITY", 15, 47);
    const auto* end = heights.outline_at("RUSTBORO_CITY", 15, 57);
    REQUIRE(bend);
    REQUIRE(end);
    const auto path = bend->classes[8 * 16 + 8];
    const auto plaza = bend->classes.front();
    const auto grass = end->classes[15 * 16];
    CHECK(heights.ground_classes[path].name == "path.silver");
    CHECK(heights.ground_classes[plaza].name == "paving.herringbone");
    CHECK(heights.ground_classes[grass].name == "grass");
    CHECK(end->classes[8 * 16 + 8] == path);
    CHECK(game.ground_looks[path].edges.contains(plaza));
    CHECK(game.ground_looks[path].edges.contains(grass));
    CHECK(game.ground_looks[plaza].pattern == GroundLook::Pattern::Herringbone);
}

TEST_CASE("Slateport's cobbled street meets the staggered quay at the shipyard") {
    const auto& game = *emerald::Game::find("BPEE");
    // The last cobble (0x277) and first quay slab (0x202) on the eastward walk.
    auto street = game.heights.ground_class_at("SLATEPORT_CITY", 39, 78);
    auto dock = game.heights.ground_class_at("SLATEPORT_CITY", 40, 78);
    REQUIRE(street);
    REQUIRE(dock);
    const auto& cobbles = game.ground_looks.at(static_cast<size_t>(*street));
    const auto& quay = game.ground_looks.at(static_cast<size_t>(*dock));
    CHECK(cobbles.pattern == GroundLook::Pattern::Cobbles);
    CHECK(quay.pattern == GroundLook::Pattern::Quay);
    CHECK(cobbles.edges.contains(*dock));
    CHECK(game.heights.ground_class_at("SLATEPORT_CITY", 18, 62) == street);
}

TEST_CASE("Mauville's silver gravel is shared by the same outdoor paths") {
    const auto& game = *emerald::Game::find("BPEE");
    const auto& heights = game.heights;
    const auto gravel = heights.ground_class_at("MAUVILLE_CITY", 32, 0); // 0x05e
    REQUIRE(gravel);
    CHECK(heights.ground_classes.at(static_cast<size_t>(*gravel)).name == "path.silver");
    CHECK(heights.ground_class_at("ROUTE111", 44, 256) == gravel); // 0x109
    CHECK(heights.ground_class_at("ROUTE121", 58, 28) == gravel); // 0x05e
    CHECK(heights.ground_class_at("SOUTHERN_ISLAND_EXTERIOR", 30, 38) == gravel); // 0x05e
    CHECK(heights.ground_class_at("BATTLE_FRONTIER_OUTSIDE_WEST", 34, 52) == gravel); // 0x05e
    CHECK(heights.ground_class_at("BATTLE_FRONTIER_OUTSIDE_EAST", 24, 68) == gravel); // 0x05e

    const auto octagon = heights.ground_class_at("BATTLE_FRONTIER_OUTSIDE_WEST", 19, 8); // 0x269, NE
    REQUIRE(octagon);
    CHECK(heights.ground_classes.at(static_cast<size_t>(*octagon)).name == "paving.slab.pale");
}

TEST_CASE("the Battle Frontier's loose cobbles end in a line at the lawn") {
    const auto& game = *emerald::Game::find("BPEE");
    const auto& classes = game.heights.ground_classes;
    size_t cobbles = classes.size(), lawn = classes.size();
    for (size_t i = 0; i < classes.size(); i++) {
        if (classes[i].name == "paving.cobble") cobbles = i;
        if (classes[i].name == "grass") lawn = i;
    }
    REQUIRE(cobbles < classes.size());
    REQUIRE(lawn < classes.size());
    CHECK(game.ground_looks[cobbles].edges.contains(static_cast<int>(lawn)));
}

TEST_CASE("Verdanturf's thick grass ends in a line at its paler path") {
    const auto& game = *emerald::Game::find("BPEE");
    const auto& heights = game.heights;
    // Metatiles 0x204 and 0x205 are the thick grass, 0x001 the ground everywhere else in Hoenn.
    const auto turf = heights.ground_class_at("VERDANTURF_TOWN", 0, 18); // 0x204
    const auto path = heights.ground_class_at("VERDANTURF_TOWN", 10, 18); // 0x001
    REQUIRE(turf);
    REQUIRE(path);
    CHECK(heights.ground_classes.at(static_cast<size_t>(*turf)).name == "grass.turf");
    CHECK(heights.ground_classes.at(static_cast<size_t>(*path)).name == "grass");
    CHECK(heights.ground_class_at("VERDANTURF_TOWN", 34, 18) == turf); // 0x205
    CHECK(heights.ground_class_at("VERDANTURF_TOWN", 16, 36) == turf); // under the bushes, 0x0c7
    // Route 117's chequered lawn by the town
    CHECK(heights.ground_class_at("ROUTE117", 6, 16) == turf);
    CHECK(heights.ground_class_at("ROUTE117", 8, 16) == path);
    CHECK(heights.ground_class_at("ROUTE117", 8, 18) == turf);
    const auto& look = game.ground_looks.at(static_cast<size_t>(*turf));
    CHECK(look.pattern == GroundLook::Pattern::Turf);
    CHECK(look.edges.contains(*path));
}
