#include "main.hpp"
#include <cmath>
#include <cstdio>
#include <cstdlib>
static float z0_ = 1, z1_ = 1;
static int zn_ = 0, zi_ = 0;
static float c0_[3] = {0, 0, 1}, c1_[3] = {0, 0, 1};
static int cn_ = 0, ci_ = 0, clin_ = 0;

#include <algorithm>
#include <cmath>
#include <charconv>
#include <optional>

#include <godot_cpp/classes/display_server.hpp>
#include <godot_cpp/classes/file_access.hpp>
#include <godot_cpp/classes/image.hpp>
#include <godot_cpp/classes/input_event_key.hpp>
#include <godot_cpp/classes/label.hpp>
#include <godot_cpp/classes/os.hpp>
#include <godot_cpp/classes/panel_container.hpp>
#include <godot_cpp/classes/style_box_flat.hpp>
#include <godot_cpp/classes/rendering_server.hpp>
#include <godot_cpp/classes/scene_tree.hpp>
#include <godot_cpp/classes/sub_viewport.hpp>
#include <godot_cpp/classes/sub_viewport_container.hpp>
#include <godot_cpp/classes/viewport.hpp>
#include <godot_cpp/classes/viewport_texture.hpp>
#include <godot_cpp/classes/window.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

#include "battle_transition_overlay.hpp"
#include "debug_panel.hpp"
#include "dialogue_box.hpp"
#include "game_session.hpp"
#include "gba_screen.hpp"
#include "hud.hpp"
#include "intents.hpp"
#include "list_menu.hpp"
#include "field_move_banner.hpp"
#include "map_name_popup.hpp"
#include "map_renderer.hpp"
#include "map_view_2d.hpp"
#include "save_info_window.hpp"
#include "start_menu.hpp"
#include "rom_launcher.hpp"
#include "touch_controls.hpp"
#include "view_sharpness.hpp"
#include "world_view_3d.hpp"

using namespace godot;

namespace gba3d {

namespace {

std::string str(const String& s) { return s.utf8().get_data(); }

std::map<std::string, std::string> parse_args(const PackedStringArray& argv) {
    std::map<std::string, std::string> d;
    for (int64_t i = 0; i < argv.size(); i++) {
        std::string a = str(argv[i]);
        if (!a.starts_with("--")) continue;
        std::string key = a.substr(2);
        if (auto eq = key.find('='); eq != std::string::npos) d[key.substr(0, eq)] = key.substr(eq + 1);
        else if (i + 1 < argv.size() && !str(argv[i + 1]).starts_with("--")) d[key] = str(argv[++i]);
        else d[key] = "";
    }
    return d;
}

std::vector<std::string> split(const std::string& s, char sep) {
    std::vector<std::string> out;
    size_t start = 0;
    for (size_t i; (i = s.find(sep, start)) != std::string::npos; start = i + 1)
        out.push_back(s.substr(start, i - start));
    out.push_back(s.substr(start));
    return out;
}

std::string trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t"), b = s.find_last_not_of(" \t");
    return a == std::string::npos ? "" : s.substr(a, b - a + 1);
}

/// A whole number or nothing (std::from_chars: no exceptions, which the web build can't catch).
std::optional<long long> parse_int(const std::string& s) {
    std::string t = trim(s);
    long long v = 0;
    auto [end, ec] = std::from_chars(t.data(), t.data() + t.size(), v);
    if (ec != std::errc() || end != t.data() + t.size() || t.empty()) return std::nullopt;
    return v;
}

std::optional<float> parse_float(const std::string& s) {
    std::string t = trim(s);
    float v = 0;
    auto [end, ec] = std::from_chars(t.data(), t.data() + t.size(), v);
    if (ec != std::errc() || end != t.data() + t.size() || t.empty()) return std::nullopt;
    return v;
}

/// The options the client reads (docs/godot-client.md lists them); the map renderer's with
/// --render-maps. Anything else is a typo or an option that has gone (--3d, --portrait).
constexpr const char* Options[] = {
    "rom",   "save",  "state",     "intents",      "frames",       "screenshot",           "seed",
    "debug", "2d",    "landscape", "minimap",      "gameplay",     "fullscreen-gameplay",  "touch",
    "mute",  "zoom",  "camera",    "window-frame", "player-model", "generated-characters", "render-maps",
    "maps",  "views", "scale"};

/// The 3D view's sharpness the player chose, as a number. A phone's and a desktop's differ, but
/// each keeps its own user://.
const char* SharpnessFile = "user://view_sharpness";

/// Says which options it doesn't know, so a mistyped or retired one isn't silently ignored.
void warn_unknown(const std::map<std::string, std::string>& args) {
    for (const auto& [key, value] : args) {
        if (std::find_if(std::begin(Options), std::end(Options), [&](const char* o) { return key == o; }) !=
            std::end(Options))
            continue;
        UtilityFunctions::push_warning(String::utf8(("unknown option --" + key + ", ignored").c_str()));
    }
}

std::string arg(const std::map<std::string, std::string>& args, const std::string& key) {
    auto it = args.find(key);
    return it == args.end() ? "" : it->second;
}

}  // namespace

void Gba3dMain::_bind_methods() {
    ClassDB::bind_method(D_METHOD("_finish"), &Gba3dMain::finish);
    ClassDB::bind_method(D_METHOD("_save_screenshot"), &Gba3dMain::save_screenshot);
}

void Gba3dMain::_ready() {
    auto args = parse_args(OS::get_singleton()->get_cmdline_user_args());
    warn_unknown(args);
    if (OS::get_singleton()->has_feature("web")) {
        // The canvas is in device pixels: on a phone (devicePixelRatio 2-3) the launcher's text
        // and every fixed size would be tiny. Lay the UI out in CSS pixels instead.
        float scale = DisplayServer::get_singleton()->screen_get_scale();
        if (scale > 1.f) get_window()->set_content_scale_factor(scale);
    }
    if (args.contains("render-maps")) {
        // no game: render maps for the map viewer and quit (map_renderer.hpp)
        set_process(false);
        set_physics_process(false);
        set_process_unhandled_input(false);
        auto* renderer = memnew(MapRenderer);
        renderer->set_name("MapRenderer");
        if (!renderer->configure(args)) {
            memdelete(renderer);
            get_tree()->call_deferred("quit", 1);
            return;
        }
        add_child(renderer);
        return;
    }
    if (!args.contains("rom") &&
        (OS::get_singleton()->has_feature("web") || OS::get_singleton()->has_feature("template"))) {
        // In a browser or an exported desktop build the player picks the ROM first (docs/web.md).
        auto* launcher = memnew(RomLauncher);
        launcher->set_name("RomLauncher");
        launcher->on_ready = [this, args]() mutable {
            args["rom"] = RomLauncher::rom_path();
            args["save"] = RomLauncher::save_path();
            start(args);
        };
        add_child(launcher);
        set_process(false);
        set_physics_process(false);
        set_process_unhandled_input(false);
        return;
    }
    start(args);
}

void Gba3dMain::start(std::map<std::string, std::string> args) {
    set_process(true);
    set_physics_process(true);
    set_process_unhandled_input(true);
    session_ = memnew(GameSession);
    session_->set_name("Session");
    add_child(session_);
    std::string error = args.contains("rom") ? session_->open(arg(args, "rom"), arg(args, "save"), arg(args, "state"))
                                             : "no ROM given (--rom PATH)";
    if (!error.empty()) {
        UtilityFunctions::printerr(String::utf8(error.c_str()));
        auto* label = memnew(Label);
        label->set_text(String::utf8(("Could not start:\n" + error).c_str()));
        label->set_autowrap_mode(TextServer::AUTOWRAP_WORD_SMART);
        label->set_anchors_preset(Control::PRESET_FULL_RECT);
        add_child(label);
        set_process(false);
        set_physics_process(false);
        session_->set_physics_process(false);
        if (args.contains("frames")) get_tree()->call_deferred("quit", 1);
        return;
    }
    {
        bool bad = false;
        auto int_arg = [&](const char* key) {
            auto v = parse_int(arg(args, key));
            bad |= !v;
            return v.value_or(0);
        };
        if (args.contains("window-frame"))
            session_->window_frame_override = static_cast<int>(int_arg("window-frame")) - 1;
        if (args.contains("intents"))
            for (auto& s : split(arg(args, "intents"), ';'))
                if (!trim(s).empty()) script_.push_back(trim(s));
        if (args.contains("frames")) frames_left_ = static_cast<int>(int_arg("frames"));
        if (args.contains("zoom")) {
            auto z = parse_float(arg(args, "zoom"));
            bad |= !z;
            if (z) zoom_ = *z;
        }
        if (args.contains("camera")) {
            // --camera TURN,TILT  the debug mode's camera turn and tilt, in degrees
            auto tt = split(arg(args, "camera"), ',');
            auto turn = tt.size() == 2 ? parse_float(tt[0]) : std::nullopt;
            auto tilt = tt.size() == 2 ? parse_float(tt[1]) : std::nullopt;
            bad |= !turn || !tilt;
            if (turn && tilt) session_->debug.camera_turn = *turn, session_->debug.camera_tilt = *tilt;
        }
        if (args.contains("seed")) UtilityFunctions::seed(int_arg("seed"));
        if (bad) {
            UtilityFunctions::printerr("bad command line value");
            get_tree()->call_deferred("quit", 1);
            return;
        }
    }
    screenshot_ = arg(args, "screenshot");
    player_model_ = arg(args, "player-model");
    generated_characters_ = args.contains("generated-characters");

    // behind the UI: the bars beside the portrait column in a wide window
    auto* bars = memnew(ColorRect);
    bars->set_name("Bars");
    bars->set_color(Color(0.05f, 0.05f, 0.07f));
    bars->set_mouse_filter(Control::MOUSE_FILTER_IGNORE);
    bars->set_anchors_preset(Control::PRESET_FULL_RECT);
    add_child(bars);

    root_ = memnew(BoxContainer);
    root_->set_name("UI");
    root_->set_anchors_preset(Control::PRESET_FULL_RECT);
    add_child(root_);

    stage_ = memnew(Control);
    stage_->set_name("Stage");
    stage_->set_h_size_flags(Control::SIZE_EXPAND_FILL);
    stage_->set_clip_contents(true);
    root_->add_child(stage_);
    map_ = memnew(MapView2D);
    map_->set_name("Map2D");
    map_->session = session_;
    stage_->add_child(map_);
    // a field move's banner, in the GBA's own pixels, over the views
    auto* banner = memnew(FieldMoveBanner);
    banner->set_name("FieldMoveBanner");
    banner->session = session_;
    stage_->add_child(banner);
    // the game's dialogue, in the client's own message box
    auto* dialogue = memnew(DialogueBox);
    dialogue->set_name("Dialogue");
    dialogue->session = session_;
    stage_->add_child(dialogue);
    auto* start_menu = memnew(StartMenu);
    start_menu->set_name("StartMenu");
    start_menu->session = session_;
    stage_->add_child(start_menu);
    auto* list_menu = memnew(ListMenu);
    list_menu->set_name("ListMenu");
    list_menu->session = session_;
    stage_->add_child(list_menu);
    auto* save_info = memnew(SaveInfoWindow);
    save_info->set_name("SaveInfo");
    save_info->session = session_;
    stage_->add_child(save_info);
    auto* map_popup = memnew(MapNamePopup);
    map_popup->set_name("MapNamePopup");
    map_popup->session = session_;
    stage_->add_child(map_popup);
    // a battle transition's main effect, reworking all of the above as the game's screen does
    auto* transition = memnew(BattleTransitionOverlay);
    transition->set_name("BattleTransition");
    transition->session = session_;
    stage_->add_child(transition);
    // the game's screen fades (warps, scripts), over the 2D and 3D views and the minimap
    fade_ = memnew(ColorRect);
    fade_->set_name("Fade");
    fade_->set_visible(false);
    fade_->set_mouse_filter(Control::MOUSE_FILTER_IGNORE);
    fade_->set_anchors_preset(Control::PRESET_FULL_RECT);
    stage_->add_child(fade_);
    backdrop_ = memnew(ColorRect);
    backdrop_->set_name("Backdrop");
    backdrop_->set_color(Color(0.05f, 0.05f, 0.07f));
    backdrop_->set_visible(false);
    backdrop_->set_mouse_filter(Control::MOUSE_FILTER_IGNORE);
    backdrop_->set_anchors_preset(Control::PRESET_FULL_RECT);
    stage_->add_child(backdrop_);
    big_screen_ = memnew(TextureRect);
    big_screen_->set_name("BigScreen");
    big_screen_->set_texture_filter(CanvasItem::TEXTURE_FILTER_NEAREST);
    big_screen_->set_expand_mode(TextureRect::EXPAND_IGNORE_SIZE);
    big_screen_->set_stretch_mode(TextureRect::STRETCH_KEEP_ASPECT_CENTERED);
    big_screen_->set_visible(false);
    big_screen_->set_mouse_filter(Control::MOUSE_FILTER_IGNORE);
    big_screen_->set_anchors_preset(Control::PRESET_FULL_RECT);
    stage_->add_child(big_screen_);

    side_ = memnew(VBoxContainer);
    side_->set_name("Side");
    root_->add_child(side_);
    gba_ = memnew(GbaScreen);
    gba_->set_name("GbaScreen");
    gba_->session = session_;
    gba_->set_custom_minimum_size(Vector2(480, 320));
    side_->add_child(gba_);
    hud_ = memnew(Hud);
    hud_->set_name("Hud");
    hud_->session = session_;
    hud_->view_name = [this] { return view_name(); };
    hud_->player_animation = [this] { return player_animation(); };
    hud_->set_v_size_flags(Control::SIZE_EXPAND_FILL);
    side_->add_child(hud_);

    // over the view's top left corner, down over the GBA screen in portrait: the frame rate,
    // the tile inspector, and the status panel when there is no room for it beside the GBA
    // screen (portrait, a phone turned sideways)
    debug_overlay_ = memnew(VBoxContainer);
    debug_overlay_->set_name("DebugOverlay");
    debug_overlay_->set_mouse_filter(Control::MOUSE_FILTER_IGNORE);
    add_child(debug_overlay_);
    stats_ = memnew(DebugStats);
    stats_->set_name("DebugStats");
    stats_->session = session_;
    stats_->set_h_size_flags(Control::SIZE_SHRINK_BEGIN);
    debug_overlay_->add_child(stats_);
    auto* legend = memnew(LayerLegend);
    legend->set_name("LayerLegend");
    legend->session = session_;
    debug_overlay_->add_child(legend);
    inspector_ = memnew(TileInspector);
    inspector_->set_name("TileInspector");
    inspector_->session = session_;
    inspector_->set_h_size_flags(Control::SIZE_SHRINK_BEGIN);
    debug_overlay_->add_child(inspector_);

    // the on-screen buttons, over everything: on from the start on a touch screen (or with
    // --touch), otherwise from the first touch
    touch_ = memnew(TouchControls);
    touch_->set_name("TouchControls");
    touch_->session = session_;
    touch_->on_toggle_view = [this] { set_view(!use3d_); };
    touch_->toggle_label = [this] { return use3d_ ? "2D" : "3D"; };
    touch_->on_cycle_sharpness = [this] { cycle_sharpness(); };
    // only where there is something to choose: the 3D view on a dense screen
    touch_->sharpness_label = [this] {
        return use3d_ && sharpness::next(1.f, full_sharpness()) > 1.f ? sharpness::label(sharpness_) : std::string();
    };
    touch_->on_toggle_debug = [this] { debug_panel_->open(!debug_panel_->is_open()); };
    add_child(touch_);
    touch_->set_active(args.contains("touch") || DisplayServer::get_singleton()->is_touchscreen_available());

    float full = full_sharpness();
    sharpness_ = sharpness::initial(full);
    if (FileAccess::file_exists(SharpnessFile))
        if (auto kept = parse_float(FileAccess::get_file_as_string(SharpnessFile).utf8().get_data()))
            sharpness_ = sharpness::fit(*kept, full);

    // 3D, portrait and no minimap unless asked otherwise
    hide_minimap_ = !args.contains("minimap");
    // the debug panel, over everything (F1, or the DBG button)
    debug_panel_ = memnew(DebugPanel);
    debug_panel_->set_name("DebugPanel");
    debug_panel_->session = session_;
    add_child(debug_panel_);
    // --debug shows every overlay; a scripted run (tests, screenshots) shows none unless asked;
    // otherwise what the panel was left at last time
    if (args.contains("debug")) {
        auto& d = session_->debug;
        d.stats = d.status = d.npc_ids = d.grid = true;
    } else if (!args.contains("frames") && !args.contains("intents")) DebugPanel::load_options(*session_);
    session_->audio.muted = args.contains("mute");
    portrait_ = !args.contains("landscape");
    if (args.contains("fullscreen-gameplay")) toggle_fullscreen_gameplay();
    else {
        windowed_gameplay_ = args.contains("gameplay");
        set_portrait(portrait_);
    }
    set_view(!args.contains("2d"));
}

static bool desktop_window() {
    return DisplayServer::get_singleton()->get_name() != "headless" && !OS::get_singleton()->has_feature("web");
}

void Gba3dMain::toggle_fullscreen_gameplay() {
    fullscreen_gameplay_ = !fullscreen_gameplay_;
    if (desktop_window()) {
        Window* window = get_window();
        if (fullscreen_gameplay_) previous_mode_ = window->get_mode();
        window->set_mode(fullscreen_gameplay_ ? Window::MODE_FULLSCREEN : previous_mode_);
    }
    set_portrait(portrait_);
}

void Gba3dMain::set_portrait(bool requested) {
    portrait_ = requested;
    const bool portrait = requested && !gameplay();
    side_->set_visible(!gameplay() && (!touch_->active() || portrait));
    root_->set_vertical(portrait);
    side_->set_h_size_flags(portrait ? Control::SIZE_EXPAND_FILL : Control::SIZE_FILL);
    stage_->set_h_size_flags(Control::SIZE_EXPAND_FILL);
    stage_->set_v_size_flags(portrait ? Control::SIZE_SHRINK_BEGIN : Control::SIZE_FILL);
    stage_->set_custom_minimum_size(Vector2());
    side_->set_custom_minimum_size(portrait ? Vector2() : Vector2(492, 0));
    gba_->set_custom_minimum_size(portrait ? Vector2() : Vector2(480, 320));
    gba_->set_h_size_flags(Control::SIZE_EXPAND_FILL);
    if (!portrait) {
        root_->set_offset(SIDE_LEFT, 0);
        root_->set_offset(SIDE_RIGHT, 0);
    }
    // a desktop window takes the layout's shape (a browser's canvas is the page's)
    if (!gameplay() && get_window()->get_mode() == Window::MODE_WINDOWED && desktop_window()) {
        Window* win = get_window();
        Vector2i size = win->get_size();
        if (portrait && size.x > size.y) win->set_size(Vector2i(540, 720));
        if (!portrait && size.y > size.x) win->set_size(Vector2i(1280, 720));
    }
}

std::string Gba3dMain::player_animation() const { return use3d_ && world_ ? world_->people().player_animation() : ""; }

void Gba3dMain::set_view(bool use3d) {
    use3d_ = use3d;
    if (use3d && !view3d_) {
        auto* container = memnew(SubViewportContainer);
        container->set_name("View3D");
        container->set_stretch(true);
        container->set_anchors_preset(Control::PRESET_FULL_RECT);
        auto* vp = memnew(SubViewport);
        vp->set_name("Viewport");
        vp->set_handle_input_locally(true);
        vp->set_msaa_3d(Viewport::MSAA_2X);
        world_ = memnew(WorldView3D);
        world_->set_name("World3D");
        world_->session = session_;
        world_->zoom = zoom_;
        world_->people().player_model_override = player_model_;
        world_->people().generated_characters = generated_characters_;
        vp->add_child(world_);
        container->add_child(vp);
        stage_->add_child(container);
        stage_->move_child(container, 0);   // behind the 2D minimap and the big GBA screen
        view3d_ = container;
        set_sharpness(sharpness_);
    }
    if (view3d_) view3d_->set_visible(use3d);
    if (use3d) {
        // 2D view becomes a minimap in the top-left corner
        map_->set_anchors_preset(Control::PRESET_TOP_LEFT);
        map_->set_position(Vector2(8, 8));
        map_->set_size(Vector2(220, 180));
        map_->tiles_across = 15;
    } else {
        map_->set_anchors_preset(Control::PRESET_FULL_RECT);
        map_->set_offset(SIDE_LEFT, 0);
        map_->set_offset(SIDE_TOP, 0);
        map_->set_offset(SIDE_RIGHT, 0);
        map_->set_offset(SIDE_BOTTOM, 0);
        map_->tiles_across = 25;
    }
}

float Gba3dMain::full_sharpness() const { return std::max(1.f, get_window()->get_content_scale_factor()); }

void Gba3dMain::set_sharpness(float sharpness) {
    sharpness_ = sharpness;
    if (!view3d_) return;
    // The container gives its viewport a pixel for each of its own units, so it is laid out
    // that many times the stage's size and scaled back down onto it.
    view3d_->set_anchor(SIDE_RIGHT, sharpness);
    view3d_->set_anchor(SIDE_BOTTOM, sharpness);
    for (Side side : {SIDE_LEFT, SIDE_TOP, SIDE_RIGHT, SIDE_BOTTOM}) view3d_->set_offset(side, 0);
    view3d_->set_scale(Vector2(1, 1) / sharpness);
    // at the screen's own resolution pixels map one to one; below it they are smoothed
    bool exact = Math::is_equal_approx(sharpness, full_sharpness());
    view3d_->set_texture_filter(exact ? CanvasItem::TEXTURE_FILTER_NEAREST : CanvasItem::TEXTURE_FILTER_LINEAR);
}

void Gba3dMain::cycle_sharpness() {
    float full = full_sharpness();
    if (sharpness::next(1.f, full) <= 1.f) return;   // a plain screen has only one
    set_sharpness(sharpness::next(sharpness_, full));
    // closing the file also stores it in the browser (docs/web.md)
    Ref<FileAccess> f = FileAccess::open(SharpnessFile, FileAccess::WRITE);
    if (f.is_null()) return;
    f->store_string(String::num(sharpness_));
    f->close();
}

void Gba3dMain::_unhandled_input(const Ref<InputEvent>& event) {
    Ref<InputEventKey> k = event;
    if (k.is_null() || !k->is_pressed() || k->is_echo()) return;
    switch (k->get_physical_keycode()) {
        case KEY_F3: set_view(!use3d_); break;
        case KEY_F2: hide_minimap_ = !hide_minimap_; break;
        case KEY_F7: cycle_sharpness(); break;
        case KEY_F11: toggle_fullscreen_gameplay(); break;
        case KEY_F4:
            if (!fullscreen_gameplay_) {
                windowed_gameplay_ = false;
                set_portrait(!portrait_);
            }
            break;
        case KEY_F1: debug_panel_->open(!debug_panel_->is_open()); break;
        default: return;
    }
    get_viewport()->set_input_as_handled();
}

void Gba3dMain::layout_touch() {
    bool touch = touch_->active();
    Vector2 win = get_viewport()->get_visible_rect().size;
    // a phone held upright gets the portrait layout, turned sideways the landscape one
    if (!gameplay() && touch && (win.y > win.x) != portrait_) set_portrait(win.y > win.x);
    // landscape: the stage alone, the buttons over it (the GBA screen still covers the stage
    // in battles and menus)
    side_->set_visible(!gameplay() && (!touch || portrait_));
    if (!gameplay() && touch && portrait_) {
        float used = stage_->get_custom_minimum_size().y + gba_->get_custom_minimum_size().y;
        root_->set_offset(SIDE_BOTTOM, used - win.y);
        touch_->set_area(Rect2(0, used, win.x, win.y - used), true);
    } else {
        root_->set_offset(SIDE_BOTTOM, 0);
        touch_->set_area(Rect2(Vector2(), win), false);
    }
}

void Gba3dMain::layout_debug(bool minimap) {
    // the status panel beside the GBA screen when the side column is shown in landscape,
    // otherwise over the view, under the frame rate, down to half its height
    bool beside = side_->is_visible() && !root_->is_vertical();
    Node* home = beside ? static_cast<Node*>(side_) : debug_overlay_;
    if (hud_->get_parent() != home) {
        hud_->get_parent()->remove_child(hud_);
        home->add_child(hud_);
        if (!beside) {
            auto* rest = memnew(Control);   // the other half: the view stays clear
            rest->set_name("Rest");
            rest->set_mouse_filter(Control::MOUSE_FILTER_IGNORE);
            rest->set_v_size_flags(Control::SIZE_EXPAND_FILL);
            debug_overlay_->add_child(rest);
        } else if (auto* rest = debug_overlay_->get_node_or_null("Rest")) {
            debug_overlay_->remove_child(rest);
            rest->queue_free();
        }
    }
    hud_->set_visible(session_->debug.status);
    hud_->show_keys = !touch_->active();
    // from the view's top left corner, clear of the minimap, down to the foot of the game (the
    // GBA screen's in portrait, above the touch controls' panel)
    Rect2 view = stage_->get_global_rect(), game = root_->get_global_rect();
    float top = view.position.y + 8 + (minimap ? map_->get_position().y + map_->get_size().y : 0);
    debug_overlay_->set_position(Vector2(view.position.x + 8, top));
    debug_overlay_->set_size(Vector2(view.size.x - 16, std::max(0.f, game.get_end().y - 8 - top)));
    // the panel in the top right corner, below the touch controls' DBG button over the game; the
    // touch controls leave the taps on it to the panel
    Vector2 win = get_viewport()->get_visible_rect().size;
    Vector2 size = debug_panel_->get_combined_minimum_size();
    debug_panel_->set_size(size);
    debug_panel_->set_position(
        Vector2(std::max(0.f, win.x - size.x - 8), touch_->active() && !root_->is_vertical() ? 56 : 8));
    std::vector<Rect2> blocked;
    if (debug_panel_->is_open()) blocked.push_back(debug_panel_->get_global_rect());
    if (inspector_->is_visible_in_tree()) blocked.push_back(inspector_->get_global_rect());
    touch_->set_blocked(std::move(blocked));
}

void Gba3dMain::show_error(const std::string& error) {
    // the game's screen as it was when it stopped, under a note saying why
    big_screen_->set_texture(session_->screen());
    auto* panel = memnew(PanelContainer);
    panel->set_name("Error");
    Ref<StyleBoxFlat> box;
    box.instantiate();
    box->set_bg_color(Color(0.45f, 0.08f, 0.08f, 0.92f));
    box->set_content_margin_all(12);
    panel->add_theme_stylebox_override("panel", box);
    panel->set_anchors_preset(Control::PRESET_TOP_WIDE);
    auto* label = memnew(Label);
    label->set_text(String::utf8(("The game stopped: " + error + "\nRestart to play on.").c_str()));
    label->set_autowrap_mode(TextServer::AUTOWRAP_WORD_SMART);
    panel->add_child(label);
    stage_->add_child(panel);
    error_ = panel;
    // a scripted run (--frames) ends here, as a failure
    if (frames_left_ > 0) {
        frames_left_ = -1;
        get_tree()->call_deferred("quit", 1);
    }
}

void Gba3dMain::_process(double) {
    if (!error_ && !session_->error().empty()) show_error(session_->error());
    layout_touch();
    // portrait: the view and the GBA screen are the same height (3:2, like the GBA screen), in
    // a 3:4 column that a wider window (a browser on a desktop) shows centred
    if (!gameplay() && portrait_) {
        Vector2 win = get_viewport()->get_visible_rect().size;
        float w = std::min(win.x, win.y * 0.75f), margin = std::floor((win.x - w) / 2);
        root_->set_offset(SIDE_LEFT, margin);
        root_->set_offset(SIDE_RIGHT, -margin);
        float h = w / 1.5f;
        // with touch controls, leave them at least a third of the screen underneath
        if (touch_->active()) h = std::min(h, win.y * 0.32f);
        gba_->set_custom_minimum_size(Vector2(0, h));
        stage_->set_custom_minimum_size(Vector2(0, h));
    }
    const auto& s = session_->snapshot();
    bool screen = s.mode == emerald::Mode::Screen || error_;
    big_screen_->set_visible(screen);
    backdrop_->set_visible(screen);
    // Behind the game's own screen (battles, menus) the 3D view would be drawn for nothing: a
    // hidden container's viewport isn't.
    if (view3d_) {
        world_->on_screen = use3d_ && !screen;
        view3d_->set_visible(world_->on_screen);
    }
    if (screen && big_screen_->get_texture().is_null()) big_screen_->set_texture(session_->screen());
    // in 2D the map is the view itself; the touch buttons over the 3D view in landscape need its corner
    bool no_minimap = hide_minimap_ || (touch_->active() && (gameplay() || !portrait_));
    map_->set_visible(!screen && !(use3d_ && no_minimap));
    layout_debug(map_->is_visible() && use3d_);
    fade_->set_visible(s.fade.amount > 0 && !screen);
    fade_->set_color(Color(s.fade.r / 255.f, s.fade.g / 255.f, s.fade.b / 255.f, s.fade.amount));
}

void Gba3dMain::_physics_process(double) {
    {
        static int tick = 0;
        static const int from = std::getenv("RENDER_FROM") ? std::atoi(std::getenv("RENDER_FROM")) : 0;
        if (from > 0) {
            if (tick == 0) RenderingServer::get_singleton()->set_render_loop_enabled(false);
            if (tick == from) RenderingServer::get_singleton()->set_render_loop_enabled(true);
        }
        static int s0 = 0, s1 = 0;
        if (tick == 0 && std::getenv("RENDER_SKIP")) std::sscanf(std::getenv("RENDER_SKIP"), "%d-%d", &s0, &s1);
        if (s1 && tick == s0) RenderingServer::get_singleton()->set_render_loop_enabled(false);
        if (s1 && tick == s1) RenderingServer::get_singleton()->set_render_loop_enabled(true);
        tick++;
    }
    if (ci_ < cn_ && world_) {
        float t = float(++ci_) / float(cn_);
        if (!clin_) t = t * t * (3 - 2 * t);
        session_->debug.camera_turn = c0_[0] + (c1_[0] - c0_[0]) * t;
        session_->debug.camera_tilt = c0_[1] + (c1_[1] - c0_[1]) * t;
        world_->zoom = c0_[2] * std::pow(c1_[2] / c0_[2], t);
    }
    if (zi_ < zn_ && world_) {
        float t = float(++zi_) / float(zn_);
        t = t * t * (3 - 2 * t);
        world_->zoom = z0_ * std::pow(z1_ / z0_, t);
    }
    if (auto err = run_script(); !err.empty()) {
        UtilityFunctions::printerr(String::utf8(err.c_str()));
        get_tree()->quit(1);
        return;
    }
    if (frames_left_ > 0 && --frames_left_ == 0) {
        // stop the game where it is: the screenshot waits for the next drawn frame, and a slow
        // renderer runs several physics ticks per frame
        session_->set_physics_process(false);
        call_deferred("_finish");
    }
}

std::string Gba3dMain::run_script() {
    static int gx = -1, gy = -1, gl = 0;
    static uint32_t gb = 0;
    if (gl > 0) {
        const auto& pl = session_->snapshot().player;
        int dx = pl ? gx - pl->x : 0, dy = pl ? gy - pl->y : 0;
        if ((dx || dy) && --gl > 0) {
            session_->input.script = buttons::from_name(dx > 0   ? "right"
                                                        : dx < 0 ? "left"
                                                        : dy > 0 ? "down"
                                                                 : "up") |
                                     gb;
            return "";
        }
        gl = 0;
        session_->input.script = 0;
    }
    if (script_hold_ > 0 && --script_hold_ == 0) session_->input.script = 0;
    if (script_wait_ > 0) {
        script_wait_--;
        return "";
    }
    if (script_intent_ && !script_intent_->finished()) return "";
    if (script_intent_) {
        UtilityFunctions::print(String::utf8(("[script] " + intents::describe(*script_intent_)).c_str()));
        script_intent_.reset();
    }
    if (script_.empty()) return "";
    std::string cmd = script_.front();
    script_.pop_front();
    auto colon = cmd.find(':');
    std::string name = cmd.substr(0, colon), rest = colon == std::string::npos ? "" : cmd.substr(colon + 1);
    std::string bad = "bad script command " + cmd;
    auto button_set = [&](const std::string& names) -> std::optional<uint32_t> {
        uint32_t k = 0;
        for (const auto& b : split(names, '+')) {
            uint32_t bit = buttons::from_name(trim(b));
            if (!bit) return std::nullopt;
            k |= bit;
        }
        return k;
    };
    if (name == "hold" || name == "press") {
        // hold:BUTTONS,FRAMES  e.g. hold:right,40  hold:up+b,24  (raw input, like the keyboard)
        // press:BUTTONS[,FRAMES]  the same as an intent: e.g. press:l  press:a+r,4
        auto hp = split(rest, ',');
        if (hp.empty() || hp.size() > 2 || (name == "hold" && hp.size() != 2)) return bad;
        auto k = button_set(hp[0]);
        if (!k) return "unknown button in " + cmd;
        auto frames = hp.size() == 2 ? parse_int(hp[1]) : std::optional<long long>(1);
        if (!frames) return bad;
        if (name == "press") {
            script_intent_ = session_->submit(emerald::Intent::press(*k, static_cast<int>(*frames)));
            return "";
        }
        session_->input.script = *k;
        script_hold_ = script_wait_ = static_cast<int>(*frames);
        return "";
    }
    if (name == "state-save" || name == "state-load") {
        // state-save:NAME  state-load:NAME  a named state in the debug panel's list (a test
        // checkpoint loads by its name too); stops the script when it fails
        std::string said =
            name == "state-save" ? debug_panel_->states->save(trim(rest)) : debug_panel_->states->load(trim(rest));
        UtilityFunctions::print(String::utf8(said.c_str()));
        return said.rfind(name == "state-save" ? "saved" : "loaded", 0) == 0 ? "" : said;
    }
    if (name == "states") {
        // states  the debug panel open at its savestate list
        debug_panel_->open(true);
        debug_panel_->open_states();
        return "";
    }
    if (name == "go" || name == "walk") {
        auto hp = split(rest, ',');
        gx = int(parse_int(hp[0]).value_or(0)), gy = int(parse_int(hp[1]).value_or(0));
        gb = name == "go" ? buttons::from_name("b") : 0;
        gl = 600;
        return run_script();
    }
    if (name == "cam" || name == "camlin") {   // cam:TURN,TILT,ZOOM%,FRAMES
        auto hp = split(rest, ',');
        c0_[0] = session_->debug.camera_turn, c0_[1] = session_->debug.camera_tilt,
        c0_[2] = world_ ? world_->zoom : 1.f;
        for (int i = 0; i < 3; i++) c1_[i] = float(parse_int(hp[size_t(i)]).value_or(0)) / (i == 2 ? 100.f : 1.f);
        cn_ = int(parse_int(hp[3]).value_or(1)), ci_ = 0, clin_ = name == "camlin";
        return run_script();
    }
    if (name == "zoom") {
        auto hp = split(rest, ',');
        z0_ = world_ ? world_->zoom : 1.f;
        z1_ = float(parse_int(hp[0]).value_or(100)) / 100.f;
        zn_ = int(parse_int(hp[1]).value_or(1));
        zi_ = 0;
        return run_script();
    }
    if (name == "face") {
        // face:up|down|left|right  turn without walking
        const std::pair<const char*, emerald::Dir> dirs[] = {{"up", emerald::Dir::North},
                                                             {"down", emerald::Dir::South},
                                                             {"left", emerald::Dir::West},
                                                             {"right", emerald::Dir::East}};
        for (auto [n, d] : dirs)
            if (trim(rest) == n) {
                script_intent_ = session_->submit(emerald::Intent::face(d));
                return "";
            }
        return bad;
    }
    if (name == "layer") {
        // layer:NAME  the debug mode's tile layer, by its name in the panel ("height", "tile class")
        bool found = false;
        for (int i = 0; i < TileLayerCount; i++)
            if (trim(rest) == layer_name(static_cast<TileLayer>(i))) {
                session_->debug.layer = static_cast<TileLayer>(i);
                found = true;
            }
        if (!found) return bad;
        return "";
    }
    std::vector<int> nums;
    if (!rest.empty())
        for (auto& n : split(rest, ',')) {
            auto v = parse_int(n);
            if (!v) return bad;
            nums.push_back(static_cast<int>(*v));
        }
    if (name == "interact" && !nums.empty())
        script_intent_ = session_->submit(nums.size() == 1 ? emerald::Intent::interact(nums[0])
                                                           : emerald::Intent::interact_at(nums[0], nums[1]));
    else if (name == "text") script_intent_ = session_->submit(emerald::Intent::advance_text(true));
    else if (name == "choose" && !nums.empty()) script_intent_ = session_->submit(emerald::Intent::choose(nums[0]));
    else if (name == "wait" && !nums.empty()) script_wait_ = nums[0];
    else if (name == "view3d") set_view(true);
    else if (name == "view2d") set_view(false);
    else if (name == "pick") {
        // pick:X,Y  the tile the inspector shows (it turns the inspector on)
        auto xy = split(rest, ',');
        auto x = xy.size() == 2 ? parse_int(xy[0]) : std::nullopt, y = xy.size() == 2 ? parse_int(xy[1]) : std::nullopt;
        if (!x || !y) return bad;
        session_->debug.inspector = true;
        session_->debug.picked = std::pair{static_cast<int>(*x), static_cast<int>(*y)};
    } else if (name == "debug-panel") debug_panel_->open(!debug_panel_->is_open());
    else if (name == "interact" || name == "choose" || name == "wait") return bad;
    else return "unknown script command " + cmd;
    return "";
}

void Gba3dMain::finish() {
    if (screenshot_.empty()) {
        get_tree()->quit();
        return;
    }
    RenderingServer::get_singleton()->connect("frame_post_draw", Callable(this, "_save_screenshot"), CONNECT_ONE_SHOT);
}

void Gba3dMain::save_screenshot() {
    get_viewport()->get_texture()->get_image()->save_png(String::utf8(screenshot_.c_str()));
    UtilityFunctions::print(String::utf8(("saved " + screenshot_).c_str()));
    get_tree()->quit();
}

}  // namespace gba3d
