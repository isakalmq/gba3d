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

/// The objects on a map as the ROM's map data has it: those whose bottom row is on the map itself, not
/// those of the strips of its neighbours and the border around it in the game's buffer.
const std::vector<ObjectInstance>& objects_on(const char* map) {
    static std::map<std::string, std::vector<ObjectInstance>> cache;
    if (auto it = cache.find(map); it != cache.end()) return it->second;
    const MapGrid grid = grid_of(map);
    auto objects = Game::of(bpee()).objects.find(grid, map, 0);
    const auto [width, height] = grid.map_bounds();
    std::erase_if(objects, [&](const ObjectInstance& o) {
        const int bottom = o.y + o.height - 1;
        return o.x < 0 || o.x + o.width > width || bottom < 0 || bottom >= height;
    });
    return cache[map] = std::move(objects);
}

/// The doors of a type's whole buildings, whose door is in `column` of their bottom row.
std::set<Pos> doors(const std::vector<ObjectInstance>& objects, const std::string& type, int column) {
    std::set<Pos> out;
    for (const auto& o : objects)
        if (o.type == type && !o.fragment) out.insert({o.x + column, o.y + o.height - 1});
    return out;
}

/// "type#piece" of the object that covers a tile, without the # where it has no piece; "" for none.
std::string type_at(const std::vector<ObjectInstance>& objects, Pos at) {
    for (const auto& o : objects)
        if (o.covers(at.first, at.second)) return o.piece.empty() ? o.type : o.type + "#" + o.piece;
    return "";
}

/// The view has nothing but a crate to draw it with.
bool is_crate(const ObjectInstance& o) {
    using Ground = ObjectType::Ground;
    const ObjectType* type = Game::of(bpee()).objects.type(o.type);
    REQUIRE(type);
    if (!type->identified) return true;
    if (o.fragment) return !type->hide_fragments;
    return !type->model && type->drawn && type->ground != Ground::Boulder && type->ground != Ground::Cliff;
}

/// Where the decomp has a type on a map: a building's door (map.json's warps, named after them)
/// in `column` of its bottom row, or the tile of the metatile (map.bin) in the comment.
constexpr int Exactly = -1, AtLeast = -2;
struct Stand {
    const char* map;
    const char* type;
    int column;
    std::set<Pos> at;
    int count = Exactly;   // how many there are, when `at` doesn't list them all
};

/// What covers a tile of a map (type_at).
struct Cover {
    const char* map;
    const char* type;
    std::vector<Pos> at;
};

}  // namespace

TEST_SUITE("rom") {
    TEST_CASE("objects: what stands where the decomp has it") {
        const std::vector<Stand> stands = {
            {"RUSTBORO_CITY", "devon", 4, {{11, 15}}},  // and (12, 15), the other half
            {"RUSTBORO_CITY", "flats.rustboro", 4, {{13, 30}}},  // FLAT1
            {"RUSTBORO_CITY", "school.rustboro", 3, {{27, 34}}},  // POKEMON_SCHOOL
            {"RUSTBORO_CITY", "house.rustboro", 2, {{9, 38}}},  // CUTTERS_HOUSE
            {"RUSTBORO_CITY", "house.rustboro.wide", 2, {{26, 46}}},  // HOUSE3
            {"RUSTBORO_CITY", "apartments.rustboro", 2, {{5, 51}}},  // FLAT2
            {"RUSTBORO_CITY", "cottage.rustboro", 2, {{33, 19}, {30, 28}}},  // HOUSE1, HOUSE2
            {"RUSTBORO_CITY", "tower.rustboro", 0, {}, 1},
            {"RUSTBORO_CITY", "fountain.rustboro", 0, {}, 1},
            {"VERDANTURF_TOWN", "house.verdanturf", 1, {{1, 14}, {17, 15}}},  // FRIENDSHIP_RATERS_HOUSE, HOUSE
            {"VERDANTURF_TOWN", "house.verdanturf.wide", 2, {{10, 14}}},  // WANDAS_HOUSE
            {"VERDANTURF_TOWN", "battle_tent", 2, {{3, 7}}},  // BATTLE_TENT_LOBBY
            {"SLATEPORT_CITY", "battle_tent", 2, {{10, 12}}},
            {"FALLARBOR_TOWN", "battle_tent", 2, {{8, 7}}},
            {"VERDANTURF_TOWN", "planter.roses.long", 0, {{0, 16}}},  // 0x2b4 over 0x2bc
            {"VERDANTURF_TOWN", "planter.roses", 0, {{15, 18}, {16, 18}, {17, 18}}},  // 0x2b3
            {"VERDANTURF_TOWN", "flowers.tall.yellow", 0, {}, 12},
            {"ROUTE117", "flowers.tall.yellow", 0, {}, 22},
            {"ROUTE117", "flowers.tall.pink", 0, {}, 30},
            {"FALLARBOR_TOWN", "house.fallarbor", 1, {{1, 6}}},  // MOVE_RELEARNERS_HOUSE
            {"FALLARBOR_TOWN", "house.fallarbor.telescope", 1, {{6, 17}}},  // COZMOS_HOUSE
            {"FALLARBOR_TOWN", "crater", 0, {{1, 16}}},  // 0x325 to 0x337
            {"FALLARBOR_TOWN", "stone.olive", 0, {{5, 6}, {5, 7}, {11, 6}, {11, 7}}},  // 0x223
            {"FALLARBOR_TOWN", "tree.fallarbor", 0, {{4, 4}}, 9},
            {"ROUTE113", "house.fallarbor.ash", 1, {{33, 5}}},  // GLASS_WORKSHOP
            {"ROUTE114", "house.fallarbor", 1, {{29, 5}}},  // FOSSIL_MANIACS_HOUSE
            {"ROUTE113", "tree.fallarbor", 0, {}, 243},
            {"ROUTE114", "tree.fallarbor", 0, {{3, 13}, {5, 13}}, 96},  // 0x26e 0x2ce; 0x2cf 0x2ce
            {"ROUTE113", "stone.olive", 0, {}, 11},
            {"ROUTE113", "stone.olive.pair", 0, {}, 11},
            {"ROUTE114", "stone.pale", 0, {{15, 42}, {29, 47}, {20, 57}, {27, 62}, {12, 63}, {25, 63}, {15, 72}}},
            {"ROUTE115",
             "stone.pale",
             0,
             {{19, 7}, {27, 7}, {25, 17}, {19, 20}, {20, 21}, {16, 33}, {19, 38}, {28, 38}}},
            {"ROUTE106", "sign.wood", 0, {{59, 13}}, AtLeast},
            {"ROUTE113", "sign.wood", 0, {{58, 4}}, AtLeast},
            {"ROUTE113", "ash_heap", 0, {{71, 2}, {66, 3}, {73, 3}, {22, 5}, {29, 6}}},  // 0x229
            {"ROUTE132", "boulder", 0, {{47, 25}}, AtLeast},  // by its bottom row
            {"MOSSDEEP_CITY", "house.mossdeep", 1, {{28, 9}, {67, 25}, {49, 6}, {19, 10}, {18, 16}}},
            {"MOSSDEEP_CITY", "house.mossdeep.wide", 1, {{36, 24}}},  // GAME_CORNER_1F
            {"MOSSDEEP_CITY", "space_center", 4, {{64, 15}}},  // SPACE_CENTER_1F
            {"MOSSDEEP_CITY", "rock.white", 0, {{57, 21}}},  // 0x300
            {"MOSSDEEP_CITY", "tree.mossdeep.big", 0, {{56, 5}, {42, 14}, {48, 21}, {68, 28}}},  // 0x312
            {"MOSSDEEP_CITY", "tree.mossdeep", 0, {{24, 7}}, 28},
            {"MOSSDEEP_CITY", "tree.mossdeep.water", 0, {{36, 30}}, 31},
            {"ROUTE127", "tree.mossdeep.water", 0, {{12, 17}}, 31},
            {"ROUTE108", "abandoned_ship", 0, {{27, 5}}},
            {"ROUTE108", "abandoned_ship.ramp", 0, {{29, 6}}},
            {"ROUTE108", "water.shallow", 0, {{28, 3}}},
            {"ROUTE108", "shallow_rock", 0, {{32, 3}}, AtLeast},
            {"ROUTE109", "sun_lounger", 0, {{17, 9}}, 17},
            {"ROUTE109", "air_mat", 0, {{9, 10}, {31, 11}, {29, 16}, {26, 20}, {29, 32}, {16, 53}, {17, 53}}},
            {"ROUTE109", "sign.wood", 0, {{29, 10}}},
            {"SLATEPORT_CITY", "house.slateport", 1, {{5, 19}, {21, 44}}},
            {"SLATEPORT_CITY", "house.slateport.wide", 0, {{24, 44}}},
            {"SLATEPORT_CITY", "harbor", 3, {{28, 12}}},
            {"SLATEPORT_CITY", "shipyard", 2, {{26, 38}}},
            {"SLATEPORT_CITY", "fan_club", 2, {{4, 26}}},
            {"SLATEPORT_CITY", "museum", 2, {{30, 26}}},
            {"SLATEPORT_CITY", "lighthouse", 0, {{32, 54}}},
            {"SLATEPORT_CITY", "market.stall", 0, {{2, 43}, {2, 47}, {2, 51}}},
            {"SLATEPORT_CITY", "market.stall.narrow", 0, {{10, 43}, {10, 47}, {10, 51}}},
            {"SLATEPORT_CITY", "market.gate", 0, {{16, 9}, {8, 32}}},
            {"SLATEPORT_CITY", "market.goods.stack", 0, {{4, 34}, {12, 35}, {8, 56}, {9, 56}}},
            {"SLATEPORT_CITY", "sailboat", 0, {{36, 38}, {34, 45}, {35, 49}}},
            {"SLATEPORT_CITY", "sailboat.pair", 0, {{33, 38}}},
            {"SLATEPORT_CITY", "rowboat", 0, {{21, 36}}},
            {"SLATEPORT_CITY", "bollard", 0, {{33, 34}, {37, 34}, {36, 39}, {38, 41}, {31, 47}}},
            {"SLATEPORT_CITY", "bush.round", 0, {}, 10},
            {"SLATEPORT_CITY", "sea_wall", 0, {}, 104},
            {"SLATEPORT_CITY", "sea_wall.cliff", 0, {}, 32},
            {"ROUTE109", "house.seashore", 2, {{12, 5}}},
            {"DEWFORD_TOWN", "house.dewford", 1, {{17, 14}, {8, 8}}},  // HOUSE1, HOUSE2
            {"DEWFORD_TOWN", "hall.dewford", 2, {{3, 3}}},  // HALL
            {"DEWFORD_TOWN", "bridge", 0, {{11, 9}, {12, 9}, {13, 9}, {11, 10}, {12, 10}, {13, 10}}},
            {"DEWFORD_TOWN", "rock.brown", 0, {{18, 15}, {13, 18}, {19, 18}}},  // 0x0e2
            {"ROUTE105", "tree.dewford", 0, {}, 53},
            {"ROUTE106", "tree.dewford", 0, {}, 42},
            {"ROUTE107", "tree.dewford", 0, {}, 65},
            {"ROUTE106", "rock.brown", 0, {{53, 12}, {51, 13}, {51, 15}}},
            {"ROUTE111", "rock.brown", 0, {}, 32},
            {"MAUVILLE_CITY", "house.mauville", 1, {{19, 14}}},  // HOUSE2
            {"MAUVILLE_CITY", "house.mauville.iron", 1, {{32, 14}}},  // HOUSE1
            {"MAUVILLE_CITY", "shop.bikes", 1, {{35, 5}}},  // BIKE_SHOP
            {"MAUVILLE_CITY", "game_corner", 3, {{8, 13}}},  // GAME_CORNER
            {"MAUVILLE_CITY", "house.mauville.flat", 0, {{36, 15}}},
            {"MAUVILLE_CITY", "bikes.parked", 0, {{26, 3}, {30, 3}, {26, 4}, {30, 4}}},
            {"ROUTE110", "gate.cycling_road", 1, {{15, 16}, {16, 88}}},
            {"ROUTE110", "gate.cycling_road", 4, {{18, 16}, {19, 88}}},
            {"ROUTE110", "house.trick", 2, {{11, 66}}},  // TRICK_HOUSE_ENTRANCE
            {"ROUTE111", "house.winstrate", 2, {{13, 113}}},
            {"ROUTE118", "house.mauville.shut", 0, {{0, 17}}},
            {"LAVARIDGE_TOWN", "house.petalburg", 1, {{12, 15}, {16, 15}}},
            {"LAVARIDGE_TOWN", "poke_mart", 1, {{15, 5}}},
            {"LAVARIDGE_TOWN", "pokemon_center", 1, {{9, 6}}},
            {"LAVARIDGE_TOWN", "gym", 3, {{5, 15}}},
            {"LAVARIDGE_TOWN", "duckboard.steps", 0, {{9, 2}}},  // the Center's back door
            {"LAVARIDGE_TOWN", "hot_spring", 0, {{2, 6}}},
            {"LAVARIDGE_TOWN", "hot_spring.steps", 0, {{6, 2}}},
            {"LAVARIDGE_TOWN", "duckboard", 0, {{6, 1}, {7, 1}, {8, 1}, {9, 1}}},
            {"LAVARIDGE_TOWN", "duckboard.post", 0, {{8, 3}}},
            {"LAVARIDGE_TOWN", "sand_bath", 0, {{3, 8}, {5, 8}}},
            {"LAVARIDGE_TOWN", "steam", 0, {{3, 4}, {6, 4}, {4, 3}, {5, 5}, {6, 7}, {2, 7}}},
            {"BATTLE_FRONTIER_OUTSIDE_WEST", "frontier_house", 1, {{44, 5}}},  // SCOTTS_HOUSE
            {"BATTLE_FRONTIER_OUTSIDE_WEST", "frontier_lounge", 1, {{53, 44}, {5, 20}}},  // LOUNGE4, LOUNGE7
            {"BATTLE_FRONTIER_OUTSIDE_EAST", "frontier_house", 1, {{65, 31}}},  // LOUNGE3
            {"BATTLE_FRONTIER_OUTSIDE_EAST",
             "frontier_lounge",
             1,
             {{4, 44}, {5, 8}, {14, 51}}},  // LOUNGE1, LOUNGE6, LOUNGE8
            {"BATTLE_FRONTIER_OUTSIDE_WEST", "frontier_arch", 0, {{24, 50}, {24, 55}, {24, 60}}},
            {"EVER_GRANDE_CITY", "pokemon_league", 5, {{18, 5}}},
            {"EVER_GRANDE_CITY", "pokemon_center", 1, {{27, 48}}},
            {"EVER_GRANDE_CITY", "pokemon_league.porch", 0, {{16, 6}}},
            {"EVER_GRANDE_CITY", "gate.league", 0, {{15, 15}}},
            {"EVER_GRANDE_CITY", "gate.league.narrow", 0, {{24, 23}}},
            {"SOOTOPOLIS_CITY", "house.sootopolis", 1, {{45, 6}, {48, 25}, {9, 26}, {53, 28}, {8, 35}, {51, 36}}},
            {"SOOTOPOLIS_CITY", "tower.sootopolis", 1, {{9, 6}, {9, 17}, {44, 17}}},  // HOUSE1, HOUSE3, HOUSE4
            {"SOOTOPOLIS_CITY", "pokemon_center", 1, {{43, 31}}},
            {"SOOTOPOLIS_CITY", "poke_mart", 1, {{17, 29}}},
            {"SOOTOPOLIS_CITY", "gym", 3, {{31, 32}}},
            {"SOOTOPOLIS_CITY", "house.sootopolis.shutters", 1, {{31, 4}, {57, 20}, {5, 21}}},
            {"SOOTOPOLIS_CITY", "house.sootopolis.diamond", 1, {{3, 9}, {2, 27}}},
            {"SOOTOPOLIS_CITY", "tower.sootopolis.shutters", 1, {{23, 5}, {55, 5}, {53, 12}}},
            {"SOOTOPOLIS_CITY", "tower.sootopolis.diamond", 1, {{28, 4}, {52, 4}, {54, 19}, {1, 20}, {54, 37}}},
            {"SOOTOPOLIS_CITY", "gate.sootopolis", 2, {{31, 18}}},
            {"SOOTOPOLIS_CITY", "post.sootopolis", 0, {{30, 19}, {32, 19}, {30, 20}, {32, 20}}},  // 0x280
            {"SOOTOPOLIS_CITY", "stairs.sootopolis", 0, {}, 52},  // 0x244, 0x245
            {"SOOTOPOLIS_CITY", "wall.sootopolis", 0, {}, 130},  // 0x240 to 0x242, 0x246 and so on
            {"SOOTOPOLIS_CITY",
             "wall.sootopolis.steps",
             0,
             {{8, 8}, {10, 8}, {28, 8}, {31, 8}, {24, 15}, {27, 15}, {24, 19}, {27, 19}}},
            {"LILYCOVE_CITY", "house.lilycove", 1, {{36, 6}, {42, 6}, {55, 15}, {11, 22}, {12, 14}}},
            {"LILYCOVE_CITY", "house.lilycove.wide", 2, {{39, 14}}},  // POKEMON_TRAINER_FAN_CLUB
            {"LILYCOVE_CITY", "department_store", 4, {{27, 6}}},  // DEPARTMENT_STORE_1F
            {"LILYCOVE_CITY", "contest_hall", 3, {{23, 24}}},  // CONTEST_LOBBY
            {"LILYCOVE_CITY", "motel", 1, {{37, 24}}},  // COVE_LILY_MOTEL_1F
            {"LILYCOVE_CITY", "harbor.lilycove", 3, {{12, 32}}},  // HARBOR
            {"LILYCOVE_CITY", "museum.lilycove", 4, {{11, 6}}},
            {"LILYCOVE_CITY", "museum.steps.upper", 0, {{11, 7}}},  // 0x21a
            {"LILYCOVE_CITY", "museum.steps.lower", 1, {{11, 8}}},  // 0x222
            {"LILYCOVE_CITY", "beacon", 0, {{61, 34}}},  // 0x2a2
            {"PACIFIDLOG_TOWN", "house.pacifidlog", 1, {{16, 13}, {3, 22}, {12, 24}, {2, 12}, {17, 21}}},
            {"PACIFIDLOG_TOWN", "pokemon_center", 1, {{8, 15}}},
            {"PACIFIDLOG_TOWN", "sign", 0, {{7, 16}}},  // PacifidlogTown_EventScript_TownSign
            {"PACIFIDLOG_TOWN", "raft.steps", 0, {{3, 15}, {16, 15}, {8, 18}, {3, 24}, {17, 23}, {12, 26}}},
            {"ROUTE112", "cable_car.station", 1, {{28, 27}}},  // ROUTE112_CABLE_CAR_STATION
            {"MT_CHIMNEY", "cable_car.station", 3, {{17, 36}}},
            {"ROUTE121", "safari_entrance", 2, {{37, 5}}},  // ROUTE121_SAFARI_ZONE_ENTRANCE
            {"ROUTE119", "weather_institute", 4, {{6, 32}}},  // WEATHER_INSTITUTE_1F
            {"ROUTE111", "mirage_tower", 1, {{19, 58}}},
            {"ROUTE111", "trainer_hill.gate", 0, {{31, 113}}},
            {"ROUTE111", "trainer_hill", 2, {{31, 110}}},
            {"ROUTE111", "house.petalburg", 1, {{26, 18}}},
            {"ROUTE114", "house.petalburg.wide", 2, {{27, 36}}},
            {"ROUTE116", "house.petalburg.wide", 2, {{38, 8}}},
            {"ROUTE117", "house.petalburg", 1, {{51, 5}}},
            {"ROUTE119", "house.petalburg", 1, {{33, 109}}},
            {"ROUTE123", "house.petalburg", 1, {{22, 6}}},
            {"ROUTE124", "house.petalburg", 1, {{70, 48}}},
            {"SAFARI_ZONE_SOUTHWEST", "house.petalburg", 1, {{29, 7}}},
            {"ROUTE104", "shop.flower", 2, {{5, 18}}},  // PRETTY_PETAL_FLOWER_SHOP
            {"ROUTE104", "cottage.briney", 2, {{17, 50}}},  // MR_BRINEYS_HOUSE
            {"ROUTE110", "flowers", 0, {{33, 25}, {34, 27}}, AtLeast},  // 0x206
            {"ROUTE110",
             "sea_wall",
             0,
             {{15, 38}, {15, 42}, {20, 68}, {20, 72}},
             178},  // beside the Cycling Road: 0x357, 0x367
            {"DEWFORD_TOWN", "tree.dewford", 0, {{0, 0}, {0, 5}, {9, 5}, {10, 5}, {16, 18}}, 58},
            {"ROUTE110", "tree.secret", 0, {{16, 25}}},  // the secret_base bg events of the map.json's, from here on
            {"ROUTE111", "tree.secret", 0, {{13, 19}}},
            {"ROUTE114", "tree.secret", 0, {{11, 27}}},
            {"ROUTE115", "tree.secret", 0, {{7, 20}}},
            {"ROUTE118", "tree.secret", 0, {{46, 5}}},
            {"ROUTE119", "tree.secret", 0, {{18, 76}}},
            {"ROUTE121", "tree.secret", 0, {{42, 7}}},
            {"ROUTE111", "cave.secret", 0, {{24, 36}, {27, 27}, {33, 34}, {34, 50}, {35, 1}, {35, 31}}},
            {"ROUTE116", "cave.secret", 0, {{55, 15}, {56, 6}, {71, 4}, {79, 11}}},
            {"ROUTE118", "cave.secret", 0, {{29, 5}, {47, 14}, {67, 6}}},
            {"ROUTE119", "cave.secret", 0, {{16, 28}, {16, 81}, {26, 81}}},
            {"ROUTE120", "cave.secret", 0, {{18, 12}, {28, 62}, {30, 62}}},
            {"ROUTE121", "cave.secret", 0, {{18, 13}, {40, 11}}},
            {"ROUTE123", "cave.secret", 0, {{47, 3}, {49, 3}, {57, 5}}},
            {"ROUTE125", "cave.secret", 0, {{7, 25}, {24, 32}, {53, 10}, {55, 11}}},
            {"ROUTE127", "cave.secret", 0, {{45, 24}, {59, 67}, {59, 72}, {61, 21}, {67, 63}}},
            {"ROUTE113", "cave.secret", 0, {{49, 8}}},
            {"ROUTE114", "cave.secret", 0, {{9, 47}, {11, 62}, {19, 70}, {30, 51}, {32, 57}}},
            {"ROUTE115",
             "cave.secret",
             0,
             {{8, 30}, {20, 53}, {21, 18}, {23, 8}, {25, 24}, {26, 15}, {32, 6}, {32, 39}, {32, 46}}},
            {"ROUTE111", "stairs.rock", 0, {{29, 6}, {29, 7}, {17, 36}, {17, 37}}},  // 0x0e8
            {"ROUTE115", "stairs.rock", 0, {{28, 8}, {28, 9}}},
            {"ROUTE119", "stairs.rock", 0, {{6, 54}, {6, 55}}},
            {"ROUTE104",
             "tree.behind",
             0,
             {{4, 15},
              {6, 15},
              {32, 26},
              {34, 26},
              {36, 28},
              {2, 29},
              {4, 29},
              {0, 31},
              {38, 32}}},  // a canopy (0x1d4, 0x1d6) over a metatile without its trunk
            {"ROUTE116", "tree.behind", 0, {{23, 3}, {33, 3}, {31, 5}, {35, 5}, {37, 5}, {39, 5}}},
        };
        for (const auto& s : stands) {
            CAPTURE(s.map);
            CAPTURE(s.type);
            const auto found = doors(objects_on(s.map), s.type, s.column);
            if (s.count == Exactly) CHECK(found == s.at);
            else CHECK(std::ranges::includes(found, s.at));
            if (s.count >= 0) CHECK(found.size() == static_cast<size_t>(s.count));
        }
        const std::vector<Cover> covers = {
            {"BATTLE_FRONTIER_OUTSIDE_WEST", "battle_dome", {{19, 17}}},  // BATTLE_DOME_LOBBY
            {"BATTLE_FRONTIER_OUTSIDE_WEST", "battle_factory", {{11, 38}}},  // BATTLE_FACTORY_LOBBY
            {"BATTLE_FRONTIER_OUTSIDE_WEST", "battle_pike", {{42, 27}}},  // BATTLE_PIKE_LOBBY
            {"BATTLE_FRONTIER_OUTSIDE_WEST", "reception_gate", {{26, 65}}},  // RECEPTION_GATE
            {"BATTLE_FRONTIER_OUTSIDE_WEST", "frontier_house.wide", {{45, 44}}},  // LOUNGE2
            {"BATTLE_FRONTIER_OUTSIDE_WEST", "poke_mart", {{51, 51}}},  // MART
            {"BATTLE_FRONTIER_OUTSIDE_EAST", "battle_tower", {{16, 14}}},  // BATTLE_TOWER_LOBBY
            {"BATTLE_FRONTIER_OUTSIDE_EAST", "battle_arena", {{39, 29}}},  // BATTLE_ARENA_LOBBY
            {"BATTLE_FRONTIER_OUTSIDE_EAST", "battle_palace", {{45, 55}}},
            {"BATTLE_FRONTIER_OUTSIDE_EAST", "battle_pyramid", {{58, 14}}},  // BATTLE_PYRAMID_LOBBY
            {"BATTLE_FRONTIER_OUTSIDE_EAST", "ranking_hall", {{35, 12}}},  // RANKING_HALL
            {"BATTLE_FRONTIER_OUTSIDE_EAST", "exchange_corner", {{10, 28}}},  // EXCHANGE_SERVICE_CORNER
            {"BATTLE_FRONTIER_OUTSIDE_EAST", "frontier_house.wide", {{22, 51}}},  // LOUNGE5
            {"BATTLE_FRONTIER_OUTSIDE_EAST", "pokemon_center", {{3, 51}}},  // POKEMON_CENTER_1F
            {"VERDANTURF_TOWN", "flowers.tall.yellow", {{7, 6}}},  // 0x211
            {"ROUTE114", "waterfall", {{9, 10}}},  // the same fall elsewhere: 0x0bb
            {"ROUTE119", "waterfall", {{21, 82}}},  // 0x0b9
            {"ROUTE120", "cave_entrance", {{19, 23}}},  // the warp to SCORCHED_SLAB
            {"ROUTE113", "cave.secret", {{49, 8}}},  // 0x1a0, 0x1a8 or 0x1b0
            {"ROUTE114", "cave.secret", {{9, 47}}},  // 0x208
            {"ROUTE111", "fence.mauville", {{7, 137}}},  // 0x291
            {"ROUTE120", "puddle", {{10, 28}}},  // 0x275
            {"ROUTE120", "", {{11, 28}}},  // 0x291
            {"ROUTE120", "evergreen.crown", {{33, 79}, {34, 85}}},
            {"ROUTE120", "evergreen", {{34, 86}}},
            {"ROUTE112", "evergreen.crown", {{0, 22}}},  // 0x211: red rock behind it
            {"ROUTE112", "evergreen", {{9, 11}}},  // 0x218: volcanic ground under it
            {"ROUTE119", "evergreen.crown", {{11, 15}}},  // 0x207: water behind it
            {"ROUTE117", "fence", {{2, 13}}},  // 0x040: a fence with a crown before it
            {"DEWFORD_TOWN", "tree.dewford", {{0, 0}}},  // 0x243
            {"MOSSDEEP_CITY", "tree.mossdeep", {{31, 6}}},  // 0x322
            {"BATTLE_FRONTIER_OUTSIDE_WEST",
             "sea_wall.flag",
             {{23, 32}, {23, 35}, {23, 38}, {23, 41}, {6, 47}, {6, 50}, {45, 54}}},  // 0x3f5
            {"ROUTE112", "", {{6, 46}, {7, 46}}},  // blocked grass between the trees (0x209)
            {"ROUTE111",
             "boulder",
             {{18, 42},
              {29, 46},
              {12, 51},
              {34, 55},
              {35, 68},
              {25, 82},
              {32, 82},
              {23, 86},
              {34, 86},
              {3, 92}}},  // 0x24b and, on pale grass, 0x21b
            {"ROUTE111",
             "rock.brown",
             {{19, 95}, {22, 95}, {3, 96}, {21, 97}, {12, 98}, {6, 99}, {10, 101}, {13, 102}}},  // 0x0e1
            {"ROUTE104", "sign.wood", {{17, 23}}},  // TrainerTipsDoubleBattles
            {"ROUTE104",
             "soil_bed#n",
             {{34, 6}, {35, 6}, {36, 6}, {22, 41}, {23, 41}, {24, 41}, {3, 22}}},  // map.json's berry trees
            {"ROUTE104", "soil_bed#middle", {{3, 23}, {3, 24}, {3, 25}}},
            {"ROUTE104", "puddle#nw", {{28, 2}}},  // two overlapping squares: 0x0c8 0x0ca over 0x0d8 0x0d1 0x0ca
            {"ROUTE104", "puddle#middle", {{29, 3}}},
            {"ROUTE104", "puddle#se", {{30, 4}}},
            {"ROUTE104",
             "",
             {{10, 38}, {11, 38}, {32, 42}, {33, 42}}},  // the ways into Petalburg Woods: doors to the game
            {"ROUTE104", "evergreen.crown", {{2, 29}, {3, 29}, {4, 29}, {5, 29}}}, // 0x1ec, 0x1ed, over the trees' feet
            {"ROUTE104", "evergreen", {{2, 30}, {3, 30}, {4, 30}, {5, 30}}},
            {"ROUTE120",
             "evergreen",
             {{33, 80}, {33, 81}, {33, 82}}}, // the foot of one and the crown of the next (0x0c6), a trunk (0x017)
        };
        for (const auto& c : covers)
            for (Pos at : c.at) {
                CAPTURE(c.map);
                CAPTURE(at.first);
                CAPTURE(at.second);
                const auto found = type_at(objects_on(c.map), at);
                // the piece only matters where the table names one
                CHECK((std::string(c.type).find('#') != std::string::npos ? found : found.substr(0, found.find('#'))) ==
                      c.type);
            }
        CHECK_FALSE(Game::of(bpee()).objects.type("evergreen.crown")->drawn);
    }

    TEST_CASE("objects: no crates are left in the towns, the cities and on the routes") {
        for (const auto& [name, heights] : Game::of(bpee()).heights.maps) {
            // the rest (the sea bed, Mt. Chimney, the Safari Zone...) still have some
            if (!name.starts_with("ROUTE") && !name.starts_with("BATTLE_FRONTIER") && !name.ends_with("_TOWN") &&
                (!name.ends_with("_CITY") || name.starts_with("UNDERWATER")))
                continue;
            for (const auto& o : objects_on(name.c_str())) {
                CAPTURE(name);
                CAPTURE(o.type);
                CAPTURE(o.x);
                CAPTURE(o.y);
                CHECK_FALSE(is_crate(o));
            }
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

    TEST_CASE("objects: Route 114's log bridge and pale rocks, and no crates left") {
        using Doors = std::set<Pos>;
        const Game& game = Game::of(bpee());
        auto objects = objects_on("ROUTE114");
        Doors bridge; // map.bin: 0x2c0 0x28b 0x28b 0x2c1 and twelve rows of 0x2c8 0x293 0x293 0x2c9
        for (int y = 21; y <= 33; y++)
            for (int x = 19; x <= 22; x++) bridge.insert({x, y});
        CHECK(doors(objects, "bridge.logs", 0) == bridge);
        for (auto [x, y] : bridge) {
            auto deck = game.heights.deck_at("ROUTE114", x, y);
            REQUIRE(deck);
            CHECK(deck->height == game.heights.at("ROUTE114", x, 34)); // level with the grass it leads to
        }
    }

    TEST_CASE("objects: each piece of Fallarbor's sprouts and Route 109's parasols") {
        // map.bin: sprouts in the north-east (0x29f), the south-west (0x2a7) or both, and the left of a
        // parasol's bottom row, 0x2f2, 0x2f4 and 0x2f6
        auto pieces = [](const char* map, const std::string& type) {
            std::map<std::string, std::set<Pos>> out;
            for (const auto& o : objects_on(map))
                if (o.type == type) out[o.piece].insert({o.x, o.y + o.height - 1});
            return out;
        };
        auto sprouts = pieces("FALLARBOR_TOWN", "sprout");
        CHECK(sprouts["ne"].size() == 13);
        CHECK(sprouts["sw"].size() == 2);
        CHECK(pieces("ROUTE113", "sprout")["both"].size() == 7);
        auto parasols = pieces("ROUTE109", "parasol");
        CHECK(parasols["blue"] == std::set<Pos>{{24, 5}, {18, 6}, {11, 10}, {16, 57}});
        CHECK(parasols["red"].size() == 7);
        CHECK(parasols["red"].contains({27, 31}));
        CHECK(parasols["green"] == std::set<Pos>{{13, 16}, {27, 17}, {20, 19}});
        for (const char* type : {"sun_lounger", "air_mat"})
            CHECK(Game::of(bpee()).objects.type(type)->stand_height > 0);
    }

    TEST_CASE("objects: how many tiles of Ever Grande each wall, flower and fall covers") {
        std::map<std::string, int> tiles;
        for (const auto& o : objects_on("EVER_GRANDE_CITY")) tiles[o.type] += o.width * o.height;
        CHECK(tiles["wall.cobble"] == 77); // 0x232 to 0x237, 0x23a, 0x263 and 0x273 in map.bin
        CHECK(tiles["bush.round"] == 26); // 0x220, 0x23b and 0x23f
        CHECK(tiles["flowers.low.pink"] == 221); // 0x288 to 0x28f and 0x298 to 0x29f
        CHECK(tiles["flowers.low.yellow"] == 120); // 0x290 to 0x297 and 0x2a0 to 0x2a7
        CHECK(tiles["waterfall"] == 96); // twelve wide: 0x0bb, 0x0b3 and 0x0bc over seven rows of 0x0b9
        CHECK(tiles["waterfall.foam"] == 12); // 0x0c1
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

    TEST_CASE("objects: all that people walk on in Pacifidlog is raft, steps or logs, and logs lie in twos") {
        using Doors = std::set<Pos>;
        const auto grid = grid_of("PACIFIDLOG_TOWN");
        const auto objects = objects_on("PACIFIDLOG_TOWN");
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
    }

    TEST_CASE("objects: the cable of the cable car, from its station up the mountain") {
        // The heads of the pylons are 0x254 and 0x255. The cable leaves the map at its west edge, (0, 13)
        // and (0, 14), four tiles from the last of them.
        using Spans = std::set<std::pair<Pos, Pos>>;
        auto spans = [&](const char* map) {
            Spans out;
            std::vector<CableSpan> loose;
            const auto on = objects_on(map);
            for (const auto& s : Game::of(bpee()).objects.cables(grid_of(map), on)) {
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
        // the other end, on Mt. Chimney: one pylon
        auto [there, down] = spans("MT_CHIMNEY");
        CHECK(there == Spans{{{14, 32}, {28, 33}}, {{28, 33}, {28, 33}}});
        REQUIRE(down.size() == 1);
        CHECK(down[0].east == doctest::Approx(11.5));
        CHECK(down[0].south > 5);
    }

    TEST_CASE("objects: the shrubs secret bases are made in") {
        // each shrub's inner tiles are secret_base bg events of the map.json's (SECRET_BASE_SHRUB);
        // "four" where two of them are
        using Shrubs = std::map<Pos, std::string>;
        auto shrubs = [](const char* map) {
            Shrubs out;
            for (const auto& o : objects_on(map))
                if (o.type == "shrub.secret") out[{o.x + 1, o.y}] = o.fragment ? "fragment" : o.piece;
            return out;
        };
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
    }

    TEST_CASE("objects: Route 119's rails run the way of their metatiles' behaviour") {
        // metatile_behaviors.h: 0xd3 and 0xd5
        // (MB_ISOLATED_VERTICAL_RAIL, MB_VERTICAL_RAIL) north, 0xd4 and 0xd6 (the horizontal ones) east.
        // A row of water at their south end has the behaviour too, but the water's elevation.
        const MapGrid grid = grid_of("ROUTE119");
        std::map<Pos, std::string> rails, expected;
        for (const auto& o : objects_on("ROUTE119"))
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

    TEST_CASE("objects: each town's fences are its own, and join their neighbours") {
        using O = ObjectInstance;
        auto joined = [](const char* map, Pos at, const char* type) -> unsigned {
            for (const auto& o : objects_on(map))
                if (Pos{o.x, o.y} == at && o.type == type) return o.connections;
            return 0;
        };
        CHECK(joined("RUSTBORO_CITY", {25, 7}, "fence.rustboro") == (O::East | O::West)); // 0x2a7
        CHECK(joined("RUSTBORO_CITY", {36, 15}, "fence.rustboro") == (O::North | O::South)); // 0x319
        CHECK(joined("RUSTBORO_CITY", {2, 54}, "fence.rustboro") == (O::North | O::East)); // 0x320
        CHECK(joined("ROUTE121", {18, 4}, "fence.lilycove") == (O::East | O::West)); // 0x251
        CHECK(joined("ROUTE121", {73, 4}, "fence.lilycove") == (O::East | O::South | O::West)); // 0x341
        CHECK(joined("LILYCOVE_CITY", {33, 14}, "fence.lilycove") == (O::North | O::East)); // 0x250
        // where a run going south (0x25a) passes the start of another (0x250), they don't join
        CHECK(joined("ROUTE121", {61, 12}, "fence.lilycove") == (O::North | O::South));
        CHECK(joined("MAUVILLE_CITY", {26, 2}, "fence.mauville") == (O::East | O::West)); // 0x291
        CHECK(joined("MAUVILLE_CITY", {25, 2}, "fence.mauville") == (O::East | O::South)); // 0x280
        CHECK(joined("ROUTE117", {31, 5}, "fence.mauville") == (O::North | O::East)); // 0x290
        CHECK(doors(objects_on("RUSTBORO_CITY"), "fence", 0).empty());
        CHECK_FALSE(doors(objects_on("VERDANTURF_TOWN"), "fence", 0).empty());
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
}
