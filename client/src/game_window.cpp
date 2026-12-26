#include "game_window.hpp"

#include <algorithm>

#include <godot_cpp/classes/font_file.hpp>
#include <godot_cpp/classes/font_variation.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/classes/text_server.hpp>
#include <godot_cpp/classes/text_server_manager.hpp>

#include "game_session.hpp"
#include "window_layout.hpp"

using namespace godot;

namespace gba3d {

namespace {
Ref<Font> window_font() {
    Ref<FontVariation> f;
    f.instantiate();
    f->set_base_font(ResourceLoader::get_singleton()->load("res://assets/fonts/Nunito.ttf"));
    Dictionary variation;
    variation[TextServerManager::get_singleton()->get_primary_interface()->name_to_tag("wght")] = 650;
    f->set_variation_opentype(variation);
    return f;
}
}  // namespace

void GameWindow::_ready() {
    set_anchors_preset(PRESET_FULL_RECT);
    set_mouse_filter(MOUSE_FILTER_IGNORE);
    set_visible(false);
    font_ = window_font();
}

void GameWindow::update_style() {
    style_ = &session->windows.style_for(kind(), session->window_frame());
    menu_style_ = &session->windows.style_for(WindowKind::Menu, session->window_frame());
}

void GameWindow::in_style(const WindowStyle& s, const std::function<void()>& draw) {
    const WindowStyle* keep = style_;
    style_ = &s;
    draw();
    style_ = keep;
}

void GameWindow::measure() {
    constexpr float LineSpacing = 1.08f;
    const WindowStyles& w = session->windows;
    window_layout::Measures m;
    m.margin = margin();
    m.line = font_->get_height(100) / 100.f * LineSpacing;
    // the thickest frame the player can choose, so the text keeps its size whichever it is
    for (int i = 0; i < std::max(1, w.frames); i++)
        m.menu_frame = std::max(m.menu_frame, w.style_for(WindowKind::Menu, i).thickness().y / w.line_px);
    m.dialogue_frame = w.style_for(WindowKind::Dialogue, session->window_frame()).thickness().y / w.line_px;
    font_size_ = window_layout::font_size(get_size().x, get_size().y, m);
    line_height_ = font_->get_height(static_cast<int>(font_size_)) * LineSpacing;
    px_ = line_height_ / session->windows.line_px;
}

float GameWindow::margin() const { return std::max(12.f, get_size().x * 0.03f); }

float GameWindow::plain_width(const std::string& s, int size) const {
    return font_->get_string_size(String::utf8(s.c_str()), HORIZONTAL_ALIGNMENT_LEFT, -1, size).x;
}

float GameWindow::icon_width(const TextRun& r) const {
    float d = font_size_ * 0.95f;
    if (r.dpad || r.text.size() <= 1) return d + font_size_ * 0.1f;
    return plain_width(r.text, static_cast<int>(font_size_ * 0.6f)) + d * 0.6f + font_size_ * 0.1f;
}

float GameWindow::text_width(const std::string& s) const {
    float w = 0;
    for (const auto& r : text_runs(s)) w += r.icon ? icon_width(r) : plain_width(r.text, static_cast<int>(font_size_));
    return w;
}

Vector2 GameWindow::pad() const {
    return style_->thickness() * px_ + Vector2(font_size_ * 0.75f, font_size_ * window_layout::TextPad);
}

float GameWindow::cursor_x() const { return style_->thickness().x * px_ + font_size_ * 0.5f; }

Vector2 GameWindow::choice_box_size(const std::vector<std::string>& items) const {
    float w = 0;
    for (const auto& o : items) w = std::max(w, text_width(o));
    return Vector2(choice_text_x() + w + pad().x + font_size_ * 0.6f, 2 * pad().y + items.size() * line_height_);
}

void GameWindow::draw_choices(Rect2 box, const std::vector<std::string>& items, int cursor) {
    style_->draw(this, box, px_);
    Vector2 at = box.position + Vector2(0, pad().y);
    for (size_t i = 0; i < items.size(); i++) draw_text(items[i], at + Vector2(choice_text_x(), i * line_height_));
    if (cursor >= 0 && cursor < static_cast<int>(items.size()))
        draw_triangle(at + Vector2(cursor_x(), (cursor + 0.5f) * line_height_), font_size_ * 0.3f, false, style_->ink);
}

void GameWindow::draw_text(const std::string& line, Vector2 top_left) {
    int size = static_cast<int>(font_size_);
    Vector2 pos = top_left + Vector2(0, (line_height_ - font_->get_height(size)) / 2 + font_->get_ascent(size));
    float o = std::max(1.f, font_size_ * 0.07f);
    for (const auto& r : text_runs(line)) {
        if (r.icon) {
            draw_icon(r, Vector2(pos.x, top_left.y + line_height_ / 2), o);
            pos.x += icon_width(r);
            continue;
        }
        String text = String::utf8(r.text.c_str());
        draw_string(font_, pos + Vector2(o, o), text, HORIZONTAL_ALIGNMENT_LEFT, -1, size, style_->shadow);
        draw_string(font_, pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, size, style_->ink);
        pos.x += plain_width(r.text, size);
    }
}

void GameWindow::draw_icon(const TextRun& r, Vector2 left_mid, float shadow) {
    // The game's keypad icons are small dark buttons with a light letter, and a cross for the
    // direction pad: drawn in the window's ink, with its page colour for the letter.
    float d = font_size_ * 0.95f, w = icon_width(r) - font_size_ * 0.1f;
    Rect2 box(left_mid - Vector2(0, d / 2), Vector2(w, d));
    auto shape = [&](Vector2 off, Color c) {
        if (r.dpad) {
            float t = d * 0.34f;
            draw_rect(Rect2(box.position + off + Vector2(0, (d - t) / 2), Vector2(d, t)), c);
            draw_rect(Rect2(box.position + off + Vector2((d - t) / 2, 0), Vector2(t, d)), c);
            return;
        }
        Vector2 a = box.position + off + Vector2(d / 2, d / 2), b = a + Vector2(w - d, 0);
        draw_circle(a, d / 2, c);
        draw_circle(b, d / 2, c);
        if (w > d) draw_rect(Rect2(a - Vector2(0, d / 2), Vector2(w - d, d)), c);
    };
    shape(Vector2(shadow, shadow), style_->shadow);
    shape(Vector2(), style_->ink);
    if (r.dpad) return;
    int size = static_cast<int>(font_size_ * (r.text.size() <= 1 ? 0.75f : 0.6f));
    String label = String::utf8(r.text.c_str());
    float lw = plain_width(r.text, size);
    Vector2 at(box.position.x + (w - lw) / 2, left_mid.y - font_->get_height(size) / 2 + font_->get_ascent(size));
    draw_string(font_, at, label, HORIZONTAL_ALIGNMENT_LEFT, -1, size, style_->page);
}

void GameWindow::draw_triangle(Vector2 c, float s, bool down, Color color) {
    PackedVector2Array pts;
    if (down) {
        pts.push_back(c + Vector2(-s, -s * 0.6f));
        pts.push_back(c + Vector2(s, -s * 0.6f));
        pts.push_back(c + Vector2(0, s * 0.7f));
    } else {
        pts.push_back(c + Vector2(-s * 0.6f, -s));
        pts.push_back(c + Vector2(s * 0.7f, 0));
        pts.push_back(c + Vector2(-s * 0.6f, s));
    }
    draw_colored_polygon(pts, color);
}

}  // namespace gba3d
