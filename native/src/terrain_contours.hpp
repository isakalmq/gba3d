// Horizontal displacement shared by the plateau, wall and ground at a
// cliff turn. The same field bends skirts, without changing elevation.
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

#include "terrain.hpp"

namespace emerald {

inline bool cliff_face(const TerrainTile& t) { return t.role == SurfaceRole::Face || t.role == SurfaceRole::Corner; }

template <class V3>
class TerrainContours {
    const TerrainInput& in_;
    std::vector<V3> turns_;

public:
    template <class Supports>
    TerrainContours(const TerrainInput& in, Supports supports)
        : in_(in), turns_(static_cast<size_t>(in.width + 1) * (in.height + 1)) {
        for (int y = 1; y < in.height; ++y)
            for (int x = 1; x < in.width; ++x) turns_[y * (in.width + 1) + x] = contour_turn(x, y, supports);
    }

private:
    // A turn in a contour has one quadrant on one side and three on the
    // other. Cut toward the isolated quadrant, whether it is high or low.
    // Use the shelf boundary first, then the face footprint on level ground.
    template <class Supports>
    V3 contour_turn(int x, int y, Supports supports) const {
        std::array<const TerrainTile*, 4> cells{&in_.at(x - 1, y - 1), &in_.at(x, y - 1), &in_.at(x - 1, y),
                                                &in_.at(x, y)};
        bool mapped = false;
        auto level = [](const TerrainTile& t) { return t.sea_level.value_or(t.height); };
        float high = level(*cells[0]), low = high;
        using Kind = TerrainTile::Kind;
        auto sea = [](const TerrainTile& t) { return t.kind == Kind::Water || (t.sea_level && !t.coastal_base); };
        bool wet_bank = false, water = false, offshore = false;
        for (int i = 0; i < 4; ++i) {
            const auto* t = cells[i];
            if (t->fixed_outline || t->recess || t->kind == Kind::None) return {};
            water |= sea(*t);
            offshore |= sea(*t) && t->kind != Kind::Water;
            wet_bank |= t->coastal_base && t->sea_level;
            if (!sea(*t) && !t->land_boulder) {
                if (!supports(*t) || t->rock_edges) return {};
                // Only bend a water boundary with a water plane beneath
                // the bank. Pulling dry land back exposes the seabed.
                if (!t->over_water && !t->sea_level && (!t->coastal_base || t->stone_to_base) &&
                    (sea(*cells[i ^ 1]) || sea(*cells[i ^ 2])))
                    return {};
            }
            mapped |= t->role != SurfaceRole::Ground;
            low = std::min(low, level(*t));
            high = std::max(high, level(*t));
        }
        if (!mapped || (offshore && !wet_bank)) return {};
        auto turn = [&](auto inside) {
            int count = 0, sum = 0;
            for (int i = 0; i < 4; i++)
                if (inside(*cells[i])) {
                    ++count;
                    sum += i;
                }
            if (count != 1 && count != 3) return V3{};
            int q = count == 1 ? sum : 6 - sum;
            constexpr float cut = 0.21f;
            V3 offset{q & 1 ? cut : -cut, 0, q & 2 ? cut : -cut};
            // At the end of a level rim the slope itself rounds the
            // turn. Only bend along the rim, so the crest cannot double
            // back. Two adjoining faces still need the full corner.
            if (count == 1 && cells[q]->kind == Kind::Flat) {
                bool across = cliff_face(*cells[q ^ 1]), along = cliff_face(*cells[q ^ 2]);
                if (across && !along) offset.z = 0;
                if (along && !across) offset.x = 0;
            }
            return offset;
        };
        // A separate summit is irrelevant to the bank. Follow the
        // raised shelf first, then the actual water footprint at its foot.
        if (high != low) return turn([&](const TerrainTile& t) { return level(t) == high; });
        if (wet_bank && water) return turn(sea);
        return turn(cliff_face);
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
        // A radial falloff has no crease along either tile axis. Stop
        // short of the tile centre, and keep the tangent flat at both ends.
        auto weight = [](float dx, float dz) {
            float t = std::min(1.f, std::hypot(dx, dz) / 0.7f);
            return 1 - t * t * (3 - 2 * t);
        };
        return turns_[i] * weight(u, v) + turns_[i + 1] * weight(1 - u, v) + turns_[i + stride] * weight(u, 1 - v) +
               turns_[i + stride + 1] * weight(1 - u, 1 - v);
    }
};
} // namespace emerald
