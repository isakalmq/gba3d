#include "map_view_2d.hpp"

#include <algorithm>
#include <cmath>
#include <string>

#include <godot_cpp/classes/font.hpp>
#include <godot_cpp/classes/input_event_mouse_button.hpp>
#include <godot_cpp/classes/theme_db.hpp>

#include "cells.hpp"
#include "game_session.hpp"
#include "intents.hpp"
#include "map_features.hpp"
#include "objects.hpp"
#include "tiles.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {
const Color Bg(0.05f, 0.05f, 0.07f);
const Color Wall(0.28f, 0.28f, 0.31f);
const Color Water(0.16f, 0.32f, 0.67f);
const Color Grass(0.16f, 0.47f, 0.2f);
const Color Door(0.6f, 0.36f, 0.16f);
const Color Ledge(0.9f, 0.63f, 0.24f);
const Color Tree(0.1f, 0.3f, 0.16f);
const Color FlowerBed(0.55f, 0.3f, 0.45f);
const Color Surfed(0.13f, 0.18f, 0.35f);
}  // namespace

void MapView2D::_ready() {
    set_clip_contents(true);
    set_mouse_filter(MOUSE_FILTER_IGNORE);
}

void MapView2D::_process(double) {
    // takes taps only while the tile inspector wants them
    set_mouse_filter(session->debug.inspector ? MOUSE_FILTER_STOP : MOUSE_FILTER_IGNORE);
    queue_redraw();
}

void MapView2D::_gui_input(const Ref<InputEvent>& event) {
    Ref<InputEventMouseButton> mb = event;
    if (mb.is_null() || !mb->is_pressed() || mb->get_button_index() != MOUSE_BUTTON_LEFT) return;
    if (!session->debug.inspector || !session->grid()) return;
    Vector2 t = to_tile(mb->get_position());
    session->debug.picked = std::pair{static_cast<int>(std::floor(t.x)), static_cast<int>(std::floor(t.y))};
    accept_event();
}

Color MapView2D::tile_color(const MapGrid& grid, int x, int y, const Data& d) {
    int bx = x + grid.offset, by = y + grid.offset;
    int beh = grid.behavior_at(bx, by);
    TileClass cls = Game::of(d).tiles.of_behavior(beh);
    if (cls == TileClass::Door || cls == TileClass::Warp) return Door;
    if (const std::string* object = Game::of(d).objects.part(grid, bx, by)) {
        if (*object == "tree") return Tree;
        if (*object == "flowers") return FlowerBed;
    }
    if (grid.collision(bx, by) != 0) return cls == TileClass::Ledge || cls == TileClass::LedgeCorner ? Ledge : Wall;
    if (d.surfable.contains(beh)) return Water;
    if (features::grass_kind(d, beh)) return Grass;
    float e = grid.elevation(bx, by) * 0.025f;
    return Color(0.13f + e, 0.14f + e, 0.17f + e);
}

void MapView2D::_draw() {
    const Vector2 size = get_size();
    draw_rect(Rect2(Vector2(), size), Bg);
    const MapGrid* grid = session->grid();
    const auto* player = session->presentation().player();
    if (!grid || !player) {
        draw_string(ThemeDB::get_singleton()->get_fallback_font(), Vector2(10, 24), "no overworld yet",
                    HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color(0.75f, 0.75f, 0.75f));
        return;
    }
    tile_ = std::max(4.f, std::min(size.x, size.y) / tiles_across);
    const TileVec at = player->at(session->render_frame());
    centre_ = Vector2(at.x + 0.5f, at.y + 0.5f);

    draw_tiles(*grid);
    if (session->debug.layer != TileLayer::None) draw_layer(session->debug.layer);
    // the Pokémon the player surfs on, under them
    if (const auto& mount = session->snapshot().surf_mount) {
        const TileVec under = mount->ridden ? at : TileVec(mount->x, mount->y);
        draw_circle(to_screen(Vector2(under.x + 0.5f, under.y + 0.5f)), tile_ * 0.62f, Surfed);
    }
    for (const auto& [_, t] : session->presentation().tracks())
        if (t.visible) draw_person(t);
    if (const auto& picked = session->debug.picked; picked && session->debug.inspector) {
        Rect2 r(to_screen(Vector2(picked->first, picked->second)), Vector2(tile_, tile_));
        draw_rect(r, Color(1, 0.85f, 0.2f), false, std::max(2.f, tile_ * 0.1f));
    }
    draw_rect(Rect2(Vector2(), size), Color(1, 1, 1, 0.15f), false);
}

/// f(x, y) for every tile the control shows.
void MapView2D::each_shown(auto f) const {
    const Vector2 from = to_tile(Vector2()).floor(), to = to_tile(get_size()).ceil();
    for (int y = static_cast<int>(from.y) - 1; y <= static_cast<int>(to.y) + 1; y++)
        for (int x = static_cast<int>(from.x) - 1; x <= static_cast<int>(to.x) + 1; x++) f(x, y);
}

void MapView2D::draw_tiles(const MapGrid& grid) {
    const auto [mw, mh] = grid.map_bounds();
    const Cells map{mw, mh};
    each_shown([&](int x, int y) {
        if (!grid.inside(x + grid.offset, y + grid.offset)) return;
        Color c = tile_color(grid, x, y, session->data());
        if (!map.has(x, y)) c = c.darkened(0.5f);   // connected maps
        draw_rect(Rect2(to_screen(Vector2(x, y)), Vector2(tile_ - 1, tile_ - 1)), c);
    });
}

/// The debug mode's tile layer, over the tiles.
void MapView2D::draw_layer(TileLayer layer) {
    each_shown([&](int x, int y) {
        const TileInfo* t = session->tile(x, y);
        if (!t) return;
        const bool quartered = layer_by_quarter(layer);
        const Vector2 at = to_screen(Vector2(x, y));
        const Vector2 size = quartered ? Vector2(tile_, tile_) / 2 : Vector2(tile_ - 1, tile_ - 1);
        for (int q = 0; q < (quartered ? 4 : 1); q++) {
            const std::string v = layer_value(layer, *t, q);
            if (v.empty()) continue;
            Color c = layer_colour(layer, v, *t, session->game(), q);
            c.a = 0.6f;
            draw_rect(Rect2(at + Vector2(q & 1, q >> 1) * tile_ / 2, size), c);
        }
    });
}

/// Someone, at their interpolated position.
void MapView2D::draw_person(const Presentation::Track& t) {
    const double frame = session->render_frame();
    const TileVec at = t.at(frame);
    const Vector2 c = to_screen(Vector2(at.x + 0.5f, at.y + 0.5f)) - Vector2(0, t.hop(frame) * tile_ * 0.5f);
    const Color color = t.is_player           ? Color(1, 1, 1)
                        : t.trainer_type != 0 ? Color(0.9f, 0.47f, 0.35f)
                                              : Color(0.86f, 0.67f, 1.f);
    const float r = tile_ * 0.4f;
    draw_circle(c, r, color);
    const auto [dx, dy] = dir_vec(t.facing);
    draw_line(c, c + Vector2(dx, dy) * r, Color(0, 0, 0), std::max(2.f, tile_ * 0.12f));
    if (session->debug.npc_ids && !t.is_player && tile_ >= 12)
        draw_string(ThemeDB::get_singleton()->get_fallback_font(), c + Vector2(-4, -r - 2),
                    String::num_int64(t.local_id), HORIZONTAL_ALIGNMENT_LEFT, -1, 12);
}

}  // namespace gba3d
