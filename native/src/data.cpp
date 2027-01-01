#include "data.hpp"

#include <algorithm>
#include <cstdio>
#include <stdexcept>

#include "nlohmann/json.hpp"

namespace emerald {

const char* weather_kind_name(WeatherKind k) {
    constexpr const char* Names[WeatherKindCount] = {"none",     "clouds", "rain",    "thunderstorm",
                                                     "downpour", "snow",   "ash",     "sandstorm",
                                                     "fog",      "shade",  "drought", "underwater"};
    return Names[static_cast<int>(k)];
}

const char* emote_name(Emote e) {
    constexpr const char* Names[EmoteCount] = {"none", "exclamation", "question", "heart"};
    return Names[static_cast<int>(e)];
}

using Json = nlohmann::ordered_json;   // document order: the first name for a value wins

Data Data::parse(std::string_view text) {
    Json root = Json::parse(text.begin(), text.end());
    Data d;
    d.game_code = root.at("game_code").get<std::string>();
    for (auto& [name, v] : root.at("symbols").items()) {
        d.sym[name] = v.at("addr").get<uint32_t>();
        d.sym_sizes[name] = v.value("size", 0u);
    }
    for (auto& [name, v] : root.at("tilesets").items()) d.tileset_names.try_emplace(v.get<uint32_t>(), name);
    for (auto& [name, v] : root.at("constants").items()) d.constants[name] = v.get<int>();
    for (auto& [name, v] : root.at("metatile_behaviors").items()) {
        int value = v.get<int>();
        d.mb[name] = value;
        d.mb_names.try_emplace(value, name);
    }
    for (auto& v : root.at("surfable_behaviors")) d.surfable.insert(v.get<int>());
    for (auto& v : root.at("encounter_behaviors")) d.encounter.insert(v.get<int>());
    for (auto& v : root.at("reflective_behaviors")) d.reflective.insert(v.get<int>());
    for (auto& [name, v] : root.at("object_gfx").items()) d.gfx_names.try_emplace(v.get<int>(), name);
    for (auto& [name, v] : root.at("movement_actions").items()) d.movement_actions[name] = v.get<int>();
    const std::pair<const char*, Dir> ways[] = {
        {"DOWN", Dir::South}, {"UP", Dir::North}, {"LEFT", Dir::West}, {"RIGHT", Dir::East}};
    for (auto& [name, dir] : ways) {
        d.ledge_jumps[d.movement_actions.at(std::string("JUMP_2_") + name)] = dir;
        d.mount_jumps[d.movement_actions.at(std::string("JUMP_SPECIAL_") + name)] = dir;
    }
    for (auto& [id, frames] : root.at("step_frames").items()) d.step_frames[std::stoi(id)] = frames.get<int>();
    for (auto& [key, v] : root.at("maps").items()) {
        auto dot = key.find('.');
        if (dot == std::string::npos) throw std::runtime_error("bad map key " + key);
        d.maps[{std::stoi(key.substr(0, dot)), std::stoi(key.substr(dot + 1))}] = v.get<std::string>();
    }
    for (auto& [key, v] : root.at("charmap").items())
        d.charset.chars[std::stoi(key, nullptr, 16)] = v.get<std::string>();
    for (auto& [key, v] : root.at("keypad_icons").items())
        d.charset.keypad_icons[std::stoi(key, nullptr, 16)] = v.get<std::string>();
    for (auto& v : root.at("start_menu_actions")) d.start_menu_actions.push_back(v.get<std::string>());
    for (auto& v : root.at("start_menu_callbacks")) d.start_menu_callbacks.insert(d.symbol(v.get<std::string>()));
    for (auto& v : root.at("yes_no")) d.yes_no.push_back(v.get<std::string>());
    for (auto& [name, v] : root.at("save_info_labels").items()) d.save_info_labels[name] = v.get<std::string>();
    for (auto& v : root.at("map_sections")) d.map_sections.push_back(v.get<std::string>());
    for (auto& v : root.at("map_popup_themes")) d.map_popup_themes.push_back(v.get<std::string>());
    for (auto& v : root.at("fly_out_steps")) d.fly_out_steps.push_back(v.get<std::string>());
    for (auto& v : root.at("fly_in_steps")) d.fly_in_steps.push_back(v.get<std::string>());
    for (auto& v : root.at("hoenn_dex")) d.regional_dex.push_back(v.get<int>());
    {
        const Json& m = root.at("ground_marks");
        auto dir = [](const Json& v) {
            static const std::map<std::string, Dir> names{
                {"south", Dir::South}, {"north", Dir::North}, {"west", Dir::West}, {"east", Dir::East}};
            return names.at(v.get<std::string>());
        };
        static const std::map<std::string, MarkKind> kinds{{"footprints", MarkKind::Footprints},
                                                           {"deep_footprints", MarkKind::DeepFootprints},
                                                           {"tire_tracks", MarkKind::TireTracks},
                                                           {"ripple", MarkKind::Ripple}};
        for (auto& [name, kind] : m.at("templates").items())
            d.marks.templates[d.symbol(name)] = kinds.at(kind.get<std::string>());
        for (auto& v : m.at("footprint_dirs")) d.marks.footprint_dirs.push_back(dir(v));
        for (auto& v : m.at("tire_track_edges")) d.marks.tire_track_edges.emplace_back(dir(v.at(0)), dir(v.at(1)));
        for (auto& v : m.at("ripple_frames")) d.marks.ripple_frames.push_back(v.get<int>());
        for (auto& v : m.at("ripple_images")) d.marks.ripple_images.push_back(v.get<int>());
        if (d.marks.ripple_images.size() != d.marks.ripple_frames.size())
            throw std::runtime_error("ground_marks: a ripple picture for each frame");
        d.marks.track_timer = m.at("track_timer").get<int>();
        d.marks.track_flicker_from = m.at("track_flicker_from").get<int>();
        d.marks.track_frames = m.at("track_frames").get<int>();
    }
    {
        const Json& c = root.at("clouds");
        d.clouds.sprite_template = d.symbol(c.at("template").get<std::string>());
        d.clouds.step_timer = c.at("step_timer").get<int>();
        d.clouds.step_frames = std::max(1, c.at("step_frames").get<int>());
        d.clouds.step_pixels = c.at("step_pixels").get<int>();
    }
    {
        const Json& w = root.at("weather");
        std::map<std::string, WeatherKind> names;
        for (int i = 0; i < WeatherKindCount; i++)
            names.emplace(weather_kind_name(static_cast<WeatherKind>(i)), static_cast<WeatherKind>(i));
        for (auto& [number, name] : w.at("kinds").items())
            d.weather.kinds[std::stoi(number)] = names.at(name.get<std::string>());
        d.weather.most_drops = std::max(1, w.at("most_drops").get<int>());
        d.weather.dark_step = w.at("dark_step").get<int>();
        d.weather.flash_step = w.at("flash_step").get<int>();
        d.weather.glare_step = w.at("glare_step").get<int>();
        if (d.weather.dark_step <= 0 || d.weather.flash_step <= d.weather.dark_step || d.weather.glare_step >= 0)
            throw std::runtime_error("weather: a drought's step below 0, then rain's dark, then lightning");
        d.weather.haze_blend = std::max(1, w.at("haze_blend").get<int>());
        d.weather.fading_in = w.at("fading_in").get<int>();
    }
    {
        const Json& m = root.at("surf_mount");
        d.surf_mount.sprite_template = d.symbol(m.at("template").get<std::string>());
        d.surf_mount.state = m.at("state").get<int>();
        d.surf_mount.ridden_state = m.at("ridden_state").get<int>();
        d.surf_mount.alone_state = m.at("alone_state").get<int>();
        d.surf_mount.velocity = m.at("velocity").get<int>();
        d.surf_mount.timer = m.at("timer").get<int>();
        d.surf_mount.interval = m.at("interval").get<int>();
        for (auto& v : m.at("interval_masks")) d.surf_mount.interval_masks.push_back(v.get<int>());
    }
    {
        const Json& p = root.at("plants");
        d.plants.movement_type = p.at("movement_type").get<int>();
        for (auto& v : p.at("stages")) d.plants.stages.push_back(v.get<std::string>());
        for (auto& [kind, address] : p.at("images").items()) d.plants.kinds[address.get<uint32_t>()] = kind;
    }
    {
        const Json& e = root.at("emotes");
        std::map<std::string, Emote> names;
        for (int i = 0; i < EmoteCount; i++) names[emote_name(static_cast<Emote>(i))] = static_cast<Emote>(i);
        for (auto& name : e.at("templates")) d.emotes.templates.insert(d.symbol(name.get<std::string>()));
        d.emotes.local_id = e.at("local_id").get<int>();
        d.emotes.map_num = e.at("map_num").get<int>();
        d.emotes.map_group = e.at("map_group").get<int>();
        d.emotes.effect = e.at("effect").get<int>();
        for (auto& [number, name] : e.at("kinds").items())
            d.emotes.kinds[std::stoi(number)] = names.at(name.get<std::string>());
    }
    d.buried_movement_type = root.at("buried").at("movement_type").get<int>();
    d.buried_trainer_type = root.at("buried").at("trainer_type").get<int>();
    for (auto& [name, v] : root.at("symbols").items()) {
        uint32_t addr = v.at("addr").get<uint32_t>();
        if (addr >= 0x08000000 && addr < 0x0A000000) d.code_names_.try_emplace(addr, name);
    }
    // everything the bridge reads, so a gap shows now and not in the middle of a game
    std::string missing;
    auto need = [&](auto& map, const char* name, auto& field, const char* kind) {
        if (auto it = map.find(name); it != map.end()) field = it->second;
        else missing += std::string(missing.empty() ? "" : ", ") + kind + " " + name;
    };
#define EMERALD_RESOLVE(name)                     \
    need(d.sym, #name, d.symbols.name, "symbol"); \
    d.sizes.name = d.sym_sizes[#name];
    EMERALD_SYMBOLS(EMERALD_RESOLVE)
#undef EMERALD_RESOLVE
#define EMERALD_RESOLVE(name) need(d.constants, #name, d.consts.name, "constant");
    EMERALD_CONSTANTS(EMERALD_RESOLVE)
#undef EMERALD_RESOLVE
    for (const char* label : {"player", "badges", "pokedex", "time"})
        if (!d.save_info_labels.contains(label))
            missing += std::string(missing.empty() ? "" : ", ") + "save info label " + label;
    if (!missing.empty()) throw std::runtime_error("game data for " + d.game_code + " lacks " + missing);
    return d;
}

uint32_t Data::symbol(const std::string& name) const {
    auto it = sym.find(name);
    if (it == sym.end()) throw std::out_of_range("no symbol " + name);
    return it->second;
}

uint32_t Data::sym_size(const std::string& name) const {
    auto it = sym_sizes.find(name);
    if (it == sym_sizes.end()) throw std::out_of_range("no symbol " + name);
    return it->second;
}

int Data::constant(const std::string& name) const {
    auto it = constants.find(name);
    if (it == constants.end()) throw std::out_of_range("no constant " + name);
    return it->second;
}

int Data::behavior(const std::string& name) const {
    auto it = mb.find(name);
    if (it == mb.end()) throw std::out_of_range("no metatile behavior " + name);
    return it->second;
}

std::optional<std::string> Data::char_of(int code) const {
    auto it = charset.chars.find(code);
    if (it == charset.chars.end()) return std::nullopt;
    return it->second;
}

std::string Data::map_name(int group, int num) const {
    auto it = maps.find({group, num});
    if (it != maps.end()) return it->second;
    return "MAP_" + std::to_string(group) + "_" + std::to_string(num);
}

std::string Data::code_name(uint32_t addr) const {
    auto it = code_names_.find(addr & ~1u);
    if (it != code_names_.end()) return it->second;
    char buf[16];
    std::snprintf(buf, sizeof buf, "0x%08x", addr);
    return buf;
}

}  // namespace emerald
