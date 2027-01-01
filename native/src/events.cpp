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

using Events = std::vector<GameEvent>;
using ObjKey = std::tuple<int, int, int>;   // slot, local id, gfx id: sorted by slot first

std::set<ObjKey> object_keys(const Snapshot& s) {
    std::set<ObjKey> out;
    for (auto& o : s.objects)
        if (!o.is_player) out.insert({o.slot, o.local_id, o.gfx_id});
    return out;
}

/// What happened to something that is there or not: `opened(now)`, `closed(before)`, or `both(before, now)`.
void compare(const auto& before, const auto& now, auto opened, auto closed, auto both) {
    if (before && now) both(*before, *now);
    else if (now) opened(*now);
    else if (before) closed(*before);
}

void map_events(Events& ev, const Snapshot& prev, const Snapshot& cur) {
    if (prev.map_group == cur.map_group && prev.map_num == cur.map_num) return;
    auto& moved = ev.emplace_back(E(EventKind::MapChanged, {{"from", prev.map_name}, {"to", cur.map_name}}));
    moved.data.push_back({"via", cur.map_shift ? "connection" : "warp"});
    if (cur.map_shift) moved.data.insert(moved.data.end(), {{"dx", cur.map_shift->dx}, {"dy", cur.map_shift->dy}});
}

void mode_events(Events& ev, const Snapshot& prev, const Snapshot& cur) {
    if (prev.mode != cur.mode)
        ev.push_back(E(EventKind::ModeChanged,
                       {{"from", name_of(prev.mode)}, {"to", name_of(cur.mode)}, {"screen", cur.screen}}));
    else if (prev.screen != cur.screen)
        ev.push_back(E(EventKind::ScreenChanged, {{"from", prev.screen}, {"to", cur.screen}}));
}

void battle_events(Events& ev, const Snapshot& prev, const Snapshot& cur) {
    compare(
        prev.battle, cur.battle,
        [&](const auto& b) {
            char flags[16];
            std::snprintf(flags, sizeof flags, "0x%x", b.type_flags);
            ev.push_back(E(EventKind::BattleStarted, {{"type_flags", std::string(flags)}}));
        },
        [&](const auto& b) { ev.push_back(E(EventKind::BattleEnded, {{"outcome", b.outcome}})); },
        [](const auto&, const auto&) {});
}

void text_events(Events& ev, const Snapshot& prev, const Snapshot& cur) {
    compare(
        prev.text, cur.text, [&](const auto& t) { ev.push_back(E(EventKind::TextOpened, {{"text", t.full}})); },
        [&](const auto&) { ev.push_back(E(EventKind::TextClosed)); },
        [&](const auto& before, const auto& t) {
            if (before.full != t.full) ev.push_back(E(EventKind::TextChanged, {{"text", t.full}}));
        });
}

void menu_events(Events& ev, const Snapshot& prev, const Snapshot& cur) {
    compare(
        prev.menu, cur.menu,
        [&](const auto& m) {
            ev.push_back(E(EventKind::MenuOpened,
                           {{"kind", menu_name(m)}, {"cursor", m.cursor}, {"options", m.max - m.min + 1}}));
        },
        [&](const auto& m) { ev.push_back(E(EventKind::MenuClosed, {{"cursor", m.cursor}})); },
        [&](const auto& before, const auto& m) {
            if (before.cursor != m.cursor) ev.push_back(E(EventKind::MenuCursor, {{"cursor", m.cursor}}));
        });
}

void object_events(Events& ev, const Snapshot& prev, const Snapshot& cur) {
    const auto before = object_keys(prev), after = object_keys(cur);
    auto missing = [&](EventKind kind, const std::set<ObjKey>& of, const std::set<ObjKey>& in) {
        for (const auto& o : of)
            if (!in.contains(o))
                ev.push_back(
                    E(kind, {{"slot", std::get<0>(o)}, {"local_id", std::get<1>(o)}, {"gfx", std::get<2>(o)}}));
    };
    missing(EventKind::ObjectSpawned, after, before);
    missing(EventKind::ObjectDespawned, before, after);
}

}  // namespace

std::vector<GameEvent> diff(const Snapshot* prev, const Snapshot& cur) {
    if (!prev) return {E(EventKind::Sync, {{"map", cur.map_name}, {"mode", name_of(cur.mode)}})};
    Events ev;
    map_events(ev, *prev, cur);
    mode_events(ev, *prev, cur);
    battle_events(ev, *prev, cur);
    text_events(ev, *prev, cur);
    menu_events(ev, *prev, cur);
    if (const auto &was = prev->player, &now = cur.player; was && now && (was->x != now->x || was->y != now->y))
        ev.push_back(E(EventKind::PlayerStep, {{"x", now->x}, {"y", now->y}, {"facing", now->facing}}));
    object_events(ev, *prev, cur);
    return ev;
}

}  // namespace emerald
