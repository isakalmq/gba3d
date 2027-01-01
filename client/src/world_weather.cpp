#include "world_weather.hpp"

#include <algorithm>
#include <cmath>

#include <godot_cpp/classes/file_access.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/multi_mesh.hpp>
#include <godot_cpp/classes/plane_mesh.hpp>
#include <godot_cpp/classes/quad_mesh.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/classes/shader.hpp>
#include <godot_cpp/classes/viewport.hpp>
#include <godot_cpp/core/math.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

#include "data.hpp"
#include "world_marks.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

const char* LooksFile = "res://assets/weather/looks.json";
/// The most drops, flakes or grains in the air, however much of the map is in view, and marks where they land.
constexpr int MostInAir = 1500, MostLandings = 512;
/// The most whirls of sand at once, and the grains in each.
constexpr int MostSwirls = 12, SwirlGrains = 170;
/// How long a ring and a splash last, in seconds, and how strong they are.
constexpr float RingLife = 0.6f, SplashLife = 0.28f, RingOpacity = 0.45f, SplashOpacity = 0.6f;
/// How far above the ground or water a landing is drawn, in tiles (WorldMarks' MarkLift, and over it).
constexpr float Lift = 0.025f;
/// The ground counts as level where it differs by no more than this half a tile away: a drop on a
/// cliff's face, a ledge or stairs leaves nothing.
constexpr float Level = 0.03f;
constexpr float BoxMargin = 3;
constexpr float NowWraps = 600;
/// The ground what is in the air is counted for: the GBA screen's.
constexpr float GbaTiles = 15.f * 10.f;

MultiMeshInstance3D* batch(Node* parent, const char* name, const Ref<Mesh>& mesh, const char* shader, int count,
                           bool custom) {
    Ref<MultiMesh> mm;
    mm.instantiate();
    mm->set_transform_format(MultiMesh::TRANSFORM_3D);
    mm->set_use_custom_data(custom);
    mm->set_mesh(mesh);
    mm->set_instance_count(count);
    for (int i = 0; i < count; i++) {
        mm->set_instance_transform(i, Transform3D());
        if (custom) mm->set_instance_custom_data(i, Color(-1000, 0, 0, 0));   // landed long ago
    }
    Ref<ShaderMaterial> material;
    material.instantiate();
    material->set_shader(ResourceLoader::get_singleton()->load(shader));
    auto* node = memnew(MultiMeshInstance3D);
    node->set_name(name);
    node->set_multimesh(mm);
    node->set_material_override(material);
    node->set_cast_shadows_setting(GeometryInstance3D::SHADOW_CASTING_SETTING_OFF);
    // the shaders move them: always in view
    node->set_custom_aabb(AABB(Vector3(-4096, -512, -4096), Vector3(8192, 1024, 8192)));
    node->set_visible(false);
    parent->add_child(node);
    return node;
}

Color colour(const std::array<float, 3>& c) { return Color(c[0], c[1], c[2]); }

void set(GeometryInstance3D* node, const char* name, const Variant& value) {
    Ref<ShaderMaterial> material = node->get_material_override();
    material->set_shader_parameter(name, value);
}

}  // namespace

void WorldWeather::setup(Node* parent) {
    std::string error;
    if (auto looks = WeatherLooks::parse(FileAccess::get_file_as_string(LooksFile).utf8().get_data(), error))
        looks_ = *looks;
    else UtilityFunctions::push_error(LooksFile, ": ", error.c_str());
    Ref<QuadMesh> upright;
    upright.instantiate();
    Ref<PlaneMesh> flat;
    flat.instantiate();
    flat->set_size(Vector2(1, 1));
    streaks_ = batch(parent, "Streaks", upright, "res://assets/weather/streaks.gdshader", MostInAir, false);
    flakes_ = batch(parent, "Flakes", upright, "res://assets/weather/flakes.gdshader", MostInAir, false);
    swirls_ = batch(parent, "Swirls", upright, "res://assets/weather/swirls.gdshader", MostSwirls * SwirlGrains, false);
    set(swirls_, "grains", SwirlGrains);
    Ref<ShaderMaterial> veil;
    veil.instantiate();
    veil->set_shader(ResourceLoader::get_singleton()->load("res://assets/weather/veil.gdshader"));
    veil->set_render_priority(1);   // over the water, rings and marks
    veil_ = memnew(MeshInstance3D);
    veil_->set_name("Veil");
    veil_->set_mesh(upright);
    veil_->set_material_override(veil);
    veil_->set_cast_shadows_setting(GeometryInstance3D::SHADOW_CASTING_SETTING_OFF);
    veil_->set_custom_aabb(AABB(Vector3(-4096, -512, -4096), Vector3(8192, 1024, 8192)));
    veil_->set_visible(false);
    parent->add_child(veil_);
    rings_.node = batch(parent, "RainRings", flat, "res://assets/weather/rain_ring.gdshader", MostLandings, true);
    splashes_.node =
        batch(parent, "RainSplashes", upright, "res://assets/weather/rain_splash.gdshader", MostLandings, true);
    set(rings_.node, "life", RingLife);
    set(rings_.node, "opacity", RingOpacity);
    set(splashes_.node, "life", SplashLife);
    set(splashes_.node, "opacity", SplashOpacity);
}

void WorldWeather::clear() {
    now_ += RingLife + SplashLife;   // the shaders draw nothing that old
    rings_water_ = nullptr;
}

void WorldWeather::put(Landings& in, Vector3 at, const Color& custom) const {
    Ref<MultiMesh> mm = in.node->get_multimesh();
    mm->set_instance_transform(in.next, Transform3D(Basis(), at));
    mm->set_instance_custom_data(in.next, custom);
}

void WorldWeather::land(const MapGrid& grid, const WorldGround& ground, float x, float z) {
    // the ground of a bridge people also pass under is what lies below it
    const MapGrid& below = ground.below(grid);
    const int tx = static_cast<int>(std::floor(x)), ty = static_cast<int>(std::floor(z));
    auto height = [&](float dx, float dz) { return ground.under(below, {x - 0.5f + dx, z - 0.5f + dz}); };
    const float here = height(0, 0);
    for (auto [dx, dz] : {std::pair{0.5f, 0.f}, std::pair{-0.5f, 0.f}, std::pair{0.f, 0.5f}, std::pair{0.f, -0.5f}})
        if (std::abs(height(dx, dz) - here) > Level) return;
    const float size = 0.75f + 0.5f * random();
    if (!ground.water(below, tx, ty) || ground.raised(tx, ty)) {
        put(splashes_, Vector3(x, here + Lift, z), Color(now_, size, 0, 0));
        splashes_.next = (splashes_.next + 1) % MostLandings;
        return;
    }
    const bool open = below.data->surfable.contains(below.behavior_at(tx + below.offset, ty + below.offset));
    if (!open) {   // a puddle fills its tile and no more: well inside it
        x = static_cast<float>(tx) + 0.5f + (x - static_cast<float>(tx) - 0.5f) * 0.4f;
        z = static_cast<float>(ty) + 0.5f + (z - static_cast<float>(ty) - 0.5f) * 0.4f;
    }
    put(rings_, Vector3(x, here + Lift, z), Color(now_, open ? 1.f : 0.f, open ? size : 0.7f * size, 0));
    rings_.next = (rings_.next + 1) % MostLandings;
}

void WorldWeather::fly(MultiMeshInstance3D* batch, const AirLook& look, float share, Vector3 focus, Vector2 size,
                       float distance) const {
    batch->get_multimesh()->set_visible_instance_count(
        std::min(MostInAir, static_cast<int>(look.amount * share * size.x * size.y / GbaTiles)));
    set(batch, "focus", focus);
    set(batch, "box", Vector3(size.x, look.height * std::max(1.f, distance / 12), size.y));
    set(batch, "fall", Vector3(look.wind, -look.speed, look.drift));
    set(batch, "streak", look.length);
    set(batch, "half_width", look.width / 2);
    set(batch, "opacity", look.opacity);
    set(batch, "colour", colour(look.colour));
    set(batch, "other_colour", colour(look.other_colour.value_or(look.colour)));
    set(batch, "now", now_);
}

void WorldWeather::cover(const VeilLook& look, float haze, Vector3 focus) const {
    set(veil_, "focus", focus);
    set(veil_, "wind", Vector2(look.wind, look.drift));
    set(veil_, "bank", Vector2(look.length, look.breadth));
    set(veil_, "between", look.between);
    set(veil_, "near", look.near);
    set(veil_, "reach", Vector2(look.from, look.to));
    set(veil_, "lift", look.lift);
    set(veil_, "colour", colour(look.colour));
    set(veil_, "opacity", look.opacity * haze);
    set(veil_, "now", now_);
}

void WorldWeather::update(const Weather& weather, const Camera3D* camera, Vector3 focus, const MapGrid* grid,
                          const WorldGround& ground, const Ref<ShaderMaterial>& water, float delta) {
    const bool raining = weather.rain > 0;
    const bool ash = weather.haze > 0 && weather.kind == WeatherKind::Ash;
    const bool sand = weather.haze > 0 && weather.kind == WeatherKind::Sandstorm;
    const bool fog = weather.haze > 0 && weather.kind == WeatherKind::Fog;
    const bool deep = weather.haze > 0 && weather.kind == WeatherKind::Underwater;
    streaks_->set_visible(raining || sand);
    flakes_->set_visible(ash || deep);
    swirls_->set_visible(sand);
    veil_->set_visible(sand || fog || deep);
    rings_.node->set_visible(raining);
    splashes_.node->set_visible(raining);
    if (!raining && weather.haze <= 0) return;
    now_ += delta;
    if (now_ > NowWraps) now_ -= NowWraps;   // what has landed was then in the future: it goes

    // the ground in view, as the camera frames it (WorldView3D::camera_offset), and a margin
    const Vector2 size = camera->get_viewport()->get_visible_rect().size;
    const Vector3 from_focus = camera->get_position() - focus;
    const float distance = from_focus.length();
    const float half_height = distance * std::tan(Math::deg_to_rad(static_cast<float>(camera->get_fov())) / 2);
    const float half_width = half_height * (size.y > 0 ? size.x / size.y : 1.5f);
    const float steep = std::max(0.3f, from_focus.y / distance);   // the sine of the camera's tilt
    const float across = 2 * half_width + 2 * BoxMargin, down = 2 * half_height / steep + 2 * BoxMargin;

    set(flakes_, "hollow", deep ? 1.f : 0.f);
    if (ash) fly(flakes_, looks_.ash_flakes, weather.haze, focus, {across, down}, distance);
    if (sand) {
        fly(streaks_, looks_.sand_grains, weather.haze, focus, {across, down}, distance);
        const SwirlLook& swirls = looks_.sand_swirls;
        const int whirls =
            std::min(MostSwirls, static_cast<int>(std::lround(swirls.amount * across * down / GbaTiles)));
        swirls_->get_multimesh()->set_visible_instance_count(whirls * SwirlGrains);
        set(swirls_, "focus", focus);
        set(swirls_, "ground", Vector2(across, down));
        set(swirls_, "size", swirls.size);
        set(swirls_, "seconds", swirls.seconds);
        set(swirls_, "spin", swirls.spin);
        set(swirls_, "wind", Vector2(swirls.wind, swirls.drift));
        set(swirls_, "streak", swirls.length);
        set(swirls_, "half_width", swirls.width / 2);
        set(swirls_, "opacity", swirls.opacity * weather.haze);
        set(swirls_, "colour", colour(looks_.sand_grains.colour));
        set(swirls_, "other_colour", colour(looks_.sand_grains.other_colour.value_or(looks_.sand_grains.colour)));
        set(swirls_, "now", now_);
        cover(looks_.sand_veil, weather.haze, focus);
    }
    if (fog) cover(looks_.fog_veil, weather.haze, focus);
    if (deep) {
        cover(looks_.water_veil, weather.haze, focus);
        fly(flakes_, looks_.bubbles, weather.haze, focus, {across, down}, distance);
    }
    if (!raining) return;
    fly(streaks_, weather.kind == WeatherKind::Downpour ? looks_.downpour : looks_.rain, weather.rain, focus,
        {across, down}, distance);

    if (water.ptr() != rings_water_) {
        rings_water_ = water.ptr();
        keep_to_coast(rings_.node->get_material_override(), water);
    }
    if (grid) {
        due_ +=
            std::min(looks_.rain.landings * weather.rain * across * down * delta, static_cast<float>(MostLandings) / 8);
        for (; due_ >= 1; due_ -= 1)
            land(*grid, ground, focus.x + (random() - 0.5f) * across, focus.z + (random() - 0.5f) * down);
    }
    for (auto* node : {rings_.node, splashes_.node}) set(node, "now", now_);
}

}  // namespace gba3d
