// Builds the client and switches between views.
//
//   3d (default): the 3D layer fills the stage; the 2D view can be a minimap on top (--minimap, F2).
//   2d:           the simple top-down view fills the stage.
//   In SCREEN mode (battles, menus, title) the GBA screen covers the stage in either view.
//   The game's screen fades (warps, scripts) are mirrored over the stage.
//
// Command line (after `--`):
//   --rom PATH [--save PATH] [--state PATH]   run a ROM
//   --2d                                      start in the 2D view instead of the 3D one (F3 toggles)
//   --camera TURN,TILT                        turn the 3D camera round the player and tilt it, in degrees
//   --zoom F                                  3D camera distance (the mouse wheel changes it too)
//   --minimap                                 show the 2D minimap over the 3D view (F2 toggles; off by default)
//   --debug                                   show every debug overlay: frame rate, status panel, NPC ids, tile grid
//                                             (F1 or the DBG button opens the debug panel that toggles them)
//   --landscape                               put the GBA screen beside the view instead of under it (F4 toggles)
//   --gameplay                                fill the window with the game
//   --fullscreen-gameplay                     enter fullscreen gameplay (F11 toggles)
//   --touch                                   show the on-screen buttons (on by itself on a touch screen)
//   --player-model NAME                       force a player model from assets/quaternius_characters
//   --generated-characters                    use the generated characters (tools/blender/characters) where there is one
//   --window-frame N                          draw windows with frame N (1-20 in Emerald) instead of the game's option
//   --intents "hold:right,40;interact:1;text;choose:0;wait:60"   scripted input (tests, screenshots)
//   --frames N  --screenshot PATH             quit after N frames, saving a screenshot
//   --seed N                                  seed the random numbers (NPCs' idle animations), for repeatable screenshots
#pragma once

#include <deque>
#include <map>
#include <memory>
#include <string>

#include <godot_cpp/classes/box_container.hpp>
#include <godot_cpp/classes/color_rect.hpp>
#include <godot_cpp/classes/control.hpp>
#include <godot_cpp/classes/sub_viewport_container.hpp>
#include <godot_cpp/classes/input_event.hpp>
#include <godot_cpp/classes/node.hpp>
#include <godot_cpp/classes/texture_rect.hpp>
#include <godot_cpp/classes/v_box_container.hpp>
#include <godot_cpp/classes/window.hpp>

#include "controller.hpp"

namespace gba3d {

class DebugPanel;
class DebugStats;
class GameSession;
class TileInspector;
class MapView2D;
class GbaScreen;
class Hud;
class TouchControls;
class WorldView3D;

class Gba3dMain : public godot::Node {
    GDCLASS(Gba3dMain, godot::Node)

public:
    std::string view_name() const { return use3d_ ? "3d" : "2d"; }
    std::string player_animation() const;

    void _ready() override;
    void _process(double delta) override;
    void _physics_process(double delta) override;
    void _unhandled_input(const godot::Ref<godot::InputEvent>& event) override;

    /// Landscape: the stage beside the GBA screen and the HUD. Portrait: the stage on top and
    /// the GBA screen full-width underneath it (no HUD), for filming vertical video.
    void set_portrait(bool portrait);
    /// Switch between the 2D view and the 3D layer.
    void set_view(bool use3d);
    /// The 3D view's pixels per UI pixel (view_sharpness.hpp).
    void set_sharpness(float sharpness);
    /// Go on to the next sharpness this screen has, and keep it for the next start.
    void cycle_sharpness();

protected:
    static void _bind_methods();

private:
    /// Opens the emulator before committing a launcher selection.
    std::string open_session(const std::map<std::string, std::string>& args);
    /// Builds the UI for the open session and starts processing frames.
    void start(std::map<std::string, std::string> args);
    /// The next scripted step (--intents); empty, or what was wrong with it.
    std::string run_script();
    void show_error(const std::string& error);
    void finish();
    void save_screenshot();
    /// Lay the touch controls out (and the game around them) for the window's shape.
    void layout_touch();
    void toggle_fullscreen_gameplay();
    /// Place the debug panel, the frame rate and the status panel for the layout.
    void layout_debug(bool minimap);
    /// The screen's pixels per UI pixel: the sharpest the 3D view can get.
    float full_sharpness() const;

    GameSession* session_ = nullptr;
    godot::BoxContainer* root_ = nullptr;
    godot::Control* stage_ = nullptr;
    MapView2D* map_ = nullptr;
    godot::TextureRect* big_screen_ = nullptr;
    godot::ColorRect* backdrop_ = nullptr;
    godot::ColorRect* fade_ = nullptr;
    godot::Control* error_ = nullptr;
    godot::VBoxContainer* side_ = nullptr;
    GbaScreen* gba_ = nullptr;
    Hud* hud_ = nullptr;
    godot::VBoxContainer* debug_overlay_ = nullptr;
    DebugStats* stats_ = nullptr;
    DebugPanel* debug_panel_ = nullptr;
    TileInspector* inspector_ = nullptr;
    godot::Control* view3d_ = nullptr;
    WorldView3D* world_ = nullptr;
    TouchControls* touch_ = nullptr;
    godot::Window::Mode previous_mode_ = godot::Window::MODE_WINDOWED;
    bool fullscreen_gameplay_ = false, windowed_gameplay_ = false;
    bool gameplay() const { return fullscreen_gameplay_ || windowed_gameplay_; }
    bool use3d_ = false, portrait_ = false, hide_minimap_ = false;
    float zoom_ = 1.f;
    float sharpness_ = 1.f;
    std::string player_model_;
    bool generated_characters_ = false;

    std::deque<std::string> script_;
    std::shared_ptr<emerald::Intent> script_intent_;
    int script_wait_ = 0, script_hold_ = 0;
    int frames_left_ = -1;
    std::string screenshot_;
};

} // namespace gba3d
