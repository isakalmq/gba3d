#include "list_menu.hpp"

#include <algorithm>

#include <godot_cpp/classes/input_event_mouse_button.hpp>

#include "game_session.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {
// the GBA screen in 8-pixel tiles
constexpr float ScreenTilesX = 30, ScreenTilesY = 20;
}  // namespace

void ListMenu::_process(double) {
    const Snapshot& s = session->snapshot();
    menu_.reset();
    if (s.mode == Mode::Script && s.menu && s.menu->kind != "start" && s.menu->kind != "yesno" && !s.menu->items.empty())
        menu_ = s.menu;
    set_visible(menu_.has_value());
    if (!menu_) return;
    update_style();
    queue_redraw();
}

bool ListMenu::_has_point(const Vector2& point) const { return is_visible() && box_.has_point(point); }

void ListMenu::_gui_input(const Ref<InputEvent>& event) {
    Ref<InputEventMouseButton> mb = event;
    if (!menu_ || mb.is_null() || !mb->is_pressed() || mb->get_button_index() != MOUSE_BUTTON_LEFT) return;
    session->submit(emerald::Intent::choose(menu_->min + choice_at(box_, mb->get_position(), static_cast<int>(menu_->items.size()))));
    accept_event();
}

void ListMenu::_draw() {
    if (!menu_) return;
    measure();
    Vector2 size = choice_box_size(menu_->items);
    Vector2 stage = get_size();
    // where the game put the window: against the edge it is nearer to, moved in as far (less
    // the frame's tile) as the GBA screen has it; unknown windows go top left
    float x = margin(), y = margin() * 0.8f;
    if (menu_->left >= 0) {
        float left = (menu_->left - 1) / ScreenTilesX, right = (ScreenTilesX - menu_->left - menu_->width - 1) / ScreenTilesX;
        x = left <= right ? margin() + std::max(0.f, left) * stage.x : stage.x - margin() - std::max(0.f, right) * stage.x - size.x;
    }
    if (menu_->top >= 0) y += std::max(0.f, (menu_->top - 1) / ScreenTilesY) * stage.y;
    // keep clear of the dialogue box along the bottom
    y = std::clamp(y, 0.f, std::max(0.f, stage.y * 0.7f - size.y));
    box_ = Rect2(x, y, size.x, size.y);
    draw_choices(box_, menu_->items, menu_->cursor - menu_->min);
}

}  // namespace gba3d
