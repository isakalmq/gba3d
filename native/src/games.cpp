#include "games.hpp"

#include <map>
#include <memory>

#include "game_data.hpp"

namespace emerald {

namespace {
/// A game's compiled-in data files (game_data.hpp).
struct Files {
    const char* code;
    std::string_view data, tiles, objects, heights;
};

const std::vector<Files>& files() {
    static const std::vector<Files> all{
        {"BPEE", bpee_json, bpee_tiles_json, bpee_objects_json, bpee_heights_json},
    };
    return all;
}
}  // namespace

const Game* find_game(std::string_view code) {
    static std::map<std::string, std::unique_ptr<Game>, std::less<>> parsed;
    if (auto it = parsed.find(code); it != parsed.end()) return it->second.get();
    for (const auto& f : files()) {
        if (f.code != code) continue;
        auto g = std::make_unique<Game>();
        g->code = f.code;
        g->data = Data::parse(f.data);
        g->tiles = Tiles::parse(f.tiles, g->data);
        g->objects = ObjectMap::parse(object_types_json, f.objects, g->tiles.metatiles_in_primary);
        g->heights = Heights::parse(f.heights);
        return parsed.emplace(std::string(code), std::move(g)).first->second.get();
    }
    return nullptr;
}

std::vector<std::string> game_codes() {
    std::vector<std::string> out;
    for (const auto& f : files()) out.emplace_back(f.code);
    return out;
}

std::string unsupported_game(std::string_view code) {
    std::string known;
    for (const auto& c : game_codes()) known += (known.empty() ? "" : ", ") + c;
    std::string shown;
    for (char c : code) shown += c >= 0x20 && c < 0x7F ? c : '?';
    if (code.empty()) return "the file is too short to be a GBA ROM; gba3d has data for " + known + " (Pokémon Emerald, US: BPEE)";
    return "the ROM's game code is '" + shown + "'; gba3d has data for " + known + " (Pokémon Emerald, US: BPEE)";
}

std::string rom_game_code(std::span<const uint8_t> rom) {
    if (rom.size() < 0xB0) return "";
    return std::string(reinterpret_cast<const char*>(rom.data()) + 0xAC, 4);
}

}  // namespace emerald
