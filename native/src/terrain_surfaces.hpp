// Resolve material ownership before sampling the mesh. Water and collision
// constrain geometry independently of the material of an exposed wall.
#pragma once

#include <algorithm>
#include <cmath>
#include <vector>

#include "terrain_contours.hpp"
#include "terrain_lips.hpp"

namespace emerald {

class TerrainSurfaces {
    struct Cell {
        bool wall = false;
        bool endpoint = false;
        int source = -1;
        unsigned edges = 0;
        float west = 0, east = 1;  // where the northern edge starts and ends
    };
    using Surface = TerrainTile::Surface;
    const TerrainInput& in_;
    const FarCorners& far_;
    std::vector<Cell> cells_;
    static constexpr int dx[] = {0, 1, 0, -1}, dy[] = {-1, 0, 1, 0};
    int index(int x, int y) const { return y * in_.width + x; }

public:
    template <class Supports, class Rise>
    TerrainSurfaces(const TerrainInput& in, const FarCorners& far, Supports supports, Rise rises)
        : in_(in), far_(far), cells_(in.tiles.size()) {
        std::vector<int> queue;
        for (int y = 0; y < in.height; ++y)
            for (int x = 0; x < in.width; ++x) {
                int k = index(x, y);
                const auto& t = in.at(x, y);
                if (!supports(t)) continue;
                auto& cell = cells_[k];
                cell.wall = cliff_face(t) || t.waterline() || t.surface == Surface::Bank ||
                            t.surface == Surface::Boulder || (t.shaped() && rises(x, y));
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
                if (wall(x, y) || t.pinned || t.is_water() || t.surface == Surface::None || !supports(t)) continue;
                for (int e = 0; e < 4; ++e) {
                    int i = x + dx[e], j = y + dy[e];
                    const auto& n = in.at(i, j);
                    if (n.surface == Surface::None || n.height >= t.height || n.pinned) continue;
                    // The rock along a lip shows whatever stands beyond it: a wall that ends there, or
                    // ground the terrain may shape (under trees).
                    const bool beyond = e == 0 && (wall_ends_at_lip(in, x, y) || lip_over_ground(in, x, y));
                    if (wall(i, j) && !beyond) continue;
                    auto& cell = cells_[index(x, y)];
                    cell.edges |= 1u << e;
                    // The wall comes down from ground as high as the lip: the rock starts with it.
                    if (wall(i, j) && ground_beside(x - 1, y, t.height)) cell.west = Start;
                    if (wall(i, j) && ground_beside(x + 1, y, t.height)) cell.east = 1 - Start;
                }
            }

        // Propagate the nearest visible face along a connected rim. Do
        // not cross open ground or jump between unrelated elevations.
        for (size_t head = 0; head < queue.size(); ++head) {
            int k = queue[head], x = k % in.width, y = k / in.width;
            for (int e = 0; e < 4; ++e) {
                int i = x + dx[e], j = y + dy[e];
                const auto& n = in.at(i, j);
                if (n.surface == Surface::None || !rim(i, j)) continue;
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
                        if (t.surface != Surface::Floor || t.height != rim_level(x, y) || t.pinned || !supports(t) ||
                            rim(i, j))
                            continue;
                        if (far.at(x, y).side) {
                            cells_[index(i, j)].endpoint = true;
                            if (cells_[index(i, j)].source < 0) cells_[index(i, j)].source = edge.source;
                            continue;
                        }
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
    /// Whether ground ends at an edge of the tile, or across it: the rim carries on round a far corner,
    /// from the lip on one side to the one on the other.
    bool rim(int x, int y) const { return cells_[index(x, y)].edges != 0 || far_.at(x, y).side; }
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
            for (int i = std::max(0, x - 1); i <= std::min(in_.width - 1, x + 1); ++i)
                if (rim(i, j))
                    nearest =
                        std::min(nearest, std::hypot(edge_distance(i, j, px - i, pz - j), height - rim_level(i, j)));
        return nearest;
    }

private:
    /// How far along a lip its rock takes to start, beside ground that carries on past the wall: as far as
    /// the wall's own rock does.
    static constexpr float Start = 0.4f;
    /// Whether the ground, also under a tree, is level across the corner between tile (x, y) and the one
    /// north of it.
    bool ground_beside(int x, int y, float level) const {
        auto ground = [&](int j) {
            const auto& t = in_.at(x, j);
            const bool under_tree = t.surface == Surface::Slope && t.role == SurfaceRole::Ground && !wall(x, j);
            return (t.surface == Surface::Floor || under_tree) && t.height == level;
        };
        return ground(y) && ground(y - 1);
    }
    float rim_level(int x, int y) const {
        const auto& far = far_.at(x, y);
        return far.side ? far.level : in_.at(x, y).height;
    }
    /// How far the nearest edge of tile (x, y) is from a point in or around it, in the tile's coordinates.
    float edge_distance(int x, int y, float u, float v) const {
        const auto& cell = cells_[index(x, y)];
        auto off = [](float t, float from, float to) { return std::max({from - t, t - to, 0.f}); };
        const float beside_u = off(u, 0, 1), beside_v = off(v, 0, 1);
        float d = 1;
        if (const auto& far = far_.at(x, y); far.side) {
            const float inside = 1 - far.out(std::clamp(u, 0.f, 1.f), std::clamp(v, 0.f, 1.f));
            d = std::hypot(beside_u, beside_v, std::max(0.f, inside));
        }
        if (cell.edges & 1) d = std::min(d, std::hypot(off(u, cell.west, cell.east), v));
        if (cell.edges & 2) d = std::min(d, std::hypot(1 - u, beside_v));
        if (cell.edges & 4) d = std::min(d, std::hypot(beside_u, 1 - v));
        if (cell.edges & 8) d = std::min(d, std::hypot(u, beside_v));
        return d;
    }
};
} // namespace emerald
