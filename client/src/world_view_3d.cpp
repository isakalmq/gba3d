#include "world_view_3d.hpp"

#include <algorithm>
#include <cmath>

#include <godot_cpp/classes/input_event_mouse_button.hpp>
#include <godot_cpp/classes/input_event_mouse_motion.hpp>
#include <godot_cpp/classes/standard_material3d.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/box_mesh.hpp>
#include <godot_cpp/classes/multi_mesh.hpp>
#include <godot_cpp/classes/multi_mesh_instance3d.hpp>
#include <godot_cpp/classes/plane_mesh.hpp>
#include <godot_cpp/classes/viewport.hpp>
#include <godot_cpp/classes/world_environment.hpp>
#include <godot_cpp/core/math.hpp>

#include "floats.hpp"
#include "game.hpp"
#include "game_session.hpp"
#include "tiles.hpp"
#include "world_rooms.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

constexpr float Pi = static_cast<float>(Math::PI);

const Color Sky(0.55f, 0.72f, 0.9f);

/// Camera tilt below the horizon; the GBA is top-down, so fairly steep.
constexpr float CameraPitchDeg = 52.f;
constexpr float RoomPitchDeg = 55.f;
// how far the debug mode's camera may tilt, and how fast a drag turns it
constexpr float MinPitchDeg = 10.f, MaxPitchDeg = 89.f, DragDegPerPixel = 0.4f;
constexpr float RoomDistanceScale = 0.91f;
constexpr float CameraFovDeg = 40.f;
/// How far past the game's map buffer the connected maps are drawn on (GridReader::widen),
/// on top of its gen3::MapOffset tiles: enough that the camera doesn't see where they stop.
constexpr int WideDepth = 20;
/// How far from the camera the sun casts shadows at most, at zoom 1; zooming out reaches further.
constexpr float ShadowReach = 40.f;
/// How far below the player the ground at the top of the view may lie and still get shadows, in
/// tiles, and where they start to fade, as a share of their reach.
constexpr float ShadowDrop = 4.f, ShadowFade = 0.9f;
/// The ground the GBA screen shows around the player: 240x160 px = 15x10 tiles.
constexpr float GbaTilesAcross = 15.f, GbaTilesDown = 10.f;

}  // namespace

float WorldView3D::yaw(Dir d) {
    switch (d) {
        case Dir::North: return Pi;
        case Dir::East: return Pi / 2;
        case Dir::West: return -Pi / 2;
        default: return 0;
    }
}

void WorldView3D::_ready() {
    camera_ = memnew(Camera3D);
    camera_->set_fov(CameraFovDeg);
    camera_->set_current(true);
    add_child(camera_);
    sun_ = memnew(DirectionalLight3D);
    sun_->set_shadow(true);
    // One shadow map fitted to the view (shadow_reach). Godot's cascades sharpen what is near a
    // camera that looks along the ground; this one looks down from a dozen tiles away, so the
    // first cascade would have nothing in it.
    sun_->set_shadow_mode(DirectionalLight3D::SHADOW_ORTHOGONAL);
    sun_->set_param(Light3D::PARAM_SHADOW_MAX_DISTANCE, ShadowReach);
    sun_->set_param(Light3D::PARAM_SHADOW_FADE_START, ShadowFade);
    sun_->set_layer_mask(ViewSun);
    add_child(sun_);
    camera_->set_cull_mask(camera_->get_cull_mask() & ~(ReflectionPass | ReflectionSun));
    reflection_.setup(this);
    env_.instantiate();
    env_->set_background(Environment::BG_COLOR);
    env_->set_bg_color(Sky);
    env_->set_ambient_source(Environment::AMBIENT_SOURCE_COLOR);
    env_->set_tonemapper(Environment::TONE_MAPPER_FILMIC);
    auto* we = memnew(WorldEnvironment);
    we->set_environment(env_);
    add_child(we);
    weather_.setup(this);
    particles_.setup(this);
    tiles_ = memnew(Node3D);
    tiles_->set_name("Tiles");
    add_child(tiles_);
    ground_.float_top = [this](int x, int y) -> std::optional<float> {
        if (!session) return std::nullopt;
        return session->presentation().float_top(x, y, session->render_frame());
    };
}

void WorldView3D::show_map(const MapGrid& grid, const std::string& map_name) {
    static_grid_ = grid;
    rebuild(*static_grid_, map_name);
}

void WorldView3D::build_world(const MapGrid& grid) {
    const auto& s = session->snapshot();
    // walked across a connection: the world's origin moves with the maps, so what was drawn
    // from the last map is drawn the same from this one (map coords + origin_ stay put)
    std::pair<int, int> map{s.map_group, s.map_num};
    if (map != built_map_) {
        camera_ready_ = false;
        auto [mw, mh] = grid.map_bounds();
        bool linked = false;
        for (const auto& l : grid.links) {
            if (std::pair{l.group, l.num} != built_map_) continue;
            // the last map's coords are this map's plus d
            int dx = 0, dy = 0;
            switch (l.direction) {
                case Dir::South: dx = -l.offset, dy = -mh; break;
                case Dir::North: dx = -l.offset, dy = l.height; break;
                case Dir::West: dx = l.width, dy = -l.offset; break;
                case Dir::East: dx = -mw, dy = -l.offset; break;
                default: break;
            }
            origin_ = {origin_.first + dx, origin_.second + dy};
            // and each map's heights have a scale of their own: the last map's are this one's
            // less the connection's shift
            if (const MapHeights* heights = session->game().heights.map(s.map_name))
                for (const auto& c : heights->connections)
                    if (c.map == built_map_name_) origin_height_ -= c.shift * HalfStep;
            linked = true;
            break;
        }
        if (!linked) {   // a warp: a world of its own
            origin_ = {0, 0}, origin_height_ = 0;
            weather_ease_.reset();
        }
        weather_.clear();
        built_map_ = map;
        built_map_name_ = s.map_name;
    }
    rebuild(grid, s.map_name);
}

std::vector<float> WorldView3D::map_ground() const {
    std::vector<float> out;
    if (!static_grid_) return out;
    auto [w, h] = static_grid_->map_bounds();
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) out.push_back(ground_.at(*static_grid_, x, y));
    return out;
}

void WorldView3D::rebuild(const MapGrid& grid, const std::string& map_name) {
    scenery_enabled_ = !session || session->debug.scenery;
    // the game the grid is from: its tables, heights and ground looks
    game_ = &Game::of(*grid.data);
    // a modelled room replaces the tiles; around it is the dark of the indoor border
    auto room = load_room(map_name);
    // The height table covers outdoor maps. Use the same room lighting for
    // interiors still drawn as tiles, and keep daylight for games without a table.
    const Heights& heights = game_->heights;
    const MapHeights* solved = heights.map(map_name);
    indoors_ = room.has_value() || (!heights.maps.empty() && !solved);
    lighting_.set_room(sun_, env_.ptr(), indoors_);
    reflection_.set_water({}, {});
    if (room) {
        clear_tiles(false);
        env_->set_bg_color(Color(0, 0, 0));
        build_room(*room, models_, lighting_, doors_, sun_, tiles_);
        return;
    }
    env_->set_bg_color(Sky);
    reflection_.set_environment(env_);
    WorldPlan plan =
        plan_world(grid, *game_, map_name, {origin_.first, origin_.second, origin_height_}, plan_ ? &*plan_ : nullptr);
    // the same terrain as before (a metatile changed that it doesn't draw): keep its node
    bool keep = plan.terrain_mesh && plan_ && plan.terrain_mesh == plan_->terrain_mesh;
    clear_tiles(keep);
    plan_ = std::move(plan);
    ground_.set_plan(&*plan_);
    const Vector3 world_offset(static_cast<float>(origin_.first), origin_height_, static_cast<float>(origin_.second));
    terrain_.build(*plan_, grid, world_offset, reflection_.texture(), tiles_);
    if (plan_->water) reflection_.set_water(terrain_.water(), plan_->reflections);
    props_.build(*plan_, terrain_, tiles_);
    terrain_.landscape(grid, map_name, tiles_, scenery_enabled_ && !indoors_);
}

void WorldView3D::clear_tiles(bool keep_terrain) {
    doors_.clear();
    props_.clear();
    terrain_.clear(keep_terrain);
    for (int i = 0; i < tiles_->get_child_count(); i++)
        if (Node* child = tiles_->get_child(i); child != terrain_.node()) child->queue_free();
    plan_.reset();
    ground_.set_plan(nullptr);
}

void WorldView3D::_process(double delta) {
    if (!session) {   // a map shown on its own (show_map): no game, no people
        reflection_.update(camera_, sun_, zoom);
        return;
    }
    // The grid is re-read whenever the map is loaded, so its version alone says when to
    // rebuild. (The snapshot's map id changes before the new map is loaded, during a warp.)
    // the camera sees past the game's buffer: the bridge draws the connected maps on
    session->need_grid_margin(WideDepth);
    const MapGrid* grid = session->grid();
    if (const MapGrid* wide = session->wide_grid(); wide && session->grid_version() != built_version_) {
        // the game sank or raised a log: that is drawn as it moves (WorldProps::update_floats)
        if (!built_grid_ || std::pair{session->snapshot().map_group, session->snapshot().map_num} != built_map_ ||
            !same_but_floats(*built_grid_, *wide, session->game()))
            build_world(*wide);
        built_grid_ = *wide;
        built_version_ = session->grid_version();
    }
    if (built_grid_ && !indoors_ && scenery_enabled_ != session->debug.scenery) rebuild(*built_grid_, built_map_name_);
    const auto& pres = session->presentation();
    double frame = session->render_frame();
    people_.update(*session, grid, ground_, frame, delta, this);
    marks_.update(session->snapshot().marks, static_cast<float>(frame - pres.frame()), grid, ground_, terrain_.water(),
                  this);
    particles_.update(pres, frame, grid, ground_);
    reflection_.set_clouds(session->snapshot().clouds, static_cast<float>(frame - pres.frame()));
    doors_.update(pres, frame);
    if (plan_) props_.update_floats(*plan_, pres, frame), props_.update_heaps(*plan_, pres, frame);
    update_camera(pres, grid, frame, delta);
    update_weather(grid, delta);
    update_pick_mark();
    update_layer(delta);
    if (on_screen) reflection_.update(camera_, sun_, zoom);
    else reflection_.pause();
}

void WorldView3D::update_camera(const Presentation& pres, const MapGrid* grid, double frame, double delta) {
    if (const auto* pl = pres.player()) {
        TileVec pa = pl->at(frame);
        const auto& player = session->snapshot().player;
        // the camera doesn't bob with what floats under them
        const float under = grid ? ground_.under(*grid, pa, player && player->surfing, pl->level, true) : 0;
        Vector3 target(pa.x + 0.5f, 0.5f + under, pa.y + 0.5f);
        // Filter only the camera. A ~29 ms half-life keeps steps responsive at any render rate.
        if (!camera_ready_ || camera_focus_.distance_squared_to(target) > 1.5f * 1.5f) camera_focus_ = target;
        else camera_focus_ = camera_focus_.lerp(target, 1.0 - std::exp(-24.0 * delta));
        camera_ready_ = true;
        const Vector3 offset = camera_offset() * zoom;
        camera_->set_position(camera_focus_ + offset);
        sun_->set_param(Light3D::PARAM_SHADOW_MAX_DISTANCE, shadow_reach(offset));
        camera_->look_at(camera_focus_, Vector3(0, 1, 0));
    } else {
        camera_ready_ = false;
    }
}

void WorldView3D::update_weather(const MapGrid* grid, double delta) {
    Weather to = session->snapshot().weather;
    weather_seconds_ = session->debug.weather ? weather_seconds_ + delta : 0;
    if (session->debug.weather) to = full_weather(*session->debug.weather, weather_seconds_);
    else if (!session->snapshot().map_loaded) return;   // a menu or a battle: as it was
    Weather now = weather_ease_.update(to, static_cast<float>(delta));
    lighting_.set_weather(sun_, env_.ptr(), indoors_, weather_.looks().light(now));
    reflection_.set_ambient(env_->get_ambient_light_color(), env_->get_ambient_light_energy());
    // fog fills caves too, and the maps under water count as indoors where they have no heights
    const bool inside = now.kind == WeatherKind::Fog || now.kind == WeatherKind::Underwater;
    if (indoors_ || !camera_ready_) now.rain = 0;
    if ((indoors_ && !inside) || !camera_ready_) now.haze = 0;
    weather_.update(now, camera_, camera_focus_, grid, ground_, terrain_.water(), static_cast<float>(delta));
}

float WorldView3D::shadow_reach(Vector3 offset) const {
    // as deep as the ground at the top of the view lies, from a camera that far from the player
    const float most = ShadowReach * std::max(1.f, zoom), half_fov = Math::deg_to_rad(CameraFovDeg) / 2;
    const float top = std::asin(offset.y / offset.length()) - half_fov;   // the top edge's angle below the horizon
    if (top <= 0) return most;
    return std::min(most, (offset.y + ShadowDrop) / std::sin(top) * std::cos(half_fov));
}

float WorldView3D::camera_pitch() const { return indoors_ ? RoomPitchDeg : CameraPitchDeg; }

Vector3 WorldView3D::camera_offset() const {
    // Outdoors, frames the same 15x10 tiles as the GBA screen (at least that much in both directions,
    // whatever the window's shape). Fov is vertical; seen at a pitch, the ground's depth is
    // foreshortened by sin(pitch).
    Vector2 size = get_viewport()->get_visible_rect().size;
    float aspect = size.y > 0 ? size.x / size.y : 1.5f;
    float pitch_deg = camera_pitch(), turn = 0;
    if (session) {   // the debug mode's camera (DebugOptions::camera_turn, camera_tilt)
        pitch_deg = std::clamp(pitch_deg + session->debug.camera_tilt, MinPitchDeg, MaxPitchDeg);
        turn = Math::deg_to_rad(session->debug.camera_turn);
    }
    float pitch = Math::deg_to_rad(pitch_deg);
    float half_height = std::max(GbaTilesDown / 2 * std::sin(pitch), GbaTilesAcross / 2 / aspect);
    float distance = half_height / std::tan(Math::deg_to_rad(CameraFovDeg) / 2);
    if (indoors_) distance *= RoomDistanceScale;
    return Vector3(std::sin(turn) * std::cos(pitch), std::sin(pitch), std::cos(turn) * std::cos(pitch)) * distance;
}

std::optional<std::pair<int, int>> WorldView3D::tile_under(Vector2 screen) const {
    const MapGrid* grid = session ? session->grid() : nullptr;
    if (!grid || !camera_ready_) return std::nullopt;
    // walk along the ray until it is below the ground of the tile it is over
    Vector3 from = camera_->project_ray_origin(screen), dir = camera_->project_ray_normal(screen);
    constexpr float Step = 0.05f, Reach = 120;
    for (float t = 0; t < Reach; t += Step) {
        Vector3 p = from + dir * t;
        int x = static_cast<int>(std::floor(p.x)), y = static_cast<int>(std::floor(p.z));
        if (p.y <= ground_.at(*grid, x, y)) return std::pair{x, y};
    }
    return std::nullopt;
}

void WorldView3D::update_pick_mark() {
    const auto& debug = session->debug;
    const MapGrid* grid = session->grid();
    bool shown = debug.inspector && debug.picked && grid;
    if (!shown) {
        if (pick_mark_) pick_mark_->set_visible(false);
        return;
    }
    if (!pick_mark_) {
        Ref<BoxMesh> box;
        box.instantiate();
        box->set_size(Vector3(1, 0.06f, 1));
        Ref<StandardMaterial3D> m;
        m.instantiate();
        m->set_shading_mode(BaseMaterial3D::SHADING_MODE_UNSHADED);
        m->set_transparency(BaseMaterial3D::TRANSPARENCY_ALPHA);
        m->set_albedo(Color(1, 0.85f, 0.2f, 0.55f));
        m->set_flag(BaseMaterial3D::FLAG_DISABLE_DEPTH_TEST, true);   // seen through what covers it
        box->set_material(m);
        pick_mark_ = memnew(MeshInstance3D);
        pick_mark_->set_name("PickedTile");
        pick_mark_->set_mesh(box);
        pick_mark_->set_cast_shadows_setting(GeometryInstance3D::SHADOW_CASTING_SETTING_OFF);
        add_child(pick_mark_);
    }
    auto [x, y] = *debug.picked;
    pick_mark_->set_position(Vector3(x + 0.5f, ground_.at(*grid, x, y) + 0.03f, y + 0.5f));
    pick_mark_->set_visible(true);
}

void WorldView3D::update_layer(double delta) {
    const TileLayer layer = session->debug.layer;
    const MapGrid* grid = session->grid();
    const auto* player = session->presentation().player();
    if (layer == TileLayer::None || !grid || !player) {
        if (layer_mesh_) layer_mesh_->set_visible(false);
        layer_key_.reset();
        return;
    }
    // again when the layer, the player's tile or the grid changes, and now and then (the
    // ground's height settles as the world is built)
    const int px = static_cast<int>(std::floor(player->to.x)), py = static_cast<int>(std::floor(player->to.y));
    LayerKey key{static_cast<int>(layer), px, py, session->grid_version()};
    layer_age_ += delta;
    if (layer_key_ == key && layer_age_ < 1.0) return;
    layer_key_ = key;
    layer_age_ = 0;
    if (!layer_mesh_) {
        Ref<PlaneMesh> plane;
        plane.instantiate();
        plane->set_size(Vector2(1, 1));
        Ref<StandardMaterial3D> m;
        m.instantiate();
        m->set_shading_mode(BaseMaterial3D::SHADING_MODE_UNSHADED);
        m->set_transparency(BaseMaterial3D::TRANSPARENCY_ALPHA);
        m->set_flag(BaseMaterial3D::FLAG_ALBEDO_FROM_VERTEX_COLOR, true);
        m->set_cull_mode(BaseMaterial3D::CULL_DISABLED);
        plane->set_material(m);
        Ref<MultiMesh> mm;
        mm.instantiate();
        mm->set_transform_format(MultiMesh::TRANSFORM_3D);
        mm->set_use_colors(true);
        mm->set_mesh(plane);
        layer_mesh_ = memnew(MultiMeshInstance3D);
        layer_mesh_->set_name("TileLayer");
        layer_mesh_->set_multimesh(mm);
        layer_mesh_->set_cast_shadows_setting(GeometryInstance3D::SHADOW_CASTING_SETTING_OFF);
        add_child(layer_mesh_);
    }
    struct Patch {
        Transform3D xf;
        Color colour;
    };
    std::vector<Patch> patches;
    constexpr int Reach = 16;   // tiles round the player
    for (int y = py - Reach; y <= py + Reach; y++)
        for (int x = px - Reach; x <= px + Reach; x++) {
            const emerald::TileInfo* t = session->tile(x, y);
            if (!t) continue;
            const float h = ground_.at(*grid, x, y) + 0.06f;
            const int quarters = layer_by_quarter(layer) ? 4 : 1;
            for (int q = 0; q < quarters; q++) {
                std::string v = layer_value(layer, *t, q);
                if (v.empty()) continue;
                Color c = layer_colour(layer, v, *t, session->game(), q);
                c.a = 0.5f;
                Vector3 centre = quarters == 1 ? Vector3(x + 0.5f, h, y + 0.5f)
                                               : Vector3(x + 0.25f + 0.5f * (q & 1), h, y + 0.25f + 0.5f * (q >> 1));
                float size = quarters == 1 ? 0.96f : 0.48f;
                patches.push_back({Transform3D(Basis().scaled(Vector3(size, 1, size)), centre), c});
            }
        }
    Ref<MultiMesh> mm = layer_mesh_->get_multimesh();
    mm->set_instance_count(static_cast<int32_t>(patches.size()));
    for (size_t i = 0; i < patches.size(); i++) {
        mm->set_instance_transform(static_cast<int32_t>(i), patches[i].xf);
        mm->set_instance_color(static_cast<int32_t>(i), patches[i].colour);
    }
    layer_mesh_->set_visible(true);
}

void WorldView3D::_unhandled_input(const Ref<InputEvent>& event) {
    if (!session) return;
    Ref<InputEventMouseButton> mb = event;
    if (Ref<InputEventMouseMotion> mm = event; mm.is_valid()) {
        // a drag (a finger on a phone, the left or middle button) turns the camera round the player
        auto& debug = session->debug;
        if (!debug.orbit || !(mm->get_button_mask().has_flag(MOUSE_BUTTON_MASK_LEFT) ||
                              mm->get_button_mask().has_flag(MOUSE_BUTTON_MASK_MIDDLE)))
            return;
        Vector2 move = mm->get_relative();
        debug.camera_turn = std::fmod(debug.camera_turn - move.x * DragDegPerPixel, 360.f);
        float base = camera_pitch();
        debug.camera_tilt =
            std::clamp(debug.camera_tilt + move.y * DragDegPerPixel, MinPitchDeg - base, MaxPitchDeg - base);
        get_viewport()->set_input_as_handled();
        return;
    }
    if (mb.is_null() || !mb->is_pressed()) return;
    if (mb->get_button_index() == MOUSE_BUTTON_LEFT && session->debug.inspector) {
        if (auto tile = tile_under(mb->get_position())) {
            session->debug.picked = tile;
            get_viewport()->set_input_as_handled();
        }
        return;
    }
    if (mb->get_button_index() == MOUSE_BUTTON_WHEEL_UP || mb->get_button_index() == MOUSE_BUTTON_WHEEL_DOWN) {
        zoom = std::clamp(zoom * (mb->get_button_index() == MOUSE_BUTTON_WHEEL_UP ? 0.9f : 1.1f), 0.6f, 4.f);
        get_viewport()->set_input_as_handled();
    }
}

}  // namespace gba3d
