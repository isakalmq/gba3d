// Solved tile heights (native/data/heights_bpee.json, tools/heights/export.py): looking them
// up across map connections, and the shipped file against the decomp. No ROM needed.
#include <set>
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
              "ground_class_rows": ["000011", "000011", "110000", "110000"], "connections": [
              {"direction": "up", "offset": 1, "map": "NORTH"}, {"direction": "down", "offset": -1, "map": "SOUTH"},
              {"direction": "left", "offset": 0, "map": "WEST", "shift": -3}, {"direction": "right", "offset": 1, "map": "EAST"}]},
  "NORTH": {"width": 2, "height": 2, "rows": ["ab", "cd"], "style_rows": ["00", "01"], "ground_colors": ["#000000", "#ff8000"], "ground_rows": ["00", "01"], "connections": []},
  "SOUTH": {"width": 4, "height": 1, "rows": ["ABCD"], "style_rows": ["0000"], "ground_colors": ["#000000", "#ff8000"], "ground_rows": ["0000"], "connections": []},
  "WEST":  {"width": 2, "height": 2, "rows": ["67", "89"], "style_rows": ["00", "00"], "ground_colors": ["#000000", "#ff8000"], "ground_rows": ["00", "00"], "ground_class_rows": ["0011", "0011", "0000", "0000"], "connections": [
              {"direction": "left", "offset": 0, "map": "FAR", "shift": 2}]},
  "FAR":   {"width": 1, "height": 2, "rows": ["x", "y"], "style_rows": ["0", "0"], "ground_colors": ["#000000"], "ground_rows": ["0", "0"], "connections": []},
  "EAST":  {"width": 1, "height": 1, "rows": ["Z"], "style_rows": ["1"], "ground_colors": ["#000000", "#ff8000"], "ground_rows": ["1"], "connections": []}}})";

}  // namespace

TEST_SUITE("data") {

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
    std::vector<GroundClass> classes = {{"sand", {}}, {"grass", {}}, {"water", {}, true}, {"none", {}, false, true}};
    constexpr int S = 0, G = 1, W = 2, N = 3, U = -1;
    SUBCASE("each cell takes its neighbours' commonest class, ring by ring") {
        // 5 x 2: grass on the left, sand on the right, unknown between them
        std::vector<int> cells = {G, U, U, U, S,
                                  G, G, U, U, S};
        fill_ground(cells, 5, 2, classes);
        // ring 1: (1, 0) grass (two grass votes), (2, 1) grass, (3, 0) and (3, 1) sand;
        // ring 2: (2, 0) has grass below and on the left, sand on the right
        CHECK(cells == std::vector<int>{G, G, G, S, S,
                                        G, G, G, S, S});
    }
    SUBCASE("ties go to the class whose name sorts first") {
        std::vector<int> cells = {S, U, G};
        fill_ground(cells, 3, 1, classes);
        CHECK(cells[1] == G);   // "grass" < "sand"
    }
    SUBCASE("water fills only what the rest can't reach, and unknown classes are no ground") {
        // a tree by a pond stands on the grass: the gap next to the water takes the grass
        std::vector<int> cells = {W, U, U, G,
                                  W, N, N, N};
        fill_ground(cells, 4, 2, classes);
        CHECK(cells == std::vector<int>{W, G, G, G,
                                        W, G, G, G});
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

TEST_CASE("the rock over Route 105's cave is a plateau of rock, not the beach around it") {
    // data/layouts/Route105/map.bin: the cave's rock, door at (9, 20), top row 0x172 0x17B
    // 0x174 at y = 17 and Dewford's 0x341 0x071 0x342 at y = 18, all blocked
    const Heights& h = shipped();
    const MapHeights* r105 = h.map("ROUTE105");
    REQUIRE(r105);
    for (int y : {17, 18})
        for (int x = 8; x <= 10; x++)
            for (int q = 0; q < 4; q++) {
                INFO(x << "," << y << " quarter " << q);
                CHECK(h.ground_classes[r105->ground_class(2 * x + q % 2, 2 * y + q / 2)].name == "rock");
            }
    CHECK(h.ground_classes[r105->ground_class(2 * 9, 2 * 21)].name == "sand");   // the beach below the door
    // and it's drawn as the plateau it is: rows 17-18 two steps up, its south face (rows 19
    // and 20, the door in it) rising from the beach
    for (int x = 8; x <= 10; x++) {
        INFO(x);
        CHECK(r105->at(x, 17) == 4);
        CHECK(r105->at(x, 18) == 4);
        CHECK(r105->at(x, 19) == 2);
        CHECK(r105->at(x, 20) == 0);
    }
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
            cells[static_cast<size_t>(qy) * W + qx] = h.ground_class_at("LITTLEROOT_TOWN", qx - 2 * Margin, qy - 2 * Margin).value_or(-1);
    REQUIRE(cells[static_cast<size_t>(2 * Margin) * W] == -1);   // west of the town: no map
    for (const auto& c : h.ground_classes) {
        INFO(c.name);
        CHECK(c.fill_last == (c.name.starts_with("water") || c.name == "seabed"));   // grounds_bpee.json's fill_last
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

}  // TEST_SUITE
