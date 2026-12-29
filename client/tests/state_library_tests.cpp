// The debug panel's savestate library (state_library.hpp): names, order, the tests' checkpoints.
// Files only, in a folder of the test's own: no Godot, no ROM.
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <random>
#include <string>
#include <vector>

#include "doctest/doctest.h"
#include "persistence.hpp"
#include "state_library.hpp"

using gba3d::SavedState;
using gba3d::StateLibrary;
namespace fs = std::filesystem;

namespace {

/// A new empty folder, removed when the test ends (the tests run in parallel processes).
struct TempDir {
    fs::path path;
    TempDir() {
        std::random_device seed;
        path = fs::temp_directory_path() / ("gba3d-states-" + std::to_string(seed()) + std::to_string(seed()));
        fs::create_directories(path);
    }
    ~TempDir() {
        std::error_code ec;
        fs::remove_all(path, ec);
    }
};

void write(const fs::path& p, const std::string& bytes) {
    fs::create_directories(p.parent_path());
    std::ofstream(p, std::ios::binary) << bytes;
}

std::vector<std::string> names(const std::vector<SavedState>& states) {
    std::vector<std::string> out;
    for (const auto& s : states) out.push_back(s.name + (s.checkpoint ? " (test)" : ""));
    return out;
}

}  // namespace

TEST_CASE("state names are safe file names") {
    CHECK(StateLibrary::clean("Route 104 dock") == "Route 104 dock");
    CHECK(StateLibrary::clean("  ../../etc/pass wd ") == "etcpass wd");
    CHECK(StateLibrary::clean("a\tb  c") == "a b c");
    CHECK(StateLibrary::clean("???") == "state");
    CHECK(StateLibrary::clean(std::string(60, 'x')).size() == 40);
    CHECK(StateLibrary::title("LITTLEROOT_TOWN") == "Littleroot Town");
    CHECK(StateLibrary::title("ROUTE104") == "Route104");
}

TEST_CASE("saved states are listed newest first, then the checkpoints for this ROM") {
    TempDir dir;
    write(dir.path / "emerald.gba", "a ROM");
    StateLibrary library((dir.path / "emerald.ss1").string(), (dir.path / "emerald.gba").string());
    CHECK(library.list().empty());

    write(library.path_of("Older"), "1");
    write(library.path_of("Newer"), "2");
    write(library.picture_of("Newer"), "png");
    write(library.folder() / "notes.txt", "not a state");
    fs::last_write_time(library.path_of("Older"), fs::file_time_type::clock::now() - std::chrono::hours(1));

    // the checkpoints of this ROM (FNV-1a of "a ROM"), newest version; another ROM's are left out
    fs::path root = dir.path / "rom-states";
    fs::path mine = StateLibrary::checkpoint_folder(root, (dir.path / "emerald.gba").string());
    CHECK(mine.empty());   // no folder yet
    write(root / "000000000000-v3" / "Other.ss1", "x");
    write(root / "0123456789ab-v9" / "Other.ss1", "x");
    uint64_t h = 0xcbf29ce484222325ull;
    for (char c : std::string("a ROM")) h = (h ^ static_cast<uint8_t>(c)) * 0x100000001b3ull;
    char hex[16];
    std::snprintf(hex, sizeof hex, "%012llx", static_cast<unsigned long long>(h & 0xFFFFFFFFFFFFull));
    write(root / (std::string(hex) + "-v2") / "Stale.ss1", "x");
    write(root / (std::string(hex) + "-v3") / "Truck.ss1", "x");
    write(root / (std::string(hex) + "-v3") / "Littleroot.ss1", "x");
    write(root / (std::string(hex) + "-v3") / "Finished-1234567.ss1", "x");
    CHECK(StateLibrary::checkpoint_folder(root, (dir.path / "emerald.gba").string()).filename() ==
          std::string(hex) + "-v3");

    StateLibrary fresh((dir.path / "emerald.ss1").string(), (dir.path / "emerald.gba").string());
    auto states = fresh.list();
    CHECK(names(states) ==
          std::vector<std::string>{"Newer", "Older", "Finished (test)", "Littleroot (test)", "Truck (test)"});
    CHECK(!states[0].picture.empty());
    CHECK(states[1].picture.empty());

    // a checkpoint is never deleted; a saved state goes with its picture
    CHECK_FALSE(fresh.remove(states[2]));
    CHECK(fs::exists(states[2].path));
    CHECK(fresh.remove(states[0]));
    CHECK_FALSE(fs::exists(library.picture_of("Newer")));
    CHECK(names(fresh.list()).front() == "Older");
}

TEST_CASE("a new state gets a name no state has yet") {
    TempDir dir;
    StateLibrary library((dir.path / "emerald.ss1").string(), "");
    CHECK(library.unused_name("Littleroot Town") == "Littleroot Town");
    write(library.path_of("Littleroot Town"), "1");
    CHECK(library.unused_name("Littleroot Town") == "Littleroot Town 2");
    write(library.path_of("Littleroot Town 2"), "1");
    CHECK(library.unused_name("Littleroot Town") == "Littleroot Town 3");
}

TEST_CASE("a failed final rename stays a failure after successful temporary file cleanup") {
    TempDir dir;
    auto target = dir.path / "quick.ss1";
    fs::create_directory(target);
    std::vector<uint8_t> data{1, 2, 3};
    CHECK_FALSE(gba3d::replace_file(target, data));
    CHECK(fs::is_directory(target));
    CHECK_FALSE(fs::exists(dir.path / "quick.ss1.tmp"));
    fs::remove(target);
    write(target, "previous");
    REQUIRE(gba3d::replace_file(target, data));
    CHECK(gba3d::read_exact(target, 3) == data);
    CHECK_FALSE(gba3d::read_exact(target, 2));
    CHECK_FALSE(gba3d::read_exact(target, 4));
}

TEST_CASE("automatic names keep the suffix even at the length limit") {
    TempDir dir;
    StateLibrary lib((dir.path / "quick.ss1").string(), "");
    std::string base(40, 'a');
    write(lib.path_of(base), "first");
    auto next = lib.unused_name(base);
    CHECK(StateLibrary::clean(next) == next);
    CHECK(next != base);
    write(lib.path_of(next), "second");
    CHECK(lib.unused_name(base) != next);
}

TEST_CASE("battery imports accept only cartridge sizes with or without the clock") {
    for (int n : {512, 8192, 32768, 65536, 131072}) {
        CHECK(gba3d::plausible_save_size(n));
        CHECK(gba3d::plausible_save_size(n + 16));
        CHECK_FALSE(gba3d::plausible_save_size(n + 1));
    }
    CHECK_FALSE(gba3d::plausible_save_size(0));
}

TEST_CASE("switching ROMs leaves the legacy save and states available on switching back") {
    TempDir dir;
    write(dir.path / "rom.gba", "abc");
    write(dir.path / "rom.sav", "old");
    write(dir.path / "rom.ss1", "quick");
    write(dir.path / "states/home.ss1", "home");
    gba3d::RomSlots slots;
    REQUIRE(slots.load(dir.path));
    CHECK(slots.save_path() == dir.path / "rom.sav");
    std::vector<uint8_t> rom{'a', 'b', 'c', 'd'};
    REQUIRE(slots.prepare(rom, "new.gba", {}).empty());
    auto second = slots.rom_path();
    CHECK(second.parent_path() != dir.path);
    CHECK_FALSE(fs::exists(slots.save_path()));
    write(slots.save_path(), "new");
    REQUIRE(slots.commit());
    REQUIRE(slots.load(dir.path));
    CHECK(slots.rom_path() == second);
    rom.pop_back();
    REQUIRE(slots.prepare(rom, "renamed.gba", {}).empty());
    REQUIRE(slots.commit());
    REQUIRE(slots.load(dir.path));
    CHECK(slots.rom_path() == dir.path / "rom.gba");
    CHECK(gba3d::read_exact(slots.save_path(), 3) == std::vector<uint8_t>{'o', 'l', 'd'});
    CHECK(fs::exists(dir.path / "rom.ss1"));
    CHECK(fs::exists(dir.path / "states/home.ss1"));
    rom.push_back('d');
    REQUIRE(slots.prepare(rom, "again.gba", {}).empty());
    CHECK(slots.rom_path() == second);
    CHECK(gba3d::read_exact(slots.save_path(), 3) == std::vector<uint8_t>{'n', 'e', 'w'});
}

TEST_CASE("failed startup, bad imports and failed selection writes preserve the active battery file") {
    TempDir dir;
    gba3d::RomSlots slots;
    REQUIRE(slots.load(dir.path));
    std::vector<uint8_t> rom(20000, 1), save(512, 2);
    REQUIRE(slots.prepare(rom, "first.gba", save).empty());
    REQUIRE(slots.commit());
    auto active = slots.save_path();
    std::vector<uint8_t> invalid(100);
    CHECK_FALSE(slots.prepare({}, {}, invalid).empty());
    CHECK(slots.save_path() == active);
    std::vector<uint8_t> next(528, 3);
    REQUIRE(slots.prepare({}, {}, next).empty());
    CHECK(slots.save_path() != active);
    // Session open failed, so no commit. Reloading must still resolve to the original.
    REQUIRE(slots.load(dir.path));
    CHECK(slots.save_path() == active);
    REQUIRE(slots.prepare({}, {}, next).empty());
    fs::create_directory(dir.path / "rom.slots.tmp");
    CHECK_FALSE(slots.commit());
    REQUIRE(slots.load(dir.path));
    CHECK(slots.save_path() == active);
    CHECK(gba3d::read_exact(active, save.size()) == save);
    fs::remove(dir.path / "rom.slots.tmp");
    REQUIRE(slots.prepare({}, {}, next).empty());
    REQUIRE(slots.commit());
    REQUIRE(slots.load(dir.path));
    CHECK(gba3d::read_exact(slots.save_path(), next.size()) == next);
}

TEST_CASE("a ROM folder with a missing cartridge never donates its battery save to another ROM") {
    TempDir dir;
    write(dir.path / "rom-1/rom.sav", "orphan");
    gba3d::RomSlots slots;
    REQUIRE(slots.load(dir.path));
    std::vector<uint8_t> rom{1, 2, 3};
    REQUIRE(slots.prepare(rom, "new.gba", {}).empty());
    CHECK_FALSE(fs::exists(slots.save_path()));
    CHECK(fs::exists(dir.path / "rom-1/rom.sav"));
}

TEST_CASE("a damaged selection does not silently revert to the legacy save") {
    TempDir dir;
    write(dir.path / "rom.slots", "1\n2\nbad\n");
    gba3d::RomSlots slots;
    CHECK_FALSE(slots.load(dir.path));
}
