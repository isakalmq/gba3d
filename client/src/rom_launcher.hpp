// The start screen when no --rom is given: in a browser (docs/web.md) and in a desktop release
// (docs/ci.md). The ROM is never shipped, so the player picks their own ROM file (a file
// dialog, or drag and drop onto the window). A copy is kept in user:// (in a browser, its
// IndexedDB storage) with its battery save, so the next start can continue without picking
// again. The player may also bring a battery save (.sav) from another emulator or an earlier
// browser, and download the save again, from this screen or with F6 while playing.
//
// In a browser, Godot writes user:// through to IndexedDB only when its own FileAccess closes
// a file it wrote; the emulator writes the save with plain file calls, so this node stays
// alive after the start and flushes the storage whenever the save file changes.
#pragma once

#include <filesystem>
#include <functional>
#include <string>

#include <godot_cpp/classes/button.hpp>
#include <godot_cpp/classes/file_dialog.hpp>
#include <godot_cpp/classes/input_event.hpp>
#include <godot_cpp/classes/java_script_object.hpp>
#include <godot_cpp/classes/label.hpp>
#include <godot_cpp/classes/v_box_container.hpp>
#include <godot_cpp/variant/packed_byte_array.hpp>
#include <godot_cpp/variant/packed_string_array.hpp>

#include "persistence.hpp"

namespace gba3d {

class RomLauncher : public godot::VBoxContainer {
    GDCLASS(RomLauncher, godot::VBoxContainer)

public:
    /// In a browser, make Godot write user:// through to the page's storage (IndexedDB) after
    /// a file there was written outside Godot's FileAccess. Does nothing elsewhere.
    static void sync_storage();

    void _ready() override;
    void _process(double delta) override;
    void _unhandled_input(const godot::Ref<godot::InputEvent>& event) override;

    /// Called once the ROM is in place; then the launcher hides and only flushes saves.
    std::function<std::string(const RomSlots&)> on_ready;

protected:
    static void _bind_methods();

private:
    void add_logo();
    void open_dialog();
    void open_save_dialog();
    void download_save();
    void continue_saved();
    void pick_in_page(const char* kind);
    void on_js_file(const godot::Array& args);
    void on_js_status(const godot::Array& args);
    void on_files_dropped(const godot::PackedStringArray& files);
    void on_file_selected(const godot::String& path);
    void on_save_selected(const godot::String& path);
    void on_export_selected(const godot::String& path);
    void use_rom(const godot::PackedByteArray& bytes, const godot::String& name);
    bool use_save(const godot::PackedByteArray& bytes, const godot::String& name);
    godot::String save_download_name() const;
    void start(const godot::PackedByteArray& rom = {}, const godot::String& name = {});
    void launch(const RomSlots& candidate);
    void show_recovery(const RomSlots& candidate);
    void recover(bool imported);
    void cancel_import();
    void show_error(const godot::String& message);
    RomSlots slots_, recovery_;
    godot::Button* recover_buttons_[2]{};
    godot::Button* cancel_ = nullptr;

    godot::Label* status_ = nullptr;
    godot::Button* continue_ = nullptr;
    godot::Button* download_ = nullptr;
    // On desktop; a browser uses the page's own file input and downloads.
    godot::FileDialog* dialog_ = nullptr;
    godot::FileDialog* save_dialog_ = nullptr;
    godot::FileDialog* export_dialog_ = nullptr;
    godot::PackedByteArray pending_save_;
    godot::Ref<godot::JavaScriptObject> js_callback_, js_status_;
    bool web_ = false;
    bool started_ = false;
    double since_check_ = 0;
    std::filesystem::file_time_type save_time_{};
};

}  // namespace gba3d
