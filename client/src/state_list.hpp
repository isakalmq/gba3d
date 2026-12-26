// The debug panel's savestate page: a name and a Save button, then every state in the library
// (GameSession::states()) with a picture of the GBA screen, a Load button and, for the ones
// saved here, Delete (tap twice: no dialog, which would stop the game in a browser). Ordinary
// finger-sized buttons, like the rest of the panel, so it works on a phone too.
#pragma once

#include <functional>
#include <vector>

#include <godot_cpp/classes/button.hpp>
#include <godot_cpp/classes/label.hpp>
#include <godot_cpp/classes/line_edit.hpp>
#include <godot_cpp/classes/v_box_container.hpp>

#include "state_library.hpp"

namespace gba3d {

class GameSession;

class StateList : public godot::VBoxContainer {
    GDCLASS(StateList, godot::VBoxContainer)

public:
    GameSession* session = nullptr;
    /// Called by the Back button.
    std::function<void()> on_back;

    /// Read the library again and show it (when the page opens).
    void refresh();
    /// Save under the typed name (or the map's name), load or delete by name; for the script
    /// commands too. They say how it went.
    std::string save(const std::string& name);
    std::string load(const std::string& name);

    void _ready() override;

protected:
    static void _bind_methods();

private:
    void save_pressed();
    void load_pressed(int i);
    void delete_pressed(int i);
    void back() {
        if (on_back) on_back();
    }
    void say(const std::string& text);

    godot::LineEdit* name_ = nullptr;
    godot::VBoxContainer* rows_ = nullptr;
    godot::Label* message_ = nullptr;
    std::vector<SavedState> states_;
    std::vector<godot::Button*> delete_buttons_;
    int armed_ = -1;   // the state whose Delete was tapped once
};

}  // namespace gba3d
