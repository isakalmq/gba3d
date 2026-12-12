// The player's input as the GBA's buttons (emerald::keys): every device the player can hold a
// button on is read here and merged into one mask, which the session passes to the game each
// frame as raw input. The keyboard and gamepads are read from Godot's Input; the touch overlay
// (TouchControls) and scripted input (Main's --intents "hold:...") set their own buttons.
//
// The buttons are the GBA's, not a game's, so nothing here is Emerald's own.
#pragma once

#include <cstdint>
#include <string_view>

namespace gba3d {

namespace buttons {

/// The GBA's buttons by name: "a", "b", "l", "r", "start", "select", "up", "down", "left",
/// "right" (any case). 0 for an unknown name.
uint32_t from_name(std::string_view name);

}  // namespace buttons

struct ButtonInput {
    /// Buttons held on the touch overlay.
    uint32_t touch = 0;
    /// Buttons held by a script.
    uint32_t script = 0;

    /// Everything held now: the keyboard (only while the window has focus, so a key held in
    /// another window doesn't walk the player), any gamepad, touch and script.
    uint32_t held(bool keyboard) const;

    static uint32_t keyboard();
    static uint32_t gamepads();
};

}  // namespace gba3d
