// Making intents and describing them and events for the HUD and the script log, in the same
// words as the C# client (bridge/Controller.cs, bridge/Events.cs).
#pragma once

#include <string>

#include "controller.hpp"
#include "events.hpp"

namespace gba3d::intents {

emerald::Intent interact(int local_id);
emerald::Intent interact_at(int x, int y);
emerald::Intent advance_text(bool until_closed = false);
emerald::Intent choose(int index);

const char* dir_name(emerald::Dir d);
std::string describe(const emerald::Intent& it);
std::string describe(const emerald::GameEvent& e);

}  // namespace gba3d::intents
