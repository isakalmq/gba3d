#include "map_view_2d.hpp"

#include <algorithm>
#include <cmath>
#include <string>

#include <godot_cpp/classes/font.hpp>
#include <godot_cpp/classes/input_event_mouse_button.hpp>
#include <godot_cpp/classes/theme_db.hpp>

#include "game_session.hpp"
#include "intents.hpp"
#include "map_features.hpp"
#include "objects.hpp"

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

bool contains(const std::string& s, const char* part) { return s.find(part) != std::string::npos; }
bool starts_with(const std::string& s, const char* part) { return s.starts_with(part); }
bool ends_with(const std::string& s, const char* part) { return s.ends_with(part); }
}  // namespace

void MapView2D::_ready() {
    set_clip_contents(true);
    set_mouse_filter(MOUSE_FILTER_STOP);
}

void MapView2D::_process(double) { queue_redraw(); }

Color MapView2D::tile_color(const MapGrid& grid, int x, int y, const Data& d) {
    int bx = x + G::MapOffset, by = y + G::MapOffset;
    int beh = grid.behavior_at(bx, by);
    auto it = d.mb_names.find(beh);
    const std::string name = it != d.mb_names.end() ? it->second : "";
    if (contains(name, "DOOR") || contains(name, "WARP") || ends_with(name, "_STAIRS")) return Door;
    if (const std::string* object = ObjectMap::of(d).part(grid, bx, by)) {
        if (*object == "tree") return Tree;
        if (*object == "flowers") return FlowerBed;
    }
    if (grid.collision(bx, by) != 0) return starts_with(name, "MB_JUMP_") ? Ledge : Wall;
    if (d.surfable.contains(beh)) return Water;
    if (features::is_grass(d, beh)) return Grass;
    float e = grid.elevation(bx, by) * 0.025f;
    return Color(0.13f + e, 0.14f + e, 0.17f + e);
}

void MapView2D::_draw() {
    Vector2 size = get_size();
    draw_rect(Rect2(Vector2(), size), Bg);
    const MapGrid* grid = session->grid();
    const auto& pres = session->presentation();
    Ref<Font> fallback = ThemeDB::get_singleton()->get_fallback_font();
    if (!grid || !pres.player()) {
        draw_string(fallback, Vector2(10, 24), "no overworld yet", HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color(0.75f, 0.75f, 0.75f));
        return;
    }
    double frame = session->render_frame();
    tile_ = std::max(4.f, std::min(size.x, size.y) / tiles_across);
    centre_ = pres.player()->at(frame) + Vector2(0.5f, 0.5f);
    const Data& d = session->data();
    auto [mw, mh] = grid->map_bounds();

    int x0 = static_cast<int>(std::floor(to_tile(Vector2()).x)) - 1, y0 = static_cast<int>(std::floor(to_tile(Vector2()).y)) - 1;
    int x1 = static_cast<int>(std::ceil(to_tile(size).x)) + 1, y1 = static_cast<int>(std::ceil(to_tile(size).y)) + 1;
    for (int y = y0; y <= y1; y++)
        for (int x = x0; x <= x1; x++) {
            if (!grid->inside(x + G::MapOffset, y + G::MapOffset)) continue;
            Color c = tile_color(*grid, x, y, d);
            if (x < 0 || y < 0 || x >= mw || y >= mh) c = c.darkened(0.5f);   // connected maps
            draw_rect(Rect2(to_screen(Vector2(x, y)), Vector2(tile_ - 1, tile_ - 1)), c);
        }

    // objects at their interpolated positions
    for (const auto& [_, t] : pres.tracks()) {
        if (!t.visible) continue;
        Vector2 c = to_screen(t.at(frame) + Vector2(0.5f, 0.5f)) - Vector2(0, t.hop(frame) * tile_ * 0.5f);
        Color color = t.is_player ? Color(1, 1, 1) : t.trainer_type != 0 ? Color(0.9f, 0.47f, 0.35f) : Color(0.86f, 0.67f, 1.f);
        float r = tile_ * 0.4f;
        draw_circle(c, r, color);
        auto [dx, dy] = G::vec(t.facing);
        draw_line(c, c + Vector2(dx, dy) * r, Color(0, 0, 0), std::max(2.f, tile_ * 0.12f));
        if (session->debug_overlays && !t.is_player && tile_ >= 12)
            draw_string(fallback, c + Vector2(-4, -r - 2), String::num_int64(t.local_id), HORIZONTAL_ALIGNMENT_LEFT, -1, 12);
    }
    draw_rect(Rect2(Vector2(), size), Color(1, 1, 1, 0.15f), false);
}

void MapView2D::_gui_input(const Ref<InputEvent>& event) {
    Ref<InputEventMouseButton> mb = event;
    if (!interactive || mb.is_null() || !mb->is_pressed() || mb->get_button_index() != MOUSE_BUTTON_RIGHT) return;
    if (session->snapshot().mode == Mode::Screen) return;
    Vector2 t = to_tile(mb->get_position());
    session->submit(interact_intent(session->snapshot(), static_cast<int>(std::floor(t.x)), static_cast<int>(std::floor(t.y))));
    accept_event();
}

Intent MapView2D::interact_intent(const Snapshot& s, int x, int y) {
    for (const auto& o : s.objects)
        if (!o.is_player && o.x == x && o.y == y) return emerald::Intent::interact(o.local_id);
    return emerald::Intent::interact_at(x, y);
}

}  // namespace gba3d
