// What floats (floats.hpp): how a log gives under the player and comes back up.
#include <cmath>
#include <string>
#include <vector>

#include "doctest/doctest.h"
#include "floats.hpp"
#include "game.hpp"

using namespace emerald;
using namespace gba3d;

namespace {

const Game& bpee() { return *Game::find("BPEE"); }

/// Two bodies in a row, north to south: on tiles (0, 0) and (0, 1), and (0, 2) and (0, 3).
std::vector<FloatingBody> row() {
    const Buoyancy give{{-0.25f, 0.25f}, 0.15f, 0.15f, 0.2f, 1.f, 0.4f};
    return {{0, 0, 1, 2, 0.13f, give}, {0, 2, 1, 2, 0.13f, give}};
}

constexpr float Swell = 0.03f;   // the most the swell alone moves the top of a tile's logs

/// Pacifidlog's logs in a small grid: a pair north to south, each of the game's three states.
MapGrid logs(int top, int bottom) {
    const Data& d = bpee().data;
    MapGrid g;
    g.data = &d;
    g.offset = 0;
    g.width = 4, g.height = 5;
    g.blocks.assign(20, 0x170);
    g.behaviors.assign(20, 0);
    for (const auto& [addr, name] : d.tileset_names) {
        if (name == "gTileset_General") g.primary_tileset = addr;
        if (name == "gTileset_Pacifidlog") g.secondary_tileset = addr;
    }
    g.blocks[1 * 4 + 1] = static_cast<uint16_t>(top);
    g.blocks[2 * 4 + 1] = static_cast<uint16_t>(bottom);
    return g;
}

}  // namespace

TEST_SUITE("floats") {
    TEST_CASE("a log goes down bit by bit under a step, and settles") {
        Floats floats;
        floats.place(row(), std::nullopt);
        const float rest = *floats.top(0, 0, 0);
        CHECK(std::abs(rest - 0.13f) < Swell);
        float last = rest, lowest = rest, fastest = 0;
        for (int i = 0; i < 300; i++) {
            floats.step(std::pair{0.f, 0.f});
            const float now = *floats.top(0, 0, 0);
            fastest = std::max(fastest, std::abs(now - last));
            lowest = std::min(lowest, now);
            last = now;
        }
        CHECK(fastest < 0.02f);          // never at once: the whole way down is about 0.2
        CHECK(last < 0.13f - 0.15f + Swell);   // it stays down while they stand there
        CHECK(lowest < last - 0.005f);   // having gone a little further first
        // they stand on its north end, so that is the lower one
        CHECK(*floats.top(0, 1, 0) > last + 0.05f);
        // the next logs don't move
        CHECK(std::abs(*floats.top(0, 2, 0) - 0.13f) < Swell);
    }

    TEST_CASE("left alone, it comes up past its rest and calms down") {
        Floats floats;
        floats.place(row(), std::pair{0.f, 0.f});
        CHECK(*floats.top(0, 0, 0) < 0.f);   // settled under them from the start
        float highest = -1;
        for (int i = 0; i < 600; i++) {
            floats.step(std::pair{0.f, 3.f});
            highest = std::max(highest, *floats.top(0, 0, 0));
        }
        CHECK(highest > 0.13f + 0.02f);
        CHECK(std::abs(*floats.top(0, 0, 0) - 0.13f) < Swell);
        CHECK(*floats.top(0, 3, 0) < 0.f);
    }

    TEST_CASE("the player's weight passes from one log to the next") {
        Floats floats;
        floats.place(row(), std::pair{0.f, 1.5f});   // astride
        const float first = *floats.top(0, 1, 0), second = *floats.top(0, 2, 0);
        CHECK(first < 0.13f - Swell);
        CHECK(std::abs(first - second) < 2 * Swell);
    }

    TEST_CASE("logs that are placed again go on moving; what isn't there has no height") {
        Floats floats;
        floats.place(row(), std::nullopt);
        for (int i = 0; i < 10; i++) floats.step(std::pair{0.f, 0.f});
        const float before = *floats.top(0, 0, 0);
        floats.place(row(), std::nullopt);
        CHECK(*floats.top(0, 0, 0) == before);
        // between two frames it is on its way to the next
        CHECK(*floats.top(0, 0, 0.5f) < before);
        CHECK_FALSE(floats.top(0, 4, 0));
        CHECK_FALSE(floats.pose(0, 1, 0, 0));   // a body goes by its first tile
        CHECK_FALSE(floats.pose(0, 0, 2, 0));
        floats.clear();
        CHECK_FALSE(floats.top(0, 0, 0));
    }

    TEST_CASE("the game's own sinking of a log changes nothing to draw") {
        // PacifidlogBridgePerStepCallback's metatiles: afloat, awash, sunk
        const MapGrid afloat = logs(0x258, 0x260), awash = logs(0x259, 0x261), sunk = logs(0x25a, 0x262);
        const Game& game = bpee();
        CHECK(same_but_floats(afloat, awash, game));
        CHECK(same_but_floats(awash, sunk, game));
        CHECK(floating_bodies(afloat, game, "PACIFIDLOG_TOWN").size() == 1);
        CHECK(floating_bodies(sunk, game, "PACIFIDLOG_TOWN") == floating_bodies(afloat, game, "PACIFIDLOG_TOWN"));
        // anything else does
        CHECK_FALSE(same_but_floats(afloat, logs(0x258, 0x170), game));
        CHECK_FALSE(same_but_floats(afloat, logs(0x258 | 1 << gen3::GridCollisionShift, 0x260), game));
        MapGrid wider = afloat;
        wider.offset = 1;
        CHECK_FALSE(same_but_floats(afloat, wider, game));
    }
}
