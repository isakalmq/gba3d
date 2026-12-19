// The marks people leave behind them (Snapshot::marks: footprints, tire tracks, ripples) read
// from the real game, from the finished game's save (rom_states::finished()).
#include <cmath>
#include <memory>
#include <set>
#include <vector>

#include "doctest/doctest.h"
#include "rom.hpp"

using namespace emerald;
using namespace emerald::test;

namespace {

Pos pos(GameHost& host) {
    REQUIRE(host.s().player);
    return {host.s().player->x, host.s().player->y};
}

/// The marks of a kind on a tile (map coordinates).
std::vector<GroundMark> marks_at(const Snapshot& s, MarkKind kind, int x, int y) {
    std::vector<GroundMark> out;
    for (auto& m : s.marks)
        if (m.kind == kind && std::lround(m.x) == x && std::lround(m.y) == y) out.push_back(m);
    return out;
}

/// Hold a direction until the player has stepped onto the next tile, and the frames on the way.
std::vector<std::shared_ptr<const Snapshot>> step_to_next_tile(GameHost& host, uint32_t key) {
    Pos from = pos(host);
    std::vector<std::shared_ptr<const Snapshot>> seen;
    for (int i = 0; i < 64 && pos(host) == from; i++) seen.push_back(host.step(key).snapshot);
    REQUIRE(pos(host) != from);
    return seen;
}

}  // namespace

// The finished game stands on Route 104 beside its beach (data/maps/Route104/map.bin: MB_SAND from
// (14..22, 63)), whose sand takes footprints and tire tracks (GetGroundEffectFlags_Tracks: on
// leaving a sand tile, a mark on it).
TEST_CASE("footprints and tire tracks on the sand behind the player" * doctest::test_suite("rom")) {
    auto hp = rom_states::finished();
    auto& host = *hp;
    const MarkData& md = host.data().marks;
    RomPlay play(host);
    play.walk_to(18, 63);
    REQUIRE(pos(host) == Pos{18, 63});
    for (int i = 0; i < 80; i++) host.step(0);   // the walk's own footprints fade

    // on foot: footprints on the tile left, turned the way the player went
    // (DoTracksGroundEffect_Footprints: previousCoords, facingDirection)
    step_to_next_tile(host, keys::Down);
    auto prints = marks_at(host.s(), MarkKind::Footprints, 18, 63);
    REQUIRE(prints.size() == 1);
    CHECK(prints[0].dir == Dir::South);
    CHECK(prints[0].x == 18.f);
    CHECK(prints[0].y == 63.f);
    CHECK(prints[0].life == 57);   // FadeFootprintsTireTracks_Step1: gone after sTimer > 56
    CHECK(prints[0].fade_from == 41);   // Step0: flickers once sTimer > 40
    // they age a frame a frame until the game removes them
    int age = prints[0].age;
    for (int f = 1; age + f < md.track_frames; f++) {
        auto now = marks_at(*host.step(0).snapshot, MarkKind::Footprints, 18, 63);
        REQUIRE(now.size() == 1);
        CHECK(now[0].age == age + f);
    }
    for (int i = 0; i < 2; i++) host.step(0);
    CHECK(marks_at(host.s(), MarkKind::Footprints, 18, 63).empty());
    step_to_next_tile(host, keys::Left);
    prints = marks_at(host.s(), MarkKind::Footprints, 18, 64);
    REQUIRE(prints.size() == 1);
    CHECK(prints[0].dir == Dir::West);

    // on the Mach Bike (registered on SELECT in the finished game): tire tracks, which join the
    // edges of the tile the bike came in and went out by (bikeTireTracks_Transitions)
    for (int i = 0; i < 20; i++) host.step(0);   // the step ends
    for (int i = 0; i < 4; i++) host.step(keys::Select);
    for (int i = 0; i < 40; i++) host.step(0);
    REQUIRE(host.s().player->on_bike);
    Pos at = pos(host);
    step_to_next_tile(host, keys::Down);
    step_to_next_tile(host, keys::Right);
    step_to_next_tile(host, keys::Right);
    auto track = [&](int x, int y) {
        auto t = marks_at(host.s(), MarkKind::TireTracks, x, y);
        REQUIRE(t.size() == 1);
        return std::set{t[0].edge_a, t[0].edge_b};
    };
    CHECK(track(at.first, at.second) == std::set{Dir::North, Dir::South});
    CHECK(track(at.first, at.second + 1) == std::set{Dir::North, Dir::East});
    CHECK(track(at.first + 1, at.second + 1) == std::set{Dir::West, Dir::East});
    CHECK(marks_at(host.s(), MarkKind::Footprints, at.first, at.second + 1).empty());
}

// Petalburg's pond is MB_POND_WATER (data/maps/PetalburgCity/map.bin), which ripples under
// whoever finishes a step on it (GetGroundEffectFlags_Ripple), the surfing player too.
TEST_CASE("surfing a pond leaves ripples behind" * doctest::test_suite("rom")) {
    auto hp = rom_states::finished();
    auto& host = *hp;
    const MarkData& md = host.data().marks;
    RomPlay play(host);
    play.cross(keys::Right, "PETALBURG_CITY");
    play.walk_to(4, 13);
    play.use(4, 14);   // "Would you like to use SURF?" YES
    REQUIRE(host.s().player->surfing);
    for (int i = 0; i < 100; i++) host.step(0);
    REQUIRE(host.s().marks.empty());

    int life = 0;
    for (int f : md.ripple_frames) life += f;
    CHECK(life == 12 + 9 * 5 + 11 * 2);   // sAnim_Ripple
    for (int n = 0; n < 3; n++) {
        step_to_next_tile(host, keys::Down);
        Pos p = pos(host);
        // made as the step ends, at the surfer's feet (DoRippleFieldEffect: the sprite's middle
        // plus half its height less 2: 6 pixels below the middle of the tile)
        std::vector<GroundMark> ripples;
        for (int i = 0; i < 20 && ripples.empty(); i++) {
            for (auto& m : host.step(keys::Down).snapshot->marks)
                if (m.kind == MarkKind::Ripple && m.age <= 1 && m.y > static_cast<float>(p.second) - 0.5f)
                    ripples.push_back(m);
        }
        REQUIRE(ripples.size() == 1);
        CHECK(ripples[0].x == static_cast<float>(p.first));
        CHECK(ripples[0].y == static_cast<float>(p.second) + 6.f / 16.f);
        CHECK(ripples[0].life == life);
    }
    // each plays its pictures once (sAnim_Ripple: a small ring growing to a tile's width,
    // twice over, the second time ending on a faint wide one) and goes
    step_to_next_tile(host, keys::Down);
    Pos last = pos(host);
    std::vector<int> pictures;
    for (int i = 0; i < 2 * life; i++) {
        for (auto& m : marks_at(*host.step(0).snapshot, MarkKind::Ripple, last.first, last.second))
            if (pictures.empty() || pictures.back() != m.picture) pictures.push_back(m.picture);
    }
    CHECK(pictures == md.ripple_images);
    CHECK(host.s().marks.empty());
}
