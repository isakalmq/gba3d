// The buildings and trees drawn into the maps (objects.hpp), read from the real ROM's map data.
// Where each stands comes from the decomp: a building's door from its map.json's warps, a tree's
// tile from the map.bin.
#include <algorithm>
#include <fstream>
#include <iterator>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "doctest/doctest.h"
#include "game.hpp"
#include "map_features.hpp"
#include "rom.hpp"

using namespace emerald;
using namespace emerald::test;

namespace {

/// A map's grid as the ROM's map data has it.
MapGrid grid_of(const std::string& map) {
    std::ifstream f(rom_states::rom(), std::ios::binary);
    RomImage rom(std::vector<uint8_t>(std::istreambuf_iterator<char>(f), {}));
    const auto& d = bpee();
    auto id = std::find_if(d.maps.begin(), d.maps.end(), [&](const auto& m) { return m.second == map; });
    REQUIRE(id != d.maps.end());
    auto grid = GridReader(d).load(rom, id->first.first, id->first.second);
    REQUIRE(grid);
    return *grid;
}

/// The objects on a map as the ROM's map data has it, with those of the strips of its neighbours
/// and the border around it; with `own`, only those whose bottom row is on the map itself.
std::vector<ObjectInstance> objects_on(const std::string& map, bool own = false) {
    const MapGrid grid = grid_of(map);
    auto objects = Game::of(bpee()).objects.find(grid, map, 0);
    if (own) {
        // the buffer is the map and gen3::MapOffset tiles round it, one more in the east (fieldmap.h)
        int width = grid.width - 2 * grid.offset - 1, height = grid.height - 2 * grid.offset;
        std::erase_if(objects, [&](const ObjectInstance& o) {
            int bottom = o.y + o.height - 1;
            return o.x < 0 || o.x + o.width > width || bottom < 0 || bottom >= height;
        });
    }
    return objects;
}

/// The doors of a type's whole buildings, whose door is in `column` of their bottom row.
std::set<Pos> doors(const std::vector<ObjectInstance>& objects, const std::string& type, int column) {
    std::set<Pos> out;
    for (const auto& o : objects)
        if (o.type == type && !o.fragment) out.insert({o.x + column, o.y + o.height - 1});
    return out;
}

std::string type_at(const std::string& map, Pos at) {
    for (const auto& o : objects_on(map))
        if (o.covers(at.first, at.second)) return o.type;
    return "";
}

}  // namespace

TEST_SUITE("rom") {
    TEST_CASE("objects: Rustboro's buildings stand on their doors, and the city has no crates left") {
        auto objects = objects_on("RUSTBORO_CITY");
        using Doors = std::set<Pos>;
        CHECK(doors(objects, "devon", 4) == Doors{{11, 15}});  // and (12, 15), the other half
        CHECK(doors(objects, "flats.rustboro", 4) == Doors{{13, 30}});       // FLAT1
        CHECK(doors(objects, "school.rustboro", 3) == Doors{{27, 34}});      // POKEMON_SCHOOL
        CHECK(doors(objects, "house.rustboro", 2) == Doors{{9, 38}});        // CUTTERS_HOUSE
        CHECK(doors(objects, "house.rustboro.wide", 2) == Doors{{26, 46}});  // HOUSE3
        CHECK(doors(objects, "apartments.rustboro", 2) == Doors{{5, 51}});   // FLAT2
        CHECK(doors(objects, "cottage.rustboro", 2) == Doors{{33, 19}, {30, 28}});  // HOUSE1, HOUSE2
        // the two without a door: the narrow tower and the fountain
        CHECK(doors(objects, "tower.rustboro", 0).size() == 1);
        CHECK(doors(objects, "fountain.rustboro", 0).size() == 1);
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || type->ground == ObjectType::Ground::Boulder));
            CHECK((!o.fragment || type->hide_fragments));
        }
    }

    TEST_CASE("objects: Verdanturf's houses, Battle Tent, flowers and rose boxes, and no crates left") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("VERDANTURF_TOWN");
        CHECK(doors(objects, "house.verdanturf", 1) == Doors{{1, 14}, {17, 15}});  // FRIENDSHIP_RATERS_HOUSE, HOUSE
        CHECK(doors(objects, "house.verdanturf.wide", 2) == Doors{{10, 14}});      // WANDAS_HOUSE
        CHECK(doors(objects, "battle_tent", 2) == Doors{{3, 7}});                  // BATTLE_TENT_LOBBY
        // the same tent in the other two towns that have one
        CHECK(doors(objects_on("SLATEPORT_CITY"), "battle_tent", 2) == Doors{{10, 12}});
        CHECK(doors(objects_on("FALLARBOR_TOWN"), "battle_tent", 2) == Doors{{8, 7}});
        CHECK(doors(objects, "planter.roses.long", 0) == Doors{{0, 16}});              // 0x2b4 over 0x2bc
        CHECK(doors(objects, "planter.roses", 0) == Doors{{15, 18}, {16, 18}, {17, 18}});  // 0x2b3
        CHECK(type_at("VERDANTURF_TOWN", {7, 6}) == "flowers.tall.yellow");                // 0x211
        // map.bin has 12 yellow clumps in town, and 22 yellow and 30 pink ones on Route 117
        CHECK(doors(objects, "flowers.tall.yellow", 0).size() == 12);
        auto route = objects_on("ROUTE117");
        CHECK(doors(route, "flowers.tall.yellow", 0).size() == 22);
        CHECK(doors(route, "flowers.tall.pink", 0).size() == 30);
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || type->ground != ObjectType::Ground::Level));
            CHECK((!o.fragment || type->hide_fragments));
        }
    }

    TEST_CASE("objects: Fallarbor's houses, trees, rocks, sprouts and crater, and no crates left") {
        using Doors = std::set<Pos>;
        auto all = objects_on("FALLARBOR_TOWN"), objects = objects_on("FALLARBOR_TOWN", true);
        CHECK(doors(objects, "house.fallarbor", 1) == Doors{{1, 6}});             // MOVE_RELEARNERS_HOUSE
        CHECK(doors(objects, "house.fallarbor.telescope", 1) == Doors{{6, 17}});  // COZMOS_HOUSE
        CHECK(doors(objects, "crater", 0) == Doors{{1, 16}});                     // 0x325 to 0x337
        CHECK(doors(objects, "stone.olive", 0) == Doors{{5, 6}, {5, 7}, {11, 6}, {11, 7}});  // 0x223
        // map.bin has 13 tiles with a sprout in the north-east (0x29f) and 2 in the south-west (0x2a7)
        auto sprouts = [](const std::vector<ObjectInstance>& on, const std::string& piece) {
            return std::count_if(on.begin(), on.end(),
                                 [&](const auto& o) { return o.type == "sprout" && o.piece == piece; });
        };
        CHECK(sprouts(objects, "ne") == 13);
        CHECK(sprouts(objects, "sw") == 2);
        // a tree by each pair of trunk halves in map.bin, such as 0x2ca 0x2cb under 0x2c2 0x2c3 by the cliff
        CHECK(doors(objects, "tree.fallarbor", 0).size() == 9);
        CHECK(doors(objects, "tree.fallarbor", 0).contains({4, 4}));
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : all) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || type->ground != ObjectType::Ground::Level));
            CHECK((!o.fragment || type->hide_fragments));
        }
        // the same tileset's other two maps
        auto east = objects_on("ROUTE113", true), west = objects_on("ROUTE114", true);
        CHECK(doors(east, "house.fallarbor.ash", 1) == Doors{{33, 5}});  // GLASS_WORKSHOP
        CHECK(doors(west, "house.fallarbor", 1) == Doors{{29, 5}});      // FOSSIL_MANIACS_HOUSE
        CHECK(doors(east, "tree.fallarbor", 0).size() == 243);
        CHECK(doors(west, "tree.fallarbor", 0).size() == 96);
        CHECK(doors(west, "tree.fallarbor", 0).contains({3, 13}));  // 0x26e 0x2ce
        CHECK(doors(west, "tree.fallarbor", 0).contains({5, 13}));  // 0x2cf 0x2ce
        CHECK(sprouts(east, "both") == 7);
        CHECK(doors(east, "stone.olive", 0).size() == 11);
        CHECK(doors(east, "stone.olive.pair", 0).size() == 11);
    }

    TEST_CASE("objects: Route 114's log bridge and pale rocks, and no crates left") {
        using Doors = std::set<Pos>;
        const Game& game = Game::of(bpee());
        auto objects = objects_on("ROUTE114", true);
        Doors bridge;  // map.bin: 0x2c0 0x28b 0x28b 0x2c1 and twelve rows of 0x2c8 0x293 0x293 0x2c9
        for (int y = 21; y <= 33; y++)
            for (int x = 19; x <= 22; x++) bridge.insert({x, y});
        CHECK(doors(objects, "bridge.logs", 0) == bridge);
        for (auto [x, y] : bridge) {
            auto deck = game.heights.deck_at("ROUTE114", x, y);
            REQUIRE(deck);
            CHECK(deck->height == game.heights.at("ROUTE114", x, 34));  // level with the grass it leads to
        }
        // 0x26f on the grass, 0x255 on the pale stone
        CHECK(doors(objects, "stone.pale", 0) ==
              Doors{{15, 42}, {29, 47}, {20, 57}, {27, 62}, {12, 63}, {25, 63}, {15, 72}});
        CHECK(doors(objects_on("ROUTE115", true), "stone.pale", 0) ==
              Doors{{19, 7}, {27, 7}, {25, 17}, {19, 20}, {20, 21}, {16, 33}, {19, 38}, {28, 38}});
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = game.objects.type(o.type);
            REQUIRE(type);
            CHECK((type->model || !type->drawn || type->ground != ObjectType::Ground::Level));
        }
    }

    TEST_CASE("objects: what stands on Routes 106, 110, 113 and 132 where people walk or the ground is plain") {
        using Doors = std::set<Pos>;
        // map.bin; the signs are bg_events in map.json too
        CHECK(doors(objects_on("ROUTE106", true), "sign.wood", 0).contains(Pos{59, 13}));
        auto ash = objects_on("ROUTE113", true);
        CHECK(doors(ash, "sign.wood", 0).contains(Pos{58, 4}));
        CHECK(doors(ash, "ash_heap", 0) == Doors{{71, 2}, {66, 3}, {73, 3}, {22, 5}, {29, 6}});  // 0x229
        auto flowers = doors(objects_on("ROUTE110", true), "flowers", 0);  // 0x206
        CHECK(flowers.contains(Pos{33, 25}));
        CHECK(flowers.contains(Pos{34, 27}));
        // 0x0a3 0x0a4 over 0x0ab 0x16f, its south-east corner in the shallows
        CHECK(doors(objects_on("ROUTE132", true), "boulder", 0).contains(Pos{47, 25}));  // by its bottom row
    }

    TEST_CASE("objects: Mossdeep's houses, Space Center, trees and white rock, and no crates left") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("MOSSDEEP_CITY", true);
        // HOUSE1, HOUSE2, HOUSE3, STEVENS_HOUSE, HOUSE4
        CHECK(doors(objects, "house.mossdeep", 1) == Doors{{28, 9}, {67, 25}, {49, 6}, {19, 10}, {18, 16}});
        CHECK(doors(objects, "house.mossdeep.wide", 1) == Doors{{36, 24}});  // GAME_CORNER_1F
        CHECK(doors(objects, "space_center", 4) == Doors{{64, 15}});         // SPACE_CENTER_1F
        CHECK(doors(objects, "rock.white", 0) == Doors{{57, 21}});           // 0x300
        CHECK(doors(objects, "tree.mossdeep.big", 0) == Doors{{56, 5}, {42, 14}, {48, 21}, {68, 28}});  // 0x312
        // a tree by each pair of trunk halves in map.bin, such as 0x322 0x323; those in shallow
        // water are 0x2f8 or 0x324 beside 0x2f9 or 0x325
        CHECK(doors(objects, "tree.mossdeep", 0).size() == 28);
        CHECK(doors(objects, "tree.mossdeep", 0).contains({24, 7}));
        CHECK(doors(objects, "tree.mossdeep.water", 0).size() == 31);
        CHECK(doors(objects, "tree.mossdeep.water", 0).contains({36, 30}));
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || type->ground != ObjectType::Ground::Level));
            CHECK((!o.fragment || type->hide_fragments));
        }
        auto south = objects_on("ROUTE127", true);
        CHECK(doors(south, "tree.mossdeep.water", 0).size() == 31);
        CHECK(doors(south, "tree.mossdeep.water", 0).contains({12, 17}));
    }

    TEST_CASE("objects: Route 108's Abandoned Ship, its ramp, and no crates left") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("ROUTE108", true);
        // map.bin: the left of the hull's bottom row (0x360), and the tile of ABANDONED_SHIP_DECK's warp
        CHECK(doors(objects, "abandoned_ship", 0) == Doors{{27, 5}});
        CHECK(doors(objects, "abandoned_ship.ramp", 0) == Doors{{29, 6}});
        // the shoal behind it, under the edge of its roofs (0x351), and the rock at its stern (0x194)
        CHECK(doors(objects, "water.shallow", 0) == Doors{{28, 3}});
        CHECK(doors(objects, "shallow_rock", 0).contains({32, 3}));
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || type->ground != ObjectType::Ground::Level));
            CHECK(!o.fragment);
        }
    }

    TEST_CASE("objects: what lies on Route 109's beach") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("ROUTE109", true);
        // map.bin: the left of a parasol's bottom row, 0x2f2, 0x2f4 and 0x2f6
        std::map<std::string, Doors> parasols;
        for (const auto& o : objects)
            if (o.type == "parasol") parasols[o.piece].insert({o.x, o.y + 2});
        CHECK(parasols["blue"] == Doors{{24, 5}, {18, 6}, {11, 10}, {16, 57}});
        CHECK(parasols["red"].size() == 7);
        CHECK(parasols["red"].contains({27, 31}));
        CHECK(parasols["green"] == Doors{{13, 16}, {27, 17}, {20, 19}});
        // 0x2e9 and 0x2e8, the middle of the three tiles
        CHECK(doors(objects, "sun_lounger", 0).size() == 17);
        CHECK(doors(objects, "sun_lounger", 0).contains({17, 9}));
        CHECK(doors(objects, "air_mat", 0) ==
              Doors{{9, 10}, {31, 11}, {29, 16}, {26, 20}, {29, 32}, {16, 53}, {17, 53}});
        // 0x294, the trainer tips
        CHECK(doors(objects, "sign.wood", 0) == Doors{{29, 10}});
        CHECK(Game::of(bpee()).objects.type("sun_lounger")->stand_height > 0);
        CHECK(Game::of(bpee()).objects.type("air_mat")->stand_height > 0);
    }

    TEST_CASE("objects: Slateport's buildings, market, boats and sea wall, and no crates left") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("SLATEPORT_CITY", true);
        // NAME_RATERS_HOUSE, HOUSE
        CHECK(doors(objects, "house.slateport", 1) == Doors{{5, 19}, {21, 44}});
        // 0x020, no door
        CHECK(doors(objects, "house.slateport.wide", 0) == Doors{{24, 44}});
        // HARBOR
        CHECK(doors(objects, "harbor", 3) == Doors{{28, 12}});
        // STERNS_SHIPYARD_1F
        CHECK(doors(objects, "shipyard", 2) == Doors{{26, 38}});
        // POKEMON_FAN_CLUB
        CHECK(doors(objects, "fan_club", 2) == Doors{{4, 26}});
        // OCEANIC_MUSEUM_1F, the left of two
        CHECK(doors(objects, "museum", 2) == Doors{{30, 26}});
        // the metatiles in map.bin: a stall by its left post, a boat by the left of its bottom row
        // 0x25e
        CHECK(doors(objects, "lighthouse", 0) == Doors{{32, 54}});
        // 0x23d
        CHECK(doors(objects, "market.stall", 0) == Doors{{2, 43}, {2, 47}, {2, 51}});
        // 0x26b
        CHECK(doors(objects, "market.stall.narrow", 0) == Doors{{10, 43}, {10, 47}, {10, 51}});
        // 0x263
        CHECK(doors(objects, "market.gate", 0) == Doors{{16, 9}, {8, 32}});
        // 0x336, 0x337
        CHECK(doors(objects, "market.goods.stack", 0) == Doors{{4, 34}, {12, 35}, {8, 56}, {9, 56}});
        // 0x340
        CHECK(doors(objects, "sailboat", 0) == Doors{{36, 38}, {34, 45}, {35, 49}});
        // 0x35e
        CHECK(doors(objects, "sailboat.pair", 0) == Doors{{33, 38}});
        // 0x228
        CHECK(doors(objects, "rowboat", 0) == Doors{{21, 36}});
        // 0x32d
        CHECK(doors(objects, "bollard", 0) == Doors{{33, 34}, {37, 34}, {36, 39}, {38, 41}, {31, 47}});
        // 0x243
        CHECK(doors(objects, "bush.round", 0).size() == 10);
        CHECK(doors(objects, "sea_wall", 0).size() == 104);
        // 0x2b8-0x2bb and 0x27e, above the beach
        CHECK(doors(objects, "sea_wall.cliff", 0).size() == 32);
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || type->ground != ObjectType::Ground::Level));
            CHECK((!o.fragment || type->hide_fragments));
        }
        // SEASHORE_HOUSE
        CHECK(doors(objects_on("ROUTE109", true), "house.seashore", 2) == Doors{{12, 5}});
        // Route 110's wall goes on beside the Cycling Road in Mauville's tileset (0x357, 0x367)
        auto wall = doors(objects_on("ROUTE110", true), "sea_wall", 0);
        CHECK(wall.size() == 178);
        for (Pos at : {Pos{15, 38}, Pos{15, 42}, Pos{20, 68}, Pos{20, 72}}) CHECK(wall.contains(at));
    }

    TEST_CASE("objects: Dewford's houses, hall, dock, trees and rocks, and no crates left") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("DEWFORD_TOWN", true);
        CHECK(doors(objects, "house.dewford", 1) == Doors{{17, 14}, {8, 8}});  // HOUSE1, HOUSE2
        CHECK(doors(objects, "hall.dewford", 2) == Doors{{3, 3}});             // HALL
        // the metatiles in map.bin: 0x228 to 0x231
        CHECK(doors(objects, "bridge", 0) == Doors{{11, 9}, {12, 9}, {13, 9}, {11, 10}, {12, 10}, {13, 10}});
        CHECK(doors(objects, "rock.brown", 0) == Doors{{18, 15}, {13, 18}, {19, 18}});  // 0x0e2
        // a tree wherever a crown (such as 0x239, 0x243) stands over a trunk (0x23a) or what hides it: the
        // next crown (0x243) or a house's roof (0x211, 0x212, 0x218). Seven of them have theirs on Route 106.
        auto trees = doors(objects, "tree.dewford", 0);
        CHECK(trees.size() == 58);
        for (Pos at : {Pos{0, 0}, Pos{0, 5}, Pos{9, 5}, Pos{10, 5}, Pos{16, 18}}) CHECK(trees.contains(at));
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || type->ground != ObjectType::Ground::Level));
            CHECK((!o.fragment || type->hide_fragments));
        }
        // the same trees on the routes round it, some crowns drawn over the sea (0x219) or a cliff (0x242)
        CHECK(doors(objects_on("ROUTE105", true), "tree.dewford", 0).size() == 53);
        CHECK(doors(objects_on("ROUTE106", true), "tree.dewford", 0).size() == 42);
        CHECK(doors(objects_on("ROUTE107", true), "tree.dewford", 0).size() == 65);
        // the brown rock is the General tileset's
        CHECK(doors(objects_on("ROUTE106", true), "rock.brown", 0) == Doors{{53, 12}, {51, 13}, {51, 15}});
        // map.bin: 14 on sand (0x0e2), 10 on grass (0x0e0) and 8 on bare rock (0x0e1)
        CHECK(doors(objects_on("ROUTE111", true), "rock.brown", 0).size() == 32);
    }

    TEST_CASE("objects: Mauville's buildings and bicycles, the same houses on the routes, and no crates left") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("MAUVILLE_CITY", true);
        CHECK(doors(objects, "house.mauville", 1) == Doors{{19, 14}});       // HOUSE2
        CHECK(doors(objects, "house.mauville.iron", 1) == Doors{{32, 14}});  // HOUSE1
        CHECK(doors(objects, "shop.bikes", 1) == Doors{{35, 5}});            // BIKE_SHOP
        CHECK(doors(objects, "game_corner", 3) == Doors{{8, 13}});           // GAME_CORNER
        // the metatiles in map.bin: 0x29e, no door, and 0x298
        CHECK(doors(objects, "house.mauville.flat", 0) == Doors{{36, 15}});
        CHECK(doors(objects, "bikes.parked", 0) == Doors{{26, 3}, {30, 3}, {26, 4}, {30, 4}});
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || type->ground != ObjectType::Ground::Level));
            CHECK((!o.fragment || type->hide_fragments));
        }
        auto south = objects_on("ROUTE110", true);
        // SEASIDE_CYCLING_ROAD_NORTH_ENTRANCE and _SOUTH_ENTRANCE, each by both its doors
        CHECK(doors(south, "gate.cycling_road", 1) == Doors{{15, 16}, {16, 88}});
        CHECK(doors(south, "gate.cycling_road", 4) == Doors{{18, 16}, {19, 88}});
        CHECK(doors(south, "house.trick", 2) == Doors{{11, 66}});  // TRICK_HOUSE_ENTRANCE
        // WINSTRATE_FAMILYS_HOUSE
        CHECK(doors(objects_on("ROUTE111", true), "house.winstrate", 2) == Doors{{13, 113}});
        // 0x29b, no door
        CHECK(doors(objects_on("ROUTE118", true), "house.mauville.shut", 0) == Doors{{0, 17}});
    }

    TEST_CASE("objects: Lavaridge's hot spring, duckboards, sand baths and steam, and no crates left") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("LAVARIDGE_TOWN", true);
        // map.json's warps to the houses, the Mart, the Center and the Gym
        CHECK(doors(objects, "house.petalburg", 1) == Doors{{12, 15}, {16, 15}});
        CHECK(doors(objects, "poke_mart", 1) == Doors{{15, 5}});
        CHECK(doors(objects, "pokemon_center", 1) == Doors{{9, 6}});
        CHECK(doors(objects, "gym", 3) == Doors{{5, 15}});
        CHECK(doors(objects, "duckboard.steps", 0) == Doors{{9, 2}});  // the Center's back door
        // the metatiles in map.bin: 0x2b1, 0x29c, 0x2ae, 0x24a
        CHECK(doors(objects, "hot_spring", 0) == Doors{{2, 6}});
        CHECK(doors(objects, "hot_spring.steps", 0) == Doors{{6, 2}});
        CHECK(doors(objects, "duckboard", 0) == Doors{{6, 1}, {7, 1}, {8, 1}, {9, 1}});
        CHECK(doors(objects, "duckboard.post", 0) == Doors{{8, 3}});
        // 0x298, one of them where map.json has the OLD_MAN
        CHECK(doors(objects, "sand_bath", 0) == Doors{{3, 8}, {5, 8}});
        // 0x2bb and 0x2bc on the water, 0x2b9 and 0x2ba on the sand
        CHECK(doors(objects, "steam", 0) == Doors{{3, 4}, {6, 4}, {4, 3}, {5, 5}, {6, 7}, {2, 7}});
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || type->ground != ObjectType::Ground::Level));
            CHECK((!o.fragment || type->hide_fragments));
        }
    }

    TEST_CASE("objects: the Battle Frontier's facilities, houses, arches and flags, and no crates left") {
        using Doors = std::set<Pos>;
        auto west = objects_on("BATTLE_FRONTIER_OUTSIDE_WEST", true),
             east = objects_on("BATTLE_FRONTIER_OUTSIDE_EAST", true);
        auto at = [](const std::vector<ObjectInstance>& objects, int x, int y) {
            for (const auto& o : objects)
                if (o.covers(x, y) && !o.fragment) return o.type;
            return std::string();
        };
        // each map.json's warps, named by where they lead
        CHECK(at(west, 19, 17) == "battle_dome");           // BATTLE_DOME_LOBBY
        CHECK(at(west, 11, 38) == "battle_factory");        // BATTLE_FACTORY_LOBBY
        CHECK(at(west, 42, 27) == "battle_pike");           // BATTLE_PIKE_LOBBY
        CHECK(at(west, 26, 65) == "reception_gate");        // RECEPTION_GATE
        CHECK(at(west, 45, 44) == "frontier_house.wide");   // LOUNGE2
        CHECK(at(west, 51, 51) == "poke_mart");             // MART
        CHECK(doors(west, "frontier_house", 1) == Doors{{44, 5}});              // SCOTTS_HOUSE
        CHECK(doors(west, "frontier_lounge", 1) == Doors{{53, 44}, {5, 20}});   // LOUNGE4, LOUNGE7
        CHECK(at(east, 16, 14) == "battle_tower");          // BATTLE_TOWER_LOBBY
        CHECK(at(east, 39, 29) == "battle_arena");          // BATTLE_ARENA_LOBBY
        // BATTLE_PALACE_LOBBY is (45, 56), in the porch, a row in front of the building's block
        CHECK(at(east, 45, 55) == "battle_palace");
        CHECK(at(east, 58, 14) == "battle_pyramid");        // BATTLE_PYRAMID_LOBBY
        CHECK(at(east, 35, 12) == "ranking_hall");          // RANKING_HALL
        CHECK(at(east, 10, 28) == "exchange_corner");       // EXCHANGE_SERVICE_CORNER
        CHECK(at(east, 22, 51) == "frontier_house.wide");   // LOUNGE5
        CHECK(at(east, 3, 51) == "pokemon_center");         // POKEMON_CENTER_1F
        CHECK(doors(east, "frontier_house", 1) == Doors{{65, 31}});                      // LOUNGE3
        CHECK(doors(east, "frontier_lounge", 1) == Doors{{4, 44}, {5, 8}, {14, 51}});    // LOUNGE1, LOUNGE6, LOUNGE8
        // the metatiles in map.bin: 0x226, an arch's west foot, and 0x3f5, a flag on a west wall
        CHECK(doors(west, "frontier_arch", 0) == Doors{{24, 50}, {24, 55}, {24, 60}});
        for (auto [x, y] : Doors{{23, 32}, {23, 35}, {23, 38}, {23, 41}, {6, 47}, {6, 50}, {45, 54}})
            CHECK(at(west, x, y) == "sea_wall.flag");
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto* objects : {&west, &east})
            for (const auto& o : *objects) {
                CAPTURE(o.type);
                CAPTURE(o.x);
                CAPTURE(o.y);
                const ObjectType* type = table.type(o.type);
                REQUIRE(type);
                CHECK((type->model || !type->drawn || type->ground != ObjectType::Ground::Level));
                CHECK((!o.fragment || type->hide_fragments));
            }
    }

    TEST_CASE("objects: Ever Grande's League, gates, walls, flowers and waterfall, and no crates left") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("EVER_GRANDE_CITY", true);
        // map.json's warps to the League and the Center
        CHECK(doors(objects, "pokemon_league", 5) == Doors{{18, 5}});
        CHECK(doors(objects, "pokemon_center", 1) == Doors{{27, 48}});
        // the metatiles in map.bin: 0x223, and the feet of the gates' west pillars, 0x26c
        CHECK(doors(objects, "pokemon_league.porch", 0) == Doors{{16, 6}});
        CHECK(doors(objects, "gate.league", 0) == Doors{{15, 15}});
        CHECK(doors(objects, "gate.league.narrow", 0) == Doors{{24, 23}});
        std::map<std::string, int> tiles;
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            tiles[o.type] += o.width * o.height;
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || !type->drawn || type->ground != ObjectType::Ground::Level));
            CHECK((!o.fragment || type->hide_fragments));
        }
        CHECK(tiles["wall.cobble"] == 77);          // 0x232 to 0x237, 0x23a, 0x263 and 0x273 in map.bin
        CHECK(tiles["bush.round"] == 26);           // 0x220, 0x23b and 0x23f
        CHECK(tiles["flowers.low.pink"] == 221);    // 0x288 to 0x28f and 0x298 to 0x29f
        CHECK(tiles["flowers.low.yellow"] == 120);  // 0x290 to 0x297 and 0x2a0 to 0x2a7
        CHECK(tiles["waterfall"] == 96);            // twelve wide: 0x0bb, 0x0b3 and 0x0bc over seven rows of 0x0b9
        CHECK(tiles["waterfall.foam"] == 12);       // 0x0c1
        CHECK(type_at("ROUTE114", {9, 10}) == "waterfall");   // the same fall elsewhere: 0x0bb
        CHECK(type_at("ROUTE119", {21, 82}) == "waterfall");  // 0x0b9
    }

    TEST_CASE("objects: Sootopolis's houses, towers, walls, steps and gate, and no crates left") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("SOOTOPOLIS_CITY", true);
        // map.json's warps: HOUSE2, LOTAD_AND_SEEDOT_HOUSE, HOUSE5, HOUSE6, HOUSE7, MYSTERY_EVENTS_HOUSE_1F
        CHECK(doors(objects, "house.sootopolis", 1) == Doors{{45, 6}, {48, 25}, {9, 26}, {53, 28}, {8, 35}, {51, 36}});
        CHECK(doors(objects, "tower.sootopolis", 1) == Doors{{9, 6}, {9, 17}, {44, 17}});  // HOUSE1, HOUSE3, HOUSE4
        CHECK(doors(objects, "pokemon_center", 1) == Doors{{43, 31}});
        CHECK(doors(objects, "poke_mart", 1) == Doors{{17, 29}});
        CHECK(doors(objects, "gym", 3) == Doors{{31, 32}});
        // the houses without a door, by the window's metatile in map.bin: 0x23f, 0x23e, 0x20c, 0x21a
        CHECK(doors(objects, "house.sootopolis.shutters", 1) == Doors{{31, 4}, {57, 20}, {5, 21}});
        CHECK(doors(objects, "house.sootopolis.diamond", 1) == Doors{{3, 9}, {2, 27}});
        CHECK(doors(objects, "tower.sootopolis.shutters", 1) == Doors{{23, 5}, {55, 5}, {53, 12}});
        CHECK(doors(objects, "tower.sootopolis.diamond", 1) == Doors{{28, 4}, {52, 4}, {54, 19}, {1, 20}, {54, 37}});
        // the gate one tile below CAVE_OF_ORIGIN_ENTRANCE's warp (31, 16), its legs (0x230, 0x232) a tile lower
        CHECK(doors(objects, "gate.sootopolis", 2) == Doors{{31, 18}});
        CHECK(doors(objects, "post.sootopolis", 0) == Doors{{30, 19}, {32, 19}, {30, 20}, {32, 20}}); // 0x280
        CHECK(doors(objects, "stairs.sootopolis", 0).size() == 52); // 0x244, 0x245
        CHECK(doors(objects, "wall.sootopolis", 0).size() == 130); // 0x240 to 0x242, 0x246 and so on
        // 0x263 and 0x262
        CHECK(doors(objects, "wall.sootopolis.steps", 0) ==
              Doors{{8, 8}, {10, 8}, {28, 8}, {31, 8}, {24, 15}, {27, 15}, {24, 19}, {27, 19}});
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || type->ground != ObjectType::Ground::Level));
            CHECK((!o.fragment || type->hide_fragments));
        }
        // no crates either on Route 126, whose white rock is the crater's outside
        for (const auto& o : objects_on("ROUTE126", true)) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || type->ground != ObjectType::Ground::Level));
        }
    }

    TEST_CASE("objects: Sootopolis has no crates while Groudon and Kyogre fight there") {
        // SootopolisCity_LegendsBattle/map.bin is the city's map.bin with these blocks changed
        // (layouts.json); the game swaps the layout and keeps the map.
        MapGrid grid = grid_of("SOOTOPOLIS_CITY");
        auto set = [&](int x, int y, int block) {
            grid.blocks.at((y + grid.offset) * grid.width + x + grid.offset) = static_cast<uint16_t>(block);
        };
        const int roof[] = {0x1298, 0x1299, 0x1299, 0x1299, 0x1299, 0x12a0};
        for (int i = 0; i < 6; ++i) set(28 + i, 28, roof[i]);
        for (int row = 0; row < 3; ++row)
            for (int i = 0; i < 4; ++i) {
                set(27 + i, 43 + row, 0x16b4 + 8 * row + i); // the rock Groudon stands on, blocked
                set(32 + i, 43 + row, 0x16b0 + 8 * row + i); // the dark water round Kyogre, blocked
            }
        auto objects = Game::of(bpee()).objects.find(grid, "SOOTOPOLIS_CITY", 0);
        CHECK(doors(objects, "gym", 3) == std::set<Pos>{{31, 32}});
        CHECK(doors(objects, "water", 0).size() == 24);
    }

    TEST_CASE("objects: Lilycove's buildings, steps and beacon, and no crates left") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("LILYCOVE_CITY", true);
        // MOVE_DELETERS_HOUSE and HOUSE1 to HOUSE4
        CHECK(doors(objects, "house.lilycove", 1) == Doors{{36, 6}, {42, 6}, {55, 15}, {11, 22}, {12, 14}});
        CHECK(doors(objects, "house.lilycove.wide", 2) == Doors{{39, 14}}); // POKEMON_TRAINER_FAN_CLUB
        CHECK(doors(objects, "department_store", 4) == Doors{{27, 6}}); // DEPARTMENT_STORE_1F
        CHECK(doors(objects, "contest_hall", 3) == Doors{{23, 24}}); // CONTEST_LOBBY
        CHECK(doors(objects, "motel", 1) == Doors{{37, 24}}); // COVE_LILY_MOTEL_1F
        CHECK(doors(objects, "harbor.lilycove", 3) == Doors{{12, 32}}); // HARBOR
        // LILYCOVE_MUSEUM_1F is (11, 5) and (12, 5), at the back of a landing with the steps below it
        CHECK(doors(objects, "museum.lilycove", 4) == Doors{{11, 6}});
        CHECK(doors(objects, "museum.steps.upper", 0) == Doors{{11, 7}}); // 0x21a
        CHECK(doors(objects, "museum.steps.lower", 1) == Doors{{11, 8}}); // 0x222
        CHECK(doors(objects, "beacon", 0) == Doors{{61, 34}}); // 0x2a2
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || !type->drawn));
            CHECK((!o.fragment || type->hide_fragments));
        }
    }

    TEST_CASE("objects: Pacifidlog's houses, rafts, steps and floating logs, and no crates left") {
        using Doors = std::set<Pos>;
        const auto grid = grid_of("PACIFIDLOG_TOWN");
        auto objects = objects_on("PACIFIDLOG_TOWN", true);
        // map.json's warps to HOUSE1 to HOUSE5
        CHECK(doors(objects, "house.pacifidlog", 1) == Doors{{16, 13}, {3, 22}, {12, 24}, {2, 12}, {17, 21}});
        CHECK(doors(objects, "pokemon_center", 1) == Doors{{8, 15}});
        CHECK(doors(objects, "sign", 0) == Doors{{7, 16}}); // PacifidlogTown_EventScript_TownSign
        // map.bin's 0x22a, on each raft's south side
        CHECK(doors(objects, "raft.steps", 0) == Doors{{3, 15}, {16, 15}, {8, 18}, {3, 24}, {17, 23}, {12, 26}});
        // people walk at elevation 3 there, and all of it is raft, steps or logs
        const auto raft = doors(objects, "raft", 0), steps = doors(objects, "raft.steps", 0);
        Doors logs;
        for (const auto& o : objects)
            if (o.type == "logs") logs.insert({o.x, o.y}), logs.insert({o.x + o.width - 1, o.y + o.height - 1});
        for (int y = 0; y < 40; y++)
            for (int x = 0; x < 20; x++) {
                CAPTURE(x);
                CAPTURE(y);
                const Pos at{x, y};
                CHECK((elevation_at(grid, x, y) != 3 || raft.contains(at) || steps.contains(at) || logs.contains(at)));
            }
        // one raft of 5x4, four of 5x3, the Center's of 6x4, and the row its back wall stands in
        CHECK(raft.size() == 20 + 4 * 15 + 24 + 4);
        // logs lie in twos: 0x258 over 0x260, 0x250 beside 0x251
        std::map<Pos, int> sizes;
        for (const auto& o : objects)
            if (o.type == "logs") sizes[{o.width, o.height}]++;
        CHECK(sizes == std::map<Pos, int>{{{1, 2}, 10}, {{2, 1}, 9}});
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || !type->drawn));
            CHECK((!o.fragment || type->hide_fragments));
        }
    }

    TEST_CASE("a ledge that runs on into a cliff turns there") {
        // Lilycove's 0x06f at (46, 16), beside the cliff's 0x2b3 and over the ledge that drops west (0x085):
        // the low ground's north-east corner. Its mirror image is 0x06e, on Route 118 at (19, 2) over 0x086.
        auto ledge_at = [&](const std::string& map, Pos at) {
            auto grid = grid_of(map);
            for (const auto& f : features::find(grid))
                if (f.kind == FeatureKind::Ledge && Pos{f.x, f.y} == at) return f;
            return MapFeature{};
        };
        CHECK(ledge_at("LILYCOVE_CITY", {46, 16}) ==
              MapFeature{FeatureKind::Ledge, 46, 16, Dir::West, LedgeShape::InnerCorner});
        CHECK(ledge_at("ROUTE118", {19, 2}) ==
              MapFeature{FeatureKind::Ledge, 19, 2, Dir::South, LedgeShape::InnerCorner});
        // Lavaridge's red copy of 0x06e, over Route 112's ledge that drops east
        CHECK(ledge_at("ROUTE112", {12, 42}) ==
              MapFeature{FeatureKind::Ledge, 12, 42, Dir::South, LedgeShape::InnerCorner});
    }

    TEST_CASE("objects: Route 112's cable car, from its station up the mountain, no crates left") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("ROUTE112", true);
        CHECK(doors(objects, "cable_car.station", 1) == Doors{{28, 27}}); // ROUTE112_CABLE_CAR_STATION
        const ObjectMap& table = Game::of(bpee()).objects;
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            const ObjectType* type = table.type(o.type);
            REQUIRE(type);
            CHECK((type->model || !type->drawn || type->ground == ObjectType::Ground::Boulder));
            CHECK((!o.fragment || type->hide_fragments));
        }
        // blocked grass between the trees (0x209): nothing stands there
        for (int x : {6, 7}) CHECK(type_at("ROUTE112", {x, 46}).empty());

        // The heads of the pylons are 0x254 and 0x255. The cable leaves the map at its west edge, (0, 13)
        // and (0, 14), four tiles from the last of them.
        using Spans = std::set<std::pair<Pos, Pos>>;
        auto spans = [&](const std::string& map) {
            Spans out;
            std::vector<CableSpan> loose;
            const auto on = objects_on(map, true);
            for (const auto& s : table.cables(grid_of(map), on)) {
                const Pos from{on[s.from].x, on[s.from].y};
                if (s.to) out.insert(std::minmax(from, Pos{on[*s.to].x, on[*s.to].y}));
                else loose.push_back(s), out.insert({from, from});
            }
            return std::pair{out, loose};
        };
        auto [joined, loose] = spans("ROUTE112");
        CHECK(joined == Spans{{{4, 15}, {4, 15}}, {{4, 15}, {12, 19}}, {{12, 19}, {24, 24}}, {{24, 24}, {27, 23}}});
        REQUIRE(loose.size() == 1);
        CHECK(loose[0].east == doctest::Approx(-4.5));
        CHECK(loose[0].south < -1);
        CHECK(loose[0].south > -2);
        // the other end, on Mt. Chimney: the same station mirrored, and one pylon
        CHECK(doors(objects_on("MT_CHIMNEY"), "cable_car.station", 3) == Doors{{17, 36}});
        auto [there, down] = spans("MT_CHIMNEY");
        CHECK(there == Spans{{{14, 32}, {28, 33}}, {{28, 33}, {28, 33}}});
        REQUIRE(down.size() == 1);
        CHECK(down[0].east == doctest::Approx(11.5));
        CHECK(down[0].south > 5);
    }

    TEST_CASE("objects: Route 121's Safari Zone entrance, no crates left") {
        const auto objects = objects_on("ROUTE121", true);
        CHECK(doors(objects, "safari_entrance", 2) == std::set<Pos>{{37, 5}}); // ROUTE121_SAFARI_ZONE_ENTRANCE
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            CHECK_FALSE(o.type.starts_with("unknown"));
        }
    }

    TEST_CASE("objects: Route 119's Weather Institute and rails, the secret bases' trees and shrubs, no crates left") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("ROUTE119", true);
        CHECK(doors(objects, "weather_institute", 4) == Doors{{6, 32}}); // WEATHER_INSTITUTE_1F
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            CHECK_FALSE(o.type.starts_with("unknown"));
        }
        // each tree's two trunk tiles and each shrub's inner tiles are the secret_base bg events of
        // the map.json's (SECRET_BASE_TREE and SECRET_BASE_SHRUB); a tree is two tiles wide
        const std::map<std::string, Doors> trees = {
            {"ROUTE110", {{16, 25}}}, {"ROUTE111", {{13, 19}}}, {"ROUTE114", {{11, 27}}}, {"ROUTE115", {{7, 20}}},
            {"ROUTE118", {{46, 5}}},  {"ROUTE119", {{18, 76}}}, {"ROUTE121", {{42, 7}}},
        };
        for (const auto& [map, at] : trees) {
            CAPTURE(map);
            CHECK(doors(objects_on(map, true), "tree.secret", 0) == at);
        }
        using Shrubs = std::map<Pos, std::string>;
        auto shrubs = [](const std::string& map) {
            Shrubs out;
            for (const auto& o : objects_on(map, true))
                if (o.type == "shrub.secret") out[{o.x + 1, o.y}] = o.fragment ? "fragment" : o.piece;
            return out;
        };
        // "four" where two of the inner tiles are bg events
        CHECK(shrubs("ROUTE119") == Shrubs{{{5, 2}, "four"},
                                           {{4, 15}, "four"},
                                           {{34, 24}, "three"},
                                           {{31, 73}, "three"},
                                           {{4, 89}, "three"},
                                           {{7, 101}, "three"}});
        CHECK(shrubs("ROUTE120") == Shrubs{{{26, 10}, "three"},
                                           {{31, 23}, "three"},
                                           {{38, 54}, "three"},
                                           {{5, 76}, "three"},
                                           {{29, 85}, "three"}});
        // the rails run the way of their metatiles' behaviour (metatile_behaviors.h): 0xd3 and 0xd5
        // (MB_ISOLATED_VERTICAL_RAIL, MB_VERTICAL_RAIL) north, 0xd4 and 0xd6 (the horizontal ones) east.
        // A row of water at their south end has the behaviour too, but the water's elevation.
        const MapGrid grid = grid_of("ROUTE119");
        std::map<Pos, std::string> rails, expected;
        for (const auto& o : objects)
            if (o.type == "bridge.rail") rails[{o.x, o.y}] = o.piece;
        for (int y = 0; y < grid.map_bounds().second; y++)
            for (int x = 0; x < grid.map_bounds().first; x++) {
                if (elevation_at(grid, x, y) != 4) continue;
                int behavior = behavior_at(grid, x, y);
                if (behavior == 0xd3 || behavior == 0xd5) expected[{x, y}] = "north";
                if (behavior == 0xd4 || behavior == 0xd6) expected[{x, y}] = "east";
            }
        CHECK(rails == expected);
        CHECK(rails.size() == 51); // in map.bin
    }

    TEST_CASE("objects: Route 120 has no crates, and a cave mouth in its lake") {
        for (const auto& o : objects_on("ROUTE120", true)) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            CHECK_FALSE(o.type.starts_with("unknown"));
        }
        CHECK(type_at("ROUTE120", {19, 23}) == "cave_entrance"); // the warp to SCORCHED_SLAB
    }

    TEST_CASE("objects: Route 111's Mirage Tower, Trainer Hill, steps, boulders and stones, and no crates left") {
        using Doors = std::set<Pos>;
        auto objects = objects_on("ROUTE111", true);
        for (const auto& o : objects) {
            CAPTURE(o.type);
            CAPTURE(o.x);
            CAPTURE(o.y);
            CHECK_FALSE(o.type.starts_with("unknown"));
        }
        // map.json's warps to MIRAGE_TOWER_1F and TRAINER_HILL_ENTRANCE, and the middle of the hall's
        // bottom row (0x3ac) in map.bin
        CHECK(doors(objects, "mirage_tower", 1) == Doors{{19, 58}});
        CHECK(doors(objects, "trainer_hill.gate", 0) == Doors{{31, 113}});
        CHECK(doors(objects, "trainer_hill", 2) == Doors{{31, 110}});
        // the metatile in map.bin, on all the maps that have it: 0x0e8
        const std::map<std::string, Doors> steps = {
            {"ROUTE111", {{29, 6}, {29, 7}, {17, 36}, {17, 37}}},
            {"ROUTE115", {{28, 8}, {28, 9}}},
            {"ROUTE119", {{6, 54}, {6, 55}}},
        };
        for (const auto& [map, at] : steps) {
            CAPTURE(map);
            CHECK(doors(objects_on(map, true), "stairs.rock", 0) == at);
        }
        // the desert's boulders (0x24b, the upper left tile of each), and the one on pale grass (0x21b)
        for (auto [x, y] :
             Doors{{18, 42}, {29, 46}, {12, 51}, {34, 55}, {35, 68}, {25, 82}, {32, 82}, {23, 86}, {34, 86}, {3, 92}}) {
            CAPTURE(x);
            CAPTURE(y);
            CHECK(type_at("ROUTE111", {x, y}) == "boulder");
        }
        // the small stones on the bare rock (0x0e1)
        for (auto [x, y] : Doors{{19, 95}, {22, 95}, {3, 96}, {21, 97}, {12, 98}, {6, 99}, {10, 101}, {13, 102}}) {
            CAPTURE(x);
            CAPTURE(y);
            CHECK(type_at("ROUTE111", {x, y}) == "rock.brown");
        }
    }

    TEST_CASE("objects: the niches in the cliffs that secret bases are made in") {
        // the secret_base bg events of each map.json whose base is a cave (SECRET_BASE_RED_CAVE...);
        // the ones in ash rock are on the routes with Fallarbor's tileset
        using At = std::set<Pos>;
        const std::map<std::string, At> caves = {
            {"ROUTE111", {{24, 36}, {27, 27}, {33, 34}, {34, 50}, {35, 1}, {35, 31}}},
            {"ROUTE116", {{55, 15}, {56, 6}, {71, 4}, {79, 11}}},
            {"ROUTE118", {{29, 5}, {47, 14}, {67, 6}}},
            {"ROUTE119", {{16, 28}, {16, 81}, {26, 81}}},
            {"ROUTE120", {{18, 12}, {28, 62}, {30, 62}}},
            {"ROUTE121", {{18, 13}, {40, 11}}},
            {"ROUTE123", {{47, 3}, {49, 3}, {57, 5}}},
            {"ROUTE125", {{7, 25}, {24, 32}, {53, 10}, {55, 11}}},
            {"ROUTE127", {{45, 24}, {59, 67}, {59, 72}, {61, 21}, {67, 63}}},
            {"ROUTE113", {{49, 8}}},
            {"ROUTE114", {{9, 47}, {11, 62}, {19, 70}, {30, 51}, {32, 57}}},
            {"ROUTE115", {{8, 30}, {20, 53}, {21, 18}, {23, 8}, {25, 24}, {26, 15}, {32, 6}, {32, 39}, {32, 46}}},
        };
        for (const auto& [map, at] : caves) {
            CAPTURE(map);
            CHECK(doors(objects_on(map, true), "cave.secret", 0) == at);
        }
        CHECK(type_at("ROUTE113", {49, 8}) == "cave.secret"); // 0x1a0, 0x1a8 or 0x1b0
        CHECK(type_at("ROUTE114", {9, 47}) == "cave.secret"); // 0x208
    }

    TEST_CASE("objects: the Petalburg houses that stand in other tilesets' maps") {
        using Doors = std::set<Pos>;
        CHECK(doors(objects_on("LAVARIDGE_TOWN"), "house.petalburg", 1) == Doors{{12, 15}, {16, 15}});
        CHECK(doors(objects_on("ROUTE111"), "house.petalburg", 1) == Doors{{26, 18}});
        CHECK(doors(objects_on("ROUTE114"), "house.petalburg.wide", 2) == Doors{{27, 36}});
        CHECK(doors(objects_on("ROUTE116"), "house.petalburg.wide", 2) == Doors{{38, 8}});
        CHECK(doors(objects_on("ROUTE117"), "house.petalburg", 1) == Doors{{51, 5}});
        CHECK(doors(objects_on("ROUTE119"), "house.petalburg", 1) == Doors{{33, 109}});
        CHECK(doors(objects_on("ROUTE123"), "house.petalburg", 1) == Doors{{22, 6}});
        CHECK(doors(objects_on("ROUTE124", true), "house.petalburg", 1) == Doors{{70, 48}});
        CHECK(doors(objects_on("SAFARI_ZONE_SOUTHWEST"), "house.petalburg", 1) == Doors{{29, 7}});
    }

    TEST_CASE("objects: Rustboro's fences are its iron railing, other towns keep theirs") {
        auto objects = objects_on("RUSTBORO_CITY");
        // a piece of the railing at a tile, joined to these neighbours
        auto railing = [&](int x, int y, unsigned joined) {
            return std::any_of(objects.begin(), objects.end(), [&](const auto& o) {
                return o.x == x && o.y == y && o.type == "fence.rustboro" && o.connections == joined;
            });
        };
        using O = ObjectInstance;
        CHECK(railing(25, 7, O::East | O::West)); // 0x2a7
        CHECK(railing(36, 15, O::North | O::South)); // 0x319
        CHECK(railing(2, 54, O::North | O::East)); // 0x320, a corner
        CHECK(std::none_of(objects.begin(), objects.end(), [](const auto& o) { return o.type == "fence"; }));
        auto verdanturf = objects_on("VERDANTURF_TOWN");
        CHECK(std::any_of(verdanturf.begin(), verdanturf.end(), [](const auto& o) { return o.type == "fence"; }));
    }

    TEST_CASE("objects: Lilycove's blue railing and Mauville's logs are their own fences") {
        using O = ObjectInstance;
        // the fence piece at a tile of a map, joined to these neighbours
        auto piece = [](const char* map, int x, int y, const char* type, unsigned joined) {
            auto objects = objects_on(map);
            return std::any_of(objects.begin(), objects.end(), [&](const auto& o) {
                return o.x == x && o.y == y && o.type == type && o.connections == joined;
            });
        };
        CHECK(piece("ROUTE121", 18, 4, "fence.lilycove", O::East | O::West)); // 0x251
        CHECK(piece("ROUTE121", 73, 4, "fence.lilycove", O::East | O::South | O::West)); // 0x341, a tee
        CHECK(piece("LILYCOVE_CITY", 33, 14, "fence.lilycove", O::North | O::East)); // 0x250, a corner
        // where a run going south (0x25a) passes the start of another (0x250), they don't join
        CHECK(piece("ROUTE121", 61, 12, "fence.lilycove", O::North | O::South));
        CHECK(piece("MAUVILLE_CITY", 26, 2, "fence.mauville", O::East | O::West)); // 0x291
        CHECK(piece("MAUVILLE_CITY", 25, 2, "fence.mauville", O::East | O::South)); // 0x280, a corner
        CHECK(piece("ROUTE117", 31, 5, "fence.mauville", O::North | O::East)); // 0x290, a corner
        CHECK(type_at("ROUTE111", {7, 137}) == "fence.mauville"); // 0x291
    }

    TEST_CASE("objects: Route 104 has its shop, cottage, notice board, puddles and beds, and no crates") {
        auto objects = objects_on("ROUTE104");
        using Doors = std::set<Pos>;
        CHECK(doors(objects, "shop.flower", 2) == Doors{{5, 18}}); // PRETTY_PETAL_FLOWER_SHOP
        CHECK(doors(objects, "cottage.briney", 2) == Doors{{17, 50}}); // MR_BRINEYS_HOUSE
        auto piece = [&](Pos at) -> std::string {
            for (const auto& o : objects)
                if (o.covers(at.first, at.second)) return o.type + "#" + o.piece;
            return "";
        };
        CHECK(piece({17, 23}) == "sign.wood#"); // TrainerTipsDoubleBattles
        // the berry trees of map.json grow in the beds' blocked tiles
        for (Pos at : {Pos{34, 6}, Pos{35, 6}, Pos{36, 6}, Pos{22, 41}, Pos{23, 41}, Pos{24, 41}, Pos{3, 22}})
            CHECK(piece(at) == "soil_bed#n");
        for (Pos at : {Pos{3, 23}, Pos{3, 24}, Pos{3, 25}}) CHECK(piece(at) == "soil_bed#middle");
        // the puddle of two overlapping squares: 0x0c8 0x0ca over 0x0d8 0x0d1 0x0ca over 0x0d8 0x0da
        CHECK(piece({28, 2}) == "puddle#nw");
        CHECK(piece({29, 3}) == "puddle#middle");
        CHECK(piece({30, 4}) == "puddle#se");
        // the ways into Petalburg Woods are doors to the game, with only ground in them
        for (Pos at : {Pos{10, 38}, Pos{11, 38}, Pos{32, 42}, Pos{33, 42}}) CHECK(piece(at) == "");
        // the General tileset's inside corner of a ledge (0x06f) is the ledge finder's to draw
        for (const auto& o : objects) {
            if (o.x < 0 || o.y < 0 || o.x >= 40 || o.y >= 80 || Pos{o.x, o.y} == Pos{30, 55}) continue;
            CAPTURE(o.x);
            CAPTURE(o.y);
            CHECK(o.type.find("unknown") == std::string::npos);
        }
        // Route 120's marsh has the same puddles in soggy grass, which the game calls puddle too
        CHECK(type_at("ROUTE120", {10, 28}) == "puddle"); // 0x275
        CHECK(type_at("ROUTE120", {11, 28}) == ""); // 0x291
    }

    TEST_CASE("objects: every bed of soft soil has all its tiles, also where it lies lower in them") {
        // the rows of each bed in the map.bins, a piece for each of its tiles
        struct Bed {
            const char* map;
            int x, y;
            std::vector<std::vector<const char*>> rows;
        };
        const std::vector<const char*> top{"nw_low", "n_low", "n_low", "ne_low"},
            foot{"sw_low", "s_low", "s_low", "se_low"};
        const std::vector<Bed> beds = {
            {"ROUTE120",
             3,
             78,
             {{"nw_low", "n_low", "n_low", "n_low", "n_low", "ne_low"},
              {"sw_low", "s_low", "s_low", "s_low", "s_low", "se_low"}}},
            {"ROUTE119", 7, 22, {top, foot}}, // 0x103 over 0x29b
            {"ROUTE121",
             63,
             13,
             {{"nw_low", "n_low", "n_low", "n_low", "n_low", "ne_low"},
              {"sw_low", "s_low", "s_low", "s_low", "s_low", "se_low"}}}, // 0x103 over 0x2d5
            // Lilycove's corners (0x273 over 0x27b) fill their tiles
            {"ROUTE121", 14, 2, {{"nw_wide", "n", "n", "ne_wide"}, {"sw_wide", "s", "s", "se_wide"}}},
            {"ROUTE123", 11, 3, {{"nw_wide", "ne_wide"}, {"sw_wide", "se_wide"}}},
            {"ROUTE102", 23, 2, {{"nw", "n", "n", "ne"}, {"sw", "s", "s", "se"}}}, // 0x28c over 0x113
            {"ROUTE115",
             30,
             63,
             {{"nw_low", "n_low", "ne_low"}, {"w", "middle", "e"}, {"w", "middle", "e"}, {"sw", "s", "se"}}},
            {"ROUTE114",
             30,
             42,
             {{"nw_low", "n_low", "ne_low"},
              {"w", "middle", "e"},
              {"w", "middle", "e"},
              {"w", "middle", "e"},
              {"sw", "s", "se"}}},
        };
        for (const auto& bed : beds) {
            CAPTURE(bed.map);
            const auto objects = objects_on(bed.map);
            for (size_t j = 0; j < bed.rows.size(); ++j)
                for (size_t i = 0; i < bed.rows[j].size(); ++i) {
                    const int x = bed.x + static_cast<int>(i), y = bed.y + static_cast<int>(j);
                    CAPTURE(x);
                    CAPTURE(y);
                    const auto on = std::ranges::find_if(objects, [&](const auto& o) { return o.covers(x, y); });
                    REQUIRE(on != objects.end());
                    CHECK(on->type == "soil_bed");
                    CHECK(on->piece == bed.rows[j][i]);
                }
        }
    }

    TEST_CASE("objects: a tree whose trunk something in front hides is a tree all the same") {
        // where the map.bins have a canopy (0x1D4 or 0x1D6) over a metatile without its trunk
        auto behind = [](const std::string& map, const std::string& type) {
            std::set<Pos> out;
            for (const auto& o : objects_on(map, true))
                if (o.type == type) out.insert({o.x, o.y});
            return out;
        };
        using Trees = std::set<Pos>;
        // behind the flower shop's roof, and behind evergreens
        CHECK(behind("ROUTE104", "tree.behind") ==
              Trees{{4, 14}, {6, 14}, {32, 25}, {34, 25}, {36, 27}, {2, 28}, {4, 28}, {0, 30}, {38, 31}});
        // behind a house's roof (37 and 39, 4), and evergreens
        CHECK(behind("ROUTE116", "tree.behind") == Trees{{23, 2}, {33, 2}, {31, 4}, {35, 4}, {37, 4}, {39, 4}});
        // the evergreens in front stay: their crowns (0x1ec, 0x1ed) are over the trees' feet
        for (int x : {2, 3, 4, 5}) {
            CHECK(type_at("ROUTE104", {x, 29}) == "evergreen.crown");
            CHECK(type_at("ROUTE104", {x, 30}) == "evergreen");
        }
    }

    TEST_CASE("objects: an evergreen is two tiles tall and stands on the lower one") {
        // Route 120's lawn above the lake, x = 33: a crown (0x00f), two tiles with the foot of one tree and
        // the crown of the next (0x0c6), and a trunk (0x017). Three trees.
        CHECK(type_at("ROUTE120", {33, 79}) == "evergreen.crown");
        for (int y : {80, 81, 82}) CHECK(type_at("ROUTE120", {33, y}) == "evergreen");
        // two tiles, one tree, whose crown hides the foot of the cliff (0x0ce)
        CHECK(type_at("ROUTE120", {34, 85}) == "evergreen.crown");
        CHECK(type_at("ROUTE120", {34, 86}) == "evergreen");
        CHECK_FALSE(Game::of(bpee()).objects.type("evergreen.crown")->drawn);
    }

    TEST_CASE("objects: evergreens on other ground are evergreens, other tilesets' own trees are not") {
        // the General tileset's small tree (0x00e over 0x017) redrawn over other ground:
        CHECK(type_at("ROUTE112", {0, 22}) == "evergreen.crown"); // 0x211: red rock behind it
        CHECK(type_at("ROUTE112", {9, 11}) == "evergreen"); // 0x218: volcanic ground under it
        CHECK(type_at("ROUTE119", {11, 15}) == "evergreen.crown"); // 0x207: water behind it
        CHECK(type_at("ROUTE117", {2, 13}) == "fence"); // 0x040: a fence with a crown before it
        // trees of another shape
        CHECK(type_at("DEWFORD_TOWN", {0, 0}) == "tree.dewford"); // 0x243
        CHECK(type_at("MOSSDEEP_CITY", {31, 6}) == "tree.mossdeep"); // 0x322
    }
}
