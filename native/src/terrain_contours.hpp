// Horizontal displacement shared by the plateau, wall and ground at a
// cliff turn. The same field bends skirts, without changing elevation.
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <optional>
#include <vector>

#include "terrain.hpp"
#include "terrain_corner.hpp"
#include "terrain_far_corner.hpp"
#include "terrain_lips.hpp"

namespace emerald {

inline bool cliff_face(const TerrainTile& t) { return t.role == SurfaceRole::Face || t.role == SurfaceRole::Corner; }

template <class V3>
class TerrainContours {
    const TerrainInput& in_;
    const FarCorners& far_;
    std::vector<V3> turns_;

public:
    template <class Supports>
    TerrainContours(const TerrainInput& in, const FarCorners& far, Supports supports)
        : in_(in), far_(far), turns_(static_cast<size_t>(in.width + 1) * (in.height + 1)) {
        for (int y = 1; y < in.height; ++y)
            for (int x = 1; x < in.width; ++x) turns_[y * (in.width + 1) + x] = contour_turn(x, y, supports);
    }

private:
    static bool sea(const TerrainTile& t) { return t.is_water() || t.sea_rock(); }
    static float level(const TerrainTile& t) { return t.sea_rock() ? t.foot : t.height; }

    /// The four tiles round an intersection, row by row, and what they are between them.
    struct Quadrants {
        std::array<const TerrainTile*, 4> cells;
        float low, high;
        bool wet_bank = false, water = false, offshore = false, mapped = false;

        explicit Quadrants(const std::array<const TerrainTile*, 4>& tiles)
            : cells(tiles), low(level(*tiles[0])), high(low) {
            for (const auto* t : cells) {
                water |= sea(*t);
                offshore |= t->sea_rock();
                wet_bank |= t->surface == TerrainTile::Surface::Bank && t->standing_water();
                mapped |= t->role != SurfaceRole::Ground;
                low = std::min(low, level(*t));
                high = std::max(high, level(*t));
            }
        }
        /// The quadrant that is alone in being `inside`, or in not being it.
        template <class Inside>
        std::optional<int> isolated(Inside inside) const {
            int count = 0, sum = 0;
            for (int i = 0; i < 4; i++)
                if (inside(*cells[i])) ++count, sum += i;
            if (count != 1 && count != 3) return std::nullopt;
            return count == 1 ? sum : 6 - sum;
        }
        /// A separate summit is irrelevant to the bank. Follow the
        /// raised shelf first, then the actual water footprint at its foot.
        std::optional<int> turn() const {
            if (!mapped || (offshore && !wet_bank) || (wet_bank && at_cut_bank(cells, low))) return std::nullopt;
            if (high != low) return isolated([&](const TerrainTile& t) { return level(t) == high; });
            return wet_bank && water ? isolated(sea) : isolated(cliff_face);
        }
        /// Whether quadrant q can draw back. Beside water that shows what is under it: the water, if it
        /// carries on there. On a level beach it draws the sand on that, where the artwork has some.
        bool draws_back(int q) const {
            const auto& back = *cells[q];
            const bool sandy = back.sand & (1u << (3 - q));
            if (water && !sea(back) && !back.waterline() && (!back.water || (high == low && !sandy))) return false;
            // Water is drawn in whole tiles: its edge over lower ground stays where it is.
            const float ground = sea(back) ? low : level(back);
            return std::none_of(cells.begin(), cells.end(),
                                [&](const TerrainTile* t) { return t->is_water() && t->height > ground; });
        }
    };

    /// Whether the terrain can bend a tile's sides.
    template <class Supports>
    static bool bends(const TerrainTile& t, Supports supports) {
        if (t.pinned || t.surface == TerrainTile::Surface::None) return false;
        return sea(t) || t.surface == TerrainTile::Surface::Boulder || (supports(t) && !t.rock_edges);
    }

    // A turn in a contour has one quadrant on one side and three on the
    // other. Cut toward the isolated quadrant, whether it is high or low.
    // Use the shelf boundary first, then the face footprint on level ground.
    template <class Supports>
    V3 contour_turn(int x, int y, Supports supports) const {
        const std::array<const TerrainTile*, 4> cells{&in_.at(x - 1, y - 1), &in_.at(x, y - 1), &in_.at(x - 1, y),
                                                      &in_.at(x, y)};
        for (int i = 0; i < 4; ++i) {
            // A far corner has the turn at each of its ends in its own shape.
            if (far_.at(x - 1 + i % 2, y - 1 + i / 2).side || !bends(*cells[i], supports)) return {};
        }
        const Quadrants around(cells);
        const auto turn = around.turn();
        if (!turn || !around.draws_back(*turn)) return {};
        const int q = *turn;
        // A wall that ends at a lip ends square, as it is drawn: the lip runs on under it.
        if (!(q & 2) && wall_ends_at_lip(in_, x - 1 + q, y)) return {};
        constexpr float cut = 0.25f;
        V3 offset{q & 1 ? cut : -cut, 0, q & 2 ? cut : -cut};
        // Where a face ends at a rim, its slope already rounds the turn. Only bend along the
        // rim, so the crest cannot double back. Two adjoining faces need the full corner.
        const bool across = cliff_face(*cells[q ^ 1]), along = cliff_face(*cells[q ^ 2]);
        if (across && !along) offset.z = 0;
        if (along && !across) offset.x = 0;
        return offset;
    }

public:
    bool curved(int x, int y) const {
        int stride = in_.width + 1;
        size_t i = y * stride + x;
        // Along a level rim a turn moves on one axis only.
        auto turned = [&](size_t node) { return turns_[node].x || turns_[node].z; };
        return turned(i) || turned(i + 1) || turned(i + stride) || turned(i + stride + 1);
    }

    // One shared radial deformation for both sides of each edge and
    // its vertical closure. Influence dies out within a tile of the turn.
    V3 bend(int x, int y, float u, float v) const {
        int stride = in_.width + 1;
        size_t i = y * stride + x;
        // A radial falloff has no crease along either tile axis. With a cut of a quarter tile a turn
        // runs round through its corner, and since weight(d) - weight(1 - d) is 1 - 2d, a staircase
        // of turns is one straight diagonal.
        auto weight = [](float dx, float dz) {
            float left = std::max(0.f, 1 - std::hypot(dx, dz));
            return left * left;
        };
        return turns_[i] * weight(u, v) + turns_[i + 1] * weight(1 - u, v) + turns_[i + stride] * weight(u, 1 - v) +
               turns_[i + stride + 1] * weight(1 - u, 1 - v);
    }
};
} // namespace emerald
