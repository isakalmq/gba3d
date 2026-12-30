#include "persistence.hpp"

#include <algorithm>
#include <array>
#include <charconv>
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

fs::path RomSlots::battery(bool imported) const { return folder() / (imported ? "import.sav" : "rom.sav"); }
fs::path RomSlots::save_path() const { return battery(imported_); }

static bool number(std::string_view text, unsigned& value) {
    auto end = text.data() + text.size();
    auto result = std::from_chars(text.data(), end, value);
    return result.ec == std::errc{} && result.ptr == end;
}

// Earlier previews kept the last ROM and every imported save selection together.
// Read that index only for folders that haven't acquired their own marker yet.
static std::optional<unsigned> legacy(const fs::path& root, unsigned slot, bool& imported) {
    std::ifstream in(root / "rom.slots");
    unsigned last, id;
    std::string line;
    if (!std::getline(in, line) || !number(line, last)) return {};
    imported = false;
    while (std::getline(in, line)) {
        if (!number(line, id)) return {};
        if (id == slot) imported = true;
    }
    if (in.bad()) return {};
    return last;
}

bool RomSlots::load(const fs::path& root) {
    *this = RomSlots{};
    root_ = root;
    std::error_code ec;
    if (fs::exists(root / "last_rom", ec)) {
        std::ifstream in(root / "last_rom");
        std::string line;
        if (!std::getline(in, line) || !number(line, current_) || in.peek() != EOF || in.bad()) return false;
    } else {
        if (ec) return false;
        if (fs::exists(root / "rom.slots", ec)) {
            auto last = legacy(root, 0, imported_);
            if (!last) return false;
            current_ = *last;
        }
        if (ec) return false;
    }
    last_ = current_;
    return select_save();
}

bool RomSlots::select_save() {
    recovery_ = false;
    imported_ = false;
    std::error_code ec;
    const bool original = fs::exists(battery(false), ec);
    if (!ec) {
        const bool imported = fs::exists(battery(true), ec);
        if (!ec && !original && !imported) return true;
        auto marker = folder() / "active_save";
        if (!ec && fs::exists(marker, ec)) {
            auto bytes = read_exact(marker, 1);
            // '-' means there was no battery file before staging a first import.
            if (bytes && ((*bytes)[0] == '-' || ((*bytes)[0] == '0' && original))) return true;
            if (bytes && (*bytes)[0] == '1' && imported) {
                imported_ = true;
                return true;
            }
        } else if (!ec) {
            if (!imported) return true;
            if (legacy(root_, current_, imported_) && (imported_ || original)) return true;
        }
    }
    recovery_ = true;
    return false;
}

bool RomSlots::recover(bool imported) {
    std::error_code ec;
    if (!recovery_ || !fs::is_regular_file(battery(imported), ec)) return false;
    imported_ = imported;
    recovery_ = false;
    return true;
}

static bool write_text(const fs::path& path, std::string_view text) {
    return replace_file(path, {reinterpret_cast<const uint8_t*>(text.data()), text.size()});
}

bool RomSlots::commit() const {
    if (recovery_) return false;
    auto last = root_ / "last_rom";
    if (!write_text(last, std::to_string(current_))) return false;
    if (write_text(folder() / "active_save", imported_ ? "1" : "0")) return true;
    // Keep Continue on the previous ROM if publishing the battery selection failed.
    if (last_) write_text(last, std::to_string(*last_));
    else {
        std::error_code ec;
        fs::remove(last, ec);
    }
    return false;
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
        if (!select_save()) return "Choose the save to recover for this ROM.";
        if (!write_text(name_path(), name)) return "Could not store the ROM name.";
    }
    if (recovery_) return "Choose the save to recover for this ROM.";
    if (!save.empty()) {
        // Pin the original selection before staging a second file, even on first import.
        std::error_code ec;
        auto previous = fs::exists(save_path(), ec) ? (imported_ ? "1" : "0") : "-";
        if (ec || !write_text(folder() / "active_save", previous)) return "Could not preserve the current save.";
        imported_ = !imported_;
        if (!replace_file(save_path(), save)) return "Could not store the save file.";
    }
    return "";
}

}  // namespace gba3d
