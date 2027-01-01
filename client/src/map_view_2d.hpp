// The simple 2D view: a top-down mirror of the overworld drawn from the snapshot and the
// map grid (no game graphics). It's a Control, so the same node works full-size or as a
// minimap on top of the 3D view.
#pragma once

#include <godot_cpp/classes/control.hpp>
#include <godot_cpp/classes/input_event.hpp>

#include "controller.hpp"
#include "debug_options.hpp"
#include "map_grid.hpp"
#include "presentation.hpp"

namespace gba3d {

class GameSession;

class MapView2D : public godot::Control {
    GDCLASS(MapView2D, godot::Control)

public:
    GameSession* session = nullptr;
    /// Tiles shown across the shorter side of the control.
    int tiles_across = 25;

    static godot::Color tile_color(const emerald::MapGrid& grid, int x, int y, const emerald::Data& d);

    void _ready() override;
    void _process(double delta) override;
    void _draw() override;
    /// A tap or click picks the tile under it for the tile inspector (when it is on).
    void _gui_input(const godot::Ref<godot::InputEvent>& event) override;

protected:
    static void _bind_methods() {}

private:
    void each_shown(auto f) const;
    void draw_tiles(const emerald::MapGrid& grid);
    void draw_layer(TileLayer layer);
    void draw_person(const Presentation::Track& t);

    godot::Vector2 to_screen(godot::Vector2 tile) const { return get_size() / 2 + (tile - centre_) * tile_; }
    godot::Vector2 to_tile(godot::Vector2 screen) const { return centre_ + (screen - get_size() / 2) / tile_; }

    float tile_ = 20;
    godot::Vector2 centre_;   // tile coords at the control's centre
};

}  // namespace gba3d
