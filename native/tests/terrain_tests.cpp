// The terrain mesh (terrain.cpp) on hand-made tiles: no ROM needed.
#include <algorithm>
#include <cmath>
#include <map>
#include <set>
#include <string>
#include <tuple>
#include <vector>

#include "support.hpp"
#include "terrain.hpp"

using namespace emerald;

namespace {

const std::vector<TerrainStyle>& styles() {
    static const std::vector<TerrainStyle> s = [] {
        TerrainStyle rock;
        rock.name = "rock";
        rock.shape = TerrainStyle::Shape::Creased;
        rock.relief = 0.15f;
        rock.top = {0.8f, 0.7f, 0.6f}, rock.lip = {1, 1, 1}, rock.face = {0.5f, 0.4f, 0.4f}, rock.crease = {0.2f, 0.1f, 0.1f};
        TerrainStyle strata = rock;
        strata.name = "strata";
        strata.shape = TerrainStyle::Shape::Strata;
        return std::vector{rock, strata};
    }();
    return s;
}

/// Tiles from rows: '.' flat, '#' free (blocked: a tree), 'r' free and bare rock, '~' water,
/// '1' a free tile of the second style; heights per tile in `h` (rows of digits, world units).
TerrainInput input(const std::vector<std::string>& kinds, const std::vector<std::string>& h) {
    TerrainInput in;
    in.height = static_cast<int>(kinds.size());
    in.width = static_cast<int>(kinds[0].size());
    in.styles = &styles();
    for (int y = 0; y < in.height; y++)
        for (int x = 0; x < in.width; x++) {
            TerrainTile t;
            char k = kinds[y][x];
            t.kind = k == '.' ? TerrainTile::Kind::Flat : k == '~' ? TerrainTile::Kind::Water : TerrainTile::Kind::Free;
            t.style = k == '1' ? 1 : 0;
            t.rock = k == 'r';
            t.height = static_cast<float>(h[y][x] - '0');
            t.top = {0.3f, 0.6f, 0.3f};
            in.tiles.push_back(t);
        }
    return in;
}

using P = std::tuple<float, float, float>;
P at(const TerrainMesh& m, size_t i) { return {m.positions[i * 3], m.positions[i * 3 + 1], m.positions[i * 3 + 2]}; }

/// The heights of the mesh's vertices that lie on a point (x, z), ignoring walls' bottoms.
std::vector<float> heights_at(const TerrainMesh& m, float x, float z) {
    std::vector<float> out;
    for (size_t i = 0; i < m.vertex_count(); i++) {
        auto [px, py, pz] = at(m, i);
        if (std::fabs(px - x) < 1e-4f && std::fabs(pz - z) < 1e-4f) out.push_back(py);
    }
    return out;
}

}  // namespace

TEST_SUITE("data") {

TEST_CASE("flat ground is level quads facing up") {
    auto m = build_terrain(input({"...", "..."}, {"222", "222"}));
    CHECK(m.vertex_count() == 6 * 4);
    CHECK(m.indices.size() == 6 * 6);
    for (size_t i = 0; i < m.vertex_count(); i++) {
        CHECK(m.positions[i * 3 + 1] == doctest::Approx(2));
        CHECK(m.normals[i * 3 + 1] == doctest::Approx(1));
        CHECK(m.colours[i * 3 + 1] == doctest::Approx(0.6f));
    }
}

TEST_CASE("the region's origin places the tiles") {
    auto in = input({"."}, {"0"});
    in.x0 = 10, in.y0 = -3;
    auto m = build_terrain(in);
    std::set<std::pair<float, float>> xz;
    for (size_t i = 0; i < m.vertex_count(); i++) xz.insert({m.positions[i * 3], m.positions[i * 3 + 2]});
    CHECK(xz == std::set<std::pair<float, float>>{{10, -3}, {11, -3}, {10, -2}, {11, -2}});
}

TEST_CASE("a cliff face rises across its own tile, from the ground below to the ground above") {
    // a row of face tiles (free, low) between high ground to the north and low ground south
    auto m = build_terrain(input({"...", "###", "..."}, {"111", "000", "000"}));
    for (float x : {0.f, 1.f, 1.5f, 3.f}) {
        INFO("x " << x);
        for (float h : heights_at(m, x, 1)) CHECK(h == doctest::Approx(1));   // meets the top
        for (float h : heights_at(m, x, 2)) CHECK(h == doctest::Approx(0));   // and the foot
    }
    // nothing else is needed to close a gap: no walls
    for (size_t i = 0; i < m.vertex_count(); i++) CHECK(m.normals[i * 3 + 1] > 0.f);
    float lo = 1e9f, hi = -1e9f;
    for (size_t i = 0; i < m.vertex_count(); i++) lo = std::min(lo, m.positions[i * 3 + 1]), hi = std::max(hi, m.positions[i * 3 + 1]);
    CHECK(lo >= -0.25f);
    CHECK(hi <= 1.25f);
}

TEST_CASE("a cliff standing in the sea rises out of the water, not from a ledge at the water's level") {
    // an outcrop: two tiles up, a ring of rock at the water's level round them, the sea
    std::vector<std::string> kinds = {"~~~~~~", "~rrrr~", "~rrrr~", "~rrrr~", "~~~~~~"};
    std::vector<std::string> h = {"000000", "000000", "002200", "000000", "000000"};
    auto in = input(kinds, h);
    auto m = build_terrain(in);
    auto top = [&](float x, float z) {
        auto hs = heights_at(m, x, z);
        REQUIRE(!hs.empty());
        return *std::max_element(hs.begin(), hs.end());
    };
    // the ring's outer edge lies on the water's bed, under the water drawn over it
    for (auto [x, z] : {std::pair{1.f, 1.f}, {3.f, 1.f}, {5.f, 2.f}, {1.f, 3.f}}) CHECK(top(x, z) < -0.5f);
    for (int x = 1; x <= 4; x++) CHECK(rock_foot(in, x, 1) == doctest::Approx(0));
    CHECK(!rock_foot(in, 2, 2));                         // the top is above it
    CHECK(top(3, 2) > 1.5f);                             // and the rock rises out of it
    // rock beside ground people walk on (a cliff on a beach) and a tree by the water keep theirs
    auto shore = input({"~r.", "~r."}, {"000", "000"});
    CHECK(!rock_foot(shore, 1, 0));
    CHECK(!rock_foot(input({"#~"}, {"00"}), 0, 0));
    // and so does rock above the water
    CHECK(!rock_foot(input({"~r~"}, {"010"}), 1, 0));
}

TEST_CASE("two rocks side by side that the game draws apart are parted by a groove down to the water") {
    // two rocks a step above the sea, touching along x = 3
    auto in = input({"~~~~~~", "~rrrr~", "~rrrr~", "~~~~~~"}, {"000000", "011110", "011110", "000000"});
    auto lowest = [](const TerrainMesh& m, float x) {
        float lo = 1e9f;
        for (float z : {1.5f, 2.f, 2.5f})
            for (float h : heights_at(m, x, z)) lo = std::min(lo, h);
        REQUIRE(lo < 1e8f);
        return lo;
    };
    auto joined = build_terrain(in);
    CHECK(lowest(joined, 3) == doctest::Approx(1));     // unmarked: one block, level across
    for (int y : {1, 2}) {
        in.tiles[static_cast<size_t>(y * in.width + 2)].rock_edges = RockEdgeE;
        in.tiles[static_cast<size_t>(y * in.width + 3)].rock_edges = RockEdgeW;
    }
    auto apart = build_terrain(in);
    CHECK(lowest(apart, 3) < 0);                        // a groove where they meet, into the water
    CHECK(lowest(apart, 3) > -0.5f);
    CHECK(lowest(apart, 2) == doctest::Approx(1));      // their tops stay level
    CHECK(lowest(apart, 4) == doctest::Approx(1));
    // which the view draws over the tiles beside the groove
    CHECK(water_under(in, 2, 1) == doctest::Approx(0));
    CHECK(water_under(in, 3, 2) == doctest::Approx(0));
    CHECK(!water_under(in, 1, 1));
    // one side's mark is enough
    for (int y : {1, 2}) in.tiles[static_cast<size_t>(y * in.width + 3)].rock_edges = 0;
    CHECK(lowest(build_terrain(in), 3) == doctest::Approx(lowest(apart, 3)));
}

TEST_CASE("free tiles that blend share their edges exactly") {
    // two face tiles side by side: every vertex on their shared edge is at the same place in both
    auto in = input({"..", "##", ".."}, {"11", "00", "00"});
    in.detail = 6;
    auto m = build_terrain(in);
    std::multiset<P> on_edge;
    for (size_t i = 0; i < m.vertex_count(); i++) {
        auto [x, y, z] = at(m, i);
        (void)y;
        if (z > 1 + 1e-4f && z < 2 - 1e-4f && std::fabs(x - 1) < 0.5f) on_edge.insert(at(m, i));
    }
    // the shared edge's inner vertices: once from each tile, at the very same spot
    std::map<P, int> count;
    for (const auto& p : on_edge) count[p]++;
    int pairs = 0;
    for (auto& [p, c] : count)
        if (std::get<0>(p) == doctest::Approx(1).epsilon(0.2) && c == 2) pairs++;
    CHECK(pairs >= in.detail - 1);
}

TEST_CASE("a drop to lower ground gets a rounded rim and a wall down to it") {
    // a free block one unit above flat ground on every side
    auto m = build_terrain(input({"...", ".#.", "..."}, {"000", "010", "000"}));
    auto walls = 0;
    for (size_t i = 0; i < m.vertex_count(); i++) walls += m.normals[i * 3 + 1] == 0.f;
    CHECK(walls >= 4 * 4);   // a wall on each side, at least a quad each
    // the rim sinks below the block's top, the wall reaches the ground
    auto rim = heights_at(m, 1.5f, 1);   // the middle of the block's north edge
    REQUIRE(!rim.empty());
    CHECK(*std::max_element(rim.begin(), rim.end()) < 1.f);
    CHECK(*std::max_element(rim.begin(), rim.end()) > 0.5f);
    CHECK(*std::min_element(rim.begin(), rim.end()) <= 0.f);
    // the block's middle stays at its height
    auto top = heights_at(m, 1.5f, 1.5f);
    REQUIRE(!top.empty());
    CHECK(top[0] == doctest::Approx(1));
}

TEST_CASE("water has a bed below its surface, and its banks a wall") {
    auto in = input({".~"}, {"11"});
    in.water_depth = 0.5f;
    auto m = build_terrain(in);
    auto bed = heights_at(m, 2, 0);
    REQUIRE(!bed.empty());
    CHECK(bed[0] == doctest::Approx(0.5f));
    auto bank = heights_at(m, 1, 0);
    CHECK(*std::min_element(bank.begin(), bank.end()) < 0.5f);
    CHECK(*std::max_element(bank.begin(), bank.end()) == doctest::Approx(1));
}

TEST_CASE("the same tiles build the same mesh") {
    auto in = input({"..1#", "1##.", "...."}, {"2210", "1100", "0000"});
    auto a = build_terrain(in), b = build_terrain(in);
    CHECK(a.positions == b.positions);
    CHECK(a.colours == b.colours);
    CHECK(a.indices == b.indices);
}

/// The colour of the highest vertex at a point (x, z).
std::tuple<float, float, float> colour_at(const TerrainMesh& m, float x, float z) {
    float best = -1e9f;
    std::tuple<float, float, float> c{-1, -1, -1};
    for (size_t i = 0; i < m.vertex_count(); i++) {
        auto [px, py, pz] = at(m, i);
        if (std::fabs(px - x) < 1e-3f && std::fabs(pz - z) < 1e-3f && py > best)
            best = py, c = {m.colours[i * 3], m.colours[i * 3 + 1], m.colours[i * 3 + 2]};
    }
    return c;
}

/// Ground colours per quarter for `in`: the left `split` quarter columns red, the rest blue.
void split_ground(TerrainInput& in, int split) {
    in.ground.clear();
    for (int qy = 0; qy < 2 * in.height; qy++)
        for (int qx = 0; qx < 2 * in.width; qx++) in.ground.push_back(qx < split ? Colour{1, 0, 0} : Colour{0, 0, 1});
}

TEST_CASE("ground takes its quarters' colours, blended between their centres") {
    auto in = input({"..."}, {"000"});
    split_ground(in, 3);   // the middle tile's west quarter is red, its east one blue
    auto m = build_terrain(in);
    CHECK(std::get<0>(colour_at(m, 0, 0)) == doctest::Approx(1));   // all red around: one quad
    CHECK(std::get<2>(colour_at(m, 3, 1)) == doctest::Approx(1));   // all blue around
    auto [r, g, b] = colour_at(m, 1.5f, 0.5f);   // on the boundary: half each
    CHECK(r == doctest::Approx(0.5f));
    CHECK(b == doctest::Approx(0.5f));
}

TEST_CASE("a shaped tile's level parts take the ground's colour, not its rock's") {
    // A tree by level water keeps its ground all the way to the waterline.
    auto in = input({"#~"}, {"11"});
    split_ground(in, 4);   // all red
    auto m = build_terrain(in);
    auto edge = heights_at(m, 1, 0.5f);
    REQUIRE(!edge.empty());
    CHECK(*std::max_element(edge.begin(), edge.end()) == doctest::Approx(1));
    auto [r, g, b] = colour_at(m, 0.5f, 0.5f);
    CHECK(r == doctest::Approx(1).epsilon(0.05));
    CHECK(g == doctest::Approx(0).epsilon(0.05));
}

TEST_CASE("level banks beside trees have no false shadow from the submerged bed") {
    auto in = input({"###", "#~#", "###"}, {"111", "111", "111"});
    split_ground(in, 6);
    in.water_depth = 0.5f;
    auto mesh = build_terrain(in);
    for (auto [x, z] : {std::pair{1.f, 1.5f}, {2.f, 1.5f}, {1.5f, 1.f}, {1.5f, 2.f}}) {
        CAPTURE(x);
        CAPTURE(z);
        CHECK(std::get<0>(colour_at(mesh, x, z)) == doctest::Approx(1));
    }
}

}  // TEST_SUITE
