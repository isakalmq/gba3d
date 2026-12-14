#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <set>
#include <vector>

#include "map_grid.hpp"
#include "terrain.hpp"

namespace gba3d {

/// Visual distance to land, in the widened grid's buffer coordinates. Samples
/// lie on tile boundaries so a one-tile channel has two distinct banks.
struct Shoreline {
    static constexpr int Samples = 8;
    static constexpr int Reach = 3;   // tiles until fully deep
    int width, height;
    // RG8: geometric distance for foam, effective depth for water colour.
    std::vector<uint8_t> pixels;

    enum class Surface : uint8_t { Default, Water, Cliff, Outcrop };

    Shoreline(const emerald::MapGrid& grid, const std::set<int>& surfable,
              const std::vector<Surface>& surfaces = {},
              const std::vector<emerald::Waterline>& lines = {})
        : width(grid.width * Samples + 1), height(grid.height * Samples + 1), pixels(size_t(width) * height * 2, 255) {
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
                if (!grid.defined(x, y) || water(x, y) || surface(x, y) == Surface::Outcrop) continue;
                if (water(x - 1, y) || water(x + 1, y) || water(x, y - 1) || water(x, y + 1))
                    stamp(x * Samples, y * Samples, surface(x, y));
            }
        for (const auto& line : lines) trace(line, grid.offset);
    }

private:
    // Only the first tile matters at a steep bank. Beyond it depth is
    // saturated and the foam, wash and glint masks have all faded out.
    void trace(const emerald::Waterline& line, int offset) {
        float x = (line.x0 + offset) * Samples, y = (line.z0 + offset) * Samples;
        float dx = (line.x1 - line.x0) * Samples, dy = (line.z1 - line.z0) * Samples;
        float length2 = dx * dx + dy * dy;
        if (length2 == 0) return;
        int left = std::max(0, int(std::floor(std::min(x, x + dx))) - Samples);
        int right = std::min(width - 1, int(std::ceil(std::max(x, x + dx))) + Samples);
        int top = std::max(0, int(std::floor(std::min(y, y + dy))) - Samples);
        int bottom = std::min(height - 1, int(std::ceil(std::max(y, y + dy))) + Samples);
        for (int j = top; j <= bottom; ++j)
            for (int i = left; i <= right; ++i) {
                float t = std::clamp(((i - x) * dx + (j - y) * dy) / length2, 0.f, 1.f);
                float u = i - x - t * dx, v = j - y - t * dy;
                float d2 = u * u + v * v;
                if (d2 <= Samples * Samples) sample(i, j, std::sqrt(d2) / Samples, true);
            }
    }

    void sample(int i, int j, float distance, bool steep) {
        auto k = 2 * (size_t(j) * width + i);
        auto encode = [](float tiles) {
            return static_cast<uint8_t>(std::lround(std::min(tiles / Reach, 1.f) * 255));
        };
        // A beach still wins where it meets a cliff. Only the colour falls
        // away faster at a steep bank, independently of the foam position.
        pixels[k] = std::min(pixels[k], encode(distance));
        pixels[k + 1] = std::min(pixels[k + 1], encode(steep ? 0.85f + 2.4f * distance : distance));
    }

    void stamp(int x, int y, Surface kind) {
        constexpr int radius = Reach * Samples;
        // Distance to the nearest point on the land square, including its
        // corners. Taking the minimum joins banks across tile boundaries.
        for (int j = std::max(0, y - radius); j <= std::min(height - 1, y + Samples + radius); ++j) {
            int dy = j - std::clamp(j, y, y + Samples);
            for (int i = std::max(0, x - radius); i <= std::min(width - 1, x + Samples + radius); ++i) {
                int dx = i - std::clamp(i, x, x + Samples);
                int d2 = dx * dx + dy * dy;
                float distance = std::sqrt(float(d2));
                if (distance >= radius) continue;
                sample(i, j, distance / Samples, kind == Surface::Cliff);
            }
        }
    }
};

}  // namespace gba3d
