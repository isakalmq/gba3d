#include "rom_launcher.hpp"

#include <algorithm>

#include <godot_cpp/classes/dir_access.hpp>
#include <godot_cpp/classes/file_access.hpp>
#include <godot_cpp/classes/input_event_key.hpp>
#include <godot_cpp/classes/java_script_bridge.hpp>
#include <godot_cpp/classes/marshalls.hpp>
#include <godot_cpp/classes/os.hpp>
#include <godot_cpp/classes/project_settings.hpp>
#include <godot_cpp/classes/viewport.hpp>
#include <godot_cpp/classes/window.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

#include "game_session.hpp"

using namespace godot;

namespace gba3d {

namespace {

const char* RomFile = "user://rom.gba";
const char* SaveFile = "user://rom.sav";
/// The name of the picked ROM file, so a downloaded save can carry the same name.
const char* RomNameFile = "user://rom.name";
/// Written and closed to make Godot write user:// through to IndexedDB.
const char* SyncFile = "user://.sync";

std::string global(const char* path) {
    return ProjectSettings::get_singleton()->globalize_path(path).utf8().get_data();
}

/// Opens a file dialog in the page and hands the chosen file to window.gba3dFilePicked as
/// (kind, name, base64), telling window.gba3dFileStatus how it goes. A page may only open one
/// from a user's click: Godot runs this a moment after the click, inside the browser's grace
/// period. The input is put in the page while it's open: iOS Safari doesn't always report a
/// choice made in an input that isn't in the document.
const char* OpenDialogJs = R"JS(
(function (kind) {
    const status = (text) => { if (window.gba3dFileStatus) window.gba3dFileStatus(text); };
    const input = document.createElement('input');
    input.type = 'file';
    // No accept filter: iOS has no file type for .gba or .sav and greys them out.
    // use_rom and use_save check the file instead.
    input.style.display = 'none';
    document.body.appendChild(input);
    let done = false;
    const picked = function () {
        if (done) return;
        const file = input.files && input.files[0];
        if (!file) return;
        done = true;
        input.remove();
        status('Reading ' + file.name + ' (' + (file.size / 1048576).toFixed(1) + ' MB)...');
        const reader = new FileReader();
        reader.onload = function () {
            const url = reader.result;
            status('Read ' + file.name + ', checking it...');
            // let the status show before the (synchronous) check and store
            setTimeout(() => window.gba3dFilePicked(kind, file.name, url.substring(url.indexOf(',') + 1)), 50);
        };
        reader.onerror = function () { status('Could not read ' + file.name + ': ' + reader.error); };
        reader.readAsDataURL(file);
    };
    input.addEventListener('change', picked);
    input.addEventListener('input', picked);
    input.click();
})
)JS";

bool is_save_name(const String& name) {
    String ext = name.get_extension().to_lower();
    return ext == "sav" || ext == "srm";
}

/// Whether `size` is a GBA battery save's: the cartridge's EEPROM, SRAM or flash size,
/// optionally with the 16 bytes of real-time clock that mGBA appends.
bool plausible_save_size(int64_t size) {
    if (size % 1024 == 16) size -= 16;
    return size == 512 || size == 8192 || size == 32768 || size == 65536 || size == 131072;
}

/// Writes a file through Godot's FileAccess, which (in a browser) also stores it in IndexedDB.
bool write_file(const char* path, const PackedByteArray& bytes) {
    Ref<FileAccess> f = FileAccess::open(path, FileAccess::WRITE);
    if (f.is_null()) return false;
    f->store_buffer(bytes);
    f->close();
    return true;
}

}  // namespace

std::string RomLauncher::rom_path() { return global(RomFile); }
std::string RomLauncher::save_path() { return global(SaveFile); }

void RomLauncher::_bind_methods() {
    ClassDB::bind_method(D_METHOD("_open_dialog"), &RomLauncher::open_dialog);
    ClassDB::bind_method(D_METHOD("_open_save_dialog"), &RomLauncher::open_save_dialog);
    ClassDB::bind_method(D_METHOD("_download_save"), &RomLauncher::download_save);
    ClassDB::bind_method(D_METHOD("_continue_saved"), &RomLauncher::continue_saved);
    ClassDB::bind_method(D_METHOD("_on_js_file", "args"), &RomLauncher::on_js_file);
    ClassDB::bind_method(D_METHOD("_on_js_status", "args"), &RomLauncher::on_js_status);
    ClassDB::bind_method(D_METHOD("_on_files_dropped", "files"), &RomLauncher::on_files_dropped);
    ClassDB::bind_method(D_METHOD("_on_file_selected", "path"), &RomLauncher::on_file_selected);
    ClassDB::bind_method(D_METHOD("_on_save_selected", "path"), &RomLauncher::on_save_selected);
    ClassDB::bind_method(D_METHOD("_on_export_selected", "path"), &RomLauncher::on_export_selected);
}

void RomLauncher::_ready() {
    web_ = OS::get_singleton()->has_feature("web");
    // narrower on a phone held upright
    set_custom_minimum_size(Vector2(std::min(520.f, get_viewport()->get_visible_rect().size.x - 32), 0));
    set_h_grow_direction(GROW_DIRECTION_BOTH);
    set_v_grow_direction(GROW_DIRECTION_BOTH);
    set_anchors_and_offsets_preset(PRESET_CENTER);

    auto* title = memnew(Label);
    title->set_text("gba3d");
    title->set_horizontal_alignment(HORIZONTAL_ALIGNMENT_CENTER);
    title->add_theme_font_size_override("font_size", 40);
    add_child(title);
    auto* info = memnew(Label);
    info->set_text(String::utf8(web_ ? "Choose your own Pokémon Emerald (US) ROM, or drop it on this page.\n"
                                       "It stays in this browser, with your save; it is never uploaded."
                                     : "Choose your own Pokémon Emerald (US) ROM, or drop it on this window.\n"
                                       "A copy is kept with your save, so next time you can continue."));
    info->set_horizontal_alignment(HORIZONTAL_ALIGNMENT_CENTER);
    info->set_autowrap_mode(TextServer::AUTOWRAP_WORD_SMART);
    add_child(info);
    auto* open = memnew(Button);
    open->set_text(String::utf8("Open ROM…"));
    open->connect("pressed", Callable(this, "_open_dialog"));
    add_child(open);
    continue_ = memnew(Button);
    continue_->set_text("Continue with the ROM from last time");
    continue_->set_visible(FileAccess::file_exists(RomFile));
    continue_->connect("pressed", Callable(this, "_continue_saved"));
    add_child(continue_);
    auto* load_save = memnew(Button);
    load_save->set_text(String::utf8("Load a save file… (optional)"));
    load_save->set_tooltip_text("A battery save (.sav) to play from, instead of the one kept from last time.");
    load_save->connect("pressed", Callable(this, "_open_save_dialog"));
    add_child(load_save);
    download_ = memnew(Button);
    download_->set_text(String::utf8(web_ ? "Download your save" : "Export your save…"));
    download_->set_visible(FileAccess::file_exists(SaveFile));
    download_->connect("pressed", Callable(this, "_download_save"));
    add_child(download_);
    status_ = memnew(Label);
    status_->set_horizontal_alignment(HORIZONTAL_ALIGNMENT_CENTER);
    status_->set_autowrap_mode(TextServer::AUTOWRAP_WORD_SMART);
    add_child(status_);

    get_window()->connect("files_dropped", Callable(this, "_on_files_dropped"));
    if (web_) {
        auto* js = JavaScriptBridge::get_singleton();
        js_callback_ = js->create_callback(Callable(this, "_on_js_file"));
        Ref<JavaScriptObject> window = js->get_interface("window");
        js_status_ = js->create_callback(Callable(this, "_on_js_status"));
        if (window.is_valid()) {
            window->set("gba3dFilePicked", js_callback_);
            window->set("gba3dFileStatus", js_status_);
        }
    } else {
        dialog_ = memnew(FileDialog);
        dialog_->set_file_mode(FileDialog::FILE_MODE_OPEN_FILE);
        dialog_->set_access(FileDialog::ACCESS_FILESYSTEM);
        dialog_->set_use_native_dialog(true);
        dialog_->set_title("Open ROM");
        dialog_->add_filter("*.gba, *.agb, *.bin", "GBA ROM");
        dialog_->connect("file_selected", Callable(this, "_on_file_selected"));
        add_child(dialog_);
        save_dialog_ = memnew(FileDialog);
        save_dialog_->set_file_mode(FileDialog::FILE_MODE_OPEN_FILE);
        save_dialog_->set_access(FileDialog::ACCESS_FILESYSTEM);
        save_dialog_->set_use_native_dialog(true);
        save_dialog_->set_title("Load a save file");
        save_dialog_->add_filter("*.sav, *.srm", "Battery save");
        save_dialog_->connect("file_selected", Callable(this, "_on_save_selected"));
        add_child(save_dialog_);
        export_dialog_ = memnew(FileDialog);
        export_dialog_->set_file_mode(FileDialog::FILE_MODE_SAVE_FILE);
        export_dialog_->set_access(FileDialog::ACCESS_FILESYSTEM);
        export_dialog_->set_use_native_dialog(true);
        export_dialog_->set_title("Export your save");
        export_dialog_->add_filter("*.sav", "Battery save");
        export_dialog_->connect("file_selected", Callable(this, "_on_export_selected"));
        add_child(export_dialog_);
    }
    set_process(false);
    // F6 downloads the save while playing, after the launcher has hidden.
    set_process_unhandled_input(true);
}

void RomLauncher::pick_in_page(const char* kind) {
    std::string call = std::string(OpenDialogJs) + "('" + kind + "');";
    JavaScriptBridge::get_singleton()->eval(String::utf8(call.c_str()));
}

void RomLauncher::open_dialog() {
    if (dialog_)
        dialog_->popup_file_dialog();
    else
        pick_in_page("rom");
}

void RomLauncher::open_save_dialog() {
    if (save_dialog_)
        save_dialog_->popup_file_dialog();
    else
        pick_in_page("save");
}

void RomLauncher::on_file_selected(const String& path) {
    use_rom(FileAccess::get_file_as_bytes(path), path.get_file());
}

void RomLauncher::on_save_selected(const String& path) {
    use_save(FileAccess::get_file_as_bytes(path), path.get_file());
}

void RomLauncher::continue_saved() { start(); }

void RomLauncher::on_js_status(const Array& args) {
    if (args.size() < 1 || started_) return;
    String text = args[0];
    status_->set_text(text);
    UtilityFunctions::print(text);
}

void RomLauncher::on_js_file(const Array& args) {
    if (args.size() < 3) return;
    PackedByteArray bytes = Marshalls::get_singleton()->base64_to_raw(args[2]);
    if (String(args[0]) == "save")
        use_save(bytes, args[1]);
    else
        use_rom(bytes, args[1]);
}

void RomLauncher::on_files_dropped(const PackedStringArray& files) {
    if (started_) return;
    // A save and a ROM may be dropped together: take the save first, so the ROM starts with it.
    String rom;
    for (const String& file : files) {
        if (is_save_name(file))
            use_save(FileAccess::get_file_as_bytes(file), file.get_file());
        else if (rom.is_empty())
            rom = file;
    }
    if (!rom.is_empty()) use_rom(FileAccess::get_file_as_bytes(rom), rom.get_file());
}

void RomLauncher::use_save(const PackedByteArray& bytes, const String& name) {
    if (started_) return;
    std::string file = name.utf8().get_data();
    if (!plausible_save_size(bytes.size())) {
        status_->set_text(String::utf8(("\"" + file + "\" is not a GBA save file (" + std::to_string(bytes.size()) +
                                        " bytes).")
                                           .c_str()));
        return;
    }
    pending_save_ = bytes;
    std::string text = "The game will start from the save \"" + file + "\".";
    if (FileAccess::file_exists(SaveFile))
        text += web_ ? " It replaces the save kept in this browser: download that one first to keep it."
                     : " It replaces the save kept from last time: export that one first to keep it.";
    text += FileAccess::file_exists(RomFile) ? " Now open the ROM, or continue with the one from last time."
                                             : " Now open the ROM.";
    status_->set_text(String::utf8(text.c_str()));
}

String RomLauncher::save_download_name() const {
    String rom = FileAccess::file_exists(RomNameFile) ? FileAccess::get_file_as_string(RomNameFile).strip_edges() : "";
    return (rom.is_empty() ? String("game") : rom.get_basename()) + ".sav";
}

void RomLauncher::download_save() {
    if (!FileAccess::file_exists(SaveFile)) {
        if (!started_) status_->set_text("There is no save yet.");
        return;
    }
    if (export_dialog_) {
        export_dialog_->set_current_file(save_download_name());
        export_dialog_->popup_file_dialog();
        return;
    }
    JavaScriptBridge::get_singleton()->download_buffer(FileAccess::get_file_as_bytes(SaveFile), save_download_name());
}

void RomLauncher::on_export_selected(const String& path) {
    std::error_code ec;
    std::filesystem::copy_file(save_path(), std::filesystem::path(path.utf8().get_data()),
                               std::filesystem::copy_options::overwrite_existing, ec);
    if (!started_) status_->set_text(ec ? "Could not export the save." : "Save exported.");
}

void RomLauncher::_unhandled_input(const Ref<InputEvent>& event) {
    Ref<InputEventKey> k = event;
    if (!started_ || k.is_null() || !k->is_pressed() || k->is_echo() || k->get_physical_keycode() != KEY_F6) return;
    download_save();
    get_viewport()->set_input_as_handled();
}

void RomLauncher::use_rom(const PackedByteArray& bytes, const String& name) {
    if (started_) return;
    // The cartridge header's game code (0xAC, 4 bytes) is the same place on every GBA ROM.
    // Checked here so the player hears before the game starts (the host would refuse it too).
    const std::string& want = GameSession::game_data().game_code;
    std::string code = bytes.size() >= 0xB0 ? std::string(reinterpret_cast<const char*>(bytes.ptr()) + 0xAC, 4) : "";
    if (code != want) {
        status_->set_text(String::utf8(("\"" + std::string(name.utf8().get_data()) + "\" is not the right ROM: its game code is '" +
                                        code + "', this needs " + want + ".")
                                           .c_str()));
        return;
    }
    // A different ROM than last time starts without the old one's save.
    PackedByteArray old = FileAccess::file_exists(RomFile) ? FileAccess::get_file_as_bytes(RomFile) : PackedByteArray();
    if (old != bytes) {
        if (!write_file(RomFile, bytes)) {
            status_->set_text(web_ ? "Could not store the ROM in this browser." : "Could not store a copy of the ROM.");
            return;
        }
        if (FileAccess::file_exists(SaveFile)) DirAccess::remove_absolute(SaveFile);
    }
    Ref<FileAccess> f = FileAccess::open(RomNameFile, FileAccess::WRITE);
    if (f.is_valid()) {
        f->store_string(name);
        f->close();
    }
    start();
}

void RomLauncher::start() {
    if (started_) return;
    if (!pending_save_.is_empty() && !write_file(SaveFile, pending_save_)) {
        status_->set_text("Could not store the save file.");
        return;
    }
    started_ = true;
    UtilityFunctions::print("starting the game from ", String::utf8(rom_path().c_str()));
    set_visible(false);
    std::error_code ec;
    save_time_ = std::filesystem::last_write_time(save_path(), ec);
    set_process(web_);  // only a browser needs its storage flushed
    if (on_ready) on_ready();
}

void RomLauncher::_process(double delta) {
    // The emulator writes the battery save a few frames after the game saves.
    since_check_ += delta;
    if (since_check_ < 1.0) return;
    since_check_ = 0;
    std::error_code ec;
    auto t = std::filesystem::last_write_time(save_path(), ec);
    if (ec || t == save_time_) return;
    save_time_ = t;
    Ref<FileAccess> f = FileAccess::open(SyncFile, FileAccess::WRITE);
    if (f.is_valid()) f->close();
    UtilityFunctions::print("save written; browser storage synced");
}

}  // namespace gba3d
