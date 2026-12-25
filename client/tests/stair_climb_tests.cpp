// Stepping up a flight of stairs (stair_climb.hpp): no Godot, no ROM.
#include "doctest/doctest.h"
#include "stair_climb.hpp"

using gba3d::climbed;

TEST_CASE("people step up a flight at its risers") {
    const std::vector<float> none, flight{0.35f, 0.85f};
    // no stairs: the plain line
    CHECK(climbed(0.3f, none, none) == doctest::Approx(0.3f));
    // always from the one tile's height to the other's, and never down on the way up
    for (const auto& [south, north] : {std::pair{none, flight}, std::pair{flight, none}, std::pair{flight, flight}}) {
        CHECK(climbed(0, south, north) == doctest::Approx(0.f));
        CHECK(climbed(1, south, north) == doctest::Approx(1.f));
        for (float t = 0; t < 1; t += 0.05f) CHECK(climbed(t + 0.05f, south, north) >= climbed(t, south, north));
    }
    // up on the step before its riser, wherever it stands
    CHECK(climbed(0.85f, none, flight) == doctest::Approx(1.f));
    CHECK(climbed(0.4f, none, flight) == doctest::Approx(0.f));
    CHECK(climbed(0.35f, flight, none) == doctest::Approx(1.f));
    // two flights in a row: half of the way at the upper one's first riser
    CHECK(climbed(0.42f, flight, flight) == doctest::Approx(0.5f));
}
