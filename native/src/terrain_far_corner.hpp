// Corners of a cliff that look away from the view, with a lip on either side.
#pragma once

#include <algorithm>
#include <cmath>
#include <vector>

#include "terrain.hpp"

namespace emerald {

/// The corner of a cliff between two lips. Its face looks away from the view, so the game draws the
/// ground on top round into the tile, and the lip along it.
struct FarCorner {
    int side = 0;      // the side the tile falls away on: 1 the east, -1 the west, 0 it is no such corner
    float level = 0;   // of the ground on top

    /// How far a point is from the tile's corner in the ground on top. The rim, from one lip to the
    /// other, is a quarter circle around it: at 1.
    float out(float u, float v) const { return std::hypot(side > 0 ? u : 1 - u, 1 - v); }
    /// How far down the face, 0 to 1.
    float fall(float u, float v) const {
        const float t = std::clamp((out(u, v) - 1) / (std::sqrt(2.f) - 1), 0.f, 1.f);
        return t * t * (3 - 2 * t);
    }
};

/// Whether tile (x, y) is one. `at(x, y)` is a tile of the terrain.
template <class At>
FarCorner far_corner(At at, int x, int y) {
    using Surface = TerrainTile::Surface;
    const auto& t = at(x, y);
    if (t.role != SurfaceRole::Corner || t.pinned || (t.surface != Surface::Slope && t.surface != Surface::Bank))
        return {};
    for (int side : {1, -1}) {
        const float level = at(x - side, y + 1).height;
        auto top = [&](int i, int j) {
            const auto& n = at(i, j);
            return n.surface == Surface::Floor && !n.pinned && n.height == level;
        };
        auto below = [&](int i, int j) {
            const auto& n = at(i, j);
            return n.surface != Surface::None && n.height < level;
        };
        if (top(x - side, y + 1) && top(x - side, y) && top(x, y + 1) && below(x, y) && below(x, y - 1) &&
            below(x + side, y - 1) && below(x + side, y))
            return {side, level};
    }
    return {};
}

/// Those of a whole terrain.
class FarCorners {
    int width_, height_;
    std::vector<FarCorner> cells_;

public:
    explicit FarCorners(const TerrainInput& in) : width_(in.width), height_(in.height) {
        cells_.reserve(in.tiles.size());
        auto tile = [&](int x, int y) -> const TerrainTile& { return in.at(x, y); };
        for (int y = 0; y < height_; ++y)
            for (int x = 0; x < width_; ++x) cells_.push_back(far_corner(tile, x, y));
    }
    const FarCorner& at(int x, int y) const {
        static const FarCorner none;
        return x < 0 || y < 0 || x >= width_ || y >= height_ ? none : cells_[static_cast<size_t>(y) * width_ + x];
    }
};

}  // namespace emerald
