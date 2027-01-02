#include "doctest/doctest.h"
#include "talus.hpp"
#include "world_ground.hpp"

using namespace gba3d;

TEST_CASE("natural ground rises around rock but all four corners of a fixed tile stay level") {
    emerald::TerrainMap map;
    map.width = map.height = 4;
    map.tiles.resize(16);
    map.ground_looks.resize(2);
    map.ground_looks[0].lawn = 1;
    map.ground_looks[1].pattern = emerald::GroundLook::Pattern::Cobbles;
    for (auto& f : map.tiles)
        for (auto& c : f.ground) c = 0;
    std::vector<GrassSite> sites(16);
    for (auto& s : sites) s.walkable = true;
    std::vector<uint8_t> field(128);
    auto make = [&] { return ground_relief(map, sites, field, -2, -2, 2, 2); };
    auto plain = make();
    for (int k = 65; k < 128; k += 4) field[k] = 255;
    CHECK(make().at(0, 0) > plain.at(0, 0));
    SUBCASE("water") { sites[5].water = true; }
    SUBCASE("door") { sites[5].door = true; }
    SUBCASE("stairs") { map.tiles[5].raised = true; }
    SUBCASE("paving") { map.tiles[5].ground[2] = 1; }
    auto fixed = make();
    for (int z : {-1, 0})
        for (int x : {-1, 0}) CHECK(fixed.at(x, z) == 0);
}

TEST_CASE("feet sample the same displacement as mesh vertices between tile centres") {
    WorldPlan plan;
    plan.relief = {0, 0, 3, 2, {0, .2f, 0, 0, .2f, 0}, {}};
    WorldGround ground;
    ground.set_plan(&plan);
    emerald::MapGrid grid;
    emerald::TerrainMesh mesh;
    mesh.positions = {.75f, 0, .5f};
    mesh.normals = {0, 1, 0};
    plan.relief.bend(mesh);
    CHECK(mesh.positions[1] == doctest::Approx(.15));
    CHECK(ground.under(grid, {.25f, 0}) == doctest::Approx(.15));
    CHECK(ground.under(grid, {.25f, 0}, true) == 0);
    CHECK(mesh.normals[0] < 0);
}

TEST_CASE("stone fragments stay inside blocked tiles and have outward facing caps") {
    emerald::TerrainMesh mesh;
    talus::flake(mesh, {.5f, 0, .5f}, .29f, .42f, {1, 1, 1});
    REQUIRE(mesh.vertex_count() > 0);
    for (size_t i = 0; i < mesh.vertex_count(); ++i) {
        for (int k : {0, 2}) {
            CHECK(mesh.positions[i * 3 + k] > 0);
            CHECK(mesh.positions[i * 3 + k] < 1);
        }
        auto* n = &mesh.normals[i * 3];
        CHECK(emerald::length({n[0], n[1], n[2]}) == doctest::Approx(1));
        auto* p = &mesh.positions[3 * i];
        CHECK((p[0] - .5f) * n[0] + p[1] * n[1] + (p[2] - .5f) * n[2] > 0);
    }
}

TEST_CASE("rubble is restricted to blocked dry rock away from openings") {
    emerald::TerrainFacts facts;
    GrassSite site;
    site.rock = GrassSite::Rock::Wall;
    CHECK_FALSE(allows_talus(facts, site));
    facts.blocked = true;
    CHECK(allows_talus(facts, site));
    SUBCASE("wet rock") { site.water = true; }
    SUBCASE("ledge") { facts.ledge = true; }
    SUBCASE("bridge") { facts.under_bridge = 0; }
    SUBCASE("walkable boulder") {
        site.rock = GrassSite::Rock::Boulder;
        facts.blocked = false;
    }
    CHECK_FALSE(allows_talus(facts, site));
}

TEST_CASE("rolling terrain is fixed in connected world coordinates") {
    emerald::TerrainMap map;
    map.width = map.height = 3;
    map.tiles.resize(9);
    map.ground_looks.resize(1);
    map.ground_looks[0].stone = true;
    for (auto& f : map.tiles)
        for (auto& c : f.ground) c = 0;
    std::vector<GrassSite> sites(9);
    for (auto& s : sites) s.walkable = true;
    std::vector<uint8_t> field(72);
    auto a = ground_relief(map, sites, field, 0, 0, 0, 0);
    auto b = ground_relief(map, sites, field, -23, 12, 23, -12);
    CHECK(a.corners == b.corners);
    CHECK(a.at(1.5f, 1.5f) == b.at(-21.5f, 13.5f));
}

TEST_CASE("a map without ground classes has zero displacement throughout the buffer") {
    emerald::TerrainMap map;
    map.width = map.height = 10;
    auto flat = ground_relief(map, {}, {}, -2, -2, 0, 0);
    CHECK(flat.at(4, 3) == 0);
}
