#include "field_move_banner.hpp"

#include <algorithm>

#include <godot_cpp/classes/image_texture.hpp>

#include "game_session.hpp"
#include "gba_video.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {
constexpr float GbaWidth = emerald::gba::Width,
                GbaHeight = emerald::gba::Height;   // the coordinates FieldMoveBanner is in
}

void FieldMoveBanner::_ready() {
    set_anchors_preset(PRESET_FULL_RECT);
    set_mouse_filter(MOUSE_FILTER_IGNORE);
}

void FieldMoveBanner::_process(double) {
    const Snapshot& s = session->snapshot();
    banner_.reset();
    if (s.mode != Mode::Screen && s.field_move_banner) banner_ = s.field_move_banner;
    set_visible(banner_.has_value());
    if (banner_) queue_redraw();
}

void FieldMoveBanner::_draw() {
    if (!banner_) return;
    Ref<ImageTexture> screen = session->screen();
    if (screen.is_null()) return;
    // the GBA screen scaled to the stage's height and centred: the band keeps its place and
    // shape, and the Pokémon its proportions
    Vector2 size = get_size();
    float k = size.y / GbaHeight;
    float x0 = (size.x - GbaWidth * k) / 2;
    const auto& b = *banner_;
    Rect2 src(b.left, b.top, b.right - b.left, b.bottom - b.top);
    float top = b.top * k, height = (b.bottom - b.top) * k;
    float left = x0 + b.left * k, right = x0 + b.right * k;
    draw_texture_rect_region(screen, Rect2(left, top, right - left, height), src);
    // a banner reaching the GBA screen's edge goes on to the stage's: its edge column, stretched
    if (b.left == 0 && left > 0)
        draw_texture_rect_region(screen, Rect2(0, top, left, height), Rect2(0, b.top, 1, src.size.y));
    if (b.right >= GbaWidth && right < size.x)
        draw_texture_rect_region(screen, Rect2(right, top, size.x - right, height),
                                 Rect2(GbaWidth - 1, b.top, 1, src.size.y));
}

}  // namespace gba3d
