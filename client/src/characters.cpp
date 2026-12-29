#include "characters.hpp"

#include <cctype>
#include <string_view>

#include <nlohmann/json.hpp>

#include <godot_cpp/classes/file_access.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

using namespace godot;

namespace gba3d {

namespace {
/// "edba99" (or "#edba99"), or nothing if it isn't six hex digits.
std::optional<Color> hex(const std::string& s) {
    std::string h = !s.empty() && s[0] == '#' ? s.substr(1) : s;
    if (h.size() != 6) return std::nullopt;
    for (char c : h)
        if (!std::isxdigit(static_cast<unsigned char>(c))) return std::nullopt;
    return Color::html(String(h.c_str()));
}
}  // namespace

std::optional<CharacterLooks> CharacterLooks::parse(const std::string& text, std::string& error) {
    // no exceptions: the web build aborts on a throw
    auto f = nlohmann::json::parse(text, nullptr, false);
    if (f.is_discarded() || !f.is_object()) return error = "not a JSON object", std::nullopt;
    CharacterLooks out;
    std::map<std::string, Color> palette;
    if (auto p = f.find("palette"); p != f.end() && p->is_object())
        for (const auto& [name, v] : p->items()) {
            auto c = v.is_string() ? hex(v.get<std::string>()) : std::nullopt;
            if (!c) return error = "palette colour " + name + " isn't hex", std::nullopt;
            palette[name] = *c;
        }
    auto looks = f.find("looks");
    if (looks == f.end() || !looks->is_object()) return error = "no looks", std::nullopt;
    for (const auto& [gfx, l] : looks->items()) {
        auto model = l.find("model");
        if (!l.is_object() || model == l.end() || !model->is_string()) return error = gfx + ": no model", std::nullopt;
        CharacterLook look;
        look.model = model->get<std::string>();
        if (auto cs = l.find("colours"); cs != l.end() && cs->is_object())
            for (const auto& [material, v] : cs->items()) {
                if (!v.is_string()) return error = gfx + ": colour " + material + " isn't a string", std::nullopt;
                auto s = v.get<std::string>();
                auto named = palette.find(s);
                auto c = named != palette.end() ? std::optional(named->second) : hex(s);
                if (!c)
                    return error = gfx + ": colour " + material + " is neither hex nor in the palette", std::nullopt;
                look.colours[material] = *c;
            }
        if (auto h = l.find("height"); h != l.end() && h->is_number()) look.height = h->get<float>();
        if (auto w = l.find("width"); w != l.end() && w->is_number()) look.width = w->get<float>();
        if (auto s = l.find("still"); s != l.end() && s->is_boolean()) look.still = s->get<bool>();
        if (auto t = l.find("turns"); t != l.end() && t->is_boolean()) look.turns = t->get<bool>();
        if (auto r = l.find("reflection"); r != l.end()) {
            using Reflection = CharacterLook::Reflection;
            if (*r == "too") look.reflection = Reflection::Too;
            else if (*r == "only") look.reflection = Reflection::Only;
            else return error = gfx + ": reflection is neither too nor only", std::nullopt;
        }
        if (auto m = l.find("mount"); m != l.end() && m->is_string()) look.mount = m->get<std::string>();
        out.by_gfx_[gfx] = std::move(look);
    }
    if (auto p = f.find("player"); p != f.end() && p->is_array())
        for (const auto& v : *p) {
            if (!v.is_string() || !out.by_gfx_.contains(v.get<std::string>()))
                return error = "player: not a look", std::nullopt;
            out.player_.push_back(v.get<std::string>());
        }
    if (auto p = f.find("plants"); p != f.end() && p->is_object())
        for (const auto& [stage, model] : p->items()) {
            if (!model.is_string()) return error = "plants: " + stage + " isn't a model", std::nullopt;
            out.plants_[stage] = model.get<std::string>();
        }
    return out;
}

CharacterLooks CharacterLooks::load(const std::string& game_code) {
    std::string code = game_code;
    for (auto& c : code) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    String path = String("res://assets/characters/looks_") + code.c_str() + ".json";
    if (!FileAccess::file_exists(path)) {
        UtilityFunctions::push_warning("no character looks for ", game_code.c_str(), " (", path, ")");
        return {};
    }
    std::string error;
    auto looks = parse(FileAccess::get_file_as_string(path).utf8().get_data(), error);
    if (!looks) {
        UtilityFunctions::push_error(path, ": ", error.c_str());
        return {};
    }
    return std::move(*looks);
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
