#include "doctest/doctest.h"
#include "terrain_horizon.hpp"

namespace {
constexpr float Up[] = {0, 1, 0};

float shadow(float offset, float distance, float height, const float* normal = Up) {
    emerald::TerrainMesh mesh;
    mesh.positions = {offset, 0, 0, offset + distance, height, 0};
    mesh.attributes = {-1, 0, 0, 0, 0, 0, 1, 0};
    return gba3d::TerrainHorizon(mesh).obstruction(mesh.positions.data(), normal);
}
}  // namespace

TEST_CASE("raised rocks block more sky at their feet than across the clearing") {
    const float foot = shadow(0, 0.2f, 1);
    CHECK(foot > shadow(0, 0.8f, 1));
    CHECK(foot < 0.125f);
    CHECK(shadow(0, 0.2f, 0) == 0);
    CHECK(shadow(0, 0.2f, -1) == 0);
    CHECK(shadow(0, 3, 1) == 0);
    CHECK(shadow(-40, 0.2f, 1) == doctest::Approx(foot));
}

TEST_CASE("a model's ground is as shaded by the rock beside it as the level ground it runs on from") {
    emerald::TerrainMesh mesh;   // a rock by the north-west corner of the second tile, which is at height 1
    mesh.positions = {0, 0, 0, 1.2f, 2, 0, 3, 0, 1};
    mesh.attributes = {0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0};
    emerald::TerrainInput in;
    in.width = 3, in.height = 1;
    in.tiles.resize(3);
    for (auto& t : in.tiles) t.height = 1;
    in.tiles[1].pinned = true;
    const gba3d::TerrainHorizon horizon(mesh);
    const auto shade = gba3d::model_shade(in, horizon);
    constexpr int N = gba3d::ModelShadeSamples;
    REQUIRE(shade.size() == 3 * N * N);
    const float corner[] = {1, 1, 0};
    CHECK(shade[N] > 0);
    CHECK(0.68f * shade[N] / 255 == doctest::Approx(horizon.obstruction(corner, Up)).epsilon(0.02));
    CHECK(shade[N - 1] == 0);   // the terrain draws the tile before it
}

TEST_CASE("an inclined plane doesn't occlude itself") {
    const float slope[] = {-0.8f, 0.6f, 0};
    CHECK(shadow(0, 0.4f, 0.5f, slope) == 0);
    CHECK(shadow(0, 0.4f, 1.5f, slope) > 0);
}

TEST_CASE("a second wall shades a corner but overlapping copies of the same rock do not") {
    emerald::TerrainMesh mesh;
    mesh.positions = {0, 0, 0, 0.4f, 1, 0, 0.4f, 1, 0};
    mesh.attributes.resize(12);
    auto shade = [&]() { return gba3d::TerrainHorizon(mesh).obstruction(mesh.positions.data(), Up); };
    const float one = shadow(0, 0.4f, 1);
    CHECK(shade() == doctest::Approx(one));
    mesh.positions[6] = 0;
    mesh.positions[8] = 0.4f;
    CHECK(shade() == doctest::Approx(2 * one));
}
