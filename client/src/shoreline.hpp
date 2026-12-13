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

    enum class Surface : uint8_t { Default, Water, Outcrop };

    Shoreline(const emerald::MapGrid& grid, const std::set<int>& surfable,
              const std::vector<Surface>& surfaces = {})
        : width(grid.width * Samples + 1), height(grid.height * Samples + 1), pixels(size_t(width) * height, 255) {
        auto surface = [&](int x, int y) {
            return surfaces.empty() ? Surface::Default : surfaces[y * grid.width + x];
        };
        auto water = [&](int x, int y) {
            if (!grid.defined(x, y)) return false;
            auto kind = surface(x, y);
            return kind == Surface::Water || (kind == Surface::Default && surfable.contains(grid.behavior_at(x, y)));
        };
        // Stamp only land touching water. Undefined cells beyond the map
        // buffer must not create artificial coastlines on the open sea.
        for (int y = 0; y < grid.height; ++y)
            for (int x = 0; x < grid.width; ++x) {
                if (!grid.defined(x, y) || water(x, y)) continue;
                if (water(x - 1, y) || water(x + 1, y) || water(x, y - 1) || water(x, y + 1))
                    stamp(x * Samples, y * Samples, surface(x, y) == Surface::Outcrop);
            }
    }

private:
    void stamp(int x, int y, bool rounded) {
        constexpr int radius = Reach * Samples;
        // Round the foam around the exposed corners of a tapering outcrop.
        const int inset = rounded ? Samples / 4 : 0;
        // Distance to the nearest point on the land square, including its
        // corners. Taking the minimum joins banks across tile boundaries.
        for (int j = std::max(0, y - radius); j <= std::min(height - 1, y + Samples + radius); ++j) {
            int dy = j - std::clamp(j, y + inset, y + Samples - inset);
            for (int i = std::max(0, x - radius); i <= std::min(width - 1, x + Samples + radius); ++i) {
                int dx = i - std::clamp(i, x + inset, x + Samples - inset);
                int d2 = dx * dx + dy * dy;
                float distance = std::max(0.f, std::sqrt(float(d2)) - inset);
                if (distance >= radius) continue;
                auto& p = pixels[size_t(j) * width + i];
                p = std::min(p, static_cast<uint8_t>(std::lround(distance * 255 / radius)));
            }
        }
    }
};

}  // namespace gba3d
