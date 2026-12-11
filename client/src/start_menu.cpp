#include "start_menu.hpp"

#include <algorithm>

#include <godot_cpp/classes/input_event_mouse_button.hpp>

#include "game_session.hpp"
#include "intents.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

void StartMenu::_process(double) {
    const Snapshot& s = session->snapshot();
    // also while the field fades back in with the menu on it (TRANSITION): the fade overlay is
    // drawn over this, so the menu fades in with the world as on the GBA
    menu_.reset();
    if ((s.mode == Mode::Menu || s.mode == Mode::Transition) && s.menu && s.menu->kind == "start" && !s.menu->items.empty())
        menu_ = s.menu;
    set_visible(menu_.has_value());
    if (!menu_) return;
    update_style();
    queue_redraw();
}

bool StartMenu::_has_point(const Vector2& point) const {
    return is_visible() && session->snapshot().mode == Mode::Menu && box_.has_point(point);
}

void StartMenu::_gui_input(const Ref<InputEvent>& event) {
    Ref<InputEventMouseButton> mb = event;
    if (!menu_ || mb.is_null() || !mb->is_pressed() || mb->get_button_index() != MOUSE_BUTTON_LEFT) return;
    session->submit(emerald::Intent::choose(menu_->min + choice_at(box_, mb->get_position(), static_cast<int>(menu_->items.size()))));
    accept_event();
}

void StartMenu::_draw() {
    if (!menu_) return;
    measure();
    Vector2 size = choice_box_size(menu_->items);
    size.x = std::max(size.x, font_size_ * 6.5f);   // a steady width, whatever the player's name
    box_ = Rect2(get_size().x - margin() - size.x, margin() * 0.8f, size.x, size.y);
    draw_choices(box_, menu_->items, menu_->cursor - menu_->min);
}

}  // namespace gba3d
