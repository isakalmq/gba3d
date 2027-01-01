#include "events.hpp"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <set>
#include <tuple>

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

std::vector<GameEvent> diff(const Snapshot* prev, const Snapshot& cur) {
    std::vector<GameEvent> ev;
    if (!prev) {
        ev.push_back(E(EventKind::Sync, {{"map", cur.map_name}, {"mode", name_of(cur.mode)}}));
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
                       {{"from", name_of(prev->mode)}, {"to", name_of(cur.mode)}, {"screen", cur.screen}}));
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

}  // namespace emerald
