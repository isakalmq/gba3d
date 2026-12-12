#include "map_name_popup.hpp"

#include <algorithm>

#include "game_session.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

void MapNamePopup::_ready() {
    GameWindow::_ready();
    set_mouse_filter(MOUSE_FILTER_IGNORE);
}

void MapNamePopup::_process(double) {
    const Snapshot& s = session->snapshot();
    popup_.reset();
    if (s.mode != Mode::Screen && s.map_popup && s.map_popup->shown > 0) popup_ = s.map_popup;
    set_visible(popup_.has_value());
    if (!popup_) return;
    update_style();
    style_ = &session->windows.map_popup_style(popup_->theme);
    queue_redraw();
}

void MapNamePopup::_draw() {
    if (!popup_) return;
    measure();
    // a steady width, as the game's fixed-size window (80 pixels inside), wider for a long name
    float w = std::max(text_width(popup_->name), font_size_ * 8.f) + 2 * pad().x;
    float h = 2 * pad().y + line_height_;
    float top = margin() * 0.8f;
    // slides down from above the top edge, as the game scrolls it
    Rect2 box(margin(), top - (1.f - popup_->shown) * (top + h), w, h);
    style_->draw(this, box, px_);
    draw_text(popup_->name, box.position + Vector2((w - text_width(popup_->name)) / 2, pad().y));
}

}  // namespace gba3d
