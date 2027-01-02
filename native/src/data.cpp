#include "data.hpp"

#include <algorithm>
#include <cstdio>
#include <stdexcept>
#include <tuple>

#include "decode.hpp"

namespace emerald {

using decode::optional;
using decode::required;

namespace {

/// bpee.json where it isn't as Data has it: by name, where Data goes by number or address.
struct File : Data {
    struct Symbol {
        uint32_t addr = 0, size = 0;
    };
    decode::Ordered<Symbol> symbols_by_name;
    decode::Ordered<uint32_t> tilesets;
    std::unordered_map<std::string, int> constants;
    decode::Ordered<int> behaviors, graphics;
    std::map<std::string, std::string> maps_by_number;
    std::map<decode::Hex, std::string> characters, keypad_icons;
    std::vector<std::string> callbacks;
    struct Marks : MarkData {
        std::map<std::string, MarkKind> kinds;   // by the name of the template
    } marks_file;
    struct Effect : EffectSprite {
        std::string template_name;
        int animation = 0;
    };
    std::vector<Effect> effects_file;
    struct Clouds : CloudData {
        std::string template_name;
    } clouds_file;
    struct Mount : SurfMountData {
        std::string template_name;
    } mount_file;
    struct Plants : PlantData {
        std::map<std::string, uint32_t> images;
    } plants_file;
    struct Emotes : EmoteData {
        std::vector<std::string> template_names;
    } emotes_file;
    struct Buried {
        int movement_type = 0, trainer_type = 0;
    } buried;
};
constexpr auto fields(Tag<File::Symbol>) {
    return std::tuple{required("addr", &File::Symbol::addr), optional("size", &File::Symbol::size)};
}
constexpr auto fields(Tag<File::Marks>) {
    using M = File::Marks;
    return std::tuple{required("templates", &M::kinds),
                      required("footprint_dirs", &M::footprint_dirs),
                      required("tire_track_edges", &M::tire_track_edges),
                      required("ripple_frames", &M::ripple_frames),
                      required("ripple_images", &M::ripple_images),
                      required("track_timer", &M::track_timer),
                      required("track_flicker_from", &M::track_flicker_from),
                      required("track_frames", &M::track_frames)};
}
const char* invalid(const File::Marks& m) {
    return m.ripple_images.size() != m.ripple_frames.size() ? "needs a ripple picture for each frame" : nullptr;
}
constexpr auto fields(Tag<File::Effect>) {
    using E = File::Effect;
    return std::tuple{required("template", &E::template_name), required("animation", &E::animation),
                      required("kind", &E::kind), required("below", &E::below)};
}
constexpr auto fields(Tag<File::Clouds>) {
    using C = File::Clouds;
    return std::tuple{required("template", &C::template_name), required("step_timer", &C::step_timer),
                      required("step_frames", &C::step_frames), required("step_pixels", &C::step_pixels)};
}
const char* invalid(const File::Clouds& c) { return c.step_frames < 1 ? "needs a frame a step" : nullptr; }
constexpr auto fields(Tag<File::Mount>) {
    using M = File::Mount;
    return std::tuple{required("template", &M::template_name),    required("state", &M::state),
                      required("ridden_state", &M::ridden_state), required("alone_state", &M::alone_state),
                      required("velocity", &M::velocity),         required("timer", &M::timer),
                      required("interval", &M::interval),         required("interval_masks", &M::interval_masks)};
}
constexpr auto fields(Tag<File::Plants>) {
    using P = File::Plants;
    return std::tuple{required("movement_type", &P::movement_type), required("stages", &P::stages),
                      required("images", &P::images)};
}
constexpr auto fields(Tag<File::Emotes>) {
    using E = File::Emotes;
    return std::tuple{
        required("templates", &E::template_names), required("local_id", &E::local_id), required("map_num", &E::map_num),
        required("map_group", &E::map_group),      required("effect", &E::effect),     required("kinds", &E::kinds)};
}
constexpr auto fields(Tag<File::Buried>) {
    using B = File::Buried;
    return std::tuple{required("movement_type", &B::movement_type), required("trainer_type", &B::trainer_type)};
}
constexpr auto fields(Tag<File>) {
    using F = File;
    return std::tuple{required("game_code", &F::game_code),
                      required("symbols", &F::symbols_by_name),
                      required("tilesets", &F::tilesets),
                      required("constants", &F::constants),
                      required("metatile_behaviors", &F::behaviors),
                      required("surfable_behaviors", &F::surfable),
                      required("encounter_behaviors", &F::encounter),
                      required("reflective_behaviors", &F::reflective),
                      required("object_gfx", &F::graphics),
                      required("movement_actions", &F::movement_actions),
                      required("step_frames", &F::step_frames),
                      required("maps", &F::maps_by_number),
                      required("charmap", &F::characters),
                      required("keypad_icons", &F::keypad_icons),
                      required("start_menu_actions", &F::start_menu_actions),
                      required("start_menu_callbacks", &F::callbacks),
                      required("yes_no", &F::yes_no),
                      required("save_info_labels", &F::save_info_labels),
                      required("map_sections", &F::map_sections),
                      required("map_popup_themes", &F::map_popup_themes),
                      required("fly_out_steps", &F::fly_out_steps),
                      required("fly_in_steps", &F::fly_in_steps),
                      required("hoenn_dex", &F::regional_dex),
                      required("ground_marks", &F::marks_file),
                      required("effects", &F::effects_file),
                      required("clouds", &F::clouds_file),
                      required("weather", &F::weather),
                      required("surf_mount", &F::mount_file),
                      required("plants", &F::plants_file),
                      required("emotes", &F::emotes_file),
                      required("buried", &F::buried),
                      decode::Unread{"game"},   // these are the tools'
                      decode::Unread{"map_types"},
                      decode::Unread{"outdoor_map_types"}};
}

/// The maps by their numbers, which the file writes as "group.number".
std::map<std::pair<int, int>, std::string> numbered(const std::map<std::string, std::string>& maps) {
    std::map<std::pair<int, int>, std::string> out;
    for (const auto& [number, name] : maps) {
        int group = 0, num = 0;
        if (std::sscanf(number.c_str(), "%d.%d", &group, &num) != 2)
            throw std::runtime_error("game data: bad map key " + number);
        out[{group, num}] = name;
    }
    return out;
}

/// The sprite templates that the file names, by their address.
MarkData with_templates(File::Marks m, const Data& d) {
    for (const auto& [name, kind] : m.kinds) m.templates[d.symbol(name)] = kind;
    return m;
}
EmoteData with_templates(File::Emotes e, const Data& d) {
    for (const auto& name : e.template_names) e.templates.insert(d.symbol(name));
    return e;
}

/// Adds the values that the bridge reads by name to `missing` where the file lacks them.
struct Resolver {
    std::string missing;
    auto find(const auto& table, const char* kind, const std::string& name) {
        const auto it = table.find(name);
        if (it != table.end()) return it->second;
        missing += (missing.empty() ? "" : ", ") + std::string(kind) + " " + name;
        return typename std::decay_t<decltype(table)>::mapped_type{};
    }
};

}  // namespace

constexpr auto fields(Tag<WeatherData>) {
    using W = WeatherData;
    return std::tuple{required("kinds", &W::kinds),           required("most_drops", &W::most_drops),
                      required("dark_step", &W::dark_step),   required("flash_step", &W::flash_step),
                      required("glare_step", &W::glare_step), required("haze_blends", &W::haze_blends),
                      required("fading_in", &W::fading_in)};
}
const char* invalid(const WeatherData& w) {
    if (w.dark_step <= 0 || w.flash_step <= w.dark_step || w.glare_step >= 0)
        return "a drought's step is below 0, then rain's dark, then lightning";
    const bool none = w.most_drops < 1 || std::ranges::any_of(w.haze_blends, [](auto& b) { return b.second < 1; });
    return none ? "weather that is never all the way in" : nullptr;
}

Data Data::parse(std::string_view text) {
    File file = decode::parse_or_throw<File>(text, "game data");
    Data d = file;
    for (const auto& [name, symbol] : file.symbols_by_name) {
        d.sym[name] = symbol.addr;
        if (symbol.addr >= 0x08000000 && symbol.addr < 0x0A000000) d.code_names_.try_emplace(symbol.addr, name);
    }
    for (const auto& [name, address] : file.tilesets) d.tileset_names.try_emplace(address, name);
    for (const auto& [name, value] : file.behaviors) d.mb[name] = value, d.mb_names.try_emplace(value, name);
    for (const auto& [name, id] : file.graphics) d.gfx_names.try_emplace(id, name);
    const char* const ways[] = {"DOWN", "UP", "LEFT", "RIGHT"};   // as Dirs
    for (size_t i = 0; i < 4; i++) {
        d.ledge_jumps[d.movement_actions.at(std::string("JUMP_2_") + ways[i])] = Dirs[i];
        d.mount_jumps[d.movement_actions.at(std::string("JUMP_SPECIAL_") + ways[i])] = Dirs[i];
    }
    d.maps = numbered(file.maps_by_number);
    for (const auto& [code, character] : file.characters) d.charset.chars[code.value] = character;
    for (const auto& [code, icon] : file.keypad_icons) d.charset.keypad_icons[code.value] = icon;
    for (const auto& name : file.callbacks) d.start_menu_callbacks.insert(d.symbol(name));
    d.marks = with_templates(file.marks_file, d);
    for (const auto& e : file.effects_file) d.effects[{d.symbol(e.template_name), e.animation}] = e;
    d.clouds = file.clouds_file;
    d.clouds.sprite_template = d.symbol(file.clouds_file.template_name);
    d.surf_mount = file.mount_file;
    d.surf_mount.sprite_template = d.symbol(file.mount_file.template_name);
    d.plants = file.plants_file;
    for (const auto& [kind, address] : file.plants_file.images) d.plants.kinds[address] = kind;
    d.emotes = with_templates(file.emotes_file, d);
    d.buried_movement_type = file.buried.movement_type;
    d.buried_trainer_type = file.buried.trainer_type;

    // everything the bridge reads, so a gap shows now and not in the middle of a game
    std::unordered_map<std::string, uint32_t> sizes;
    for (const auto& [name, symbol] : file.symbols_by_name) sizes[name] = symbol.size;
    Resolver resolve;
#define EMERALD_RESOLVE(name) d.symbols.name = resolve.find(d.sym, "symbol", #name), d.sizes.name = sizes[#name];
    EMERALD_SYMBOLS(EMERALD_RESOLVE)
#undef EMERALD_RESOLVE
#define EMERALD_RESOLVE(name) d.consts.name = resolve.find(file.constants, "constant", #name);
    EMERALD_CONSTANTS(EMERALD_RESOLVE)
#undef EMERALD_RESOLVE
    for (const char* label : {"player", "badges", "pokedex", "time"})
        resolve.find(d.save_info_labels, "save info label", label);
    if (!resolve.missing.empty())
        throw std::runtime_error("game data for " + d.game_code + " lacks " + resolve.missing);
    return d;
}

uint32_t Data::symbol(const std::string& name) const {
    auto it = sym.find(name);
    if (it == sym.end()) throw std::out_of_range("no symbol " + name);
    return it->second;
}

int Data::behavior(const std::string& name) const {
    auto it = mb.find(name);
    if (it == mb.end()) throw std::out_of_range("no metatile behavior " + name);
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
