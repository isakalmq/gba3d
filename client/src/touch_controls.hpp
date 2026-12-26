// The GBA's buttons on screen, for phones and tablets: a D-pad, A and B, L and R, Start and
// Select, and small buttons (a phone has no F1, F3 or F7) that switch between the 2D and 3D views,
// change how sharp the 3D view is drawn and open the debug panel.
// Held buttons go to the game through the session's ButtonInput, like a gamepad's.
//
// Several fingers at once (walk and hold B to run). A finger keeps the control it landed on
// while it moves: on the D-pad it steers by angle (diagonals hold both directions), and a
// finger on a button can slide over to another one (A to B). It reads touches in _input,
// before the GUI, and takes only those that land on a control.
//
// Main places it: `area` is the part of the control it lays the buttons out in. In portrait it
// is a panel under the game (drawn opaque); in landscape it is the whole screen, over the game
// (drawn see-through).
#pragma once

#include <cstdint>
#include <functional>
#include <map>
#include <utility>
#include <vector>
#include <string>

#include <godot_cpp/classes/control.hpp>
#include <godot_cpp/classes/input_event.hpp>

namespace gba3d {

class GameSession;

class TouchControls : public godot::Control {
    GDCLASS(TouchControls, godot::Control)

public:
    GameSession* session = nullptr;
    /// Called when the 2D/3D button is tapped.
    std::function<void()> on_toggle_view;
    /// What the 2D/3D button says (the view it switches to).
    std::function<const char*()> toggle_label;
    /// Called when the sharpness button is tapped.
    std::function<void()> on_cycle_sharpness;
    /// What the sharpness button says (the sharpness now); empty hides the button.
    std::function<std::string()> sharpness_label;
    /// Called when the DBG button is tapped (DebugPanel).
    std::function<void()> on_toggle_debug;
    /// Called once, when the first touch shows that the player has a touch screen.
    std::function<void()> on_first_touch;

    /// Whether the controls are in use: a touch screen was found, or --touch.
    bool active() const { return active_; }
    void set_active(bool active);
    /// Where the buttons go (local coordinates), and whether that is a panel of its own.
    void set_area(godot::Rect2 area, bool panel);
    /// Parts of the screen whose touches go to the UI there (the debug panels), not the buttons.
    void set_blocked(std::vector<godot::Rect2> rects) { blocked_ = std::move(rects); }

    void _ready() override;
    void _process(double delta) override;
    void _draw() override;
    void _input(const godot::Ref<godot::InputEvent>& event) override;

protected:
    static void _bind_methods() {}

private:
    enum class Part { None, Pad, A, B, L, R, Start, Select, View, Sharpness, Debug };
    struct Finger {
        Part part = Part::None;
        uint32_t keys = 0;
    };

    /// A button that does its work when tapped, instead of holding a GBA button.
    static bool tapped(Part part) { return part == Part::View || part == Part::Sharpness || part == Part::Debug; }
    void layout();
    Part hit(godot::Vector2 p) const;
    uint32_t keys_for(Part part, godot::Vector2 p) const;
    uint32_t pad_keys(godot::Vector2 p) const;
    void touch(int index, godot::Vector2 p, bool pressed, bool moved);
    void update_keys();

    bool active_ = false;
    bool panel_ = false;
    godot::Rect2 area_;
    std::vector<godot::Rect2> blocked_;
    // the layout, from area_
    godot::Vector2 pad_centre_;
    float pad_radius_ = 0, button_radius_ = 0;
    godot::Vector2 a_, b_;
    godot::Rect2 l_, r_, start_, select_, view_, sharpness_, debug_;
    std::string sharpness_text_;   // what its button says now; empty: no button
    std::map<int, Finger> fingers_;
    uint32_t keys_ = 0;
};

}  // namespace gba3d
