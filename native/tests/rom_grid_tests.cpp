#include "doctest/doctest.h"
#include "game.hpp"
#include "rom.hpp"

using namespace emerald;
using namespace emerald::test;

TEST_CASE("a grid refresh samples the live buffer once and retries a failed sample" * doctest::test_suite("rom")) {
    auto hp = rom_states::open(State::RunningShoes);
    const auto& d = hp->data();
    struct Probe : Memory {
        Memory& core;
        uint32_t buffer;
        int samples = 0;
        bool reject = true;

        Probe(Memory& mem, uint32_t address) : core(mem), buffer(address) {}
        bool read(uint32_t address, void* dst, size_t n) override {
            if (address == buffer) {
                ++samples;
                if (reject) return false;
            }
            return core.read(address, dst, n);
        }
    };
    Probe probe(hp->core(), hp->core().u32(d.symbols.gBackupMapLayout + d.consts.BACKUP_MAP_LAYOUT_MAP));
    GridReader reader(d);
    CHECK_FALSE(reader.read_if_changed(probe));
    CHECK_FALSE(probe.error().empty());
    CHECK(probe.samples == 1);
    probe.clear_error();
    probe.reject = false;
    REQUIRE(reader.read_if_changed(probe));
    CHECK(probe.samples == 2);
    CHECK_FALSE(reader.read_if_changed(probe));
    CHECK(probe.samples == 3);
    CHECK(probe.error().empty());
}
