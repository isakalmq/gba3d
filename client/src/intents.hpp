// Describing intents and events for the HUD and the script log.
#pragma once

#include <string>

#include "controller.hpp"
#include "events.hpp"

namespace gba3d::intents {

const char* dir_name(emerald::Dir d);
std::string describe(const emerald::Intent& it);
std::string describe(const emerald::GameEvent& e);

}  // namespace gba3d::intents
