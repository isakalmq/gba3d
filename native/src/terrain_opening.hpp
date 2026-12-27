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
    Niche,   // a square panel sunk into the rock, with a smaller, deeper hole in its middle
    Burrow,  // a low, round way in, level with the ground in front
};

/// One step into the opening: how large its outline is by then, how deep it lies and how dark it is (0-1).
struct OpeningStep {
    float size, depth, dark;
    bool sharp = false;  // the rock turns a sharp edge here
};

/// Point t (0-1) of side `side` (north, east, south, west) of an opening's outline, clockwise: how far
/// across the tile from its middle, and how high up the face from its foot (0) to its top (1).
struct OpeningPoint {
    float across, up;
};

inline OpeningPoint opening_outline(Opening kind, int side, float t) {
    if (kind == Opening::Niche) {
        constexpr float Half = 0.27f, Middle = 0.52f, Tall = 0.24f;
        const float along = 2 * t - 1;
        const OpeningPoint square[] = {{along, 1}, {1, -along}, {-along, -1}, {-1, along}};
        return {Half * square[side].across, Middle + Tall * square[side].up};
    }
    // Two sides that lean in to a round arch over a level floor.
    constexpr float Half = 0.32f, Shoulder = 0.36f, Top = 0.68f;
    if (side == 0) {
        const float a = 3.141593f * (1 - t);
        return {Half * std::cos(a), Shoulder + (Top - Shoulder) * std::pow(std::max(std::sin(a), 0.f), 0.8f)};
    }
    if (side == 2) return {Half * (1 - 2 * t), 0};
    return {side == 1 ? Half : -Half, Shoulder * (side == 1 ? 1 - t : t)};
}

inline const std::vector<OpeningStep>& opening_steps(Opening kind) {
    static const std::vector<OpeningStep> niche = {
        {0.95f, 0.03f, 0.05f},       {0.90f, 0.13f, 0.30f, true}, {0.60f, 0.13f, 0.f},
        {0.55f, 0.17f, 0.55f, true}, {0.51f, 0.40f, 1.f},
    };
    static const std::vector<OpeningStep> burrow = {
        {0.95f, 0.05f, 0.18f}, {0.90f, 0.14f, 0.45f}, {0.84f, 0.28f, 0.80f}, {0.76f, 0.46f, 1.f}};
    return kind == Opening::Niche ? niche : burrow;
}

/// Closes a tile's surface round an opening. `edge(u, v)` adds a point of the tile's edge and `face(u, v)`
/// one of the face inside it, `uv(point)` finds where on the tile a point of the outline lies, and
/// `inside(point, depth, dark)` adds one in the hole. n: quads along a side.
template <class Edge, class Face, class Uv, class Inside, class Triangle>
void opening_patch(Opening kind, int n, Edge edge, Face face, Uv uv, Inside inside, Triangle triangle) {
    const int count = 4 * n;
    std::vector<uint32_t> previous(count), next(count);
    std::vector<OpeningPoint> outline(count);
    std::vector<std::pair<float, float>> from(count), to(count);
    for (int i = 0; i < count; ++i) {
        const float t = static_cast<float>(i % n) / n;
        const int side = i / n;
        const std::pair<float, float> sides[] = {{t, 0.f}, {1.f, t}, {1 - t, 1.f}, {0.f, 1 - t}};
        from[i] = sides[side];
        previous[i] = edge(from[i].first, from[i].second);
        outline[i] = opening_outline(kind, side, t);
        to[i] = uv(outline[i]);
    }
    auto close = [&] {
        for (int i = 0; i < count; ++i) {
            const int j = (i + 1) % count;
            triangle(previous[i], previous[j], next[j]);
            triangle(previous[i], next[j], next[i]);
        }
        previous.swap(next);
    };
    constexpr int Rings = 3;  // of the face between the tile's edge and the hole
    for (int r = 1; r < Rings; ++r) {
        const float k = static_cast<float>(r) / Rings;
        for (int i = 0; i < count; ++i)
            next[i] = face(std::lerp(from[i].first, to[i].first, k), std::lerp(from[i].second, to[i].second, k));
        close();
    }
    for (int i = 0; i < count; ++i) next[i] = inside(outline[i], 0.f, 0.f);
    close();
    // The hole narrows to the middle, and a burrow to the floor's.
    const OpeningPoint middle{0, kind == Opening::Niche ? 0.52f : 0.f};
    auto at = [&](int i, float size) {
        return OpeningPoint{std::lerp(middle.across, outline[i].across, size),
                            std::lerp(middle.up, outline[i].up, size)};
    };
    for (const auto& step : opening_steps(kind)) {
        for (int i = 0; i < count; ++i) next[i] = inside(at(i, step.size), step.depth, step.dark);
        close();
        if (!step.sharp) continue;
        for (int i = 0; i < count; ++i) previous[i] = inside(at(i, step.size), step.depth, step.dark);
    }
    const auto& last = opening_steps(kind).back();
    const auto end = inside({0, middle.up + (kind == Opening::Niche ? 0 : 0.3f)}, last.depth, 1.f);
    for (int i = 0; i < count; ++i) triangle(previous[i], previous[(i + 1) % count], end);
}

}  // namespace emerald
