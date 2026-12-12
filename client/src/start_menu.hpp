// The game's start menu, drawn by the client in the top-right corner of the stage over the
// frozen world (Mode::Menu), as the GBA shows it: the items the game built (Snapshot::menu,
// kind "start") with its cursor, in the menu frame (the player's FRAME option in Emerald).
// The player's buttons move the game's own cursor (raw input).
#pragma once

#include <optional>

#include "game_window.hpp"
#include "snapshot.hpp"

namespace gba3d {

class StartMenu : public GameWindow {
    GDCLASS(StartMenu, GameWindow)

public:
    void _process(double delta) override;
    void _draw() override;

protected:
    static void _bind_methods() {}

private:
    std::optional<emerald::MenuInfo> menu_;
    godot::Rect2 box_;
};

}  // namespace gba3d
