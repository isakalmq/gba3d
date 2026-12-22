// The 3D view's sharpness choices (view_sharpness.hpp): no Godot, no ROM.
#include <cmath>

#include "doctest/doctest.h"
#include "view_sharpness.hpp"

namespace sharpness = gba3d::sharpness;

TEST_CASE("the 3D view starts at the screen's sharpness, 2x at most") {
    CHECK(sharpness::initial(1.f) == 1.f);
    CHECK(sharpness::initial(1.5f) == 1.5f);
    CHECK(sharpness::initial(2.625f) == 2.f);
    CHECK(sharpness::initial(3.f) == 2.f);
}

TEST_CASE("the choices go round: 1x, 2x, full") {
    CHECK(sharpness::next(2.f, 3.f) == 3.f);
    CHECK(sharpness::next(3.f, 3.f) == 1.f);
    CHECK(sharpness::next(1.f, 3.f) == 2.f);
    // a 2x screen has two, one between 1x and 2x its own, a plain one none
    CHECK(sharpness::next(1.f, 2.f) == 2.f);
    CHECK(sharpness::next(2.f, 2.f) == 1.f);
    CHECK(sharpness::next(1.f, 1.5f) == 1.5f);
    CHECK(sharpness::next(1.5f, 1.5f) == 1.f);
    CHECK(sharpness::next(1.f, 1.f) == 1.f);
}

TEST_CASE("a kept choice fits the screen it is read on") {
    CHECK(sharpness::fit(3.f, 2.f) == 2.f);
    CHECK(sharpness::fit(1.f, 3.f) == 1.f);
    CHECK(sharpness::fit(0.f, 3.f) == 1.f);
    CHECK(sharpness::fit(2.f, 1.f) == 1.f);
    CHECK(sharpness::fit(NAN, 3.f) == 2.f);
}

TEST_CASE("a sharpness reads as the button shows it") {
    CHECK(sharpness::label(1.f) == "1x");
    CHECK(sharpness::label(2.f) == "2x");
    CHECK(sharpness::label(2.625f) == "2.6x");
}
