// Solved tile heights (native/data/heights_bpee.json, tools/heights/export.py): looking them
// up across map connections, and the shipped file against the decomp. No ROM needed.
#include <set>
#include <tuple>
#include <string>

#include "data.hpp"
#include "game_data.hpp"
#include "heights.hpp"
#include "rom.hpp"
#include "support.hpp"

using namespace emerald;
using emerald::test::bpee;

namespace {

const Heights& shipped() {
    static const Heights h = Heights::parse(bpee_heights_json);
    return h;
}

/// A 3x2 map, MID, with a map on each side, and FAR past WEST: digits are the tiles' heights.
const char* Cross = R"({"game_code": "TEST",
  "styles": [{"name": "rock", "shape": "creased", "colors": {"top": "#ff0000", "lip": "#00ff00", "face": "#0000ff", "crease": "#000000"}},
             {"name": "strata", "shape": "strata", "bands": 3, "colors": {"top": "#ffffff", "lip": "#ffffff", "face": "#ffffff", "crease": "#ffffff"}}],
  "ground_classes": [{"name": "grass", "color": "#00ff00"}, {"name": "sand", "color": "#ffff00"}],
  "maps": {
  "MID":   {"width": 3, "height": 2, "rows": ["012", "345"], "style_rows": ["000", "011"], "ground_colors": ["#000000", "#ff8000"], "ground_rows": ["000", "011"],
              "rock_rows": ["0io", "000"], "rock_water_rows": ["000", "000"], "ground_class_rows": ["000011", "000011", "110000", "110000"], "connections": [
              {"direction": "up", "offset": 1, "map": "NORTH"}, {"direction": "down", "offset": -1, "map": "SOUTH"},
              {"direction": "left", "offset": 0, "map": "WEST", "shift": -3}, {"direction": "right", "offset": 1, "map": "EAST"}]},
  "NORTH": {"width": 2, "height": 2, "rows": ["ab", "cd"], "style_rows": ["00", "01"], "ground_colors": ["#000000", "#ff8000"], "ground_rows": ["00", "01"], "connections": []},
  "SOUTH": {"width": 4, "height": 1, "rows": ["ABCD"], "style_rows": ["0000"], "ground_colors": ["#000000", "#ff8000"], "ground_rows": ["0000"], "connections": []},
  "WEST":  {"surface_rows": ["12", "30"], "rock_rows": ["gg", "00"], "rock_water_rows": ["11", "00"], "width": 2, "height": 2, "rows": ["67", "89"], "style_rows": ["00", "00"], "ground_colors": ["#000000", "#ff8000"], "ground_rows": ["00", "00"], "ground_class_rows": ["0011", "0011", "0000", "0000"], "connections": [
              {"direction": "left", "offset": 0, "map": "FAR", "shift": 2}]},
  "FAR":   {"width": 1, "height": 2, "rows": ["x", "y"], "style_rows": ["0", "0"], "ground_colors": ["#000000"], "ground_rows": ["0", "0"], "connections": []},
  "EAST":  {"width": 1, "height": 1, "rows": ["Z"], "style_rows": ["1"], "ground_colors": ["#000000", "#ff8000"], "ground_rows": ["1"], "connections": []}}})";

}  // namespace

TEST_SUITE("data") {
    TEST_CASE("cliff roles follow map connections without an elevation shift") {
        auto h = Heights::parse(Cross);
        CHECK(h.surface_at("MID", -2, 0) == SurfaceRole::Face);
        CHECK(h.surface_at("MID", -1, 0) == SurfaceRole::Lip);
        CHECK(h.surface_at("MID", -2, 1) == SurfaceRole::Corner);
        CHECK(h.surface_at("MID", 0, 0) == SurfaceRole::Unknown); // no surface_rows
    }

    TEST_CASE("Island Cave keeps its water corners, dry ridge and walkable entrance separate") {
        const auto& h = shipped();
        const auto* m = h.map("ROUTE105");
        REQUIRE(m);
        for (auto [x, y] : {std::pair{8, 17}, {10, 17}, {7, 18}, {11, 18}}) {
            auto corner = h.coastal_at("ROUTE105", x, y);
            REQUIRE(corner);
            CHECK(corner->wet);
            CHECK(corner->base == m->at(7, 17));
        }
        for (int x = 8; x <= 10; ++x) {
            auto ridge = h.coastal_at("ROUTE105", x, 18);
            REQUIRE(ridge);
            CHECK_FALSE(ridge->wet);
            CHECK(m->at(x, 18) > ridge->base);
        }
        CHECK_FALSE(h.coastal_at("ROUTE105", 9, 20));  // entrance
        CHECK_FALSE(h.coastal_at("ROUTE105", 9, 21));  // sand
        CHECK_FALSE(h.coastal_at("ROUTE105", 7, 17));  // open sea
        CHECK_FALSE(h.coastal_at("ROUTE105", 5, 15));  // isolated boulder
    }

    TEST_CASE("a boulder on a beach stands in its sand, beside the water too") {
        const auto& h = shipped();
        auto check = [&](const char* map, int x, int y) {
            CAPTURE(map);
            CAPTURE(x);
            CAPTURE(y);
            for (int j = 0; j < 4; ++j)
                for (int i = 0; i < 4; ++i)
                    CHECK(h.ground_classes.at(h.ground_class_at(map, 2 * x + i, 2 * y + j).value()).name == "sand");
            CHECK_FALSE(h.coastal_at(map, x, y));
        };
        // map.bin: 0x0a3 with 0x0a4 or 0x082, over 0x0ab with 0x0ac or 0x16f
        for (auto [x, y] : {std::pair{47, 24}, {44, 28}, {45, 30}}) check("ROUTE132", x, y);
        for (auto [x, y] : {std::pair{45, 15}, {43, 17}, {47, 17}}) check("ROUTE125", x, y);
        // One in the shallows, beside the Abandoned Ship, is the sea's.
        CHECK(h.coastal_at("ROUTE108", 29, 1));
    }

    TEST_CASE("cliff feet take their material from the facing water edge") {
        const auto& h = shipped();
        auto material = [&](const char* map, int x, int y) {
            return h.ground_classes.at(h.ground_class_at(map, x, y).value()).name;
        };
        // The two sides of Route125's sand ring: shallow water
        // 0x196 above the ridge, 0x1a6 below the southern face.
        CHECK(material("ROUTE125", 106, 18) == "sand");
        CHECK(material("ROUTE125", 106, 19) == "rock");
        CHECK(material("ROUTE125", 110, 22) == "rock");
        CHECK(material("ROUTE125", 110, 23) == "sand");
        // General 0x0df is the same rock top over water and above a beach.
        CHECK(material("ROUTE133", 32, 18) == "rock");
        CHECK(material("ROUTE133", 80, 26) == "rock");
        // Shallow rock 0x194 beside the 2x2 outcrop is water under a prop.
        CHECK((h.rock_at("ROUTE133", 43, 27) & RockInSea) != 0);
        // Route134/map.bin: separate outlines meet without an intervening tile.
        CHECK((h.rock_at("ROUTE134", 29, 11) & RockEdgeS) != 0);
        CHECK((h.rock_at("ROUTE134", 29, 12) & RockEdgeN) != 0);

        // Route104/map.bin, blocked 0x12c water south of the rock at
        // (11,47) has the same sandy north edge as open 0x12c at (7,47).
        for (auto [x, y] : {std::pair{11, 47}, {7, 46}}) {
            CHECK(material("ROUTE104", 2 * x + 1, 2 * y) == "rock");
            CHECK(material("ROUTE104", 2 * x + 1, 2 * y + 1) == "sand");
        }
        // The shallows at the foot of Mossdeep's two-tier cliff.
        REQUIRE(h.coastal_at("MOSSDEEP_CITY", 21, 23));
        CHECK(h.coastal_at("MOSSDEEP_CITY", 21, 23)->base == h.map("MOSSDEEP_CITY")->at(21, 24));
        // The white rock's far edge on Route 126 (metatiles 0x339 and 0x2b4) stands in the open sea like
        // its face (0x342): bare rock is no beach, though its top has a ground class of its own.
        for (auto [x, y] : {std::pair{6, 49}, {7, 50}, {8, 51}}) CHECK(h.coastal_at("ROUTE126", x, y));
        // Open ocean beside Devon, including where grass gives way to paving above.
        for (int y : {9, 12, 16}) {
            REQUIRE(h.coastal_at("RUSTBORO_CITY", 5, y));
            CHECK(material("RUSTBORO_CITY", 10, 2 * y) == "rock");
            CHECK(material("RUSTBORO_CITY", 11, 2 * y) == "rock");
        }
        // The narrow beach runs down the outer half of each side of Island Cave.
        for (int qy = 38; qy < 42; ++qy) {
            CHECK(material("ROUTE105", 14, qy) == "sand");
            CHECK(material("ROUTE105", 15, qy) == "rock");
            CHECK(material("ROUTE105", 22, qy) == "rock");
            CHECK(material("ROUTE105", 23, qy) == "sand");
        }
        CHECK(material("ROUTE105", 18, 34) == "rock");
        CHECK(material("ROUTE105", 18, 42) == "sand");
        CHECK((h.rock_at("ROUTE105", 5, 15) & RockInSea) != 0);
        CHECK(material("ROUTE105", 10, 30) == "rock");
    }

    TEST_CASE("the ground of long grass ends with the grass") {
        const auto& h = shipped();
        auto material = [&](const char* map, int x, int y) {
            return h.ground_classes.at(h.ground_class_at(map, 2 * x, 2 * y).value()).name;
        };
        // Route120/map.bin: 0x015 is MB_LONG_GRASS, and 0x208 (MB_LONG_GRASS_SOUTH_EDGE) the lawn south of it
        CHECK(material("ROUTE120", 29, 59) == "grass.long");
        CHECK(material("ROUTE120", 29, 60) == "grass");
        CHECK(material("ROUTE119", 31, 24) == "grass.long");
        CHECK(material("ROUTE119", 31, 25) == "grass");
    }

    TEST_CASE("the white crater is pale rock, inside and out") {
        const auto& h = shipped();
        auto material = [&](const char* map, int x, int y) {
            return h.ground_classes.at(h.ground_class_at(map, 2 * x, 2 * y).value()).name;
        };
        CHECK(material("SOOTOPOLIS_CITY", 45, 7) == "rock.pale");  // 0x207, below HOUSE2's door
        // Route126/map.bin: 0x33f, the crater seen from above, too deep to make anything out
        CHECK(material("ROUTE126", 41, 43) == "chasm");
        CHECK(material("ROUTE126", 44, 44) == "chasm");
        // 0x338, a rock of two by two tiles with only sea round it
        for (auto [x, y] : {std::pair{34, 19}, {17, 33}, {60, 39}, {12, 64}})
            CHECK((h.rock_at("ROUTE126", x, y) & RockInSea) != 0);
    }

    TEST_CASE("a fence stands on the ground its own metatile shows") {
        const auto& h = shipped();
        auto material = [&](int x, int y, int quarter) {
            return h.ground_classes
                .at(h.ground_class_at("RUSTBORO_CITY", 2 * x + quarter % 2, 2 * y + quarter / 2).value())
                .name;
        };
        // RustboroCity/map.bin, by the metatiles' lower layers: 0x2b7 is lawn, 0x2a7 paving, and
        // 0x318 (the railing along the west side) lawn to the west and paving to the east.
        for (int q = 0; q < 4; ++q) {
            CAPTURE(q);
            for (auto [x, y] : {std::pair{3, 40}, {10, 59}, {21, 59}}) CHECK(material(x, y, q) == "grass");
            CHECK(material(26, 7, q) == "paving.herringbone");
            CHECK(material(6, 12, q) == (q % 2 ? "paving.herringbone" : "grass"));
        }
        CHECK(h.outline_at("RUSTBORO_CITY", 6, 12));
    }

    TEST_CASE("a tree beside a street stands on the lawn its metatile shows") {
        const auto& h = shipped();
        auto material = [&](const char* map, int x, int y, int quarter) {
            return h.ground_classes.at(h.ground_class_at(map, 2 * x + quarter % 2, 2 * y + quarter / 2).value()).name;
        };
        // General's trees 0x1d4, 0x1d5, 0x1dc, 0x1dd and 0x1e7 have lawn round them
        // (or the tall grass beside them). Lavaridge's 0x218 has the slope's rock. (map.bin of each)
        for (int q = 0; q < 4; ++q) {
            CAPTURE(q);
            for (auto [x, y] : {std::pair{10, 13}, {11, 13}, {9, 16}, {10, 16}})
                CHECK(material("ROUTE104", x, y, q).starts_with("grass"));
            for (auto [x, y] : {std::pair{27, 23}, {19, 23}, {19, 24}, {3, 27}, {4, 27}})
                CHECK(material("LILYCOVE_CITY", x, y, q).starts_with("grass"));
            CHECK(material("ROUTE112", 22, 20, q) == "rock");
        }
    }

    TEST_CASE("heights are read across each connection") {
        Heights h = Heights::parse(Cross);
        CHECK(h.at("MID", 0, 0) == 0);
        CHECK(h.at("MID", 2, 1) == 5);
    // NORTH starts one tile in: its bottom row lies above MID's x 1 and 2
        CHECK(h.at("MID", 1, -1) == 12);   // c
        CHECK(h.at("MID", 2, -2) == 11);   // b
        CHECK(h.at("MID", 0, -1) == std::nullopt);
    // SOUTH starts one tile before MID: MID's x 0 is SOUTH's x 1
        CHECK(h.at("MID", 0, 2) == 37);    // B
        CHECK(h.at("MID", 2, 2) == 39);    // D
        CHECK(h.at("MID", 1, 3) == std::nullopt);
    // WEST has a scale of its own, 3 half-steps above MID's
        CHECK(h.at("MID", -1, 1) == 9 - 3);
        CHECK(h.at("MID", -2, 0) == 6 - 3);
        CHECK(h.at("WEST", 0, 0) == 6);
    // and FAR, two maps on, in WEST's scale and then MID's
        CHECK(h.at("MID", -3, 0) == 33 + 2 - 3);   // x
        CHECK(h.at("MID", -3, 1) == 34 + 2 - 3);   // y
        CHECK(h.at("MID", -4, 0) == std::nullopt);
        CHECK(h.at("MID", 3, 1) == 61);    // Z: EAST starts at MID's y 1
        CHECK(h.at("MID", 3, 0) == std::nullopt);
        CHECK(h.at("MID", -1, -1) == std::nullopt);   // past two edges
        CHECK(h.at("NOWHERE", 0, 0) == std::nullopt);
    // styles are found the same way
        CHECK(h.style_at("MID", 2, 1) == 1);
        CHECK(h.style_at("MID", 3, 1) == 1);    // EAST's only tile
        CHECK(h.style_at("MID", 2, -1) == 1);   // NORTH's (1, 1)
        CHECK(h.style_at("MID", 1, -1) == 0);   // NORTH's (0, 1)
        CHECK(h.style_at("MID", 3, 0) == std::nullopt);
    // and the rocks in the sea, where two meet: on MID, and none on a map without rocks or
    // past every map
        CHECK(h.rock_at("MID", 1, 0) == (RockInSea | RockEdgeE));
        CHECK(h.rock_at("MID", 2, 0) == (RockInSea | RockEdgeW));
        CHECK(h.rock_at("MID", 0, 0) == 0);
        CHECK_FALSE(h.rock_water_at("MID", 0, 0));
        CHECK(h.rock_water_at("MID", 1, 0) == 0);
        CHECK(h.rock_water_at("WEST", 0, 0) == 1);
        CHECK(h.rock_water_at("MID", -2, 0) == -2);
        CHECK(h.rock_at("MID", 2, -1) == 0);
        CHECK(h.rock_at("MID", 3, 0) == 0);
        REQUIRE(h.ground_at("MID", 2, 1));
        CHECK(h.ground_at("MID", 2, 1)->r == 1.f);
        CHECK(h.ground_at("MID", 2, 1)->g == doctest::Approx(0.5f).epsilon(0.01));
        CHECK(h.ground_at("MID", 0, 0)->r == 0.f);
        REQUIRE(h.styles.size() == 2);
        CHECK(h.styles[0].top.r == 1.f);
        CHECK(h.styles[0].face.b == 1.f);
        CHECK(h.styles[1].shape == TerrainStyle::Shape::Strata);
        CHECK(h.styles[1].bands == 3);
    }

    TEST_CASE("a bridge's deck is found across a connection, in the asking map's scale") {
        // EAST lies right of WEST, a row down and 3 half-steps up in WEST's scale
        const std::string two =
            R"({"game_code": "TEST", "styles": [{"name": "rock", "shape": "creased", "colors": {"top": "#ffffff", "lip": "#ffffff", "face": "#ffffff", "crease": "#ffffff"}}], "maps": {
  "WEST": {"width": 2, "height": 3, "rows": ["00", "00", "00"], "style_rows": ["00", "00", "00"], "ground_colors": ["#000000"], "ground_rows": ["00", "00", "00"], "decks": [[1, 1, 4, 1, 0]], "connections": [
            {"direction": "right", "offset": 1, "map": "EAST", "shift": 3}]},
  "EAST": {"width": 2, "height": 2, "rows": ["00", "00"], "style_rows": ["00", "00"], "ground_colors": ["#000000"], "ground_rows": ["00", "00"], "decks": [[0, 1, 6, 1, 1], [1, 1, 4.5, 1, 0, 0, -1.5]], "connections": []}}})";
        Heights h = Heights::parse(two);
        auto here = h.deck_at("WEST", 1, 1), there = h.deck_at("WEST", 2, 2);
        REQUIRE(here);
        CHECK(here->height == 4);
        CHECK(std::pair{here->under_x, here->under_y} == std::pair{1, 0});
        REQUIRE(there);
        CHECK(there->height == 6 + 3);
        CHECK(std::pair{there->under_x, there->under_y} == std::pair{3, 2});
        CHECK(there->rise_y == 0);
        auto ramp = h.deck_at("WEST", 3, 2);   // half a step up a tile and a half north
        REQUIRE(ramp);
        CHECK(ramp->height == 4.5f + 3);
        CHECK(ramp->rise_x == 0);
        CHECK(ramp->rise_y == -1.5f);
        CHECK_FALSE(h.deck_at("WEST", 0, 0));
        CHECK_FALSE(h.deck_at("WEST", 9, 9));
        // a deck, or the ground under it, that isn't on the map doesn't parse
        for (const char* bad : {"[[2, 1, 4, 1, 0]]", "[[1, 1, 4, 1, 3]]"}) {
            std::string t = two;
            t.replace(t.find("[[1, 1, 4, 1, 0]]"), 17, bad);
            CHECK_THROWS(Heights::parse(t));
        }
    }

    TEST_CASE("ground classes are read per quarter tile, across connections too") {
        Heights h = Heights::parse(Cross);
        REQUIRE(h.ground_classes.size() == 2);
        CHECK(h.ground_classes[1].name == "sand");
        CHECK(h.ground_classes[1].colour.g == 1.f);
        CHECK(h.ground_class_at("MID", 4, 0) == 1);   // tile (2, 0)'s north-west quarter
        CHECK(h.ground_class_at("MID", 3, 0) == 0);
        CHECK(h.ground_class_at("MID", 1, 3) == 1);   // tile (0, 1)'s south-east quarter
        CHECK(h.ground_class_at("MID", 2, 2) == 0);
    // WEST's quarters, west of MID: quarter -1 is WEST's last (3), -4 its first
        CHECK(h.ground_class_at("MID", -1, 0) == 1);
        CHECK(h.ground_class_at("MID", -3, 1) == 0);
        CHECK(h.ground_class_at("MID", -1, 2) == 0);
        CHECK(h.ground_class_at("MID", 2, -1) == std::nullopt);   // NORTH has no ground classes
        CHECK(h.ground_class_at("MID", 0, -1) == std::nullopt);   // no map there
    }

    TEST_CASE("unknown ground is filled from the ground around it") {
        std::vector<GroundClass> classes = {
            {"sand", {}}, {"grass", {}}, {"water", {}, true}, {"none", {}, false, true}};
        constexpr int S = 0, G = 1, W = 2, N = 3, U = -1;
        SUBCASE("each cell takes its neighbours' commonest class, ring by ring") {
        // 5 x 2: grass on the left, sand on the right, unknown between them
            std::vector<int> cells = {G, U, U, U, S, G, G, U, U, S};
            fill_ground(cells, 5, 2, classes);
        // ring 1: (1, 0) grass (two grass votes), (2, 1) grass, (3, 0) and (3, 1) sand;
        // ring 2: (2, 0) has grass below and on the left, sand on the right
            CHECK(cells == std::vector<int>{G, G, G, S, S, G, G, G, S, S});
        }
        SUBCASE("a plateau cannot fill the bank or an isolated intermediate level") {
            std::vector<int> cells = {W, U, U, U, G};
            fill_ground(cells, 5, 1, classes, {0, 0, 1, 2, 2});
            CHECK(cells == std::vector<int>{W, W, U, G, G});
        }
        SUBCASE("ties go to the class whose name sorts first") {
            std::vector<int> cells = {S, U, G};
            fill_ground(cells, 3, 1, classes);
            CHECK(cells[1] == G);   // "grass" < "sand"
        }
        SUBCASE("water fills only what the rest can't reach, and unknown classes are no ground") {
        // a tree by a pond stands on the grass: the gap next to the water takes the grass
            std::vector<int> cells = {W, U, U, G, W, N, N, N};
            fill_ground(cells, 4, 2, classes);
            CHECK(cells == std::vector<int>{W, G, G, G, W, G, G, G});
            std::vector<int> pond = {W, U};
            fill_ground(pond, 2, 1, classes);
            CHECK(pond[1] == W);
        }
        SUBCASE("with nothing known, nothing is filled") {
            std::vector<int> cells = {U, N};
            fill_ground(cells, 2, 1, classes);
            CHECK(cells == std::vector<int>{U, U});
        }
    }

    TEST_CASE("Route 105 keeps the interior ridge above the surrounding shelf and sea") {
        const auto* m = shipped().map("ROUTE105");
        REQUIRE(m);
    // General 073 and 075 face outwards inside 17A and 17C at y=30.
        CHECK(m->at(32, 30) == m->at(31, 30) + 2);
        CHECK(m->at(31, 30) == m->at(30, 30) + 2);
        CHECK(shipped().rock_water_at("ROUTE105", 32, 30) == m->at(30, 30));
        CHECK(shipped().rock_water_at("ROUTE105", 31, 30) == m->at(30, 30));
    }

    TEST_CASE("a third tier rises across the Route 124 to Route 126 connection") {
        const auto& h = shipped();
    // The upper outline continues south across the connection at x=75.
        auto sea = h.rock_water_at("ROUTE124", 75, 79);
        REQUIRE(sea);
        CHECK(h.at("ROUTE124", 75, 79) == *sea + 4);
        CHECK(h.at("ROUTE124", 75, 80) == *sea + 6);
        CHECK(h.rock_water_at("ROUTE124", 75, 80) == sea);
        CHECK((h.rock_at("ROUTE124", 75, 79) & RockEdgeS) == 0);
        CHECK((h.rock_at("ROUTE126", 75, 0) & RockEdgeN) == 0);
    }

    TEST_CASE("a sea rock requires a matching water plane below its surface") {
        std::string input = Cross;
        auto key = input.find("rock_water_rows");
        REQUIRE(key != std::string::npos);
        SUBCASE("missing levels") { input.replace(key, 1, "x"); }
        SUBCASE("submerged rock") { input.replace(input.find("000", key), 3, "010"); }
        CHECK_THROWS(Heights::parse(input));
    }

    TEST_CASE("adjoining sea rock shelves share a waterline even across cuts and map connections") {
        const auto& h = shipped();
        for (const auto& [name, m] : h.maps) {
            if (m.rocks.empty()) continue;
            for (int y = 0; y < m.height; ++y)
                for (int x = 0; x < m.width; ++x) {
                    if (!m.rock(x, y)) continue;
                    auto water = h.rock_water_at(name, x, y);
                    REQUIRE(water);
                    CHECK(*water < m.at(x, y));
                    for (auto [dx, dy] : {std::pair{0, 1}, {1, 0}}) {
                        int neighbour = h.rock_at(name, x + dx, y + dy);
                        if (!neighbour) continue;
                        INFO(name << " " << x << "," << y);
                        CHECK(h.rock_water_at(name, x + dx, y + dy) == water);
                    }
                }
        }
    }

    TEST_CASE("grey sea rocks rest on one water plane across all four quarters") {
        for (auto [name, x, y] : {std::tuple{"SLATEPORT_CITY", 3, 57},
                                  {"SLATEPORT_CITY", 37, 57},
                                  {"BATTLE_FRONTIER_OUTSIDE_WEST", 0, 4},
                                  {"SAFARI_ZONE_SOUTHEAST", 32, 5},
                                  {"BATTLE_FRONTIER_OUTSIDE_EAST", 66, 0}}) {
            INFO(name << " " << x << "," << y);
            const auto* m = shipped().map(name);
            REQUIRE(m);
            for (int j : {0, 1})
                for (int i : {0, 1}) CHECK(m->at(x + i, y + j) == m->at(x, y));
        }
    }

    TEST_CASE("the shipped heights cover the outdoor maps") {
        const Heights& h = shipped();
        CHECK(h.game_code == bpee().game_code);
        std::set<std::string> names;
        for (auto& [id, name] : bpee().maps) names.insert(name);
        for (auto& [name, m] : h.maps) {
            INFO(name);
            CHECK(names.contains(name));
            CHECK(m.heights.size() == static_cast<size_t>(m.width * m.height));
            for (auto& c : m.connections) CHECK(h.map(c.map) != nullptr);
        }
    // sizes from the decomp's data/layouts/layouts.json
        REQUIRE(h.map("LITTLEROOT_TOWN"));
        CHECK(h.map("LITTLEROOT_TOWN")->width == 20);
        CHECK(h.map("LITTLEROOT_TOWN")->height == 20);
        REQUIRE(h.map("ROUTE101"));
        CHECK(h.map("ROUTE101")->width == 20);
        CHECK(h.map("ROUTE101")->height == 20);
        CHECK(h.map("INSIDE_OF_TRUCK") == nullptr);   // indoors: no heights
    }

    TEST_CASE("every shipped map has a ground class for each quarter tile, none of them covered") {
        const Heights& h = shipped();
        REQUIRE(!h.ground_classes.empty());
        for (auto& [name, m] : h.maps) {
            INFO(name);
            CHECK(m.ground_classes.size() == static_cast<size_t>(4 * m.width * m.height));
            for (auto c : m.ground_classes) CHECK(h.ground_classes[c].name != "covered");
        }
    // Route 103's trees by its pond, at x 24 and 25 of its bottom rows, stand on grass
    // (data/layouts/Route103: grass under General's trees, the pond from x 26)
        const MapHeights* r103 = h.map("ROUTE103");
        REQUIRE(r103);
        for (int y = r103->height - 6; y < r103->height; y++)
            for (int x = 48; x < 52; x++) {
                INFO(x << "," << y);
                CHECK(h.ground_classes[r103->ground_class(x, 2 * y)].name == "grass");
            }
    }

    TEST_CASE("the beach house stands on sand, though its tiles are drawn over Slateport's lawn") {
        // Route 109's beach house covers (10, 2) to (14, 5), with sand (0x124) all round it
        // (data/layouts/Route109/map.bin)
        const Heights& h = shipped();
        const MapHeights* beach = h.map("ROUTE109");
        REQUIRE(beach);
        for (int qy = 2; qy < 14; qy++)
            for (int qx = 18; qx < 32; qx++) {
                INFO(qx << "," << qy);
                CHECK(h.ground_classes[beach->ground_class(qx, qy)].name == "sand");
            }
    }

    TEST_CASE("Lilycove's museum stands a cliff above the street, and its steps climb it") {
        // data/layouts/LilycoveCity/map.bin: the landing (0x212) at (11, 6), the steps (0x21a, 0x222) on
        // rows 7 and 8, the street from row 9 on, and the cliff (0x079) beside the steps on row 7
        const Heights& h = shipped();
        for (int x : {11, 12}) {
            CHECK(h.at("LILYCOVE_CITY", x, 6) == h.at("LILYCOVE_CITY", x, 9).value() + 2);
            CHECK(h.at("LILYCOVE_CITY", x, 7) == h.at("LILYCOVE_CITY", x, 9));
            CHECK(h.at("LILYCOVE_CITY", x, 8) == h.at("LILYCOVE_CITY", x, 9));
        }
        for (int x : {9, 10, 13, 14}) CHECK(h.surface_at("LILYCOVE_CITY", x, 7) == SurfaceRole::Face);
        // the street is paved (0x23b), and the flowers over it stand on grass (0x004 at (17, 6))
        const MapHeights* city = h.map("LILYCOVE_CITY");
        REQUIRE(city);
        CHECK(h.ground_classes[city->ground_class(18, 16)].name == "paving.tile.beige");
        CHECK(h.ground_classes[city->ground_class(34, 12)].name == "grass");
    }

    TEST_CASE("Route 119's river bank runs on in the shadow of the bridge") {
        // data/layouts/Route119/map.bin: the east bank's cliff (0x17a) from (24, 88) on, and its shaded
        // copies on both sides of the bridge on rows 84 and 85 (0x2bb at y 83, 0x2c3 at y 86 and 87)
        for (int y : {83, 86, 87, 88, 89}) CHECK(shipped().surface_at("ROUTE119", 24, y) == SurfaceRole::Face);
    }

    TEST_CASE("Route 111's cliffs have their faces in Mauville's copies too, and its hall stands in a hollow") {
        const Heights& h = shipped();
        // data/layouts/Route111/map.bin: the cliff round the gate (0x3b7, 0x3ad,
        // 0x3c7), whose rock looks south like the General tileset's next to it (0x07c)
        for (int x : {30, 31, 32}) CHECK(h.surface_at("ROUTE111", x, 112) == SurfaceRole::Face);
        // the edge behind the hall's roof (0x3b9) and the rocks before its foot (0x3f9): lips like 0x0bf and
        // 0x0be beside them, with the hall's own row (0x3fb to 0x3fc) lower than both, and level
        for (int x = 29; x <= 33; x++) {
            CHECK(h.surface_at("ROUTE111", x, 106) == SurfaceRole::Lip);
            CHECK(h.surface_at("ROUTE111", x, 111) == SurfaceRole::Lip);
            CHECK(h.at("ROUTE111", x, 110).value() < h.at("ROUTE111", x, 111).value());
            CHECK(h.at("ROUTE111", x, 110) == h.at("ROUTE111", 29, 110));
        }
        // the gate's foot is level with the lawn before it (0x1d1)
        CHECK(h.at("ROUTE111", 31, 113) == h.at("ROUTE111", 31, 114));
        // the sand by the boulder (0x122 at (16, 102)) runs up to the foot of the cliff west of it (0x225)
        const MapHeights* route = h.map("ROUTE111");
        REQUIRE(route);
        for (int y : {100, 101}) CHECK(h.ground_classes[route->ground_class(31, 2 * y)].name == "sand");
        // the sand's upper edge (0x119, a pixel of grass) lies along the foot of the cliff and the steps in
        // it (0x091 and 0x0e8 in row 37): the sand runs on to the rock, with no grass between
        for (int x = 14; x <= 18; x++)
            for (int qx : {2 * x, 2 * x + 1})
                CHECK(h.ground_classes[route->ground_class(qx, 2 * 37 + 1)].name == "sand");
        // while the grass beside the round patch of sand (0x11a at (12, 36)) shows by the cliff's west side (0x070)
        CHECK(h.ground_classes[route->ground_class(2 * 13, 2 * 36 + 1)].name == "grass");
    }

    TEST_CASE("Route 120's cliffs turn at their corners, and its lawns stay green up to their edges") {
        const Heights& h = shipped();
        // data/layouts/Route120/map.bin: the small rock with 0x230, 0x232 over 0x240, 0x242
        for (auto [x, y] : {std::pair{3, 50}, {4, 50}, {3, 51}, {4, 51}})
            CHECK(h.surface_at("ROUTE120", x, y) == SurfaceRole::Corner);
        for (int y : {79, 80, 81}) CHECK(h.surface_at("ROUTE120", 29, y) == SurfaceRole::Face); // 0x238
        CHECK(h.surface_at("ROUTE120", 24, 22) == SurfaceRole::Lip); // 0x20e
        for (int x = 32; x <= 38; x++) { // the wall's lower row, behind the crowns of trees (0x0ce)
            CHECK(h.surface_at("ROUTE120", x, 85) == SurfaceRole::Face);
            CHECK(h.at("ROUTE120", x, 85) == h.at("ROUTE120", x, 86));
        }
        const MapHeights* route = h.map("ROUTE120");
        REQUIRE(route);
        // The line at the north of a lawn (0x002) is a step down to the next lawn, and a level bank by the lake.
        for (int y : {77, 78}) CHECK(h.surface_at("ROUTE120", 33, y) == SurfaceRole::Lip);
        CHECK(h.at("ROUTE120", 33, 78) == h.at("ROUTE120", 33, 77).value() + 2);
        CHECK(h.surface_at("ROUTE120", 26, 79) == SurfaceRole::Ground);
        CHECK(h.at("ROUTE120", 26, 79) == h.at("ROUTE120", 26, 80));
        // the two lawns with a lip at their far edge (0x26c, 0x0d3), and the bare rock on the small rock (0x231)
        for (auto [x, y, ground] : {std::tuple{32, 77, "grass"}, {32, 78, "grass"}, {7, 52, "rock"}})
            for (int q = 0; q < 4; q++)
                CHECK(h.ground_classes[route->ground_class(2 * x + q % 2, 2 * y + q / 2)].name == ground);
    }

    TEST_CASE("Lavaridge's hot spring is level with the town, a cliff below the duckboards") {
        const Heights& h = shipped();
        // the water (0x2a3), the lawn behind the Pokemon Center (0x24a), the hot sand (0x2a8), the paths
        // from the Center's and the Mart's doors (0x120), and the lawn by the houses (0x001)
        for (auto [x, y] : {std::pair{3, 3}, {8, 3}, {4, 8}, {9, 7}, {15, 6}, {9, 16}})
            CHECK(h.at("LAVARIDGE_TOWN", x, y) == h.at("LAVARIDGE_TOWN", 5, 5));
        // one row of cliff face (0x274 at (8, 2)) up to the boards (0x2ae)
        CHECK(h.at("LAVARIDGE_TOWN", 8, 1) == h.at("LAVARIDGE_TOWN", 5, 5).value() + 2);
        const MapHeights* town = h.map("LAVARIDGE_TOWN");
        REQUIRE(town);
        CHECK(h.ground_classes[town->ground_class(8, 16)].name == "sand.hot");
        CHECK(h.ground_classes[town->ground_class(20, 20)].name == "sand");
        CHECK(h.ground_classes[town->ground_class(18, 6)].name == "grass"); // not the path at its front
    }

    TEST_CASE("Ever Grande's stone walls stand on the level ground of the path they line") {
        const Heights& h = shipped();
        // the wall south of the path (0x234), at the foot of the rock behind it (0x069), and the path (0x23d)
        for (int x = 21; x <= 30; x++) CHECK(h.at("EVER_GRANDE_CITY", x, 32) == h.at("EVER_GRANDE_CITY", 22, 29));
        CHECK(h.at("EVER_GRANDE_CITY", 22, 33) > h.at("EVER_GRANDE_CITY", 22, 32));
        const MapHeights* city = h.map("EVER_GRANDE_CITY");
        REQUIRE(city);
        CHECK(h.ground_classes[city->ground_class(44, 58)].name == "paving.brick");
        CHECK(h.ground_classes[city->ground_class(38, 56)].name == "grass"); // 0x001
    }

    TEST_CASE("past Littleroot Town's edges the border forest stands on grass") {
        // Littleroot connects only to Route 101 (up); west, east and south its border block,
        // trees (data/layouts/LittlerootTown: border.bin), fill the view. Filled in from the
        // town's ground, as the 3D view does, it's grass, not unknown.
        const Heights& h = shipped();
        constexpr int Margin = 8, W = 2 * (20 + 2 * Margin), H = 2 * (20 + 2 * Margin);
        std::vector<int> cells(static_cast<size_t>(W * H));
        for (int qy = 0; qy < H; qy++)
            for (int qx = 0; qx < W; qx++)
                cells[static_cast<size_t>(qy) * W + qx] =
                    h.ground_class_at("LITTLEROOT_TOWN", qx - 2 * Margin, qy - 2 * Margin).value_or(-1);
        REQUIRE(cells[static_cast<size_t>(2 * Margin) * W] == -1); // west of the town: no map
        for (const auto& c : h.ground_classes) {
            INFO(c.name);
            CHECK(c.fill_last == (c.name.starts_with("water") || c.name == "seabed")); // grounds_bpee.json's fill_last
            CHECK(c.unknown == (c.name == "covered" || c.name == "none"));
        }
        fill_ground(cells, W, H, h.ground_classes);
        for (int qy = 2 * Margin; qy < H; qy++)
            for (int qx : {0, 2 * Margin - 1, W - 1}) {
                INFO(qx << "," << qy);
                REQUIRE(cells[static_cast<size_t>(qy) * W + qx] >= 0);
                CHECK(h.ground_classes[static_cast<size_t>(cells[static_cast<size_t>(qy) * W + qx])].name == "grass");
            }
    }

    TEST_CASE("a path's rounded corner is outlined as the tileset draws it") {
        const Heights& h = shipped();
        auto name = [&](const GroundOutline& o, int px, int py) {
            return h.ground_classes[o.classes[static_cast<size_t>(py) * GroundOutline::Size + static_cast<size_t>(px)]]
                .name;
        };
        // General 0x1d0, the pale path's north-west corner (data/tilesets/primary/general): the
        // lawn fills six pixels of its top row and one of its left column's middle. Oldale Town
        // has it at (9, 0) (data/layouts/OldaleTown/map.bin).
        const auto* path = h.outline_at("OLDALE_TOWN", 9, 0);
        REQUIRE(path);
        CHECK(name(*path, 5, 0) == "grass");
        CHECK(name(*path, 6, 0) == "grass.path");
        CHECK(name(*path, 0, 6) == "grass");
        CHECK(name(*path, 1, 6) == "grass.path");
        CHECK(name(*path, 15, 15) == "grass.path");
        // General 0x118, the same corner of sand: Route 104 at (15, 2)
        const auto* sand = h.outline_at("ROUTE104", 15, 2);
        REQUIRE(sand);
        CHECK(name(*sand, 0, 0) == "grass");
        CHECK(name(*sand, 15, 0) == "sand");
        CHECK(name(*sand, 8, 8) == "sand");
        // Slateport 0x208, the same corner of the pale cobbles (data/tilesets/secondary/slateport):
        // the city's northern street at (17, 10) (data/layouts/SlateportCity/map.bin)
        const auto* cobble = h.outline_at("SLATEPORT_CITY", 17, 10);
        REQUIRE(cobble);
        CHECK(name(*cobble, 2, 2) == "grass");
        CHECK(name(*cobble, 3, 2) == "paving.cobble.pale");
        CHECK(name(*cobble, 0, 13) == "grass");
        CHECK(name(*cobble, 15, 15) == "paving.cobble.pale");
        // plain grass has no line in it, and the next map's tiles are found across the connection
        // (Route 103's lower side is Oldale Town at offset 0: data/maps/Route103/map.json)
        CHECK(h.outline_at("LITTLEROOT_TOWN", 0, 0) == nullptr);
        CHECK(h.outline_at("ROUTE103", 9, h.map("ROUTE103")->height) == path);
        for (const auto& o : h.outlines)
            for (auto c : o.classes) CHECK(!h.ground_classes[c].unknown);
    }

    TEST_CASE("a rock edge reaches the wall foot and bare stone without outlining other grounds") {
        std::vector<GroundClass> classes = {{"grass", {}}, {"rock", {}}, {"rock.olive", {}}, {"path", {}}};
        auto looks = parse_ground_looks(R"({"looks": {"grass": {"edges": {"rock": {}}}}})", classes);
        CHECK(looks[0].crisp);
        CHECK(looks[0].edges.contains(1));
        CHECK(looks[0].edges.contains(2));
        CHECK_FALSE(looks[0].edges.contains(3));
        CHECK_FALSE(looks[3].crisp);
    }

    TEST_CASE("a look's edges name a class, its family or any, the most exact first") {
        std::vector<GroundClass> classes = {{"grass", {}}, {"grass.path", {}}, {"paving.slab", {}}, {"sand", {}}};
        auto looks = parse_ground_looks(R"({"looks": {"sand": {"edges": {
            "*": {"rim": [0.5, 0, 0]}, "grass": {"rim": [0.25, 0, 0]}, "grass.path": {"rim": [0, 0, 0]}}},
            "grass.path": {"edges": {"grass": {}}}}})",
                                        classes);
        CHECK(looks[3].edges.at(0).rim.r == 0.25f);
        CHECK(looks[3].edges.at(1).rim.r == 0.f);
        CHECK(looks[3].edges.at(2).rim.r == 0.5f);
        CHECK_FALSE(looks[3].edges.contains(3)); // not against itself
        CHECK(looks[1].edges.size() == 1);
        CHECK(looks[1].edges.at(0).rim.r == 1.f);
        CHECK(looks[0].edges.empty());
        // a rim can be lighter than its ground, but a colour is at most 1
        CHECK(parse_ground_looks(R"({"looks": {"sand": {"edges": {"*": {"rim": [1.25, 1, 1]}}}}})", classes)[3]
                  .edges.at(0)
                  .rim.r == 1.25f);
        CHECK_THROWS(parse_ground_looks(R"({"looks": {"sand": {"edges": {"*": {"rim": [2, 0, 0]}}}}})", classes));
        CHECK_THROWS(parse_ground_looks(R"({"looks": {"sand": {"colour": [1.25, 0, 0]}}})", classes));
    }

    TEST_CASE("connections in the shipped heights are the decomp's") {
        // data/maps/Route103/map.json: Oldale Town below at offset 0, Route 110 to the right at -60
        const MapHeights* r103 = shipped().map("ROUTE103");
        REQUIRE(r103);
        REQUIRE(r103->connections.size() == 2);
        CHECK(r103->connections[0].direction == Dir::South);
        CHECK(r103->connections[0].offset == 0);
        CHECK(r103->connections[0].map == "OLDALE_TOWN");
        CHECK(r103->connections[1].direction == Dir::East);
        CHECK(r103->connections[1].offset == -60);
        CHECK(r103->connections[1].map == "ROUTE110");
    }

    TEST_CASE("heights agree across the seam between Route 101 and Littleroot Town") {
        // Route 101's path runs south into Littleroot Town (Route101/map.json: Littleroot down,
        // offset 0); both sides are walkable ground at x 10-11, so they stand level, seen from
        // either map
        const Heights& h = shipped();
        for (int x = 10; x <= 11; x++) {
            INFO("x " << x);
            auto above = h.at("ROUTE101", x, 19), below = h.at("ROUTE101", x, 20);
            REQUIRE(above);
            REQUIRE(below);
            CHECK(*above == *below);
            CHECK(*h.at("LITTLEROOT_TOWN", x, -1) == *h.at("LITTLEROOT_TOWN", x, 0));
        }
    }

    TEST_CASE("a connection's shift is the other way's, negated") {
        // each map has its own scale; a pair of neighbours agrees on how far apart they are
        for (const auto& [name, m] : shipped().maps)
            for (const auto& c : m.connections) {
                const MapHeights* o = shipped().map(c.map);
                REQUIRE(o);
                for (const auto& back : o->connections)
                    if (back.map == name) {
                        INFO(name << " <-> " << c.map);
                        CHECK(back.shift == -c.shift);
                    }
            }
    }

} // TEST_SUITE
