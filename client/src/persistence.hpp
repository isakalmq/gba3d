// Desktop and web share these files. The launcher flushes user:// after a successful change.
#pragma once

#include <cstdint>
#include <filesystem>
#include <optional>
#include <set>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace gba3d {

bool replace_file(const std::filesystem::path& path, std::span<const uint8_t> bytes);
std::optional<std::vector<uint8_t>> read_exact(const std::filesystem::path& path, size_t size);
bool plausible_save_size(int64_t size);

/// Slot zero is the original user://rom.gba and rom.sav. Each additional ROM gets a folder
/// of its own, including its quick and named states. An import alternates between two battery
/// files so the emulator can open the candidate before we commit the selection.
class RomSlots {
public:
    bool load(const std::filesystem::path& root);
    std::string prepare(std::span<const uint8_t> rom, std::string_view name, std::span<const uint8_t> save);
    bool commit() const;

    std::filesystem::path rom_path() const { return folder() / "rom.gba"; }
    std::filesystem::path name_path() const { return folder() / "rom.name"; }
    std::filesystem::path save_path() const;

private:
    std::filesystem::path folder() const;
    std::filesystem::path root_;
    unsigned current_ = 0;
    std::set<unsigned> alternate_;
};

}  // namespace gba3d
