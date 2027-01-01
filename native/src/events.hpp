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

constexpr auto names(Tag<EventKind>) {
    return std::array{"sync",         "map_changed", "mode_changed", "screen_changed", "battle_started",
                      "battle_ended", "text_opened", "text_changed", "text_closed",    "menu_opened",
                      "menu_closed",  "menu_cursor", "player_step",  "object_spawned", "object_despawned"};
}

struct GameEvent {
    EventKind kind = EventKind::Sync;
    std::vector<std::pair<std::string, EventValue>> data;   // in order
};

/// The events between two snapshots; with no previous one, a sync.
std::vector<GameEvent> diff(const Snapshot* prev, const Snapshot& cur);

}  // namespace emerald
