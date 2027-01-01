#include "main.hpp"

#include <algorithm>
#include <cmath>
#include <string>
#include <vector>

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

CommandLine command_line() {
    std::vector<std::string> argv;
    for (const String& a : OS::get_singleton()->get_cmdline_user_args()) argv.emplace_back(a.utf8().get_data());
    return CommandLine(argv);
}

/// A new node of a type under `parent`, set up by `set` before it enters the tree.
template <class T>
T* add(Node* parent, const char* name, auto&& set) {
    T* node = memnew(T);
    node->set_name(name);
    set(node);
    parent->add_child(node);
    return node;
}
template <class T>
T* add(Node* parent, const char* name) {
    return add<T>(parent, name, [](T*) {});
}
/// One of the client's own nodes, which read the session.
template <class T>
T* add(Node* parent, const char* name, GameSession* session) {
    return add<T>(parent, name, [&](T* node) { node->session = session; });
}

/// Fills its parent and lets the mouse through.
void cover(Control* node) {
    node->set_mouse_filter(Control::MOUSE_FILTER_IGNORE);
    node->set_anchors_preset(Control::PRESET_FULL_RECT);
}
const Color Dark(0.05f, 0.05f, 0.07f);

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
void warn_unknown(const CommandLine& args) {
    for (const auto& [key, value] : args.options) {
        if (std::find_if(std::begin(Options), std::end(Options), [&](const char* o) { return key == o; }) !=
            std::end(Options))
            continue;
        UtilityFunctions::push_warning(String::utf8(("unknown option --" + key + ", ignored").c_str()));
    }
}

}  // namespace

void Gba3dMain::_bind_methods() {
    ClassDB::bind_method(D_METHOD("_finish"), &Gba3dMain::finish);
    ClassDB::bind_method(D_METHOD("_save_screenshot"), &Gba3dMain::save_screenshot);
}

void Gba3dMain::_ready() {
    auto args = command_line();
    warn_unknown(args);
    if (OS::get_singleton()->has_feature("web")) {
        // The canvas is in device pixels: on a phone (devicePixelRatio 2-3) the launcher's text
        // and every fixed size would be tiny. Lay the UI out in CSS pixels instead.
        float scale = DisplayServer::get_singleton()->screen_get_scale();
        if (scale > 1.f) get_window()->set_content_scale_factor(scale);
    }
    if (args.has("render-maps")) {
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
    if (!args.has("rom") && (OS::get_singleton()->has_feature("web") || OS::get_singleton()->has_feature("template"))) {
        // In a browser or an exported desktop build the player picks the ROM first (docs/web.md).
        auto* launcher = memnew(RomLauncher);
        launcher->set_name("RomLauncher");
        launcher->on_ready = [this, args](const RomSlots& slots) mutable {
            args.options["rom"] = slots.rom_path().string();
            args.options["save"] = slots.save_path().string();
            auto error = open_session(args);
            if (error.empty() && !slots.commit()) error = "Could not remember the new ROM and save.";
            if (!error.empty()) {
                session_->set_physics_process(false);
                session_->queue_free();
                session_ = nullptr;
                return error;
            }
            start(args);
            return std::string{};
        };
        add_child(launcher);
        set_process(false);
        set_physics_process(false);
        set_process_unhandled_input(false);
        return;
    }
    auto error = open_session(args);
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
        if (args.has("frames")) get_tree()->call_deferred("quit", 1);
        return;
    }
    start(args);
}

std::string Gba3dMain::open_session(const CommandLine& args) {
    session_ = add<GameSession>(this, "Session");
    return args.has("rom") ? session_->open(args.text("rom"), args.text("save"), args.text("state"))
                           : "no ROM given (--rom PATH)";
}

/// Takes over the options with values; false if one isn't right.
bool Gba3dMain::read_options(CommandLine& args) {
    if (const auto frame = args.number<int>("window-frame")) session_->window_frame_override = *frame - 1;
    frames_left_ = args.number<int>("frames").value_or(frames_left_);
    zoom_ = args.number<float>("zoom").value_or(zoom_);
    // --camera TURN,TILT  the debug mode's camera turn and tilt, in degrees
    if (const auto camera = args.numbers<float>("camera", 2))
        session_->debug.camera_turn = camera->at(0), session_->debug.camera_tilt = camera->at(1);
    if (const auto seed = args.number<long long>("seed")) UtilityFunctions::seed(*seed);
    script_.add(args.text("intents"));
    screenshot_ = args.text("screenshot");
    player_model_ = args.text("player-model");
    generated_characters_ = args.has("generated-characters");
    hide_minimap_ = !args.has("minimap");
    return args.wrong.empty();
}

void Gba3dMain::start(CommandLine args) {
    set_process(true);
    set_physics_process(true);
    set_process_unhandled_input(true);
    if (!read_options(args)) {
        UtilityFunctions::printerr(String::utf8(("bad command line value: --" + args.wrong).c_str()));
        get_tree()->call_deferred("quit", 1);
        return;
    }
    // behind the UI: the bars beside the portrait column in a wide window
    add<ColorRect>(this, "Bars", [](ColorRect* bars) { bars->set_color(Dark), cover(bars); });
    root_ = add<BoxContainer>(this, "UI", [](auto* ui) { ui->set_anchors_preset(Control::PRESET_FULL_RECT); });
    build_stage();
    build_side();

    // the on-screen buttons, over everything: on from the start on a touch screen (or with
    // --touch), otherwise from the first touch
    touch_ = add<TouchControls>(this, "TouchControls", [this](TouchControls* touch) {
        touch->session = session_;
        touch->on_toggle_view = [this] { set_view(!use3d_); };
        touch->toggle_label = [this] { return use3d_ ? "2D" : "3D"; };
        touch->on_cycle_sharpness = [this] { cycle_sharpness(); };
        // only where there is something to choose: the 3D view on a dense screen
        touch->sharpness_label = [this] {
            return use3d_ && sharpness::next(1.f, full_sharpness()) > 1.f ? sharpness::label(sharpness_)
                                                                          : std::string();
        };
        touch->on_toggle_debug = [this] { debug_panel_->open(!debug_panel_->is_open()); };
    });
    touch_->set_active(args.has("touch") || DisplayServer::get_singleton()->is_touchscreen_available());

    const float full = full_sharpness();
    sharpness_ = sharpness::initial(full);
    if (FileAccess::file_exists(SharpnessFile))
        if (auto kept = parse_number<float>(FileAccess::get_file_as_string(SharpnessFile).utf8().get_data()))
            sharpness_ = sharpness::fit(*kept, full);

    // the debug panel, over everything (F1, or the DBG button)
    debug_panel_ = add<DebugPanel>(this, "DebugPanel", session_);
    script_.session = session_, script_.debug_panel = debug_panel_;
    script_.set_view = [this](bool use3d) { set_view(use3d); };
    // --debug shows every overlay; a scripted run (tests, screenshots) shows none unless asked;
    // otherwise what the panel was left at last time
    if (args.has("debug")) {
        auto& d = session_->debug;
        d.stats = d.status = d.npc_ids = d.grid = true;
    } else if (!args.has("frames") && !args.has("intents")) DebugPanel::load_options(*session_);
    session_->audio.muted = args.has("mute");
    // 3D and portrait unless asked otherwise
    portrait_ = !args.has("landscape");
    windowed_gameplay_ = args.has("gameplay") && !args.has("fullscreen-gameplay");
    if (args.has("fullscreen-gameplay")) toggle_fullscreen_gameplay();
    else set_portrait(portrait_);
    set_view(!args.has("2d"));
}

/// The views and the game's windows over them, in the order they are drawn.
void Gba3dMain::build_stage() {
    stage_ = add<Control>(root_, "Stage", [](Control* stage) {
        stage->set_h_size_flags(Control::SIZE_EXPAND_FILL);
        stage->set_clip_contents(true);
    });
    map_ = add<MapView2D>(stage_, "Map2D", session_);
    add<FieldMoveBanner>(stage_, "FieldMoveBanner", session_);
    add<DialogueBox>(stage_, "Dialogue", session_);
    add<StartMenu>(stage_, "StartMenu", session_);
    add<ListMenu>(stage_, "ListMenu", session_);
    add<SaveInfoWindow>(stage_, "SaveInfo", session_);
    add<MapNamePopup>(stage_, "MapNamePopup", session_);
    // a battle transition's main effect, reworking all of the above as the game's screen does
    add<BattleTransitionOverlay>(stage_, "BattleTransition", session_);
    auto hidden = [](Control* node) { node->set_visible(false), cover(node); };
    // the game's screen fades (warps, scripts), over the 2D and 3D views and the minimap
    fade_ = add<ColorRect>(stage_, "Fade", hidden);
    backdrop_ = add<ColorRect>(stage_, "Backdrop", hidden);
    backdrop_->set_color(Dark);
    big_screen_ = add<TextureRect>(stage_, "BigScreen", hidden);
    big_screen_->set_texture_filter(CanvasItem::TEXTURE_FILTER_NEAREST);
    big_screen_->set_expand_mode(TextureRect::EXPAND_IGNORE_SIZE);
    big_screen_->set_stretch_mode(TextureRect::STRETCH_KEEP_ASPECT_CENTERED);
}

/// The GBA screen and the status panel beside or under the stage, and the debug mode's overlays.
void Gba3dMain::build_side() {
    side_ = add<VBoxContainer>(root_, "Side");
    gba_ = add<GbaScreen>(side_, "GbaScreen", session_);
    gba_->set_custom_minimum_size(Vector2(480, 320));
    hud_ = add<Hud>(side_, "Hud", [this](Hud* hud) {
        hud->session = session_;
        hud->view_name = [this] { return view_name(); };
        hud->player_animation = [this] { return player_animation(); };
        hud->set_v_size_flags(Control::SIZE_EXPAND_FILL);
    });
    // over the view's top left corner, down over the GBA screen in portrait: the frame rate,
    // the tile inspector, and the status panel when there is no room for it beside the GBA
    // screen (portrait, a phone turned sideways)
    debug_overlay_ = add<VBoxContainer>(this, "DebugOverlay",
                                        [](auto* overlay) { overlay->set_mouse_filter(Control::MOUSE_FILTER_IGNORE); });
    add<DebugStats>(debug_overlay_, "DebugStats", session_)->set_h_size_flags(Control::SIZE_SHRINK_BEGIN);
    add<LayerLegend>(debug_overlay_, "LayerLegend", session_);
    inspector_ = add<TileInspector>(debug_overlay_, "TileInspector", session_);
    inspector_->set_h_size_flags(Control::SIZE_SHRINK_BEGIN);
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
    if (auto err = script_.step(); !err.empty()) {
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

void Gba3dMain::finish() {
    if (screenshot_.empty()) {
        get_tree()->quit();
        return;
    }
    RenderingServer::get_singleton()->connect("frame_post_draw", Callable(this, "_save_screenshot"), CONNECT_ONE_SHOT);
}

void Gba3dMain::save_screenshot() {
    auto image = get_viewport()->get_texture()->get_image();
    if (image.is_null() || image->save_png(String::utf8(screenshot_.c_str())) != OK) {
        UtilityFunctions::printerr(String::utf8(("can't write " + screenshot_).c_str()));
        get_tree()->quit(1);
        return;
    }
    UtilityFunctions::print(String::utf8(("saved " + screenshot_).c_str()));
    get_tree()->quit();
}

} // namespace gba3d
