// The shared height at a grid intersection, before shaping the cliff faces.
#pragma once

#include <array>
#include <optional>

#include "terrain.hpp"

namespace emerald {

inline float terrain_corner(const TerrainInput& in, int cx, int cy) {
    using Kind = TerrainTile::Kind;
    // Row-major, so flipping bit 0 crosses the column and bit 1 the row.
    const std::array tiles{&in.at(cx - 1, cy - 1), &in.at(cx, cy - 1), &in.at(cx - 1, cy), &in.at(cx, cy)};
    std::optional<float> high, wet_base;
    bool dry_coast = false;
    int path = -1;
    for (int i = 0; i < 4; ++i) {
        const auto& t = *tiles[i];
        if (t.over_water) wet_base = t.coastal_base;
        else if (t.kind != Kind::None) {
            if (!high || *high < t.height) high = t.height;
            if (t.coastal_base) dry_coast = true;
            if (t.kind == Kind::Flat && t.stone_ground && !t.coastal_base && !t.sea_level) path = i;
        }
    }

    // Only the wet tile has water underneath. Sinking a shared beach
    // corner exposes the vertical side of the water box on the dry tile.
    if (wet_base && (!high || *high <= *wet_base)) return dry_coast ? *wet_base : *wet_base - in.water_depth * 0.35f;

    // A diagonal cliff has two faces between the low path and a blocked
    // high lip. Raising their shared tip would expose two vertical triangles
    // against the path. Let the lip share the slope instead.
    if (path >= 0 && high && tiles[path]->height < *high) {
        float low = tiles[path]->height;
        auto face = [&](int offset, float height) {
            const auto& t = *tiles[path ^ offset];
            return t.kind == Kind::Free && t.stone_ground && t.height == height && !t.land_boulder && !t.coastal_base &&
                   !t.sea_level;
        };
        if (face(1, low) && face(2, low) && face(3, *high)) return low;
    }
    return high.value_or(0.f);
}

} // namespace emerald
