// The small vector, blend and noise functions the terrain mesh is shaped with.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>

#include "heights.hpp"

namespace emerald {

struct V3 {
    float x = 0, y = 0, z = 0;
    V3 operator+(V3 o) const { return {x + o.x, y + o.y, z + o.z}; }
    V3 operator-(V3 o) const { return {x - o.x, y - o.y, z - o.z}; }
    V3 operator*(float k) const { return {x * k, y * k, z * k}; }
};
inline V3 cross(V3 a, V3 b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
inline float length(V3 a) { return std::sqrt(a.x * a.x + a.y * a.y + a.z * a.z); }

inline float clamp01(float t) { return std::clamp(t, 0.f, 1.f); }
inline float smoothstep(float a, float b, float t) {
    t = clamp01((t - a) / (b - a));
    return t * t * (3 - 2 * t);
}
inline float lerp(float a, float b, float t) { return a + (b - a) * t; }
inline Colour mix(Colour a, Colour b, float t) { return {lerp(a.r, b.r, t), lerp(a.g, b.g, t), lerp(a.b, b.b, t)}; }
inline Colour scale(Colour a, float k) { return {a.r * k, a.g * k, a.b * k}; }

// -- value noise: smooth, in [-1, 1], the same everywhere for the same point ---------------

inline float lattice(int x, int y, int z) {
    uint32_t h = static_cast<uint32_t>(x) * 374761393u + static_cast<uint32_t>(y) * 668265263u +
                 static_cast<uint32_t>(z) * 2147483647u;
    h = (h ^ (h >> 13)) * 1274126177u;
    h ^= h >> 16;
    return (h & 0xFFFF) / 32767.5f - 1.f;
}

inline float noise(float x, float y, float z) {
    int ix = static_cast<int>(std::floor(x)), iy = static_cast<int>(std::floor(y)),
        iz = static_cast<int>(std::floor(z));
    float fx = x - ix, fy = y - iy, fz = z - iz;
    auto fade = [](float t) { return t * t * t * (t * (t * 6 - 15) + 10); };
    float u = fade(fx), v = fade(fy), w = fade(fz);
    float c[2][2][2];
    for (int k = 0; k < 2; k++)
        for (int j = 0; j < 2; j++)
            for (int i = 0; i < 2; i++) c[k][j][i] = lattice(ix + i, iy + j, iz + k);
    auto l2 = [&](int k) { return lerp(lerp(c[k][0][0], c[k][0][1], u), lerp(c[k][1][0], c[k][1][1], u), v); };
    return lerp(l2(0), l2(1), w);
}

} // namespace emerald
