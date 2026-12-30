#include "doctest/doctest.h"
#include "persistence.hpp"
#include "temp_dir.hpp"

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
    fs::create_directory(dir.path / "last_rom.tmp");
    CHECK_FALSE(slots.commit());
    REQUIRE(slots.load(dir.path));
    CHECK(slots.save_path() == active);
    CHECK(gba3d::read_exact(active, save.size()) == save);
    fs::remove(dir.path / "last_rom.tmp");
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

TEST_CASE("a damaged Continue shortcut still allows reopening a ROM and its imported save") {
    TempDir dir;
    gba3d::RomSlots slots;
    REQUIRE(slots.load(dir.path));
    std::vector<uint8_t> rom{1, 2}, save(512, 7);
    REQUIRE(slots.prepare(rom, "first.gba", save).empty());
    REQUIRE(slots.commit());
    auto active = slots.save_path();
    write(dir.path / "last_rom", "");
    CHECK_FALSE(slots.load(dir.path));
    REQUIRE(slots.prepare(rom, "again.gba", {}).empty());
    CHECK(slots.save_path() == active);
    REQUIRE(slots.commit());
    REQUIRE(slots.load(dir.path));
    CHECK(gba3d::read_exact(slots.save_path(), save.size()) == save);
}

TEST_CASE("a damaged preview index can be recovered without losing either file") {
    TempDir dir;
    write(dir.path / "rom.slots", "");
    write(dir.path / "rom-1/rom.gba", "abc");
    write(dir.path / "rom-1/import.sav", "A");
    write(dir.path / "rom-1/rom.sav", "B");
    gba3d::RomSlots slots;
    CHECK_FALSE(slots.load(dir.path));
    std::vector<uint8_t> rom{'a', 'b', 'c'}, save(512, 3);
    CHECK_FALSE(slots.prepare(rom, "first.gba", save).empty());
    REQUIRE(slots.needs_recovery());
    CHECK_FALSE(slots.commit());
    REQUIRE(slots.recover(true));
    REQUIRE(slots.commit());
    REQUIRE(slots.load(dir.path));
    CHECK(slots.save_path() == dir.path / "rom-1/import.sav");
    CHECK(gba3d::read_exact(slots.save_path(), 1) == std::vector<uint8_t>{'A'});
    CHECK(gba3d::read_exact(slots.battery(false), 1) == std::vector<uint8_t>{'B'});
}

TEST_CASE("migrating one preview ROM keeps the others available even if its own marker breaks") {
    TempDir dir;
    write(dir.path / "rom.slots", "1\n1\n2\n");
    write(dir.path / "rom-1/rom.gba", "a");
    write(dir.path / "rom-2/rom.gba", "b");
    write(dir.path / "rom-1/import.sav", "first");
    write(dir.path / "rom-2/import.sav", "second");
    gba3d::RomSlots slots;
    REQUIRE(slots.load(dir.path));
    CHECK(slots.save_path() == dir.path / "rom-1/import.sav");
    REQUIRE(slots.commit());
    write(dir.path / "rom-1/active_save", "bad");
    CHECK_FALSE(slots.load(dir.path));
    CHECK(slots.needs_recovery());
    CHECK_FALSE(slots.recover(false));
    std::vector<uint8_t> rom{'b'};
    REQUIRE(slots.prepare(rom, "second.gba", {}).empty());
    CHECK(slots.save_path() == dir.path / "rom-2/import.sav");
    REQUIRE(slots.commit());
    REQUIRE(slots.load(dir.path));
    CHECK(slots.save_path() == dir.path / "rom-2/import.sav");
}

TEST_CASE("failed battery marker write restores the previous Continue shortcut") {
    TempDir dir;
    write(dir.path / "rom.gba", "a");
    gba3d::RomSlots slots;
    REQUIRE(slots.load(dir.path));
    std::vector<uint8_t> rom{'b'};
    REQUIRE(slots.prepare(rom, "second.gba", {}).empty());
    fs::create_directory(slots.rom_path().parent_path() / "active_save.tmp");
    CHECK_FALSE(slots.commit());
    REQUIRE(slots.load(dir.path));
    CHECK(slots.rom_path() == dir.path / "rom.gba");
}

TEST_CASE("a first import can be retried after failing to commit the shortcut") {
    TempDir dir;
    gba3d::RomSlots slots;
    std::vector<uint8_t> rom{1}, save(512, 2);
    REQUIRE(slots.load(dir.path));
    REQUIRE(slots.prepare(rom, "first.gba", save).empty());
    fs::create_directory(dir.path / "last_rom.tmp");
    CHECK_FALSE(slots.commit());
    fs::remove(dir.path / "last_rom.tmp");
    REQUIRE(slots.load(dir.path));
    REQUIRE(slots.prepare(rom, "first.gba", save).empty());
    REQUIRE(slots.commit());
    REQUIRE(slots.load(dir.path));
    CHECK(gba3d::read_exact(slots.save_path(), save.size()) == save);
}
