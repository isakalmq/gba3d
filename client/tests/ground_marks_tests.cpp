// How the views draw footprints, tire tracks and ripples (ground_marks.hpp): no Godot, no ROM.
#include "doctest/doctest.h"
#include "ground_marks.hpp"

using namespace emerald;
using gba3d::mark_draw;

namespace {

GroundMark track(MarkKind kind, int age) {
    GroundMark m;
    m.kind = kind;
    m.x = 3, m.y = 4;
    m.age = age, m.life = 57, m.fade_from = 41;
    return m;
}

}  // namespace

TEST_CASE("footprints stay until the game flickers them, then fade out") {
    auto m = track(MarkKind::Footprints, 10);
    m.dir = Dir::West;
    auto d = mark_draw(m, 0.5f);
    CHECK(d.opacity == 1.f);
    CHECK(d.at == gba3d::TileVec(3, 4));
    CHECK(d.shape == static_cast<int>(Dir::West));
    CHECK(mark_draw(track(MarkKind::Footprints, 41), 0).opacity == 1.f);
    CHECK(mark_draw(track(MarkKind::Footprints, 49), 0).opacity == doctest::Approx(0.5f));
    CHECK(mark_draw(track(MarkKind::Footprints, 57), 0).opacity == 0.f);
    // between snapshots it goes on fading
    CHECK(mark_draw(track(MarkKind::Footprints, 49), 0.5f).opacity <
          mark_draw(track(MarkKind::Footprints, 49), 0).opacity);
}

TEST_CASE("a tire track names the edges it joins") {
    auto m = track(MarkKind::TireTracks, 0);
    m.edge_a = Dir::South, m.edge_b = Dir::East;
    CHECK(mark_draw(m, 0).shape == (gba3d::EdgeSouth | gba3d::EdgeEast));
    m.edge_a = Dir::North, m.edge_b = Dir::South;
    CHECK(mark_draw(m, 0).shape == (gba3d::EdgeNorth | gba3d::EdgeSouth));
}

TEST_CASE("a ripple shows the game's picture on the tile of whoever made it") {
    GroundMark m;
    m.kind = MarkKind::Ripple;
    m.x = 4, m.y = 15.375f;   // at the surfer's feet, as the game places it
    m.life = m.fade_from = 79;
    m.age = 40, m.picture = 3, m.next_picture = 0, m.picture_age = 3, m.picture_frames = 9;
    auto d = mark_draw(m, 0);
    CHECK(d.at == gba3d::TileVec(4, 15));
    CHECK(d.shape == 3);
    CHECK(d.opacity == 1.f);
    CHECK(d.progress == doctest::Approx(40.f / 79));
    CHECK(d.next_shape == 0);
    CHECK(d.shape_blend == doctest::Approx(3.f / 9));
    CHECK(mark_draw(m, 0.9f).shape_blend == doctest::Approx(3.9f / 9));
}
