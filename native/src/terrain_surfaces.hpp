// Resolve material ownership before sampling the mesh. Water and collision
// constrain geometry independently of the material of an exposed wall.
#pragma once

#include <algorithm>
#include <cmath>
#include <vector>

#include "cells.hpp"
#include "terrain_contours.hpp"
#include "terrain_lips.hpp"

namespace emerald {

class TerrainSurfaces {
    struct Cell {
        bool supported = false;   // the terrain may shape it
        bool wall = false;
        bool endpoint = false;
        int source = -1;
        unsigned edges = 0;
        float west = 0, east = 1;  // where the northern edge starts and ends
    };
    using Surface = TerrainTile::Surface;
    const TerrainInput& in_;
    const FarCorners& far_;
    Cells grid_;
    std::vector<Cell> cells_;
    static constexpr int dx[] = {0, 1, 0, -1}, dy[] = {-1, 0, 1, 0};
    int index(int x, int y) const { return y * in_.width + x; }

    bool supported(int x, int y) const { return cells_[index(x, y)].supported; }

    template <class Rise>
    void find_walls(Rise rises) {
        grid_.each([&](int x, int y) {
            const auto& t = in_.at(x, y);
            auto& cell = cells_[index(x, y)];
            cell.wall = cell.supported && (cliff_face(t) || t.waterline() || t.surface == Surface::Bank ||
                                           t.surface == Surface::Boulder || (t.shaped() && rises(x, y)));
            if (cell.wall) cell.source = index(x, y);
        });
    }

    /// Whether the rock along a lip shows though a wall is north of it: one that ends there, or
    /// ground the terrain may shape (under trees).
    bool shows_beyond(int x, int y) const { return wall_ends_at_lip(in_, x, y) || lip_over_ground(in_, x, y); }

    /// Whether ground ends at its edge `e`, with a drop beyond it.
    bool ends_at(int x, int y, int e) const {
        const int i = x + dx[e], j = y + dy[e];
        const auto& n = in_.at(i, j);
        if (n.surface == Surface::None || n.pinned || n.height >= in_.at(x, y).height) return false;
        return !wall(i, j) || (e == 0 && shows_beyond(x, y));
    }

    /// A missing face leaves an exposed edge on the higher floor.
    /// Discover the same edge under props and at labelled lips.
    void find_edges(int x, int y) {
        const auto& t = in_.at(x, y);
        if (wall(x, y) || !supported(x, y) || t.pinned || t.is_water() || t.surface == Surface::None) return;
        auto& cell = cells_[index(x, y)];
        for (int e = 0; e < 4; ++e)
            if (ends_at(x, y, e)) cell.edges |= 1u << e;
        // Where a wall comes down from ground as high as the lip, the rock starts with it.
        if (!(cell.edges & 1) || !wall(x, y - 1)) return;
        if (ground_beside(x - 1, y, t.height)) cell.west = Start;
        if (ground_beside(x + 1, y, t.height)) cell.east = 1 - Start;
    }

    /// Propagate the nearest visible face along a connected rim. Do
    /// not cross open ground or jump between unrelated elevations.
    void spread_sources() {
        std::vector<int> queue;
        for (size_t k = 0; k < cells_.size(); ++k)
            if (cells_[k].wall) queue.push_back(static_cast<int>(k));
        for (size_t head = 0; head < queue.size(); ++head) {
            const int k = queue[head], x = k % in_.width, y = k / in_.width;
            const float height = in_.at(x, y).height;
            for (int e = 0; e < 4; ++e) {
                const int i = x + dx[e], j = y + dy[e];
                const auto& n = in_.at(i, j);
                if (n.surface == Surface::None || !rim(i, j)) continue;
                auto& next = cells_[index(i, j)];
                if (next.source >= 0 || (cells_[k].wall ? height > n.height : height != n.height)) continue;
                next.source = cells_[k].source;
                queue.push_back(index(i, j));
            }
        }
    }

    /// Whether an edge of the tile has an end that its neighbour (dx, dy) away touches: one on the far
    /// side of the tile cannot.
    static bool touches_edge(unsigned edges, int to_x, int to_y) {
        for (int e = 0; e < 4; ++e)
            if ((edges & (1u << e)) && to_x * dx[e] + to_y * dy[e] >= 0) return true;
        return false;
    }

    /// The falloff extends beyond each segment. Include all floors
    /// sharing its endpoints without extending the rim itself.
    void mark_endpoints(int x, int y) {
        if (!rim(x, y)) return;
        const Cell edge = cells_[index(x, y)];
        const bool far = far_.at(x, y).side;
        grid_.each_near(x, y, 1, [&](int i, int j) {
            const auto& t = in_.at(i, j);
            if (t.surface != Surface::Floor || t.height != rim_level(x, y) || t.pinned) return;
            if (!supported(i, j) || rim(i, j) || !(far || touches_edge(edge.edges, i - x, j - y))) return;
            auto& cell = cells_[index(i, j)];
            cell.endpoint = true;
            if (!far || cell.source < 0) cell.source = edge.source;
        });
    }

public:
    template <class Supports, class Rise>
    TerrainSurfaces(const TerrainInput& in, const FarCorners& far, Supports supports, Rise rises)
        : in_(in), far_(far), grid_{in.width, in.height}, cells_(in.tiles.size()) {
        for (size_t k = 0; k < cells_.size(); ++k) cells_[k].supported = supports(in.tiles[k]);
        find_walls(rises);
        grid_.each([&](int x, int y) { find_edges(x, y); });
        spread_sources();
        grid_.each([&](int x, int y) { mark_endpoints(x, y); });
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
