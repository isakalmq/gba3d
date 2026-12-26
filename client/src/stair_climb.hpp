// How people go up a flight of stairs (ObjectType::risers): they step up at each riser, instead
// of gliding up the line between the tiles' middles, through the edges of the steps.
#pragma once

#include <algorithm>
#include <cmath>
#include <vector>

namespace gba3d {

/// How much of the way up from one tile to the tile north of it someone has come, 0 to 1, a
/// fraction `t` of the way between their middles. `south` and `north` are the tiles' risers,
/// from each one's own south edge (none: not stairs). Nothing on the way: the plain line.
inline float climbed(float t, const std::vector<float>& south, const std::vector<float>& north) {
    // A step up is over before the riser, where the toes are, and starts this much earlier.
    constexpr float Over = 0.05f, Stride = 0.38f;
    float up = 0;
    int risers = 0;
    auto pass = [&](float at) {
        if (at < 0 || at > 1) return;   // before the one middle or past the other
        risers++;
        float end = std::max(at - Over, 0.01f), start = std::max(0.f, end - Stride);
        float s = std::clamp((t - start) / (end - start), 0.f, 1.f);
        up += s * s * (3 - 2 * s);
    };
    for (float r : south) pass(r - 0.5f);
    for (float r : north) pass(r + 0.5f);
    return risers == 0 ? t : up / static_cast<float>(risers);
}

}  // namespace gba3d
