// The game's other list menus over the field, drawn by the client: a script's multichoice
// ("Which PC should be accessed?") and menus of the game's own such as the PC's (Snapshot::menu
// of any kind but "start" and "yesno", which StartMenu and DialogueBox draw), with the labels and
// cursor the bridge read, in the menu frame (the player's FRAME option in Emerald). It stands
// where the game put the menu's window, on the same side of the screen, so it sits beside the
// dialogue box as on the GBA. The player's buttons move the game's own cursor.
#pragma once

#include <optional>

#include "game_window.hpp"
#include "snapshot.hpp"

namespace gba3d {

class ListMenu : public GameWindow {
    GDCLASS(ListMenu, GameWindow)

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
