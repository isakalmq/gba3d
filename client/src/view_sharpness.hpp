// How sharp the 3D view is drawn: its pixels per UI pixel, in each direction. No Godot.
//
// On a phone the UI is laid out in CSS pixels, each 2-3 of the screen's (docs/web.md). The 3D
// view needn't be: `full` is the screen's own resolution, but its cost grows with the square
// (9 times the pixels at 3x), so the view starts at 2x at most and the player can change it.
#pragma once

#include <algorithm>
#include <cmath>
#include <string>

namespace gba3d::sharpness {

/// What a view starts at on a screen with `full` pixels per UI pixel.
inline float initial(float full) { return std::clamp(full, 1.f, 2.f); }

/// A kept choice on this screen, which may be another one (or a zoomed page).
inline float fit(float value, float full) {
    return std::isfinite(value) ? std::clamp(value, 1.f, std::max(1.f, full)) : initial(full);
}

/// The choice after `value`: 1x, 2x, full, and round again. Always 1 where there is no choice.
inline float next(float value, float full) {
    constexpr float Same = 0.05f;   // steps closer than this look alike
    for (float step : {2.f, full})
        if (step > value + Same && step <= full) return step;
    return 1.f;
}

/// "1x", "2x", "2.6x".
inline std::string label(float value) {
    int tenths = static_cast<int>(std::lround(value * 10));
    std::string s = std::to_string(tenths / 10);
    if (tenths % 10) s += "." + std::to_string(tenths % 10);
    return s + "x";
}

}  // namespace gba3d::sharpness
