// The 3D view's plan of a map (world_plan.hpp), on hand-made grids of Emerald's game files.
#include <cmath>
#include <numbers>
#include <set>

#include "doctest/doctest.h"
#include "game.hpp"
#include "world_plan.hpp"

using namespace emerald;
using gba3d::WorldPlan;
using gba3d::Xform;

namespace {

using Surface = TerrainTile::Surface;
using Foot = TerrainTile::Foot;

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

TEST_CASE("a cable reaches from one end to the other, no thicker for its length") {
    const std::array<float, 3> a = {1, 2, 3}, b = {4, 6, 3};
    Xform t = Xform::between(a, b);
    auto at = [&](float x, float y, float z, int row) {
        return t.basis[row][0] * x + t.basis[row][1] * y + t.basis[row][2] * z + t.origin[row];
    };
    for (int row = 0; row < 3; row++) {
        CHECK(at(0, 0, 0, row) == doctest::Approx(a[row]));
        CHECK(at(1, 0, 0, row) == doctest::Approx(b[row]));
    }
    for (int column : {1, 2}) {
        const float x = t.basis[0][column], y = t.basis[1][column], z = t.basis[2][column];
        CHECK(std::sqrt(x * x + y * y + z * z) == doctest::Approx(1));
        CHECK(x * 3 + y * 4 == doctest::Approx(0));   // square to it
    }
}

TEST_CASE("a ledge is a step where the solved ground behind it is higher, in the colours of its rock") {
    const auto* map = bpee().heights.map("ROUTE112");
    REQUIRE(map);
    auto plan = [&](const char* name) {
        auto g = grid_of(map->width, map->height);
        auto& ledge = g.behaviors[static_cast<size_t>(43 + g.offset) * g.width + 13 + g.offset];
        ledge = static_cast<uint8_t>(bpee().data.behavior("MB_JUMP_EAST"));
        return gba3d::plan_world(g, bpee(), name);
    };
    // Route 112's first ledge, (13, 43): half a step down to the grass at (14, 43)
    WorldPlan p = plan("ROUTE112");
    REQUIRE(count(p, "overworld/ledges#ledge_step") == 1);
    const auto* step = p.batch("overworld/ledges#ledge_step");
    CHECK(step->xf[0].origin[1] == p.ground.at(grid_of(map->width, map->height), 14, 43));
    CHECK(step->xf[0].origin[1] == p.ground.at(grid_of(map->width, map->height), 13, 43) - gba3d::HalfStep);
    CHECK(step->xf[0].basis[1][1] == 1);
    REQUIRE(step->rock);
    CHECK(step->rock->name == "volcanic");
    // without solved heights both sides are level and the kit keeps its own paint
    p = plan("NO_SUCH_MAP");
    REQUIRE(count(p, "overworld/ledges#ledge_single") == 1);
    CHECK_FALSE(p.batch("overworld/ledges#ledge_single")->rock);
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

TEST_CASE("water with a ledge is marked by its metatile") {
    auto g = grid_of(4, 3, bpee().data.behavior("MB_OCEAN_WATER"));
    for (const auto& [address, name] : bpee().data.tileset_names)
        if (name == "gTileset_General") g.primary_tileset = address;
    const size_t at = static_cast<size_t>(gen3::MapOffset + 1) * g.width + gen3::MapOffset + 2;
    g.blocks[at] = 0x189;   // Route 121's water below a wall
    WorldPlan p = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP");
    REQUIRE(p.water_ledges.size() == g.blocks.size());
    CHECK(p.water_ledges[at] == 255);
    CHECK(p.water_ledges[at + 1] == 0);
    CHECK(p.water_banks[at] == 255);   // and it is a bank beside level land
    CHECK(p.water_banks[at + 1] == 0);
}

TEST_CASE("the water under a rock's foot is the pond's in a pond and the sea's in the sea") {
    // Route 105's rock in the sea; the same rock with a pond around it
    const auto* map = bpee().heights.map("ROUTE105");
    REQUIRE(map);
    int rx = -1, ry = -1;
    for (int y = 1; y < map->height - 1 && rx < 0; ++y)
        for (int x = 1; x < map->width - 1 && rx < 0; ++x)
            if (bpee().heights.rock_at("ROUTE105", x, y) & emerald::RockInSea) rx = x, ry = y;
    REQUIRE(rx >= 0);
    for (bool pond : {false, true}) {
        CAPTURE(pond);
        auto g = grid_of(map->width, map->height, bpee().data.behavior(pond ? "MB_POND_WATER" : "MB_OCEAN_WATER"));
        const auto i = static_cast<size_t>(ry + g.offset) * g.width + rx + g.offset;
        g.behaviors[i] = static_cast<uint8_t>(bpee().data.behavior("MB_NORMAL"));
        g.blocks[i] |= 1 << gen3::GridCollisionShift;
        WorldPlan p = gba3d::plan_world(g, bpee(), "ROUTE105");
        REQUIRE(p.water_styles.size() > 4 * i);
        CHECK(p.water_styles[4 * i + 2] == 255);
        CHECK(p.water_styles[4 * i] == (pond ? 255 : 0));
        CHECK(p.water_styles[4 * i + 1] == (pond ? 0 : 255));
    }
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
    // tall grass: one tuft to a tile, near its middle, wherever it is drawn; four shapes mixed
    size_t tufts = 0;
    for (const char* shape : {"tuft_0", "tuft_1", "tuft_2", "tuft_3"}) {
        const auto* batch = a.batch(std::string("overworld/tall_grass#") + shape);
        REQUIRE(batch);
        tufts += batch->xf.size();
        for (const Xform& xf : batch->xf) CHECK(std::fabs(xf.origin[0] - std::floor(xf.origin[0]) - 0.5f) < 0.07f);
    }
    CHECK(tufts == g.blocks.size());
    // seen from a map one tile west in the world, the same tile's tuft is the same, one tile east
    WorldPlan shifted = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP", {1, 0, 0});
    auto tuft_at = [](const WorldPlan& p, float x, float y) {
        std::pair<std::string, float> found;   // the shape, and its turn
        for (const auto& batch : p.batches)
            if (batch.name.starts_with("overworld/tall_grass"))
                for (const Xform& xf : batch.xf)
                    if (std::floor(xf.origin[0]) == x && std::floor(xf.origin[2]) == y)
                        found = {batch.name, xf.basis[0][0]};
        return found;
    };
    CHECK_FALSE(tuft_at(a, 2, 2).first.empty());
    CHECK(tuft_at(shifted, 1, 2).first == tuft_at(a, 2, 2).first);
    CHECK(tuft_at(shifted, 1, 2).second == doctest::Approx(tuft_at(a, 2, 2).second));
}

TEST_CASE("long grass and grass under ash have models of their own") {
    auto g = grid_of(4, 4, bpee().data.behavior("MB_LONG_GRASS"));
    g.behaviors[0] = static_cast<uint8_t>(bpee().data.behavior("MB_ASHGRASS"));
    g.behaviors[1] = static_cast<uint8_t>(bpee().data.behavior("MB_SHORT_GRASS"));   // nothing hides in it
    WorldPlan p = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP");
    size_t ashen = 0;
    for (const char* shape : {"ash_0", "ash_1", "ash_2", "ash_3"})
        ashen += count(p, (std::string("overworld/tall_grass#") + shape).c_str());
    CHECK(ashen == 1);
    CHECK(count(p, "overworld/tall_grass#long") == g.blocks.size() - 2);
    for (const auto& b : p.batches) CHECK_FALSE(b.name.starts_with("overworld/tall_grass#tuft"));
}

TEST_CASE("a heap of ash stands apart from the batches, for the view to scatter") {
    auto g = grid_of(4, 3, bpee().data.behavior("MB_NORMAL"));
    for (const auto& [address, name] : bpee().data.tileset_names)
        if (name == "gTileset_General") g.primary_tileset = address;
        else if (name == "gTileset_Fallarbor") g.secondary_tileset = address;
    g.blocks[static_cast<size_t>(1 + g.offset) * g.width + 2 + g.offset] = 0x229 | 3 << gen3::GridElevationShift;
    WorldPlan p = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP");
    REQUIRE(p.heaps.size() == 1);
    CHECK(p.heaps[0].x == 2);
    CHECK(p.heaps[0].y == 1);
    CHECK(p.heaps[0].model == "overworld/ash_heap");
    CHECK(p.heaps[0].xf.origin[0] == doctest::Approx(2.5f));
    CHECK(p.heaps[0].xf.origin[2] == doctest::Approx(1.5f));
    CHECK(count(p, "overworld/ash_heap") == 0);
}

TEST_CASE("each clump of tall flowers sways as late as the game's metatile of it") {
    auto g = grid_of(4, 4);
    for (const auto& [addr, name] : bpee().data.tileset_names) {
        if (name == "gTileset_General") g.primary_tileset = addr;
        if (name == "gTileset_Mauville") g.secondary_tileset = addr;
    }
    auto at = [&](int x, int y) -> decltype(auto) {
        return g.blocks[static_cast<size_t>(y + g.offset) * g.width + x + g.offset];
    };
    // Verdanturf's (7, 6), (4, 13) and (5, 14) (map.bin), and one of Route 117's pink ones
    at(0, 1) = 0x211, at(1, 1) = 0x214, at(2, 1) = 0x215, at(3, 2) = 0x20b;
    WorldPlan p = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP");
    const auto* yellow = p.batch("overworld/tall_flowers_yellow");
    const auto* pink = p.batch("overworld/tall_flowers_pink");
    REQUIRE(yellow);
    REQUIRE(pink);
    CHECK(yellow->sway);
    CHECK(yellow->later == std::vector{1, 4, 5});
    CHECK(pink->later == std::vector{3});
    CHECK(pink->later_of(0) == 3);
    for (const auto& b : p.batches)
        if (&b != yellow && &b != pink) CHECK_FALSE(b.sway);
}

TEST_CASE("cave mouths replace only their own door and stand on the walkable warp tile") {
    // Route105 and Route115 map.json warp_events, and the entrance metatiles
    // from their layouts. A shop door can share the very same behaviour.
    struct Entrance {
        const char* map;
        int x, y, tile;
        const char* secondary;
        const char* model;
    };
    for (auto e : {Entrance{"ROUTE105", 9, 20, 0x0a7, "gTileset_Dewford", "overworld/cave_entrance#rock"},
                   Entrance{"ROUTE114", 8, 63, 0x261, "gTileset_Fallarbor", "overworld/cave_entrance#ash"},
                   Entrance{"ROUTE115", 27, 37, 0x261, "gTileset_Fallarbor", "overworld/cave_entrance#ash"}}) {
        CAPTURE(e.map);
        const auto* map = bpee().heights.map(e.map);
        REQUIRE(map);
        auto g = grid_of(map->width, map->height);
        for (const auto& [addr, name] : bpee().data.tileset_names) {
            if (name == "gTileset_General") g.primary_tileset = addr;
            if (name == e.secondary) g.secondary_tileset = addr;
        }
        auto i = static_cast<size_t>(e.y + g.offset) * g.width + e.x + g.offset;
        g.blocks[i] = e.tile;
        g.blocks[i + 3] = 0x061;   // the Pokémon Center's door
        g.behaviors[i] = g.behaviors[i + 3] = static_cast<uint8_t>(bpee().data.behavior("MB_NON_ANIMATED_DOOR"));
        auto plan = gba3d::plan_world(g, bpee(), e.map);
        REQUIRE(count(plan, e.model) == 1);
        CHECK(plan.batch(e.model)->xf.front() == Xform::translate(e.x + 0.5f, plan.ground.at(g, e.x, e.y), e.y + 0.5f));
        const auto& tile = plan.terrain_input.at(e.x - plan.terrain_input.x0, e.y - plan.terrain_input.y0);
        CHECK(tile.surface == Surface::Recess);
        CHECK(tile.stone_ground == (e.tile == 0x261));
        REQUIRE(count(plan, "door") == 1);
        CHECK(plan.batch("door")->xf.front().origin[0] == e.x + 3.5f);
    }
}

TEST_CASE("a secret base in a cliff is cut into the terrain, lower than a cave's mouth when it is open") {
    // sSecretBaseEntranceMetatiles in secret_base.c: the closed metatiles and the open ones
    // Route 120's map.json has a place for a base at (28, 62).
    const int x = 28, y = 62;
    const auto* map = bpee().heights.map("ROUTE120");
    REQUIRE(map);
    auto g = grid_of(map->width, map->height);
    for (const auto& [addr, name] : bpee().data.tileset_names) {
        if (name == "gTileset_General") g.primary_tileset = addr;
        if (name == "gTileset_Fallarbor") g.secondary_tileset = addr;
    }
    using emerald::Opening;
    for (auto [metatile, opening] : {std::pair{0x1a0, Opening::Niche},
                                     {0x1a8, Opening::Niche},
                                     {0x1b0, Opening::Niche},
                                     {0x208, Opening::Niche},
                                     {0x1a1, Opening::Burrow},
                                     {0x1a9, Opening::Burrow},
                                     {0x1b1, Opening::Burrow},
                                     {0x210, Opening::Burrow}}) {
        CAPTURE(metatile);
        auto i = static_cast<size_t>(y + g.offset) * g.width + x + g.offset;
        g.blocks[i] = static_cast<uint16_t>(metatile | 1 << 10);   // blocked
        auto plan = gba3d::plan_world(g, bpee(), "ROUTE120");
        const auto& tile = plan.terrain_input.at(x - plan.terrain_input.x0, y - plan.terrain_input.y0);
        CHECK((tile.surface == Surface::Slope || tile.surface == Surface::Bank));   // rock, by the lake
        CHECK(tile.opening == opening);
        for (const char* model :
             {"identified", "blocked", "overworld/cave_entrance#rock", "overworld/cave_entrance#ash"})
            CHECK(count(plan, model) == 0);
    }
}

TEST_CASE("the way into a wood is a door to the game, but there is no door to draw") {
    // Route 104's openings into Petalburg Woods: shaded grass between the trees
    auto g = grid_of(8, 8);
    for (const auto& [addr, name] : bpee().data.tileset_names) {
        if (name == "gTileset_General") g.primary_tileset = addr;
        if (name == "gTileset_Rustboro") g.secondary_tileset = addr;
    }
    auto i = static_cast<size_t>(4 + g.offset) * g.width + 4 + g.offset;
    g.behaviors[i] = static_cast<uint8_t>(bpee().data.behavior("MB_NON_ANIMATED_DOOR"));
    g.blocks[i] = 0x262;   // the flower shop's door
    CHECK(count(gba3d::plan_world(g, bpee(), "NO_SUCH_MAP"), "door") == 1);
    g.blocks[i] = 0x30f;
    CHECK(count(gba3d::plan_world(g, bpee(), "NO_SUCH_MAP"), "door") == 0);
}

TEST_CASE("a blocked interior of a sea formation keeps its level shelf") {
    const auto* map = bpee().heights.map("ROUTE134");
    REQUIRE(map);
    auto grid = grid_of(map->width, map->height, bpee().data.behavior("MB_SHALLOW_WATER"));
    for (int y = 9; y <= 11; ++y)
        for (int x = 28; x <= 31; ++x) {
            if (!bpee().heights.rock_at("ROUTE134", x, y)) continue;
            grid.blocks[size_t(y + grid.offset) * grid.width + x + grid.offset] |= 1 << gen3::GridCollisionShift;
        }
    auto plan = gba3d::plan_world(grid, bpee(), "ROUTE134");
    const auto& in = plan.terrain_input;
    const auto& shelf = in.at(29 - in.x0, 10 - in.y0);
    REQUIRE(shelf.surface == Surface::Shelf);
    CHECK(in.at(28 - in.x0, 10 - in.y0).surface == Surface::Outcrop);
    const auto& xyz = plan.terrain_mesh->positions;
    int samples = 0;
    for (size_t i = 0; i < xyz.size(); i += 3) {
        if (xyz[i] <= 29 || xyz[i] >= 30 || xyz[i + 2] <= 10 || xyz[i + 2] >= 11) continue;
        CHECK(xyz[i + 1] == shelf.height);
        ++samples;
    }
    CHECK(samples > 1);
}

TEST_CASE("a rock keeps the depth of its water when the shoreline mesh is reused") {
    const auto* map = bpee().heights.map("ROUTE134");
    REQUIRE(map);
    auto grid = grid_of(map->width, map->height, bpee().data.behavior("MB_WESTWARD_CURRENT"));
    // A blocked corner of an outcrop. Both behaviours are non-surfable,
    // so only the water depth changes in the shoreline cache key.
    int x = 29 + grid.offset, y = 12 + grid.offset;
    auto i = size_t(y) * grid.width + x;
    grid.blocks[i] = 0x15e | (1 << gen3::GridCollisionShift);
    grid.behaviors[i] = 0;
    auto deep = gba3d::plan_world(grid, bpee(), "ROUTE134");
    grid.behaviors[i] = static_cast<uint8_t>(bpee().data.behavior("MB_SHALLOW_WATER"));
    auto shallow = gba3d::plan_world(grid, bpee(), "ROUTE134", {}, &deep);
    REQUIRE(shallow.terrain_mesh);
    CHECK(shallow.terrain_mesh == deep.terrain_mesh);
    CHECK(shallow.shore_input != deep.shore_input);
    constexpr int s = gba3d::Shoreline::Samples;
    auto k = 2 * (size_t(y * s + s / 2) * shallow.shore_width + x * s + s / 2);
    REQUIRE(k + 1 < shallow.shore.size());
    CHECK(shallow.shore[k] == deep.shore[k]);
    CHECK(shallow.shore[k + 1] < deep.shore[k + 1]);
    CHECK(shallow.shore[k + 1] / 255.f * gba3d::Shoreline::Reach <= gba3d::Shoreline::ShallowDepth + 0.02f);
}

TEST_CASE("the Rustboro waterfront is stone down to the sea beneath both grass and paving") {
    const auto* map = bpee().heights.map("RUSTBORO_CITY");
    REQUIRE(map);
    auto g = grid_of(map->width, map->height);
    for (int y = 8; y <= 17; ++y) {
        auto i = static_cast<size_t>(y + g.offset) * g.width + 5 + g.offset;
        g.blocks[i] = 0x17a | (1 << gen3::GridCollisionShift);
        g.behaviors[i - 1] = static_cast<uint8_t>(bpee().data.behavior("MB_OCEAN_WATER"));
    }
    // The shore steps west beside the grass at (5,18).
    for (int y = 18; y <= 20; ++y) {
        auto i = static_cast<size_t>(y + g.offset) * g.width + 4 + g.offset;
        g.blocks[i] = (y == 18 ? 0x175 : 0x17a) | (1 << gen3::GridCollisionShift);
        g.behaviors[i - 1] = static_cast<uint8_t>(bpee().data.behavior("MB_OCEAN_WATER"));
    }
    auto p = gba3d::plan_world(g, bpee(), "RUSTBORO_CITY");
    const auto& in = p.terrain_input;
    // The shoulder curves into the diagonal water tile, leaving its centre surfable.
    const auto& mesh = *p.terrain_mesh;
    bool submerged = false, shoulder = false;
    for (size_t i = 0; i < mesh.positions.size(); i += 3) {
        float x = mesh.positions[i], h = mesh.positions[i + 1], z = mesh.positions[i + 2];
        if (std::hypot(x - 4.5f, z - 17.5f) < 0.05f) submerged = h < -0.05f;
        if (x > 4.6f && x < 4.8f && z > 17.6f && z < 17.8f) shoulder = h > 0 && h < 1;
    }
    CHECK(submerged);
    CHECK(shoulder);
    for (int y : {9, 14}) {
        const auto& face = in.at(5 - in.x0, y - in.y0);
        CHECK(face.surface == Surface::Bank);
        CHECK(face.meets == Foot::WetStone);
        constexpr int s = gba3d::Shoreline::Samples;
        auto row = static_cast<size_t>((y + g.offset) * s + s / 2);
        auto pixel = row * p.shore_width + (5 + g.offset) * s - 1;
        CHECK(p.shore.at(2 * pixel) / 255.f * (gba3d::Shoreline::Reach + gba3d::Shoreline::Inland) >
              gba3d::Shoreline::Inland);
    }
}

TEST_CASE("a submerged corner and a dry cliff continue across the same diagonal water tile") {
    const auto* map = bpee().heights.map("ROUTE115");
    REQUIRE(map);
    auto g = grid_of(map->width, map->height);
    // Route115/map.bin: ocean to the northwest of the grassy lip,
    // a west face to its north and a wet rock corner to its west.
    auto nw = static_cast<size_t>(75 + g.offset) * g.width + 11 + g.offset;
    g.behaviors[nw] = static_cast<uint8_t>(bpee().data.behavior("MB_OCEAN_WATER"));
    g.blocks[nw + 1] = 0x17a | (1 << gen3::GridCollisionShift);
    g.blocks[nw + g.width] = 0x172 | (1 << gen3::GridCollisionShift);
    g.blocks[nw + g.width + 1] = 0x0d3;
    auto plan = gba3d::plan_world(g, bpee(), "ROUTE115");
    const auto& in = plan.terrain_input;
    const auto& sea = in.at(11 - in.x0, 75 - in.y0);
    CHECK(sea.surface == Surface::Shoulder);
    CHECK(in.at(11 - in.x0, 76 - in.y0).meets == Foot::Water);
    CHECK(in.at(12 - in.x0, 75 - in.y0).meets == Foot::WetStone);
}

TEST_CASE("Island Cave's beach continues along both rock faces up to the water corners") {
    const auto* map = bpee().heights.map("ROUTE105");
    REQUIRE(map);
    auto g = grid_of(map->width, map->height, bpee().data.behavior("MB_OCEAN_WATER"));
    for (int y = 17; y <= 21; ++y)
        for (int x = 7; x <= 11; ++x) {
            auto i = static_cast<size_t>(y + g.offset) * g.width + x + g.offset;
            if (y < 21) g.blocks[i] |= 1 << gen3::GridCollisionShift;
            if ((y == 17 && x == 9) || (y == 18 && x != 7 && x != 11) || y > 18)
                g.behaviors[i] = static_cast<uint8_t>(bpee().data.behavior(y == 21 ? "MB_SAND" : "MB_NORMAL"));
        }
    auto p = gba3d::plan_world(g, bpee(), "ROUTE105");
    // Check inside the wet corners, one mesh step back from the beach.
    // The outer edges alone miss a thin shelf of stone above the water.
    for (float edge : {7.f, 12.f}) {
        const auto& xyz = p.terrain_mesh->positions;
        bool sampled = false, joined = false;
        for (size_t i = 0; i < xyz.size(); i += 3) {
            float inset = std::abs(xyz[i] - edge);
            if (inset < 0.1f || inset > 0.24f) continue;
            if (xyz[i + 2] == 19.f) {
                // Curved edges subdivide the seabed as well as the bank.
                if (xyz[i] < 7 || xyz[i] > 12) {
                    CHECK(xyz[i + 1] < 0.f);
                } else {
                    CHECK(xyz[i + 1] == 0.f);
                    joined = true;
                }
            }
            if (xyz[i + 2] < 18.75f || xyz[i + 2] > 18.95f) continue;
            CHECK(xyz[i + 1] < 0);
            sampled = true;
        }
        CHECK(sampled);
        CHECK(joined);
    }
    // The water shader filters across the wet/dry seam. Both texels
    // above each sandy shoulder must carry the sand colour and coverage.
    const auto& terrain = p.terrain_input;
    for (int qx : {13, 14, 23, 24}) {
        auto wet = static_cast<size_t>(37 - 2 * terrain.y0) * 2 * terrain.width + qx - 2 * terrain.x0;
        auto beach = wet + 2 * terrain.width;
        CHECK(p.shore_coverage[4 * wet + 1] > 0);
        for (size_t channel = 0; channel < 3; ++channel)
            CHECK(p.shore_rgba[4 * wet + channel] == p.shore_rgba[4 * beach + channel]);
    }
    // Both sides of the entrance meet the beach with the same colour and sand coverage.
    const auto& in = p.terrain_input;
    for (int x : {7, 8, 10, 11})
        for (int q : {0, 1}) {
            auto beach = static_cast<size_t>(2 * (21 - in.y0)) * 2 * in.width + 2 * (x - in.x0) + q;
            auto foot = beach - 2 * in.width;
            CHECK(p.ground_coverage[4 * beach + 1] > 0);
            CHECK(in.ground[foot] == in.ground[beach]);
            CHECK(p.ground_coverage[4 * foot + 1] == p.ground_coverage[4 * beach + 1]);
        }
    auto on_beach = [&](int x, int y) {
        using gba3d::Shoreline;

        float value = p.shore.at(2 * (static_cast<size_t>(y) * p.shore_width + x)) / 255.f;
        return value * (Shoreline::Reach + Shoreline::Inland) < Shoreline::Inland;
    };
    // One sample beyond each face, in the neighbouring surfable tile.
    constexpr int s = gba3d::Shoreline::Samples;
    auto centre = [&](int tile) { return (tile + g.offset) * s + s / 2; };
    CHECK_FALSE(on_beach(centre(9), (17 + g.offset) * s - 1));
    for (int x : {(7 + g.offset) * s - 1, (12 + g.offset) * s + 1}) {
        CHECK_FALSE(on_beach(x, centre(18)));
        CHECK(on_beach(x, centre(19)));
        CHECK(on_beach(x, centre(20)));
        CHECK(on_beach(x, centre(21)));
    }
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
    CHECK(p.ground_rgba.size() == 4 * 4 * tin.tiles.size());
    CHECK(p.ground_coverage.size() == 4 * 4 * tin.tiles.size());
    CHECK(p.shaded);
    CHECK(p.shade.width == tin.width * gba3d::GroundShade::Samples);
    // the heights are the solved ones, in half-steps of HalfStep
    auto solved = bpee().heights.at("LITTLEROOT_TOWN", 5, 5);
    REQUIRE(solved);
    CHECK(p.ground.at(g, 5, 5) == *solved * gba3d::HalfStep);
    // a map whose size isn't the solved layout's doesn't use them
    CHECK_FALSE(gba3d::plan_world(grid_of(21, 20), bpee(), "LITTLEROOT_TOWN").terrain);
}

TEST_CASE("Oldale's path ends in the line its tiles draw, also beside its sign") {
    auto g = grid_of(20, 20);
    WorldPlan p = gba3d::plan_world(g, bpee(), "OLDALE_TOWN");
    const auto& tin = p.terrain_input;
    const auto& e = p.ground_edges;
    REQUIRE(e.width == tin.width * gba3d::GroundEdges::Samples);
    auto cls = [](const char* name) {
        const auto& all = bpee().heights.ground_classes;
        for (size_t i = 0; i < all.size(); i++)
            if (all[i].name == name) return static_cast<int>(i);
        return -1;
    };
    /// The ground at a point of the map, in tiles.
    auto at = [&](float x, float y) {
        auto tx = static_cast<size_t>((x - tin.x0) * gba3d::GroundEdges::Samples);
        auto ty = static_cast<size_t>((y - tin.y0) * gba3d::GroundEdges::Samples);
        const uint8_t* t = &e.texels[4 * (ty * e.width + tx)];
        REQUIRE(t[3] != gba3d::GroundEdges::Blended);
        return static_cast<int>(t[2] > 127 ? t[0] : t[1]);
    };
    // General 0x1d0, the path's north-west corner, at (9, 0) (data/layouts/OldaleTown/map.bin)
    CHECK(at(9.05f, 0.05f) == cls("grass"));
    CHECK(at(9.5f, 0.5f) == cls("grass.path"));
    // the sign at (11, 9) stands on the lawn in the middle of the path, whose edge (0x1d8, at
    // (12, 9)) starts a pixel or two into the next tile
    CHECK(at(11.95f, 9.5f) == cls("grass"));
    CHECK(at(12.3f, 9.5f) == cls("grass.path"));
    // nothing changed: nothing worked out again gives anything else
    WorldPlan again = gba3d::plan_world(g, bpee(), "OLDALE_TOWN", {}, &p);
    CHECK(again.ground_edges.texels == e.texels);
}

TEST_CASE("placing a sign leaves the terrain beneath it unchanged") {
    const auto* map = bpee().heights.map("ROUTE104");
    REQUIRE(map);
    auto g = grid_of(map->width, map->height);
    for (const auto& [addr, name] : bpee().data.tileset_names)
        if (name == "gTileset_General") g.primary_tileset = addr;
    auto bare = gba3d::plan_world(g, bpee(), "ROUTE104");
    // Route104/map.json, RouteSignPetalburg, and its layout block.
    g.blocks[static_cast<size_t>(66 + g.offset) * g.width + 27 + g.offset] = 0x403;
    auto placed = gba3d::plan_world(g, bpee(), "ROUTE104");
    CHECK(count(placed, "overworld/sign") == 1);
    CHECK(placed.terrain_input == bare.terrain_input);
}

TEST_CASE("a walkable stone shelf and its blocked cliff keep the same material") {
    const auto* map = bpee().heights.map("ROUTE116");
    REQUIRE(map);
    auto g = grid_of(map->width, map->height);
    // Route116/map.bin, immediately above the stairs at (53,8).
    size_t i = static_cast<size_t>(6 + g.offset) * g.width + 53 + g.offset;
    g.blocks[i] = 0x047c;
    g.blocks[i + g.width] = 0x5071;
    auto plan = gba3d::plan_world(g, bpee(), "ROUTE116");
    const auto& in = plan.terrain_input;
    const auto& cliff = in.at(53 - in.x0, 6 - in.y0);
    const auto& shelf = in.at(53 - in.x0, 7 - in.y0);
    CHECK(cliff.role == SurfaceRole::Face);
    CHECK(cliff.surface == Surface::Slope);
    CHECK(shelf.surface == Surface::Floor);
    CHECK(cliff.stone_ground);
    CHECK(shelf.stone_ground);
}

TEST_CASE("the plan says where a berry bed lies, also on a ledge's tiles") {
    const auto* map = bpee().heights.map("ROUTE114");
    REQUIRE(map);
    auto g = grid_of(map->width, map->height);
    for (const auto& [addr, name] : bpee().data.tileset_names)
        if (name == "gTileset_General") g.primary_tileset = addr;
        else if (name == "gTileset_Fallarbor") g.secondary_tileset = addr;
    // Route114/map.bin from (30, 42): the bed's west column is on the tiles of a ledge dropping west
    constexpr int blocks[][3] = {{0x73f, 0x3104, 0x3105},
                                 {0x72c, 0x350c, 0x310d},
                                 {0x72c, 0x350c, 0x310d},
                                 {0x72c, 0x350c, 0x310d},
                                 {0x734, 0x3114, 0x3115}};
    for (int j = 0; j < 5; ++j)
        for (int i = 0; i < 3; ++i) {
            const size_t at = static_cast<size_t>(42 + j + g.offset) * g.width + 30 + i + g.offset;
            g.blocks[at] = blocks[j][i];
            if (i == 0) g.behaviors[at] = static_cast<uint8_t>(bpee().data.behavior("MB_JUMP_WEST"));
        }
    const WorldPlan p = gba3d::plan_world(g, bpee(), "ROUTE114");
    const auto& tin = p.terrain_input;
    REQUIRE(p.lying.size() == tin.tiles.size());
    for (int y = 41; y <= 47; ++y)
        for (int x = 29; x <= 33; ++x) {
            CAPTURE(x);
            CAPTURE(y);
            const bool bed = x >= 30 && x <= 32 && y >= 42 && y <= 46;
            const float lying = p.lying[static_cast<size_t>(y - tin.y0) * tin.width + (x - tin.x0)];
            const float height = *bpee().heights.at("ROUTE114", x, y) * gba3d::HalfStep;
            CHECK(lying == (bed ? doctest::Approx(WorldPlan::LyingBase + height) : doctest::Approx(0)));
        }
}

TEST_CASE("a boulder beside a ridge sits on the level ground around its footprint") {
    const auto* map = bpee().heights.map("ROUTE114");
    REQUIRE(map);
    auto g = grid_of(map->width, map->height);
    for (const auto& [addr, name] : bpee().data.tileset_names)
        if (name == "gTileset_Fallarbor") g.secondary_tileset = addr;
    // Route114/map.bin, the boulder at (26,63) between the high western
    // shelf and the lower path touching its east and south edges.
    constexpr int blocks[][4] = {{0x63c, 0x633, 0x655, 0x5241},
                                 {0x655, 0x653, 0x654, 0x5241},
                                 {0x63d, 0x65b, 0x65c, 0x5241},
                                 {0x7234, 0x63d, 0x5241, 0x5241}};
    for (int j = 0; j < 4; ++j)
        for (int i = 0; i < 4; ++i)
            g.blocks[static_cast<size_t>(62 + j + g.offset) * g.width + 25 + i + g.offset] = blocks[j][i];
    auto plan = gba3d::plan_world(g, bpee(), "ROUTE114");
    const auto& in = plan.terrain_input;
    for (int y : {63, 64})
        for (int x : {26, 27}) {
            const auto& tile = in.at(x - in.x0, y - in.y0);
            REQUIRE(tile.surface == Surface::Boulder);
            CHECK(tile.height == in.at(28 - in.x0, y - in.y0).height);
        }
}

TEST_CASE("the ash plateau keeps its stone across the ridges and the Route 114 connection") {
    const auto* map = bpee().heights.map("ROUTE115");
    REQUIRE(map);
    auto p = gba3d::plan_world(grid_of(map->width, map->height), bpee(), "ROUTE115");
    const auto& in = p.terrain_input;
    auto stone = [&](int x, int y) { return in.at(x - in.x0, y - in.y0).stone_ground; };
    // Route115/map.bin: the 0x241 floor, an isolated 0x264 cliff above
    // Meteor Falls, and the 0x253 corner of a four-tile boulder.
    CHECK(stone(26, 44));
    CHECK(stone(29, 36));
    CHECK(stone(29, 40));
    CHECK(stone(39, 30));
    CHECK(stone(40, 30)); // Route 114 at (0,70)
    CHECK_FALSE(stone(26, 49)); // lawn below the stairs
    CHECK_FALSE(stone(1, 21)); // offshore rock
}

TEST_CASE("Island Cave draws water below its blocked corner and leaves the beach dry") {
    const auto* map = bpee().heights.map("ROUTE105");
    REQUIRE(map);
    auto g = grid_of(map->width, map->height);
    auto cell = [&](int x, int y) { return static_cast<size_t>(y + g.offset) * g.width + x + g.offset; };
    g.blocks[cell(8, 17)] = 0x172 | (1 << gen3::GridCollisionShift);
    g.blocks[cell(8, 18)] = 0x341 | (1 << gen3::GridCollisionShift);
    g.behaviors[cell(8, 17)] = static_cast<uint8_t>(bpee().data.behavior("MB_OCEAN_WATER"));
    auto p = gba3d::plan_world(g, bpee(), "ROUTE105");
    const auto& in = p.terrain_input;
    const auto& corner = in.at(8 - in.x0, 17 - in.y0);
    REQUIRE(corner.surface == Surface::Bank);
    CHECK(corner.meets == Foot::Water);
    CHECK(corner.foot < corner.height);
    const auto& shoulder = in.at(8 - in.x0, 18 - in.y0);
    CHECK(shoulder.surface == Surface::Bank);
    CHECK(shoulder.foot == corner.foot);
    CHECK_FALSE(shoulder.waterline());
    CHECK(in.at(9 - in.x0, 21 - in.y0).surface != Surface::Bank);
    REQUIRE(count(p, "water") == 1);
    CHECK(p.batch("water")->xf.front().origin[1] == doctest::Approx(corner.foot - 0.05f));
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

TEST_CASE("a dock is water under a deck of planks, people stand on it and the sea lies below") {
    // a sea (elevation 1) with a dock three tiles long (Route 104's planks, Rustboro 0x26d and
    // its tip 0x33d, half a tile of them, at elevation 3), as the game draws it: walkable ground the 3D view draws as a bridge
    const Data& d = bpee().data;
    int sea = d.behavior("MB_OCEAN_WATER");
    auto g = grid_of(6, 5, sea);
    for (const auto& [addr, name] : d.tileset_names) {
        if (name == "gTileset_General") g.primary_tileset = addr;
        if (name == "gTileset_Rustboro") g.secondary_tileset = addr;
    }
    REQUIRE(g.secondary_tileset != 0);
    for (auto& b : g.blocks) b = static_cast<uint16_t>(0x170 | 1 << 12);
    auto cell = [&](int x, int y) { return static_cast<size_t>(y + gen3::MapOffset) * g.width + x + gen3::MapOffset; };
    for (int x = 1; x <= 3; x++) {
        g.blocks[cell(x, 2)] = static_cast<uint16_t>((x == 1 ? 0x33d : 0x26d) | 3 << 12);
        g.behaviors[cell(x, 2)] = static_cast<uint8_t>(d.behavior("MB_NORMAL"));
    }
    WorldPlan p = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP");
    const float deck = p.ground.at(g, 2, 2), sea_level = p.ground.at(g, 2, 3);
    REQUIRE(deck > sea_level);
    // every tile is water, the dock's at the sea's level
    CHECK(count(p, "water") == g.blocks.size());
    CHECK(count(p, "floor") == 0);
    for (const Xform& w : p.batch("water")->xf) CHECK(w.origin[1] == doctest::Approx(sea_level - 0.054f));
    // a tile of planks each, at the deck's height, across the dock's run (east to west): not
    // turned. The sides are open along all of it (n, s), and the ends west and east
    for (const char* mesh :
         {"overworld/bridge#planks_half_nsw", "overworld/bridge#planks_ns", "overworld/bridge#planks_nes"}) {
        CAPTURE(mesh);
        const auto* b = p.batch(mesh);
        REQUIRE(b);
        REQUIRE(b->xf.size() == 1);
        CHECK(b->xf[0].origin[1] == doctest::Approx(deck));
        CHECK(b->xf[0].basis[0][0] == doctest::Approx(1));
    }
    CHECK(count(p, "overworld/bridge#straight") == 0); // no pieces besides the planks
    // where the posts meet the water: on the sea's surface
    const auto* ripples = p.batch("overworld/bridge#ripples_ns");
    REQUIRE(ripples);
    CHECK(ripples->xf[0].origin[1] == doctest::Approx(sea_level));
    // people stand on the planks
    const float stand = bpee().objects.type("bridge")->stand_height;
    CHECK(stand > 0);
    for (int x = 1; x <= 3; x++) CHECK(p.stand_heights.at({x, 2}) == stand);
}

TEST_CASE("a waterfall is a sheet on the water, and who surfs it is as high as the sheet") {
    const Data& d = bpee().data;
    const auto sea = d.behavior("MB_OCEAN_WATER"), fall = d.behavior("MB_WATERFALL");
    auto g = grid_of(5, 7, sea);
    for (const auto& [addr, name] : d.tileset_names) {
        if (name == "gTileset_General") g.primary_tileset = addr;
        if (name == "gTileset_EverGrande") g.secondary_tileset = addr;
    }
    for (auto& b : g.blocks) b = static_cast<uint16_t>(0x170 | 1 << gen3::GridElevationShift);
    // as in EverGrandeCity/map.bin: the brink with its ends, the fall and the foam at its foot
    const int brink[3] = {0x0bb, 0x0b3, 0x0bc}, column[4] = {0, 0x0b9, 0x0b9, 0x0c1};
    for (int y = 0; y < 4; y++)
        for (int x = 1; x <= 3; x++) {
            const auto at = static_cast<size_t>(y + 2 + g.offset) * g.width + x + g.offset;
            g.blocks[at] = static_cast<uint16_t>((y ? column[y] : brink[x - 1]) | 1 << gen3::GridElevationShift);
            if (y < 3) g.behaviors[at] = static_cast<uint8_t>(fall);
        }
    WorldPlan p = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP");
    CHECK(count(p, "overworld/waterfall#brink_w") == 1);
    CHECK(count(p, "overworld/waterfall#brink") == 1);
    CHECK(count(p, "overworld/waterfall#brink_e") == 1);
    CHECK(count(p, "overworld/waterfall#sheet") == 6);
    CHECK(count(p, "overworld/waterfall#foam") == 3);
    CHECK(count(p, "blocked") + count(p, "identified") == 0);
    const float stand = bpee().objects.type("waterfall")->stand_height;
    CHECK(stand > 0);
    CHECK(p.falls.size() == 9);
    for (int y = 2; y <= 4; y++) {
        CHECK(p.falls.contains({2, y}));
        CHECK(p.stand_heights.at({2, y}) == stand);
    }
    CHECK(!p.falls.contains({2, 5})); // the foam is level water
}

TEST_CASE("Pacifidlog's rafts float on the sea, with a house on them and logs between them") {
    const Data& d = bpee().data;
    auto g = grid_of(9, 9, d.behavior("MB_OCEAN_WATER"));
    for (const auto& [addr, name] : d.tileset_names) {
        if (name == "gTileset_General") g.primary_tileset = addr;
        if (name == "gTileset_Pacifidlog") g.secondary_tileset = addr;
    }
    for (auto& b : g.blocks) b = static_cast<uint16_t>(0x170 | 1 << gen3::GridElevationShift);
    // PacifidlogTown/map.bin, x 1 to 5 of y 21 to 25: a raft with its house, the steps and a log
    const int raft[6][5] = {{0x210, 0x211, 0x212, 0x213, 0x214}, {0x218, 0x219, 0x21a, 0x21b, 0x21c},
                            {0x220, 0x221, 0x221, 0x221, 0x224}, {0x228, 0x229, 0x22a, 0x229, 0x22c},
                            {0x170, 0x170, 0x25a, 0x170, 0x170}, {0x170, 0x170, 0x262, 0x170, 0x170}};
    for (int y = 0; y < 6; y++)
        for (int x = 0; x < 5; x++) {
            const auto at = static_cast<size_t>(y + 1 + g.offset) * g.width + x + 1 + g.offset;
            const bool house = y < 2 && x > 0 && x < 4, water = y >= 3 && x != 2;
            g.blocks[at] = static_cast<uint16_t>(raft[y][x] | (water ? 1 : 3) << gen3::GridElevationShift |
                                                 (house ? 1 << gen3::GridCollisionShift : 0));
            if (!water) g.behaviors[at] = static_cast<uint8_t>(d.behavior("MB_NORMAL"));
        }
    WorldPlan p = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP");
    CHECK(count(p, "water") == g.blocks.size());
    CHECK(count(p, "blocked") + count(p, "identified") + count(p, "door") == 0);
    const float stand = bpee().objects.type("raft")->stand_height;
    // a piece per tile, by the edges where the raft stops, never turned; also under the house
    for (const char* mesh : {"reeds_nw", "reeds_ne", "reeds_w", "reeds_e", "reeds_sw", "reeds_es"}) {
        CAPTURE(mesh);
        const auto* b = p.batch(std::string("overworld/raft#") + mesh);
        REQUIRE(b);
        CHECK(b->xf.size() == 1);
        CHECK(b->xf[0].basis[0][0] == doctest::Approx(1));
    }
    CHECK(count(p, "overworld/raft#reeds_n") == 3);
    CHECK(count(p, "overworld/raft#reeds") == 3);
    CHECK(count(p, "overworld/raft#reeds_s") == 3);
    // people stand on it, and the house stands as high as they do
    CHECK(stand > 0);
    CHECK(p.stand_heights.at({3, 3}) == stand);
    REQUIRE(p.scenes.size() == 1);
    CHECK(p.scenes[0].name == "overworld/pacifidlog_house");
    CHECK(p.scenes[0].xf.origin[1] == doctest::Approx(p.ground.at(g, 3, 2) + stand));
    // the steps lie between the raft and the logs
    const float steps = p.stand_heights.at({3, 4});
    CHECK(steps < stand);
    CHECK(steps > p.stand_heights.at({3, 5}));
    CHECK(p.stand_heights.at({3, 5}) == p.stand_heights.at({3, 6}));
    // the logs, which the game had sunk (0x25a, 0x262), are one thing that floats, for the view to move
    REQUIRE(p.floats.size() == 1);
    const auto& f = p.floats[0];
    CHECK(f.model == "overworld/floating_logs");
    CHECK(std::tuple(f.body.x, f.body.y, f.body.width, f.body.height) == std::tuple(3, 5, 1, 2));
    // lying still, a log's top is at its rest height in the middle of its two tiles
    const auto still = gba3d::float_parts(f, 0, {f.body.rest, 0});
    CHECK(still.log.origin[0] == doctest::Approx(3.5f + f.body.buoyancy.offsets[0]));
    CHECK(still.log.origin[1] == doctest::Approx(f.surface + f.body.rest));
    CHECK(still.log.origin[2] == doctest::Approx(6));
    CHECK(still.foam.origin[1] == doctest::Approx(f.surface));
    CHECK(still.foam.basis[0][0] == doctest::Approx(1));
    CHECK(still.deep.origin[1] < f.surface - 0.03f); // out of sight
    // sunk, its foam is drawn in and the dark streak is at the surface
    const auto sunk = gba3d::float_parts(f, 0, {-0.06f, 0});
    CHECK(sunk.foam.basis[0][0] < 0.5f);
    CHECK(sunk.deep.origin[1] == doctest::Approx(f.surface));
    // tilted, its south end is the higher one
    const auto tilted = gba3d::float_parts(f, 0, {0, 0.1f});
    CHECK(tilted.log.basis[1][2] == doctest::Approx(0.1f).epsilon(0.02));
}

TEST_CASE("Route 104's dock starts on the cliff, which runs on under its planks") {
    const auto* map = bpee().heights.map("ROUTE104");
    REQUIRE(map);
    auto g = grid_of(map->width, map->height);
    for (const auto& [addr, name] : bpee().data.tileset_names) {
        if (name == "gTileset_General") g.primary_tileset = addr;
        if (name == "gTileset_Rustboro") g.secondary_tileset = addr;
    }
    // Route104/map.bin, x 11 to 14 of y 50 to 53: the dock (elevation 4) and the metatiles round it
    const uint16_t blocks[4][4] = {{0x170 | 1 << 12, 0x170 | 1 << 12, 0x12b | 1 << 12, 0x32f},
                                   {0x33d, 0x26e | 4 << 12, 0x26e | 4 << 12, 0x32e | 4 << 12},
                                   {0x345, 0x26d | 4 << 12, 0x26d | 4 << 12, 0x336 | 4 << 12},
                                   {0x335 | 1 << 12, 0x276 | 1 << 12, 0x276 | 1 << 12, 0x277}};
    const auto sea = static_cast<uint8_t>(bpee().data.behavior("MB_OCEAN_WATER"));
    for (int y = 0; y < 4; y++)
        for (int x = 0; x < 4; x++) {
            size_t at = static_cast<size_t>(50 + y + g.offset) * g.width + 11 + x + g.offset;
            const bool blocked = x == 3 ? y == 0 || y == 3 : x == 0 && (y == 1 || y == 2);
            g.blocks[at] = static_cast<uint16_t>(blocks[y][x] | (blocked ? 1 << gen3::GridCollisionShift : 0));
            if (x < 3 && (y == 0 || y == 3)) g.behaviors[at] = sea;
        }
    auto p = gba3d::plan_world(g, bpee(), "ROUTE104");
    const auto& in = p.terrain_input;
    for (int y = 50; y <= 53; y++) {
        CAPTURE(y);
        const auto& t = in.at(14 - in.x0, y - in.y0);
        CHECK(t.surface == Surface::Bank);
        CHECK(t.role == SurfaceRole::Face);
        CHECK(t.height == in.at(13 - in.x0, y - in.y0).height); // its foot is in the sea
        CHECK(in.at(13 - in.x0, y - in.y0).surface == Surface::Water);
    }
    // people still walk level from the land onto the planks over it
    CHECK(p.ground.at(g, 14, 51) == p.ground.at(g, 15, 51));
    CHECK(p.ground.at(g, 14, 52) == p.ground.at(g, 15, 52));
    // seven planks, as the game draws: half a tile at the tip; no posts through the rock
    for (const char* mesh : {"planks_half_nw", "planks_half_sw", "planks_low_ne", "planks_low_es"})
        CHECK(count(p, (std::string("overworld/bridge#") + mesh).c_str()) == 1);
    for (const char* mesh : {"planks_n", "planks_s"})
        CHECK(count(p, (std::string("overworld/bridge#") + mesh).c_str()) == 2);
    CHECK(count(p, "overworld/bridge#ripples_half_nw") == 1);
    CHECK(count(p, "overworld/bridge#ripples_ne") == 0);
}

TEST_CASE("Route 119's long bridge stands over the path and the river, which carry on under it") {
    const auto* map = bpee().heights.map("ROUTE119");
    REQUIRE(map);
    auto g = grid_of(map->width, map->height);
    for (const auto& [addr, name] : bpee().data.tileset_names) {
        if (name == "gTileset_General") g.primary_tileset = addr;
        if (name == "gTileset_Fortree") g.secondary_tileset = addr;
    }
    // Route119/map.bin, x 21 to 27 of y 83 to 86: the bridge (elevation 4 and, where people
    // pass under it, 15), the river (0x034, and 0x20f shaded) and the path (elevation 3)
    const uint16_t blocks[4][7] = {{0x034, 0x034, 0x034, 0x2bb, 0x00e | 3 << 12, 0x001 | 3 << 12, 0x001 | 3 << 12},
                                   {0x210 | 15 << 12, 0x210 | 15 << 12, 0x210 | 15 << 12, 0x215 | 4 << 12,
                                    0x214 | 4 << 12, 0x213 | 15 << 12, 0x213 | 15 << 12},
                                   {0x218 | 15 << 12, 0x218 | 15 << 12, 0x218 | 15 << 12, 0x21d | 4 << 12,
                                    0x21c | 4 << 12, 0x21b | 15 << 12, 0x21b | 15 << 12},
                                   {0x20f, 0x20f, 0x20f, 0x2c3, 0x244, 0x001 | 3 << 12, 0x001 | 3 << 12}};
    auto cell = [&](int x, int y) { return static_cast<size_t>(y + g.offset) * g.width + x + g.offset; };
    for (int y = 0; y < 4; y++)
        for (int x = 0; x < 7; x++) {
            const bool blocked = blocks[y][x] >> gen3::GridElevationShift == 0;
            g.blocks[cell(21 + x, 83 + y)] =
                static_cast<uint16_t>(blocks[y][x] | (blocked ? 1 << gen3::GridCollisionShift : 0));
        }
    for (int x = 21; x <= 23; x++) {
        g.behaviors[cell(x, 83)] = static_cast<uint8_t>(bpee().data.behavior("MB_OCEAN_WATER"));
        for (int y : {84, 85})
            g.behaviors[cell(x, y)] = static_cast<uint8_t>(bpee().data.behavior("MB_BRIDGE_OVER_OCEAN"));
    }
    WorldPlan p = gba3d::plan_world(g, bpee(), "ROUTE119");
    const float river = p.ground.at(g, 22, 83), path = p.ground.at(g, 26, 83);
    const auto& deck = p.decks.at({26, 84});
    CHECK(deck.height > path);
    CHECK(path > river);
    CHECK(deck.under == 3); // who walks the path; people on the bridge are at 4
    for (int y : {84, 85}) {
        CHECK(p.decks.at({22, y}).height == deck.height);
        CHECK(p.ground.at(g, 22, y) == river);
        CHECK(p.ground.at(g, 26, y) == path);
        const auto& in = p.terrain_input;
        CHECK(in.at(22 - in.x0, y - in.y0).surface == Surface::Water);
        CHECK(in.at(26 - in.x0, y - in.y0).surface != Surface::Water);
    }
    // a tile of logs on each, at the deck's height
    size_t logs = 0;
    for (const auto& b : p.batches)
        if (b.name.starts_with("overworld/log_bridge#"))
            for (const Xform& t : b.xf) {
                logs++;
                CHECK(t.origin[1] == doctest::Approx(deck.height));
            }
    CHECK(logs == 14);
    CHECK(p.stand_heights.at({26, 84}) == bpee().objects.type("bridge.logs")->stand_height);
    // the blocked water has no crate
    CHECK(count(p, "identified") == 0);
    CHECK(count(p, "blocked") == 0);
}

TEST_CASE("Route 110's Cycling Road is a deck two tiles up, with a ramp and a sign on it") {
    const auto* map = bpee().heights.map("ROUTE110");
    REQUIRE(map);
    auto g = grid_of(map->width, map->height);
    for (const auto& [addr, name] : bpee().data.tileset_names) {
        if (name == "gTileset_General") g.primary_tileset = addr;
        if (name == "gTileset_Mauville") g.secondary_tileset = addr;
    }
    auto put = [&](int x, int y, int metatile, int elevation, bool blocked = false) {
        g.blocks[static_cast<size_t>(y + g.offset) * g.width + x + g.offset] = static_cast<uint16_t>(
            metatile | elevation << gen3::GridElevationShift | (blocked ? 1 << gen3::GridCollisionShift : 0));
    };
    // Route110/map.bin: the ramp by the north gate, x 21 and 22 of y 10 to 14
    for (int x : {21, 22}) {
        put(x, 10, 0x2fe, 4);
        put(x, 11, 0x2d4, 4);
        put(x, 12, 0x2d4, 4);
        put(x, 13, 0x2d4, 0);
        put(x, 14, 0x001, 3);
    }
    // and the sign on the wide part, at (9, 51), between 0x2f5 and 0x2f6 and over 0x2fe
    put(8, 51, 0x2f5, 4);
    put(9, 51, 0x003, 0, true);
    put(10, 51, 0x2f6, 4);
    put(9, 52, 0x2fe, 4);
    WorldPlan p = gba3d::plan_world(g, bpee(), "ROUTE110");
    const float land = p.ground.at(g, 21, 14);
    auto deck = [&](int x, int y) { return p.decks.at({x, y}); };
    CHECK(deck(21, 10).height == doctest::Approx(land + 2));
    // three tiles of ramp come down from there to the land, evenly
    float top = land + 2;
    for (int y : {11, 12, 13}) {
        CAPTURE(y);
        const auto d = deck(21, y);
        CHECK(d.rise_x == 0);
        CHECK(d.height - d.rise_y / 2 == doctest::Approx(top).epsilon(0.01));
        top = d.height + d.rise_y / 2;
        CHECK_FALSE(d.under); // nobody passes below it, whatever level they come from
    }
    CHECK(top == doctest::Approx(land).epsilon(0.01));
    // rails at its sides, none at its foot; it slants with the deck
    CHECK(count(p, "overworld/cycling_road#deck_ramp_w") == 3);
    CHECK(count(p, "overworld/cycling_road#deck_ramp_e") == 3);
    CHECK(p.batch("overworld/cycling_road#deck_ramp_w")->xf[0].basis[1][2] == doctest::Approx(deck(21, 11).rise_y));
    CHECK(p.batch("overworld/cycling_road#deck_ramp_w")->xf[0].basis[1][1] == doctest::Approx(1));
    // the sign's tile is part of the deck, and the sign stands on it
    const auto* under_sign = p.batch("overworld/cycling_road#deck_n");
    REQUIRE(under_sign);
    CHECK(under_sign->xf.size() == 1);
    const auto* sign = p.batch("overworld/sign");
    REQUIRE(sign);
    REQUIRE(sign->xf.size() == 1);
    CHECK(sign->xf[0].origin[1] == doctest::Approx(deck(9, 51).height));
}

TEST_CASE("Fortree's tree houses stand on decks two tiles up, over the wood that carries on under them") {
    const auto* map = bpee().heights.map("FORTREE_CITY");
    REQUIRE(map);
    auto g = grid_of(map->width, map->height);
    for (const auto& [addr, name] : bpee().data.tileset_names) {
        if (name == "gTileset_General") g.primary_tileset = addr;
        if (name == "gTileset_Fortree") g.secondary_tileset = addr;
    }
    auto put = [&](int x, int y, int metatile, int elevation, bool blocked = false) {
        g.blocks[static_cast<size_t>(y + g.offset) * g.width + x + g.offset] = static_cast<uint16_t>(
            metatile | elevation << gen3::GridElevationShift | (blocked ? 1 << gen3::GridCollisionShift : 0));
    };
    // FortreeCity/map.bin, x 28 to 34 of y 0 to 6: the last house of the north side in the trees
    // (0x0c6 is one tile of them), the bridge to it, and its ladder
    for (int y = 0; y < 7; y++)
        for (int x = 27; x < 36; x++) put(x, y, 0x0c6, 0, true);
    for (int i = 0; i < 5; i++) put(30 + i, 1, 0x22b + i, 0, true);
    for (int i = 0; i < 5; i++) put(30 + i, 2, 0x233 + i, 0, i != 2);
    const int front[2][5] = {{0x233, 0x23c, 0x23e, 0x23e, 0x237}, {0x23b, 0x23c, 0x23e, 0x23e, 0x237}};
    for (int y : {3, 4})
        for (int i = 0; i < 5; i++) put(30 + i, y, front[y - 3][i], 4);
    put(28, 4, 0x256, 4), put(29, 4, 0x256, 4);
    put(32, 5, 0x245, 0), put(32, 6, 0x24d, 0);
    WorldPlan p = gba3d::plan_world(g, bpee(), "FORTREE_CITY");
    const float land = p.ground.at(g, 32, 7);
    // the platform is one piece a row, the house on it, all at the deck's height
    for (const auto& [mesh, n] : {std::pair{"back", 1}, {"front", 2}, {"house", 1}}) {
        CAPTURE(mesh);
        const auto* b = p.batch(std::string("overworld/treehouse#") + mesh);
        REQUIRE(b);
        CHECK(b->xf.size() == static_cast<size_t>(n));
        CHECK(b->xf[0].origin[1] == doctest::Approx(land + 2));
    }
    for (int x = 28; x <= 34; x++) {
        CAPTURE(x);
        CHECK(p.decks.at({x, 4}).height == doctest::Approx(land + 2));
        CHECK(p.ground.at(g, x, 4) == land);
    }
    // the ladder leads up to it from the land, a tile of height for each of its two
    CHECK(p.decks.at({32, 6}).height == doctest::Approx(land + 0.5));
    CHECK(p.decks.at({32, 5}).height == doctest::Approx(land + 1.5));
    CHECK(p.decks.at({32, 5}).rise_y == doctest::Approx(-1));
    // the trees beside the platform and the bridge stand under them too, but not in the ladder
    std::set<std::pair<int, int>> trees;
    for (const auto& b : p.batches)
        if (b.name.starts_with("overworld/evergreen"))
            for (const Xform& t : b.xf)
                trees.insert({static_cast<int>(std::floor(t.origin[0])), static_cast<int>(std::floor(t.origin[2]))});
    for (int x : {28, 29, 30, 34}) CHECK(trees.contains({x, 4}));
    for (int y : {5, 6}) CHECK_FALSE(trees.contains({32, y}));
    CHECK(count(p, "identified") == 0);
}

TEST_CASE("a bridge's planks turn to lie across a bridge running north to south") {
    // a pond (elevation 3, as Route 104's) and a bridge across it two tiles wide (0x34e, 0x34f)
    const Data& d = bpee().data;
    int pond = d.behavior("MB_POND_WATER");
    auto g = grid_of(4, 6, pond);
    for (const auto& [addr, name] : d.tileset_names) {
        if (name == "gTileset_General") g.primary_tileset = addr;
        if (name == "gTileset_Rustboro") g.secondary_tileset = addr;
    }
    for (auto& b : g.blocks) b = static_cast<uint16_t>(0x170 | 3 << 12);
    for (int y = 0; y < 6; y++)
        for (int x = 1; x <= 2; x++)
            g.blocks[static_cast<size_t>(y + gen3::MapOffset) * g.width + x + gen3::MapOffset] =
                static_cast<uint16_t>((x == 1 ? 0x34e : 0x34f) | 3 << 12);
    WorldPlan p = gba3d::plan_world(g, bpee(), "NO_SUCH_MAP");
    // the water stays the pond's, the deck stands on it
    for (const Xform& w : p.batch("water")->xf) CHECK(w.origin[1] == doctest::Approx(p.ground.at(g, 0, 0) - 0.054f));
    // turned a quarter, west to north: the west side's open edge is the planks' north as
    // modelled, the east side's their south, and the ends at the map's edges their east and west
    auto turned = [&](const char* mesh, size_t n) {
        CAPTURE(mesh);
        const auto* b = p.batch(std::string("overworld/bridge#") + mesh);
        REQUIRE(b);
        CHECK(b->xf.size() == n);
        for (const Xform& x : b->xf) CHECK(std::abs(x.basis[0][0]) == doctest::Approx(0).epsilon(1e-6));
    };
    // and at the pond's own level, low over it: the tiles without posts, and no ripples
    turned("planks_low_n", 4);
    turned("planks_low_s", 4);
    turned("planks_low_ne", 1);
    turned("planks_low_nw", 1);
    turned("planks_low_es", 1);
    turned("planks_low_sw", 1);
    CHECK(count(p, "overworld/bridge#planks_n") == 0);
    CHECK(count(p, "overworld/bridge#ripples_n") == 0);
}

TEST_CASE("Slateport encodes the paving atlas index in each quarter's alpha") {
    auto grid = grid_of(40, 60);
    auto plan = gba3d::plan_world(grid, bpee(), "SLATEPORT_CITY");
    REQUIRE(plan.ground_textures);
    const int margin = grid.offset + gba3d::BorderMargin;
    auto alpha = [&](int x, int y, int quarter) {
        const int row = 2 * (y + margin) + quarter / 2;
        const int col = 2 * (x + margin) + quarter % 2;
        return plan.ground_rgba.at(4 * (row * 2 * plan.terrain_input.width + col) + 3);
    };
    // Shader PIECES starts at 32. Atlas order is tools/cobble_pieces.py's PIECES.
    CHECK(alpha(17, 10, 0) == 37); // metatile 0x208, northwest
    CHECK(alpha(18, 10, 0) == 33); // 0x209, north
    CHECK(alpha(18, 10, 2) == 32); // middle
    CHECK(alpha(19, 39, 1) == 45); // 0x277, seam against the quay
}
