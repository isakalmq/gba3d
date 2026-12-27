// The Pokémon the player surfs on (Snapshot::surf_mount) read from the real game, from the
// finished game's save (rom_states::finished()).
#include <algorithm>
#include <cmath>

#include "doctest/doctest.h"
#include "rom.hpp"

using namespace emerald;
using namespace emerald::test;

namespace {

const ObjectInfo& player_object(const Snapshot& s) {
    auto it = std::find_if(s.objects.begin(), s.objects.end(), [](const ObjectInfo& o) { return o.is_player; });
    REQUIRE(it != s.objects.end());
    return *it;
}

/// Hold a key until the player stands on (x, y), at rest.
void swim_to(GameHost& host, uint32_t key, int x, int y) {
    auto there = [&] { return host.s().player->x == x && host.s().player->y == y; };
    for (int i = 0; i < 200 && !there(); i++) host.step(key);
    REQUIRE(there());
    for (int i = 0; i < 16; i++) host.step(0);
}

}  // namespace

// Petalburg's pond (data/maps/PetalburgCity/map.bin) has land north of (4, 14) and water for more
// than a tile all round (4, 17). SurfFieldEffect_JumpOnSurfBlob puts the Pokémon on the tile the
// player faces and jumps them onto it (GetJumpSpecialMovementAction); CreateStopSurfingTask leaves
// it there as they jump off, and Task_WaitStopSurfing removes it once they land.
TEST_CASE("the Pokémon the player surfs on" * doctest::test_suite("rom")) {
    auto hp = rom_states::finished();
    auto& host = *hp;
    RomPlay play(host);
    play.cross(keys::Right, "PETALBURG_CITY");
    play.walk_to(4, 13);
    CHECK(!host.s().surf_mount);

    // "Would you like to use SURF?" YES, and the jump onto it
    host.run_intent(Intent::interact_at(4, 14));
    for (int i = 0; i < 1500 && !host.s().surf_mount; i++) host.step(i % 12 < 4 ? keys::A : 0);
    REQUIRE(host.s().surf_mount);
    int jumping = 0;
    for (; jumping < 60 && !host.s().surf_mount->ridden; jumping++) {
        const SurfMount& m = *host.s().surf_mount;
        CHECK(m.x == 4.f);
        CHECK(m.y == 14.f);
        CHECK(m.facing == Dir::South);
        CHECK(m.rise == 0);   // BOB_NONE until the player sits on it
        const ObjectInfo& o = player_object(host.s());
        CHECK(!o.jumping);   // not the two tiles of a ledge
        if (jumping < 30) {
            CHECK(o.mounting);
            CHECK(o.step_frames == 32);   // DoJumpSpecialSpriteMovement's distanceToTime
        }
        host.step(0);
        REQUIRE(host.s().surf_mount);
    }
    CHECK(jumping >= 31);
    CHECK(jumping <= 34);

    // it carries the player, and bobs 4 pixels up and down again in 32 frames away from land
    // (UpdateBobbingEffect: a pixel every 4 frames, turning round every 16)
    swim_to(host, keys::Down, 4, 17);
    float low = 1, high = 0, before = host.s().surf_mount->rise;
    for (int i = 0; i < 64; i++) {
        const float speed = host.s().surf_mount->rise_speed;
        host.step(0);
        const SurfMount& m = *host.s().surf_mount;
        CHECK(m.ridden);
        CHECK(m.x == 4.f);
        CHECK(m.y == 17.f);
        CHECK(std::abs(m.rise_speed) == 1.f / 4 / 16);
        CHECK(m.rise == doctest::Approx(before + speed));
        before = m.rise;
        low = std::min(low, m.rise);
        high = std::max(high, m.rise);
    }
    CHECK(low == 0.f);
    CHECK(high == 4.f / 16);

    // it turns with the player, and stays on its tile as they jump off
    swim_to(host, keys::Up, 4, 14);
    CHECK(host.s().surf_mount->facing == Dir::North);
    for (int i = 0; i < 20 && host.s().surf_mount->ridden; i++) host.step(keys::Up);
    REQUIRE(!host.s().surf_mount->ridden);
    CHECK(!host.s().player->surfing);
    CHECK(player_object(host.s()).mounting);
    CHECK(host.s().player->y == 13);
    int leaving = 0;
    for (; leaving < 60 && host.s().surf_mount; leaving++) {
        CHECK(host.s().surf_mount->x == 4.f);
        CHECK(host.s().surf_mount->y == 14.f);
        host.step(0);
    }
    CHECK(leaving >= 31);
    CHECK(leaving <= 34);
    CHECK(!player_object(host.s()).mounting);
}
