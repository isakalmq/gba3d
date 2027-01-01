#include "debug_panel.hpp"

#include <algorithm>
#include <cmath>
#include <map>
#include <cstdio>

#include <godot_cpp/classes/config_file.hpp>
#include <godot_cpp/classes/display_server.hpp>
#include <godot_cpp/classes/engine.hpp>
#include <godot_cpp/classes/h_box_container.hpp>
#include <godot_cpp/classes/rendering_server.hpp>
#include <godot_cpp/classes/style_box_flat.hpp>
#include <godot_cpp/classes/v_box_container.hpp>
#include <godot_cpp/core/class_db.hpp>

#include "game.hpp"
#include "game_session.hpp"
#include "tile_info.hpp"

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
    ClassDB::bind_method(D_METHOD("_reset_camera"), &DebugPanel::reset_camera);
    ClassDB::bind_method(D_METHOD("_open_states"), &DebugPanel::open_states);
    ClassDB::bind_method(D_METHOD("_next_layer"), &DebugPanel::next_layer);
    ClassDB::bind_method(D_METHOD("_next_weather"), &DebugPanel::next_weather);
}

void DebugPanel::load_options(GameSession& session) {
    Ref<ConfigFile> cfg;
    cfg.instantiate();
    if (cfg->load(OptionsFile) != OK) return;
    session.debug.scenery = cfg->get_value("video", "scenery", true);
    session.debug.stats = cfg->get_value("debug", "stats", false);
    session.debug.status = cfg->get_value("debug", "status", false);
    session.debug.npc_ids = cfg->get_value("debug", "npc_ids", false);
    session.debug.grid = cfg->get_value("debug", "grid", false);
    session.debug.inspector = cfg->get_value("debug", "inspector", false);
    session.debug.orbit = cfg->get_value("debug", "orbit", false);
    int layer = cfg->get_value("debug", "layer", 0);
    if (layer >= 0 && layer < TileLayerCount) session.debug.layer = static_cast<TileLayer>(layer);
}

void DebugPanel::save_options() const {
    Ref<ConfigFile> cfg;
    cfg.instantiate();
    cfg->set_value("video", "scenery", session->debug.scenery);
    cfg->set_value("debug", "stats", session->debug.stats);
    cfg->set_value("debug", "status", session->debug.status);
    cfg->set_value("debug", "npc_ids", session->debug.npc_ids);
    cfg->set_value("debug", "grid", session->debug.grid);
    cfg->set_value("debug", "inspector", session->debug.inspector);
    cfg->set_value("debug", "orbit", session->debug.orbit);
    cfg->set_value("debug", "layer", static_cast<int>(session->debug.layer));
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
    auto* pages = memnew(VBoxContainer);
    add_child(pages);
    auto* rows = options_ = memnew(VBoxContainer);
    pages->add_child(rows);
    states = memnew(StateList);
    states->session = session;
    states->on_back = [this] { show_states(false); };
    states->set_visible(false);
    pages->add_child(states);

    auto* title_row = memnew(HBoxContainer);
    rows->add_child(title_row);
    auto* title = memnew(Label);
    title->set_text("Debug");
    title->add_theme_font_size_override("font_size", FontSize + 2);
    title->set_h_size_flags(SIZE_EXPAND_FILL);
    title_row->add_child(title);
    scenery_ = add_check(title_row, "Enhanced scenery");
    auto* close_button = add_button(title_row, "Close", "_close");
    close_button->set_h_size_flags(SIZE_FILL);

    stats_ = add_check(rows, "Frame rate and draw calls");
    status_ = add_check(rows, "Status panel");
    ids_ = add_check(rows, "Person ids");
    grid_ = add_check(rows, "Tile grid on the GBA screen");
    inspector_ = add_check(rows, "Tap a tile to inspect it");
    layer_ = add_button(rows, "", "_next_layer");
    weather_ = add_button(rows, "", "_next_weather");
    orbit_ = add_check(rows, "Drag to turn the 3D camera");
    fast_ = add_check(rows, "Fast forward (4x)");

    reset_camera_ = add_button(rows, "Camera back to the game's view", "_reset_camera");

    auto* state_row = memnew(HBoxContainer);
    rows->add_child(state_row);
    add_button(state_row, "Save state", "_save_state");
    load_ = add_button(state_row, "Load state", "_load_state");
    add_button(state_row, "All states", "_open_states");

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
    show_states(false);
    set_visible(open);
}

void DebugPanel::show_states(bool show) {
    if (show) states->refresh();
    options_->set_visible(!show);
    states->set_visible(show);
    reset_size();   // main lays the panel out by its minimum size
    if (on_changed) on_changed();
}

void DebugPanel::sync() {
    // the keyboard can change some of these too (Tab, F5)
    scenery_->set_pressed_no_signal(session->debug.scenery);
    stats_->set_pressed_no_signal(session->debug.stats);
    status_->set_pressed_no_signal(session->debug.status);
    ids_->set_pressed_no_signal(session->debug.npc_ids);
    grid_->set_pressed_no_signal(session->debug.grid);
    inspector_->set_pressed_no_signal(session->debug.inspector);
    orbit_->set_pressed_no_signal(session->debug.orbit);
    layer_->set_text(String("Tile colours: ") + layer_name(session->debug.layer));
    const auto& weather = session->debug.weather;
    weather_->set_text(String("Weather in 3D: ") + (weather ? emerald::weather_kind_name(*weather) : "the game's"));
    reset_camera_->set_disabled(session->debug.camera_turn == 0 && session->debug.camera_tilt == 0);
    fast_->set_pressed_no_signal(session->speed > 1);
    load_->set_disabled(!session->has_quick_state());
}

void DebugPanel::_process(double) {
    if (is_visible()) sync();
}

void DebugPanel::toggled(bool) {
    session->debug.scenery = scenery_->is_pressed();
    session->debug.stats = stats_->is_pressed();
    session->debug.status = status_->is_pressed();
    session->debug.npc_ids = ids_->is_pressed();
    session->debug.grid = grid_->is_pressed();
    session->debug.inspector = inspector_->is_pressed();
    session->debug.orbit = orbit_->is_pressed();
    if (!session->debug.inspector) session->debug.picked.reset();
    session->speed = fast_->is_pressed() ? 4 : 1;
    save_options();
    if (on_changed) on_changed();
}

void DebugPanel::next_layer() {
    auto& layer = session->debug.layer;
    layer = static_cast<TileLayer>((static_cast<int>(layer) + 1) % TileLayerCount);
    save_options();
}

void DebugPanel::next_weather() {
    // not kept for the next start: it would pass for the game's
    auto& weather = session->debug.weather;
    const auto* at = weather ? std::find(std::begin(DebugWeathers), std::end(DebugWeathers), *weather) + 1
                             : std::begin(DebugWeathers);
    weather = at < std::end(DebugWeathers) ? std::optional(*at) : std::nullopt;
}

void DebugPanel::reset_camera() { session->debug.camera_turn = session->debug.camera_tilt = 0; }

void DebugPanel::save_state() { message_->set_text(String::utf8(session->save_quick_state().c_str())); }

void DebugPanel::load_state() { message_->set_text(String::utf8(session->load_quick_state().c_str())); }

void TileInspector::_bind_methods() {
    ClassDB::bind_method(D_METHOD("_copy"), &TileInspector::copy);
    ClassDB::bind_method(D_METHOD("_close"), &TileInspector::close);
}

void TileInspector::_ready() {
    set_visible(false);
    add_theme_stylebox_override("panel", dark_box(0.85f, 8));
    auto* rows = memnew(VBoxContainer);
    add_child(rows);
    text_ = memnew(Label);
    text_->add_theme_font_size_override("font_size", 13);
    rows->add_child(text_);
    auto* buttons = memnew(HBoxContainer);
    rows->add_child(buttons);
    for (auto [label, method] : {std::pair{"Copy", "_copy"}, std::pair{"Close", "_close"}}) {
        auto* b = memnew(Button);
        b->set_text(label);
        b->set_custom_minimum_size(Vector2(72, RowHeight));
        b->add_theme_font_size_override("font_size", FontSize - 2);
        b->set_focus_mode(FOCUS_NONE);
        b->connect("pressed", Callable(this, method));
        buttons->add_child(b);
    }
    note_ = memnew(Label);
    note_->add_theme_font_size_override("font_size", 13);
    note_->add_theme_color_override("font_color", Color(0.6f, 0.72f, 0.8f));
    buttons->add_child(note_);
}

void TileInspector::_process(double delta) {
    const auto& debug = session->debug;
    bool on = debug.inspector && debug.picked && session->grid() && session->stepped();
    set_visible(on);
    if (!on) {
        shown_.reset();
        return;
    }
    // again when another tile is picked, else a few times a second (people walk on and off it)
    since_ += delta;
    if (shown_ == debug.picked && since_ < 0.25) return;
    if (shown_ != debug.picked) note_->set_text("");
    since_ = 0;
    shown_ = debug.picked;
    describe();
}

void TileInspector::describe() {
    const auto& s = session->snapshot();
    auto [x, y] = *shown_;
    const emerald::TileInfo* tile = session->tile(x, y);
    if (!tile) return;
    const emerald::TileInfo& info = *tile;
    std::string text = s.map_name;
    for (const auto& [label, value] : info.lines()) text += "\n" + label + ": " + value;
    // the people on it, by the tile they stand on or are stepping onto
    std::string people;
    for (const auto& [_, t] : session->presentation().tracks())
        if (t.visible && static_cast<int>(std::floor(t.to.x)) == x && static_cast<int>(std::floor(t.to.y)) == y)
            people +=
                (people.empty() ? "" : ", ") + (t.is_player ? std::string("player") : "#" + std::to_string(t.local_id));
    if (!people.empty()) text += "\npeople: " + people;
    line_ = info.one_line(s.map_name) + (people.empty() ? "" : "  people: " + people);
    text_->set_text(String::utf8(text.c_str()));
}

void TileInspector::copy() {
    DisplayServer::get_singleton()->clipboard_set(String::utf8(line_.c_str()));
    note_->set_text("copied");
}

void TileInspector::close() { session->debug.picked.reset(); }

void LayerLegend::_ready() {
    set_use_bbcode(true);
    set_fit_content(true);
    set_scroll_active(false);
    set_mouse_filter(MOUSE_FILTER_IGNORE);
    add_theme_font_size_override("normal_font_size", 13);
    add_theme_stylebox_override("normal", dark_box(0.65f, 4));
    set_visible(false);
}

void LayerLegend::_process(double delta) {
    TileLayer layer = session->debug.layer;
    const auto* player = session->stepped() ? session->presentation().player() : nullptr;
    bool on = layer != TileLayer::None && player && session->grid();
    set_visible(on);
    since_ += delta;
    if (!on || since_ < 0.25) return;
    since_ = 0;
    // the values on the tiles round the player (about the GBA's screen), each with its colour
    std::map<std::string, Color> seen;
    int px = static_cast<int>(std::floor(player->to.x)), py = static_cast<int>(std::floor(player->to.y));
    for (int y = py - 6; y <= py + 6; y++)
        for (int x = px - 8; x <= px + 8; x++)
            if (const emerald::TileInfo* t = session->tile(x, y))
                for (int q = 0; q < (layer_by_quarter(layer) ? 4 : 1); q++)
                    if (auto v = layer_value(layer, *t, q); !v.empty())
                        seen.try_emplace(v, layer_colour(layer, v, *t, session->game(), q));
    std::string text = std::string(layer_name(layer)) + ":";
    for (const auto& [value, colour] : seen)
        text += "  [color=#" + std::string(colour.to_html(false).utf8().get_data()) + "]■[/color] " + value;
    set_text(String::utf8(text.c_str()));
}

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
