// The debug mode's controls and its frame-rate line.
//
// DebugPanel: a small window over the game, opened with F1 or the DBG button on a touch
// screen, that turns the debug overlays on and off (GameSession::debug), fast-forwards, and
// saves or loads the quick savestate. Ordinary buttons, sized for a finger, so everything in
// it works on a phone and in a browser as well as with a mouse. The choices are kept in
// user://debug.cfg for the next start.
//
// DebugStats: one line in the view's corner with the frame rate, the slowest frame, how fast
// the game runs and what the renderer drew (draw calls, triangles).
#pragma once

#include <functional>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include <godot_cpp/classes/button.hpp>
#include <godot_cpp/classes/check_button.hpp>
#include <godot_cpp/classes/label.hpp>
#include <godot_cpp/classes/panel_container.hpp>
#include <godot_cpp/classes/rich_text_label.hpp>
#include <godot_cpp/classes/v_box_container.hpp>

#include "objects.hpp"
#include "state_list.hpp"

namespace gba3d {

class GameSession;

/// The weathers the debug mode can show, those the 3D view draws; none: the game's own.
inline constexpr emerald::WeatherKind DebugWeathers[] = {
    emerald::WeatherKind::Rain,      emerald::WeatherKind::Thunderstorm, emerald::WeatherKind::Downpour,
    emerald::WeatherKind::Shade,     emerald::WeatherKind::Drought,      emerald::WeatherKind::Ash,
    emerald::WeatherKind::Sandstorm, emerald::WeatherKind::Fog,          emerald::WeatherKind::Underwater};

class DebugPanel : public godot::PanelContainer {
    GDCLASS(DebugPanel, godot::PanelContainer)

public:
    GameSession* session = nullptr;
    /// Called after an option changed (main places the status panel).
    std::function<void()> on_changed;

    /// Read the saved choices into the session's options (before the panel is shown).
    static void load_options(GameSession& session);

    void open(bool open);
    bool is_open() const { return is_visible(); }
    /// Show the savestate page (the Savestates button).
    void open_states() { show_states(true); }

    void _ready() override;
    void _process(double delta) override;

protected:
    static void _bind_methods();

private:
    void toggled(bool on);
    void close() { open(false); }
    void save_state();
    void load_state();
    void show_states(bool show);
    void reset_camera();
    void next_layer();
    void next_weather();
    void sync();
    void save_options() const;
    godot::CheckButton* add_check(godot::Node* parent, const char* text);
    godot::Button* add_button(godot::Node* parent, const char* text, const char* method);

    godot::CheckButton *stats_ = nullptr, *status_ = nullptr, *ids_ = nullptr, *grid_ = nullptr, *inspector_ = nullptr,
                       *scenery_ = nullptr, *orbit_ = nullptr, *fast_ = nullptr;
    godot::Button *load_ = nullptr, *reset_camera_ = nullptr, *layer_ = nullptr, *weather_ = nullptr;
    godot::Label* message_ = nullptr;
    godot::VBoxContainer* options_ = nullptr;

public:
    /// The savestate page, shown in place of the options by the Savestates button.
    StateList* states = nullptr;
};

/// What is known about the tile the inspector shows (GameSession::debug.picked): the bridge's
/// facts (emerald::describe_tile) and the people standing on it. A Copy button puts it all on
/// one line on the clipboard.
class TileInspector : public godot::PanelContainer {
    GDCLASS(TileInspector, godot::PanelContainer)

public:
    GameSession* session = nullptr;

    void _ready() override;
    void _process(double delta) override;

protected:
    static void _bind_methods();

private:
    void copy();
    void close();
    void describe();

    godot::Label* text_ = nullptr;
    godot::Label* note_ = nullptr;
    std::string line_;   // what Copy copies
    double since_ = 0;
    std::optional<std::pair<int, int>> shown_;
};

/// What the tile layer's colours stand for, on the tiles round the player.
class LayerLegend : public godot::RichTextLabel {
    GDCLASS(LayerLegend, godot::RichTextLabel)

public:
    GameSession* session = nullptr;

    void _ready() override;
    void _process(double delta) override;

protected:
    static void _bind_methods() {}

private:
    double since_ = 1;
};

class DebugStats : public godot::Label {
    GDCLASS(DebugStats, godot::Label)

public:
    GameSession* session = nullptr;

    void _ready() override;
    void _process(double delta) override;

protected:
    static void _bind_methods() {}

private:
    double elapsed_ = 0, worst_ = 0;
    int frames_ = 0;
    uint64_t steps_ = 0;
};

}  // namespace gba3d
