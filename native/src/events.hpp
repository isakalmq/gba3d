// Events derived by comparing two snapshots; nothing is hooked in the game.
#pragma once

#include <string>
#include <utility>
#include <variant>
#include <vector>

#include "snapshot.hpp"

namespace emerald {

using EventValue = std::variant<int, std::string, Dir>;

struct GameEvent {
    std::string kind;
    std::vector<std::pair<std::string, EventValue>> data;   // in order
};

/// The events between two snapshots; with no previous one, a sync.
std::vector<GameEvent> diff(const Snapshot* prev, const Snapshot& cur);

/// Events as JSON: [{"kind": k, "data": {key: value, ...}}], a direction as {"dir": n}.
std::string events_json(const std::vector<GameEvent>& events);

}  // namespace emerald
