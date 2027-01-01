// Plays a script of input and view changes (--intents; tests and screenshots): commands with ";"
// between them, one after the other. docs/godot-client.md lists them.
#pragma once

#include <deque>
#include <functional>
#include <memory>
#include <string>

#include "controller.hpp"

namespace gba3d {

class DebugPanel;
class GameSession;

class ScriptRunner {
public:
    GameSession* session = nullptr;
    DebugPanel* debug_panel = nullptr;
    std::function<void(bool use3d)> set_view;

    void add(const std::string& script);
    /// A frame of the script; empty, or what was wrong with its command.
    std::string step();

private:
    /// What follows a command's name.
    struct Arguments {
        std::string text;
        std::vector<int> numbers;   // empty unless all of it is numbers
    };
    /// Runs a command: whether its arguments were right, or (Failed) `error_` says what went wrong.
    enum class Result { Done, Bad, Failed };
    using Command = Result (ScriptRunner::*)(const Arguments&);
    static Command command(const std::string& name);

    Result hold(const Arguments& a);
    Result press(const Arguments& a);
    Result face(const Arguments& a);
    Result interact(const Arguments& a);
    Result text(const Arguments& a);
    Result choose(const Arguments& a);
    Result wait(const Arguments& a);
    Result view3d(const Arguments& a);
    Result view2d(const Arguments& a);
    Result toggle_panel(const Arguments& a);
    Result pick(const Arguments& a);
    Result layer(const Arguments& a);
    Result weather(const Arguments& a);
    Result save_state(const Arguments& a);
    Result load_state(const Arguments& a);
    Result open_states(const Arguments& a);

    Result submit(emerald::Intent intent);
    Result said(const std::string& message, const char* success);

    std::deque<std::string> commands_;
    std::shared_ptr<emerald::Intent> intent_;
    int wait_ = 0, hold_ = 0;
    std::string error_;
};

}  // namespace gba3d
