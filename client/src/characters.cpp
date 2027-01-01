#include "characters.hpp"

#include <string_view>

#include "asset_json.hpp"

using namespace godot;
using emerald::Tag;
using emerald::decode::optional;
using emerald::decode::required;
using emerald::decode::Unread;

namespace gba3d {

namespace {
struct LookFile : CharacterLook {
    std::map<std::string, std::string> colour_names;   // in hex, or the palette's
};
struct File {
    std::map<std::string, Color> palette;
    std::map<std::string, LookFile> looks;
    std::vector<std::string> player;
    std::map<std::string, std::string> plants;
};
constexpr auto fields(Tag<LookFile>) {
    using L = LookFile;
    return std::tuple{required("model", &L::model),   optional("colours", &L::colour_names),
                      optional("height", &L::height), optional("width", &L::width),
                      optional("still", &L::still),   optional("turns", &L::turns),
                      optional("mount", &L::mount),   Unread{"note"}};
}
constexpr auto fields(Tag<File>) {
    return std::tuple{optional("palette", &File::palette), required("looks", &File::looks),
                      optional("player", &File::player), optional("plants", &File::plants)};
}
}  // namespace

CharacterLooks CharacterLooks::load(const std::string& game_code) {
    auto file = load_game_json<File>("res://assets/characters/looks_", game_code, "character looks");
    CharacterLooks out;
    for (const auto& [gfx, l] : file.looks) {
        CharacterLook look = l;
        for (const auto& [material, name] : l.colour_names) {
            const auto of_palette = file.palette.find(name);
            if (of_palette != file.palette.end()) look.colours[material] = of_palette->second;
            else if (!decode_value(name, look.colours[material]))
                UtilityFunctions::push_error("looks of ", gfx.c_str(), ": no colour ", name.c_str());
        }
        out.by_gfx_[gfx] = std::move(look);
    }
    for (const auto& gfx : file.player)
        if (!out.by_gfx_.contains(gfx)) UtilityFunctions::push_error("player: no look ", gfx.c_str());
    out.player_ = std::move(file.player);
    out.plants_ = std::move(file.plants);
    return out;
}

const CharacterLook* CharacterLooks::for_gfx(const std::string& gfx) const {
    auto it = by_gfx_.find(gfx);
    return it != by_gfx_.end() ? &it->second : nullptr;
}

std::optional<CharacterLook> CharacterLooks::for_plant(const std::string& kind, const std::string& stage) const {
    auto it = plants_.find(stage);
    if (it == plants_.end()) return std::nullopt;
    CharacterLook look;
    look.model = it->second;
    look.still = true;
    constexpr std::string_view Kind = "{kind}";
    if (auto at = look.model.find(Kind); at != std::string::npos) look.model.replace(at, Kind.size(), kind);
    return look;
}

std::string CharacterLooks::player_gfx(int gender) const {
    if (player_.empty()) return "";
    size_t i = gender >= 0 && static_cast<size_t>(gender) < player_.size() ? static_cast<size_t>(gender) : 0;
    return player_[i];
}

const CharacterLook* CharacterLooks::for_player(int gender) const {
    std::string gfx = player_gfx(gender);
    return gfx.empty() ? nullptr : for_gfx(gfx);
}

}  // namespace gba3d
