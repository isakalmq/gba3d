#include "doctest/doctest.h"

#include "grass_growth.hpp"

using gba3d::grass_growth;
using gba3d::GrassSite;

TEST_CASE("grass reaches full height under trees and tapers into open lawn") {
    std::vector<GrassSite> sites(10);
    sites[0].canopy = sites[1].canopy = true;
    sites[0].door = true;
    auto length = grass_growth(sites, 10, 1);
    CHECK(length[0] == 255);
    CHECK(length[1] == 255);
    for (int x = 1; x < 6; ++x) CHECK(length[x] > length[x + 1]);
    CHECK(length[6] == length[9]);
}

TEST_CASE("lawns are trimmed near buildings and grow longer beside paths") {
    std::vector<GrassSite> sites(9);
    sites.front().building = true;
    sites.back().path = true;
    auto length = grass_growth(sites, 9, 1);
    CHECK(length[1] < length[4]);
    CHECK(length[7] > length[4]);
    CHECK(length == grass_growth(sites, 9, 1));
}

TEST_CASE("walking to a street wears grass only along a reachable approach") {
    std::vector<GrassSite> sites(9 * 3);
    for (int i = 9; i < 18; ++i) sites[i].walkable = true;
    sites[0].door = sites[17].path = true;
    auto open = grass_growth(sites, 9, 3);
    sites[14].walkable = false;
    auto blocked = grass_growth(sites, 9, 3);
    CHECK(open[9] < open[12]);
    CHECK(open[12] < blocked[12]);
    CHECK(blocked[12] == blocked[13]);
    CHECK(blocked[9] < blocked[12]);
}

TEST_CASE("a door against the map boundary has no landing and no route through another row") {
    std::vector<GrassSite> sites(6);
    for (auto& site : sites) site.walkable = true;
    sites[5].door = true;
    auto length = grass_growth(sites, 3, 2);
    CHECK(length[5] < length[0]);
}
