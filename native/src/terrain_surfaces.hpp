// Resolve material ownership before sampling the mesh. Water and collision
// constrain geometry independently of the material of an exposed wall.
#pragma once

#include <algorithm>
#include <cmath>
#include <vector>

#include "terrain_contours.hpp"

namespace emerald {

class TerrainSurfaces {
    struct Cell {
        bool wall = false;
        bool endpoint = false;
        int source = -1;
        unsigned edges = 0;
    };
    const TerrainInput& in_;
    std::vector<Cell> cells_;
    static constexpr int dx[] = {0, 1, 0, -1}, dy[] = {-1, 0, 1, 0};
    int index(int x, int y) const { return y * in_.width + x; }

public:
    template <class Supports, class Rise>
    TerrainSurfaces(const TerrainInput& in, Supports supports, Rise rises) : in_(in), cells_(in.tiles.size()) {
        std::vector<int> queue;
        for (int y = 0; y < in.height; ++y)
            for (int x = 0; x < in.width; ++x) {
                int k = index(x, y);
                const auto& t = in.at(x, y);
                if (!supports(t)) continue;
                auto& cell = cells_[k];
                cell.wall = cliff_face(t) || t.coastal_base || (t.sea_level && t.kind == TerrainTile::Kind::Water) ||
                            (t.kind == TerrainTile::Kind::Free && !t.land_boulder && !t.sea_level &&
                             t.role == SurfaceRole::Ground && rises(x, y));
                if (cell.wall) {
                    cell.source = k;
                    queue.push_back(k);
                }
            }

        // A missing face leaves an exposed edge on the higher floor.
        // Discover the same edge under props and at labelled lips.
        for (int y = 0; y < in.height; ++y)
            for (int x = 0; x < in.width; ++x) {
                const auto& t = in.at(x, y);
                if (wall(x, y) || t.fixed_outline || t.sea_level || t.land_boulder ||
                    t.kind == TerrainTile::Kind::Water || t.kind == TerrainTile::Kind::None || !supports(t))
                    continue;
                for (int e = 0; e < 4; ++e) {
                    int i = x + dx[e], j = y + dy[e];
                    const auto& n = in.at(i, j);
                    if (n.kind != TerrainTile::Kind::None && n.height < t.height && !n.fixed_outline && !wall(i, j))
                        cells_[index(x, y)].edges |= 1u << e;
                }
            }

        // Propagate the nearest visible face along a connected rim. Do
        // not cross open ground or jump between unrelated elevations.
        for (size_t head = 0; head < queue.size(); ++head) {
            int k = queue[head], x = k % in.width, y = k / in.width;
            for (int e = 0; e < 4; ++e) {
                int i = x + dx[e], j = y + dy[e];
                const auto& n = in.at(i, j);
                if (n.kind == TerrainTile::Kind::None || !rim(i, j)) continue;
                int next = index(i, j);
                if (cells_[next].source >= 0) continue;
                const auto& t = in.at(x, y);
                if (cells_[k].wall ? t.height > n.height : t.height != n.height) continue;
                cells_[next].source = cells_[k].source;
                queue.push_back(next);
            }
        }
        // The falloff extends beyond each segment. Include all floors
        // sharing its endpoints without extending the rim itself.
        for (int y = 0; y < in.height; ++y)
            for (int x = 0; x < in.width; ++x) {
                if (!rim(x, y)) continue;
                const auto& edge = cells_[index(x, y)];
                for (int j = std::max(0, y - 1); j <= std::min(in.height - 1, y + 1); ++j)
                    for (int i = std::max(0, x - 1); i <= std::min(in.width - 1, x + 1); ++i) {
                        const auto& t = in.at(i, j);
                        if (t.kind != TerrainTile::Kind::Flat || t.height != in.at(x, y).height || t.fixed_outline ||
                            t.sea_level || !supports(t) || rim(i, j))
                            continue;
                        // A neighbour on the far side of the tile cannot
                        // touch either end of this edge.
                        for (int e = 0; e < 4; ++e) {
                            if (!(edge.edges & (1u << e)) || (i - x) * dx[e] + (j - y) * dy[e] < 0) continue;
                            auto& cell = cells_[index(i, j)];
                            cell.endpoint = true;
                            cell.source = edge.source;
                            break;
                        }
                    }
            }
    }

    bool wall(int x, int y) const { return cells_[index(x, y)].wall; }
    bool rim(int x, int y) const { return cells_[index(x, y)].edges != 0; }
    bool samples_rim(int x, int y) const { return rim(x, y) || cells_[index(x, y)].endpoint; }
    const TerrainTile& material(int x, int y) const {
        int source = cells_[index(x, y)].source;
        return source < 0 ? in_.at(x, y) : in_.tiles[source];
    }
    // Also sample the ends of nearby segments. A corner and its two
    // adjoining patches must agree where the rim turns into a face.
    float rim_distance(int x, int y, float px, float pz, float height) const {
        float nearest = 1;
        for (int j = std::max(0, y - 1); j <= std::min(in_.height - 1, y + 1); ++j)
            for (int i = std::max(0, x - 1); i <= std::min(in_.width - 1, x + 1); ++i) {
                if (!rim(i, j)) continue;
                float u = std::clamp(px - i, 0.f, 1.f), v = std::clamp(pz - j, 0.f, 1.f);
                float du = px - i - u, dv = pz - j - v, dh = height - in_.at(i, j).height;
                float distance = edge_distance(i, j, u, v);
                nearest = std::min(nearest, std::sqrt(du * du + dv * dv + distance * distance + dh * dh));
            }
        return nearest;
    }

private:
    float edge_distance(int x, int y, float u, float v) const {
        unsigned edges = cells_[index(x, y)].edges;
        float distances[] = {v, 1 - u, 1 - v, u};
        float d = 1;
        for (int e = 0; e < 4; ++e)
            if (edges & (1u << e)) d = std::min(d, distances[e]);
        return d;
    }
};
} // namespace emerald
