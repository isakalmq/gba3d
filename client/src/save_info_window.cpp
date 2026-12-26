#include "save_info_window.hpp"

#include <algorithm>

#include "game_session.hpp"
#include "window_layout.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

void SaveInfoWindow::_ready() {
    GameWindow::_ready();
    set_mouse_filter(MOUSE_FILTER_IGNORE);
}

void SaveInfoWindow::_process(double) {
    const Snapshot& s = session->snapshot();
    info_.reset();
    if (s.mode != Mode::Screen && s.save_info) info_ = s.save_info;
    set_visible(info_.has_value());
    if (!info_) return;
    update_style();
    queue_redraw();
}

void SaveInfoWindow::_draw() {
    if (!info_) return;
    measure();
    float gap = font_size_ * 1.5f, w = text_width(info_->location);
    for (const auto& r : info_->rows) w = std::max(w, text_width(r.label) + gap + text_width(r.value));
    w = std::max(w, font_size_ * 9.f);   // a steady width, as the game's fixed-size window
    Rect2 box(margin(), margin() * window_layout::EdgeMargin, w + 2 * pad().x,
              2 * pad().y + (info_->rows.size() + 1) * line_height_);
    style_->draw(this, box, px_);
    Vector2 at = box.position + pad();
    draw_text(info_->location, at);
    for (size_t i = 0; i < info_->rows.size(); i++) {
        const auto& row = info_->rows[i];
        float y = (i + 1) * line_height_;
        draw_text(row.label, at + Vector2(0, y));
        draw_text(row.value, at + Vector2(w - text_width(row.value), y));
    }
}

}  // namespace gba3d
