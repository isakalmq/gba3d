#include "snapshot.hpp"

#include <string>

#include "nlohmann/json.hpp"

namespace emerald {

const char* mode_name(Mode m) {
    switch (m) {
        case Mode::Overworld: return "overworld";
        case Mode::Script: return "script";
        case Mode::Menu: return "menu";
        case Mode::Direct: return "direct";
        case Mode::Screen: return "screen";
        case Mode::Transition: return "transition";
    }
    return "?";
}

const char* text_kind_name(TextKind k) { return k == TextKind::Call ? "call" : "message"; }

const char* mark_kind_name(MarkKind k) {
    switch (k) {
        case MarkKind::Footprints: return "footprints";
        case MarkKind::DeepFootprints: return "deep_footprints";
        case MarkKind::TireTracks: return "tire_tracks";
        case MarkKind::Ripple: return "ripple";
    }
    return "";
}

std::string menu_name(const MenuInfo& m) {
    switch (m.kind) {
        case MenuKind::YesNo: return "yesno";
        case MenuKind::Multichoice: return "multichoice";
        case MenuKind::Start: return "start";
        case MenuKind::Game: return m.id;
    }
    return "?";
}

std::string TextInfo::text_box(const std::string& shown, bool waiting, int lines) {
    std::string s = shown;
    auto ends = [&](const char* t) {
        size_t n = std::char_traits<char>::length(t);
        return s.size() >= n && s.compare(s.size() - n, n, t) == 0;
    };
    if (waiting) {
        if (ends("\n\n")) s.resize(s.size() - 2);
        else if (ends("\n")) s.resize(s.size() - 1);
    }
    if (auto page = s.rfind("\n\n"); page != std::string::npos) s = s.substr(page + 2);
    std::vector<std::string> all;
    for (size_t start = 0;;) {
        size_t nl = s.find('\n', start);
        all.push_back(s.substr(start, nl == std::string::npos ? std::string::npos : nl - start));
        if (nl == std::string::npos) break;
        start = nl + 1;
    }
    size_t skip = lines >= static_cast<int>(all.size()) ? 0 : all.size() - std::max(lines, 0);
    std::string out;
    for (size_t i = skip; i < all.size(); i++) {
        if (i > skip) out += '\n';
        out += all[i];
    }
    return out;
}

// -- JSON -----------------------------------------------------------------------------------

namespace {
using Json = nlohmann::json;

Json to_json(const ScreenFade& f) { return {{"amount", f.amount}, {"r", f.r}, {"g", f.g}, {"b", f.b}}; }

Json to_json(const ObjectInfo& o) {
    Json plant;   // null unless it is one
    if (o.plant) plant = {{"kind", o.plant->kind}, {"stage", o.plant->stage}};
    return {{"slot", o.slot},
            {"localId", o.local_id},
            {"gfxId", o.gfx_id},
            {"gfx", o.gfx},
            {"x", o.x},
            {"y", o.y},
            {"prevX", o.prev_x},
            {"prevY", o.prev_y},
            {"elevation", o.elevation},
            {"level", o.level},
            {"facing", static_cast<int>(o.facing)},
            {"movementDir", static_cast<int>(o.movement_dir)},
            {"movementType", o.movement_type},
            {"trainerType", o.trainer_type},
            {"moving", o.moving},
            {"invisible", o.invisible},
            {"offscreen", o.offscreen},
            {"isPlayer", o.is_player},
            {"jumping", o.jumping},
            {"mounting", o.mounting},
            {"buried", o.buried},
            {"unearthed", o.unearthed},
            {"stepFrames", o.step_frames},
            {"emote", emote_name(o.emote)},
            {"plant", plant}};
}

Json to_json(const PlayerInfo& p) {
    return {{"x", p.x},
            {"y", p.y},
            {"elevation", p.elevation},
            {"facing", static_cast<int>(p.facing)},
            {"flags", p.flags},
            {"onBike", p.on_bike},
            {"surfing", p.surfing},
            {"moving", p.moving},
            {"turning", p.turning},
            {"behavior", p.behavior},
            {"hasRunningShoes", p.has_running_shoes},
            {"objectSlot", p.object_slot},
            {"gender", p.gender},
            {"running", p.running}};
}
} // namespace

std::string snapshot_json(const Snapshot& s) {
    Json j = {{"frame", s.frame},
              {"mode", mode_name(s.mode)},
              {"screen", s.screen},
              {"mapGroup", s.map_group},
              {"mapNum", s.map_num},
              {"mapName", s.map_name},
              {"fieldLocked", s.field_locked},
              {"scriptRunning", s.script_running},
              {"fading", s.fading},
              {"mapLayoutId", s.map_layout_id},
              {"tasks", s.tasks},
              {"mapLoaded", s.map_loaded},
              {"fade", to_json(s.fade)},
              {"windowFrame", s.window_frame}};
    j["player"] = s.player ? to_json(*s.player) : Json(nullptr);
    j["objects"] = Json::array();
    for (auto& o : s.objects) j["objects"].push_back(to_json(o));
    j["text"] = s.text ? Json{{"full", s.text->full},
                              {"shown", s.text->shown},
                              {"printing", s.text->printing},
                              {"waiting", s.text->waiting},
                              {"kind", text_kind_name(s.text->kind)}}
                       : Json(nullptr);
    j["menu"] = s.menu ? Json{{"kind", menu_name(*s.menu)}, {"cursor", s.menu->cursor}, {"min", s.menu->min},
                              {"max", s.menu->max},         {"items", s.menu->items},   {"left", s.menu->left},
                              {"top", s.menu->top},         {"width", s.menu->width},   {"height", s.menu->height}}
                       : Json(nullptr);
    j["battle"] = s.battle ? Json{{"typeFlags", s.battle->type_flags},
                                  {"outcome", s.battle->outcome},
                                  {"actionCursor", s.battle->action_cursor},
                                  {"moveCursor", s.battle->move_cursor}}
                           : Json(nullptr);
    j["mapShift"] = s.map_shift ? Json{{"dx", s.map_shift->dx}, {"dy", s.map_shift->dy}} : Json(nullptr);
    if (s.save_info) {
        Json rows = Json::array();
        for (auto& r : s.save_info->rows) rows.push_back({{"label", r.label}, {"value", r.value}});
        j["saveInfo"] = {{"location", s.save_info->location}, {"rows", rows}, {"gender", s.save_info->gender}};
    } else j["saveInfo"] = nullptr;
    j["mapPopup"] =
        s.map_popup ? Json{{"name", s.map_popup->name}, {"theme", s.map_popup->theme}, {"shown", s.map_popup->shown}}
                    : Json(nullptr);
    j["fieldMoveBanner"] = s.field_move_banner ? Json{{"left", s.field_move_banner->left},
                                                      {"top", s.field_move_banner->top},
                                                      {"right", s.field_move_banner->right},
                                                      {"bottom", s.field_move_banner->bottom},
                                                      {"species", s.field_move_banner->species}}
                                               : Json(nullptr);
    j["fly"] = s.fly ? Json{{"phase", s.fly->phase},  {"step", s.fly->step},    {"bird", s.fly->bird},
                            {"birdX", s.fly->bird_x}, {"birdY", s.fly->bird_y}, {"rider", s.fly->rider}}
                     : Json(nullptr);
    j["surfMount"] = s.surf_mount ? Json{{"x", s.surf_mount->x},
                                         {"y", s.surf_mount->y},
                                         {"facing", static_cast<int>(s.surf_mount->facing)},
                                         {"ridden", s.surf_mount->ridden},
                                         {"rise", s.surf_mount->rise},
                                         {"riseSpeed", s.surf_mount->rise_speed}}
                                  : Json(nullptr);
    j["marks"] = Json::array();
    for (auto& m : s.marks)
        j["marks"].push_back({{"kind", mark_kind_name(m.kind)},
                              {"x", m.x},
                              {"y", m.y},
                              {"dir", static_cast<int>(m.dir)},
                              {"edges", {static_cast<int>(m.edge_a), static_cast<int>(m.edge_b)}},
                              {"picture", m.picture},
                              {"nextPicture", m.next_picture},
                              {"pictureAge", m.picture_age},
                              {"pictureFrames", m.picture_frames},
                              {"age", m.age},
                              {"life", m.life},
                              {"fadeFrom", m.fade_from}});
    Json clouds = Json::array();
    for (auto& c : s.clouds.clouds) clouds.push_back({{"x", c.x}, {"y", c.y}});
    j["clouds"] = {{"clouds", std::move(clouds)},
                   {"repeatX", s.clouds.repeat_x},
                   {"repeatY", s.clouds.repeat_y},
                   {"speed", s.clouds.speed},
                   {"opacity", s.clouds.opacity}};
    j["weather"] = {{"kind", weather_kind_name(s.weather.kind)},
                    {"rain", s.weather.rain},
                    {"haze", s.weather.haze},
                    {"dark", s.weather.dark},
                    {"flash", s.weather.flash},
                    {"glare", s.weather.glare}};
    j["doors"] = Json::array();
    for (auto& door : s.doors)
        j["doors"].push_back({{"x", door.x}, {"y", door.y}, {"open", door.open}, {"speed", door.speed}});
    return j.dump(-1, ' ', false, Json::error_handler_t::replace); // never throws on bad UTF-8
}

} // namespace emerald
