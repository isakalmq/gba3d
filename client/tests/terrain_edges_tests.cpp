// The terrain of every map with solved heights, planned from the real ROM's map data
// (build/emerald.gba or EMERALD_ROM; fails without one): neighbouring tiles must meet.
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

TEST_SUITE("rom") {
    TEST_CASE("neighbouring tiles meet along every edge of every solved map") {
        std::ifstream file(test::rom_states::rom(), std::ios::binary);
        RomImage rom(std::vector<uint8_t>(std::istreambuf_iterator<char>(file), {}));
        const Game& game = *Game::find("BPEE");
        GridReader reader(game.data);
        size_t maps = 0;
        for (const auto& [id, name] : game.data.maps) {
            if (!game.heights.map(name)) continue;
            auto grid = reader.load(rom, id.first, id.second);
            REQUIRE_MESSAGE(grid, name);
            auto plan = gba3d::plan_world(*grid, game, name);
            REQUIRE_MESSAGE(plan.terrain_mesh, name);
            ++maps;
            for (const auto& gap : test::mesh_gaps(plan.terrain_input, *plan.terrain_mesh))
                FAIL_CHECK(name << " has a hole " << gap.width << " wide at (" << gap.x << ", " << gap.y << ", "
                                << gap.z << ")");
        }
        CHECK(maps == game.heights.maps.size());
    }
}
