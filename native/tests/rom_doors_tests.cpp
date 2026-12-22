// The doors the game opens and closes (Snapshot::doors), played on the real ROM. Where each door
// is comes from the decomp's map.json warps, how long it takes from src/field_door.c.
#include <algorithm>
#include <array>
#include <string>
#include <utility>
#include <vector>

#include "doctest/doctest.h"
#include "rom.hpp"

using namespace emerald;
using namespace emerald::test;
using rom_states::open;

namespace {

/// Walk into a warp next to the player and on until they can move on the other side.
std::vector<FrameResult> through_warp(GameHost& host, uint32_t key) {
    std::vector<FrameResult> seen;
    bool left = false;
    for (int i = 0; i < 600; i++) {
        seen.push_back(host.step(left ? 0 : key));
        bool walking = host.s().mode == Mode::Overworld;
        if (left && walking) return seen;
        left |= !walking;
    }
    FAIL("no way through the warp");
    return seen;
}

} // namespace

TEST_SUITE("rom") {
    TEST_CASE("doors open for the player, close behind them, and stand open on the way out") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        CHECK(host.s().doors.empty());
        // sDoorOpenAnimFrames and sDoorCloseAnimFrames (src/field_door.c): four pictures, each
        // shown until its counter has gone from 0 to 4
        constexpr int DoorFrames = 4 * 5;
        auto phases = [](const std::vector<FrameResult>& seen, const std::string& map, int x, int y) {
            std::array<int, 3> n{};   // frames opening, standing open, closing
            float last = 0;
            for (auto& r : seen) {
                const Snapshot& s = *r.snapshot;
                if (s.map_name != map || !s.map_loaded) {
                    CHECK(s.doors.empty());
                    continue;
                }
                if (s.doors.empty()) continue;
                REQUIRE(s.doors.size() == 1);
                const Door& door = s.doors[0];
                CHECK(std::pair{door.x, door.y} == std::pair{x, y});
                size_t phase = door.speed > 0 ? 0 : door.speed < 0 ? 2 : 1;
                n[phase]++;
                CHECK((phase == 0 ? door.open > last : phase == 2 ? door.open < last : door.open == 1));
                // the player is only drawn in the doorway while the door is wide open
                auto me = std::find_if(s.objects.begin(), s.objects.end(), [](auto& o) { return o.is_player; });
                REQUIRE(me != s.objects.end());
                if (std::pair{me->x, me->y} == std::pair{x, y} && !me->invisible) CHECK(door.open == 1);
                last = door.open;
            }
            return n;
        };
        // Brendan's door, the warp at (5, 8) (data/maps/LittlerootTown/map.json): the task's
        // last step ends it, so it is seen one frame less than it takes
        auto in = phases(through_warp(host, keys::Up), "LITTLEROOT_TOWN", 5, 8);
        CHECK(in[0] == DoorFrames - 1);
        CHECK(in[1] >= gen3::WalkFrames);   // the step in
        CHECK(in[2] == DoorFrames - 1);
        // coming out it is open before the step down starts, and closes once the player is out
        auto out = phases(through_warp(host, keys::Down), "LITTLEROOT_TOWN", 5, 8);
        CHECK(out[0] == 0);
        CHECK(out[1] >= gen3::WalkFrames);
        CHECK(out[2] == DoorFrames - 1);
        CHECK(host.s().doors.empty());
    }

    TEST_CASE("a script's door opens for someone else") {
        // LittlerootTown_EventScript_StepOffTruckMale: Mom comes out of Brendan's door at
        // (5, 8), which closes behind her, then opens again for her and the player to go in
        auto hp = open(State::Truck);
        auto& host = *hp;
        int opened = 0;
        bool was_open = false, mom = false;
        for (int i = 0; i < 6000 && !host.s().map_name.ends_with("HOUSE_1F"); i++) {
            // out of the truck by its door on the right, then through Mom's lines
            host.step(host.s().mode == Mode::Overworld ? keys::Right : i % 8 < 4 ? keys::A : 0);
            const Snapshot& s = host.s();
            for (const Door& door : s.doors) CHECK(std::pair{door.x, door.y} == std::pair{5, 8});
            bool open = !s.doors.empty() && s.doors[0].open == 1;
            if (open && !was_open) opened++;
            if (open)
                for (const auto& o : s.objects) mom |= !o.is_player && std::pair{o.x, o.y} == std::pair{5, 8};
            was_open = open;
        }
        CHECK(host.s().map_name == "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F");
        CHECK(opened == 2);
        CHECK(mom);
    }
}
