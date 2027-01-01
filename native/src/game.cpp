#include "game.hpp"

#include <map>
#include <memory>
#include <stdexcept>

#include "game_data.hpp"

namespace emerald {

namespace {

/// A game's compiled-in files (native/data), by game code.
struct Files {
    const char* code;
    std::string_view data, tiles, objects, heights;
};

const std::vector<Files>& all_files() {
    static const std::vector<Files> all = {
        {"BPEE", bpee_json, bpee_tiles_json, bpee_objects_json, bpee_heights_json},
    };
    return all;
}

const Files* files_for(std::string_view code) {
    for (const auto& f : all_files())
        if (code == f.code) return &f;
    return nullptr;
}

}  // namespace

struct GameLoader {
    static std::unique_ptr<Game> load(const Files& f) {
        std::unique_ptr<Game> g(new Game());
        g->code = f.code;
        g->data = Data::parse(f.data);
        if (g->data.game_code != g->code)
            throw std::runtime_error("the data for " + g->code + " says it is " + g->data.game_code);
        g->data.game = g.get();
        g->tiles = Tiles::parse(f.tiles, g->data);
        g->objects = ObjectMap::parse(object_types_json, f.objects, g->tiles.metatiles_in_primary);
        g->heights = Heights::parse(f.heights);
        g->ground_looks = parse_ground_looks(ground_looks_json, g->heights.ground_classes);
        g->grass_profiles = GrassProfiles::parse(ground_looks_json);
        return g;
    }
};

const Game* Game::find(std::string_view code) {
    static std::map<std::string, std::unique_ptr<Game>, std::less<>> loaded;
    if (auto it = loaded.find(code); it != loaded.end()) return it->second.get();
    const Files* f = files_for(code);
    if (!f) return nullptr;
    return loaded.emplace(std::string(code), GameLoader::load(*f)).first->second.get();
}

const Game& Game::of(const Data& d) {
    if (d.game) return *d.game;
    const Game* g = find(d.game_code);
    if (!g) throw std::out_of_range("no game files for " + d.game_code);
    return *g;
}

std::vector<std::string> Game::codes() {
    std::vector<std::string> out;
    for (const auto& f : all_files()) out.push_back(f.code);
    return out;
}

std::string Game::code_in(Memory& rom) {
    auto raw = rom.bytes(CodeAddress, 4);
    rom.clear_error();
    return std::string(raw.begin(), raw.end());
}

}  // namespace emerald
