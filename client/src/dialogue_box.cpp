#include "dialogue_box.hpp"

#include <algorithm>
#include <cmath>

#include <godot_cpp/classes/input_event_mouse_button.hpp>
#include <godot_cpp/classes/time.hpp>

#include "game_session.hpp"
#include "intents.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {
std::vector<std::string> lines_of(const std::string& s) {
    std::vector<std::string> out;
    size_t start = 0;
    for (size_t i; (i = s.find('\n', start)) != std::string::npos; start = i + 1) out.push_back(s.substr(start, i - start));
    out.push_back(s.substr(start));
    return out;
}
}  // namespace

void DialogueBox::_process(double) {
    const Snapshot& s = session->snapshot();
    const TextInfo* text = s.mode != Mode::Screen && s.text ? &*s.text : nullptr;
    set_visible(text != nullptr);
    if (!text) return;
    page_ = text->box();
    call_ = text->kind == "call";
    menu_.reset();
    if (s.menu && s.menu->kind == "yesno" && !s.menu->items.empty()) menu_ = s.menu;
    update_style();
    // the game's down arrow, only at a page prompt (there's more text); the last page waits
    // for A without one, as on the GBA
    arrow_ = text->waiting;
    queue_redraw();
}

bool DialogueBox::_has_point(const Vector2& point) const {
    return is_visible() && (box_.has_point(point) || (menu_ && menu_box_.has_point(point)));
}

void DialogueBox::_gui_input(const Ref<InputEvent>& event) {
    Ref<InputEventMouseButton> mb = event;
    if (mb.is_null() || !mb->is_pressed() || mb->get_button_index() != MOUSE_BUTTON_LEFT) return;
    if (menu_ && menu_box_.has_point(mb->get_position())) {
        int choice = 0;
        in_style(*menu_style_, [&] { choice = choice_at(menu_box_, mb->get_position(), static_cast<int>(menu_->items.size())); });
        session->submit(emerald::Intent::choose(choice));
    } else session->submit(emerald::Intent::advance_text());
    accept_event();
}

void DialogueBox::layout() {
    measure();
    Vector2 size = get_size();
    float max_w = size.x - 2 * margin();
    float text_w = 0;
    for (const auto& line : lines_of(page_)) text_w = std::max(text_w, text_width(line));
    // the game wraps its lines for its own 6-pixel font; scale down if one doesn't fit
    float room = text_left() + pad().x;
    if (text_w + room > max_w) measure(font_size_ * (max_w - room) / text_w);
    float w = std::min(max_w, font_size_ * 26.f);
    float h = 2 * pad().y + 2 * line_height_;
    box_ = Rect2((size.x - w) / 2, size.y - h - margin() * 0.8f, w, h);
    if (menu_) {
        Vector2 ms;
        in_style(*menu_style_, [&] { ms = choice_box_size(menu_->items); });
        menu_box_ = Rect2(box_.get_end().x - ms.x, box_.position.y - ms.y - px_ * 4, ms.x, ms.y);
    }
}

void DialogueBox::draw_more_arrow(Vector2 c, float w) {
    auto shape = [&](float inset) {
        // the point's edges run at 45°, so the inner shape's shoulder rises to keep the outline even
        float h = w / 2 - inset, top = -w / 2 + inset, shoulder = -inset * 0.414f, tip = w / 2 - inset * 1.414f;
        PackedVector2Array pts;
        pts.push_back(c + Vector2(-h, top));
        pts.push_back(c + Vector2(h, top));
        pts.push_back(c + Vector2(h, shoulder));
        pts.push_back(c + Vector2(0, tip));
        pts.push_back(c + Vector2(-h, shoulder));
        return pts;
    };
    draw_colored_polygon(shape(0), style_->arrow_outline);
    draw_colored_polygon(shape(w * 0.14f), style_->arrow);
}

float DialogueBox::text_left() const {
    // the GBA prints a call's text 32 pixels in, past the icon (InitMatchCallTextPrinter)
    return pad().x + (style_->has_icon ? line_height_ * 1.6f : 0.f);
}

void DialogueBox::draw_call_icon(Vector2 c, float h) {
    // turning: its width follows the cosine of its angle, as the GBA's 8 frames of it spin
    float t = Time::get_singleton()->get_ticks_msec() / 1000.f;
    float w = h * 0.72f * std::max(0.25f, std::abs(std::cos(t * 1.6f)));
    auto oval = [&](float rx, float ry, Color color) {
        PackedVector2Array pts;
        for (int i = 0; i < 32; i++) {
            float a = static_cast<float>(i) / 32 * 6.2831853f;
            pts.push_back(c + Vector2(std::cos(a) * rx, std::sin(a) * ry));
        }
        draw_colored_polygon(pts, color);
    };
    float edge = std::max(1.f, px_ * 1.2f);
    oval(w / 2, h / 2, style_->icon_outline);
    oval(std::max(0.f, w / 2 - edge), h / 2 - edge, style_->icon);
}

void DialogueBox::_draw() {
    layout();
    style_->draw(this, box_, px_);
    auto lines = lines_of(page_);
    Vector2 text_at = box_.position + Vector2(text_left(), pad().y);
    if (style_->has_icon) draw_call_icon(box_.position + Vector2(pad().x + line_height_ * 0.6f, box_.size.y / 2), line_height_ * 1.4f);
    for (size_t i = 0; i < lines.size(); i++) draw_text(lines[i], text_at + Vector2(0, i * line_height_));
    if (arrow_) {
        float t = Time::get_singleton()->get_ticks_msec() / 1000.f;
        float bob = (std::abs(std::sin(t * 4.5f)) - 0.5f) * px_ * 2.f;
        // where the game draws it: at its text printer's position, just after the last
        // character printed on the page
        float w = font_size_ * 0.8f;
        size_t last = lines.size() - 1;
        Vector2 c = text_at + Vector2(text_width(lines[last]) + font_size_ * 0.2f + w / 2, (last + 0.5f) * line_height_ + bob);
        draw_more_arrow(c, w);
    }
    if (menu_) in_style(*menu_style_, [&] { draw_choices(menu_box_, menu_->items, menu_->cursor); });
}

}  // namespace gba3d
