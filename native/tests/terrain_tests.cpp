// The terrain mesh (terrain.cpp) on hand-made tiles: no ROM needed.
#include <algorithm>
#include <cmath>
#include <iterator>
#include <map>
#include <set>
#include <string>
#include <tuple>
#include <vector>

#include "support.hpp"
#include "terrain.hpp"
#include "terrain_corner.hpp"
#include "terrain_edges.hpp"

using namespace emerald;

namespace {

using Surface = TerrainTile::Surface;
using Foot = TerrainTile::Foot;

const std::vector<TerrainStyle>& styles() {
    static const std::vector<TerrainStyle> s = [] {
        TerrainStyle rock;
        rock.name = "rock";
        rock.shape = TerrainStyle::Shape::Creased;
        rock.relief = 0.15f;
        rock.top = {0.8f, 0.7f, 0.6f}, rock.lip = {1, 1, 1}, rock.face = {0.5f, 0.4f, 0.4f},
        rock.crease = {0.2f, 0.1f, 0.1f};
        TerrainStyle strata = rock;
        strata.name = "strata";
        strata.shape = TerrainStyle::Shape::Strata;
        return std::vector{rock, strata};
    }();
    return s;
}

/// Tiles from rows: '.' floor, '#' slope (blocked: a tree), 'r' rock in a sea at height 0,
/// '~' water, '1' a slope of the second style; heights per tile in `h` (rows of digits, world units).
TerrainInput input(const std::vector<std::string>& kinds, const std::vector<std::string>& h) {
    TerrainInput in;
    in.height = static_cast<int>(kinds.size());
    in.width = static_cast<int>(kinds[0].size());
    in.styles = &styles();
    for (int y = 0; y < in.height; y++)
        for (int x = 0; x < in.width; x++) {
            TerrainTile t;
            char k = kinds[y][x];
            t.surface = k == '.'   ? Surface::Floor
                        : k == '~' ? Surface::Water
                        : k == 'r' ? Surface::Outcrop
                                   : Surface::Slope;
            t.style = k == '1' ? 1 : 0;
            t.height = static_cast<float>(h[y][x] - '0');
            t.top = {0.3f, 0.6f, 0.3f};
            in.tiles.push_back(t);
        }
    return in;
}

/// Makes a tile the bank of a coast that rises from `foot`.
void bank(TerrainTile& t, float foot, Foot meets = Foot::Ground) {
    t.surface = Surface::Bank;
    t.foot = foot;
    t.meets = meets;
}

/// Makes a tile an opening into the cliff.
void recess(TerrainTile& t) {
    t.surface = Surface::Recess;
    t.pinned = true;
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
    TEST_CASE("a step's own ground lies at its foot, and the ground behind it stays level to the edge") {
        auto in = input({"#..", "#..", "#.."}, {"110", "110", "110"});
        for (int i : {1, 4, 7}) {
            auto& t = in.tiles[i];
            t.step = t.pinned = true;
            t.foot = 0;
        }
        auto mesh = build_terrain(in);
        for (float h : heights_at(mesh, 2, 1.5f)) CHECK(h == doctest::Approx(0).epsilon(0.03));
        // the slope beside it (the ground under trees) keeps its height, as beside any level ground
        const auto edge = heights_at(mesh, 1, 1);
        CHECK(*std::max_element(edge.begin(), edge.end()) == doctest::Approx(1));
    }

    TEST_CASE("a cliff that a ledge carries on keeps its foot level up to the ledge") {
        // Lilycove (47-48, 9-12): a face a whole step tall, and a ledge half as tall beside it
        auto in = input({"..", "#.", ".."}, {"21", "01", "00"});
        in.tiles[2].role = SurfaceRole::Face;
        in.tiles[3].step = in.tiles[3].pinned = true;
        in.tiles[3].foot = 0;
        const auto mesh = build_terrain(in);
        const auto foot = heights_at(mesh, 1, 2);
        CHECK(*std::max_element(foot.begin(), foot.end()) == doctest::Approx(0));
        const auto top = heights_at(mesh, 0.5f, 1);
        CHECK(*std::max_element(top.begin(), top.end()) == doctest::Approx(2));
    }

    TEST_CASE("a cliff below the end of a ledge keeps its full height") {
        // Lilycove (46-48, 9-12): a ledge dropping east ends on a cliff, whose foot another ledge carries on
        auto in = input({"...", "#..", "..."}, {"221", "011", "000"});
        in.tiles[3].role = SurfaceRole::Face;
        auto step = [&](int i, float foot) {
            in.tiles[i].step = in.tiles[i].pinned = true;
            in.tiles[i].foot = foot;
        };
        step(0, 1);
        step(4, 0);
        in.tiles[1].height = 1;
        const auto mesh = build_terrain(in);
        const auto top = heights_at(mesh, 1, 1);
        CHECK(*std::max_element(top.begin(), top.end()) == doctest::Approx(2));
    }

    TEST_CASE("level ground beside a cliff has vertices enough for the shade at its foot") {
        auto in = input({"#....."}, {"200000"});
        const auto mesh = build_terrain(in);
        CHECK_FALSE(heights_at(mesh, 1.5f, 0.5f).empty());
        CHECK(heights_at(mesh, 4.5f, 0.5f).empty());   // one quad, away from the rock
    }

    TEST_CASE("exposed rims borrow the connected face palette and keep their floor") {
        auto in = input({"....", "#...", "...."}, {"0000", "0111", "1111"});
        auto palette = styles();
        palette.push_back(palette.front());
        auto& wall = palette.back();
        wall.face = wall.crease = wall.top = {1, 0, 0};
        in.styles = &palette;
        in.tiles[4].role = SurfaceRole::Corner;
        in.tiles[4].style = 2;
        for (int i = 5; i <= 7; ++i) in.tiles[i].role = SurfaceRole::Lip;
        auto mesh = build_terrain(in);
        bool edge = false, floor = false;
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            auto [x, h, z] = at(mesh, i);
            if (x < 3 || h != 1) continue;
            if (z == 1) {
                CHECK(mesh.colours[3 * i] == doctest::Approx(1));
                CHECK(mesh.attributes[4 * i + 2] == 1);
                edge = true;
            }
            if (z == 1.5f) {
                CHECK(mesh.colours[3 * i + 1] == doctest::Approx(in.tiles[7].top.g));
                CHECK(mesh.attributes[4 * i + 2] == 0);
                floor = true;
            }
        }
        CHECK(edge);
        CHECK(floor);
    }

    TEST_CASE("a rising flank reaches the north lip without a notch or a backward step") {
        for (bool mirror : {false, true}) {
            auto in = input({"....", mirror ? "..#." : ".#..", mirror ? "..#." : ".#.."},
                            {"0000", mirror ? "1100" : "0011", mirror ? "1100" : "0011"});
            int flank = mirror ? 2 : 1;
            in.tiles[4 + flank].role = SurfaceRole::Corner;
            in.tiles[8 + flank].role = SurfaceRole::Face;
            in.tiles[4 + (mirror ? 1 : 2)].role = SurfaceRole::Lip;
            auto mesh = build_terrain(in);
            // The crest along the low floor has a single increasing profile
            // all the way up to the level landing in either orientation.
            std::map<float, float> edge;
            for (size_t i = 0; i < mesh.vertex_count(); ++i) {
                auto [x, h, z] = at(mesh, i);
                float u = mirror ? 4 - x : x;
                if (z < .75f || z > 1.25f || u < 1 || u > 2.25f) continue;
                auto heights = heights_at(mesh, x, z);
                edge[u] = *std::max_element(heights.begin(), heights.end());
            }
            REQUIRE(edge.size() >= size_t(in.detail + 1));
            CHECK(edge.begin()->second == 0);
            CHECK(edge.rbegin()->second == 1);
            for (auto it = std::next(edge.begin()); it != edge.end(); ++it) {
                float rise = it->second - std::prev(it)->second;
                CHECK(rise >= 0);
                CHECK(rise <= 1.5f / in.detail);
            }
        }
    }

    TEST_CASE("the rim fades onto the neighbouring floor beyond a segment endpoint") {
        auto in = input({"#..", "..."}, {"000", "111"});
        in.tiles[0].role = SurfaceRole::Corner;
        in.tiles[4].role = SurfaceRole::Lip;
        auto mesh = build_terrain(in);
        bool endpoint = false, fade = false, floor = false;
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            auto [x, h, z] = at(mesh, i);
            if (h != 1 || z != 1 || x > 1 || mesh.normals[3 * i + 1] <= 0) continue;
            float cover = mesh.attributes[4 * i + 2];
            if (x == 1) {
                CHECK(cover == 1);
                endpoint = true;
            } else if (x > 0.6f) {
                CHECK(cover > 0);
                CHECK(cover < 1);
                fade = true;
            } else if (x == 0.5f) {
                CHECK(cover == 0);
                floor = true;
            }
        }
        CHECK(endpoint);
        CHECK(fade);
        CHECK(floor);
    }

    TEST_CASE("water depth does not change the exposed cliff profile") {
        auto palette = styles();
        palette[0].steepness = 1.3f;
        palette[0].relief = 0;
        for (bool north : {false, true}) {
            auto land = input({"...", "###", "..."}, north ? std::vector<std::string>{"000", "000", "111"}
                                                           : std::vector<std::string>{"111", "000", "000"});
            land.styles = &palette;
            land.detail = 12;
            for (int i = 3; i < 6; ++i) land.tiles[i].role = SurfaceRole::Face;
            auto dry = build_terrain(land);
            for (float depth : {0.4f, 2.f}) {
                auto coast = land;
                coast.water_depth = depth;
                for (int x = 0; x < 3; ++x) {
                    coast.tiles[(north ? 0 : 6) + x].surface = Surface::Water;
                    auto& face = coast.tiles[3 + x];
                    bank(face, 0, Foot::Water);
                }
                auto wet = build_terrain(coast);
                CHECK_FALSE(wet.waterlines.empty());
                int compared = 0;
                for (int k = 1; k < land.detail; ++k) {
                    float z = 1 + float(k) / land.detail;
                    auto a = heights_at(dry, 1.5f, z);
                    auto b = heights_at(wet, 1.5f, z);
                    REQUIRE(a.size() == 1);
                    REQUIRE(b.size() == 1);
                    if (a.front() < 0.05f) continue;
                    CHECK(b.front() == doctest::Approx(a.front()));
                    ++compared;
                }
                CHECK(compared >= 8);
            }
        }
    }

    TEST_CASE("enclosed coastal faces carry the crest to the tip but stop at a water gap") {
        auto in = input({"~##~", "~##~", "~##~", "~##~", "~~~~", "~##~", "~##~", "~~~~"},
                        {"0110", "0000", "0000", "0000", "0000", "0000", "0000", "0000"});
        for (auto& t : in.tiles) {
            if (!t.shaped()) continue;
            bank(t, 0, t.height == 0 ? Foot::Water : Foot::Ground);
            if (t.height == 0) t.role = SurfaceRole::Face;
        }
        auto palette = styles();
        palette[0].relief = 0;
        in.styles = &palette;
        auto mesh = build_terrain(in);
        auto top = [&](float z) {
            auto h = heights_at(mesh, 2, z);
            REQUIRE_FALSE(h.empty());
            return *std::max_element(h.begin(), h.end());
        };
        CHECK(top(3) == doctest::Approx(1));
        CHECK(top(3.5f) > 0);
        CHECK(top(4) <= 0);
        CHECK(top(6) <= 0);
    }

    TEST_CASE("a peak bounded by wet corners keeps its own waterline beside a taller sea rock") {
        auto in =
            input({"~~~~", "~rr~", "~rr~", "~##~", "~##~", "~~~~"}, {"0000", "0330", "0330", "0000", "0000", "0000"});
        for (int i : {13, 14, 17, 18}) {
            auto& t = in.tiles[i];
            bank(t, 0, Foot::Water);
            t.role = SurfaceRole::Corner;
        }
        auto mesh = build_terrain(in);
        auto join = heights_at(mesh, 2, 3);
        REQUIRE_FALSE(join.empty());
        CHECK(*std::max_element(join.begin(), join.end()) <= 0);
        auto top = heights_at(mesh, 2, 4);
        REQUIRE_FALSE(top.empty());
        CHECK(*std::max_element(top.begin(), top.end()) == doctest::Approx(1));
    }

    TEST_CASE("a submerged bank shares the full profile of its dry continuation") {
        auto in = input({".#.", "~#.", "~#."}, {"001", "001", "001"});
        for (int i : {1, 4, 7}) {
            bank(in.tiles[i], 0, i == 1 ? Foot::Ground : Foot::Water);
            in.tiles[i].role = SurfaceRole::Face;
        }
        in.tiles[0].pinned = true;  // the join stays on the tile's edge
        auto mesh = build_terrain(in);
        for (int k = 1; k < in.detail; ++k) {
            auto ys = heights_at(mesh, 1.f + float(k) / in.detail, 1.f);
            REQUIRE(ys.size() == 2);
            CHECK(ys.front() == doctest::Approx(ys.back()));
        }
    }

    TEST_CASE("a horizontal join inside a mapped wall stays rock until a real floor") {
        auto in = input({"...", "###", "###", "..."}, {"111", "111", "111", "111"});
        for (int i = 3; i < 9; ++i) in.tiles[i].role = SurfaceRole::Face;
        auto m = build_terrain(in);
        bool joined = false, transition = false, end = false;
        for (size_t i = 0; i < m.vertex_count(); ++i) {
            auto [x, y, z] = at(m, i);
            if (m.attributes[4 * i + 1] != -2 || x < 1 || x > 2) continue;
            float cover = m.attributes[4 * i + 2];
            if (z == 2) {
                CHECK(cover == 1);
                CHECK(m.normals[i * 3 + 1] == doctest::Approx(1));
                joined = true;
            }
            if (z == 1 || z == 3) {
                CHECK(cover == 0);
                end = true;
            }
            if (cover > 0 && cover < 1) transition = true;
        }
        CHECK(joined);
        CHECK(transition);
        CHECK(end);
    }

    TEST_CASE("a mapped turn bends all four patches together and respects fixed openings") {
        for (int q = 0; q < 4; ++q) {
            auto in = input({"##", "##"}, {"00", "00"});
            in.tiles[q].height = 1;
            in.tiles[q].role = SurfaceRole::Lip;
            auto m = build_terrain(in);
            CHECK(heights_at(m, 1, 1).empty());
            // The four shared tips move toward the isolated high quadrant.
            float x = 1 + (q & 1 ? 0.25f : -0.25f), z = 1 + (q & 2 ? 0.25f : -0.25f);
            CHECK(heights_at(m, x, z).size() == 4);
            in.tiles[q ^ 1].pinned = true;
            CHECK(heights_at(build_terrain(in), 1, 1).size() == 4);
        }
    }

    TEST_CASE("a face ending along a straight shelf does not introduce a contour turn") {
        auto in = input({"..", ".."}, {"00", "11"});
        in.tiles[0].surface = Surface::Slope;
        in.tiles[0].role = SurfaceRole::Corner;
        auto mesh = build_terrain(in);
        auto edge = heights_at(mesh, 1, 1);
        CHECK(std::find(edge.begin(), edge.end(), 1.f) != edge.end());
        // the slope behind the lip reaches the same point
        CHECK(std::count(edge.begin(), edge.end(), 1.f) >= 3);
    }

    TEST_CASE("a detached peak and open water give the same turn at a coastal foot") {
        for (int q = 0; q < 4; ++q) {
            auto in = input({"~~", "~~"}, {"00", "00"});
            bank(in.tiles[q], 0, Foot::Water);
            in.tiles[q].role = SurfaceRole::Corner;
            float x = 1 + (q & 1 ? 0.25f : -0.25f), z = 1 + (q & 2 ? 0.25f : -0.25f);
            auto coast = build_terrain(in);
            REQUIRE_FALSE(heights_at(coast, x, z).empty());
            auto& peak = in.tiles[q ^ 1];
            peak.surface = Surface::Outcrop;
            peak.height = 3;
            auto beside_peak = build_terrain(in);
            CHECK(heights_at(beside_peak, 1, 1).empty());
            auto join = heights_at(beside_peak, x, z);
            REQUIRE_FALSE(join.empty());
            CHECK(*std::max_element(join.begin(), join.end()) <= 0);
        }
    }

    TEST_CASE("a coastal lip bends with its submerged neighbours, over the water under it") {
        auto in = input({"~#", "#."}, {"00", "01"});
        in.tiles[3].role = SurfaceRole::Lip;
        for (int k : {1, 2}) {
            in.tiles[k].role = SurfaceRole::Face;
            bank(in.tiles[k], 0, Foot::Water);
        }
        // where no water carries on under the lip, it keeps its corner
        CHECK_FALSE(heights_at(build_terrain(in), 1, 1).empty());
        in.tiles[3].water = 0.f;
        auto mesh = build_terrain(in);
        CHECK(heights_at(mesh, 1, 1).empty());
        CHECK(heights_at(mesh, 1.25f, 1.25f).size() >= 4);
    }

    TEST_CASE("a lip that steps down along the water ends in one straight diagonal") {
        auto in = input({"..~~~~", "...~~~", "....~~", ".....~", "......"},
                        {"110000", "111000", "111100", "111110", "111111"});
        for (int y = 0; y < 4; ++y) {
            auto& t = in.tiles[6 * y + y + 1];
            t.role = SurfaceRole::Lip;
            t.water = 0.f;
        }
        auto mesh = build_terrain(in);
        // Away from the ends every point of the rim lies on the line through the middles of the steps.
        std::set<float> along;
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            auto [x, h, z] = at(mesh, i);
            if (h != 1 || x + z < 5 || x + z > 6) continue;
            CHECK(x - z < 1.5f + 1e-3f);
            if (x - z > 1.5f - 1e-3f) along.insert(std::round(100 * (x + z)));
        }
        CHECK(along.size() >= 4);
    }

    TEST_CASE("the ground on top reaches round into a corner between two lips, over land and water alike") {
        // two steps down the edge, as on Route 119 at (19, 44) and (20, 45)
        for (bool water : {false, true})
            for (bool mirrored : {false, true}) {
                CAPTURE(water);
                CAPTURE(mirrored);
                std::vector<std::string> kinds{"~~~~~", ".#~~~", "..#~~", "....."};
                std::vector<std::string> heights{"00000", "10000", "11000", "11111"};
                if (!water)
                    for (auto& row : kinds) std::replace(row.begin(), row.end(), '~', '.');
                if (mirrored)
                    for (auto* rows : {&kinds, &heights})
                        for (auto& row : *rows) std::reverse(row.begin(), row.end());
                auto in = input(kinds, heights);
                auto across = [&](float x) { return mirrored ? 5 - x : x; };
                auto tile = [&](int x, int y) -> TerrainTile& { return in.tiles[5 * y + (mirrored ? 4 - x : x)]; };
                for (auto [x, y] : {std::pair{0, 1}, {1, 2}, {2, 3}, {3, 3}, {4, 3}})
                    tile(x, y).role = SurfaceRole::Lip;
                for (int k : {1, 2}) {
                    tile(k, k).role = SurfaceRole::Corner;
                    bank(tile(k, k), 0, water ? Foot::Water : Foot::Ground);
                }
                auto mesh = build_terrain(in);
                const float d = 1.f / in.detail;
                auto top = [&](float x, float z) {
                    auto h = heights_at(mesh, across(x), z);
                    return h.empty() ? -9.f : *std::max_element(h.begin(), h.end());
                };
                for (int k : {1, 2}) {
                    const float x = static_cast<float>(k), z = static_cast<float>(k);
                    for (int j = 0; j <= in.detail; ++j)
                        for (int i = 0; i <= in.detail; ++i) {
                            const float r = std::hypot(i * d, 1 - j * d);
                            if (r <= 1) CHECK(top(x + i * d, z + j * d) == doctest::Approx(1));
                        }
                    CHECK(top(x + 1, z) < 0.1f);      // the far end has come down
                    CHECK(top(x + 1, z + 1) == 1.f);  // and the notch is where the tiles meet
                }
            }
    }

    TEST_CASE("a wall that ends at a lip runs straight on down to it, with the lip's rock under it") {
        // as on Route 119 at (14, 43): the bank of the river, and the lip along the lawn south of it
        auto in = input({".##~~", ".##~~", ".##~~", ".....", "....."}, {"31000", "31000", "31000", "33333", "33333"});
        auto smooth = styles();
        for (auto& style : smooth) style.relief = 0;
        in.styles = &smooth;
        for (int y : {0, 1, 2})
            for (int x : {1, 2}) in.tiles[5 * y + x].role = SurfaceRole::Face;
        for (int y : {0, 1, 2}) bank(in.tiles[5 * y + 2], 0, Foot::Water);
        for (int x : {1, 2, 3, 4}) in.tiles[15 + x].role = SurfaceRole::Lip;
        auto mesh = build_terrain(in);
        const float d = 1.f / in.detail;
        auto top = [&](float x, float z) {
            auto h = heights_at(mesh, x, z);
            return h.empty() ? -9.f : *std::max_element(h.begin(), h.end());
        };
        for (int j = 0; j < in.detail; ++j)
            for (int i = 0; i <= 2 * in.detail; ++i) {
                CAPTURE(i);
                CAPTURE(j);
                CHECK(top(1 + i * d, 2 + j * d) == doctest::Approx(top(1 + i * d, 1 + j * d)));
            }
        // The lawn's edge is square, and its rock starts where the wall does.
        auto rock = [&](float x) {
            bool found = false, any = false;
            for (size_t i = 0; i < mesh.vertex_count(); ++i)
                if (at(mesh, i) == P{x, 3.f, 3.f}) found = true, any |= mesh.attributes[4 * i + 2] == 1;
            CHECK(found);
            return any;
        };
        CHECK(!rock(0.5f));
        for (float x : {1.5f, 2.f, 2.5f, 3.f, 4.f}) CHECK(rock(x));
    }

    TEST_CASE("the lip under a wall carries its rock on to a corner between two lips") {
        // as on Mt. Chimney, with the corner right beside the wall
        auto in = input({".##~~", ".##~~", "...#~", "....."}, {"31000", "31000", "33300", "33333"});
        for (int k : {1, 2, 6, 7}) in.tiles[k].role = SurfaceRole::Face;
        for (int k : {11, 12, 18, 19}) in.tiles[k].role = SurfaceRole::Lip;
        in.tiles[13].role = SurfaceRole::Corner;
        for (int k : {2, 7, 13}) bank(in.tiles[k], 0, Foot::Water);
        auto mesh = build_terrain(in);
        for (int i = 3; i <= 2 * in.detail; ++i) {
            const float x = 1 + i / static_cast<float>(in.detail);
            bool found = false, rock = false;
            for (size_t k = 0; k < mesh.vertex_count(); ++k) {
                auto [px, py, pz] = at(mesh, k);
                if (std::fabs(px - x) > 1e-4f || py != 3 || pz != 2) continue;
                found = true;
                rock |= mesh.attributes[4 * k + 2] == 1;
            }
            CAPTURE(x);
            CHECK(found);
            CHECK(rock);
        }
    }

    TEST_CASE("a lip that ends at a wall runs straight up to it") {
        auto in = input({"#~~", "#..", "#.."}, {"100", "111", "111"});
        for (int k : {0, 3, 6}) in.tiles[k].role = SurfaceRole::Face;
        bank(in.tiles[0], 0, Foot::Water);
        for (int k : {4, 5}) in.tiles[k].role = SurfaceRole::Lip;
        // the corner moves along the lip's own line only
        auto mesh = build_terrain(in);
        CHECK(heights_at(mesh, 1, 1).empty());
        CHECK_FALSE(heights_at(mesh, 1.25f, 1).empty());
        CHECK(heights_at(mesh, 1.25f, 0.75f).empty());
    }

    TEST_CASE("a wall's crest meets a floor of its height without a notch") {
        // floor, wall and lower ground from west to east, open water behind
        auto in = input({"~~~", ".#.", ".#."}, {"000", "110", "110"});
        in.tiles[3].role = SurfaceRole::Lip;
        for (int k : {4, 7}) in.tiles[k].role = SurfaceRole::Face;
        auto crest = heights_at(build_terrain(in), 1, 1);
        REQUIRE_FALSE(crest.empty());
        CHECK(*std::min_element(crest.begin(), crest.end()) > 0.95f);
    }

    TEST_CASE("the rock beside a waterfall keeps its edge, where a drop to other water bevels it") {
        // the second row's water stands two steps lower, or comes down from the first row's
        auto edge = [](const std::vector<std::string>& heights) {
            auto h = heights_at(build_terrain(input({"##~", "##~", "##~"}, heights)), 2, 1);
            return h.empty() ? -1.f : *std::max_element(h.begin(), h.end());
        };
        CHECK(edge({"220", "220", "000"}) < 1.9f);
        CHECK(edge({"222", "220", "000"}) == doctest::Approx(2));
    }

    TEST_CASE("collision does not change level stone coverage or colour") {
        auto in = input({".#"}, {"00"});
        for (auto& t : in.tiles) t.stone_ground = true;
        in.ground.assign(8, Colour{0.6f, 0.5f, 0.4f});
        auto m = build_terrain(in);
        for (size_t i = 0; i < m.vertex_count(); ++i) {
            CHECK(m.attributes[4 * i + 2] == 1);
            CHECK(m.colours[3 * i] == doctest::Approx(0.6f));
            CHECK(m.colours[3 * i + 1] == doctest::Approx(0.5f));
            CHECK(m.colours[3 * i + 2] == doctest::Approx(0.4f));
        }
    }

    TEST_CASE("a south wall slopes through intermediate rows above a passage") {
        auto in = input({"...", "###", "###", "###", "..."}, {"333", "222", "111", "000", "000"});
        auto plain = styles();
        plain[0].relief = 0;
        in.styles = &plain;
        recess(in.tiles[10]);
        auto mesh = build_terrain(in);
        float step = 1.f / in.detail;
        for (float z : {2.f, 3.f}) {
            float h = 4 - z;
            auto edge = heights_at(mesh, 1.5f, z);
            REQUIRE(edge.size() == 2);
            for (float y : edge) CHECK(y == h);
            // The very next sample uphill must already be on the face.
            CHECK(heights_at(mesh, 1.5f, z - step).at(0) > h + 0.8f * step);
            CHECK(heights_at(mesh, 0.5f, z + step).at(0) < h - 0.8f * step);
        }
        CHECK(heights_at(mesh, 1.5f, 4.f).at(0) == 0);
    }

    TEST_CASE("east and west faces retain a shelf between consecutive drops") {
        auto plain = styles();
        plain[0].relief = 0;
        for (auto heights : {"32100", "00123"}) {
            auto in = input({".###."}, {heights});
            in.styles = &plain;
            auto mesh = build_terrain(in);
            for (float x : {2.f, 3.f}) {
                float h = heights_at(mesh, x, 0.5f).at(0);
                for (float offset : {-1.f / in.detail, 1.f / in.detail})
                    CHECK(heights_at(mesh, x + offset, 0.5f).at(0) == doctest::Approx(h));
            }
        }
    }

    TEST_CASE("a recess opens into adjoining wall tiles and leaves the upper cliff intact") {
        auto in = input({"###", "###", "..."}, {"333", "222", "222"});
        auto plain = styles();
        plain[0].relief = 0;   // sample the shared edges without lateral displacement
        in.styles = &plain;
        bank(in.tiles[3], 2);  // dry island wall on the left, ordinary cliff on the right
        auto wall = build_terrain(in);
        recess(in.tiles[4]);
        auto cut = build_terrain(in);
        for (auto [x, z] : {std::pair{0.5f, 1.5f}, {2.5f, 1.5f}, {1.5f, 1.f}}) {
            auto edge = heights_at(wall, x, z);
            REQUIRE_FALSE(edge.empty());
            CHECK(heights_at(cut, x, z) == edge);
        }
        // Both copies of each displaced midpoint share a normal.
        for (float x : {0.74f, 2.26f}) {
            std::vector<P> normals;
            for (size_t i = 0; i < cut.vertex_count(); ++i) {
                auto [px, h, z] = at(cut, i);
                if (std::fabs(px - x) < 1e-4f && z == 1.5f)
                    normals.emplace_back(cut.normals[3 * i], cut.normals[3 * i + 1], cut.normals[3 * i + 2]);
            }
            REQUIRE(normals.size() == 2);
            CHECK(normals.front() == normals.back());
        }

        // A level path under a roof, with stone extending into both flanks.
        bool floor = false, roof = false, west = false, east = false;
        for (auto [i, depth] : cut.shadows) {
            auto [x, h, z] = at(cut, i);
            CHECK(h >= 2.f);
            floor |= h == 2.f && z < 1.5f && depth == 1;
            roof |= h > 3.3f && z > 1.f && z < 1.5f;
            west |= x < 1.f;
            east |= x > 2.f;
        }
        CHECK(floor);
        CHECK(roof);
        CHECK(west);
        CHECK(east);

        // Every edge inside the passage and along the three adjoining cliff
        // edges has one oppositely wound partner, even across tile grids.
        std::map<std::pair<P, P>, int> edges;
        for (size_t i = 0; i < cut.indices.size(); i += 3)
            for (size_t j = 0; j < 3; ++j) {
                auto a = at(cut, cut.indices[i + j]);
                auto b = at(cut, cut.indices[i + (j + 1) % 3]);
                ++edges[{a, b}];
            }
        auto inside = [](P p) {
            auto [x, h, z] = p;
            return x > 0.7f && x < 2.3f && z >= 1 && z <= 2;
        };
        for (const auto& [edge, count] : edges) {
            auto [a, b] = edge;
            if (!inside(a) || !inside(b) || (std::get<2>(a) == 2 && std::get<2>(b) == 2)) continue;
            CHECK(a != b);
            CHECK(count == 1);
            CHECK(edges.contains(std::make_pair(b, a)));
        }
    }

    TEST_CASE("a recess leaves a higher neighbouring wall alone") {
        auto in = input({"###", "###", "..."}, {"444", "323", "222"});
        auto plain = styles();
        plain[0].relief = 0;
        in.styles = &plain;
        auto wall = build_terrain(in);
        recess(in.tiles[4]);
        auto cut = build_terrain(in);
        for (float x : {1.f - 1.f / in.detail, 2.f + 1.f / in.detail}) {
            auto side = heights_at(wall, x, 1.5f);
            REQUIRE_FALSE(side.empty());
            CHECK(heights_at(cut, x, 1.5f) == side);
        }
    }

    TEST_CASE("a coastal cliff rises out of water and exposes stone above the beach") {
        auto in = input({"~###."}, {"22322"});
        in.ground.assign(20, Colour{1, 1, 0});
        for (int x = 1; x <= 3; ++x) bank(in.tiles[x], 2, x == 1 ? Foot::Water : Foot::Ground);
        auto mesh = build_terrain(in);
        CHECK_FALSE(mesh.waterlines.empty());
        bool crown = false, beach = false;
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            auto [x, y, z] = at(mesh, i);
            if (x > 2 && x < 3 && y > 2.9f) {
                CHECK(mesh.colours[3 * i + 2] > 0.3f);
                crown = true;
            }
            if (x >= 4 && y == 2) {
                CHECK(mesh.colours[3 * i + 2] == 0);
                beach = true;
            }
        }
        CHECK(crown);
        CHECK(beach);
    }

    TEST_CASE("submerged rock corners meet both dry beach edges at the water plane") {
        auto in = input({"~~~~~", "~###~", "~###~", "~###~", "....."}, {"22222", "22422", "22422", "22222", "22222"});
        for (int y = 1; y <= 3; ++y)
            for (int x = 1; x <= 3; ++x) {
                auto& tile = in.tiles[static_cast<size_t>(y) * in.width + x];
                bank(tile, 2, y == 1 && x != 2 ? Foot::Water : Foot::Ground);
            }
        auto mesh = build_terrain(in);
        for (float x : {1.f, 4.f}) {
            // The highest vertex at the edge is the terrain surface above the skirt and seabed.
            for (float z : {1.5f, 2.f, 2.5f, 3.f}) {
                auto edge = heights_at(mesh, x, z);
                REQUIRE_FALSE(edge.empty());
                auto top = *std::max_element(edge.begin(), edge.end());
                if (z < 2) CHECK(top < 2);
                else CHECK(top == doctest::Approx(2));
            }
        }
        CHECK_FALSE(mesh.waterlines.empty());
    }

    TEST_CASE("a wall's foot runs from the water to the beach without a step") {
        // a wall facing west, the sea at its foot in the first two rows and sand in the others
        auto in = input({"~#.", "~#.", "~#.", "~#."}, {"001", "001", "001", "001"});
        for (int y = 0; y < 4; ++y) {
            auto& t = in.tiles[static_cast<size_t>(y) * in.width + 1];
            bank(t, 0, y < 2 ? Foot::WetStone : Foot::Ground);
            t.role = SurfaceRole::Face;
        }
        auto palette = styles();
        palette[0].relief = 0;
        in.styles = &palette;
        auto mesh = build_terrain(in);
        // how far behind the tile's edge the water reaches at each row of the mesh
        auto inset = [&](float z) {
            float x = 0;
            for (const auto& l : mesh.waterlines)
                for (auto [px, pz] : {std::pair{l.x0, l.z0}, {l.x1, l.z1}})
                    if (std::abs(pz - z) < 1e-3f) x = std::max(x, px - 1);
            return x;
        };
        const float open = inset(1);
        REQUIRE(open > 0.1f);
        float previous = open;
        for (int k = 1; k < in.detail; ++k) {
            float x = inset(1 + float(k) / in.detail);
            CHECK(x <= previous + 1e-4f);
            CHECK(previous - x < 0.4f * open);  // spread over the tile, not all in the last row
            previous = x;
        }
        CHECK(previous < 0.4f * open);
    }

    TEST_CASE("sandy banks and exposed lips reach sea level only on their outer edge") {
        auto in = input({"~~~", "###", "..."}, {"000", "111", "111"});
        for (int i = 3; i < 6; ++i) {
            bank(in.tiles[i], 0);
            if (i == 3) in.tiles[i].role = SurfaceRole::Lip;
            else in.tiles[i].sand = 3;
        }
        auto mesh = build_terrain(in);
        for (float x : {1.f, 1.5f, 2.f}) {
            auto edge = heights_at(mesh, x, 1);
            REQUIRE_FALSE(edge.empty());
            CHECK(*std::max_element(edge.begin(), edge.end()) == doctest::Approx(0));
            auto crest = heights_at(mesh, x, 2);
            REQUIRE_FALSE(crest.empty());
            CHECK(*std::min_element(crest.begin(), crest.end()) == doctest::Approx(1));
        }
    }

    TEST_CASE("receding rock lips spread their rise across the tile and share their crest") {
        auto in = input({"...", "###", "###", "..."}, {"000", "111", "111", "111"});
        for (int i = 3; i < 6; ++i) in.tiles[i].role = SurfaceRole::Lip;
        auto mesh = build_terrain(in);
        float previous = 0;
        // Start inside the face, beyond the skirt at the lower floor.
        for (int k = 1; k <= in.detail; ++k) {
            auto edge = heights_at(mesh, 1, 1 + float(k) / in.detail);
            REQUIRE(edge.size() >= 2);
            for (float h : edge) CHECK(h == doctest::Approx(edge.front()));
            CHECK(edge.front() >= previous);
            CHECK(edge.front() - previous < 1.2f / in.detail);
            previous = edge.front();
        }
        CHECK(previous == doctest::Approx(1));
    }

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
        for (size_t i = 0; i < m.vertex_count(); i++)
            lo = std::min(lo, m.positions[i * 3 + 1]), hi = std::max(hi, m.positions[i * 3 + 1]);
        CHECK(lo >= -0.25f);
        CHECK(hi <= 1.25f);
    }

    TEST_CASE("sea and land cliffs share the same faceted rock material") {
        auto mesh = build_terrain(input({"r~#"}, {"101"}));
        bool sea = false, land = false;
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            auto [x, y, z] = at(mesh, i);
            if (x < 1 && y > 0) {
                CHECK(mesh.attributes[4 * i] == 0);
                CHECK(mesh.colours[3 * i] > styles()[0].face.r);
                sea = true;
            }
            if (x > 2 && mesh.attributes[4 * i] == 0) land = true;
        }
        CHECK(sea);
        CHECK(land);
    }

    TEST_CASE("layered, ash and volcanic cliffs keep distinct relief with a shared light stone palette") {
        auto in = input({"...", "###", "..."}, {"111", "000", "000"});
        auto palette = styles();
        in.styles = &palette;
        std::set<std::vector<float>> profiles;
        for (auto shape : {TerrainStyle::Shape::Strata, TerrainStyle::Shape::Rounded, TerrainStyle::Shape::Jagged}) {
            palette[0].shape = shape;
            auto mesh = build_terrain(in);
            profiles.insert(mesh.positions);
            bool has_face = false;
            for (size_t i = 0; i < mesh.vertex_count(); ++i) {
                if (mesh.attributes[4 * i] < 0 || mesh.normals[3 * i + 1] > 0.8f) continue;
                // A steep triangle can include the adjoining floor. Check
                // the rock palette on the wall and the floor at the foot.
                if (shape != TerrainStyle::Shape::Strata) CHECK(mesh.attributes[4 * i + 1] == -2);
                float cover = mesh.attributes[4 * i + 2];
                if (cover == 0) CHECK(mesh.colours[3 * i] == doctest::Approx(in.tiles.front().top.r));
                if (cover < 1) continue;
                CHECK(mesh.colours[3 * i] >= palette[0].crease.r);
                CHECK(mesh.colours[3 * i] > in.tiles.front().top.r);
                has_face = true;
            }
            CHECK(has_face);
            CHECK(mesh.positions == build_terrain(in).positions);
            for (float h : heights_at(mesh, 1, 1)) CHECK(h == doctest::Approx(1));
            for (float h : heights_at(mesh, 1, 2)) CHECK(h == doctest::Approx(0));
        }
        CHECK(profiles.size() == 3);
    }

    TEST_CASE("layered cliff ribs and bands match across tiles and map origins") {
        auto in = input({"...", "111", "..."}, {"111", "000", "000"});
        auto palette = styles();
        auto& strata = palette[1];
        strata.steepness = 1.05f;
        strata.bands = 3;
        in.styles = &palette;
        auto mesh = build_terrain(in);
    // Shared vertices must agree in position and in the height used for banding.
        std::map<P, float> levels;
        int pairs = 0;
        float low = 1, high = -1;
        in.x0 = -8;
        in.origin[0] = 8;
        auto shifted = build_terrain(in);
        REQUIRE(mesh.vertex_count() == shifted.vertex_count());
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            if (mesh.attributes[4 * i] != static_cast<float>(TerrainStyle::Shape::Strata)) continue;
            auto [x, h, z] = at(mesh, i);
            float level = mesh.attributes[4 * i + 3];
            CHECK(level == doctest::Approx(h));
            CHECK(shifted.attributes[4 * i + 3] == doctest::Approx(level).scale(1));
            CHECK(std::get<2>(at(shifted, i)) == doctest::Approx(z));
            if (h > 0 && h < 1 && (x == 1 || x == 2)) {
                auto [entry, added] = levels.emplace(at(mesh, i), level);
                if (!added) {
                    CHECK(entry->second == level);
                    ++pairs;
                }
            }
            if (std::abs(h - 0.5f) < 0.001f) {
                low = std::min(low, z);
                high = std::max(high, z);
            }
        }
        CHECK(pairs == static_cast<int>(levels.size()));
        CHECK(pairs >= 2 * strata.bands);
        CHECK(high - low > 0.1f);
    }

    TEST_CASE("layered cliff cross-sections have flat recesses and fronts with hard angled sides") {
        for (bool along_x : {true, false}) {
            CAPTURE(along_x);
            auto in = along_x ? input({"...", "111", "..."}, {"111", "000", "000"})
                              : input({".1.", ".1.", ".1."}, {"100", "100", "100"});
            auto mesh = build_terrain(in);
        // Trace the middle tile halfway up the wall, keeping both normals at each break.
            std::map<float, float> depth;
            std::map<float, std::set<float>> normals;
            for (size_t i = 0; i < mesh.vertex_count(); ++i) {
                auto [x, h, z] = at(mesh, i);
                float along = along_x ? x : z;
                if (along < 1 || along > 2 || std::abs(h - 0.5f) > 1e-4f) continue;
                depth[along] = along_x ? z : x;
                normals[along].insert(mesh.normals[3 * i + (along_x ? 0 : 2)]);
            }
            REQUIRE(depth.size() > 1);
            std::vector<int> runs;
            float last_slope = 0;
            auto prev = depth.begin();
            for (auto it = std::next(prev); it != depth.end(); ++it) {
                float delta = it->second - prev->second;
                int direction = std::abs(delta) < 1e-4f ? 0 : (delta > 0 ? 1 : -1);
                float slope = delta / (it->first - prev->first);
                if (runs.empty()) {
                    runs.push_back(direction);
                } else if (direction != runs.back()) {
                    const auto& ns = normals.at(prev->first);
                    CHECK(*ns.rbegin() - *ns.begin() > 0.1f);
                    runs.push_back(direction);
                } else {
                    CHECK(std::abs(slope - last_slope) < 1e-4f);
                }
                last_slope = slope;
                prev = it;
            }
            CHECK(runs == std::vector<int>{0, 1, 0, -1, 0});
        }
    }

    TEST_CASE("layered walls have short ribs and wider ribs that narrow on just one side") {
        constexpr int width = 32;
        std::string flat(width, '.'), ribs(width, '1'), low(width, '0');
        auto in = input({flat, ribs, flat}, {ribs, low, low});
        auto mesh = build_terrain(in);

    // Trace horizontal cuts near the foot, middle and rim of each ridge.
    // Skip the ends of the wall where the whole profile fades into the border.
        using Cut = std::map<float, float>;
        Cut foot[width], middle[width], rim[width];
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            auto [x, h, z] = at(mesh, i);
            if (x < 1 || x >= width - 1) continue;
            if (h > 0.1f && h < 0.2f) foot[static_cast<int>(x)][x] = z;
            if (std::abs(h - 0.5f) < 1e-4f) middle[static_cast<int>(x)][x] = z;
            if (h > 0.8f && h < 0.9f) rim[static_cast<int>(x)][x] = z;
        }
    // A side extension must share the flat front all the way to its outer edge.
        auto front = [](const Cut& cut) {
            float back = cut.begin()->second;
            std::set<float> face;
            for (auto [x, z] : cut)
                if (z > back + 0.01f) face.insert(x);
            if (!face.empty()) {
                float depth = cut.at(*face.begin());
                for (auto [x, z] : cut)
                    if (x >= *face.begin() && x <= *face.rbegin()) CHECK(z == doctest::Approx(depth));
            }
            return face;
        };
        int full = 0, starts = 0, ends = 0, wider_top = 0, wider_bottom = 0;
        int diagonal_left = 0, diagonal_right = 0;
        float previous_right = 0, closest = 2, widest = 0;
        for (int x = 1; x < width - 1; ++x) {
            REQUIRE_FALSE(foot[x].empty());
            REQUIRE_FALSE(rim[x].empty());
            auto bottom = front(foot[x]), top = front(rim[x]);
        // Combine both cuts so an early ending cannot masquerade as a wide gap.
            auto footprint = bottom;
            footprint.insert(top.begin(), top.end());
            REQUIRE_FALSE(footprint.empty());
            if (x > 1) {
                float gap = *footprint.begin() - previous_right;
                closest = std::min(closest, gap);
                widest = std::max(widest, gap);
            }
            previous_right = *footprint.rbegin();
            if (bottom.empty()) ++starts;
            else if (top.empty()) ++ends;
            else {
                ++full;
                if (bottom == top) continue;
                bool left_moves = *bottom.begin() != *top.begin();
                bool right_moves = *bottom.rbegin() != *top.rbegin();
                CHECK(left_moves != right_moves);
                if (bottom.size() > top.size()) ++wider_bottom;
                else if (bottom.size() < top.size()) ++wider_top;
                else {
                // A diagonal moves the same columns continuously. Both edges
                // should pass through their midpoints halfway up the wall.
                    REQUIRE_FALSE(middle[x].empty());
                    auto mid = front(middle[x]);
                    REQUIRE(mid.size() == bottom.size());
                    CHECK(*mid.begin() == doctest::Approx((*bottom.begin() + *top.begin()) / 2));
                    CHECK(*mid.rbegin() == doctest::Approx((*bottom.rbegin() + *top.rbegin()) / 2));
                    if (left_moves) ++diagonal_left;
                    else ++diagonal_right;
                }
            }
        }
        CHECK(closest > 0);
        CHECK(closest < 0.4f);
        CHECK(widest > 0.9f);
        CHECK(full > starts + ends);
        CHECK(starts > 0);
        CHECK(ends > 0);
        CHECK(wider_bottom > 0);
        CHECK(wider_top > 0);
        CHECK(diagonal_left > 0);
        CHECK(diagonal_right > 0);

        in.x0 = -8;
        in.y0 = 5;
        in.origin[0] = 8;
        in.origin[2] = -5;
        CHECK(build_terrain(in).attributes == mesh.attributes);
    }

    TEST_CASE("each layered face spans the same band pattern regardless of its solved drop") {
        auto in = input({"...", "111", "..."}, {"111", "000", "000"});
        for (float drop : {0.5f, 1.f, 2.f}) {
            for (int i = 0; i < 3; ++i) in.tiles[i].height = drop;
            auto mesh = build_terrain(in);
            std::set<float> levels;
            for (size_t i = 0; i < mesh.vertex_count(); ++i) {
                if (mesh.attributes[4 * i] != static_cast<float>(TerrainStyle::Shape::Strata)) continue;
                auto [x, h, z] = at(mesh, i);
                CHECK(mesh.attributes[4 * i + 1] == 3);
                float level = mesh.attributes[4 * i + 3];
                CHECK(level == doctest::Approx(h / drop));
                levels.insert(level);
            }
            REQUIRE(!levels.empty());
            CHECK(*levels.begin() == 0);
            CHECK(*levels.rbegin() == 1);
        }
    }

    TEST_CASE("stacked layered cliffs keep stone across the light join") {
        auto in = input({"...", "111", "111", "..."}, {"222", "111", "000", "000"});
        in.ground.assign(4 * in.tiles.size(), Colour{0, 0, 0});
        auto mesh = build_terrain(in);
        std::set<float> ends;
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            auto [x, h, z] = at(mesh, i);
            if (z != 2 || h != 1 || x < 1 || x > 2) continue;
            ends.insert(mesh.attributes[4 * i + 3]);
            CHECK(mesh.colours[3 * i] >= styles()[1].face.r);
        }
        CHECK(ends == std::set<float>{0, 1});
    }

    TEST_CASE("a layered cliff meets the floor like any other rock") {
        const std::vector<std::string> heights{"1111", "0000", "0000"};
        // Rock coverage at the ends and middle of the wall's foot and rim.
        auto coverage = [&](char kind) {
            auto mesh = build_terrain(input({"....", std::string(4, kind), "...."}, heights));
            std::map<P, float> out;
            for (size_t i = 0; i < mesh.vertex_count(); ++i) {
                auto [x, h, z] = at(mesh, i);
                if ((z == 1 || z == 2) && x == std::floor(x) && mesh.attributes[4 * i] >= 0)
                    out[{x, h, z}] = mesh.attributes[4 * i + 2];
            }
            return out;
        };
        auto layered = coverage('1');
        REQUIRE(!layered.empty());
        CHECK(layered == coverage('#'));
        for (const auto& [where, rock] : layered) CHECK(rock == 0);
    }

    TEST_CASE("a layered cliff keeps its layers down to the water") {
        auto in = input({"...", "111", "~~~"}, {"111", "000", "000"});
        for (int x = 0; x < 3; ++x) bank(in.tiles[3 + x], 0, Foot::Water);
        auto mesh = build_terrain(in);
        int wall = 0;
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            auto [x, h, z] = at(mesh, i);
            if (z <= 1 || z >= 2) continue;
            ++wall;
            CHECK(mesh.attributes[4 * i] == static_cast<float>(TerrainStyle::Shape::Strata));
            CHECK(mesh.attributes[4 * i + 1] == 3);
        }
        CHECK(wall > 0);
    }

    TEST_CASE("sea rock tapers from a summit to a submerged rounded footprint") {
        auto in = input({"~~~~", "~rr~", "~rr~", "~~~~"}, {"0000", "0110", "0110", "0000"});
        auto m = build_terrain(in);
        auto top = [&](float x, float z) {
            auto hs = heights_at(m, x, z);
            REQUIRE(!hs.empty());
            return *std::max_element(hs.begin(), hs.end());
        };
        CHECK(top(2, 2) > 0.7f);
        CHECK(top(2, 1.5f) < top(2, 2));
        CHECK(top(1.5f, 1.5f) < top(2, 1.5f));
        CHECK(top(1, 1) < 0);
        CHECK(top(1, 2) < 0);
    }

    TEST_CASE("a land boulder uses the sea rock profile above dry ground") {
        auto sea = input({"~~~~", "~rr~", "~rr~", "~~~~"}, {"0000", "0110", "0110", "0000"});
        auto land = input({"....", ".##.", ".##.", "...."}, {"1111", "1111", "1111", "1111"});
        for (int z : {1, 2})
            for (int x : {1, 2}) {
                auto& tile = land.tiles[z * land.width + x];
                tile.surface = Surface::Boulder;
                tile.rock_edges = (x == 1 ? RockEdgeW : RockEdgeE) | (z == 1 ? RockEdgeN : RockEdgeS);
            }
        sea.water_depth = 1.5f;
        auto wet = build_terrain(sea);
        auto dry = build_terrain(land);
        CHECK(dry.waterlines.empty());
        // Above the contact zone, moving the same peak between land and
        // sea changes neither its palette nor any shader input.
        auto summit = [](const TerrainMesh& mesh) {
            size_t top = 0;
            for (size_t i = 1; i < mesh.vertex_count(); ++i)
                if (mesh.positions[3 * i + 1] > mesh.positions[3 * top + 1]) top = i;
            CHECK(mesh.attributes[4 * top + 1] == -2);
            CHECK(mesh.attributes[4 * top + 2] == 1);
            return top;
        };
        auto a = summit(wet), b = summit(dry);
        for (int k = 0; k < 3; ++k) CHECK(wet.colours[3 * a + k] == doctest::Approx(dry.colours[3 * b + k]));
        for (int k = 0; k < 4; ++k) CHECK(wet.attributes[4 * a + k] == doctest::Approx(dry.attributes[4 * b + k]));
        auto highest = [](const TerrainMesh& mesh, float x, float z) {
            auto heights = heights_at(mesh, x, z);
            REQUIRE_FALSE(heights.empty());
            return *std::max_element(heights.begin(), heights.end());
        };
        CHECK(highest(dry, 2, 2) > 1.7f);
        for (auto [x, z] : {std::pair{2.f, 2.f}, {2.f, 1.5f}, {1.5f, 1.5f}})
            CHECK(highest(dry, x, z) == doctest::Approx(1 + highest(wet, x, z)));
        CHECK(highest(dry, 1, 1) == 1);
        CHECK(highest(dry, 1, 2) == 1);

        // A stone shelf should carry the grain right through the boulder's
        // footprint, including the flat triangles outside the peak.
        for (auto& tile : land.tiles) tile.stone_ground = true;
        auto shelf = build_terrain(land);
        for (auto i : shelf.indices) CHECK(shelf.attributes[4 * i + 2] == 1);
        CHECK(highest(shelf, 2, 2) == doctest::Approx(highest(dry, 2, 2)));
    }

    TEST_CASE("a cliff beside a boulder blends into the ground they both stand on") {
        auto in = input({"....", "####", "....", "...."}, {"3333", "1111", "1111", "1111"});
        for (int x = 0; x < 4; ++x) in.tiles[4 + x].role = SurfaceRole::Face;
        auto coverage = [](const TerrainMesh& mesh, float x, float z) {
            std::vector<float> rock;
            for (size_t i = 0; i < mesh.vertex_count(); ++i) {
                auto [px, py, pz] = at(mesh, i);
                if (std::fabs(px - x) < 1e-4f && std::fabs(pz - z) < 1e-4f) rock.push_back(mesh.attributes[4 * i + 2]);
            }
            REQUIRE_FALSE(rock.empty());
            return *std::min_element(rock.begin(), rock.end());
        };
        const auto open = build_terrain(in);
        auto& boulder = in.tiles[2 * 4 + 1];
        boulder.surface = Surface::Boulder;
        boulder.rock_edges = RockEdgeN | RockEdgeE | RockEdgeS | RockEdgeW;
        const auto beside = build_terrain(in);
        CHECK(coverage(open, 1.5f, 2) == 0);
        CHECK(coverage(beside, 1.5f, 2) == 0);
    }

    TEST_CASE("an opening is cut into a cliff's face, with nothing standing out of it") {
        auto in = input({".....", "#####", "....."}, {"22222", "11111", "11111"});
        for (int x = 0; x < 5; ++x) in.tiles[5 + x].role = SurfaceRole::Face;
        auto plain = styles();
        for (auto& style : plain) style.relief = 0;
        for (auto kind : {Opening::Niche, Opening::Burrow}) {
            CAPTURE(static_cast<int>(kind));
            // The face it is cut into, as it lies without relief: the rock is 1 high at the back and 0 in front.
            in.styles = &plain;
            in.tiles[7].opening = Opening::None;
            const auto face = build_terrain(in);
            auto surface = [&](float z) { // the height of the face in the middle of the tile
                const float at = (z - 1) * in.detail, row = std::clamp(std::floor(at), 0.f, in.detail - 1.f);
                auto height = [&](float r) { return heights_at(face, 2.5f, 1 + r / in.detail).at(0); };
                return std::lerp(height(row), height(row + 1), at - row);
            };
            in.tiles[7].opening = kind;
            const auto cut = build_terrain(in);
            // the tiles beside it share its edges
            for (float x : {2.f, 3.f})
                for (int k = 0; k <= in.detail; ++k) {
                    const auto h = heights_at(cut, x, 1 + static_cast<float>(k) / in.detail);
                    REQUIRE(h.size() >= 2);
                    for (float y : h) CHECK(y == doctest::Approx(h[0]));
                }
            float west = 9, east = 0, low = 9, high = 0, darkest = 0;
            for (auto [i, dark] : cut.shadows) {
                const auto [x, y, z] = at(cut, i);
                CHECK(y <= surface(z) + 0.12f); // the grid of the face is that coarse
                west = std::min(west, x), east = std::max(east, x);
                low = std::min(low, y), high = std::max(high, y), darkest = std::max(darkest, dark);
            }
            CHECK(darkest == 1);
            // As the game draws them, of 16 pixels: a square of 8 in the middle of the face, and a hole
            // 14 wide whose top is 13 up (General 0x1b0 and 0x1b1), open here down to the ground.
            const bool niche = kind == Opening::Niche;
            CHECK(east - west == doctest::Approx(niche ? 8 / 16.f : 14 / 16.f).epsilon(0.1));
            CHECK(high == doctest::Approx(1 + (niche ? 12 / 16.f : 13 / 16.f)).epsilon(0.04));
            CHECK(low == doctest::Approx(niche ? 1 + 4 / 16.f : 1.f).epsilon(0.04));
        }
    }

    TEST_CASE("a lip shows its rock over trees on the ground below as over the open ground") {
        auto in = input({"....", "....", "...."}, {"1111", "2222", "2222"});
        for (int x = 0; x < 4; ++x) in.tiles[4 + x].role = SurfaceRole::Lip;
        auto rock = [&](const TerrainMesh& m, float x) {
            float most = 0;
            for (size_t i = 0; i < m.vertex_count(); ++i)
                if (auto [px, py, pz] = at(m, i); std::fabs(px - x) < 1e-4f && std::fabs(pz - 1) < 1e-4f && py > 1.9f)
                    most = std::max(most, m.attributes[4 * i + 2]);
            return most;
        };
        const auto open = build_terrain(in);
        in.tiles[1].surface = in.tiles[2].surface = Surface::Slope;
        const auto trees = build_terrain(in);
        for (float x : {0.5f, 1.5f, 2.5f, 3.5f}) {
            CAPTURE(x);
            CHECK(rock(open, x) > 0.9f);
            CHECK(rock(trees, x) > 0.9f);
        }
    }

    TEST_CASE("a lip's rock starts with the wall that ends at it, also beside a tree") {
        // Route 120 by the puddle: the wall falls to the east, and trees stand on the lawn west of it
        auto in = input({"..#..", "..#..", "....."}, {"22111", "22111", "22222"});
        for (int y = 0; y < 2; ++y) in.tiles[5 * y + 2].role = SurfaceRole::Face;
        for (int x = 2; x < 5; ++x) in.tiles[10 + x].role = SurfaceRole::Lip;
        // how much rock the ground shows there, not the drop below its edge
        auto rock = [&](const TerrainMesh& m, float x, float z) {
            float most = -1;
            for (size_t i = 0; i < m.vertex_count(); ++i)
                if (auto [px, py, pz] = at(m, i); std::fabs(px - x) < 0.02f && std::fabs(pz - z) < 0.02f &&
                                                  std::fabs(py - 2) < 0.05f && m.normals[3 * i + 1] > 0.5f)
                    most = std::max(most, m.attributes[4 * i + 2]);
            return most;
        };
        for (bool tree : {false, true}) {
            CAPTURE(tree);
            for (int y = 0; tree && y < 2; ++y) in.tiles[5 * y + 1].surface = Surface::Slope;
            const auto mesh = build_terrain(in);
            CHECK(rock(mesh, 2, 2) >= 0);
            CHECK(rock(mesh, 2, 2) < 0.1f);
            CHECK(rock(mesh, 2.5f, 2) > 0.9f);
        }
    }

    TEST_CASE("diagonal stone lips slope to the path without exposing vertical triangles") {
        auto in = input({"..##", ".###", "####", "####"}, {"0001", "0011", "0111", "1111"});
        for (auto& tile : in.tiles) tile.stone_ground = true;
        auto mesh = build_terrain(in);
        for (auto [x, z] : {std::pair{2.f, 1.f}, {1.f, 2.f}}) {
            auto tip = heights_at(mesh, x, z);
            REQUIRE(tip.size() >= 4);
            for (float h : tip) CHECK(h == 0);
        }
        auto crest = heights_at(mesh, 2, 2);
        REQUIRE_FALSE(crest.empty());
        for (float h : crest) CHECK(h == 1);

        // A walkable upper shelf must keep its own corner.
        in.tiles[6].surface = Surface::Floor;
        auto heights = heights_at(build_terrain(in), 2, 1);
        CHECK(std::find(heights.begin(), heights.end(), 1.f) != heights.end());
    }

    TEST_CASE("a rising stone flank meets the upper landing beside a stair opening") {
        auto in = input({"...", "#..", "..."}, {"111", "000", "000"});
        for (int x = 0; x < 3; ++x) in.tiles[x].stone_ground = true;
        auto mesh = build_terrain(in);
        auto rim = heights_at(mesh, 1, 1);
        // The wall down into the opening also has a bottom vertex.
        REQUIRE_FALSE(rim.empty());
        for (float h : rim) CHECK((h <= 0.f || h == 1.f));
    }

    TEST_CASE("exposed stone runs from the shelf down the cliff and stops above the grass") {
        auto in = input({"...", "###", "..."}, {"111", "000", "000"});
        for (int x = 0; x < 3; ++x) in.tiles[x].stone_ground = true;
        bank(in.tiles[3], 0); // the bank continues inland where a lake ends
        auto mesh = build_terrain(in);
        bool face = false;
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            float height = mesh.positions[3 * i + 1];
            float stone = mesh.attributes[4 * i + 2];
            if (height >= 0.2f) CHECK(stone == 1);
            // Both the coast and the inland wall carry the floor's actual
            // colour at the contact, with partial coverage inside the face.
            if (mesh.positions[3 * i + 2] >= 2.f) {
                CHECK(stone == 0);
                CHECK(mesh.colours[3 * i] == doctest::Approx(in.tiles.back().top.r));
            }
            if (height == 0.f && mesh.attributes[4 * i] == 0) {
                CHECK(mesh.attributes[4 * i + 1] == -2);
                CHECK(stone < 0.5f);
            }
            if (height > 0.2f && height < 0.8f) {
                face = true;
                CHECK(mesh.colours[3 * i] > styles()[0].face.r);
            }
        }
        CHECK(face);
    }

    TEST_CASE("a long sea ridge has distinct peaks and slopes that survive a change of map origin") {
        auto in =
            input({"rrrrrrrrrrrr", "rrrrrrrrrrrr", "rrrrrrrrrrrr"}, {"111111111111", "222222222222", "111111111111"});
        auto mesh = build_terrain(in);
        float low = 3, high = 0, asymmetry = 0;
        for (int x = 1; x < 12; ++x) {
            auto peak = heights_at(mesh, x, 1.5f);
            REQUIRE(!peak.empty());
            for (auto h : peak) CHECK(h == doctest::Approx(peak.front()));
            low = std::min(low, peak.front());
            high = std::max(high, peak.front());
            float north = heights_at(mesh, x, 0.5f).at(0);
            float south = heights_at(mesh, x, 2.5f).at(0);
            asymmetry = std::max(asymmetry, std::abs(north - south));
        }
        CHECK(high - low > 0.15f);
        CHECK(asymmetry > 0.1f);
        in.x0 = -12;
        in.origin[0] = 12;
        auto shifted = build_terrain(in);
        REQUIRE(mesh.vertex_count() == shifted.vertex_count());
        for (size_t i = 1; i < mesh.positions.size(); i += 3)
            CHECK(mesh.positions[i] == doctest::Approx(shifted.positions[i]).epsilon(0.0001).scale(1));
    }

    TEST_CASE("the waterline is a closed contour at the actual submerged triangle crossings") {
        auto in = input({"~~~~", "~rr~", "~rr~", "~~~~"}, {"0000", "0110", "0110", "0000"});
        in.x0 = -3;
        in.y0 = 5;
        auto mesh = build_terrain(in);
        REQUIRE(!mesh.waterlines.empty());
        std::map<std::pair<int, int>, int> ends;
        for (auto line : mesh.waterlines) {
            for (auto [x, z] : {std::pair{line.x0, line.z0}, {line.x1, line.z1}}) {
                CHECK(x > -2);
                CHECK(x < 0);
                CHECK(z > 6);
                CHECK(z < 8);
                ++ends[{std::lround(x * 10000), std::lround(z * 10000)}];
            }
        }
        for (auto& [point, count] : ends) CHECK(count == 2);
        for (auto& tile : in.tiles)
            if (tile.sea_rock()) tile.foot = 0.5f;
        CHECK(build_terrain(in).waterlines.front().x0 != mesh.waterlines.front().x0);
    }

    TEST_CASE("small outcrops vary in peak, position and footprint and rebuild identically") {
        auto in = input({"~~~~", "~rr~", "~rr~", "~~~~"}, {"0000", "0110", "0110", "0000"});
        std::set<int> heights, footprints;
        std::set<std::pair<float, float>> summits;
        for (int origin = 0; origin < 12; ++origin) {
            in.origin[0] = origin * 5;
            auto mesh = build_terrain(in);
            float peak = 0;
            int exposed = 0;
            std::pair<float, float> summit;
            for (size_t i = 0; i < mesh.vertex_count(); ++i) {
                auto [x, h, z] = at(mesh, i);
                if (h > 0) ++exposed;
                if (h > peak) peak = h, summit = {x, z};
            }
            heights.insert(int(peak * 10));
            footprints.insert(exposed);
            summits.insert(summit);
            CHECK(mesh.positions == build_terrain(in).positions);
        }
        CHECK(heights.size() >= 3);
        CHECK(footprints.size() >= 3);
        CHECK(summits.size() >= 3);
    }

    TEST_CASE("a rock shelf touching water diagonally tapers through the inside turn") {
        auto in = input({"rrr", "rrr", "rr~"}, {"111", "111", "110"});
        in.tiles[4].surface = Surface::Shelf;
        auto palette = styles();
        palette[0].relief = 0;
        in.styles = &palette;
        auto mesh = build_terrain(in);
        float previous = 1;
        for (int i = 0; i <= in.detail; ++i) {
            float x = 1 + float(i) / in.detail;
            auto edge = heights_at(mesh, x, 2);
            REQUIRE_FALSE(edge.empty());
            float h = *std::max_element(edge.begin(), edge.end());
            CHECK(h <= previous);
            CHECK(previous - h < 0.5f);
            previous = h;
        }
        CHECK(previous <= 0);
        auto top = heights_at(mesh, 1, 1);
        REQUIRE_FALSE(top.empty());
        CHECK(*std::max_element(top.begin(), top.end()) == doctest::Approx(1));
    }

    TEST_CASE("the shoulder reaches the exact elevation of a walkable rock plateau") {
        auto in = input({"rrr", "r.r", "rrr"}, {"111", "121", "111"});
        in.tiles[4].surface = Surface::Landing;
        auto mesh = build_terrain(in);
        auto hs = heights_at(mesh, 1, 1.5f);
        REQUIRE(!hs.empty());
        for (float h : hs) CHECK(h == doctest::Approx(2));
    }

    TEST_CASE("ordinary blocked shore keeps its surface even beside water") {
        auto in = input({"~~~", "~#~", "~~~"}, {"000", "000", "000"});
        auto hs = heights_at(build_terrain(in), 1, 1);
        REQUIRE(!hs.empty());
        CHECK(*std::max_element(hs.begin(), hs.end()) > -0.5f);
    }

    TEST_CASE("touching rocks taper to their own waterline independently of neighbouring water levels") {
        auto in = input({"~~~~~~", "~rrrr~", "~rrrr~", "~~~~~~"}, {"000000", "011110", "011110", "000000"});
        auto height = [&](float x) {
            auto hs = heights_at(build_terrain(in), x, 2);
            REQUIRE(!hs.empty());
            return *std::max_element(hs.begin(), hs.end());
        };
        CHECK(height(3) > 0.7f);
        for (int y : {1, 2}) in.tiles[y * in.width + 2].rock_edges = RockEdgeE;
        CHECK(height(3) < 0);
        CHECK(height(2) > 0.7f);
        for (auto& t : in.tiles) {
            if (t.sea_rock()) {
                t.foot = 2;
                t.height = 4;
            }
        }
        CHECK(height(3) < 2);
        CHECK(height(3) > 1.5f);
        CHECK(height(2) > 3.5f);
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
        CHECK(walls >= 4 * 4); // a wall on each side, at least a quad each
        // the rim sinks below the block's top, the wall reaches the ground
        auto rim = heights_at(m, 2, 1.5f); // the middle of the block's east edge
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
    void split_ground(TerrainInput & in, int split) {
        in.ground.clear();
        for (int qy = 0; qy < 2 * in.height; qy++)
            for (int qx = 0; qx < 2 * in.width; qx++)
                in.ground.push_back(qx < split ? Colour{1, 0, 0} : Colour{0, 0, 1});
    }

    TEST_CASE("a low beach does not colour the cliff rim or the plateau") {
        auto in = input({".#."}, {"001"});
        split_ground(in, 4); // red below the cliff, blue above
        auto mesh = build_terrain(in);
        bool rim = false;
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            auto [x, y, z] = at(mesh, i);
            if (x == 2 && y == 1) {
                CHECK(mesh.colours[3 * i] == doctest::Approx(0).epsilon(0.01));
                CHECK(mesh.colours[3 * i + 2] == doctest::Approx(1).epsilon(0.01));
                rim = true;
            }
            if (x < 2 && y > 0.9f) CHECK(mesh.colours[3 * i + 2] > 0.3f);
        }
        CHECK(rim);
    }

    TEST_CASE("the dry strip inside a coastal face has its own ground material and lighting") {
        auto in = input({".#."}, {"001"});
        bank(in.tiles[1], 0);
        split_ground(in, 4);
        auto mesh = build_terrain(in);
        bool strip = false;
        for (size_t k = 0; k < mesh.indices.size(); k += 3) {
            auto a = mesh.indices[k], b = mesh.indices[k + 1], c = mesh.indices[k + 2];
            if (std::max({mesh.positions[3 * a + 1], mesh.positions[3 * b + 1], mesh.positions[3 * c + 1]}) > 0.05f)
                continue;
            for (auto i : {a, b, c}) {
                if (mesh.positions[3 * i] > 1) strip = true;
                CHECK(mesh.attributes[4 * i] == -1);
                CHECK(mesh.normals[3 * i + 1] == doctest::Approx(1));
                CHECK(mesh.colours[3 * i] == doctest::Approx(1));
            }
        }
        CHECK(strip);
    }

    TEST_CASE("ground takes its quarters' colours, blended between their centres") {
        auto in = input({"..."}, {"000"});
        split_ground(in, 3); // the middle tile's west quarter is red, its east one blue
        auto m = build_terrain(in);
        CHECK(std::get<0>(colour_at(m, 0, 0)) == doctest::Approx(1)); // all red around: one quad
        CHECK(std::get<2>(colour_at(m, 3, 1)) == doctest::Approx(1)); // all blue around
        auto [r, g, b] = colour_at(m, 1.5f, 0.5f); // on the boundary: half each
        CHECK(r == doctest::Approx(0.5f));
        CHECK(b == doctest::Approx(0.5f));
    }

    TEST_CASE("a shaped tile's level parts take the ground's colour, not its rock's") {
        // A tree by level water keeps its ground all the way to the waterline.
        auto in = input({"#~"}, {"11"});
        split_ground(in, 4); // all red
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

    TEST_CASE("the ground beyond a rim that turns on one axis bends with it") {
        // the upper floor's edge steps back a tile over a face: a turn along the rim only
        for (bool across : {false, true}) {
            auto in = input({"......", "......", "......", "......", "......", "......"},
                            {"000000", "000000", "000000", "000111", "000111", "000111"});
            for (int k = 3; k < 6; ++k) {
                auto& face = in.tiles[across ? 6 * k + 2 : 12 + k];
                face.surface = Surface::Slope;
                face.role = SurfaceRole::Face;
                for (int j = 3; j < 6; ++j) in.tiles[6 * k + j].role = SurfaceRole::Lip;
            }
            CAPTURE(across);
            CHECK(test::mesh_gaps(in, build_terrain(in)).empty());
        }
    }

    TEST_CASE("land and the rock behind it stand at the edge of a cut bank") {
        // rock over a lawn and the water beside it: its foot sinks into the water, but not at a cut bank
        auto in = input({"##", ".~"}, {"11", "00"});
        for (int k : {0, 1}) {
            in.tiles[k].role = SurfaceRole::Face;
            bank(in.tiles[k], 0, Foot::Water);
        }

        CHECK(CornerTiles(in, 1, 1).height().height == 0);
        CHECK(CornerTiles(in, 1, 1).height().submerged);
        in.tiles[3].cut_bank = true;
        CHECK(CornerTiles(in, 1, 1).height().height == 0);
        CHECK_FALSE(CornerTiles(in, 1, 1).height().submerged);

        // the water's corner in level rock is rounded off, but not at a cut bank
        in = input({"##", ".~"}, {"00", "00"});
        for (int k : {0, 1}) {
            in.tiles[k].role = SurfaceRole::Face;
            bank(in.tiles[k], 0, Foot::Water);
        }
        CHECK(heights_at(build_terrain(in), 1, 1).empty());
        in.tiles[3].cut_bank = true;
        CHECK_FALSE(heights_at(build_terrain(in), 1, 1).empty());
    }

    TEST_CASE("a cliff's relief carries on from a coastal tile to the dry one below it") {
        auto in = input({".....", ".....", "#####", "#####", "....."}, {"22222", "22222", "11111", "00000", "00000"});
        for (int k = 10; k < 20; ++k) in.tiles[k].role = SurfaceRole::Face;
        for (int k = 10; k < 15; ++k) bank(in.tiles[k], 1); // water at its foot, further along
        CHECK(test::mesh_gaps(in, build_terrain(in)).empty());
    }

} // TEST_SUITE
