// The browser build's start screen and save storage (docs/web.md). A web page can't be given
// a ROM path, and the ROM is never shipped, so the player picks their own ROM file (a file
// dialog, or drag and drop onto the page). It is kept in the browser's storage (user://,
// IndexedDB) with its battery save, so the next visit can continue without picking again.
//
// Godot writes user:// through to IndexedDB only when its own FileAccess closes a file it
// wrote; the emulator writes the save with plain file calls, so this node stays alive after
// the start and flushes the storage whenever the save file changes.
#pragma once

#include <filesystem>
#include <functional>
#include <string>

#include <godot_cpp/classes/button.hpp>
#include <godot_cpp/classes/java_script_object.hpp>
#include <godot_cpp/classes/label.hpp>
#include <godot_cpp/classes/v_box_container.hpp>
#include <godot_cpp/variant/packed_byte_array.hpp>
#include <godot_cpp/variant/packed_string_array.hpp>

namespace gba3d {

class WebLauncher : public godot::VBoxContainer {
    GDCLASS(WebLauncher, godot::VBoxContainer)

public:
    /// Where the picked ROM and its battery save live (in the emulator's file system).
    static std::string rom_path();
    static std::string save_path();

    void _ready() override;
    void _process(double delta) override;

    /// Called once the ROM is in place; then the launcher hides and only flushes saves.
    std::function<void()> on_ready;

protected:
    static void _bind_methods();

private:
    void open_dialog();
    void continue_saved();
    void on_js_file(const godot::Array& args);
    void on_files_dropped(const godot::PackedStringArray& files);
    void use_rom(const godot::PackedByteArray& bytes, const godot::String& name);
    void start();

    godot::Label* status_ = nullptr;
    godot::Button* continue_ = nullptr;
    godot::Ref<godot::JavaScriptObject> js_callback_;
    bool started_ = false;
    double since_check_ = 0;
    std::filesystem::file_time_type save_time_{};
};

}  // namespace gba3d
