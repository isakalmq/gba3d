// The game's dialogue, drawn by the client over the stage: the text the game is printing
// (Snapshot::text, page by page and character by character, as the GBA shows it) in a
// modern font, in a frame styled after the game's own (GameWindow). A yes/no box above it
// is a menu, in the menu frame (the player's FRAME option in Emerald). A
// phone call (text of kind "call", the PokéNav's Match Call in Emerald) is the same box in the
// call window's style, with the phone turning at its left as on the GBA.
#pragma once

#include <optional>
#include <string>
#include <vector>

#include <godot_cpp/classes/node3d.hpp>
#include <godot_cpp/classes/sub_viewport.hpp>

#include "game_window.hpp"
#include "snapshot.hpp"

namespace gba3d {

class DialogueBox : public GameWindow {
    GDCLASS(DialogueBox, GameWindow)

public:
    void _process(double delta) override;
    void _draw() override;

protected:
    static void _bind_methods() {}
    WindowKind kind() const override { return call_ ? WindowKind::Call : WindowKind::Dialogue; }

private:
    /// Where the box, its text and a yes/no box go. The box is the same size whatever it says.
    void layout();
    /// The size to draw a page's lines at: the window's own, or less if one doesn't fit.
    float fitted_font_size(const std::vector<std::string>& lines) const;
    /// The game's "more text" arrow (graphics/fonts/down_arrow.png): a block that narrows to a
    /// point, filled and outlined in the style's arrow colours. `w` is its width, `c` its centre.
    void draw_more_arrow(godot::Vector2 c, float w);
    /// Loads the phone's model (under assets/) into a small view of its own.
    void load_icon(const std::string& name);
    /// The phone in a call's window, centred on `c`, `h` tall, turning.
    void draw_call_icon(godot::Vector2 c, float h);
    /// From the box's left edge to its text: the frame and room, plus the icon in a call.
    float text_left() const;

    std::string page_;
    bool arrow_ = false, call_ = false;
    std::optional<emerald::MenuInfo> menu_;
    godot::Rect2 box_, menu_box_;
    godot::Vector2 text_at_;
    godot::SubViewport* icon_view_ = nullptr;
    godot::Node3D* icon_ = nullptr;
    std::string icon_name_;
    float icon_turn_ = 0;
};

}  // namespace gba3d
