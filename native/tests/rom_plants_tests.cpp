// The berry trees (ObjectInfo::plant) read from the real game, on Route 102.
#include <algorithm>

#include "doctest/doctest.h"
#include "rom.hpp"

using namespace emerald;
using namespace emerald::test;

namespace {

const ObjectInfo* object_at(const Snapshot& s, int x, int y) {
    auto it = std::find_if(s.objects.begin(), s.objects.end(),
                           [&](const ObjectInfo& o) { return !o.is_player && o.x == x && o.y == y; });
    return it != s.objects.end() ? &*it : nullptr;
}

}  // namespace

// data/maps/Route104/map.json has berry trees at (22, 41), (23, 41) and (24, 41), all empty in the
// finished save. The first berry in its bag is a Cheri, which takes 3 hours (stageDuration in
// src/berry.c) to each of its stages: planted, sprouted, taller, flowering, berries
// (include/constants/berry.h).
TEST_CASE("berry trees say what grows on them and how far it has grown" * doctest::test_suite("rom")) {
    auto hp = rom_states::finished();
    auto& host = *hp;
    RomPlay play(host);
    play.settle();
    play.walk_to(23, 42);
    auto tree = [&](int x) { return object_at(host.s(), x, 41); };
    for (int x = 22; x <= 24; x++) {
        REQUIRE(tree(x));
        CHECK(tree(x)->invisible);
    }
    for (const auto& o : host.s().objects)
        if (o.y != 41) CHECK(!o.plant);

    // The game looks at the clock when it has counted to TimeUpdate (TIME_UPDATE_INTERVAL in
    // src/field_tasks.c), and nothing grows until the clock is past the time in the save, about
    // a year after the tests' own.
    constexpr int TimeUpdate = 8192;
    host.advance_clock(400 * 24 * 60);
    play.frames(TimeUpdate);

    play.use(23, 41);   // "Want to plant a BERRY?", and the first one in the bag
    REQUIRE(tree(23));
    CHECK(!tree(23)->invisible);
    CHECK(tree(23)->plant == PlantInfo{"cheri", "planted"});
    CHECK(tree(22)->invisible);

    for (std::string stage : {"sprouted", "taller", "flowering", "berries"}) {
        CAPTURE(stage);
        host.advance_clock(3 * 60 + 1);
        // a tree on the screen sparkles before it changes
        auto grown = [&](const FrameResult&) { return tree(23) && tree(23)->plant == PlantInfo{"cheri", stage}; };
        CHECK(host.run_until(grown, TimeUpdate + 600));
    }

    play.frames(120);   // it can't be picked while it sparkles
    play.use(23, 41);   // "Do you want to pick the BERRIES?"
    REQUIRE(tree(23));
    CHECK(tree(23)->invisible);
}
