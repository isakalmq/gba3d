// describe_tile (tile_info.hpp), the tile inspector's facts, read from the real game in
// Littleroot. Expected values come from the decomp: data/layouts/LittlerootTown/map.bin
// and border.bin, the General and Petalburg tilesets' metatile_attributes.bin, and
// include/constants/metatile_behaviors.h.
#include <algorithm>

#include "doctest/doctest.h"
#include "game.hpp"
#include "rom.hpp"
#include "tile_info.hpp"

using namespace emerald;
using namespace emerald::test;

TEST_CASE("the tile inspector describes Littleroot's tiles as the decomp has them" * doctest::test_suite("rom")) {
    auto hp = rom_states::open(State::Littleroot);
    auto& host = *hp;
    const MapGrid& g = host.grid();
    const Game& game = Game::of(host.data());
    auto objects = game.objects.find(g, "LITTLEROOT_TOWN");

    // Brendan's front door: block 0x248 with collision 1, elevation 0; the Petalburg tileset's
    // metatile 0x48 is MB_ANIMATED_DOOR, a door in tiles_bpee.json
    auto door = describe_tile(g, game, "LITTLEROOT_TOWN", 5, 8, objects);
    CHECK(door.in_map);
    CHECK(door.in_buffer);
    CHECK(door.metatile == 0x248);
    CHECK(door.tileset == "gTileset_Petalburg");
    CHECK(door.behavior_name == "MB_ANIMATED_DOOR");
    CHECK(door.tile_class == "door");
    CHECK(door.collision == 1);
    CHECK(door.elevation == 0);
    REQUIRE(door.object);
    CHECK(door.object->type == "house.littleroot");

    // the step in front of it: block 0x201, walkable at elevation 3, MB_NORMAL, nothing on it
    auto step = describe_tile(g, game, "LITTLEROOT_TOWN", 5, 9, objects);
    CHECK(step.metatile == 0x201);
    CHECK(step.behavior_name == "MB_NORMAL");
    CHECK(step.tile_class.empty());
    CHECK(step.collision == 0);
    CHECK(step.elevation == 3);
    CHECK(step.marks.empty());
    CHECK_FALSE(step.object);
    // an outdoor town has solved heights and ground
    CHECK(step.height.has_value());
    CHECK(std::none_of(step.ground.begin(), step.ground.end(), [](auto& c) { return c.empty(); }));

    // west of the town no map is connected: the game draws the layout's border block there
    auto border = describe_tile(g, game, "LITTLEROOT_TOWN", -3, 5, objects);
    CHECK_FALSE(border.in_map);
    CHECK_FALSE(border.in_buffer);
    CHECK(
        (border.metatile == 0x1D4 || border.metatile == 0x1D5 || border.metatile == 0x1DC || border.metatile == 0x1DD));
    CHECK(border.tileset == "gTileset_General");

    // the lines the inspector shows start with the tile and its metatile
    auto lines = door.lines();
    REQUIRE(lines.size() >= 2);
    CHECK(lines[0] == std::pair<std::string, std::string>{"tile", "5,8"});
    CHECK(lines[1].second == "0x248 gTileset_Petalburg");
    CHECK(door.one_line("LITTLEROOT_TOWN").starts_with("LITTLEROOT_TOWN  tile: 5,8"));
}
