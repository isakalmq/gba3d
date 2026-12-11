// The save dialog's info window, drawn by the client in the top-left corner of the stage
// while the game asks whether to save (Snapshot::save_info): where the player is, then a row
// per entry (the player's name, badges, Pokédex, play time) with its value on the right, as
// the GBA shows it, in the menu frame (the player's FRAME option in Emerald). It's only
// shown, never clicked.
#pragma once

#include <optional>

#include "game_window.hpp"
#include "snapshot.hpp"

namespace gba3d {

class SaveInfoWindow : public GameWindow {
    GDCLASS(SaveInfoWindow, GameWindow)

public:
    void _ready() override;
    void _process(double delta) override;
    bool _has_point(const godot::Vector2&) const override { return false; }
    void _draw() override;

protected:
    static void _bind_methods() {}

private:
    std::optional<emerald::SaveInfo> info_;
};

}  // namespace gba3d
