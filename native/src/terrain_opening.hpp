// What is cut into a cliff's face for a secret base: a niche, or the burrow it becomes with a base in it.
// The hole's outline lies on the face itself, and everything inside is behind it.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace emerald {

enum class Opening : uint8_t {
    None,
    Niche,   // a square cut in the rock, half a tile wide, with a smaller, dark hole in its level back
    Burrow,  // a wide, rough hole from the ground up, with a level floor
};

/// One ring of the opening, from the face inwards: how large the outline is by then, how deep it lies and
/// how dark it is (0-1).
struct OpeningStep {
    float size, depth, dark;
    bool sharp = false;  // the rock turns a sharp edge here
};

/// A point of an opening's outline: how far across the tile from its middle, and how high up the face from
/// its foot (0) to its top (1).
struct OpeningPoint {
    float across, up;
};

/// How far an opening reaches from the middle of its tile, across and along the face.
struct OpeningReach {
    float across, along;
};

inline OpeningReach opening_reach(Opening kind) {
    return kind == Opening::Niche ? OpeningReach{0.27f, 0.25f} : OpeningReach{0.46f, 0.5f};
}

/// The point of the face that an opening narrows towards further in: a niche its middle, a burrow the middle
/// of its floor, which stays level.
inline OpeningPoint opening_centre(Opening kind) { return {0, kind == Opening::Niche ? 0.52f : 0.f}; }

/// How far the rock along a burrow's rim is broken away (-1 to 1), at `at` of the way round: chips with
/// corners, a few to each side, so that no two stretches are alike.
inline float broken_rock(float at, float chips) {
    auto chip = [](float i) {
        const float s = std::sin(i * 12.9898f + 4.1f) * 43758.547f;
        return 2 * (s - std::floor(s)) - 1;
    };
    const float i = std::floor(at * chips);
    return std::lerp(chip(i), chip(std::fmod(i + 1, chips)), at * chips - i);
}

/// Point t (0-1) of side `side` (north, east, south, west) of the outline, clockwise.
inline OpeningPoint opening_outline(Opening kind, int side, float t) {
    const auto [across, along] = opening_reach(kind);
    if (kind == Opening::Niche) {
        const float s = 2 * t - 1;
        const OpeningPoint square[] = {{s, 1}, {1, -s}, {-s, -1}, {-1, s}};
        return {across * square[side].across, opening_centre(kind).up + along * square[side].up};
    }
    // A low arch: its roof an oval, its walls almost upright.
    constexpr float Widest = 0.46f, Top = 0.82f, Foot = 0.97f;
    const float at = (static_cast<float>(side) + t) / 4;
    const float broken = std::min(0.15f * broken_rock(at, 29) + 0.13f * broken_rock(at, 12) - 0.07f, 0.f);
    if (side == 2) return {across * Foot * (1 - 2 * t), 0.012f + 0.02f * std::abs(broken_rock(t, 7)) * 4 * t * (1 - t)};
    const float down = side == 0 ? 0 : 2 * (side == 1 ? t : 1 - t) - 1;  // past the widest: how far to the foot
    if (down > 0) {
        const float x = across * std::lerp(1.f, Foot, down * down) * (1 + broken);
        return {side == 1 ? x : -x, std::lerp(Widest, 0.012f, down)};
    }
    const float angle = 0.785398f * (side == 0 ? 3 - 2 * t : side == 1 ? 1 - 2 * t : 5 - 2 * t);
    const float x = std::cos(angle), y = std::sin(angle);
    return {across * (1 + broken) * std::copysign(std::pow(std::abs(x), 0.8f), x),
            Widest + (Top - Widest) * (1 + 1.4f * broken) * std::pow(std::max(y, 0.f), 0.85f)};
}

inline const std::vector<OpeningStep>& opening_steps(Opening kind) {
    static const std::vector<OpeningStep> niche = {
        {1.f, 0.f, 0.f, true},       {0.97f, 0.02f, 0.f, true},  {0.89f, 0.16f, 0.12f, true},
        {0.57f, 0.16f, 0.06f, true}, {0.54f, 0.18f, 0.3f, true}, {0.52f, 0.28f, 1.f},
    };
    static const std::vector<OpeningStep> burrow = {{1.f, 0.f, 0.f},     {0.93f, 0.05f, 0.12f}, {0.86f, 0.12f, 0.3f},
                                                    {0.8f, 0.22f, 0.6f}, {0.74f, 0.34f, 0.9f},  {0.67f, 0.48f, 1.f}};
    return kind == Opening::Niche ? niche : burrow;
}

/// Closes a tile's surface round an opening. `face(u, v, near)` adds a point of the face, `near` the share of
/// the way from the tile's edge to the hole, the edge's own points first. `uv(point)` finds where on the tile
/// a point of the outline lies, and `inside(point, depth, dark)` adds one in the hole. n: quads along a side
/// of the tile.
template <class Face, class Uv, class Inside, class Triangle>
void opening_patch(Opening kind, int n, Face face, Uv uv, Inside inside, Triangle triangle) {
    constexpr int Fine = 4; // the outline's points to each of the tile's edge
    constexpr int Rings = 5; // of the face between the tile's edge and the hole
    const int count = 4 * n * Fine;
    std::vector<uint32_t> border(4 * n), previous(count), next(count);
    std::vector<OpeningPoint> outline(count);
    std::vector<std::pair<float, float>> from(count), to(count);
    for (int i = 0; i < count; ++i) {
        const float t = static_cast<float>(i % (n * Fine)) / static_cast<float>(n * Fine);
        const int side = i / (n * Fine);
        const std::pair<float, float> sides[] = {{t, 0.f}, {1.f, t}, {1 - t, 1.f}, {0.f, 1 - t}};
        from[i] = sides[side];
        outline[i] = opening_outline(kind, side, t);
        to[i] = uv(outline[i]);
    }
    // The tiles beside it have as many points along the edge as any other. The finer ones start inside it.
    for (int i = 0; i < 4 * n; ++i) border[i] = face(from[i * Fine].first, from[i * Fine].second, 0.f);
    constexpr float In = 0.01f;
    for (int i = 0; i < count; ++i)
        previous[i] = face(std::lerp(from[i].first, 0.5f, In), std::lerp(from[i].second, 0.5f, In), 0.f);
    for (int i = 0; i < 4 * n; ++i) {
        for (int f = 0; f < Fine; ++f)
            triangle(border[i], previous[(i * Fine + f + 1) % count], previous[i * Fine + f]);
        triangle(border[i], border[(i + 1) % (4 * n)], previous[(i + 1) * Fine % count]);
    }
    auto close = [&] {
        for (int i = 0; i < count; ++i) {
            const int j = (i + 1) % count;
            triangle(previous[i], previous[j], next[j]);
            triangle(previous[i], next[j], next[i]);
        }
        previous.swap(next);
    };
    for (int r = 1; r < Rings; ++r) {
        const float k = static_cast<float>(r) / Rings;
        for (int i = 0; i < count; ++i)
            next[i] = face(std::lerp(from[i].first, to[i].first, k), std::lerp(from[i].second, to[i].second, k), k);
        close();
    }
    const OpeningPoint centre = opening_centre(kind);
    for (const auto& step : opening_steps(kind)) {
        auto ring = [&](std::vector<uint32_t>& to_ring) {
            for (int i = 0; i < count; ++i)
                to_ring[i] =
                    inside(OpeningPoint{step.size * outline[i].across, std::lerp(centre.up, outline[i].up, step.size)},
                           step.depth, step.dark);
        };
        ring(next);
        close();
        if (step.sharp) ring(previous);
        if (kind != Opening::Burrow) continue;
        // The rim is the roughest: the rock evens out further in.
        for (int pass = 0; pass < 2; ++pass) {
            const auto rough = outline;
            for (int i = 0; i < count; ++i) {
                const auto &a = rough[(i + count - 1) % count], &b = rough[(i + 1) % count];
                outline[i] = {(a.across + b.across) / 2, (a.up + b.up) / 2};
            }
        }
    }
    const auto end = inside({0, std::max(centre.up, 0.2f)}, opening_steps(kind).back().depth, 1.f);
    for (int i = 0; i < count; ++i) triangle(previous[i], previous[(i + 1) % count], end);
}

/// How much of the rock's relief is left at a point `across` and `along` from the middle of a tile with an
/// opening, which may be on the next tile: the face lies smooth round the opening.
inline float opening_relief(Opening kind, float across, float along) {
    const auto reach = opening_reach(kind);
    const float x = std::max(std::abs(across) - reach.across, 0.f), y = std::max(std::abs(along) - reach.along, 0.f);
    const float t = std::clamp((std::hypot(x, y) - 0.05f) / 0.45f, 0.f, 1.f);
    return t * t * (3 - 2 * t);
}

} // namespace emerald
