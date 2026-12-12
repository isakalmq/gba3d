// The map name pop-up: the location's name that the game slides in at the top left when the
// player enters a map that shows it (Snapshot::map_popup), drawn by the client in the
// pop-up's own look for the place (wood, marble...: the window style "map_popup_<theme>"),
// moving as the game moves it. It's only shown, never clicked.
#pragma once

#include <optional>

#include "game_window.hpp"
#include "snapshot.hpp"

namespace gba3d {

class MapNamePopup : public GameWindow {
    GDCLASS(MapNamePopup, GameWindow)

public:
    void _ready() override;
    void _process(double delta) override;
    bool _has_point(const godot::Vector2&) const override { return false; }
    void _draw() override;

protected:
    static void _bind_methods() {}

private:
    std::optional<emerald::MapPopup> popup_;
};

}  // namespace gba3d
