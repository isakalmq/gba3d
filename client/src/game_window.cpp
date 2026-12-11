#include "game_window.hpp"

#include <algorithm>

#include <godot_cpp/classes/font_file.hpp>
#include <godot_cpp/classes/font_variation.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/classes/text_server.hpp>
#include <godot_cpp/classes/text_server_manager.hpp>

#include "game_session.hpp"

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
    set_mouse_filter(MOUSE_FILTER_STOP);
    set_default_cursor_shape(CURSOR_POINTING_HAND);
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

void GameWindow::measure(float font_size) {
    font_size_ = font_size > 0 ? font_size : std::clamp(get_size().y * 0.042f, 17.f, 30.f);
    line_height_ = font_->get_height(static_cast<int>(font_size_)) * 1.08f;
    px_ = line_height_ / session->windows.line_px;
}

float GameWindow::margin() const { return std::max(12.f, get_size().x * 0.03f); }

float GameWindow::text_width(const std::string& s) const {
    return font_->get_string_size(String::utf8(s.c_str()), HORIZONTAL_ALIGNMENT_LEFT, -1, static_cast<int>(font_size_)).x;
}

Vector2 GameWindow::pad() const { return style_->thickness() * px_ + Vector2(font_size_ * 0.75f, font_size_ * 0.5f); }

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

int GameWindow::choice_at(Rect2 box, Vector2 p, int count) const {
    return std::clamp(static_cast<int>((p.y - box.position.y - pad().y) / line_height_), 0, std::max(0, count - 1));
}

void GameWindow::draw_text(const std::string& line, Vector2 top_left) {
    int size = static_cast<int>(font_size_);
    Vector2 pos = top_left + Vector2(0, (line_height_ - font_->get_height(size)) / 2 + font_->get_ascent(size));
    float o = std::max(1.f, font_size_ * 0.07f);
    String text = String::utf8(line.c_str());
    draw_string(font_, pos + Vector2(o, o), text, HORIZONTAL_ALIGNMENT_LEFT, -1, size, style_->shadow);
    draw_string(font_, pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, size, style_->ink);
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
