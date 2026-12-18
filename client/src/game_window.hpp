// Shared by the client's own versions of the game's windows (DialogueBox, StartMenu): the
// font, sizes that follow the stage, the window style, and drawing text, arrows and a list
// of choices with a cursor. Each window is a full-stage overlay that is only drawn: the
// player answers it with the game's own buttons.
#pragma once

#include <functional>
#include <string>
#include <vector>

#include <godot_cpp/classes/control.hpp>
#include <godot_cpp/classes/font.hpp>

#include "text_icons.hpp"
#include "window_style.hpp"

namespace gba3d {

class GameSession;

class GameWindow : public godot::Control {
    GDCLASS(GameWindow, godot::Control)

public:
    GameSession* session = nullptr;

    void _ready() override;

protected:
    static void _bind_methods() {}

    /// What kind of window this is, as the game draws it: in Emerald the dialogue box has a
    /// frame of its own and menus and other windows follow the player's FRAME option.
    virtual WindowKind kind() const { return WindowKind::Menu; }

    void update_style();
    /// Runs `draw` (layout or drawing) with `s` as the style.
    void in_style(const WindowStyle& s, const std::function<void()>& draw);
    /// Text size from the stage's height, and the line height and frame scale with it.
    void measure(float font_size = 0);
    float margin() const;
    float text_width(const std::string& s) const;
    /// From the outside of a box to its text: the frame, then some room.
    godot::Vector2 pad() const;
    /// The size of a box listing `items`, one per line.
    godot::Vector2 choice_box_size(const std::vector<std::string>& items) const;
    void draw_choices(godot::Rect2 box, const std::vector<std::string>& items, int cursor);
    /// A line of text whose top-left is `top_left`, with the GBA's light drop shadow below and
    /// to the right. Keypad icons in it ({A_BUTTON}) are drawn as buttons.
    void draw_text(const std::string& line, godot::Vector2 top_left);
    void draw_triangle(godot::Vector2 c, float s, bool down, godot::Color color);

    godot::Ref<godot::Font> font_;
    /// The style the window is drawn in, from its kind(); DialogueBox also draws its yes/no
    /// box, a menu, in menu_style_.
    const WindowStyle* style_ = &WindowStyle::plain();
    const WindowStyle* menu_style_ = &WindowStyle::plain();
    float font_size_ = 17, line_height_ = 20, px_ = 1;   // px_: screen pixels per GBA pixel of frame

private:
    // In a list of choices the cursor sits close to the frame and the labels just after it.
    // From the box's left edge:
    float cursor_x() const;
    float plain_width(const std::string& s, int size) const;
    float icon_width(const TextRun& r) const;
    void draw_icon(const TextRun& r, godot::Vector2 left_mid, float shadow);
    float choice_text_x() const { return cursor_x() + font_size_ * 0.75f; }
};

}  // namespace gba3d
