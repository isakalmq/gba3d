#include "script_runner.hpp"

#include <godot_cpp/variant/utility_functions.hpp>

#include "command_line.hpp"
#include "debug_panel.hpp"
#include "game_session.hpp"
#include "intents.hpp"

using namespace godot;
using emerald::Intent;

namespace gba3d {

namespace {

/// "up+b": nothing if one of them isn't a button.
std::optional<uint32_t> button_set(const std::string& names) {
    uint32_t k = 0;
    for (const auto& b : split(names, '+')) {
        const uint32_t bit = buttons::from_name(trim(b));
        if (!bit) return std::nullopt;
        k |= bit;
    }
    return k;
}

/// "right,40": buttons, and for how many frames.
struct Hold {
    uint32_t buttons = 0;
    std::optional<int> frames;
};
std::optional<Hold> parse_hold(const std::string& text) {
    const auto parts = split(text, ',');
    const auto k = button_set(parts[0]);
    if (!k || parts.size() > 2) return std::nullopt;
    if (parts.size() == 1) return Hold{*k, std::nullopt};
    const auto frames = parse_number<int>(parts[1]);
    return frames ? std::optional(Hold{*k, *frames}) : std::nullopt;
}

}  // namespace

ScriptRunner::Command ScriptRunner::command(const std::string& name) {
    using S = ScriptRunner;
    static const std::map<std::string, Command> commands = {
        {"hold", &S::hold},
        {"press", &S::press},
        {"face", &S::face},
        {"interact", &S::interact},
        {"text", &S::text},
        {"choose", &S::choose},
        {"wait", &S::wait},
        {"view3d", &S::view3d},
        {"view2d", &S::view2d},
        {"debug-panel", &S::toggle_panel},
        {"pick", &S::pick},
        {"layer", &S::layer},
        {"weather", &S::weather},
        {"state-save", &S::save_state},
        {"state-load", &S::load_state},
        {"states", &S::open_states},
    };
    const auto it = commands.find(name);
    return it == commands.end() ? nullptr : it->second;
}

void ScriptRunner::add(const std::string& script) {
    for (auto& command : items(script, ';')) commands_.push_back(std::move(command));
}

std::string ScriptRunner::step() {
    if (hold_ > 0 && --hold_ == 0) session->input.script = 0;
    if (wait_ > 0) return wait_--, "";
    if (intent_ && !intent_->finished()) return "";
    if (intent_) {
        UtilityFunctions::print(String::utf8(("[script] " + intents::describe(*intent_)).c_str()));
        intent_.reset();
    }
    if (commands_.empty()) return "";
    const std::string line = commands_.front();
    commands_.pop_front();
    const auto colon = line.find(':');
    const Command run = command(line.substr(0, colon));
    if (!run) return "unknown script command " + line;
    Arguments a;
    if (colon != std::string::npos) a.text = trim(line.substr(colon + 1));
    a.numbers = parse_numbers<int>(a.text).value_or(std::vector<int>{});
    switch ((this->*run)(a)) {
        case Result::Done: return "";
        case Result::Bad: return "bad script command " + line;
        case Result::Failed: return error_;
    }
    return "";
}

ScriptRunner::Result ScriptRunner::submit(Intent intent) {
    intent_ = session->submit(std::move(intent));
    return Result::Done;
}

/// hold:right,40  hold:up+b,24  raw input, like the keyboard
ScriptRunner::Result ScriptRunner::hold(const Arguments& a) {
    const auto h = parse_hold(a.text);
    if (!h || !h->frames) return Result::Bad;
    session->input.script = h->buttons;
    hold_ = wait_ = *h->frames;
    return Result::Done;
}

/// press:l  press:a+r,4  the same as an intent
ScriptRunner::Result ScriptRunner::press(const Arguments& a) {
    const auto h = parse_hold(a.text);
    return h ? submit(Intent::press(h->buttons, h->frames.value_or(1))) : Result::Bad;
}

/// face:up|down|left|right  turn without walking
ScriptRunner::Result ScriptRunner::face(const Arguments& a) {
    using emerald::Dir;
    for (auto [name, dir] :
         {std::pair{"up", Dir::North}, {"down", Dir::South}, {"left", Dir::West}, {"right", Dir::East}})
        if (a.text == name) return submit(Intent::face(dir));
    return Result::Bad;
}

/// interact:ID  interact:X,Y
ScriptRunner::Result ScriptRunner::interact(const Arguments& a) {
    if (a.numbers.empty()) return Result::Bad;
    return submit(a.numbers.size() == 1 ? Intent::interact(a.numbers[0])
                                        : Intent::interact_at(a.numbers[0], a.numbers[1]));
}

ScriptRunner::Result ScriptRunner::text(const Arguments&) { return submit(Intent::advance_text(true)); }

ScriptRunner::Result ScriptRunner::choose(const Arguments& a) {
    return a.numbers.empty() ? Result::Bad : submit(Intent::choose(a.numbers[0]));
}

ScriptRunner::Result ScriptRunner::wait(const Arguments& a) {
    if (a.numbers.empty()) return Result::Bad;
    wait_ = a.numbers[0];
    return Result::Done;
}

ScriptRunner::Result ScriptRunner::view3d(const Arguments&) { return set_view(true), Result::Done; }
ScriptRunner::Result ScriptRunner::view2d(const Arguments&) { return set_view(false), Result::Done; }

ScriptRunner::Result ScriptRunner::toggle_panel(const Arguments&) {
    return debug_panel->open(!debug_panel->is_open()), Result::Done;
}

/// pick:X,Y  the tile the inspector shows (it turns the inspector on)
ScriptRunner::Result ScriptRunner::pick(const Arguments& a) {
    if (a.numbers.size() != 2) return Result::Bad;
    session->debug.inspector = true;
    session->debug.picked = std::pair{a.numbers[0], a.numbers[1]};
    return Result::Done;
}

/// layer:NAME  the debug mode's tile layer, by its name in the panel ("height", "tile class")
ScriptRunner::Result ScriptRunner::layer(const Arguments& a) {
    for (int i = 0; i < TileLayerCount; i++)
        if (a.text == layer_name(static_cast<TileLayer>(i)))
            return session->debug.layer = static_cast<TileLayer>(i), Result::Done;
    return Result::Bad;
}

/// weather:NAME  the weather the 3D view shows instead of the game's ("rain", "drought"); "game": its own
ScriptRunner::Result ScriptRunner::weather(const Arguments& a) {
    if (a.text == "game") return session->debug.weather.reset(), Result::Done;
    for (auto kind : DebugWeathers)
        if (a.text == name_of(kind)) return session->debug.weather = kind, Result::Done;
    return Result::Bad;
}

/// Prints what a savestate command said, and stops the script unless it says it worked.
ScriptRunner::Result ScriptRunner::said(const std::string& message, const char* success) {
    UtilityFunctions::print(String::utf8(message.c_str()));
    error_ = message;
    return message.starts_with(success) ? Result::Done : Result::Failed;
}

/// state-save:NAME  state-load:NAME  a named state in the debug panel's list (a test checkpoint
/// loads by its name too)
ScriptRunner::Result ScriptRunner::save_state(const Arguments& a) {
    return said(debug_panel->states->save(a.text), "saved");
}
ScriptRunner::Result ScriptRunner::load_state(const Arguments& a) {
    return said(debug_panel->states->load(a.text), "loaded");
}

/// states  the debug panel open at its savestate list
ScriptRunner::Result ScriptRunner::open_states(const Arguments&) {
    debug_panel->open(true);
    debug_panel->open_states();
    return Result::Done;
}

}  // namespace gba3d
