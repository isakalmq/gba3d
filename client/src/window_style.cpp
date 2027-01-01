#include "window_style.hpp"

#include <algorithm>
#include <cmath>

#include "asset_json.hpp"

#include <godot_cpp/classes/style_box_flat.hpp>

using namespace godot;
using emerald::Tag;
using emerald::decode::optional;
using emerald::decode::required;

namespace gba3d {

namespace {

Rect2 inset(Rect2 r, Vector2 d) { return Rect2(r.position + d, r.size - 2 * d); }

Ref<StyleBoxFlat> box(Color c, float radius) {
    Ref<StyleBoxFlat> sb;
    sb.instantiate();
    sb->set_bg_color(c);
    sb->set_anti_aliased(true);
    sb->set_aa_size(0.6f);
    sb->set_corner_radius_all(static_cast<int>(std::lround(radius)));
    return sb;
}

}  // namespace

Vector2 WindowStyle::thickness() const {
    Vector2 t;
    for (const auto& b : bands) t += Vector2(b.side, b.top);
    return t;
}

void WindowStyle::draw(CanvasItem* ci, Rect2 r, float px) const {
    constexpr float Radius = 4.5f;   // outer corner radius, in GBA pixels
    auto shadow_box = box(Color(0, 0, 0, 0.3f), Radius * px);
    shadow_box->set_shadow_color(Color(0, 0, 0, 0.3f));
    shadow_box->set_shadow_size(static_cast<int>(std::lround(px * 4)));
    shadow_box->set_shadow_offset(Vector2(0, px * 1.5f));
    shadow_box->set_bg_color(Color(0, 0, 0, 0));
    ci->draw_style_box(shadow_box, r);
    Vector2 in;
    for (const auto& b : bands) {
        ci->draw_style_box(box(b.color, std::max(1.f, Radius - std::min(in.x, in.y)) * px), inset(r, in * px));
        in += Vector2(b.side, b.top);
    }
    ci->draw_style_box(box(page, std::max(1.f, Radius - std::min(in.x, in.y)) * px), inset(r, in * px));
}

const WindowStyle& WindowStyle::plain() {
    static const WindowStyle s{
        {{Color::html("39414f"), 2, 2}, {Color::html("d8dce0"), 1, 1}},
        Color::html("fbfbf8"),
        Color::html("3b3d45"),
        Color::html("d5d5cd"),
        Color::html("e00808"),
        Color::html("3b3d45"),
        "",
    };
    return s;
}

constexpr auto fields(Tag<WindowStyle::Band>) {
    using B = WindowStyle::Band;
    return std::tuple{required("color", &B::color), required("side", &B::side), required("top", &B::top)};
}
constexpr auto fields(Tag<WindowStyle>) {
    using S = WindowStyle;
    return std::tuple{required("bands", &S::bands), required("page", &S::page),
                      required("ink", &S::ink),     required("shadow", &S::shadow),
                      required("arrow", &S::arrow), required("arrow_outline", &S::arrow_outline),
                      optional("icon", &S::icon)};
}
constexpr auto fields(Tag<WindowStyles>) {
    using S = WindowStyles;
    return std::tuple{optional("line_px", &S::line_px),   required("frames", &S::frames),
                      required("dialogue", &S::dialogue), required("menus", &S::menus),
                      required("calls", &S::calls),       optional("map_popup", &S::map_popup),
                      required("styles", &S::styles)};
}

const WindowStyle& WindowStyles::style_for(WindowKind kind, int frame) const {
    const std::string& rule = kind == WindowKind::Dialogue ? dialogue : kind == WindowKind::Menu ? menus : calls;
    const int frame_number = std::clamp(frame, 0, std::max(0, frames - 1)) + 1;
    const auto s = styles.find(rule == "frame" ? "frame_" + std::to_string(frame_number) : rule);
    return s != styles.end() ? s->second : WindowStyle::plain();
}

const WindowStyle& WindowStyles::map_popup_style(const std::string& theme) const {
    const auto s = styles.find(map_popup + theme);
    return s != styles.end() && !map_popup.empty() ? s->second : style_for(WindowKind::Menu, 0);
}

WindowStyles WindowStyles::load(const std::string& game_code) {
    return load_game_json<WindowStyles>("res://assets/ui/windows_", game_code, "window styles");
}

}  // namespace gba3d
