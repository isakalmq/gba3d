#include "debug_panel.hpp"

#include <algorithm>
#include <cstdio>

#include <godot_cpp/classes/config_file.hpp>
#include <godot_cpp/classes/engine.hpp>
#include <godot_cpp/classes/h_box_container.hpp>
#include <godot_cpp/classes/rendering_server.hpp>
#include <godot_cpp/classes/style_box_flat.hpp>
#include <godot_cpp/classes/v_box_container.hpp>
#include <godot_cpp/core/class_db.hpp>

#include "game_session.hpp"

using namespace godot;

namespace gba3d {

namespace {

const char* OptionsFile = "user://debug.cfg";
/// Tall enough for a finger on a phone.
constexpr float RowHeight = 40;
constexpr int FontSize = 16;

Ref<StyleBoxFlat> dark_box(float alpha, float margin) {
    Ref<StyleBoxFlat> box;
    box.instantiate();
    box->set_bg_color(Color(0.06f, 0.06f, 0.08f, alpha));
    box->set_corner_radius_all(6);
    box->set_content_margin_all(margin);
    return box;
}

}  // namespace

void DebugPanel::_bind_methods() {
    ClassDB::bind_method(D_METHOD("_toggled", "on"), &DebugPanel::toggled);
    ClassDB::bind_method(D_METHOD("_close"), &DebugPanel::close);
    ClassDB::bind_method(D_METHOD("_save_state"), &DebugPanel::save_state);
    ClassDB::bind_method(D_METHOD("_load_state"), &DebugPanel::load_state);
}

void DebugPanel::load_options(GameSession& session) {
    Ref<ConfigFile> cfg;
    cfg.instantiate();
    if (cfg->load(OptionsFile) != OK) return;
    session.debug.stats = cfg->get_value("debug", "stats", false);
    session.debug.status = cfg->get_value("debug", "status", false);
    session.debug.npc_ids = cfg->get_value("debug", "npc_ids", false);
}

void DebugPanel::save_options() const {
    Ref<ConfigFile> cfg;
    cfg.instantiate();
    cfg->set_value("debug", "stats", session->debug.stats);
    cfg->set_value("debug", "status", session->debug.status);
    cfg->set_value("debug", "npc_ids", session->debug.npc_ids);
    cfg->save(OptionsFile);   // through Godot's FileAccess, so a browser keeps it too
}

CheckButton* DebugPanel::add_check(Node* parent, const char* text) {
    auto* box = memnew(CheckButton);
    box->set_text(text);
    box->set_custom_minimum_size(Vector2(0, RowHeight));
    box->add_theme_font_size_override("font_size", FontSize);
    box->set_focus_mode(FOCUS_NONE);   // arrows and Enter stay the game's
    box->connect("toggled", Callable(this, "_toggled"));
    parent->add_child(box);
    return box;
}

Button* DebugPanel::add_button(Node* parent, const char* text, const char* method) {
    auto* b = memnew(Button);
    b->set_text(text);
    b->set_custom_minimum_size(Vector2(0, RowHeight));
    b->set_h_size_flags(SIZE_EXPAND_FILL);
    b->add_theme_font_size_override("font_size", FontSize);
    b->set_focus_mode(FOCUS_NONE);
    b->connect("pressed", Callable(this, method));
    parent->add_child(b);
    return b;
}

void DebugPanel::_ready() {
    set_visible(false);
    add_theme_stylebox_override("panel", dark_box(0.96f, 10));
    auto* rows = memnew(VBoxContainer);
    add_child(rows);

    auto* title_row = memnew(HBoxContainer);
    rows->add_child(title_row);
    auto* title = memnew(Label);
    title->set_text("Debug");
    title->add_theme_font_size_override("font_size", FontSize + 2);
    title->set_h_size_flags(SIZE_EXPAND_FILL);
    title_row->add_child(title);
    auto* close_button = add_button(title_row, "Close", "_close");
    close_button->set_h_size_flags(SIZE_FILL);

    stats_ = add_check(rows, "Frame rate and draw calls");
    status_ = add_check(rows, "Status panel");
    ids_ = add_check(rows, "Person ids");
    fast_ = add_check(rows, "Fast forward (4x)");

    auto* state_row = memnew(HBoxContainer);
    rows->add_child(state_row);
    add_button(state_row, "Save state", "_save_state");
    load_ = add_button(state_row, "Load state", "_load_state");

    message_ = memnew(Label);
    message_->add_theme_font_size_override("font_size", FontSize - 2);
    message_->add_theme_color_override("font_color", Color(0.6f, 0.72f, 0.8f));
    rows->add_child(message_);
}

void DebugPanel::open(bool open) {
    if (open) {
        message_->set_text("");
        sync();
    }
    set_visible(open);
}

void DebugPanel::sync() {
    // the keyboard can change some of these too (Tab, F5)
    stats_->set_pressed_no_signal(session->debug.stats);
    status_->set_pressed_no_signal(session->debug.status);
    ids_->set_pressed_no_signal(session->debug.npc_ids);
    fast_->set_pressed_no_signal(session->speed > 1);
    load_->set_disabled(!session->has_quick_state());
}

void DebugPanel::_process(double) {
    if (is_visible()) sync();
}

void DebugPanel::toggled(bool) {
    session->debug.stats = stats_->is_pressed();
    session->debug.status = status_->is_pressed();
    session->debug.npc_ids = ids_->is_pressed();
    session->speed = fast_->is_pressed() ? 4 : 1;
    save_options();
    if (on_changed) on_changed();
}

void DebugPanel::save_state() { message_->set_text(String::utf8(session->save_quick_state().c_str())); }

void DebugPanel::load_state() { message_->set_text(String::utf8(session->load_quick_state().c_str())); }

void DebugStats::_ready() {
    set_mouse_filter(MOUSE_FILTER_IGNORE);
    add_theme_font_size_override("font_size", 13);
    add_theme_stylebox_override("normal", dark_box(0.65f, 4));
    set_visible(false);
}

void DebugStats::_process(double delta) {
    bool on = session && session->debug.stats;
    set_visible(on);
    if (!on) {
        elapsed_ = worst_ = 0;
        frames_ = 0;
        return;
    }
    if (elapsed_ == 0 && frames_ == 0) steps_ = session->steps();
    elapsed_ += delta;
    worst_ = std::max(worst_, delta);
    frames_++;
    if (elapsed_ < 0.5) return;
    auto* rs = RenderingServer::get_singleton();
    double draws =
        static_cast<double>(rs->get_rendering_info(RenderingServer::RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME));
    double tris =
        static_cast<double>(rs->get_rendering_info(RenderingServer::RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME));
    char buf[160];
    std::snprintf(buf, sizeof buf, "%.0f fps  slowest %.0f ms  game %.1f/s\n%.0f draw calls  %.2fM triangles",
                  frames_ / elapsed_, worst_ * 1000, static_cast<double>(session->steps() - steps_) / elapsed_, draws,
                  tris / 1e6);
    set_text(buf);
    elapsed_ = worst_ = 0;
    frames_ = 0;
    steps_ = session->steps();
}

}  // namespace gba3d
