// How the client draws the game's windows (the dialogue box, yes/no and other menus): a
// style per frame, and which window kind uses which. The styles are data from each game
// (assets/ui/windows_<game code>.json, written by tools/gen_window_styles.py from the
// game's own frame graphics), because games differ in their frames and in what the
// player's FRAME option changes: Emerald styles its menus with it but keeps one dialogue
// box; other games style the dialogue box too.
#pragma once

#include <map>
#include <string>
#include <vector>

#include <godot_cpp/classes/canvas_item.hpp>
#include <godot_cpp/variant/color.hpp>
#include <godot_cpp/variant/rect2.hpp>

namespace gba3d {

enum class WindowKind { Dialogue, Menu, Call };

/// One frame's look: coloured bands from the outside in (widths in GBA pixels, on the
/// left/right edges and on the top/bottom edges), the page inside, and the text colours.
struct WindowStyle {
    struct Band {
        godot::Color color;
        float side = 0, top = 0;
    };

    std::string name;
    std::vector<Band> bands;
    godot::Color page, ink, shadow;
    /// The "more text" arrow at a page prompt: its fill and outline.
    godot::Color arrow, arrow_outline;
    /// A call's window shows the phone's icon at its left (has_icon): its body and outline.
    bool has_icon = false;
    godot::Color icon, icon_outline;

    /// The frame's thickness in GBA pixels (left/right, top/bottom).
    godot::Vector2 thickness() const;

    /// Paint the frame and page into r, px screen pixels per GBA pixel. The bands are smooth
    /// rounded rectangles, not the GBA's tiles.
    void draw(godot::CanvasItem* ci, godot::Rect2 r, float px) const;

    /// Fallback when a game has no style file: a plain dark frame.
    static const WindowStyle& plain();
};

/// A game's window styles and which kind of window uses which.
class WindowStyles {
public:
    /// GBA pixels per line of text in a window (the client sizes frames from it).
    float line_px = 16;
    int frames = 0;

    /// The style a window of `kind` has when the player's frame option is `frame`
    /// (Snapshot::window_frame, from 0).
    const WindowStyle& style_for(WindowKind kind, int frame) const;

    /// The map name pop-up's style in a theme (Snapshot::map_popup's), or the menu style if the
    /// game has none for it.
    const WindowStyle& map_popup_style(const std::string& theme) const;

    static WindowStyles load(const std::string& game_code);

private:
    std::map<std::string, WindowStyle> styles_;
    std::map<WindowKind, std::string> rule_;
    std::string map_popup_prefix_;
};

}  // namespace gba3d
