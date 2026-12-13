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
        TerrainStyle boulder = rock;
        boulder.name = "boulder";
        boulder.mound = true;
        return std::vector{rock, strata, boulder};
    }();
    return s;
}

/// Tiles from rows: '.' flat, '#' free (blocked: a tree), 'r' free and bare rock, '~' water,
/// '1' a free tile of the second style, 'o' a free tile of the third (a mound); heights per
/// tile in `h` (rows of digits, world units).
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
            t.style = k == '1' ? 1 : k == 'o' ? 2 : 0;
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

TEST_CASE("a boulder of four tiles is a round dome, peaking where they meet, its foot under the water") {
    auto in = input({"~~~~", "~oo~", "~oo~", "~~~~"}, {"0000", "0110", "0110", "0000"});
    auto m = build_terrain(in);
    auto peak = heights_at(m, 2, 2);
    REQUIRE(!peak.empty());
    for (float h : peak) CHECK(h == doctest::Approx(1).epsilon(0.2));   // the top, where the four meet
    // its outline at the water's surface (0) is round: as far from the peak straight out as
    // toward the corners of its square, and inside the square
    auto waterline = [&](float dx, float dz) {
        float lo = 0, hi = 1.5f;   // along the ray, where the surface crosses 0
        for (int i = 0; i < 30; i++) {
            float mid = (lo + hi) / 2, best = -1e9f;
            float px = 2 + dx * mid, pz = 2 + dz * mid;
            for (size_t k = 0; k < m.vertex_count(); k++) {
                auto [vx, vy, vz] = at(m, k);
                if (std::fabs(vx - px) < 0.09f && std::fabs(vz - pz) < 0.09f) best = std::max(best, vy);
            }
            (best > 0 ? lo : hi) = mid;
        }
        return lo;
    };
    float straight = waterline(1, 0), diagonal = waterline(0.7071f, 0.7071f);
    CHECK(diagonal == doctest::Approx(straight).epsilon(0.2));
    for (float x : {1.f, 3.f})                            // the square's corners are under water
        for (float z : {1.f, 3.f})
            for (float h : heights_at(m, x, z)) CHECK(h < -0.3f);
    for (auto [x, z] : {std::pair{2.f, 1.f}, {3.f, 2.f}, {2.f, 3.f}, {1.f, 2.f}}) {   // and its sides' middles
        auto hs = heights_at(m, x, z);
        REQUIRE(!hs.empty());
        for (float h : hs) CHECK(h < -0.05f);
    }
    // the view draws water over its tiles, at the surface around it; not over the water itself
    CHECK(water_under(in, 1, 1) == doctest::Approx(0));
    CHECK(!water_under(in, 0, 0));
    auto dry = input({"....", ".oo.", ".oo.", "...."}, {"0000", "0110", "0110", "0000"});
    CHECK(!water_under(dry, 1, 1));
    // a block of rock tiles of a plain style stands as a block: its outline is at its top
    auto block = build_terrain(input({"~~~~", "~##~", "~##~", "~~~~"}, {"0000", "0110", "0110", "0000"}));
    float top = -1;
    for (float h : heights_at(block, 2, 1)) top = std::max(top, h);
    CHECK(top > 0.5f);
}

TEST_CASE("a rock of any size is one round dome: a 3x3 one peaks in its middle, a rock one tile tall is a low ridge") {
    // the highest vertex near a point (the style's relief pushes vertices on a slope aside)
    auto top = [](const TerrainMesh& m, float x, float z) {
        float best = -1e9f;
        for (size_t k = 0; k < m.vertex_count(); k++) {
            auto [vx, vy, vz] = at(m, k);
            if (std::fabs(vx - x) < 0.12f && std::fabs(vz - z) < 0.12f) best = std::max(best, vy);
        }
        REQUIRE(best > -1e8f);
        return best;
    };
    // 3x3: one dome over its middle tile, not a knob where each four tiles meet
    auto big = build_terrain(input({"~~~~~", "~ooo~", "~ooo~", "~ooo~", "~~~~~"}, {"00000", "01110", "01110", "01110", "00000"}));
    CHECK(top(big, 2.5f, 2.5f) == doctest::Approx(1).epsilon(0.2));
    for (float x : {2.f, 3.f})
        for (float z : {2.f, 3.f}) CHECK(top(big, x, z) < top(big, 2.5f, 2.5f) - 0.1f);
    for (float x : {1.f, 4.f})                                        // the square's corners and
        for (float z : {1.f, 4.f}) CHECK(top(big, x, z) < -0.3f);
    for (auto [x, z] : {std::pair{2.5f, 1.f}, {4.f, 2.5f}, {2.5f, 4.f}, {1.f, 2.5f}}) CHECK(top(big, x, z) < -0.05f);   // sides' middles: under water
    // two tiles side by side, one tall: a ridge along them, lower than a bigger rock
    auto small = build_terrain(input({"~~~~", "~oo~", "~~~~"}, {"0000", "0110", "0000"}));
    float ridge = top(small, 1.5f, 1.5f);
    CHECK(ridge > 0.2f);
    CHECK(ridge < 0.75f);
    CHECK(top(small, 2.f, 1.5f) == doctest::Approx(ridge).epsilon(0.1));    // no dip between the tiles
    CHECK(top(small, 1.f, 1.5f) < 0);                                          // its ends are under water
    CHECK(top(small, 1.5f, 1.f) < 0);                                          // and its sides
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
    for (int x = 1; x <= 4; x++) CHECK(water_under(in, x, 1) == doctest::Approx(0));
    CHECK(!water_under(in, 2, 2));                       // the top is above it
    CHECK(top(3, 2) > 1.5f);                             // and the rock rises out of it
    // rock beside ground people walk on (a cliff on a beach) and a tree by the water keep theirs
    auto shore = input({"~r.", "~r."}, {"000", "000"});
    CHECK(!rock_foot(shore, 1, 0));
    CHECK(!rock_foot(input({"#~"}, {"00"}), 0, 0));
    // and so does rock above the water
    CHECK(!rock_foot(input({"~r~"}, {"010"}), 1, 0));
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
    // a tree (free) by water: its rim rounds off toward the water, its top stays ground
    auto in = input({"#~"}, {"11"});
    split_ground(in, 4);   // all red
    auto m = build_terrain(in);
    auto [r, g, b] = colour_at(m, 0.5f, 0.5f);
    CHECK(r == doctest::Approx(1).epsilon(0.05));
    CHECK(g == doctest::Approx(0).epsilon(0.05));
}

}  // TEST_SUITE
