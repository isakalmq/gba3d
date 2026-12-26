// How big the client's versions of the game's windows are drawn on a stage of a given size
// (GameWindow::measure). No Godot.
#pragma once

#include <algorithm>

namespace gba3d::window_layout {

/// From a window's frame to its text, above and below, in multiples of the text's size.
constexpr float TextPad = 0.5f;
/// From the stage's top or bottom to a window, in multiples of GameWindow::margin().
constexpr float EdgeMargin = 0.8f;
/// Between two windows above each other, in multiples of a line: room for the upper one's shadow.
constexpr float StackGap = 0.4f;

/// What a window's height is made of besides its lines of text.
struct Measures {
    float margin = 0;   // from the stage's side to a window (GameWindow::margin)
    float line = 1;     // the height of a line, in multiples of the text's size
    float menu_frame = 0, dialogue_frame = 0;   // a frame's top (or bottom) edge, in multiples of a line
};

/// A window with `lines` of text, in multiples of the text's size.
inline float window_height(int lines, float frame, float line) { return (lines + 2 * frame) * line + 2 * TextPad; }

/// The text's size on a stage `width` by `height`: it follows the height, and stays readable,
/// but gives way where the game's windows would no longer fit as they do on the GBA. All in
/// UI pixels; heights and widths of windows are in multiples of the text's size.
inline float font_size(float width, float height, const Measures& m) {
    // the tallest stack: the save window (five lines) over the dialogue box (two); the start
    // menu's eight lines are lower
    float stack =
        window_height(5, m.menu_frame, m.line) + StackGap * m.line + window_height(2, m.dialogue_frame, m.line);
    // the widest: the dialogue box, a line of 20 (99 of 100 of Emerald's lines are shorter;
    // DialogueBox shrinks the text of the rest) with its frame, padding and margins
    constexpr float WidestBox = 23.f;
    float wanted = std::clamp(height * 0.042f, 17.f, 30.f);
    return std::max(8.f, std::min({wanted, (height - 2 * EdgeMargin * m.margin) / stack, width / WidestBox}));
}

}  // namespace gba3d::window_layout
