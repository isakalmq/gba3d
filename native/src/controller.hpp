// Turns intents ("talk to the NPC in front of me", "pick option 1") into button presses.
// The player moves with direct input (raw keys, see Host::raw_keys); intents cover the
// actions around that. Each runs one frame at a time, checks the result every frame, and
// gives up cleanly when the game takes control away.
//
// Every intent ends Done or Aborted with a reason, e.g. "started:script", "not_adjacent",
// "script", "screen:BattleMainCB2", "replaced", "user_input".
#pragma once

#include <cstdint>
#include <deque>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "snapshot.hpp"

namespace emerald {

namespace keys {
constexpr uint32_t A = 1 << 0, B = 1 << 1, Select = 1 << 2, Start = 1 << 3;
constexpr uint32_t Right = 1 << 4, Left = 1 << 5, Up = 1 << 6, Down = 1 << 7;
constexpr uint32_t R = 1 << 8, L = 1 << 9;
}  // namespace keys

enum class IntentStatus : int { Queued, Running, Done, Aborted };
enum class IntentKind : int { Face, Interact, AdvanceText, Choose, Press };

struct Intent {
    int id = 0;   // the caller's
    IntentKind kind = IntentKind::Press;
    IntentStatus status = IntentStatus::Queued;
    std::string reason;
    bool finished() const { return status == IntentStatus::Done || status == IntentStatus::Aborted; }

    /// Turn to face a direction without walking.
    static Intent face(Dir d);
    /// Talk to the object with this local id, standing next to it.
    static Intent interact(int local_id);
    /// Press A facing (x, y), next to the player.
    static Intent interact_at(int x, int y);
    /// Advance the text a page, or until its box closes.
    static Intent advance_text(bool until_closed = false);
    /// Pick a menu option.
    static Intent choose(int index);

    // arguments
    int x = 0, y = 0;
    std::optional<int> local_id;
    Dir direction = Dir::None;
    bool until_closed = false;
    int index = 0;
    uint32_t buttons = 0;
    int frames = 1;

    // working state
    int frames_run = 0, turn_wait = 0, since_press = 0, no_menu = 0, moves = 0, held = 0;
    bool pressed = false, tap_release = false;
};

/// A change of an intent's status, for a host program that mirrors intents.
struct IntentUpdate {
    int id;
    IntentStatus status;
    std::string reason;
};

class Controller {
public:
    static constexpr int ScriptStartTimeout = 40;   // frames to wait for a script after pressing A
    static constexpr int MenuStepTimeout = 30;

    /// Queue an intent; with replace, abort the current one and everything queued.
    std::shared_ptr<Intent> submit(Intent intent, bool replace = true);
    void cancel(const std::string& reason = "cancelled");
    bool busy() const { return current_ || !queue_.empty(); }
    const Intent* current() const { return current_.get(); }
    /// The intents that finished since the last call, in order.
    std::vector<std::shared_ptr<Intent>> drain_finished();
    /// The status changes since the last call, in order.
    std::vector<IntentUpdate> take_updates();

    /// Keys to hold for the next frame.
    uint32_t step(const Snapshot* snap);

private:
    void finish(Intent& it, IntentStatus status, const std::string& reason = "");
    void set_status(Intent& it, IntentStatus status, const std::string& reason);
    uint32_t step_face(Intent& it, const Snapshot& snap);
    uint32_t step_interact(Intent& it, const Snapshot& snap);
    uint32_t step_advance_text(Intent& it, const Snapshot& snap);
    uint32_t step_choose(Intent& it, const Snapshot& snap);
    uint32_t step_press(Intent& it);

    std::shared_ptr<Intent> current_;
    std::deque<std::shared_ptr<Intent>> queue_;
    std::vector<std::shared_ptr<Intent>> finished_;
    std::vector<IntentUpdate> updates_;
};

}  // namespace emerald
