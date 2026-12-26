#include "touch_controls.hpp"

#include <algorithm>
#include <cmath>

#include <godot_cpp/classes/font.hpp>
#include <godot_cpp/classes/input_event_mouse.hpp>
#include <godot_cpp/classes/input_event_screen_drag.hpp>
#include <godot_cpp/classes/input_event_screen_touch.hpp>
#include <godot_cpp/classes/viewport.hpp>
#include <godot_cpp/classes/window.hpp>

#include "controller.hpp"
#include "game_session.hpp"

using namespace godot;
namespace keys = emerald::keys;

namespace gba3d {

namespace {

// A direction is held when the finger is this far along it (sin 30°): the diagonals take the
// 30° between two directions, and the straight directions the 60° around them.
constexpr float DiagonalShare = 0.5f;
// No direction within this share of the D-pad's radius from its centre.
constexpr float PadDeadZone = 0.18f;

Rect2 pill(Vector2 centre, Vector2 size) { return Rect2(centre - size / 2, size); }

}  // namespace

void TouchControls::_ready() {
    set_anchors_preset(PRESET_FULL_RECT);
    set_mouse_filter(MOUSE_FILTER_IGNORE);
    set_visible(false);
}

void TouchControls::set_active(bool active) {
    if (active_ == active) return;
    active_ = active;
    set_visible(active);
    if (!active) {
        fingers_.clear();
        update_keys();
    }
}

void TouchControls::set_area(Rect2 area, bool panel) {
    if (area_ == area && panel_ == panel) return;
    area_ = area;
    panel_ = panel;
    layout();
    queue_redraw();
}

void TouchControls::layout() {
    Vector2 o = area_.position, s = area_.size;
    // sized for a thumb: from the shorter side, smaller over the game than in a panel of their own
    float unit = std::min(s.x * 0.5f, s.y) * (panel_ ? 0.5f : 0.22f);
    unit = std::min(unit, s.x * 0.18f);
    // a short panel (a phone with the browser's bars) must still fit L/R, the pad and Start/Select
    if (panel_) unit = std::min(unit, s.y / 3.9f);
    float edge = unit * 0.25f;
    pad_radius_ = unit;
    button_radius_ = unit * 0.42f;
    Vector2 small(unit * 1.1f, unit * 0.42f);
    Vector2 shoulder(unit * 1.4f, unit * 0.5f);
    l_ = Rect2(o + Vector2(edge, edge), shoulder);
    r_ = Rect2(o + Vector2(s.x - edge - shoulder.x, edge), shoulder);
    Vector2 top_middle = o + Vector2(s.x / 2, edge + shoulder.y / 2);
    if (sharpness_text_.empty()) {
        view_ = pill(top_middle, Vector2(unit * 0.9f, shoulder.y));
        sharpness_ = Rect2();
    } else {
        // side by side, a little narrower to fit between L and R
        Vector2 half(unit * 0.8f, shoulder.y), step(unit * 0.45f, 0);
        view_ = pill(top_middle - step, half);
        sharpness_ = pill(top_middle + step, half);
    }
    float bottom = o.y + s.y - edge;
    // in a panel the pad and buttons sit in its middle, over the game they sit low
    float above = edge + shoulder.y + edge * 0.6f + unit, below = unit + edge * 0.6f + small.y + edge;
    float row = panel_ ? o.y + above + std::max(0.f, s.y - above - below) * 0.5f : bottom - small.y - edge - unit;
    pad_centre_ = Vector2(o.x + edge + unit * 1.1f, row);
    Vector2 buttons(o.x + s.x - edge - unit * 1.1f, row);
    // A up and to the right of B, as on the GBA
    a_ = buttons + Vector2(unit * 0.5f, -unit * 0.3f);
    b_ = buttons + Vector2(-unit * 0.5f, unit * 0.3f);
    if (panel_) {
        // halfway between the pad's foot and the panel's
        float y = (row + unit + bottom) / 2;
        select_ = pill(Vector2(o.x + s.x / 2 - small.x * 0.65f, y), small);
        start_ = pill(Vector2(o.x + s.x / 2 + small.x * 0.65f, y), small);
    } else {
        // over the game, everything keeps to the sides, clear of the dialogue box in the middle
        // and the minimap in the top left: L and R above the pad and the buttons, Select and
        // Start below them
        select_ = pill(Vector2(pad_centre_.x, bottom - small.y / 2), small);
        start_ = pill(Vector2(buttons.x, bottom - small.y / 2), small);
        float top = row - unit * 1.3f - shoulder.y;
        l_.position = Vector2(pad_centre_.x - shoulder.x / 2, top);
        r_.position = Vector2(buttons.x - shoulder.x / 2, top);
    }
    // the debug panel's button, small and out of the thumbs' way: in the panel's bottom right
    // corner, beside Start; over the game, in the top right corner
    Vector2 dbg(unit * 0.8f, small.y);
    debug_ = panel_ ? pill(Vector2(o.x + s.x - edge - dbg.x / 2, bottom - dbg.y / 2), dbg)
                    : pill(Vector2(o.x + s.x - edge - dbg.x / 2, o.y + edge + dbg.y / 2), dbg);
}

TouchControls::Part TouchControls::hit(Vector2 p) const {
    // generous: a thumb lands near a button more often than on it
    if (p.distance_to(pad_centre_) <= pad_radius_ * 1.25f) return Part::Pad;
    float da = p.distance_to(a_), db = p.distance_to(b_);
    if (std::min(da, db) <= button_radius_ * 1.35f) return da <= db ? Part::A : Part::B;
    auto near = [&](Rect2 r) { return r.grow(button_radius_ * 0.3f).has_point(p); };
    if (near(l_)) return Part::L;
    if (near(r_)) return Part::R;
    if (near(start_)) return Part::Start;
    if (near(select_)) return Part::Select;
    // before the small buttons' slack: the two are neighbours
    if (view_.has_point(p)) return Part::View;
    if (!sharpness_text_.empty() && near(sharpness_)) return Part::Sharpness;
    if (near(view_)) return Part::View;
    if (near(debug_)) return Part::Debug;
    return Part::None;
}

uint32_t TouchControls::pad_keys(Vector2 p) const {
    Vector2 d = p - pad_centre_;
    float len = d.length();
    if (len < pad_radius_ * PadDeadZone) return 0;
    uint32_t k = 0;
    if (d.x < -len * DiagonalShare) k |= keys::Left;
    if (d.x > len * DiagonalShare) k |= keys::Right;
    if (d.y < -len * DiagonalShare) k |= keys::Up;
    if (d.y > len * DiagonalShare) k |= keys::Down;
    return k;
}

uint32_t TouchControls::keys_for(Part part, Vector2 p) const {
    switch (part) {
        case Part::Pad: return pad_keys(p);
        case Part::A: return keys::A;
        case Part::B: return keys::B;
        case Part::L: return keys::L;
        case Part::R: return keys::R;
        case Part::Start: return keys::Start;
        case Part::Select: return keys::Select;
        default: return 0;
    }
}

void TouchControls::_input(const Ref<InputEvent>& event) {
    // A touch also comes as a mouse event (Godot's emulation, for the first finger), and that
    // comes first. On a control it is ours: the views mustn't take it as a click or a drag
    // (the tile inspector, the debug camera).
    if (Ref<InputEventMouse> m = event; m.is_valid() && m->get_device() == InputEvent::DEVICE_ID_EMULATION) {
        if (!active_) return;
        Vector2 p = get_global_transform_with_canvas().affine_inverse().xform(m->get_position());
        bool blocked = std::any_of(blocked_.begin(), blocked_.end(), [&](const Rect2& r) { return r.has_point(p); });
        if (fingers_.contains(0) || (!blocked && hit(p) != Part::None)) get_viewport()->set_input_as_handled();
        return;
    }
    Ref<InputEventScreenTouch> t = event;
    Ref<InputEventScreenDrag> d = event;
    if (t.is_null() && d.is_null()) return;
    if (!active_) {
        if (t.is_valid() && t->is_pressed()) {
            set_active(true);
            if (on_first_touch) on_first_touch();
        }
        if (!active_) return;
    }
    Transform2D to_local = get_global_transform_with_canvas().affine_inverse();
    if (t.is_valid()) touch(t->get_index(), to_local.xform(t->get_position()), t->is_pressed(), false);
    else touch(d->get_index(), to_local.xform(d->get_position()), true, true);
}

void TouchControls::touch(int index, Vector2 p, bool pressed, bool moved) {
    auto it = fingers_.find(index);
    if (!pressed) {
        if (it == fingers_.end()) return;
        fingers_.erase(it);
        update_keys();
        get_viewport()->set_input_as_handled();
        return;
    }
    if (!moved) {
        bool blocked = std::any_of(blocked_.begin(), blocked_.end(), [&](const Rect2& r) { return r.has_point(p); });
        Part part = blocked ? Part::None : hit(p);
        if (part == Part::None) return;   // not ours: let the rest of the UI have it
        if (part == Part::View) {
            if (on_toggle_view) on_toggle_view();
            queue_redraw();
        } else if (part == Part::Sharpness && on_cycle_sharpness) on_cycle_sharpness();
        else if (part == Part::Debug && on_toggle_debug) on_toggle_debug();
        fingers_[index] = {part, keys_for(part, p)};
    } else {
        if (it == fingers_.end()) return;
        Finger& f = it->second;
        // the D-pad keeps its finger wherever it goes; a button's finger can slide to another button
        if (f.part != Part::Pad && !tapped(f.part)) {
            Part part = hit(p);
            if (part != Part::Pad && !tapped(part)) f.part = part;
        }
        f.keys = keys_for(f.part, p);
    }
    update_keys();
    get_viewport()->set_input_as_handled();
}

void TouchControls::update_keys() {
    uint32_t k = 0;
    for (const auto& [index, f] : fingers_) k |= f.keys;
    if (k != keys_) queue_redraw();
    keys_ = k;
    if (session) session->input.touch = k;
}

void TouchControls::_process(double) {
    if (!active_ || !session) return;
    if (std::string text = sharpness_label ? sharpness_label() : ""; text != sharpness_text_) {
        sharpness_text_ = text;
        layout();
        queue_redraw();
    }
    // the window lost the touches (the page was hidden, an alert): don't leave buttons held
    if (!get_window()->has_focus() && !fingers_.empty()) {
        fingers_.clear();
        update_keys();
    }
}

void TouchControls::_draw() {
    if (!active_) return;
    if (panel_) draw_rect(area_, Color(0.07f, 0.07f, 0.09f));
    float a = panel_ ? 1.f : 0.55f;
    Color fill(1, 1, 1, 0.16f * a), held(1, 1, 1, 0.45f * a), line(1, 1, 1, 0.5f * a), ink(1, 1, 1, 0.9f * a);
    // a dark rim, so a button still shows over something white (a window, a sandy path)
    Color rim(0, 0, 0, 0.3f * a);
    float rim_w = std::max(1.f, button_radius_ * 0.05f);
    Ref<Font> font = get_theme_default_font();
    auto label = [&](Vector2 centre, const char* text, float size) {
        int px = std::max(8, static_cast<int>(size));
        String s = String::utf8(text);
        Vector2 sz = font->get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, px);
        Vector2 at = centre + Vector2(-sz.x / 2, font->get_ascent(px) - sz.y / 2);
        draw_string(font, at + Vector2(1, 1) * rim_w, s, HORIZONTAL_ALIGNMENT_LEFT, -1, px, rim);
        draw_string(font, at, s, HORIZONTAL_ALIGNMENT_LEFT, -1, px, ink);
    };
    auto rounded = [&](Rect2 r, bool on, const char* text) {
        // one polygon, so the see-through fill doesn't darken where parts overlap
        float rad = r.size.y / 2;
        PackedVector2Array pts;
        constexpr int Steps = 12;
        for (int i = 0; i <= Steps; i++) {
            float t = 3.14159265f / 2 + 3.14159265f * i / Steps;
            pts.push_back(r.position + Vector2(rad, rad) + Vector2(std::cos(t), std::sin(t)) * rad);
        }
        for (int i = 0; i <= Steps; i++) {
            float t = -3.14159265f / 2 + 3.14159265f * i / Steps;
            pts.push_back(r.position + Vector2(r.size.x - rad, rad) + Vector2(std::cos(t), std::sin(t)) * rad);
        }
        draw_colored_polygon(pts, on ? held : fill);
        pts.push_back(pts[0]);
        draw_polyline(pts, rim, rim_w, true);
        label(r.get_center(), text, r.size.y * 0.5f);
    };

    // the D-pad: a cross, its held arms lit
    float arm = pad_radius_ * 0.36f;
    Vector2 c = pad_centre_;
    draw_circle(c, pad_radius_ * 1.05f, Color(1, 1, 1, 0.06f * a));
    draw_arc(c, pad_radius_ * 1.05f, 0, 6.2832f, 48, rim, rim_w, true);
    struct Arm {
        uint32_t bit;
        Vector2 dir;
    };
    for (Arm m :
         {Arm{keys::Up, {0, -1}}, Arm{keys::Down, {0, 1}}, Arm{keys::Left, {-1, 0}}, Arm{keys::Right, {1, 0}}}) {
        Vector2 far = c + m.dir * pad_radius_, side(m.dir.y, m.dir.x);
        Vector2 near = c + m.dir * arm;
        PackedVector2Array quad;
        quad.push_back(near - side * arm);
        quad.push_back(far - side * arm);
        quad.push_back(far + side * arm);
        quad.push_back(near + side * arm);
        draw_colored_polygon(quad, keys_ & m.bit ? held : fill);
        // an arrow on each arm
        Vector2 tip = c + m.dir * pad_radius_ * 0.8f, base = c + m.dir * pad_radius_ * 0.55f;
        PackedVector2Array arrow;
        arrow.push_back(tip);
        arrow.push_back(base + side * arm * 0.5f);
        arrow.push_back(base - side * arm * 0.5f);
        draw_colored_polygon(arrow, line);
    }
    draw_rect(Rect2(c - Vector2(arm, arm), Vector2(arm, arm) * 2), fill);

    draw_circle(a_, button_radius_, keys_ & keys::A ? held : fill);
    draw_circle(b_, button_radius_, keys_ & keys::B ? held : fill);
    draw_arc(a_, button_radius_, 0, 6.2832f, 32, rim, rim_w, true);
    draw_arc(b_, button_radius_, 0, 6.2832f, 32, rim, rim_w, true);
    label(a_, "A", button_radius_ * 0.9f);
    label(b_, "B", button_radius_ * 0.9f);
    rounded(l_, keys_ & keys::L, "L");
    rounded(r_, keys_ & keys::R, "R");
    rounded(select_, keys_ & keys::Select, "SELECT");
    rounded(start_, keys_ & keys::Start, "START");
    rounded(view_, false, toggle_label ? toggle_label() : "3D");
    if (!sharpness_text_.empty()) rounded(sharpness_, false, sharpness_text_.c_str());
    rounded(debug_, false, "DBG");
}

}  // namespace gba3d
