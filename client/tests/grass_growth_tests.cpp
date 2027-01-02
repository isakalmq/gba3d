#include "doctest/doctest.h"

#include "game_data.hpp"
#include "grass_growth.hpp"

using emerald::GrassProfiles;
using gba3d::GrassSite;

namespace {
const GrassProfiles& profiles() {
    static const auto result = GrassProfiles::parse(emerald::ground_looks_json);
    return result;
}

struct Lawn {
    int width;
    std::vector<GrassSite> sites;
    std::vector<uint8_t> field;
    Lawn(int w, int h) : width(w), sites(w * h) {}
    void grow() { field = gba3d::ground_environment(sites, width, static_cast<int>(sites.size()) / width, profiles()); }
    int length(int i) const { return field[4 * i]; }
    int traffic(int i) const { return field[4 * i + 2]; }
    int bank(int i) const { return field[4 * i + 3]; }
    int source(int i, int channel) const { return field[4 * (sites.size() + i) + channel]; }
    int moisture(int i) const { return field[4 * i + 1]; }
};
}  // namespace

TEST_CASE("grass reaches full height under trees and tapers into open lawn") {
    Lawn l(10, 1);
    l.sites[0].canopy = l.sites[1].canopy = true;
    l.sites[0].door = true;
    l.grow();
    CHECK(l.length(0) == 255);
    CHECK(l.length(1) == 255);
    for (int x = 1; x < 6; ++x) CHECK(l.length(x) > l.length(x + 1));
    CHECK(l.length(6) == l.length(9));
}

TEST_CASE("the back of a building grows wild but the door and stairs stay clear") {
    Lawn l(1, 11);
    l.sites[4].building = true;
    l.sites[9].stairs = true;
    l.grow();
    CHECK(l.length(3) > l.length(0));
    CHECK(l.length(5) < l.length(0));
    CHECK(l.length(8) < l.length(5));
}

TEST_CASE("walking to a street wears grass only along a reachable approach") {
    Lawn l(9, 3);
    for (int i = 9; i < 18; ++i) l.sites[i].walkable = true;
    l.sites[0].door = l.sites[17].path = true;
    l.grow();
    CHECK(l.length(9) < l.length(12));
    int open = l.length(12);
    l.sites[14].walkable = false;
    l.grow();
    CHECK(open < l.length(12));
    CHECK(l.length(12) == l.length(13));
    CHECK(l.length(9) < l.length(12));
}

TEST_CASE("a door against the map boundary has no landing through another row") {
    Lawn l(3, 2);
    for (auto& site : l.sites) site.walkable = true;
    l.sites[5].door = true;
    l.grow();
    CHECK(l.length(5) < l.length(0));
}

TEST_CASE("paving, paths and dry ground shorten grass while encounter grass extends it") {
    Lawn l(8, 1);
    for (auto name :
         {"paving.cobble.pale", "path.dirt", "sand", "sand.path", "ash", "rock.volcanic", "grass.tall", "grass.long"}) {
        CAPTURE(name);
        auto* effect = GrassProfiles::match(profiles().ground, name);
        REQUIRE(effect);
        l.sites[0].ground[2] = effect;
        l.grow();
        if (std::string_view(name).starts_with("grass.")) CHECK(l.length(1) > l.length(6));
        else CHECK(l.length(1) < l.length(6));
    }
    CHECK(GrassProfiles::match(profiles().ground, "sand.path")->path);
    CHECK_FALSE(GrassProfiles::match(profiles().ground, "sand")->path);
}

TEST_CASE("fresh banks stay moist even when paved, and sea banks are dry") {
    Lawn l(11, 1);
    l.sites.front().freshwater = true;
    l.sites.back().water = l.sites.back().open_sea = true;
    l.grow();
    CHECK(l.length(1) > l.length(5));
    CHECK(l.length(9) < l.length(5));
    CHECK(l.moisture(1) > l.moisture(5));
    CHECK(l.moisture(9) < l.moisture(5));
    int wet = l.moisture(1);
    l.sites[0].ground[0] = GrassProfiles::match(profiles().ground, "paving.tile");
    l.grow();
    CHECK(l.moisture(1) == wet);
    CHECK(l.length(1) < l.length(5));
}

TEST_CASE("sheltered wall feet grow taller without greening the exposed terrace above") {
    Lawn l(11, 1);
    emerald::TerrainTile wall;
    wall.surface = emerald::TerrainTile::Surface::Slope;
    wall.role = emerald::SurfaceRole::Face;
    l.sites[5].terrain(wall);
    for (int i = 6; i < 11; ++i) l.sites[i].level = 1;
    l.grow();
    CHECK(l.length(4) > l.length(0));
    CHECK(l.length(6) < l.length(10));
    CHECK(l.moisture(6) < l.moisture(4));
}

TEST_CASE("boulders, fences and hedges shelter a narrow strip of grass") {
    Lawn l(10, 1);
    l.sites[0].rock = GrassSite::Rock::Boulder;
    for (auto name : {"fence.rustboro", "hedge"}) {
        l.sites[9].object = GrassProfiles::match(profiles().objects, name);
        l.grow();
        CHECK(l.length(1) > l.length(5));
        CHECK(l.length(8) > l.length(5));
    }
}

TEST_CASE("enclosed surfable water stays fresh and open sea stops at a waterfall") {
    Lawn l(14, 1);
    for (auto& site : l.sites) site.water = true;
    l.grow();
    CHECK(l.moisture(5) > 128);
    l.sites[0].open_sea = true;
    l.sites[8].freshwater = true;
    l.grow();
    CHECK(l.moisture(5) < 128);
    CHECK(l.moisture(12) > 128);
}

TEST_CASE("both shores wet the beach but only open water produces surf") {
    Lawn l(9, 1);
    l.sites[0].freshwater = true;
    l.sites[8].water = l.sites[8].open_sea = true;
    l.grow();
    REQUIRE(l.field.size() == 8 * l.sites.size());
    CHECK(l.source(1, 2) == l.bank(1));
    CHECK(l.source(1, 3) == 0);
    CHECK(l.source(7, 3) == l.bank(7));
    CHECK(l.source(7, 2) == 0);
    CHECK(l.bank(0) > l.bank(1));
    CHECK(l.bank(1) > l.bank(2));
    CHECK(l.bank(4) == 0);
    CHECK(l.bank(7) > l.bank(6));
    l.sites[7].level = 1;
    l.grow();
    CHECK(l.bank(7) == 0);
}

TEST_CASE("leaf litter and talus have independent sources and stay on their terrace") {
    Lawn l(7, 2);
    l.sites[0].canopy = true;
    l.sites[6].rock = GrassSite::Rock::Wall;
    l.sites[7].level = l.sites[13].level = 1;
    l.grow();
    CHECK(l.source(1, 0) > l.source(2, 0));
    CHECK(l.source(1, 1) == 0);
    CHECK(l.source(5, 1) > l.source(4, 1));
    CHECK(l.source(5, 0) == 0);
    CHECK(l.source(7, 0) == 0);
    CHECK(l.source(13, 1) == 0);
}

TEST_CASE("wide roads have less traffic at the edges, narrow lanes and landings stay worn") {
    Lawn l(5, 5);
    for (auto& site : l.sites) site.walkable = true;
    for (int i = 5; i < 20; ++i) l.sites[i].path = true;
    l.grow();
    CHECK(l.traffic(12) == 255);
    CHECK(l.traffic(7) < l.traffic(12));
    CHECK(l.traffic(7) > l.traffic(2));
    l.sites[2].door = true;
    l.sites[6].path = l.sites[16].path = false;
    l.grow();
    CHECK(l.traffic(7) == 255);
    CHECK(l.traffic(11) == 255);
}
