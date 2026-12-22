// The ribs of a layered cliff (TerrainStyle::Shape::Strata): how far each stands out of the
// wall, by where it lies in the world.
#pragma once

#include <algorithm>
#include <cmath>

#include "terrain_math.hpp"

namespace emerald {

// Whole ribs per tile keep the flat recess continuous at tile boundaries.
inline int ribs_per_tile(const TerrainStyle& st) { return std::max(1, static_cast<int>(std::round(st.detail / 2.5f))); }

// The full-height core and the wider part share one flat front. Their
// slanted sides each occupy one grid interval, with a recess at each end.
struct Rib {
    static constexpr int Steps = 12;
    struct Span {
        int left, right;
        float projection(float u) const { return clamp01(std::min(u - left, right - u)); }
    };
    int id;
    Span wide, core;
    float extent, end;
    bool diagonal = false;

    Rib(int rib_id, int row) : id(rib_id) {
        // Both neighbours give space to the same gap. Local peaks
        // separate clusters without putting two large gaps around a rib.
        auto margin = [&](int edge) {
            float value = lattice(edge, row, 17);
            float adjacent = std::max(lattice(edge - 1, row, 17), lattice(edge + 1, row, 17));
            if (value <= adjacent) return value > 0 ? 2 : 1;
            return value - adjacent > 0.65f ? 5 : 3;
        };
        wide.left = margin(id);
        int right = margin(id + 1);
        // Reserve two ramps and at least four columns of flat front.
        if (wide.left + right > Steps - 6) {
            if (wide.left > right) --wide.left;
            else --right;
        }
        wide.right = Steps - right;
        core = wide;
        extent = lattice(id, row, 19);
        end = 0.5f + 0.17f * lattice(id, row, 23);
        if (std::abs(extent) > 0.86f) {
            core = {0, 0};  // occasional short ridge
        } else if (std::abs(extent) > 0.32f) {
            // Shorten just one side, leaving at least two flat intervals.
            float side = lattice(id, row, 29);
            int width = std::min(wide.right - wide.left - 4, 2 + static_cast<int>(std::round(2 * std::abs(side))));
            if (side > 0) core.left += width;
            else core.right -= width;
            diagonal = lattice(id, row, 31) < 0;
        }
    }
    // Slide the two corners of one flank together. Redistribute the
    // samples on the front and recess so neither the opposite flank
    // nor the tile boundary moves.
    float diagonal_offset(float u, float height) const {
        float across = clamp01((u - wide.left - 1) / (wide.right - wide.left - 2));
        float left = (core.left - wide.left) * clamp01(u / wide.left);
        float right = (core.right - wide.right) * clamp01((Steps - u) / (Steps - wide.right));
        return lerp(left, right, across) * (extent > 0 ? 1 - height : height);
    }

    float projection(float u, float height) const {
        float distance = extent > 0 ? height - end : end - height;
        return lerp(core.projection(u), wide.projection(u), clamp01(0.5f + distance / 0.24f));
    }
};

} // namespace emerald
