// The GBA's own screen as a texture. Shown beside the map, and full-size in SCREEN mode
// (battles, menus, title), which is the fallback until those screens get native versions.
#pragma once

#include <godot_cpp/classes/texture_rect.hpp>

namespace gba3d {

class GameSession;

class GbaScreen : public godot::TextureRect {
    GDCLASS(GbaScreen, godot::TextureRect)

public:
    GameSession* session = nullptr;

    void _ready() override;
    void _process(double delta) override;

protected:
    static void _bind_methods() {}
};

}  // namespace gba3d
