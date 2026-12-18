#include "window_style.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>

#include "json_read.hpp"

#include <godot_cpp/classes/file_access.hpp>
#include <godot_cpp/classes/style_box_flat.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

using namespace godot;

namespace gba3d {

namespace {

Color hex(const std::string& s) { return Color::html(String(s.c_str())); }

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
        "plain",
        {{Color::html("39414f"), 2, 2}, {Color::html("d8dce0"), 1, 1}},
        Color::html("fbfbf8"),
        Color::html("3b3d45"),
        Color::html("d5d5cd"),
        Color::html("e00808"),
        Color::html("3b3d45"),
        false,
        Color(),
        Color(),
    };
    return s;
}

const WindowStyle& WindowStyles::style_for(WindowKind kind, int frame) const {
    auto r = rule_.find(kind);
    std::string rule = r != rule_.end() ? r->second : "frame";
    std::string name =
        rule == "frame" ? "frame_" + std::to_string(std::clamp(frame, 0, std::max(0, frames - 1)) + 1) : rule;
    auto s = styles_.find(name);
    return s != styles_.end() ? s->second : WindowStyle::plain();
}

const WindowStyle& WindowStyles::map_popup_style(const std::string& theme) const {
    auto s = styles_.find(map_popup_prefix_ + theme);
    return s != styles_.end() && !map_popup_prefix_.empty() ? s->second : style_for(WindowKind::Menu, 0);
}

WindowStyles WindowStyles::load(const std::string& game_code) {
    WindowStyles ws;
    std::string code = game_code;
    for (auto& c : code) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    String path = String("res://assets/ui/windows_") + code.c_str() + ".json";
    if (!FileAccess::file_exists(path)) {
        UtilityFunctions::push_warning("no window styles for ", game_code.c_str(), " (", path, ")");
        return ws;
    }
    namespace J = json_read;
    auto f = J::parse(FileAccess::get_file_as_string(path).utf8().get_data());
    if (!f.is_object()) {
        UtilityFunctions::push_error(path, ": not a JSON object");
        return ws;
    }
    ws.line_px = J::number(f, "line_px", 16.f);
    ws.frames = J::integer(f, "frames", 0);
    ws.rule_[WindowKind::Dialogue] = J::string(f, "dialogue", "frame");
    ws.rule_[WindowKind::Menu] = J::string(f, "menus", "frame");
    ws.rule_[WindowKind::Call] = J::string(f, "calls", ws.rule_[WindowKind::Dialogue]);
    ws.map_popup_prefix_ = J::string(f, "map_popup", "");
    for (const auto& [name, s] : J::object(f, "styles").items()) {
        WindowStyle style;
        style.name = name;
        for (const auto& b : J::array(s, "bands"))
            style.bands.push_back(
                {hex(J::string(b, "color", "000000")), J::number(b, "side", 0.f), J::number(b, "top", 0.f)});
        style.page = hex(J::string(s, "page", "ffffff"));
        style.ink = hex(J::string(s, "ink", "404040"));
        style.shadow = hex(J::string(s, "shadow", "d0d0d0"));
        style.arrow = hex(J::string(s, "arrow", "e00808"));
        style.arrow_outline = hex(J::string(s, "arrow_outline", "404040"));
        style.has_icon = s.is_object() && s.contains("icon");
        style.icon = hex(J::string(s, "icon", "ffc573"));
        style.icon_outline = hex(J::string(s, "icon_outline", "ac6229"));
        ws.styles_[name] = std::move(style);
    }
    return ws;
}

}  // namespace gba3d
