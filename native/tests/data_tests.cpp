// The game data (native/data/bpee.json), text decoding, and ledges and objects on hand-made
// grids: no ROM needed.
#include <algorithm>
#include <map>
#include <sstream>
#include <string>
#include <vector>

#include "data.hpp"
#include "game.hpp"
#include "heights.hpp"
#include "game_data.hpp"
#include "nlohmann/json.hpp"
#include "ledges.hpp"
#include "map_features.hpp"
#include "objects.hpp"
#include "tiles.hpp"
#include "rom.hpp"
#include "support.hpp"
#include "text.hpp"

using namespace emerald;
using emerald::test::bpee;

namespace {

/// ASCII text in the game's encoding, ending in EOS.
std::vector<uint8_t> encode(const std::string& text, const Data& d) {
    std::vector<uint8_t> out;
    for (char ch : text) {
        int code = -1;
        for (auto& [c, s] : d.charset.chars)
            if (s == std::string(1, ch) && c < 0x100 && (code < 0 || c < code)) code = c;
        REQUIRE_MESSAGE(code >= 0, "no code for '" << ch << "'");
        out.push_back(static_cast<uint8_t>(code));
    }
    out.push_back(0xFF);
    return out;
}

MapFeature ledge(int x, int y, Dir f, LedgeShape shape = LedgeShape::Straight) {
    return {FeatureKind::Ledge, x, y, f, shape};
}

/// A map grid from rows: '.' open, '#' blocked, 'S'/'N'/'E'/'W' ledges dropping that way,
/// 'a'/'b'/'c'/'d' the outside corners south-east, north-east, north-west, south-west.
MapGrid ledge_grid(const std::vector<std::string>& rows) {
    const Data& d = bpee();
    std::map<char, std::string> beh = {
        {'S', "MB_JUMP_SOUTH"},     {'N', "MB_JUMP_NORTH"},     {'E', "MB_JUMP_EAST"},      {'W', "MB_JUMP_WEST"},
        {'a', "MB_JUMP_SOUTHEAST"}, {'b', "MB_JUMP_NORTHEAST"}, {'c', "MB_JUMP_NORTHWEST"}, {'d', "MB_JUMP_SOUTHWEST"},
        {'#', "MB_NORMAL"},         {'.', "MB_NORMAL"},
    };
    int h = static_cast<int>(rows.size()), w = static_cast<int>(rows[0].size()), O = gen3::MapOffset;
    MapGrid g;
    g.width = w + 2 * O + 1;
    g.height = h + 2 * O;
    g.blocks.assign(static_cast<size_t>(g.width) * static_cast<size_t>(g.height), gen3::GridUndefined);
    g.behaviors.assign(g.blocks.size(), 0);
    g.data = &d;
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            size_t k = static_cast<size_t>(y + O) * static_cast<size_t>(g.width) + static_cast<size_t>(x + O);
            char c = rows[y][x];
            g.blocks[k] = static_cast<uint16_t>(0x001 | (c == '.' ? 0 : 1) << 10 | 3 << 12);
            g.behaviors[k] = static_cast<uint8_t>(d.behavior(beh.at(c)));
        }
    return g;
}

/// Rows turned a quarter counter-clockwise (south becomes east), ledges with them.
std::vector<std::string> turn(const std::vector<std::string>& rows) {
    std::map<char, char> map = {{'S', 'E'}, {'E', 'N'}, {'N', 'W'}, {'W', 'S'},
                                {'a', 'b'}, {'b', 'c'}, {'c', 'd'}, {'d', 'a'}};
    int h = static_cast<int>(rows.size()), w = static_cast<int>(rows[0].size());
    std::vector<std::string> out(w, std::string(h, ' '));
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            char c = rows[y][x];
            out[w - 1 - x][y] = map.contains(c) ? map[c] : c;   // (x, y) -> (y, w-1-x)
        }
    return out;
}

void sort_by_position(std::vector<MapFeature>& f) {
    std::sort(f.begin(), f.end(),
              [](const MapFeature& a, const MapFeature& b) { return std::pair{a.x, a.y} < std::pair{b.x, b.y}; });
}

}  // namespace

namespace {
/// A General map grid (Petalburg secondary by default) from rows of hex metatile ids ("1dc 1dd"), every tile blocked.
MapGrid metatile_grid(const std::vector<std::string>& rows, const std::string& secondary = "gTileset_Petalburg") {
    const Data& d = bpee();
    MapGrid g;
    g.data = &d;
    g.primary_tileset = d.symbol("gTileset_General");
    for (auto& [addr, name] : d.tileset_names)
        if (name == secondary) g.secondary_tileset = addr;
    std::vector<std::vector<int>> ids;
    for (const auto& r : rows) {
        std::stringstream in(r);
        ids.emplace_back();
        for (std::string id; in >> id;) ids.back().push_back(std::stoi(id, nullptr, 16));
    }
    int O = gen3::MapOffset, h = static_cast<int>(ids.size()), w = static_cast<int>(ids[0].size());
    g.width = w + 2 * O + 1;
    g.height = h + 2 * O;
    g.blocks.assign(static_cast<size_t>(g.width) * static_cast<size_t>(g.height), gen3::GridUndefined);
    g.behaviors.assign(g.blocks.size(), 0);
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++)
            g.blocks[static_cast<size_t>(y + O) * g.width + x + O] = static_cast<uint16_t>(ids[y][x] | 1 << 10);
    return g;
}

const ObjectInstance* object_at(const std::vector<ObjectInstance>& found, int x, int y) {
    for (const auto& o : found)
        if (o.x == x && o.y == y) return &o;
    return nullptr;
}
}  // namespace

TEST_SUITE("data") {
    TEST_CASE("the data has the expected symbols") {
        const Data& d = bpee();
        CHECK(d.game_code == "BPEE");
        CHECK(d.symbol("gObjectEvents") == 0x02037350u);
        CHECK(d.symbol("gSaveBlock1Ptr") == 0x03005D8Cu);
        CHECK(d.map_name(0, 9) == "LITTLEROOT_TOWN");
    // a ledge jump is told by the object's movement action (MOVEMENT_ACTION_JUMP_2_DOWN)
        CHECK(d.ledge_jumps.at(d.movement_actions.at("JUMP_2_DOWN")) == Dir::South);
    }

    TEST_CASE("the symbols and constants the bridge reads are resolved when the data is parsed") {
        const Data& d = bpee();
    // the addresses from pokeemerald.sym, as above; the constants from the decomp
        CHECK(d.symbols.gObjectEvents == 0x02037350u);
        CHECK(d.symbols.gSaveBlock1Ptr == 0x03005D8Cu);
        CHECK(d.symbols.HBlankCB_Mugshots == d.symbol("HBlankCB_Mugshots"));
        CHECK(d.consts.NUM_BADGES == 8);
        CHECK(d.consts.FLAG_SYS_B_DASH == 0x860 + 0x60);    // include/constants/flags.h
    }

    TEST_CASE("data that lacks a symbol the bridge reads fails to parse, naming it") {
        auto root = nlohmann::json::parse(bpee_json);
        root["symbols"].erase("HBlankCB_Mugshots");
        root["constants"].erase("NUM_BADGES");
        try {
            Data::parse(root.dump());
            FAIL("parsed");
        } catch (const std::runtime_error& e) {
            std::string what = e.what();
            CHECK(what.find("symbol HBlankCB_Mugshots") != std::string::npos);
            CHECK(what.find("constant NUM_BADGES") != std::string::npos);
        }
    }

    TEST_CASE("text decodes with its control codes") {
        const Data& d = bpee();
        auto raw = encode("Hi PROF.", d);
        raw.pop_back();   // EOS
        for (uint8_t b : {0xFC, 0x01, 0x02, 0xFB}) raw.push_back(b);   // a colour, then a new page
        for (uint8_t b : encode("Bye", d)) raw.push_back(b);
        CHECK(decode_text(raw.data(), raw.size(), d.charset) == "Hi PROF.\n\nBye");
        CHECK(decode_text(raw.data(), raw.size(), d.charset, 2) == "Hi");
    }

    TEST_CASE("text keeps the keypad icons") {
    // gText_PickNextCancel (src/strings.c): "{DPAD_UPDOWN}PICK {A_BUTTON}NEXT {B_BUTTON}CANCEL",
    // DPAD_UPDOWN = F8 0A, A_BUTTON = F8 00, B_BUTTON = F8 01 (charmap.txt)
        const Data& d = bpee();
        std::vector<uint8_t> raw = {0xF8, 0x0A};
        auto add = [&](const std::string& s) {
            auto e = encode(s, d);
            raw.insert(raw.end(), e.begin(), e.end() - 1);   // without EOS
        };
        add("PICK ");
        raw.insert(raw.end(), {0xF8, 0x00});
        add("NEXT ");
        raw.insert(raw.end(), {0xF8, 0x01});
        add("CANCEL");
        raw.push_back(0xFF);
        CHECK(decode_text(raw.data(), raw.size(), d.charset) == "{DPAD_UPDOWN}PICK {A_BUTTON}NEXT {B_BUTTON}CANCEL");
    }

    TEST_CASE("ledge shapes turn with the ledge") {
    // Route 101's upper ledge in small (an inside corner from a plain blocked tile), a ledge
    // that turns around a blocked tile the other way, and a ledge one tile long
        std::vector<std::string> rows = {
            ".........", "...#SSS..", ".SSa.....", ".......E.", "..S..SS#.",
        };
        const Dir S = Dir::South;
        std::vector<MapFeature> expected = {
            ledge(3, 1, S, LedgeShape::InnerCorner),
            ledge(4, 1, S),
            ledge(5, 1, S),
            ledge(6, 1, S, LedgeShape::EndRight),
            ledge(1, 2, S, LedgeShape::EndLeft),
            ledge(2, 2, S),
            ledge(3, 2, S, LedgeShape::OuterCorner),
            ledge(7, 3, Dir::East, LedgeShape::EndRight),
            ledge(2, 4, S, LedgeShape::Single),
            ledge(5, 4, S, LedgeShape::EndLeft),
            ledge(6, 4, S),
            ledge(7, 4, S, LedgeShape::OuterCorner),
        };
        int w = static_cast<int>(rows[0].size()), h = static_cast<int>(rows.size());
        for (int t = 0; t < 4; t++) {
            CAPTURE(t);
            auto found = ledges::find(ledge_grid(rows));
            sort_by_position(found);
            sort_by_position(expected);
            CHECK(found == expected);
        // the same ledges a quarter turn on: (x, y) -> (y, w-1-x), every facing turned with them
            for (auto& f : expected) f = {f.kind, f.y, w - 1 - f.x, ledges::ccw(f.facing), f.ledge};
            rows = turn(rows);
            std::swap(w, h);
        }
    }

    TEST_CASE("a ledge's foot is where it drops to, diagonally from a corner") {
        using To = std::pair<int, int>;
        CHECK(ledges::to_foot(LedgeShape::Straight, Dir::South) == To{0, 1});
        CHECK(ledges::to_foot(LedgeShape::EndLeft, Dir::West) == To{-1, 0});
        // the south-east corner of the high ground, and the north-west one of the low ground
        CHECK(ledges::to_foot(LedgeShape::OuterCorner, Dir::South) == To{1, 1});
        CHECK(ledges::to_foot(LedgeShape::InnerCorner, Dir::South) == To{1, 1});
        CHECK(ledges::to_foot(LedgeShape::OuterCorner, Dir::West) == To{-1, 1});
    }

    TEST_CASE("the tile table gives behaviors their classes by the game's names") {
        const Data& d = bpee();
        const Tiles& t = Game::of(d).tiles;
        CHECK(t.metatiles_in_primary == 512);
        CHECK(t.metatiles_total == 1024);
        CHECK(t.of_behavior(d.behavior("MB_ANIMATED_DOOR")) == TileClass::Door);
        CHECK(t.of_behavior(d.behavior("MB_INDOOR_ENCOUNTER")) == TileClass::None); // "DOOR" in its name, but no door
        CHECK(t.of_behavior(d.behavior("MB_SOUTH_ARROW_WARP")) == TileClass::Warp);
        CHECK(t.of_behavior(d.behavior("MB_TALL_GRASS")) == TileClass::TallGrass);
        CHECK(t.of_behavior(d.behavior("MB_SHORT_GRASS")) == TileClass::None); // no encounters
        CHECK(t.of_behavior(d.behavior("MB_POND_WATER")) == TileClass::Pond);
        CHECK(t.of_behavior(d.behavior("MB_OCEAN_WATER")) == TileClass::Ocean);
        CHECK(t.of_behavior(d.behavior("MB_DEEP_WATER")) == TileClass::Ocean);
        CHECK(t.of_behavior(d.behavior("MB_EASTWARD_CURRENT")) == TileClass::Ocean);
        CHECK(t.of_behavior(d.behavior("MB_SHALLOW_WATER")) == TileClass::Shallow);
        CHECK(t.of_behavior(d.behavior("MB_WATERFALL")) == TileClass::Waterfall);
        CHECK(t.of_behavior(d.behavior("MB_JUMP_WEST")) == TileClass::Ledge);
        CHECK(t.ledge_facing(d.behavior("MB_JUMP_WEST")) == Dir::West);
        CHECK(t.of_behavior(d.behavior("MB_JUMP_NORTHEAST")) == TileClass::LedgeCorner);
        CHECK(t.ledge_facing(d.behavior("MB_JUMP_NORTHEAST")) == Dir::East);
        CHECK(t.grass_tuft(0x001, "gTileset_General", "gTileset_Petalburg"));
        CHECK_FALSE(t.grass_tuft(0x001, "gTileset_Building", "gTileset_Petalburg"));
        // Route 121's sea wall ends in a ledge (0x189), the open sea (0x170) has none
        CHECK(t.water_ledge(0x189, "gTileset_General", "gTileset_Lilycove"));
        CHECK_FALSE(t.water_ledge(0x170, "gTileset_General", "gTileset_Lilycove"));
        CHECK_FALSE(t.water_ledge(0x189, "gTileset_Building", "gTileset_Lilycove"));
        CHECK(t.water_ledge(0x28b, "gTileset_General", "gTileset_Fortree"));
        CHECK_FALSE(t.water_ledge(0x28b, "gTileset_General", "gTileset_Lilycove"));
        // Route 119's river has its bank right up to the waterfall (0x02c, 0x03c at (17, 29) and (19, 29)),
        // and past the bridge south of it (0x266, 0x267); the water between the banks (0x034) has none
        for (int id : {0x02c, 0x03c, 0x266, 0x267}) CHECK(t.water_ledge(id, "gTileset_General", "gTileset_Fortree"));
        CHECK_FALSE(t.water_ledge(0x034, "gTileset_General", "gTileset_Fortree"));
        // the walls of Route 120's lake stand on a strip of rock (0x0b8 at (10, 17), 0x0ba at (25, 17)),
        // in the bridge's shadow too (0x26e, 0x26f, rows 18 and 19)
        for (int id : {0x0b8, 0x0ba, 0x26e, 0x26f}) CHECK(t.water_ledge(id, "gTileset_General", "gTileset_Fortree"));
        // the lawn east of Slateport's harbor has a brown lip to the north (0x002), plain grass none
        CHECK(t.bank_lip(0x002, "gTileset_General", "gTileset_Slateport"));
        CHECK_FALSE(t.bank_lip(0x001, "gTileset_General", "gTileset_Slateport"));
        // the soil south of Route 114's ponds (0x2f4 at (18, 16)) has a dark lip, the soil around it (0x279) none
        CHECK(t.bank_lip(0x2f4, "gTileset_General", "gTileset_Fallarbor"));
        CHECK_FALSE(t.bank_lip(0x279, "gTileset_General", "gTileset_Fallarbor"));
        // Route 101's 0x06E draws a ridge from the east that turns south, 0x06F its mirror image
        CHECK(t.ledge_corner(0x06E, "gTileset_General", "gTileset_Petalburg") == Dir::South);
        CHECK(t.ledge_corner(0x06F, "gTileset_General", "gTileset_Petalburg") == Dir::West);
        CHECK(t.ledge_corner(0x06F, "gTileset_Building", "gTileset_Petalburg") == Dir::None);
        // a class, a behavior or a corner the table doesn't know doesn't parse
        CHECK_THROWS(Tiles::parse(R"({"metatiles": {"primary": 512, "total": 1024}, "behaviors": {},
                                      "ledge_corners": {"gTileset_General": {"0x06e": "north"}}})",
                                  d));
        CHECK_THROWS(Tiles::parse(
            R"({"metatiles": {"primary": 512, "total": 1024}, "behaviors": {"MB_TALL_GRASS": "lava"}})", d));
        CHECK_THROWS(
            Tiles::parse(R"({"metatiles": {"primary": 512, "total": 1024}, "behaviors": {"MB_NO_SUCH": "door"}})", d));
        CHECK(features::grass_kind(d, d.behavior("MB_LONG_GRASS")) == FeatureKind::LongGrass);
        CHECK(features::grass_kind(d, d.behavior("MB_ASHGRASS")) == FeatureKind::AshGrass);
        CHECK_FALSE(features::grass_kind(d, d.behavior("MB_SHORT_GRASS")));
        // every encounter behavior with grass in its name is some kind of tall grass
        for (int b : d.encounter)
            if (!d.surfable.contains(b) && d.mb_names.at(b).find("GRASS") != std::string::npos)
                CHECK(features::grass_kind(d, b));
    }

    TEST_CASE("the object tables parse, and every type they map to is in the catalogue") {
        const ObjectMap& objects = Game::of(bpee()).objects;
        for (const char* t : {"tree",
                              "flowers",
                              "planter",
                              "sign",
                              "sea_rock",
                              "stairs",
                              "stairs.rock",
                              "trainer_hill",
                              "trainer_hill.gate",
                              "mirage_tower",
                              "bridge",
                              "bridge.logs",
                              "bridge.cycling",
                              "bridge.cycling.sign",
                              "bridge.cycling.pillar",
                              "fence",
                              "hedge",
                              "gym",
                              "gym_sign",
                              "house.littleroot",
                              "lab.birch",
                              "house.oldale",
                              "house.petalburg",
                              "house.petalburg.wide",
                              "pokemon_center",
                              "poke_mart",
                              "evergreen",
                              "lamppost",
                              "fence.rustboro",
                              "fence.lilycove",
                              "fence.mauville",
                              "puddle",
                              "soil_bed",
                              "sign.wood",
                              "shop.flower",
                              "cottage.briney",
                              "house.verdanturf",
                              "house.verdanturf.wide",
                              "battle_tent",
                              "house.fallarbor",
                              "house.fallarbor.telescope",
                              "house.fallarbor.ash",
                              "tree.fallarbor",
                              "sprout",
                              "stone.olive",
                              "stone.olive.pair",
                              "stone.pale",
                              "ash_heap",
                              "crater",
                              "house.mossdeep",
                              "house.mossdeep.wide",
                              "space_center",
                              "tree.mossdeep",
                              "tree.mossdeep.water",
                              "tree.mossdeep.big",
                              "rock.white",
                              "house.dewford",
                              "hall.dewford",
                              "tree.dewford",
                              "rock.brown",
                              "house.lilycove",
                              "house.lilycove.wide",
                              "museum.lilycove",
                              "museum.steps.upper",
                              "museum.steps.lower",
                              "department_store",
                              "contest_hall",
                              "motel",
                              "harbor.lilycove",
                              "beacon",
                              "raft",
                              "raft.steps",
                              "logs",
                              "house.pacifidlog",
                              "pokemon_league",
                              "gate.league",
                              "gate.league.narrow",
                              "wall.cobble",
                              "flowers.low.pink",
                              "flowers.low.yellow",
                              "waterfall",
                              "waterfall.foam",
                              "hot_spring",
                              "hot_spring.steps",
                              "duckboard",
                              "duckboard.steps",
                              "duckboard.post",
                              "sand_bath",
                              "steam",
                              "house.mauville",
                              "house.mauville.shut",
                              "house.mauville.iron",
                              "house.mauville.flat",
                              "house.winstrate",
                              "house.trick",
                              "shop.bikes",
                              "game_corner",
                              "gate.cycling_road",
                              "bikes.parked",
                              "house.sootopolis",
                              "house.sootopolis.shutters",
                              "house.sootopolis.diamond",
                              "tower.sootopolis",
                              "tower.sootopolis.shutters",
                              "tower.sootopolis.diamond",
                              "wall.sootopolis",
                              "wall.sootopolis.steps",
                              "stairs.sootopolis",
                              "gate.sootopolis",
                              "post.sootopolis",
                              "house.slateport",
                              "house.slateport.wide",
                              "house.seashore",
                              "harbor",
                              "museum",
                              "shipyard",
                              "fan_club",
                              "lighthouse",
                              "market.stall",
                              "market.stall.narrow",
                              "market.gate",
                              "market.goods",
                              "market.goods.stack",
                              "sailboat",
                              "sailboat.pair",
                              "rowboat",
                              "parasol",
                              "sun_lounger",
                              "air_mat",
                              "abandoned_ship",
                              "abandoned_ship.ramp",
                              "sea_wall",
                              "sea_wall.cliff",
                              "bollard",
                              "bush.round",
                              "planter.roses",
                              "planter.roses.long",
                              "flowers.tall.yellow",
                              "flowers.tall.pink"}) {
            CAPTURE(t);
            REQUIRE(objects.type(t));
            CHECK_FALSE(objects.type(t)->drawn_as<Crate>());
        }
        for (const auto& p : objects.patterns()) CHECK(objects.type(p.type));
        CHECK(objects.type("unknown"));
        CHECK(objects.type("unknown")->drawn_as<Crate>());
        CHECK_FALSE(objects.type("unknown")->identified);
        CHECK(objects.type("pokemon_center")->identified);
        // most types are drawn; one that only says what its ground is isn't
        CHECK_FALSE(objects.type("bridge.logs")->drawn_as<Undrawn>());
        CHECK(objects.type("water")->drawn_as<Undrawn>());
        // a table naming a type the catalogue lacks doesn't parse
        CHECK_THROWS(ObjectMap::parse(
            object_types_json,
            R"({"patterns": [{"type": "spaceship", "primary": "gTileset_General", "rows": ["003"]}]})", 512));
        CHECK_THROWS(ObjectMap::parse(object_types_json,
                                      R"({"patterns": [], "overrides": [{"map": "X", "use": "spaceship"}]})", 512));
        // a pattern's piece is a mesh of the type's props, so a type without them has none
        CHECK_THROWS(ObjectMap::parse(
            object_types_json,
            R"({"patterns": [{"type": "poke_mart", "piece": "nw", "primary": "gTileset_General", "rows": ["003"]}]})",
            512));
        // an empty metatile (plain ground) can't also be an object tile
        CHECK_THROWS(ObjectMap::parse(
            object_types_json,
            R"({"patterns": [], "tiles": {"gTileset_General": {"0x170": "unknown"}}, "empty": {"gTileset_General": ["0x170"]}})",
            512));
    }

    TEST_CASE("flowers sway in the steps of the game's tileset animations") {
        // src/tileset_anims.c: QueueAnimTiles_General_Flower shows frames 0, 1, 0, 2, a new one every 16 frames
        const ObjectMap& objects = Game::find("BPEE")->objects;
        const auto& bed = objects.type("flowers")->sway;
        REQUIRE(bed);
        CHECK(bed->frames == 16);
        CHECK(bed->steps.size() == 4);
        CHECK(bed->steps[0] == bed->steps[2]);
        CHECK(bed->later(0x004) == 0);
        // QueueAnimTiles_Mauville_Flowers: every 8 frames of the counter's 256, and a metatile's
        // tiles n (VDests[n]) run n steps late: the 12 steps of Flower1, then Flower1_B over and over
        const auto& tall = objects.type("flowers.tall.yellow")->sway;
        REQUIRE(tall);
        CHECK(tall->frames == 8);
        REQUIRE(tall->steps.size() == 256 / 8);
        const int gust[] = {0, 0, 1, 2, 3, 3, 3, 3, 3, 3, 2, 1}, rest[] = {0, 0, 4, 4};
        auto frame = [&](size_t t) { return t < 12 ? gust[t] : rest[t % 4]; };
        for (size_t a = 0; a < 32; a++)
            for (size_t b = 0; b < 32; b++) CHECK((tall->steps[a] == tall->steps[b]) == (frame(a) == frame(b)));
        CHECK(tall->steps[0] == std::pair{0.f, 0.f});
        CHECK(tall->later(0x210) == 0);
        CHECK(tall->later(0x217) == 7);
        CHECK(tall->later(0x20a) == 2);
        CHECK(objects.type("flowers.tall.pink")->sway == tall);
        CHECK_FALSE(objects.type("planter.roses")->sway); // its tiles are still
        for (const char* sway : {R"("types": ["spaceship"], "frames": 8, "steps": [[0, 0]])",
                                 R"("types": ["flowers"], "frames": 0, "steps": [[0, 0]])",
                                 R"("types": ["flowers"], "frames": 8, "steps": [])"})
            CHECK_THROWS(ObjectMap::parse(object_types_json,
                                          R"({"patterns": [], "sways": [{)" + std::string(sway) + "}]}", 512));
    }

    TEST_CASE("what floats says how it gives, and stands in water") {
        const ObjectType& logs = *Game::find("BPEE")->objects.type("logs");
        REQUIRE(logs.drawn_as<LogsModel>());
        CHECK(logs.drawn_as<LogsModel>()->offsets.size() == 2); // side by side, as drawn
        CHECK(logs.ground == ObjectType::Ground::Water);
        auto parse = [](const std::string& ground, const std::string& buoyancy) {
            return ObjectMap::parse(
                R"({"types": {"logs": {"ground": ")" + ground + R"(", "model": {"logs": "log", )" + buoyancy + "}}}}",
                R"({"patterns": []})", 512);
        };
        CHECK(parse("water", R"("offsets": [0], "girth": 0.1, "sink": 0.1)").type("logs")->drawn_as<LogsModel>());
        CHECK_THROWS(parse("level", R"("offsets": [0], "girth": 0.1, "sink": 0.1)"));
        CHECK_THROWS(parse("water", R"("offsets": [], "girth": 0.1, "sink": 0.1)"));
        CHECK_THROWS(parse("water", R"("offsets": [0], "girth": 0.1, "sink": 0.1, "damping": 2)"));
    }

    TEST_CASE("a pattern can leave what its metatiles are part of to another") {
        // a raft drawn under the General tileset's shop, in one town, listed before the shop itself
        const ObjectMap objects = ObjectMap::parse(R"({"types": {"raft": {}, "shop": {}}})",
                                                   R"({"patterns": [
                {"type": "raft", "primary": "gTileset_General", "secondary": "gTileset_Pacifidlog",
                 "part": false, "rows": ["050 051"]},
                {"type": "shop", "primary": "gTileset_General", "rows": ["050 051"]}]})",
                                                   512);
        MapGrid g = metatile_grid({"001 050"});
        CHECK(*objects.part(g, gen3::MapOffset + 1, gen3::MapOffset) == "shop");
    }

    TEST_CASE("objects are found by their whole block of metatiles; a part alone is a fragment") {
        // a Pokémon Center (General 0x048-0x063, any roof and bottom corners), a tree's trunk
        // pair with its canopy above, a sign, and canopy without a trunk under it
        MapGrid g = metatile_grid({
            "001 049 04a 04b 1d4 1d5 001",
            "050 051 052 053 1dc 1dd 003",
            "058 059 05a 05b 001 1d4 001",
            "001 061 062 001 001 001 001",
        });
        const ObjectMap& objects = Game::of(bpee()).objects;
        auto found = objects.find(g, "TEST");
        auto* pc = object_at(found, 0, 0);
        REQUIRE(pc);
        CHECK(pc->type == "pokemon_center");
        CHECK((pc->width == 4 && pc->height == 4 && !pc->fragment));
        auto* tree = object_at(found, 4, 0);
        REQUIRE(tree);
        CHECK(tree->type == "tree");
        CHECK((tree->width == 2 && tree->height == 2));
        REQUIRE(object_at(found, 6, 1));
        CHECK(object_at(found, 6, 1)->type == "sign");
        auto* canopy = object_at(found, 5, 2);
        REQUIRE(canopy);
        CHECK(canopy->type == "tree");
        CHECK(canopy->fragment);
        // the tiles the Pokémon Center covers aren't objects of their own
        for (const auto& o : found) CHECK_FALSE((o.x < 4 && o.y < 4 && &o != pc));
        CHECK(*objects.part(g, gen3::MapOffset + 1, gen3::MapOffset + 1) == "pokemon_center");
    }

    TEST_CASE("a grey rock in shallow water is one tile, standing in the shallows") {
        // General 0x194: the one-tile rock drawn into shallow water (0x19e), Route 108 and Lilycove
        MapGrid g = metatile_grid({
            "19e 19e 19e",
            "19e 194 19e",
            "19e 19e 19e",
        });
        const ObjectMap& objects = Game::of(bpee()).objects;
        auto found = objects.find(g, "TEST");
        REQUIRE(found.size() == 1);
        auto* rock = object_at(found, 1, 1);
        REQUIRE(rock);
        CHECK(rock->type == "shallow_rock");
        CHECK((rock->width == 1 && rock->height == 1 && !rock->fragment));
        const ObjectType* type = objects.type("shallow_rock");
        CHECK(type->ground == ObjectType::Ground::Shallow);
        // the same rock as in the deep sea, without the darker water round it
        const auto props = [&](const char* name) {
            const auto* model = objects.type(name)->drawn_as<PropModel>();
            REQUIRE(model);
            return model->props;
        };
        CHECK(props("shallow_rock") == std::vector<std::string>{"overworld/sea_rock#sea_rock_shallow"});
        CHECK(props("sea_rock") == std::vector<std::string>{"overworld/sea_rock#sea_rock"});
    }

    TEST_CASE("a grey rock in the sea is one object of its 2x2 block, standing in water") {
        // the plain block, and the one against a cliff on its right (General 0x150-0x16D)
        MapGrid g = metatile_grid({
            "150 151 001 150 165",
            "158 159 001 158 16d",
        });
        const ObjectMap& objects = Game::of(bpee()).objects;
        auto found = objects.find(g, "TEST");
        for (int x : {0, 3}) {
            CAPTURE(x);
            auto* rock = object_at(found, x, 0);
            REQUIRE(rock);
            CHECK(rock->type == "sea_rock");
            CHECK((rock->width == 2 && rock->height == 2 && !rock->fragment));
        }
        const ObjectType* type = objects.type("sea_rock");
        REQUIRE(type->placement());
        CHECK(type->placement()->height_jitter > 0);
        CHECK(objects.type("tree")->placement()->height_jitter == 0);
        CHECK(type->ground == ObjectType::Ground::Water);
        CHECK_FALSE(type->ground == ObjectType::Ground::Free);
        CHECK_FALSE(objects.type("tree")->ground == ObjectType::Ground::Water);
        CHECK_NOTHROW(
            ObjectMap::parse(R"({"types": {"x": {"label": "X", "ground": "shallow"}}})", R"({"patterns": []})", 512));
        // a ground the view can't draw doesn't parse
        CHECK_NOTHROW(
            ObjectMap::parse(R"({"types": {"x": {"label": "X", "ground": "water"}}})", R"({"patterns": []})", 512));
        CHECK_THROWS(
            ObjectMap::parse(R"({"types": {"x": {"label": "X", "ground": "lava"}}})", R"({"patterns": []})", 512));
    }

    TEST_CASE("objects: only an overpass has a deck and objects under it") {
        const auto parse = [](const std::string& rest) {
            return ObjectMap::parse(R"({"types": {"x": {"label": "X", )" + rest + "}}}", R"({"patterns": []})", 512);
        };
        CHECK_THROWS(parse(R"("deck": true)"));
        CHECK_THROWS(parse(R"("ground": "bridge", "objects_under": true)"));
        CHECK(parse(R"("ground": "overpass", "deck": true, "objects_under": true)").type("x")->has_deck());
        // by default people stand on planks, and not on what stands beside it
        CHECK(parse(R"("ground": "overpass", "model": {"planks": "x", "across": "y"})").type("x")->has_deck());
        CHECK_FALSE(parse(R"("ground": "overpass", "model": {"props": ["x"]})").type("x")->has_deck());
        CHECK_FALSE(parse(R"("ground": "overpass", "model": "nothing")").type("x")->objects_under);
    }

    TEST_CASE("objects: height variation cannot invert a model or split a connected kit") {
        const auto parse = [](const char* json) { return ObjectMap::parse(json, R"({"patterns": []})", 512); };
        CHECK_THROWS(parse(R"({"types":{"x":{"label":"X","model":{"props":["x"],"height_jitter":2}}}})"));
        CHECK_THROWS(parse(R"({"types":{"x":{"label":"X","model":{"kit":"x","height_jitter":0.2}}}})"));
    }

    TEST_CASE("objects: Verdanturf fences connect on both axes and leave gaps clear") {
        const auto& objects = Game::of(bpee()).objects;
        MapGrid g = metatile_grid(
            {"3b0 000 000 000", "34e 000 000 000", "323 000 000 000", "000 000 000 000", "34d 34d 34d 34d"},
            "gTileset_Mauville");
        auto found = objects.find(g, "VERDANTURF_TOWN");
        REQUIRE(found.size() == 7);
        for (const auto& o : found) CHECK(o.type == "fence");
        using O = ObjectInstance;
        CHECK(object_at(found, 0, 0)->connections == O::South);
        CHECK(object_at(found, 0, 1)->connections == (O::North | O::South));
        CHECK(object_at(found, 0, 2)->connections == O::North);
        CHECK(object_at(found, 0, 4)->connections == O::East);
        CHECK(object_at(found, 1, 4)->connections == (O::East | O::West));
        CHECK(object_at(found, 3, 4)->connections == O::West);
        // Even a fence metatile must not bridge across a walkable gap.
        g.blocks[(g.offset + 4) * g.width + g.offset + 2] = 0x34d;
        found = objects.find(g, "VERDANTURF_TOWN");
        CHECK_FALSE(object_at(found, 2, 4));
        CHECK(object_at(found, 1, 4)->connections == O::West);
        CHECK(object_at(found, 3, 4)->connections == 0);
    }

    TEST_CASE("objects: parallel fences on Route 123 stay separate at all four corners") {
        const auto& objects = Game::of(bpee()).objects;
        auto g = metatile_grid({"140 141 149 139", "140 142 000 140", "140 133 149 132"});
        auto found = objects.find(g, "ROUTE123");
        REQUIRE(found.size() == 11);
        using O = ObjectInstance;
        CHECK(object_at(found, 0, 1)->connections == (O::North | O::South));
        CHECK(object_at(found, 1, 1)->connections == (O::North | O::South));
        CHECK(object_at(found, 1, 0)->connections == (O::South | O::East));
        CHECK(object_at(found, 3, 0)->connections == (O::South | O::West));
        CHECK(object_at(found, 1, 2)->connections == (O::North | O::East));
        CHECK(object_at(found, 3, 2)->connections == (O::North | O::West));
    }

    TEST_CASE("objects: connections respect location overrides at junctions") {
        const auto objects = ObjectMap::parse(object_types_json, R"({
      "patterns": [], "tiles": {"gTileset_General": {"149": "fence"}},
      "overrides": [{"map": "HERE", "at": [1, 0], "type": "fence", "use": "sign"}]})",
                                              512);
        auto g = metatile_grid({"000 149 000", "149 149 149", "000 149 000"});
        auto found = objects.find(g, "ELSEWHERE");
        using O = ObjectInstance;
        REQUIRE(object_at(found, 1, 1));
        CHECK(object_at(found, 1, 1)->connections == (O::East | O::North | O::West | O::South));
        found = objects.find(g, "HERE");
        REQUIRE(object_at(found, 1, 1));
        CHECK(object_at(found, 1, 1)->connections == (O::East | O::West | O::South));
        REQUIRE(object_at(found, 1, 0));
        CHECK(object_at(found, 1, 0)->type == "sign");
        CHECK(object_at(found, 1, 0)->connections == 0);
    }

    TEST_CASE("objects: staggered tree trunks pair left to right across General tilesets") {
        const auto& objects = Game::of(bpee()).objects;
        auto found =
            objects.find(metatile_grid({"1d4 1d5 1d4 1d5 1d4 1d5", "1e6 1f2 1f3 1f2 1f3 1e7"}, "gTileset_Rustboro"),
                         "RUSTBORO_CITY");
        REQUIRE(found.size() == 3);
        for (int x : {0, 2, 4}) {
            auto* tree = object_at(found, x, 0);
            REQUIRE(tree);
            CHECK(tree->type == "tree");
            CHECK_FALSE(tree->fragment);
        }
        // A Petalburg hedge overlap has no such meaning in a different secondary tileset.
        auto other = objects.find(metatile_grid({"1d4 1d5", "256 1f2"}, "gTileset_Rustboro"), "RUSTBORO_CITY");
        for (const auto& o : other) CHECK_FALSE((o.type == "tree" && !o.fragment));
    }

    TEST_CASE("objects: Petalburg hedge runs stop at fences, trees and unrelated shrubs") {
        const auto& objects = Game::of(bpee()).objects;
        const auto found = objects.find(metatile_grid({"149 264 265 24d 24e"}), "PETALBURG_CITY");
        REQUIRE(found.size() == 5);
        CHECK(object_at(found, 0, 0)->type == "fence");
        CHECK(object_at(found, 0, 0)->connections == 0);
        CHECK(object_at(found, 1, 0)->type == "hedge");
        CHECK(object_at(found, 1, 0)->connections == ObjectInstance::East);
        CHECK(object_at(found, 2, 0)->connections == ObjectInstance::West);
        CHECK(object_at(found, 3, 0)->type != "hedge");
        CHECK(object_at(found, 4, 0)->type != "hedge");
        for (const auto& o : objects.find(metatile_grid({"243"}, "gTileset_Slateport"), "SLATEPORT_CITY")) {
            CHECK(o.type != "fence");
            CHECK(o.type != "hedge");
        }
    }

    TEST_CASE("a location override draws another type, at one map or one place on it") {
        MapGrid g = metatile_grid({"003 001 003", "001 001 001", "004 001 003"});
        auto objects = ObjectMap::parse(object_types_json, R"({
      "patterns": [{"type": "sign", "primary": "gTileset_General", "rows": ["003"]},
                   {"type": "flowers", "primary": "gTileset_General", "rows": ["004"]}],
      "overrides": [{"map": "HERE", "at": [2, 0], "use": "unknown"},
                    {"map": "HERE", "type": "sign", "use": "unknown.plant"}]})",
                                        Game::of(bpee()).tiles.metatiles_in_primary);
        auto here = objects.find(g, "HERE");
        CHECK(object_at(here, 2, 0)->type == "unknown"); // the place's override comes first
        CHECK(object_at(here, 2, 2)->type == "unknown.plant"); // then the map's, for signs
        CHECK(object_at(here, 2, 2)->mapped == "sign");
        CHECK(object_at(here, 0, 2)->type == "flowers"); // not a sign
        auto elsewhere = objects.find(g, "ELSEWHERE");
        CHECK(object_at(elsewhere, 2, 0)->type == "sign");
    }

} // TEST_SUITE

TEST_CASE("a game's files are found by its game code") {
    const Game* g = Game::find("BPEE");
    REQUIRE(g);
    CHECK(g->code == "BPEE");
    CHECK(g->data.game_code == "BPEE");
    CHECK(g->data.game == g);
    CHECK(g->heights.game_code == "BPEE");
    CHECK(g->tiles.metatiles_in_primary == 512);
    CHECK(g->ground_looks.size() == g->heights.ground_classes.size());
    CHECK(Game::find("BPEE") == g); // parsed once
    CHECK(Game::find("BPRE") == nullptr); // FireRed: no files yet
    CHECK(Game::codes() == std::vector<std::string>{"BPEE"});
    // a Data parsed on its own still finds its game's files, by its game code
    Data d = Data::parse(bpee_json);
    CHECK(d.game == nullptr);
    CHECK(&Game::of(d) == g);
    d.game_code = "XXXX";
    CHECK_THROWS(Game::of(d));
}

TEST_CASE("ground looks are read by class name") {
    std::vector<GroundClass> classes = {{"grass", {}, false, false},
                                        {"sand", {}, false, false},
                                        {"grass.path", {}, false, false},
                                        {"rock", {}, false, false}};
    auto looks = parse_ground_looks(R"({"looks": {"grass": {"lawn": 1}, "sand": {"sand": 0.5},
        "grass.path": {"lawn": 0.25, "litter": 0.5, "stones": 0.25, "colour": [0.5, 0.75, 1]}, "water": {"lawn": 1}}})",
                                    classes);
    REQUIRE(looks.size() == 4);
    CHECK(looks[0].lawn == 1);
    CHECK(looks[0].sand == 0);
    CHECK_FALSE(looks[0].colour);
    CHECK(looks[1].sand == 0.5f);
    CHECK(looks[2].lawn == 0.25f);
    CHECK(looks[2].litter == 0.5f);
    CHECK(looks[0].litter == 0);
    CHECK(looks[2].stones == 0.25f);
    CHECK(looks[0].stones == 0);
    REQUIRE(looks[2].colour);
    CHECK(looks[2].colour->g == 0.75f);
    CHECK(looks[3].lawn == 0); // rock: no look, its plain colour
    CHECK_THROWS(parse_ground_looks(R"({"looks": {"grass": {"lawn": 2}}})", classes));
    CHECK_THROWS(parse_ground_looks(R"({"looks": {"grass": {"litter": -1}}})", classes));
    CHECK_THROWS(parse_ground_looks(R"({"looks": {"grass": {"colour": [1, 1]}}})", classes));
    // Emerald's: the meadow on lawns, the path a lighter lawn of its own colour
    const Game& g = *Game::find("BPEE");
    auto index = [&](const std::string& name) {
        for (size_t i = 0; i < g.heights.ground_classes.size(); i++)
            if (g.heights.ground_classes[i].name == name) return i;
        FAIL("no ground class " << name);
        return size_t(0);
    };
    CHECK(g.ground_looks[index("grass")].lawn == 1);
    const auto& sand_path = g.ground_looks[index("sand.path")];
    CHECK(sand_path.pattern == GroundLook::Pattern::FineGravel);
    CHECK(sand_path.sand == 0.18f);
    for (const char* name : {"sand", "sand.hot"}) {
        const auto& sand = g.ground_looks[index(name)];
        CAPTURE(name);
        CHECK(sand.pattern == sand_path.pattern);
        CHECK(sand.sand == sand_path.sand);
    }
    CHECK(g.ground_looks[index("grass.path")].colour.has_value());
    // the painted ones, whose number says which cell of the atlas they are (tools/ground_textures.py's CELLS)
    CHECK(g.ground_looks[index("ash")].pattern == GroundLook::Pattern::Ash);
    CHECK(g.ground_looks[index("grass.ash")].pattern == GroundLook::Pattern::Ash);
    CHECK(g.ground_looks[index("paving.cobble")].pattern == GroundLook::Pattern::LooseCobbles);
    CHECK(g.ground_looks[index("grass.path")].pattern == GroundLook::Pattern::TroddenGrass);
    CHECK(g.ground_looks[index("sand.deep")].pattern == GroundLook::Pattern::Ripples);
    CHECK(static_cast<int>(GroundLook::Pattern::Ash) == 7); // the shader's first (`painted`)
    CHECK(static_cast<int>(GroundLook::Pattern::Ripples) == 10);
    CHECK(g.ground_looks[index("earth.dug")].pattern == GroundLook::Pattern::DugSoil);
    CHECK(g.ground_looks[index("path.dirt")].pattern == GroundLook::Pattern::DirtPath);
    CHECK(static_cast<int>(GroundLook::Pattern::DirtPath) == 12);
    CHECK(static_cast<int>(GroundLook::Pattern::BedSoil) == 13); // BED_SOIL in soil.gdshader
}
