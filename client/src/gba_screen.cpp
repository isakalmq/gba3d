#include "gba_screen.hpp"

#include <cmath>

#include <godot_cpp/classes/font.hpp>
#include <godot_cpp/classes/input_event_mouse_button.hpp>
#include <godot_cpp/classes/theme_db.hpp>

#include "game_session.hpp"

using namespace godot;

namespace gba3d {

namespace {
constexpr float GbaWidth = 240, GbaHeight = 160, TilePixels = 16;
/// The player's tile's top-left corner on the GBA's screen while the camera follows them.
const Vector2 PlayerTile(112, 72);
}  // namespace

void GbaScreen::_ready() {
    set_texture_filter(TEXTURE_FILTER_NEAREST);
    set_expand_mode(EXPAND_IGNORE_SIZE);
    set_stretch_mode(STRETCH_KEEP_ASPECT_CENTERED);
    set_mouse_filter(MOUSE_FILTER_IGNORE);
    overlay_ = memnew(GbaTileOverlay);
    overlay_->set_name("TileOverlay");
    overlay_->session = session;
    add_child(overlay_);
}

void GbaScreen::_process(double) {
    auto tex = session->screen();
    if (tex.is_valid() && get_texture() != tex) set_texture(tex);
}

void GbaTileOverlay::_ready() {
    set_anchors_and_offsets_preset(PRESET_FULL_RECT);
    set_mouse_filter(MOUSE_FILTER_IGNORE);
}

void GbaTileOverlay::_process(double) {
    const auto& debug = session->debug;
    // takes taps only while the inspector wants them; otherwise they go past it
    set_mouse_filter(debug.inspector ? MOUSE_FILTER_STOP : MOUSE_FILTER_IGNORE);
    queue_redraw();
}

Rect2 GbaTileOverlay::picture() const {
    Vector2 size = get_size();
    float scale = std::min(size.x / GbaWidth, size.y / GbaHeight);
    Vector2 shown(GbaWidth * scale, GbaHeight * scale);
    return Rect2((size - shown) / 2, shown);
}

bool GbaTileOverlay::field_shown() const {
    if (!session->stepped()) return false;
    const auto& s = session->snapshot();
    return s.player && s.mode != emerald::Mode::Screen && session->presentation().player();
}

std::optional<Vector2> GbaTileOverlay::tile_origin() const {
    if (!field_shown()) return std::nullopt;
    // where the player is in the frame the GBA's picture shows (mid-step while walking)
    const auto& pres = session->presentation();
    TileVec at = pres.player()->at(static_cast<double>(pres.frame()));
    return PlayerTile - Vector2(at.x, at.y) * TilePixels;
}

void GbaTileOverlay::_draw() {
    const auto& debug = session->debug;
    if (!debug.grid && !debug.picked && debug.layer == TileLayer::None) return;
    auto origin = tile_origin();
    if (!origin) return;
    Rect2 pic = picture();
    float scale = pic.size.x / GbaWidth;
    auto to_local = [&](Vector2 gba) { return pic.position + gba * scale; };
    if (debug.layer != TileLayer::None) draw_layer(*origin, pic);
    if (debug.grid) {
        Color line(1, 1, 1, 0.35f);
        float x0 = std::fmod(origin->x, TilePixels), y0 = std::fmod(origin->y, TilePixels);
        if (x0 < 0) x0 += TilePixels;
        if (y0 < 0) y0 += TilePixels;
        for (float x = x0; x <= GbaWidth; x += TilePixels)
            draw_line(to_local(Vector2(x, 0)), to_local(Vector2(x, GbaHeight)), line, 1);
        for (float y = y0; y <= GbaHeight; y += TilePixels)
            draw_line(to_local(Vector2(0, y)), to_local(Vector2(GbaWidth, y)), line, 1);
    }
    if (debug.inspector && debug.picked) {
        Vector2 corner = *origin + Vector2(debug.picked->first, debug.picked->second) * TilePixels;
        Rect2 tile(to_local(corner), Vector2(TilePixels, TilePixels) * scale);
        if (tile.intersects(pic)) {
            draw_rect(tile, Color(1, 0.85f, 0.2f, 0.25f));
            draw_rect(tile, Color(1, 0.85f, 0.2f), false, std::max(2.f, scale));
        }
    }
}

void GbaTileOverlay::draw_layer(Vector2 origin, Rect2 pic) {
    const TileLayer layer = session->debug.layer;
    float scale = pic.size.x / GbaWidth, cell = TilePixels * scale;
    Ref<Font> font = ThemeDB::get_singleton()->get_fallback_font();
    int x0 = static_cast<int>(std::floor(-origin.x / TilePixels)),
        y0 = static_cast<int>(std::floor(-origin.y / TilePixels));
    for (int y = y0; y <= y0 + 11; y++)
        for (int x = x0; x <= x0 + 16; x++) {
            const emerald::TileInfo* t = session->tile(x, y);
            if (!t) continue;
            Vector2 corner = pic.position + (origin + Vector2(x, y) * TilePixels) * scale;
            int quarters = layer_by_quarter(layer) ? 4 : 1;
            for (int q = 0; q < quarters; q++) {
                std::string v = layer_value(layer, *t, q);
                if (v.empty()) continue;
                Color c = layer_colour(layer, v, *t, session->game(), q);
                c.a = 0.45f;
                Rect2 r = quarters == 1 ? Rect2(corner, Vector2(cell, cell))
                                        : Rect2(corner + Vector2(q & 1, q >> 1) * cell / 2, Vector2(cell, cell) / 2);
                r = r.intersection(pic);
                if (r.has_area()) draw_rect(r, c);
            }
            // the number itself, where there is room for it
            if ((layer == TileLayer::Height && t->height) || layer == TileLayer::Elevation) {
                if (cell < 18 || !pic.encloses(Rect2(corner, Vector2(cell, cell)))) continue;
                String n = String::num_int64(layer == TileLayer::Height ? *t->height : t->elevation);
                int px = static_cast<int>(cell * 0.45f);
                Vector2 sz = font->get_string_size(n, HORIZONTAL_ALIGNMENT_LEFT, -1, px);
                Vector2 at = corner + Vector2((cell - sz.x) / 2, (cell + font->get_ascent(px)) / 2 - 1);
                draw_string(font, at + Vector2(1, 1), n, HORIZONTAL_ALIGNMENT_LEFT, -1, px, Color(0, 0, 0, 0.8f));
                draw_string(font, at, n, HORIZONTAL_ALIGNMENT_LEFT, -1, px, Color(1, 1, 1));
            }
        }
}

void GbaTileOverlay::_gui_input(const Ref<InputEvent>& event) {
    Ref<InputEventMouseButton> mb = event;
    if (mb.is_null() || !mb->is_pressed() || mb->get_button_index() != MOUSE_BUTTON_LEFT) return;
    if (!session->debug.inspector) return;
    auto origin = tile_origin();
    Rect2 pic = picture();
    if (!origin || !pic.has_point(mb->get_position())) return;
    Vector2 gba = (mb->get_position() - pic.position) / (pic.size.x / GbaWidth);
    Vector2 tile = (gba - *origin) / TilePixels;
    session->debug.picked = std::pair{static_cast<int>(std::floor(tile.x)), static_cast<int>(std::floor(tile.y))};
    accept_event();
}

}  // namespace gba3d
