// Text panel: mode, map, player, intents, dialogue, menu, recent events.
#pragma once

#include <functional>
#include <string>

#include <godot_cpp/classes/rich_text_label.hpp>

namespace gba3d {

class GameSession;

class Hud : public godot::RichTextLabel {
    GDCLASS(Hud, godot::RichTextLabel)

public:
    GameSession* session = nullptr;
    /// The view's name ("2d", "3d") and the player's animation in it (empty if none).
    std::function<std::string()> view_name, player_animation;
    /// Whether to list the keyboard's keys (not on a touch screen).
    bool show_keys = true;

    void _ready() override;
    void _process(double delta) override;

protected:
    static void _bind_methods() {}
};

}  // namespace gba3d
