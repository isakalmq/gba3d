#include "events.hpp"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <set>
#include <tuple>

#include "nlohmann/json.hpp"

namespace emerald {

namespace {

GameEvent E(EventKind kind, std::vector<std::pair<std::string, EventValue>> data = {}) {
    return {kind, std::move(data)};
}

using ObjKey = std::tuple<int, int, int>;   // slot, local id, gfx id: sorted by slot first

std::set<ObjKey> object_keys(const Snapshot& s) {
    std::set<ObjKey> out;
    for (auto& o : s.objects)
        if (!o.is_player) out.insert({o.slot, o.local_id, o.gfx_id});
    return out;
}

}  // namespace

const char* event_name(EventKind k) {
    switch (k) {
        case EventKind::Sync: return "sync";
        case EventKind::MapChanged: return "map_changed";
        case EventKind::ModeChanged: return "mode_changed";
        case EventKind::ScreenChanged: return "screen_changed";
        case EventKind::BattleStarted: return "battle_started";
        case EventKind::BattleEnded: return "battle_ended";
        case EventKind::TextOpened: return "text_opened";
        case EventKind::TextChanged: return "text_changed";
        case EventKind::TextClosed: return "text_closed";
        case EventKind::MenuOpened: return "menu_opened";
        case EventKind::MenuClosed: return "menu_closed";
        case EventKind::MenuCursor: return "menu_cursor";
        case EventKind::PlayerStep: return "player_step";
        case EventKind::ObjectSpawned: return "object_spawned";
        case EventKind::ObjectDespawned: return "object_despawned";
    }
    return "?";
}

std::vector<GameEvent> diff(const Snapshot* prev, const Snapshot& cur) {
    std::vector<GameEvent> ev;
    if (!prev) {
        ev.push_back(E(EventKind::Sync, {{"map", cur.map_name}, {"mode", mode_name(cur.mode)}}));
        return ev;
    }
    if (prev->map_group != cur.map_group || prev->map_num != cur.map_num) {
        if (cur.map_shift)
            ev.push_back(E(EventKind::MapChanged, {{"from", prev->map_name},
                                                   {"to", cur.map_name},
                                                   {"via", "connection"},
                                                   {"dx", cur.map_shift->dx},
                                                   {"dy", cur.map_shift->dy}}));
        else ev.push_back(E(EventKind::MapChanged, {{"from", prev->map_name}, {"to", cur.map_name}, {"via", "warp"}}));
    }
    if (prev->mode != cur.mode)
        ev.push_back(E(EventKind::ModeChanged,
                       {{"from", mode_name(prev->mode)}, {"to", mode_name(cur.mode)}, {"screen", cur.screen}}));
    else if (prev->screen != cur.screen)
        ev.push_back(E(EventKind::ScreenChanged, {{"from", prev->screen}, {"to", cur.screen}}));

    if (!prev->battle && cur.battle) {
        char flags[16];
        std::snprintf(flags, sizeof flags, "0x%x", cur.battle->type_flags);
        ev.push_back(E(EventKind::BattleStarted, {{"type_flags", std::string(flags)}}));
    } else if (prev->battle && !cur.battle)
        ev.push_back(E(EventKind::BattleEnded, {{"outcome", prev->battle->outcome}}));

    if (!prev->text && cur.text) ev.push_back(E(EventKind::TextOpened, {{"text", cur.text->full}}));
    else if (prev->text && !cur.text) ev.push_back(E(EventKind::TextClosed));
    else if (prev->text && cur.text && prev->text->full != cur.text->full)
        ev.push_back(E(EventKind::TextChanged, {{"text", cur.text->full}}));

    if (!prev->menu && cur.menu)
        ev.push_back(E(EventKind::MenuOpened, {{"kind", menu_name(*cur.menu)},
                                               {"cursor", cur.menu->cursor},
                                               {"options", cur.menu->max - cur.menu->min + 1}}));
    else if (prev->menu && !cur.menu) ev.push_back(E(EventKind::MenuClosed, {{"cursor", prev->menu->cursor}}));
    else if (prev->menu && cur.menu && prev->menu->cursor != cur.menu->cursor)
        ev.push_back(E(EventKind::MenuCursor, {{"cursor", cur.menu->cursor}}));

    if (prev->player && cur.player && (prev->player->x != cur.player->x || prev->player->y != cur.player->y))
        ev.push_back(
            E(EventKind::PlayerStep, {{"x", cur.player->x}, {"y", cur.player->y}, {"facing", cur.player->facing}}));

    auto before = object_keys(*prev), after = object_keys(cur);
    auto object = [](EventKind kind, const ObjKey& o) {
        return E(kind, {{"slot", std::get<0>(o)}, {"local_id", std::get<1>(o)}, {"gfx", std::get<2>(o)}});
    };
    for (auto& o : after)
        if (!before.contains(o)) ev.push_back(object(EventKind::ObjectSpawned, o));
    for (auto& o : before)
        if (!after.contains(o)) ev.push_back(object(EventKind::ObjectDespawned, o));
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
        out.push_back({{"kind", event_name(e.kind)}, {"data", data}});
    }
    return out.dump();
}

}  // namespace emerald
