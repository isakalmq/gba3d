#pragma once

#include "terrain_math.hpp"

namespace emerald {

// Distance to the joint between two neighbouring stone columns. Shear the
// survey plane with height so the same joint leans across connected walls.
// The difference of squared distances is planar between changes of neighbour.
inline float rock_joint(V3 p, float frequency) {
    const float u = (0.91f * p.x + 0.41f * p.z + 0.16f * p.y) * frequency;
    const float v = (0.91f * p.z - 0.41f * p.x - 0.09f * p.y) * frequency;
    const int x = static_cast<int>(std::floor(u)), z = static_cast<int>(std::floor(v));
    float first = 10, second = 10;
    for (int j = z - 1; j <= z + 1; ++j)
        for (int i = x - 1; i <= x + 1; ++i) {
            const float dx = u - i - 0.5f - 0.29f * lattice(i, 39, j);
            const float dz = v - j - 0.5f - 0.29f * lattice(i, 71, j);
            const float d = dx * dx + dz * dz;
            second = std::min(second, std::max(first, d));
            first = std::min(first, d);
        }
    return second - first;
}

// An inclined resistant bed projects above a recessed, softer course.
// The envelope breaks up long runs and the relief strength pins the rim.
inline float rock_shelf(V3 p) {
    float seam = noise(p.x * .62f, 13, p.z * .62f);
    float h = p.y + .18f * seam;
    float phase = h - std::floor(h);
    float ledge = smoothstep(.35f, .62f, phase) - smoothstep(.72f, 1.f, phase);
    float hollow = smoothstep(0, .27f, phase) - smoothstep(.33f, .56f, phase);
    return (.54f * ledge - .71f * hollow) * smoothstep(-.52f, .45f, seam);
}

inline float creased_bed(V3 p, float f) { return 0.42f * noise(p.x * f, p.y, p.z * f) + rock_shelf(p); }

// Cut an inclined cap and two unequal shoulders off an offset peak.
// All cuts meet the original footprint at zero, even on a shared edge.
inline float cut_peak(float radius, float cut, V3 p, V3 lean) {
    // Change the breadth of the top independently of the steepest flank.
    const float x = p.x * lean.x * 5, z = p.z * lean.z * 5;
    const float side = clamp01(1 - radius);
    const float cap = 0.92f + 0.08f * cut + 0.15f * x - 0.24f * z;
    const float shoulder = 1.15f - (0.67f + cut * 0.22f) * radius - std::abs(0.30f * x + 0.18f * z);
    const float flank = side * (1.84f + 0.42f * cut + 0.49f * (x + z));
    return clamp01(std::min({cap, shoulder, flank}));
}

}  // namespace emerald
