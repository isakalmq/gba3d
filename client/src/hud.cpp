#include "hud.hpp"

#include <cctype>
#include <cmath>
#include <cstdio>

#include <godot_cpp/classes/font.hpp>
#include <godot_cpp/classes/style_box_flat.hpp>
#include <godot_cpp/classes/theme.hpp>
#include <godot_cpp/classes/theme_db.hpp>

#include "game_session.hpp"
#include "intents.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

const char* mode_color(Mode m) {
    switch (m) {
        case Mode::Overworld: return "#50c878";
        case Mode::Script: return "#f0c850";
        case Mode::Menu: return "#f0a050";
        case Mode::Direct: return "#78aaff";
        case Mode::Screen: return "#e66ee6";
        default: return "#969696";
    }
}

std::string escape(const std::string& s) {
    std::string out;
    for (char c : s) {
        if (c == '[') out += "[lb]";
        else if (c == '\n') out += " / ";
        else out += c;
    }
    return out;
}

std::string upper(std::string s) {
    for (auto& c : s) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    return s;
}

std::string lower(std::string s) {
    for (auto& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}

}  // namespace

void Hud::_ready() {
    // The theme looks fonts up by class, and from an extension class it doesn't reach
    // RichTextLabel's: take its bold font (the mode is drawn in it) from the default theme.
    if (auto theme = ThemeDB::get_singleton()->get_default_theme(); theme.is_valid())
        add_theme_font_override("bold_font", theme->get_font("bold_font", "RichTextLabel"));
    set_use_bbcode(true);
    set_scroll_active(false);
    set_fit_content(false);
    set_mouse_filter(MOUSE_FILTER_IGNORE);
    add_theme_font_size_override("normal_font_size", 13);
    add_theme_font_size_override("bold_font_size", 13);
    // dark behind the text, so it reads over the view too (portrait, a phone turned sideways)
    Ref<StyleBoxFlat> box;
    box.instantiate();
    box->set_bg_color(Color(0.06f, 0.06f, 0.08f, 0.75f));
    box->set_corner_radius_all(6);
    box->set_content_margin_all(6);
    add_theme_stylebox_override("normal", box);
}

void Hud::_process(double) {
    const Snapshot& s = session->snapshot();
    std::string sb;
    char buf[64];
    sb += "[b][color=" + std::string(mode_color(s.mode)) + "]" + upper(mode_name(s.mode)) + "[/color][/b]  screen " +
          s.screen;
    if (s.fade.amount > 0) {
        // rounded half away from zero, as the C# client did
        std::snprintf(buf, sizeof buf, "  fade %.2f", std::round(s.fade.amount * 100.0) / 100.0);
        sb += buf;
    }
    if (session->speed > 1) sb += "  [color=#f0c850][" + std::to_string(session->speed) + "x][/color]";
    sb += "\nmap " + s.map_name + " (" + std::to_string(s.map_group) + "." + std::to_string(s.map_num) + ")   frame " +
          std::to_string(s.frame) + "   view " + (view_name ? view_name() : std::string("2d")) + " (F3)";
    if (player_animation)
        if (auto anim = player_animation(); !anim.empty()) sb += "   anim " + anim;
    sb += '\n';
    if (const auto& p = s.player) {
        sb += "player (" + std::to_string(p->x) + "," + std::to_string(p->y) + ") elev " +
              std::to_string(p->elevation) + " facing " + lower(intents::dir_name(p->facing)) +
              (p->moving ? " moving" : "") + (p->surfing ? " surf" : "") + (p->on_bike ? " bike" : "") + "\n";
    }
    const Intent* cur = session->current_intent();
    sb += "[color=#f0dc50]intent: " + (cur ? intents::describe(*cur) : std::string("-")) + "[/color]\n";
    int shown = 0;
    for (const auto& it : session->recent_intents())
        if (it->finished() && shown++ < 3) sb += "[color=#aaaa8c]  " + intents::describe(*it) + "[/color]\n";
    if (const auto& t = s.text) sb += "[color=white]text: " + escape(t->shown) + "[/color]\n";
    if (const auto& m = s.menu) {
        sb += "[color=#ffc878]menu " + menu_name(*m) + ": cursor " + std::to_string(m->cursor) + " of " +
              std::to_string(m->min) + ".." + std::to_string(m->max) + "  (press 0-9)";
        if (!m->items.empty()) {
            std::string items;
            for (size_t i = 0; i < m->items.size(); i++) items += (i ? " | " : "") + m->items[i];
            sb += "  " + escape(items);
        }
        sb += "[/color]\n";
    }
    if (const auto& b = s.battle) {
        std::snprintf(buf, sizeof buf, "0x%x", b->type_flags);
        sb += "[color=#ffa0dc]battle flags " + std::string(buf) + " action cursor " + std::to_string(b->action_cursor) +
              "[/color]\n";
    }
    int events = 0;
    for (const auto& e : session->recent_events())
        if (events++ < 8) sb += "[color=#96b4c8]" + escape(e) + "[/color]\n";
    if (show_keys)
        sb +=
            "[color=#777777]arrows: move  X: run/B  Z: A  Enter: Start  right-click: talk to adjacent\n"
            "space: text  0-9: menu  Tab: 4x  F3: 2d/3d  F5/F9: save/load state  F1: debug panel[/color]";
    set_text(String::utf8(sb.c_str()));
}

}  // namespace gba3d
