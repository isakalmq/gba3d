#include "persistence.hpp"

#include <algorithm>
#include <array>
#include <fstream>

namespace fs = std::filesystem;

namespace gba3d {

bool replace_file(const fs::path& path, std::span<const uint8_t> bytes) {
    fs::path tmp = path;
    tmp += ".tmp";
    std::ofstream out(tmp, std::ios::binary | std::ios::trunc);
    if (!out) return false;
    out.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    out.close();
    std::error_code ec;
    if (out) {
        fs::rename(tmp, path, ec);
        if (!ec) return true;
    }
    fs::remove(tmp, ec);
    return false;
}

std::optional<std::vector<uint8_t>> read_exact(const fs::path& path, size_t size) {
    std::ifstream in(path, std::ios::binary);
    std::vector<uint8_t> bytes(size);
    if (!in.read(reinterpret_cast<char*>(bytes.data()), static_cast<std::streamsize>(size)) ||
        in.peek() != std::char_traits<char>::eof() || in.bad())
        return std::nullopt;
    return bytes;
}

bool plausible_save_size(int64_t size) {
    for (int n : {512, 8192, 32768, 65536, 131072})
        if (size == n || size == n + 16) return true;
    return false;
}

fs::path RomSlots::folder() const { return current_ == 0 ? root_ : root_ / ("rom-" + std::to_string(current_)); }

fs::path RomSlots::save_path() const { return folder() / (alternate_.contains(current_) ? "import.sav" : "rom.sav"); }

// The first number selects the ROM. The remaining numbers list slots using import.sav.
bool RomSlots::load(const fs::path& root) {
    root_ = root;
    current_ = 0;
    alternate_.clear();
    std::error_code ec;
    auto path = root_ / "rom.slots";
    if (!fs::exists(path, ec)) return !ec;
    std::ifstream in(path);
    if (!(in >> current_)) return false;
    while (in >> std::ws && !in.eof()) {
        unsigned slot;
        if (!(in >> slot)) return false;
        alternate_.insert(slot);
    }
    return in.eof() && !in.bad();
}

static bool write_text(const fs::path& path, std::string_view text) {
    return replace_file(path, {reinterpret_cast<const uint8_t*>(text.data()), text.size()});
}

bool RomSlots::commit() const {
    std::string text = std::to_string(current_) + "\n";
    for (auto slot : alternate_) text += std::to_string(slot) + "\n";
    return write_text(root_ / "rom.slots", text);
}

// Compare in chunks so a second complete ROM needn't fit in the browser heap.
static std::optional<bool> same_rom(const fs::path& path, std::span<const uint8_t> bytes) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return std::nullopt;
    std::array<uint8_t, 16384> block;
    while (!bytes.empty()) {
        auto n = std::min(block.size(), bytes.size());
        in.read(reinterpret_cast<char*>(block.data()), n);
        if (in.bad()) return std::nullopt;
        if (!in || !std::equal(block.begin(), block.begin() + n, bytes.begin())) return false;
        bytes = bytes.subspan(n);
    }
    in.peek();
    if (in.bad()) return std::nullopt;
    return in.eof();
}

std::string RomSlots::prepare(std::span<const uint8_t> rom, std::string_view name, std::span<const uint8_t> save) {
    if (!save.empty() && !plausible_save_size(save.size())) return "Invalid battery save size.";
    if (!rom.empty()) {
        // Compare the actual bytes, including for a legacy ROM picked again under a new name.
        std::error_code ec;
        for (current_ = 0;; ++current_) {
            if (!fs::exists(rom_path(), ec)) {
                if (ec) return "Could not check the stored ROM.";
                // Leave the legacy folder alone even if only its save remains.
                if (current_ == 0 || fs::exists(folder(), ec)) continue;
                if (ec) return "Could not check the ROM folder.";
                fs::create_directories(folder(), ec);
                if (ec || !replace_file(rom_path(), rom)) return "Could not store the ROM.";
                break;
            }
            auto same = same_rom(rom_path(), rom);
            if (!same) return "Could not read the stored ROM.";
            if (*same) break;
        }
        if (!write_text(name_path(), name)) return "Could not store the ROM name.";
    }
    if (!save.empty()) {
        if (!alternate_.erase(current_)) alternate_.insert(current_);
        if (!replace_file(save_path(), save)) return "Could not store the save file.";
    }
    return "";
}

}  // namespace gba3d
