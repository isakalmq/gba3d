// The 3D view's plan of a map (world_plan.hpp), on hand-made grids of Emerald's game files.
#include <cmath>
#include <numbers>

#include "doctest/doctest.h"
#include "game.hpp"
#include "world_plan.hpp"

using namespace emerald;
using gba3d::WorldPlan;
using gba3d::Xform;

namespace {

const Game& bpee() { return *Game::find("BPEE"); }

/// A grid of a map `w` x `h` tiles, as the game's buffer holds it, every tile behaviour `beh`.
MapGrid grid_of(int w, int h, int beh = 0) {
    MapGrid g;
    g.data = &bpee().data;
    g.width = w + 2 * gen3::MapOffset + 1;
    g.height = h + 2 * gen3::MapOffset;
    g.blocks.assign(static_cast<size_t>(g.width) * g.height, 1);
    g.behaviors.assign(g.blocks.size(), static_cast<uint8_t>(beh));
    return g;
}

size_t count(const WorldPlan& p, const char* batch) {
    const auto* b = p.batch(batch);
    return b ? b->xf.size() : 0;
}

}  // namespace

TEST_CASE("a transform turns and scales as Godot's does") {
    // Basis(Vector3(0, 1, 0), yaw): a quarter turn takes +X to -Z
    Xform t = Xform::place(1, 2, 3, std::numbers::pi_v<float> / 2, 2);
    CHECK(t.basis[0][0] == doctest::Approx(0).epsilon(1e-6));
    CHECK(t.basis[2][0] == doctest::Approx(-2));
    CHECK(t.basis[0][2] == doctest::Approx(2));
    CHECK(t.origin[1] == 2);
    // scaled: rows (the world's axes); scaled_local: columns (the model's own)
    Xform s = Xform::translate(0, 0, 0).scaled(1, 3, 1);
    CHECK(s.basis[1][1] == 3);
    Xform m = Xform::place(0, 0, 0, std::numbers::pi_v<float> / 2, 1).scaled_local(-1, 1, 1);
    CHECK(m.basis[2][0] == doctest::Approx(1));   // the model's X column flipped
    CHECK(m.basis[0][2] == doctest::Approx(1));   // its Z column kept
}

TEST_CASE("a map without solved heights is drawn in boxes, water where the game has it") {
    // no map of this name has heights: level floor boxes over the map, darker past it
    auto g = grid_of(4, 3);
    int water = bpee().data.behavior("MB_POND_WATER");
    g.behaviors[static_cast<size_t>(gen3::MapOffset + 1) * g.width + gen3::MapOffset + 2] = static_cast<uint8_t>(water);
    WorldPlan p = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP");
    CHECK_FALSE(p.terrain);
    CHECK_FALSE(p.ground.solved());
    CHECK(count(p, "water") == 1);
    CHECK(count(p, "floor") == 4 * 3 - 1);
    CHECK(count(p, "floor_dark") == g.blocks.size() - 4 * 3);
    REQUIRE(p.water);
    CHECK(p.water_styles.size() == 4 * g.blocks.size());
    size_t at = 4 * (static_cast<size_t>(gen3::MapOffset + 1) * g.width + gen3::MapOffset + 2);
    CHECK(p.water_styles[at] == 255);       // a pond
    CHECK(p.water_styles[at + 2] == 255);   // water
    CHECK(p.water_styles[at + 3] == 255);   // it reflects (MetatileBehavior_IsReflective)
    CHECK(p.water_styles[0] == 0);
    REQUIRE(p.reflections.size() == 1);
    CHECK(p.reflections[0].x == 2.5f);
    CHECK(p.reflections[0].z == 1.5f);
    CHECK(p.shore_width == g.width * gba3d::Shoreline::Samples + 1);
}

TEST_CASE("the sea doesn't mirror the world, as in the game") {
    auto g = grid_of(4, 3, bpee().data.behavior("MB_OCEAN_WATER"));
    WorldPlan p = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP");
    REQUIRE(p.water);
    CHECK(p.reflections.empty());
    for (size_t i = 3; i < p.water_styles.size(); i += 4) CHECK(p.water_styles[i] == 0);
}

TEST_CASE("the same map plans the same, and props are seeded where they stand in the world") {
    auto g = grid_of(6, 6, bpee().data.behavior("MB_TALL_GRASS"));
    WorldPlan a = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP"), b = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP");
    REQUIRE(a.batches.size() == b.batches.size());
    for (size_t i = 0; i < a.batches.size(); i++) {
        CHECK(a.batches[i].name == b.batches[i].name);
        CHECK(a.batches[i].xf == b.batches[i].xf);
    }
    // tall grass: three tufts a tile, wherever it is drawn
    size_t tufts = count(a, "kenney_nature/grass_large") + count(a, "kenney_nature/plant_bush");
    CHECK(tufts == 3 * g.blocks.size());
    // seen from a map one tile west in the world, the same tile's tufts sit one tile east
    WorldPlan shifted = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP", {1, 0, 0});
    const auto& bush = a.batch("kenney_nature/plant_bush")->xf;
    const auto& moved = shifted.batch("kenney_nature/plant_bush")->xf;
    REQUIRE(bush.size() == moved.size());
    // the bush of world tile (x + 1) in the shifted plan is the bush of tile x + 1 in the first
    CHECK(moved[0].origin[0] - std::floor(moved[0].origin[0]) ==
          doctest::Approx(bush[1].origin[0] - std::floor(bush[1].origin[0])));
}

TEST_CASE("a map with solved heights is one terrain mesh with its ground's looks") {
    // Littleroot Town is 20x20 and has solved heights and ground classes
    auto g = grid_of(20, 20);
    WorldPlan p = gba3d::plan_world(g, bpee(), "LITTLEROOT_TOWN");
    REQUIRE(p.terrain);
    CHECK(p.ground.map() == "LITTLEROOT_TOWN");
    CHECK(count(p, "floor") == 0);
    const auto& tin = p.terrain_input;
    CHECK(tin.width == 20 + 2 * (gen3::MapOffset + gba3d::BorderMargin) + 1);
    CHECK(tin.height == 20 + 2 * (gen3::MapOffset + gba3d::BorderMargin));
    CHECK(p.terrain_mesh->vertex_count() > 0);
    REQUIRE(p.ground_textures);
    CHECK(p.ground_rgb.size() == 3 * 4 * tin.tiles.size());
    CHECK(p.ground_coverage.size() == 2 * 4 * tin.tiles.size());
    CHECK(p.shaded);
    CHECK(p.shade.width == tin.width * gba3d::GroundShade::Samples);
    // the heights are the solved ones, in half-steps of HalfStep
    auto solved = bpee().heights.at("LITTLEROOT_TOWN", 5, 5);
    REQUIRE(solved);
    CHECK(p.ground.at(g, 5, 5) == *solved * gba3d::HalfStep);
    // a map whose size isn't the solved layout's doesn't use them
    CHECK_FALSE(gba3d::plan_world(grid_of(21, 20), bpee(), "LITTLEROOT_TOWN").terrain);
}

TEST_CASE("a plan after a metatile change takes over what the change didn't touch") {
    auto g = grid_of(20, 20);
    WorldPlan first = gba3d::plan_world(g, bpee(), "LITTLEROOT_TOWN");
    REQUIRE(first.terrain_mesh);
    // nothing the terrain draws changed: the same mesh, not a copy
    g.blocks[static_cast<size_t>(gen3::MapOffset + 3) * g.width + gen3::MapOffset + 3] = 2;
    WorldPlan same = gba3d::plan_world(g, bpee(), "LITTLEROOT_TOWN", {}, &first);
    CHECK(same.terrain_mesh == first.terrain_mesh);
    // the tile turned to water: a new mesh, and the shoreline drawn for it
    int water = *bpee().data.surfable.begin();
    g.behaviors[static_cast<size_t>(gen3::MapOffset + 5) * g.width + gen3::MapOffset + 5] = static_cast<uint8_t>(water);
    WorldPlan wet = gba3d::plan_world(g, bpee(), "LITTLEROOT_TOWN", {}, &same);
    WorldPlan fresh = gba3d::plan_world(g, bpee(), "LITTLEROOT_TOWN");
    CHECK(wet.terrain_mesh != same.terrain_mesh);
    CHECK(wet.terrain_input == fresh.terrain_input);
    CHECK(wet.terrain_mesh->positions == fresh.terrain_mesh->positions);
    REQUIRE(wet.water);
    CHECK(wet.shore == fresh.shore);
    // and back on a tile next to it: the shoreline follows, though the mesh is new again
    g.behaviors[static_cast<size_t>(gen3::MapOffset + 5) * g.width + gen3::MapOffset + 6] = static_cast<uint8_t>(water);
    WorldPlan wider = gba3d::plan_world(g, bpee(), "LITTLEROOT_TOWN", {}, &wet);
    CHECK(wider.shore == gba3d::plan_world(g, bpee(), "LITTLEROOT_TOWN").shore);
    CHECK(wider.shore != wet.shore);
}

TEST_CASE("without terrain, the shoreline is kept only while the water stays") {
    int water = *bpee().data.surfable.begin();
    auto g = grid_of(10, 10, water);
    for (int y = 0; y < g.height; y++)
        for (int x = 0; x < g.width / 2; x++) g.behaviors[static_cast<size_t>(y) * g.width + x] = 0;
    WorldPlan first = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP");
    REQUIRE(first.water);
    CHECK_FALSE(first.terrain_mesh);
    g.blocks[0] = 7;   // not water's business
    WorldPlan same = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP", {}, &first);
    CHECK(same.shore == first.shore);
    g.behaviors[static_cast<size_t>(gen3::MapOffset + 4) * g.width + g.width / 2] = 0;   // a rock in the sea
    WorldPlan rock = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP", {}, &same);
    CHECK(rock.shore != same.shore);
    CHECK(rock.shore == gba3d::plan_world(g, bpee(), "NO_SUCH_MAP").shore);
}

TEST_CASE("contact shade is darkest under an object and fades out over its reach") {
    gba3d::GroundShade s(0, 0, 4, 4);
    s.stamp(2, 2, 0, 0, 1);
    auto at = [&](float x, float z) {
        return s.shade[static_cast<size_t>(z * gba3d::GroundShade::Samples) * s.width +
                       static_cast<size_t>(x * gba3d::GroundShade::Samples)];
    };
    CHECK(at(2, 2) > 150);
    CHECK(at(2.5f, 2) < at(2, 2));
    CHECK(at(3.5f, 2) == 0);
}
