// The core (mGBA through gbahost and MgbaCore) on tiny hand-assembled ROMs, so no game is
// needed.
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <memory>
#include <random>
#include <string>
#include <vector>

#include "gbahost.h"
#include "host.hpp"
#include "memory.hpp"
#include "rom.hpp"
#include "support.hpp"

using namespace emerald;

namespace {

// Assembled with arm-none-eabi-as from (ARM code at 0xC0, after the header):
//
//   start: ldr r0, =0x03007FFC        ; BIOS: user IRQ handler = irq
//          adr r1, irq
//          str r1, [r0]
//          ldr r0, =0x04000004        ; DISPSTAT: VBlank IRQ on
//          mov r1, #8
//          strh r1, [r0]
//          ldr r0, =0x04000200        ; IE = VBlank, IME = 1
//          mov r1, #1
//          strh r1, [r0]
//          str r1, [r0, #8]
//          mov r4, #0x02000000        ; [r4] loops done, [r4+4] busy, [r4+8] intrCheck
//          mov r5, #0
//   loop:  ldrh r1, [r4, #8]          ; WaitForVBlank, as Emerald does it:
//          bic r1, r1, #1             ;   intrCheck &= ~INTR_FLAG_VBLANK
//          strh r1, [r4, #8]
//   wait:  ldrh r1, [r4, #8]          ;   while (!(intrCheck & INTR_FLAG_VBLANK));
//          tst r1, #1
//          beq wait
//          add r5, r5, #1
//          str r5, [r4]
//          tst r5, #7
//          bne loop
//          mov r1, #1                 ; every 8th loop: work for about two frames
//          str r1, [r4, #4]
//          ldr r2, =40000
//   busy:  subs r2, r2, #1
//          bne busy
//          mov r1, #0
//          str r1, [r4, #4]
//          b loop
//   irq:   mov r0, #0x04000000        ; acknowledge IF, and intrCheck |= IF
//          add r0, r0, #0x200
//          ldrh r1, [r0, #2]
//          strh r1, [r0, #2]
//          mov r0, #0x02000000
//          ldrh r2, [r0, #8]
//          orr r2, r2, r1
//          strh r2, [r0, #8]
//          bx lr
//          .pool
const std::vector<uint32_t> LagLoop = {
    0xE59F0094, 0xE28F106C, 0xE5801000, 0xE59F008C, 0xE3A01008, 0xE1C010B0, 0xE59F0084, 0xE3A01001, 0xE1C010B0,
    0xE5801008, 0xE3A04402, 0xE3A05000, 0xE1D410B8, 0xE3C11001, 0xE1C410B8, 0xE1D410B8, 0xE3110001, 0x0AFFFFFC,
    0xE2855001, 0xE5845000, 0xE3150007, 0x1AFFFFF5, 0xE3A01001, 0xE5841004, 0xE59F2040, 0xE2522001, 0x1AFFFFFD,
    0xE3A01000, 0xE5841004, 0xEAFFFFED, 0xE3A00301, 0xE2800C02, 0xE1D010B2, 0xE1C010B2, 0xE3A00402, 0xE1D020B8,
    0xE1822001, 0xE1C020B8, 0xE12FFF1E, 0x03007FFC, 0x04000004, 0x04000200, 0x00009C40,
};

/// mGBA on a ROM of `code` (ARM, at 0xC0 after a minimal header).
struct TestRom {
    gh* h = nullptr;
    std::unique_ptr<MgbaCore> core;

    /// The ROM's bytes, written to a temporary file that `path` names until it is removed.
    static std::filesystem::path write(const std::vector<uint32_t>& code) {
        std::vector<uint8_t> rom(0xC0 + code.size() * 4);
        auto put = [&](size_t at, uint32_t v) {
            for (int i = 0; i < 4; i++) rom[at + i] = static_cast<uint8_t>(v >> (8 * i));
        };
        put(0, 0xEA00002E);   // b 0xC0
        rom[0xB2] = 0x96;     // fixed header byte
        for (size_t i = 0; i < code.size(); i++) put(0xC0 + i * 4, code[i]);
        auto path =
            std::filesystem::temp_directory_path() / ("gba3d-test-" + std::to_string(std::random_device{}()) + ".gba");
        std::ofstream(path, std::ios::binary)
            .write(reinterpret_cast<const char*>(rom.data()), static_cast<std::streamsize>(rom.size()));
        return path;
    }

    explicit TestRom(const std::vector<uint32_t>& code) {
        auto path = write(code);
        h = gh_open(path.c_str(), nullptr);
        std::filesystem::remove(path);
        REQUIRE(h != nullptr);
        core = std::make_unique<MgbaCore>(h);
    }
    ~TestRom() {
        core.reset();
        if (h) gh_close(h);
    }
};

}  // namespace

TEST_SUITE("core") {
// Nothing on the way from a frame to a snapshot throws (the web build can't catch it): a read
// the memory can't serve gives zeros and an error, and the host stops with that error.
    TEST_CASE("a read that fails is an error, not an exception") {
        RomImage rom(std::vector<uint8_t>(0x100, 0));
        CHECK(rom.u32(0x08000010) == 0);
        CHECK(rom.error().empty());
        CHECK(rom.u32(0x02000000) == 0);   // no EWRAM in a ROM image
        CHECK(rom.error().find("02000000") != std::string::npos);
        CHECK(rom.u8(0x03000000) == 0);
        CHECK(rom.error().find("02000000") != std::string::npos);   // the first one is kept
        rom.clear_error();
        CHECK(rom.error().empty());
        auto s = read_snapshot(rom, test::bpee());   // the game's memory isn't there at all
        CHECK(!rom.error().empty());
    }

    TEST_CASE("the host says it's the wrong game instead of throwing") {
        TestRom rom(LagLoop);
        Host host(*rom.core, test::bpee());
        CHECK(host.error().find("game code") != std::string::npos);
        auto r = host.step();
        CHECK(r.error == host.error());
        CHECK(r.snapshot != nullptr);
    }

    TEST_CASE("a save that can't be opened fails the open") {
        auto path = TestRom::write(LagLoop);
        auto save = std::filesystem::temp_directory_path() / "gba3d-no-such-dir" / "x.sav";
        gh* h = gh_open(path.c_str(), save.c_str());
        CHECK(h == nullptr);
        if (h) gh_close(h);
        CHECK(gh_open((path.string() + ".missing").c_str(), nullptr) == nullptr);
        std::filesystem::remove(path);
    }

// Host reads the game only between its frames, and tells them apart by the VBlank bit of
// gMain.intrCheck: WaitForVBlank clears it and the VBlank interrupt sets it. That works
// because a frame ends as VBlank starts, before the interrupt is handled: the bit is clear if
// the game was waiting for the frame to end, and still set from the frame before if it was busy.
    TEST_CASE("a frame ends before the VBlank interrupt is handled") {
        TestRom rom(LagLoop);
        int busy = 0, waiting = 0;
        for (int i = 0; i < 240; i++) {
            rom.core->run_frame();
            bool working = rom.core->u32(0x02000004) != 0;
            bool vblank_seen = (rom.core->u16(0x02000008) & 1) != 0;
            CHECK(working == vblank_seen);
            if (working) busy++;
            else waiting++;
        }
        CHECK(busy >= 30);   // about two busy frames in every nine
        CHECK(busy <= 90);
        CHECK(waiting >= 150);
        CHECK(waiting <= 210);
    }

// The I/O registers read as the game last wrote them, write-only ones too: the battle
// transitions are read from scroll, window and DMA registers.
    TEST_CASE("write-only I/O registers read as written") {
    //   ldr r0, =0x04000000
    //   ldr r1, =0x123
    //   strh r1, [r0, #0x14]   ; BG1HOFS
    //   strh r1, [r0, #0x40]   ; WIN0H
    //   b .
        TestRom rom({0xE59F000C, 0xE59F100C, 0xE1C011B4, 0xE1C014B0, 0xEAFFFFFE, 0x04000000, 0x00000123});
        rom.core->run_frame();
        CHECK(rom.core->u16(0x04000014) == 0x123);
        CHECK(rom.core->u16(0x04000040) == 0x123);
    }
}

TEST_SUITE("core") {
    TEST_CASE("cancelling aborts the running intent and everything queued behind it") {
        Controller c;
        auto first = c.submit(Intent{}, false);
        auto second = c.submit(Intent{}, false);
        REQUIRE(c.busy());
        c.cancel("user_input");
        CHECK_FALSE(c.busy());
        auto done = c.drain_finished();
        REQUIRE(done.size() == 2);
        for (const auto& it : done) {
            CHECK(it->status == IntentStatus::Aborted);
            CHECK(it->reason == "user_input");
        }
    }
}
