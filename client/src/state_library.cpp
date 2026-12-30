#include "state_library.hpp"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <fstream>
#include <iterator>

namespace fs = std::filesystem;

namespace gba3d {

namespace {

constexpr const char* Extension = ".ss1";
constexpr size_t MaxName = 40;

bool is_digit(char c) { return std::isdigit(static_cast<unsigned char>(c)) != 0; }

/// The .ss1 files in a folder, as states (with their pictures when there are some).
std::vector<std::pair<SavedState, fs::file_time_type>> states_in(const fs::path& dir, bool checkpoint) {
    std::vector<std::pair<SavedState, fs::file_time_type>> found;
    std::error_code ec;
    if (dir.empty() || !fs::is_directory(dir, ec)) return found;
    for (const auto& entry : fs::directory_iterator(dir, ec)) {
        if (!entry.is_regular_file(ec) || entry.path().extension() != Extension) continue;
        SavedState s;
        s.name = entry.path().stem().string();
        // a checkpoint made from a save is named after the save's hash too: "Finished-1055..."
        if (auto dash = s.name.rfind('-'); checkpoint && dash != std::string::npos && dash + 1 < s.name.size() &&
                                           std::all_of(s.name.begin() + dash + 1, s.name.end(), is_digit))
            s.name.resize(dash);
        s.path = entry.path().string();
        fs::path picture = fs::path(entry.path()).replace_extension(".png");
        if (fs::exists(picture, ec)) s.picture = picture.string();
        s.checkpoint = checkpoint;
        found.emplace_back(std::move(s), entry.last_write_time(ec));
    }
    return found;
}

}  // namespace

StateLibrary::StateLibrary(const std::string& quick_state_path, const std::string& rom_path)
    : folder_(fs::path(quick_state_path).parent_path() / "states"), rom_path_(rom_path) {}

std::vector<SavedState> StateLibrary::list() const {
    auto saved = states_in(folder_, false);
    std::sort(saved.begin(), saved.end(), [](const auto& a, const auto& b) {
        return a.second != b.second ? a.second > b.second : a.first.name < b.first.name;
    });
    std::vector<SavedState> out;
    for (auto& s : saved) out.push_back(std::move(s.first));
    if (!rom_path_.empty()) {
        if (!checkpoints_)
            checkpoints_ = checkpoint_folder(fs::path(rom_path_).parent_path() / "rom-states", rom_path_);
        auto tests = states_in(*checkpoints_, true);
        std::sort(tests.begin(), tests.end(), [](const auto& a, const auto& b) { return a.first.name < b.first.name; });
        for (auto& s : tests) out.push_back(std::move(s.first));
    }
    return out;
}

bool StateLibrary::remove(const SavedState& state) const {
    if (state.checkpoint) return false;
    std::error_code ec;
    bool removed = fs::remove(state.path, ec) && !ec;
    if (removed && !state.picture.empty()) fs::remove(state.picture, ec);
    return removed;
}

std::string StateLibrary::unused_name(const std::string& base) const {
    std::string name = clean(base);
    std::error_code ec;
    for (int n = 2; fs::exists(path_of(name), ec); ++n) {
        auto suffix = " " + std::to_string(n);
        name = clean(clean(base).substr(0, MaxName - suffix.size())) + suffix;
    }
    return name;
}

std::string StateLibrary::title(const std::string& map_name) {
    std::string out;
    bool word_start = true;
    for (char c : map_name) {
        auto u = static_cast<unsigned char>(c);
        if (c == '_' || c == ' ') {
            if (!out.empty() && out.back() != ' ') out += ' ';
            word_start = true;
        } else {
            out += static_cast<char>(word_start ? std::toupper(u) : std::tolower(u));
            word_start = false;
        }
    }
    while (!out.empty() && out.back() == ' ') out.pop_back();
    return out;
}

std::string StateLibrary::clean(const std::string& name) {
    std::string out;
    for (char c : name) {
        auto u = static_cast<unsigned char>(c);
        if (std::isalnum(u) || c == '-' || c == '_') out += c;
        else if (std::isspace(u) && !out.empty() && out.back() != ' ') out += ' ';
    }
    if (out.size() > MaxName) out.resize(MaxName);
    while (!out.empty() && out.back() == ' ') out.pop_back();
    return out.empty() ? "state" : out;
}

fs::path StateLibrary::checkpoint_folder(const fs::path& root, const std::string& rom_path) {
    std::error_code ec;
    if (!fs::is_directory(root, ec)) return {};   // no tests run here (a browser): skip reading the ROM
    // the same name as native/tests/rom.cpp's cache_dir()
    std::ifstream in(rom_path, std::ios::binary);
    if (!in) return {};
    uint64_t h = 0xcbf29ce484222325ull;
    for (auto it = std::istreambuf_iterator<char>(in); it != std::istreambuf_iterator<char>(); ++it)
        h = (h ^ static_cast<uint8_t>(*it)) * 0x100000001b3ull;
    char prefix[24];
    std::snprintf(prefix, sizeof prefix, "%012llx-v", static_cast<unsigned long long>(h & 0xFFFFFFFFFFFFull));
    fs::path best;
    int best_version = -1;
    for (const auto& entry : fs::directory_iterator(root, ec)) {
        std::string name = entry.path().filename().string();
        if (!entry.is_directory(ec) || name.rfind(prefix, 0) != 0) continue;
        std::string digits = name.substr(std::char_traits<char>::length(prefix));
        if (digits.empty() || digits.size() > 6 || !std::all_of(digits.begin(), digits.end(), is_digit)) continue;
        int version = std::stoi(digits);
        if (version > best_version) best_version = version, best = entry.path();
    }
    return best;
}

}  // namespace gba3d
