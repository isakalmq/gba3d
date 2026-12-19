#include "list_menu.hpp"

#include <algorithm>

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
    if (s.mode == Mode::Script && s.menu && s.menu->kind != MenuKind::Start && s.menu->kind != MenuKind::YesNo &&
        !s.menu->items.empty())
        menu_ = s.menu;
    set_visible(menu_.has_value());
    if (!menu_) return;
    update_style();
    queue_redraw();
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
        float left = (menu_->left - 1) / ScreenTilesX,
              right = (ScreenTilesX - menu_->left - menu_->width - 1) / ScreenTilesX;
        x = left <= right ? margin() + std::max(0.f, left) * stage.x
                          : stage.x - margin() - std::max(0.f, right) * stage.x - size.x;
    }
    if (menu_->top >= 0) y += std::max(0.f, (menu_->top - 1) / ScreenTilesY) * stage.y;
    // keep clear of the dialogue box along the bottom
    y = std::clamp(y, 0.f, std::max(0.f, stage.y * 0.7f - size.y));
    box_ = Rect2(x, y, size.x, size.y);
    draw_choices(box_, menu_->items, menu_->cursor - menu_->min);
}

}  // namespace gba3d
