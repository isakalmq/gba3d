// Where a terrain mesh (terrain.hpp) has a hole: neighbouring tiles that don't meet.
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <map>
#include <utility>
#include <vector>

#include "terrain.hpp"

namespace emerald::test {

/// The middle of a triangle's edge that nothing continues.
struct Gap {
    float x, y, z;
    float width; // to the nearest other open edge
};

/// How far apart two tiles' edges may lie: more than the 0.02 a wall's foot is sunk below the
/// ground, and under a pixel at the GBA's 16 per tile.
constexpr float GapTolerance = 0.03f;

/// The mesh's holes. An edge that isn't shared by two triangles facing the same way must lie
/// along another such edge: the next tile's, cut into other lengths, or a wall's. The edge of
/// the drawn region, and tiles beside ones that aren't drawn, may stay open.
inline std::vector<Gap> mesh_gaps(const TerrainInput& in, const TerrainMesh& mesh) {
    struct Point {
        float x, y, z;
    };
    std::map<std::array<long, 3>, size_t> places;
    std::vector<Point> points;
    std::vector<size_t> place(mesh.vertex_count());
    for (size_t i = 0; i < place.size(); ++i) {
        const float* p = &mesh.positions[3 * i];
        auto key = [](float v) { return std::lround(v * 1024); };
        auto [it, added] = places.try_emplace({key(p[0]), key(p[1]), key(p[2])}, points.size());
        if (added) points.push_back({p[0], p[1], p[2]});
        place[i] = it->second;
    }
    // each edge, counted up one way and down the other
    std::map<std::pair<size_t, size_t>, int> edges;
    for (size_t k = 0; k < mesh.indices.size(); k += 3)
        for (size_t j = 0; j < 3; ++j) {
            size_t a = place[mesh.indices[k + j]], b = place[mesh.indices[k + (j + 1) % 3]];
            if (a != b) edges[std::minmax(a, b)] += a < b ? 1 : -1;
        }
    using Edge = std::pair<Point, Point>;
    std::vector<Edge> open;
    for (const auto& [e, count] : edges)
        if (count != 0) open.emplace_back(points[e.first], points[e.second]);

    auto cell = [](float v) { return static_cast<int>(std::floor(v)); };
    std::map<std::pair<int, int>, std::vector<size_t>> near; // open edges by the tiles they pass
    for (size_t i = 0; i < open.size(); ++i) {
        const auto& [a, b] = open[i];
        auto [x0, x1] = std::minmax(a.x, b.x);
        auto [z0, z1] = std::minmax(a.z, b.z);
        for (int z = cell(z0 - GapTolerance); z <= cell(z1 + GapTolerance); ++z)
            for (int x = cell(x0 - GapTolerance); x <= cell(x1 + GapTolerance); ++x) near[{x, z}].push_back(i);
    }
    auto distance = [](const Point& p, const Edge& e) {
        const auto& [a, b] = e;
        float dx = b.x - a.x, dy = b.y - a.y, dz = b.z - a.z;
        float along = (p.x - a.x) * dx + (p.y - a.y) * dy + (p.z - a.z) * dz;
        float t = std::clamp(along / (dx * dx + dy * dy + dz * dz), 0.f, 1.f);
        return std::hypot(p.x - a.x - t * dx, p.y - a.y - t * dy, p.z - a.z - t * dz);
    };
    auto drawn_around = [&](int x, int z) {
        for (int j = z - 1; j <= z + 1; ++j)
            for (int i = x - 1; i <= x + 1; ++i)
                if (in.at(i - in.x0, j - in.y0).surface == TerrainTile::Surface::None) return false;
        return true;
    };
    std::vector<Gap> gaps;
    for (size_t i = 0; i < open.size(); ++i) {
        const auto& [a, b] = open[i];
        Point p{(a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2};
        int x = cell(p.x), z = cell(p.z);
        if (!drawn_around(x, z)) continue;
        float nearest = 1;
        for (size_t j : near[{x, z}])
            if (j != i) nearest = std::min(nearest, distance(p, open[j]));
        if (nearest > GapTolerance) gaps.push_back({p.x, p.y, p.z, nearest});
    }
    return gaps;
}

} // namespace emerald::test
