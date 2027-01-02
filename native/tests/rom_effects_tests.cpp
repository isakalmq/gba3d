// The bursts of water, dust and leaves (Snapshot::effects) read from the real game, from the finished game's
// save (rom_states::finished()). How long each lasts is its animation's frames in
// src/data/field_effects/field_effect_objects.h; where things are is data/maps/*/map.bin.
#include <algorithm>
#include <cmath>
#include <map>
#include <vector>

#include "doctest/doctest.h"
#include "rom.hpp"
#include "rom_menus.hpp"

using namespace emerald;
using namespace emerald::test;

namespace {

/// What was seen of one burst while keys were held.
struct Seen {
    FieldEffect first;
    int frames = 0;
    std::vector<int> steps;   // of its animation, each once
};

/// The bursts of a kind over `frames` frames of holding `held`, then as many of holding nothing, in the order
/// they began.
std::vector<Seen> watch(GameHost& host, EffectKind kind, uint32_t held, int frames, int after = 80) {
    std::vector<Seen> out;
    std::map<int, size_t> going;   // by sprite
    for (int i = 0; i < frames + after; i++) {
        host.step(i < frames ? held : 0);
        std::map<int, size_t> still;
        for (const FieldEffect& e : host.s().effects) {
            if (e.kind != kind) continue;
            auto it = going.find(e.sprite);
            if (it == going.end()) {
                out.push_back({e, 0, {}});
                it = going.emplace(e.sprite, out.size() - 1).first;
            }
            still.insert(*it);
            Seen& seen = out[it->second];
            seen.frames++;
            if (seen.steps.empty() || seen.steps.back() != e.step) seen.steps.push_back(e.step);
        }
        going = still;
    }
    return out;
}

Pos tile(const FieldEffect& e) { return {std::lround(e.x), std::lround(e.y)}; }

}  // namespace

// Route 104's tall grass, from (24, 61) up (MB_TALL_GRASS). FldEff_TallGrass runs as a step begins, on the
// tile it goes to; the sprite stays until the player has left the tile and its leaves are down.
TEST_CASE("tall grass bursts open where the player steps" * doctest::test_suite("rom")) {
    auto hp = rom_states::finished();
    auto& host = *hp;
    RomPlay play(host);
    play.walk_to(24, 61);
    for (int i = 0; i < 60; i++) host.step(0);
    auto bursts = watch(host, EffectKind::TallGrass, keys::Up, 10);
    REQUIRE(bursts.size() == 2);   // the grass stood in, and a step
    CHECK(tile(bursts[0].first) == Pos{24, 61});
    CHECK(tile(bursts[1].first) == Pos{24, 60});
    CHECK(bursts[1].first.x == 24.f);
    CHECK(bursts[1].first.y == 60.f);
    CHECK(bursts[1].first.step == 0);
    CHECK(bursts[1].steps == std::vector<int>{0, 1, 2, 3, 4});   // sAnim_TallGrass: 5 pictures
}

// Route 113, east of Fallarbor: a ledge (MB_JUMP_SOUTH) at (27, 8) over ash grass (MB_ASHGRASS) at (27, 9).
// AshGrassPerStepCallback clears each tile of ash the player steps on.
TEST_CASE("ash comes off the grass the player steps on, and leaves fly where they land" * doctest::test_suite("rom")) {
    auto hp = rom_states::finished();
    auto& host = *hp;
    fly_to(host, 3, 0, "FALLARBOR_TOWN");
    RomPlay play(host);
    play.cross(keys::Right, "ROUTE113");
    play.walk_to(27, 7);
    for (int i = 0; i < 20; i++) host.step(0);
    auto state = host.save_state();
    auto leaves = watch(host, EffectKind::LandingLeaves, keys::Down, 24);
    REQUIRE(leaves.size() == 1);
    CHECK(leaves[0].first.x == 27.f);
    CHECK(leaves[0].first.y == 9.f);
    CHECK(leaves[0].frames == 4 * 8 + 1);   // sAnim_JumpTallGrass, and UpdateJumpImpactEffect sees its end a frame on

    host.load_state(state);
    auto ash = watch(host, EffectKind::Ash, keys::Down, 24);
    REQUIRE(ash.size() == 1);
    CHECK(ash[0].first.x == 27.f);
    CHECK(ash[0].first.y == 9.f);
    CHECK(ash[0].first.step == 0);
    CHECK(ash[0].frames == 12 + 12 + 8 + 12 + 12);   // sAnim_Ash

    // on over the ash: a burst a tile
    ash = watch(host, EffectKind::Ash, keys::Down, 20);
    REQUIRE(ash.size() == 1);
    CHECK(tile(ash[0].first) == Pos{27, 10});
}

// Mossdeep's shallow water (MB_SHALLOW_WATER) from (26, 26) south. FldEff_FeetInFlowingWater starts once both
// the tile left and the one stepped on are shallow, and splashes round the player's feet for as long as they stay.
TEST_CASE("the water splashes round someone wading" * doctest::test_suite("rom")) {
    auto hp = rom_states::finished();
    auto& host = *hp;
    fly_to(host, 24, 5, "MOSSDEEP_CITY");
    RomPlay play(host);
    play.walk_to(26, 26);
    for (int i = 0; i < 20; i++) host.step(0);
    const auto bursts = watch(host, EffectKind::Wading, keys::Left, 30, 120);
    // the swimmers out there splash too
    const auto mine = std::ranges::find_if(bursts, [](const Seen& b) { return tile(b.first) == Pos{26, 26}; });
    REQUIRE(mine != bursts.end());
    const Seen& all = *mine;
    CHECK(all.frames > 110);
    // sAnim_Splash_1: eight pictures, over and over
    REQUIRE(all.steps.size() > 9);
    for (size_t i = 0; i < all.steps.size(); i++) CHECK(all.steps[i] == (all.steps[0] + static_cast<int>(i)) % 8);
    // at the player's feet, wherever they are
    bool found = false;
    for (const FieldEffect& e : host.s().effects) {
        if (e.sprite != all.first.sprite) continue;
        found = true;
        CHECK(e.x == static_cast<float>(host.s().player->x));
        CHECK(e.y == static_cast<float>(host.s().player->y));
    }
    CHECK(found);
}

// Route 120's puddles (MB_PUDDLE) at (18..19, 67..68), west of the way in from Lilycove. FldEff_Splash plays once
// as a step from puddle to puddle begins and as it ends, at the player's feet.
TEST_CASE("each step through a puddle splashes" * doctest::test_suite("rom")) {
    auto hp = rom_states::finished();
    auto& host = *hp;
    fly_to(host, 18, 3, "LILYCOVE_CITY");
    RomPlay play(host);
    play.cross(keys::Left, "ROUTE121");
    play.cross(keys::Left, "ROUTE120");
    play.walk_to(19, 67);
    for (int i = 0; i < 30; i++) host.step(0);
    auto splashes = watch(host, EffectKind::PuddleSplash, keys::Left, 10);
    REQUIRE(splashes.size() == 2);
    CHECK(splashes[0].first.x > 18.8f);
    CHECK(splashes[1].first.x == 18.f);
    for (const Seen& s : splashes) {
        CHECK(s.first.y == 67.f);
        CHECK(s.frames == 4 + 4 + 1);   // sAnim_Splash_0, and a frame until UpdateSplashFieldEffect sees its end
    }
}

// Route 113's ledge (MB_JUMP_SOUTH) at (34, 10), over plain ground at (34, 11).
TEST_CASE("landing a jump on plain ground raises dust" * doctest::test_suite("rom")) {
    auto hp = rom_states::finished();
    auto& host = *hp;
    fly_to(host, 3, 0, "FALLARBOR_TOWN");
    RomPlay play(host);
    play.cross(keys::Right, "ROUTE113");
    play.walk_to(34, 9);
    for (int i = 0; i < 20; i++) host.step(0);
    auto dust = watch(host, EffectKind::LandingDust, keys::Down, 24);
    REQUIRE(dust.size() == 1);
    CHECK(dust[0].first.x == 34.f);
    CHECK(dust[0].first.y == 11.f);
    CHECK(dust[0].frames == 3 * 8 + 1);   // sAnim_GroundImpactDust, and a frame until it is seen to end
}
