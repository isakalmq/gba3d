// The GBA's own screen as a texture. Shown beside the map, and full-size in SCREEN mode
// (battles, menus, title), which is the fallback until those screens get native versions.
//
// Over it, for the debug mode (GameSession::debug), GbaTileOverlay draws the metatile grid the
// game's camera puts on the field and picks the tile a tap or click lands on for the tile
// inspector.
#pragma once

#include <optional>
#include <utility>

#include <godot_cpp/classes/control.hpp>
#include <godot_cpp/classes/input_event.hpp>
#include <godot_cpp/classes/texture_rect.hpp>

namespace gba3d {

class GameSession;
class GbaTileOverlay;

class GbaScreen : public godot::TextureRect {
    GDCLASS(GbaScreen, godot::TextureRect)

public:
    GameSession* session = nullptr;

    void _ready() override;
    void _process(double delta) override;

protected:
    static void _bind_methods() {}

private:
    GbaTileOverlay* overlay_ = nullptr;
};

class GbaTileOverlay : public godot::Control {
    GDCLASS(GbaTileOverlay, godot::Control)

public:
    GameSession* session = nullptr;

    void _ready() override;
    void _process(double delta) override;
    void _draw() override;
    void _gui_input(const godot::Ref<godot::InputEvent>& event) override;

protected:
    static void _bind_methods() {}

private:
    /// Where the GBA's 240x160 picture lies in the control (kept to its shape, centred).
    godot::Rect2 picture() const;
    /// Where the field's tile (0, 0) lies on the GBA's screen, in its pixels: the game's
    /// camera keeps the player's tile at (112, 72) (field_camera.c: the map is drawn 8 pixels
    /// up). Nothing off the field (no player: battles, menus).
    std::optional<godot::Vector2> tile_origin() const;
    bool field_shown() const;
    /// The tile layer's colours (GameSession::debug.layer) over the field's tiles.
    void draw_layer(godot::Vector2 origin, godot::Rect2 picture);
};

}  // namespace gba3d
