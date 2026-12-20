// A south-facing opening replaces one surface grid. Only its perimeter is
// sampled from the heightfield. Inside, the ceiling can overhang the floor.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace emerald {

// Move both copies of a shared edge together, tapering the displacement
// to zero at the corners and halfway across the neighbouring wall.
template <class Beside>
float cave_offset(int x, float u, float v, bool recess, Beside beside) {
    if (v == 0 || v == 1) return 0;
    float shift = 0.26f * (4 * v * (1 - v));
    if (recess) {
        if (u == 0 && beside(x - 1, 1)) return -shift;
        if (u == 1 && beside(x + 1, -1)) return shift;
    } else if ((u < 0.5f && beside(x, -1)) || (u > 0.5f && beside(x, 1))) {
        return shift * (1 - 2 * u);
    }
    return 0;
}

// Walk clockwise from the north-west corner, keeping each corner exactly once.
// Use the same parameter on the arch and the tile so the strips never twist.
template <class Boundary, class Interior, class Triangle>
void cave_patch(int n, bool west, bool east, Boundary boundary, Interior interior, Triangle triangle) {
    const int count = 4 * n;
    std::vector<uint32_t> previous(count), next(count);
    for (int i = 0; i < n; ++i) {
        float t = static_cast<float>(i) / n;
        float back = static_cast<float>(n - i) / n;
        previous[i] = boundary(t, 0.f);
        previous[n + i] = boundary(1.f, t);
        previous[2 * n + i] = boundary(back, 1.f);
        previous[3 * n + i] = boundary(0.f, back);
    }
    struct Bevel {
        float lift, reach, light;
    };
    constexpr float SpringHeight = 1.24f;  // where the sides meet the arch
    // A chipped brow, two tapering side walls and a flat threshold. Keep
    // the opening narrower on a side where the wall cannot give way.
    auto profile = [&](int side, float t, float depth, float shade, Bevel bevel) {
        float x, h;
        if (side == 0) {
            x = t - 0.5f;
            h = SpringHeight + 0.26f * (1 - 4 * x * x) + 0.035f * std::sin(t * 6.283185f);
        } else if (side == 2) {
            x = 0.5f - t;
            h = 0;
        } else {
            float rise = side == 1 ? 1 - t : t;
            h = SpringHeight * rise;
            x = (side == 1 ? 1.f : -1.f) * (0.5f + 0.16f * std::sin(3.141593f * rise));
        }
        float width = (x < 0 ? west : east) ? 1.f : 0.68f;
        float z = 0.36f - 0.37f * h;
        // Round the lip up and back into the cliff. The bevel runs across
        // the crown and fades into the existing jambs above shoulder height.
        float brow = std::clamp((h - 0.75f) / (SpringHeight - 0.75f), 0.f, 1.f);
        h += bevel.lift * brow;
        z += bevel.reach * brow;
        shade -= bevel.light * brow;
        return interior(x * width * (1 - 0.22f * depth), h * (1 - 0.54f * depth), z + depth * (-0.34f - z), shade);
    };
    // Share indices across strips. Fade out the actual cliff material with
    // depth, then close the dark end behind the player's standing position.
    auto ring = [&](float depth, float shade, Bevel bevel) {
        for (int i = 0; i < count; ++i) next[i] = profile(i / n, static_cast<float>(i % n) / n, depth, shade, bevel);
        for (int i = 0; i < count; ++i) {
            int j = (i + 1) % count;
            triangle(previous[i], previous[j], next[j]);
            triangle(previous[i], next[j], next[i]);
        }
        previous.swap(next);
    };
    // Turn the stone from the upper slope through a lit bevel to the
    // underside. Leave the deep tunnel and level floor unchanged.
    ring(0, 0.24f, {-0.03f, -0.11f, 0.16f});
    ring(0.10f, 0.38f, {0.21f, -0.025f, 0.24f});
    ring(0.25f, 0.58f, {0.17f, 0.025f, 0.18f});
    ring(0.6f, 0.86f, {});
    ring(1, 1, {});
    auto centre = interior(0.f, 0.5f, -0.34f, 1.f);
    for (int i = 0; i < count; ++i) triangle(previous[i], previous[(i + 1) % count], centre);
}

}  // namespace emerald
