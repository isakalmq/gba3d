// The back of a northern lip. The game draws no rock there: the view from the south hides the
// far side of a cliff, so the higher floor just ends in a line. Left at that, the edge drops
// straight down and cuts sharp notches into the sloping faces beside it. So a narrow slope
// stands behind the lip, on the last strip of the lower tile to its north. The lip itself stays
// on the tile's edge, where the game draws it, and hides the slope from the game's view.
#pragma once

#include <algorithm>
#include <optional>

#include "terrain.hpp"
#include "terrain_far_corner.hpp"

namespace emerald {

/// Whether a wall that falls away to a side ends at tile (x, y), a lip on level ground. The game draws
/// the lip straight on under the wall, up to a corner between two lips (FarCorner) as well. Where the wall
/// turns along the lip instead, it has a corner tile.
inline bool wall_ends_at_lip(const TerrainInput& in, int x, int y) {
    using Surface = TerrainTile::Surface;
    const auto &t = in.at(x, y), &wall = in.at(x, y - 1);
    if (t.role != SurfaceRole::Lip || t.surface != Surface::Floor || t.pinned) return false;
    if ((wall.surface != Surface::Slope && wall.surface != Surface::Bank) || wall.role != SurfaceRole::Face ||
        wall.pinned || wall.height >= t.height)
        return false;
    auto level = [&](int i) {
        const auto& n = in.at(i, y);
        if (n.surface == Surface::Floor) return !n.pinned && n.height == t.height;
        const auto far = far_corner([&](int a, int b) -> const TerrainTile& { return in.at(a, b); }, i, y);
        return far.side && far.level == t.height;
    };
    return level(x - 1) && level(x + 1);
}

/// Whether tile (x, y) is a lip on level ground with lower ground, not a cliff's rock, north of it.
inline bool lip_over_ground(const TerrainInput& in, int x, int y) {
    const auto &t = in.at(x, y), &n = in.at(x, y - 1);
    return t.role == SurfaceRole::Lip && t.surface == TerrainTile::Surface::Floor && !t.pinned &&
           n.surface == TerrainTile::Surface::Slope && n.role == SurfaceRole::Ground && n.height < t.height;
}

struct NorthLip {
    /// How much of the lower tile the slope takes, from its southern edge.
    static constexpr float Run = 1 / 3.f;
    /// Over how much of the tile's width it ends where nothing carries it on.
    static constexpr float End = 0.4f;

    /// Whether tile (x, y) carries the slope behind the tile south of it, whose northern corners
    /// are at most `top` high.
    static bool behind(const TerrainInput& in, int x, int y, float top) {
        using Surface = TerrainTile::Surface;
        const auto &t = in.at(x, y), &s = in.at(x, y + 1);
        const bool open = (t.surface == Surface::Floor || t.surface == Surface::Water) && !t.pinned;
        const bool lip =
            (s.surface == Surface::Floor || s.surface == Surface::Slope || s.surface == Surface::Bank) && !s.pinned;
        return open && lip && top > t.height;
    }

    /// How far up the slope a point is, 0 to 1, for tile-local (u, v). `side(e)` says how the
    /// slope meets what is west (0) or east (1) of the tile: the share of the height there at
    /// v, or nullopt where it carries on.
    template <class Side>
    static float rise(float u, float v, Side side) {
        auto smooth = [](float t) {
            t = std::clamp(t, 0.f, 1.f);
            return t * t * (3 - 2 * t);
        };
        float up = smooth((v - (1 - Run)) / Run);
        if (auto s = side(0)) up = *s + (up - *s) * smooth(u / End);
        if (auto s = side(1)) up = *s + (up - *s) * smooth((1 - u) / End);
        return up;
    }
};

}  // namespace emerald
