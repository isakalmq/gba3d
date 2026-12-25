// How big the client's versions of the game's windows are drawn on a stage of a given size
// (GameWindow::measure). No Godot.
#pragma once

#include <algorithm>

namespace gba3d::window_layout {

/// The text's size on a stage `width` by `height`: it follows the height, and stays readable,
/// but gives way where the game's windows would no longer fit as they do on the GBA. All in
/// UI pixels; heights and widths of windows are in multiples of the text's size.
inline float font_size(float width, float height) {
    // the tallest stack: the save window (five lines) over the dialogue box (two), with their
    // frames and margins; the start menu's eight lines are lower
    constexpr float TallestStack = 16.f;
    // the widest: the dialogue box, a line of 20 (99 of 100 of Emerald's lines are shorter;
    // DialogueBox shrinks the text of the rest) with its frame, padding and margins
    constexpr float WidestBox = 23.f;
    float wanted = std::clamp(height * 0.042f, 17.f, 30.f);
    return std::max(8.f, std::min({wanted, height / TallestStack, width / WidestBox}));
}

}  // namespace gba3d::window_layout
