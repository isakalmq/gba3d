#include "state_list.hpp"

#include <godot_cpp/classes/file_access.hpp>
#include <godot_cpp/classes/h_box_container.hpp>
#include <godot_cpp/classes/image.hpp>
#include <godot_cpp/classes/image_texture.hpp>
#include <godot_cpp/classes/scroll_container.hpp>
#include <godot_cpp/classes/texture_rect.hpp>
#include <godot_cpp/classes/time.hpp>
#include <godot_cpp/core/class_db.hpp>

#include "game_session.hpp"

using namespace godot;

namespace gba3d {

namespace {

/// The same sizes as the rest of the debug panel: tall enough for a finger.
constexpr float RowHeight = 40;
constexpr int FontSize = 16;
/// The GBA screen's picture in a row (a third of 240x160), and how much of the list shows.
const Vector2 PictureSize(80, 53);
const Vector2 ListSize(340, 4.5f * 61);

String utf8(const std::string& s) { return String::utf8(s.c_str()); }

Button* button(Node* parent, const char* text, const Callable& pressed) {
    auto* b = memnew(Button);
    b->set_text(text);
    b->set_custom_minimum_size(Vector2(0, RowHeight));
    b->add_theme_font_size_override("font_size", FontSize);
    b->set_focus_mode(Control::FOCUS_NONE);   // arrows and Enter stay the game's
    b->connect("pressed", pressed);
    parent->add_child(b);
    return b;
}

Label* label(Node* parent, const String& text, int size, Color colour = Color(1, 1, 1)) {
    auto* l = memnew(Label);
    l->set_text(text);
    l->add_theme_font_size_override("font_size", size);
    l->add_theme_color_override("font_color", colour);
    l->set_text_overrun_behavior(TextServer::OVERRUN_TRIM_ELLIPSIS);
    l->set_clip_text(true);
    parent->add_child(l);
    return l;
}

/// When a file was written, in local time: "12-26 15:04".
String saved_at(const std::string& path) {
    Time* time = Time::get_singleton();
    int64_t bias = static_cast<int64_t>(time->get_time_zone_from_system()["bias"]) * 60;
    auto written = static_cast<int64_t>(FileAccess::get_modified_time(utf8(path)));
    return time->get_datetime_string_from_unix_time(written + bias, true).substr(5, 11);
}

}  // namespace

void StateList::_bind_methods() {
    ClassDB::bind_method(D_METHOD("_save"), &StateList::save_pressed);
    ClassDB::bind_method(D_METHOD("_load", "i"), &StateList::load_pressed);
    ClassDB::bind_method(D_METHOD("_delete", "i"), &StateList::delete_pressed);
    ClassDB::bind_method(D_METHOD("_back"), &StateList::back);
}

void StateList::_ready() {
    auto* title_row = memnew(HBoxContainer);
    add_child(title_row);
    auto* title = label(title_row, "Savestates", FontSize + 2);
    title->set_h_size_flags(SIZE_EXPAND_FILL);
    button(title_row, "Back", Callable(this, "_back"));

    auto* save_row = memnew(HBoxContainer);
    add_child(save_row);
    name_ = memnew(LineEdit);
    name_->set_custom_minimum_size(Vector2(0, RowHeight));
    name_->set_h_size_flags(SIZE_EXPAND_FILL);
    name_->add_theme_font_size_override("font_size", FontSize);
    name_->set_max_length(40);
    name_->connect("text_submitted", Callable(this, "_save").unbind(1));
    save_row->add_child(name_);
    button(save_row, "Save", Callable(this, "_save"));

    auto* scroll = memnew(ScrollContainer);
    scroll->set_custom_minimum_size(ListSize);
    scroll->set_horizontal_scroll_mode(ScrollContainer::SCROLL_MODE_DISABLED);
    add_child(scroll);
    rows_ = memnew(VBoxContainer);
    rows_->set_h_size_flags(SIZE_EXPAND_FILL);
    scroll->add_child(rows_);

    message_ = label(this, "", FontSize - 2, Color(0.6f, 0.72f, 0.8f));
}

void StateList::refresh() {
    armed_ = -1;
    delete_buttons_.clear();
    for (int i = rows_->get_child_count() - 1; i >= 0; --i) {
        Node* row = rows_->get_child(i);
        rows_->remove_child(row);
        row->queue_free();
    }
    states_ = session->states() ? session->states()->list() : std::vector<SavedState>{};
    if (session->is_open() && session->snapshot().map_loaded)
        name_->set_placeholder(utf8(session->states()->unused_name(StateLibrary::title(session->snapshot().map_name))));
    if (states_.empty()) label(rows_, "No states yet.", FontSize - 2, Color(0.6f, 0.6f, 0.65f));
    for (int i = 0; i < static_cast<int>(states_.size()); ++i) {
        const SavedState& s = states_[i];
        auto* row = memnew(HBoxContainer);
        rows_->add_child(row);
        auto* picture = memnew(TextureRect);
        picture->set_custom_minimum_size(PictureSize);
        picture->set_expand_mode(TextureRect::EXPAND_IGNORE_SIZE);
        picture->set_stretch_mode(TextureRect::STRETCH_KEEP_ASPECT_CENTERED);
        if (!s.picture.empty())
            if (Ref<Image> image = Image::load_from_file(utf8(s.picture)); image.is_valid())
                picture->set_texture(ImageTexture::create_from_image(image));
        row->add_child(picture);

        auto* words = memnew(VBoxContainer);
        words->set_h_size_flags(SIZE_EXPAND_FILL);
        words->set_alignment(ALIGNMENT_CENTER);
        row->add_child(words);
        label(words, utf8(s.name), FontSize);
        String when = s.checkpoint ? String("test checkpoint") : saved_at(s.path);
        label(words, when, FontSize - 3, Color(0.6f, 0.65f, 0.7f));

        button(row, "Load", Callable(this, "_load").bind(i));
        delete_buttons_.push_back(s.checkpoint ? nullptr : button(row, "Delete", Callable(this, "_delete").bind(i)));
    }
}

void StateList::say(const std::string& text) { message_->set_text(utf8(text)); }

std::string StateList::save(const std::string& typed) {
    if (!session->states()) return "the game has not started";
    // a typed name replaces the state of that name; with none, a new one is named after the map
    std::string name = !typed.empty() ? StateLibrary::clean(typed)
                       : session->snapshot().map_loaded
                           ? session->states()->unused_name(StateLibrary::title(session->snapshot().map_name))
                           : session->states()->unused_name("state");
    std::string said = session->save_named_state(name);
    refresh();
    return said;
}

std::string StateList::load(const std::string& name) {
    if (!session->states()) return "the game has not started";
    for (const SavedState& s : session->states()->list())
        if (s.name == name) return session->load_saved_state(s);
    return "no state called " + name;
}

void StateList::save_pressed() {
    std::string typed = name_->get_text().strip_edges().utf8().get_data();
    name_->set_text("");
    name_->release_focus();   // the keys go back to the game
    say(save(typed));
}

void StateList::load_pressed(int i) {
    if (i < 0 || i >= static_cast<int>(states_.size())) return;
    say(session->load_saved_state(states_[i]));
}

void StateList::delete_pressed(int i) {
    if (i < 0 || i >= static_cast<int>(states_.size()) || !delete_buttons_[i]) return;
    if (armed_ != i) {
        // the first tap asks, the second deletes
        if (armed_ >= 0 && delete_buttons_[armed_]) delete_buttons_[armed_]->set_text("Delete");
        armed_ = i;
        delete_buttons_[i]->set_text("Sure?");
        return;
    }
    std::string said = session->delete_saved_state(states_[i]);
    refresh();
    say(said);
}

}  // namespace gba3d
