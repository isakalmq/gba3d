// Where raised ground meets lower ground without a face the game draws (terrain_lips.hpp), and
// the line a crisp ground ends in at a wall's foot: no ROM needed.
#include <algorithm>
#include <cmath>
#include <string>
#include <vector>

#include "support.hpp"
#include "terrain.hpp"
#include "terrain_corner.hpp"
#include "terrain_edges.hpp"
#include "terrain_lips.hpp"

using namespace emerald;

namespace {

using Surface = TerrainTile::Surface;

/// Tiles from rows: '.' floor, '#' a rising face, '~' water; heights in world units.
TerrainInput input(const std::vector<std::string>& kinds, const std::vector<std::string>& heights) {
    static const std::vector<TerrainStyle> styles(1);
    TerrainInput in;
    in.height = static_cast<int>(kinds.size());
    in.width = static_cast<int>(kinds[0].size());
    in.styles = &styles;
    for (int y = 0; y < in.height; y++)
        for (int x = 0; x < in.width; x++) {
            TerrainTile t;
            const char k = kinds[y][x];
            t.surface = k == '.' ? Surface::Floor : k == '~' ? Surface::Water : Surface::Slope;
            if (k == '#') t.role = SurfaceRole::Face;
            t.height = static_cast<float>(heights[y][x] - '0');
            t.top = {0.8f, 0.7f, 0.5f};
            in.tiles.push_back(t);
        }
    return in;
}

/// The highest vertex at (x, z), or nothing.
std::optional<float> top_at(const TerrainMesh& m, float x, float z) {
    std::optional<float> top;
    for (size_t i = 0; i < m.vertex_count(); i++)
        if (std::fabs(m.positions[3 * i] - x) < 1e-3f && std::fabs(m.positions[3 * i + 2] - z) < 1e-3f)
            top = std::max(top.value_or(m.positions[3 * i + 1]), m.positions[3 * i + 1]);
    return top;
}

}  // namespace

TEST_SUITE("data") {
    TEST_CASE("a slope stands behind a northern lip, inside the lower tile") {
        auto in = input({"...", "...", "..."}, {"000", "000", "111"});
        auto mesh = build_terrain(in);
        CHECK(top_at(mesh, 1.5f, 2) == 1);            // the lip stays on the tile's edge
        CHECK(top_at(mesh, 1.5f, 1.5f) == 0);         // the lower tile's middle, where people stand
        const float middle = 2 - 1 / 6.f;
        REQUIRE(top_at(mesh, 1.5f, middle));
        CHECK(*top_at(mesh, 1.5f, middle) == doctest::Approx(0.5f));
        CHECK(emerald::test::mesh_gaps(in, mesh).empty());
    }

    TEST_CASE("the slope behind a lip meets the faces beside it without a gap") {
        // an outer corner, a stretch of lip and an inner corner, as on Route 115's beach
        auto in = input({"......", "...#..", ".#....", ".#...."}, {"000000", "000011", "001111", "001111"});
        CHECK(emerald::test::mesh_gaps(in, build_terrain(in)).empty());
        for (auto& t : in.tiles)   // the same over water
            if (t.surface == Surface::Floor && t.height == 0) t.surface = Surface::Water;
        CHECK(emerald::test::mesh_gaps(in, build_terrain(in)).empty());
    }

    TEST_CASE("a ledge's and a structure's outline has no slope behind it") {
        auto in = input({"...", "..."}, {"000", "111"});
        CHECK(NorthLip::behind(in, 1, 0, 1));
        CHECK_FALSE(NorthLip::behind(in, 1, 0, 0));
        in.tiles[4].pinned = true;
        CHECK_FALSE(NorthLip::behind(in, 1, 0, 1));
    }

    TEST_CASE("the outline of a rock's far side runs on between the corners of its tiers") {
        // the cave rock on Route 120: a tier of four tiles, and one of two behind it
        const std::vector<std::string> kinds{"......", "..##..", ".####.", ".####."};
        for (bool mirrored : {false, true}) {
            CAPTURE(mirrored);
            auto in = input(kinds, {"000000", "001100", "001100", "000000"});
            for (int x : {1, 2, 3, 4}) in.tiles[6 * 2 + x].role = SurfaceRole::Corner;
            for (int x : {2, 3}) {
                in.tiles[6 * 1 + x].role = SurfaceRole::Corner;
                in.tiles[6 * 2 + x].role = SurfaceRole::Ground;
            }
            const int x = mirrored ? 4 : 2;
            bool submerged = false;
            CHECK(terrain_corner(in, x, 2, submerged) == 1);
            // without the next tier's corner it is the ground's
            in.tiles[6 * 1 + (mirrored ? 3 : 2)].role = SurfaceRole::Face;
            CHECK(terrain_corner(in, x, 2, submerged) == 0);
        }
    }

    TEST_CASE("a crisp ground's share of the rock at its foot can be taken apart again") {
        auto in = input({"...", "###", "..."}, {"111", "000", "000"});
        in.ground.assign(in.tiles.size() * 4, Colour{0.8f, 0.7f, 0.5f});
        CHECK(build_terrain(in).crisp.empty());   // it blends
        in.crisp.assign(in.ground.size(), 0);
        std::fill(in.crisp.begin() + 4 * in.width, in.crisp.end(), uint8_t{1});
        auto mesh = build_terrain(in);
        REQUIRE_FALSE(mesh.crisp.empty());
        bool part = false;
        for (const auto& c : mesh.crisp) {
            CHECK(c.share > 0);
            CHECK(c.share <= 1);
            CHECK(c.colour.r == doctest::Approx(0.8f * c.share));
            // the rest of the vertex's colour is the rock's, never less than nothing
            CHECK(mesh.colours[3 * c.vertex] >= c.colour.r - 1e-4f);
            CHECK(mesh.positions[3 * c.vertex + 2] > 1);   // nothing at the wall's top
            part |= c.share < 1;
        }
        CHECK(part);
    }

    TEST_CASE("the ground at a wall's foot is what its own tile says, unless that is only its stone") {
        // sand before the wall, and a strip of grass between the two on the wall's own tiles
        const Colour sand{0.8f, 0.7f, 0.5f}, grass{0.2f, 0.8f, 0.4f};
        auto in = input({"...", "###", "..."}, {"111", "000", "000"});
        in.ground.assign(in.tiles.size() * 4, sand);
        std::fill_n(in.ground.begin() + 4 * in.width, 4 * in.width, grass);
        in.crisp.assign(in.ground.size(), 1);
        for (bool stone : {false, true}) {
            CAPTURE(stone);
            for (auto& t : in.tiles)
                if (t.surface == Surface::Slope) t.stone_ground = stone;
            auto mesh = build_terrain(in);
            int seen = 0;
            for (const auto& c : mesh.crisp) {
                if (const float z = mesh.positions[3 * c.vertex + 2]; z < 1.7f || z > 1.9f) continue;
                seen++;
                if (stone) CHECK(c.colour.r == doctest::Approx(sand.r * c.share));
                else CHECK(c.colour.g > 1.5f * c.colour.r);
            }
            CHECK(seen > 0);
        }
    }
}
