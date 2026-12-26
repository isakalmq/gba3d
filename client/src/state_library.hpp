// The debug mode's savestate library: named states kept in a folder beside the quick state,
// each with a picture of the GBA screen, and the real-ROM tests' checkpoints (native/tests/rom.hpp,
// cached in build/rom-states) when they were made from the same ROM. No Godot here: the files,
// names and order only; GameSession saves and loads them and DebugPanel lists them.
#pragma once

#include <cstdint>
#include <filesystem>
#include <optional>
#include <string>
#include <vector>

namespace gba3d {

struct SavedState {
    /// The name shown and typed: the file's name without ".ss1".
    std::string name;
    std::string path;
    /// The picture of the GBA screen beside it (NAME.png); empty when there is none.
    std::string picture;
    /// One of the tests' checkpoints: listed, loaded, never overwritten or deleted here.
    bool checkpoint = false;
};

class StateLibrary {
public:
    /// The named states go in "states" beside the quick state's file; the checkpoints are looked
    /// for in "rom-states" beside the ROM.
    StateLibrary(const std::string& quick_state_path, const std::string& rom_path);

    const std::filesystem::path& folder() const { return folder_; }
    /// The saved states, newest first, then the checkpoints by name.
    std::vector<SavedState> list() const;
    /// Where a state of that name goes (the name already clean()).
    std::filesystem::path path_of(const std::string& name) const { return folder_ / (name + ".ss1"); }
    std::filesystem::path picture_of(const std::string& name) const { return folder_ / (name + ".png"); }
    /// Remove a saved state and its picture. False for a checkpoint or when it can't be removed.
    bool remove(const SavedState& state) const;
    /// A name that no saved state has yet: `base`, else "base 2", "base 3"...
    std::string unused_name(const std::string& base) const;

    /// A name that is safe as a file name everywhere: letters, digits, spaces, '-' and '_'
    /// kept, others dropped, trimmed, at most 40 characters; "state" when nothing is left.
    static std::string clean(const std::string& name);
    /// A map's name as a state's name: "LITTLEROOT_TOWN" -> "Littleroot Town".
    static std::string title(const std::string& map_name);
    /// The folder the real-ROM tests cache their checkpoints for this ROM in, under `root`:
    /// named by the ROM's 64-bit FNV-1a hash (its low 48 bits in hex) and the newest "-vN".
    /// Empty when there is none.
    static std::filesystem::path checkpoint_folder(const std::filesystem::path& root, const std::string& rom_path);

private:
    std::filesystem::path folder_;
    std::string rom_path_;
    mutable std::optional<std::filesystem::path> checkpoints_;   // found once: it reads the whole ROM
};

}  // namespace gba3d
