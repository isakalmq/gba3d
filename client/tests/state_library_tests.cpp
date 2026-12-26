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
