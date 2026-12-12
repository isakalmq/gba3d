#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <set>
#include <vector>

#include "map_grid.hpp"

namespace gba3d {

/// Visual distance to land, in the widened grid's buffer coordinates. Samples
/// lie on tile boundaries so a one-tile channel has two distinct banks.
struct Shoreline {
    static constexpr int Samples = 4;
    static constexpr int Reach = 3;   // tiles until fully deep
    int width, height;
    std::vector<uint8_t> pixels;

    Shoreline(const emerald::MapGrid& grid, const std::set<int>& surfable)
        : width(grid.width * Samples + 1), height(grid.height * Samples + 1), pixels(size_t(width) * height, 255) {
        auto water = [&](int x, int y) { return grid.defined(x, y) && surfable.contains(grid.behavior_at(x, y)); };
        // Stamp only land touching water. Undefined cells beyond the map
        // buffer must not create artificial coastlines on the open sea.
        for (int y = 0; y < grid.height; ++y)
            for (int x = 0; x < grid.width; ++x) {
                if (!grid.defined(x, y) || water(x, y)) continue;
                if (water(x - 1, y) || water(x + 1, y) || water(x, y - 1) || water(x, y + 1))
                    stamp(x * Samples, y * Samples);
            }
    }

private:
    void stamp(int x, int y) {
        constexpr int radius = Reach * Samples;
        // Distance to the nearest point on the land square, including its
        // corners. Taking the minimum joins banks across tile boundaries.
        for (int j = std::max(0, y - radius); j <= std::min(height - 1, y + Samples + radius); ++j) {
            int dy = j - std::clamp(j, y, y + Samples);
            for (int i = std::max(0, x - radius); i <= std::min(width - 1, x + Samples + radius); ++i) {
                int dx = i - std::clamp(i, x, x + Samples);
                int d2 = dx * dx + dy * dy;
                if (d2 >= radius * radius) continue;
                auto& p = pixels[size_t(j) * width + i];
                p = std::min(p, static_cast<uint8_t>(std::lround(std::sqrt(d2) * 255 / radius)));
            }
        }
    }
};

}  // namespace gba3d
