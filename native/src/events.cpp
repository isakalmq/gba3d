#include "events.hpp"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <set>
#include <tuple>

#include "nlohmann/json.hpp"

namespace emerald {

namespace {

std::string lower_mode(Mode m) {
    std::string s = mode_name(m);
    for (auto& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}

GameEvent E(std::string kind, std::vector<std::pair<std::string, EventValue>> data = {}) {
    return {std::move(kind), std::move(data)};
}

using ObjKey = std::tuple<int, int, int>;   // slot, local id, gfx id: sorted by slot first

std::set<ObjKey> object_keys(const Snapshot& s) {
    std::set<ObjKey> out;
    for (auto& o : s.objects)
        if (!o.is_player) out.insert({o.slot, o.local_id, o.gfx_id});
    return out;
}

}  // namespace

std::vector<GameEvent> diff(const Snapshot* prev, const Snapshot& cur) {
    std::vector<GameEvent> ev;
    if (!prev) {
        ev.push_back(E("sync", {{"map", cur.map_name}, {"mode", lower_mode(cur.mode)}}));
        return ev;
    }
    if (prev->map_group != cur.map_group || prev->map_num != cur.map_num) {
        if (cur.map_shift)
            ev.push_back(E("map_changed", {{"from", prev->map_name},
                                           {"to", cur.map_name},
                                           {"via", "connection"},
                                           {"dx", cur.map_shift->dx},
                                           {"dy", cur.map_shift->dy}}));
        else ev.push_back(E("map_changed", {{"from", prev->map_name}, {"to", cur.map_name}, {"via", "warp"}}));
    }
    if (prev->mode != cur.mode)
        ev.push_back(E("mode_changed",
                       {{"from", lower_mode(prev->mode)}, {"to", lower_mode(cur.mode)}, {"screen", cur.screen}}));
    else if (prev->screen != cur.screen)
        ev.push_back(E("screen_changed", {{"from", prev->screen}, {"to", cur.screen}}));

    if (!prev->battle && cur.battle) {
        char flags[16];
        std::snprintf(flags, sizeof flags, "0x%x", cur.battle->type_flags);
        ev.push_back(E("battle_started", {{"type_flags", std::string(flags)}}));
    } else if (prev->battle && !cur.battle) ev.push_back(E("battle_ended", {{"outcome", prev->battle->outcome}}));

    if (!prev->text && cur.text) ev.push_back(E("text_opened", {{"text", cur.text->full}}));
    else if (prev->text && !cur.text) ev.push_back(E("text_closed"));
    else if (prev->text && cur.text && prev->text->full != cur.text->full)
        ev.push_back(E("text_changed", {{"text", cur.text->full}}));

    if (!prev->menu && cur.menu)
        ev.push_back(E(
            "menu_opened",
            {{"kind", cur.menu->kind}, {"cursor", cur.menu->cursor}, {"options", cur.menu->max - cur.menu->min + 1}}));
    else if (prev->menu && !cur.menu) ev.push_back(E("menu_closed", {{"cursor", prev->menu->cursor}}));
    else if (prev->menu && cur.menu && prev->menu->cursor != cur.menu->cursor)
        ev.push_back(E("menu_cursor", {{"cursor", cur.menu->cursor}}));

    if (prev->player && cur.player && (prev->player->x != cur.player->x || prev->player->y != cur.player->y))
        ev.push_back(E("player_step", {{"x", cur.player->x}, {"y", cur.player->y}, {"facing", cur.player->facing}}));

    auto before = object_keys(*prev), after = object_keys(cur);
    auto object = [](const char* kind, const ObjKey& o) {
        return E(kind, {{"slot", std::get<0>(o)}, {"local_id", std::get<1>(o)}, {"gfx", std::get<2>(o)}});
    };
    for (auto& o : after)
        if (!before.contains(o)) ev.push_back(object("object_spawned", o));
    for (auto& o : before)
        if (!after.contains(o)) ev.push_back(object("object_despawned", o));
    return ev;
}

std::string events_json(const std::vector<GameEvent>& events) {
    using Json = nlohmann::ordered_json;
    Json out = Json::array();
    for (auto& e : events) {
        Json data = Json::object();
        for (auto& [k, v] : e.data) {
            if (auto* i = std::get_if<int>(&v)) data[k] = *i;
            else if (auto* s = std::get_if<std::string>(&v)) data[k] = *s;
            else data[k] = Json{{"dir", static_cast<int>(std::get<Dir>(v))}};
        }
        out.push_back({{"kind", e.kind}, {"data", data}});
    }
    return out.dump();
}

}  // namespace emerald
