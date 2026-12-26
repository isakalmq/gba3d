// The terrain of every map with solved heights, planned from the real ROM's map data
// (build/emerald.gba or EMERALD_ROM; fails without one): neighbouring tiles must meet.
#include <algorithm>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include "doctest/doctest.h"
#include "game.hpp"
#include "map_grid.hpp"
#include "memory.hpp"
#include "rom.hpp"
#include "terrain_edges.hpp"
#include "world_plan.hpp"

using namespace emerald;

namespace {

/// Checks every Parts-th map with solved heights, from the part-th on.
constexpr size_t Parts = 8;
void check_maps(size_t part) {
    std::ifstream file(test::rom_states::rom(), std::ios::binary);
    RomImage rom(std::vector<uint8_t>(std::istreambuf_iterator<char>(file), {}));
    const Game& game = *Game::find("BPEE");
    GridReader reader(game.data);
    size_t maps = 0, seen = 0;
    for (const auto& [id, name] : game.data.maps) {
        if (!game.heights.map(name) || seen++ % Parts != part) continue;
        auto grid = reader.load(rom, id.first, id.second);
        REQUIRE_MESSAGE(grid, name);
        auto plan = gba3d::plan_world(*grid, game, name);
        REQUIRE_MESSAGE(plan.terrain_mesh, name);
        ++maps;
        for (const auto& gap : test::mesh_gaps(plan.terrain_input, *plan.terrain_mesh))
            FAIL_CHECK(name << " has a hole " << gap.width << " wide at (" << gap.x << ", " << gap.y << ", " << gap.z
                            << ")");
    }
    CHECK(seen == game.heights.maps.size());
    CHECK(maps == (seen + Parts - 1 - part) / Parts);
}

}  // namespace

TEST_SUITE("rom") {
    // in parts, so that tools/run_tests.py can check them side by side
    TEST_CASE("neighbouring tiles meet along every edge of every solved map, part 1") { check_maps(0); }
    TEST_CASE("neighbouring tiles meet along every edge of every solved map, part 2") { check_maps(1); }
    TEST_CASE("neighbouring tiles meet along every edge of every solved map, part 3") { check_maps(2); }
    TEST_CASE("neighbouring tiles meet along every edge of every solved map, part 4") { check_maps(3); }
    TEST_CASE("neighbouring tiles meet along every edge of every solved map, part 5") { check_maps(4); }
    TEST_CASE("neighbouring tiles meet along every edge of every solved map, part 6") { check_maps(5); }
    TEST_CASE("neighbouring tiles meet along every edge of every solved map, part 7") { check_maps(6); }
    TEST_CASE("neighbouring tiles meet along every edge of every solved map, part 8") { check_maps(7); }

    TEST_CASE("a cliff corner the game left open is rock when nobody can get to it") {
        std::ifstream file(test::rom_states::rom(), std::ios::binary);
        RomImage rom(std::vector<uint8_t>(std::istreambuf_iterator<char>(file), {}));
        const Game& game = *Game::find("BPEE");
        auto id = std::find_if(game.data.maps.begin(), game.data.maps.end(),
                               [](const auto& m) { return m.second == "ROUTE126"; });
        REQUIRE(id != game.data.maps.end());
        auto grid = GridReader(game.data).load(rom, id->first.first, id->first.second);
        REQUIRE(grid);
        auto plan = gba3d::plan_world(*grid, game, "ROUTE126");
        const TerrainInput& in = plan.terrain_input;
        // Route126/map.bin: 0x2a5 without collision, its four neighbours all with
        for (auto [x, y] : {std::pair{17, 22}, {38, 40}, {52, 48}, {70, 70}}) {
            CAPTURE(x);
            CAPTURE(y);
            CHECK(grid->collision(x + grid->offset, y + grid->offset) == 0);
            CHECK_FALSE(in.at(x - in.x0, y - in.y0).walkable());
        }
    }
}
