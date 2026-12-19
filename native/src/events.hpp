// Events derived by comparing two snapshots; nothing is hooked in the game.
#pragma once

#include <string>
#include <utility>
#include <variant>
#include <vector>

#include "snapshot.hpp"

namespace emerald {

using EventValue = std::variant<int, std::string, Dir>;

enum class EventKind : int {
    Sync,   // the first snapshot: where the game is
    MapChanged,
    ModeChanged,
    ScreenChanged,
    BattleStarted,
    BattleEnded,
    TextOpened,
    TextChanged,
    TextClosed,
    MenuOpened,
    MenuClosed,
    MenuCursor,
    PlayerStep,
    ObjectSpawned,
    ObjectDespawned,
};

/// The event's name in JSON and logs ("map_changed").
const char* event_name(EventKind k);

struct GameEvent {
    EventKind kind = EventKind::Sync;
    std::vector<std::pair<std::string, EventValue>> data;   // in order
};

/// The events between two snapshots; with no previous one, a sync.
std::vector<GameEvent> diff(const Snapshot* prev, const Snapshot& cur);

/// Events as JSON: [{"kind": k, "data": {key: value, ...}}], a direction as {"dir": n}.
std::string events_json(const std::vector<GameEvent>& events);

}  // namespace emerald
