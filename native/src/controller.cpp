#include "controller.hpp"

#include <algorithm>
#include <cctype>
#include <cstdlib>

namespace emerald {

Intent Intent::face(Dir d) {
    Intent it;
    it.kind = IntentKind::Face;
    it.direction = d;
    return it;
}

Intent Intent::interact(int local_id) {
    Intent it;
    it.kind = IntentKind::Interact;
    it.local_id = local_id;
    return it;
}

Intent Intent::interact_at(int x, int y) {
    Intent it;
    it.kind = IntentKind::Interact;
    it.x = x;
    it.y = y;
    return it;
}

Intent Intent::advance_text(bool until_closed) {
    Intent it;
    it.kind = IntentKind::AdvanceText;
    it.until_closed = until_closed;
    return it;
}

Intent Intent::choose(int index) {
    Intent it;
    it.kind = IntentKind::Choose;
    it.index = index;
    return it;
}

Intent Intent::press(uint32_t buttons, int frames) {
    Intent it;
    it.kind = IntentKind::Press;
    it.buttons = buttons;
    it.frames = std::max(1, frames);
    return it;
}

namespace {

uint32_t dir_key(Dir d) {
    switch (d) {
        case Dir::South: return keys::Down;
        case Dir::North: return keys::Up;
        case Dir::West: return keys::Left;
        case Dir::East: return keys::Right;
        default: return 0;
    }
}

bool allowed(IntentKind k, Mode m) {
    switch (k) {
        case IntentKind::Face:
        case IntentKind::Interact: return m == Mode::Overworld;
        case IntentKind::AdvanceText: return m == Mode::Script;
        case IntentKind::Choose: return m == Mode::Script || m == Mode::Menu;
        default: return true;
    }
}

std::string lower_mode(Mode m) {
    std::string s = mode_name(m);
    for (auto& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}

struct Outcome {
    IntentStatus status;
    std::string reason;
};

std::optional<Outcome> on_mode_left(const Intent& it, const Snapshot& snap) {
    bool started = snap.mode == Mode::Script || snap.mode == Mode::Screen || snap.mode == Mode::Transition;
    if (it.kind == IntentKind::Interact && it.pressed && started)
        return Outcome{IntentStatus::Done, "started:" + lower_mode(snap.mode)};
    if ((it.kind == IntentKind::AdvanceText || it.kind == IntentKind::Choose) && it.pressed)
        return Outcome{IntentStatus::Done, "closed:" + lower_mode(snap.mode)};
    if (snap.mode == Mode::Transition && it.frames_run < 2) return std::nullopt;   // let it settle for a frame
    return Outcome{IntentStatus::Aborted, snap.mode == Mode::Screen ? "screen:" + snap.screen : lower_mode(snap.mode)};
}

/// One frame pressed, then one frame released, so the game sees a new press.
uint32_t tap(Intent& it, uint32_t k) {
    if (it.tap_release) {
        it.tap_release = false;
        return 0;
    }
    it.tap_release = true;
    return k;
}

/// Keys to turn toward direction, or nothing when already facing it.
std::optional<uint32_t> turn(Intent& it, const PlayerInfo& p, Dir direction) {
    if (p.facing == direction) return p.turning ? std::optional<uint32_t>(0) : std::nullopt;
    if (p.moving || p.turning) return 0;
    // A short tap turns in place; holding longer would walk.
    return ++it.turn_wait % 12 == 1 ? dir_key(direction) : 0;
}

}  // namespace

std::shared_ptr<Intent> Controller::submit(Intent intent, bool replace) {
    if (replace) {
        cancel("replaced");
        for (auto& q : queue_) finish(*q, IntentStatus::Aborted, "replaced");
        queue_.clear();
    }
    auto it = std::make_shared<Intent>(std::move(intent));
    queue_.push_back(it);
    return it;
}

void Controller::cancel(const std::string& reason) {
    if (current_ && !current_->finished()) finish(*current_, IntentStatus::Aborted, reason);
}

void Controller::set_status(Intent& it, IntentStatus status, const std::string& reason) {
    it.status = status;
    it.reason = reason;
}

void Controller::finish(Intent& it, IntentStatus status, const std::string& reason) {
    set_status(it, status, reason);
    if (current_.get() == &it) {
        finished_.push_back(current_);
        current_.reset();
        return;
    }
    for (auto& q : queue_)
        if (q.get() == &it) {
            finished_.push_back(q);
            return;
        }
}

std::vector<std::shared_ptr<Intent>> Controller::drain_finished() { return std::exchange(finished_, {}); }

uint32_t Controller::step(const Snapshot* snap) {
    if (!snap) return 0;
    if (!current_ && !queue_.empty()) {
        current_ = queue_.front();
        queue_.pop_front();
        set_status(*current_, IntentStatus::Running, "");
    }
    if (!current_) return 0;
    auto hold = current_;   // finish() lets go of current_
    Intent& it = *hold;
    it.frames_run++;

    // The game took control away (or never gave it): abort, unless that was the point.
    if (!allowed(it.kind, snap->mode))
        if (auto outcome = on_mode_left(it, *snap)) {
            finish(it, outcome->status, outcome->reason);
            return 0;
        }
    switch (it.kind) {
        case IntentKind::Face: return step_face(it, *snap);
        case IntentKind::Interact: return step_interact(it, *snap);
        case IntentKind::AdvanceText: return step_advance_text(it, *snap);
        case IntentKind::Choose: return step_choose(it, *snap);
        default: return step_press(it);
    }
}

// -- face / interact ------------------------------------------------------------------------

uint32_t Controller::step_face(Intent& it, const Snapshot& snap) {
    if (!snap.player) return 0;
    auto& p = *snap.player;
    auto k = turn(it, p, it.direction);
    if (!k && !p.moving && !p.turning) {
        finish(it, IntentStatus::Done);
        return 0;
    }
    if (it.turn_wait > 60) {
        finish(it, IntentStatus::Aborted, "could_not_turn");
        return 0;
    }
    return k.value_or(0);
}

uint32_t Controller::step_interact(Intent& it, const Snapshot& snap) {
    if (!snap.player) return 0;
    auto& p = *snap.player;
    if (it.pressed) {
        // Wait for the script to start; re-press A in case the press landed on a frame where
        // the game wasn't reading field input.
        if (++it.since_press > ScriptStartTimeout) {
            finish(it, IntentStatus::Aborted, "nothing_happened");
            return 0;
        }
        return it.since_press % 10 == 0 ? keys::A : 0;
    }
    if (p.moving) return 0;   // let the current step finish

    int tx, ty;
    if (it.local_id) {
        auto obj = std::find_if(snap.objects.begin(), snap.objects.end(),
                                [&](const ObjectInfo& o) { return o.local_id == *it.local_id && !o.is_player; });
        if (obj == snap.objects.end()) {
            finish(it, IntentStatus::Aborted, "no_such_object");
            return 0;
        }
        tx = obj->x;
        ty = obj->y;
    } else {
        tx = it.x;
        ty = it.y;
    }
    int dx = tx - p.x, dy = ty - p.y;
    if (std::abs(dx) + std::abs(dy) != 1) {
        finish(it, IntentStatus::Aborted, "not_adjacent");
        return 0;
    }
    if (auto k = turn(it, p, dir_from_vec(dx, dy))) return *k;
    it.pressed = true;
    return keys::A;
}

// -- text and menus -------------------------------------------------------------------------

uint32_t Controller::step_advance_text(Intent& it, const Snapshot& snap) {
    if (snap.menu) {
        finish(it, IntentStatus::Done, "menu");
        return 0;
    }
    if (!it.until_closed && it.pressed && !it.tap_release) {
        finish(it, IntentStatus::Done, "pressed");
        return 0;
    }
    if (it.frames_run > 60 * 60) {
        finish(it, IntentStatus::Aborted, "timeout");
        return 0;
    }
    if (it.until_closed && it.pressed && !snap.text && !snap.script_running) {
        finish(it, IntentStatus::Done, "closed");
        return 0;
    }
    uint32_t k = tap(it, keys::A);
    if (k) it.pressed = true;
    return k;
}

uint32_t Controller::step_choose(Intent& it, const Snapshot& snap) {
    if (it.pressed) {
        if (it.tap_release) return tap(it, 0);   // release the confirming button
        finish(it, IntentStatus::Done, "chosen");
        return 0;
    }
    if (!snap.menu) {
        if (++it.no_menu > MenuStepTimeout) finish(it, IntentStatus::Aborted, "no_menu");
        return 0;
    }
    auto& m = *snap.menu;
    uint32_t k;
    if (it.index < 0) {
        k = tap(it, keys::B);
        if (k) it.pressed = true;
        return k;
    }
    int idx = std::clamp(it.index, m.min, std::max(m.min, m.max));
    if (m.cursor == idx) {
        k = tap(it, keys::A);
        if (k) it.pressed = true;
        return k;
    }
    if (++it.moves > 4 * (m.max - m.min + 2) + MenuStepTimeout) {
        finish(it, IntentStatus::Aborted, "cursor_stuck");
        return 0;
    }
    return tap(it, m.cursor < idx ? keys::Down : keys::Up);
}

uint32_t Controller::step_press(Intent& it) {
    if (it.held < it.frames) {
        it.held++;
        return it.buttons;
    }
    finish(it, IntentStatus::Done);
    return 0;
}

}  // namespace emerald
