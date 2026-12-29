// Owns the emulator and the bridge's host loop. Steps it exactly once per physics tick (60 Hz),
// feeds the result to the shared Presentation, plays its sound (GameAudio), and tells the views. Views never touch the
// emulator: they read snapshot() / presentation() and send intents through submit().
#pragma once

#include <cstdint>
#include <deque>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include <godot_cpp/classes/image_texture.hpp>
#include <godot_cpp/classes/input_event.hpp>
#include <godot_cpp/classes/node.hpp>

#include "button_input.hpp"
#include "characters.hpp"
#include "debug_options.hpp"
#include "tile_facts.hpp"
#include "game_audio.hpp"
#include "game.hpp"
#include "host.hpp"
#include "presentation.hpp"
#include "state_library.hpp"
#include "window_style.hpp"

struct gh;

namespace gba3d {

class GameSession : public godot::Node {
    GDCLASS(GameSession, godot::Node)

public:
    GameSession();
    ~GameSession() override;

    /// Open the ROM (and its battery save, and a savestate if the file exists). Returns an
    /// error message, empty on success.
    std::string open(const std::string& rom, const std::string& save, const std::string& state);
    /// What to tell the player when a ROM is a game gba3d has no files for.
    static std::string unsupported_game(const std::string& code);
    bool is_open() const { return host_ != nullptr; }
    /// Why the game stopped, if an error in the loop stopped it (empty while it runs). The
    /// last snapshot and screen stay as they were.
    const std::string& error() const { return error_; }

    /// The game the ROM is, and its files (data, tiles, objects, heights), chosen by the ROM's
    /// game code when it opened.
    const emerald::Game& game() const { return *game_; }
    const emerald::Data& data() const { return game_->data; }
    const emerald::Snapshot& snapshot() const { return *host_->snapshot(); }
    const emerald::MapGrid* grid() const { return host_->grid().get(); }
    /// The grid with the connected maps drawn on past the game's buffer (Host::wide_grid), as
    /// far as the widest margin a view asked for with need_grid_margin().
    const emerald::MapGrid* wide_grid() const { return host_->wide_grid().get(); }
    void need_grid_margin(int tiles) {
        if (tiles > host_->grid_margin()) host_->set_grid_margin(tiles);
    }
    /// Changes whenever grid() and wide_grid() are replaced.
    int grid_version() const { return host_->grid_version(); }
    /// The intent the controller is carrying out, or null.
    const emerald::Intent* current_intent() const { return host_->controller().current(); }
    const Presentation& presentation() const { return presentation_; }
    /// The current frame plus the physics interpolation fraction, for smooth rendering above 60 fps.
    double render_frame() const;
    /// Whether the host has stepped at least once.
    bool stepped() const { return stepped_; }

    /// The game's screen, updated once per emulated frame (null before the first).
    godot::Ref<godot::ImageTexture> screen();

    std::shared_ptr<emerald::Intent> submit(emerald::Intent intent);

    int speed = 1;
    /// The game's sound (muted with M or --mute; silent while fast-forwarding).
    GameAudio audio;
    /// What the debug mode shows (the debug panel, F1; --debug). All off by default, so they
    /// stay out of screenshots and recordings.
    DebugOptions debug;
    /// What the bridge knows about tile (x, y) of the live grid (map coordinates), for the
    /// debug mode's inspector and tile layers; null before the game has a map.
    const emerald::TileInfo* tile(int x, int y) {
        if (!host_ || !grid() || !stepped_) return nullptr;
        return &facts_.at(*grid(), game(), snapshot().map_name, grid_version(), x, y);
    }
    /// The quick savestate's file (--state, or next to the ROM).
    std::string state_path;
    /// Save the emulator's state to state_path, or load it back. They say how it went, and
    /// the panel and the event list show it.
    std::string save_quick_state();
    std::string load_quick_state();
    bool has_quick_state() const;
    /// The named states and the tests' checkpoints (the debug panel's list); null before open().
    const StateLibrary* states() const { return states_.get(); }
    /// Save the state under a name in the library, with a picture of the GBA screen, or load or
    /// delete one. They say how it went, like the quick ones.
    std::string save_named_state(const std::string& name);
    std::string load_saved_state(const SavedState& state);
    std::string delete_saved_state(const SavedState& state);
    /// How many frames the game has stepped since it opened (several per tick when fast).
    uint64_t steps() const { return steps_; }
    /// The player's buttons (keyboard, gamepads, touch, script), passed to the game as raw input.
    ButtonInput input;
    /// How the game's windows look (from the game's data).
    WindowStyles windows;
    /// Which 3D character stands in for which sprite (from the game's data).
    CharacterLooks looks;
    /// The window frame to draw with instead of the player's FRAME option (from 0).
    std::optional<int> window_frame_override;
    int window_frame() const { return window_frame_override.value_or(snapshot().window_frame); }

    /// Recent intents (newest first) and events, for the HUD.
    const std::deque<std::shared_ptr<emerald::Intent>>& recent_intents() const { return recent_intents_; }
    const std::deque<std::string>& recent_events() const { return recent_events_; }

    void _physics_process(double delta) override;
    void _unhandled_input(const godot::Ref<godot::InputEvent>& event) override;

protected:
    static void _bind_methods() {}

private:
    void add_event(std::string e);
    void fail(const std::string& what);
    /// Empty on success, else what went wrong.
    std::string load_state(const std::string& path);
    /// Save the emulator's state to a file, or load one and start the views over from it.
    std::string save_state_to(const std::string& path, const std::string& name, const std::string& picture = {});
    std::string load_state_from(const std::string& path, const std::string& name);

    ::gh* gh_ = nullptr;
    const emerald::Game* game_ = nullptr;
    std::unique_ptr<emerald::Core> core_;
    std::unique_ptr<emerald::Host> host_;
    std::unique_ptr<StateLibrary> states_;
    /// Tells the Presentation what floats on the map, when the grid is new.
    void place_floats();
    Presentation presentation_;
    int floats_version_ = -1;   // of the grid whose floats it has
    bool stepped_ = false;
    uint64_t steps_ = 0;
    TileFacts facts_;
    std::string error_;
    int next_intent_id_ = 0;
    std::deque<std::shared_ptr<emerald::Intent>> recent_intents_;
    std::deque<std::string> recent_events_;

    godot::Ref<godot::ImageTexture> screen_;
    uint32_t screen_frame_ = UINT32_MAX;
};

}  // namespace gba3d
