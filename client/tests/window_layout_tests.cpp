// The size of the client's windows on stages of different shapes (window_layout.hpp): no Godot, no ROM.
#include <algorithm>
#include <utility>

#include "doctest/doctest.h"
#include "window_layout.hpp"

using namespace gba3d::window_layout;

namespace {
/// Nunito's lines, Emerald's thickest menu frame (8 of a line's 16 GBA pixels) and its dialogue
/// frame (3), on a stage `width` wide.
Measures measures(float width) {
    return {
        .margin = std::max(12.f, width * 0.03f), .line = 1.473f, .menu_frame = 8 / 16.f, .dialogue_frame = 3 / 16.f};
}
float size_on(float width, float height) { return font_size(width, height, measures(width)); }
}  // namespace

TEST_CASE("window text follows a big stage's height") {
    CHECK(size_on(1280, 720) == doctest::Approx(30));
    CHECK(size_on(960, 640) == doctest::Approx(26.88));
    CHECK(size_on(540, 360) == doctest::Approx(17));
}

TEST_CASE("on a phone's stage the save window ends above the dialogue box") {
    for (auto [w, h] : {std::pair{393.f, 212.f}, {375.f, 200.f}, {430.f, 240.f}, {360.f, 180.f}}) {
        CAPTURE(w);
        Measures m = measures(w);
        float s = font_size(w, h, m);
        float save_bottom = EdgeMargin * m.margin + s * window_height(5, m.menu_frame, m.line);
        float dialogue_top = h - EdgeMargin * m.margin - s * window_height(2, m.dialogue_frame, m.line);
        CHECK(dialogue_top - save_bottom >= doctest::Approx(StackGap * m.line * s));
    }
    CHECK(size_on(393, 212) >= 12);   // and can still be read
}

TEST_CASE("a narrow stage shrinks the text to the dialogue box's width") {
    CHECK(size_on(300, 700) == doctest::Approx(300 / 23.f));
}
