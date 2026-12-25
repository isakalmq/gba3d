// The size of the client's windows on stages of different shapes (window_layout.hpp): no Godot, no ROM.
#include "doctest/doctest.h"
#include "window_layout.hpp"

using gba3d::window_layout::font_size;

TEST_CASE("window text follows a big stage's height") {
    CHECK(font_size(1280, 720) == doctest::Approx(30));
    CHECK(font_size(960, 640) == doctest::Approx(26.88));
    CHECK(font_size(540, 360) == doctest::Approx(17));
}

TEST_CASE("on a phone's stage the game's windows still fit above each other") {
    // a 393 x 852 phone's stage: a line is about 1.5 times the text's size
    float s = font_size(393, 213);
    CHECK(s < 17);
    float save = 5 * 1.5f * s + 2 * s, dialogue = 2 * 1.5f * s + 2 * s;
    CHECK(save + dialogue <= 213);
    CHECK(s >= 12);   // and can still be read
}

TEST_CASE("a narrow stage shrinks the text to the dialogue box's width") {
    CHECK(font_size(300, 700) == doctest::Approx(300 / 23.f));
}
