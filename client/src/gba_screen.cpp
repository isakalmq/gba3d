#include "gba_screen.hpp"

#include "game_session.hpp"

using namespace godot;

namespace gba3d {

void GbaScreen::_ready() {
    set_texture_filter(TEXTURE_FILTER_NEAREST);
    set_expand_mode(EXPAND_IGNORE_SIZE);
    set_stretch_mode(STRETCH_KEEP_ASPECT_CENTERED);
    set_mouse_filter(MOUSE_FILTER_IGNORE);
}

void GbaScreen::_process(double) {
    auto tex = session->screen();
    if (tex.is_valid() && get_texture() != tex) set_texture(tex);
}

}  // namespace gba3d
