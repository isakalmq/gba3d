#include "world_lighting.hpp"

#include <algorithm>
#include <cmath>
#include <string>

#include <godot_cpp/classes/base_material3d.hpp>
#include <godot_cpp/classes/image.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/classes/shader.hpp>
#include <godot_cpp/classes/texture2d.hpp>

using namespace godot;

namespace gba3d {

namespace {
/// Moving water, steam and cloth in models, by the name of its material in the glb. Each shader says what it
/// reads from the UVs.
const std::map<std::string, const char*> MovingSurfaces = {
    {"water_pool", "res://assets/terrain/pool.gdshader"},
    {"water_flow", "res://assets/terrain/flow.gdshader"},
    {"water_dribble", "res://assets/terrain/dribble.gdshader"},
    {"water_puddle", "res://assets/terrain/puddle.gdshader"},
    {"water_spring", "res://assets/terrain/spring.gdshader"},
    {"water_fall", "res://assets/terrain/waterfall.gdshader"},
    {"water_fall_pool", "res://assets/terrain/waterfall_pool.gdshader"},
    {"water_foam", "res://assets/terrain/foam.gdshader"},
    {"steam", "res://assets/terrain/steam.gdshader"},
    {"flag", "res://assets/terrain/flag.gdshader"},
};
/// The finishes models share (tools/blender/interior/finish.py), by the name of their material in the
/// glb. Each shader draws its finish over the model's own colour.
const std::map<std::string, const char*> SharedFinishes = {
    {"set_glass", "res://assets/lighting/paint_glass.gdshader"},
    {"set_wood", "res://assets/lighting/paint_wood.gdshader"},
    {"set_metal", "res://assets/lighting/paint_metal.gdshader"},
    {"set_painted_metal", "res://assets/lighting/paint_painted_metal.gdshader"},
    {"set_stone", "res://assets/lighting/paint_stone.gdshader"},
};

/// The material's name without its number: a model with two colours of one finish has a
/// "set_glass" and a "set_glass.001".
std::string finish_name(const Ref<BaseMaterial3D>& material) {
    const std::string name = String(material->get_name()).utf8().get_data();
    return name.substr(0, name.find('.'));
}

/// The finish's shader, or null.
const char* finish_shader(const Ref<BaseMaterial3D>& material) {
    auto it = SharedFinishes.find(finish_name(material));
    return it == SharedFinishes.end() ? nullptr : it->second;
}

constexpr float PixelsPerTile = 16, FramesPerSecond = 60;
}  // namespace

void WorldLighting::set_room(DirectionalLight3D* sun, Environment* env, bool indoors) const {
    // Outdoors, sky light fills in the shadows. Rooms have warmer bounce and
    // a shorter, softer shadow so the baked floor shading can do more of the work.
    sun->set_rotation_degrees(indoors ? Vector3(-65, 24, 0) : Vector3(-49, 32, 0));
    sun->set_color(indoors ? Color(1.f, 0.925f, 0.82f) : Color(1.f, 0.955f, 0.86f));
    sun->set_param(Light3D::PARAM_ENERGY, indoors ? 0.25f : 0.46f);
    sun->set_param(Light3D::PARAM_SHADOW_OPACITY, indoors ? 0.56f : 0.67f);
    sun->set_param(Light3D::PARAM_SHADOW_BLUR, indoors ? 3.f : 2.5f);
    env->set_ambient_light_color(indoors ? Color(0.78f, 0.74f, 0.79f) : Color(0.60f, 0.63f, 0.79f));
    env->set_ambient_light_energy(indoors ? 0.50f : 0.46f);
}

void WorldLighting::set_weather(DirectionalLight3D* sun, Environment* env, bool indoors, const LightTint& tint) const {
    set_room(sun, env, indoors);
    auto times = [](Color c, const std::array<float, 3>& t) { return Color(c.r * t[0], c.g * t[1], c.b * t[2]); };
    sun->set_color(times(sun->get_color(), tint.sun));
    sun->set_param(Light3D::PARAM_ENERGY, sun->get_param(Light3D::PARAM_ENERGY) * tint.sun_energy);
    sun->set_param(Light3D::PARAM_SHADOW_OPACITY,
                   std::min(1.f, static_cast<float>(sun->get_param(Light3D::PARAM_SHADOW_OPACITY)) * tint.shadow));
    sun->set_param(Light3D::PARAM_SHADOW_BLUR, sun->get_param(Light3D::PARAM_SHADOW_BLUR) * tint.shadow_blur);
    env->set_ambient_light_color(times(env->get_ambient_light_color(), tint.sky));
    env->set_ambient_light_energy(env->get_ambient_light_energy() * tint.sky_energy);
}

namespace {

using M = BaseMaterial3D;

Ref<ShaderMaterial> shaded(const char* shader) {
    Ref<ShaderMaterial> out;
    out.instantiate();
    out->set_shader(ResourceLoader::get_singleton()->load(shader));
    return out;
}

void set_texture(const Ref<ShaderMaterial>& paint, const char* name, const Ref<M>& base, M::TextureParam param) {
    if (auto texture = base->get_texture(param); texture.is_valid()) paint->set_shader_parameter(name, texture);
}

/// A generated character's contact shade is in its vertex colours, and its look in the material
/// CharacterModel made. Keep both, on a shader that the water's reflection can lift.
Ref<Material> paint_figure(const Ref<M>& base) {
    auto figure = shaded("res://assets/lighting/paint_figure.gdshader");
    figure->set_shader_parameter("pigment", base->get_albedo());
    set_texture(figure, "paint_map", base, M::TEXTURE_ALBEDO);
    figure->set_shader_parameter("surface_roughness", base->get_roughness());
    if (base->get_feature(M::FEATURE_RIM)) {
        figure->set_shader_parameter("rim", base->get_rim());
        figure->set_shader_parameter("rim_tint", base->get_rim_tint());
    }
    return figure;
}

/// Leave light sources, decals and custom shaders on their own rendering paths. Lit glass still mirrors the sky.
bool paintable(const Ref<M>& base) {
    return (!base->get_feature(M::FEATURE_EMISSION) || finish_name(base) == "set_glass") &&
           !base->get_flag(M::FLAG_ALBEDO_FROM_VERTEX_COLOR) && base->get_transparency() == M::TRANSPARENCY_DISABLED &&
           base->get_shading_mode() == M::SHADING_MODE_PER_PIXEL && base->get_cull_mode() != M::CULL_FRONT;
}

const char* paint_shader(const Ref<M>& base, bool person) {
    const bool both_sides = base->get_cull_mode() == M::CULL_DISABLED;
    if (person)
        return both_sides ? "res://assets/lighting/paint_person_double.gdshader"
                          : "res://assets/lighting/paint_person.gdshader";
    if (both_sides) return "res://assets/lighting/paint_double.gdshader";
    const char* finish = finish_shader(base);
    return finish ? finish : "res://assets/lighting/paint.gdshader";
}

Ref<ShaderMaterial> painted(const Ref<Mesh>& mesh, const Ref<M>& base, WorldLighting::Of of) {
    const bool character = of == WorldLighting::Of::Character;
    auto paint = shaded(paint_shader(base, of != WorldLighting::Of::Thing));
    // The Blender kit bakes a 0.5 exposure into its linear palette. Apply the
    // same convention to the unscaled sRGB swatches from the looks file (looks_<game>.json).
    Color c = base->get_albedo();
    if (character) c = (c.srgb_to_linear() * 0.50f).linear_to_srgb();
    // Kenney's grass is authored as fully metallic cyan. A matte material
    // needs a darker diffuse green to keep its brightness close to the lawn.
    const bool grass = base->get_name() == StringName("grass") && base->get_metallic() > 0.99f;
    if (grass) c = Color(0.205f, 0.45f, 0.245f);
    paint->set_shader_parameter("pigment", Vector3(c.r, c.g, c.b));
    const float metal = grass ? 0.f : base->get_metallic();
    paint->set_shader_parameter("surface_roughness", base->get_roughness() * (1.f - 0.55f * metal));
    // Give tall static models a shared gradient across their material seams.
    const AABB bounds = mesh->get_aabb();
    if (!character && bounds.size.y > 1.5f)
        paint->set_shader_parameter("height_range", Vector2(bounds.position.y, 1.f / bounds.size.y));
    paint->set_shader_parameter("rim_strength", character ? 0.32f : 0.f);
    set_texture(paint, "paint_map", base, M::TEXTURE_ALBEDO);
    if (base->get_feature(M::FEATURE_NORMAL_MAPPING) && base->get_texture(M::TEXTURE_NORMAL).is_valid()) {
        set_texture(paint, "relief", base, M::TEXTURE_NORMAL);
        paint->set_shader_parameter("relief_scale", base->get_normal_scale());
    }
    if (base->get_feature(M::FEATURE_EMISSION)) {
        const Color e = base->get_emission();
        paint->set_shader_parameter("glow", Vector3(e.r, e.g, e.b) * base->get_emission_energy_multiplier());
    }
    return paint;
}

}  // namespace

Ref<Material> WorldLighting::paint(const Ref<Mesh>& mesh, const Ref<Material>& source, Of of) {
    const Ref<M> base = source;
    if (base.is_null()) return source;
    const auto moving = MovingSurfaces.find(std::string(String(base->get_name()).utf8().get_data()));
    if (moving != MovingSurfaces.end()) {
        auto& slot = materials_[{mesh, source}];
        if (slot.is_null()) slot = shaded(moving->second);
        return slot;
    }
    if (of == Of::Character && base->get_flag(M::FLAG_ALBEDO_FROM_VERTEX_COLOR)) return paint_figure(base);
    if (!paintable(base)) return source;
    // Character recolours belong to one instance, so don't retain them across warps; nor a
    // person's, whose reflection lift is theirs.
    if (of != Of::Thing) return painted(mesh, base, of);
    auto& slot = materials_[{mesh, source}];
    if (slot.is_null()) slot = painted(mesh, base, of);
    return slot;
}

Ref<Material> WorldLighting::rock(const Ref<Mesh>& mesh, const Ref<Material>& source,
                                  const emerald::TerrainStyle& style) {
    Ref<ShaderMaterial> paint = this->paint(mesh, source);
    if (paint.is_null()) return source;
    // the paint is shared by every style
    paint = paint->duplicate();
    paint->set_shader(ResourceLoader::get_singleton()->load("res://assets/lighting/paint_rock.gdshader"));
    paint->set_shader_parameter("rock_dark", Color(style.crease.r, style.crease.g, style.crease.b));
    paint->set_shader_parameter("rock_light", Color(style.top.r, style.top.g, style.top.b));
    return paint;
}

Ref<Material> WorldLighting::sway(const Ref<Mesh>& mesh, const Ref<Material>& source, const emerald::Sway& sway,
                                  float from) {
    Ref<ShaderMaterial> paint = this->paint(mesh, source);
    if (paint.is_null()) return source;
    paint->set_shader(ResourceLoader::get_singleton()->load("res://assets/lighting/paint_sway.gdshader"));
    PackedVector2Array steps;
    for (auto [east, down] : sway.steps) steps.push_back(Vector2(east, down) / PixelsPerTile);
    steps.resize(emerald::Sway::MaxSteps);
    paint->set_shader_parameter("sway_steps", steps);
    paint->set_shader_parameter("sway_count", static_cast<int>(sway.steps.size()));
    paint->set_shader_parameter("sway_seconds", static_cast<float>(sway.frames) / FramesPerSecond);
    const AABB bounds = mesh->get_aabb();
    paint->set_shader_parameter("sway_range", Vector2(from, bounds.position.y + bounds.size.y));
    return paint;
}

void WorldLighting::shade(Node* node, Of of) {
    if (auto* mi = Object::cast_to<MeshInstance3D>(node); mi && mi->get_mesh().is_valid()) {
        for (int i = 0; i < mi->get_mesh()->get_surface_count(); i++) {
            Ref<Material> source = mi->get_active_material(i);
            Ref<Material> next = paint(mi->get_mesh(), source, of);
            if (next != source) mi->set_surface_override_material(i, next);
        }
    }
    for (int i = 0; i < node->get_child_count(); i++) shade(node->get_child(i), of);
}

void WorldLighting::bake(MeshInstance3D* mi, const BakedLight& light, const Vector4& place) const {
    using M = BaseMaterial3D;
    mi->set_cast_shadows_setting(GeometryInstance3D::SHADOW_CASTING_SETTING_OFF);
    for (int i = 0; i < mi->get_mesh()->get_surface_count(); i++) {
        Ref<M> base = mi->get_active_material(i);
        if (base.is_null()) continue;
        Ref<ShaderMaterial> paint;
        paint.instantiate();
        paint->set_shader(ResourceLoader::get_singleton()->load(base->get_cull_mode() == M::CULL_DISABLED
                                                                    ? "res://assets/lighting/baked_double.gdshader"
                                                                    : "res://assets/lighting/baked.gdshader"));
        // the Blender kit scales its paint for the other rooms' light (GAME_EXPOSURE): undo it
        const Color c = base->get_albedo().srgb_to_linear() * 2.f;
        paint->set_shader_parameter("pigment", Vector3(c.r, c.g, c.b));
        if (auto texture = base->get_texture(M::TEXTURE_ALBEDO); texture.is_valid())
            paint->set_shader_parameter("paint_map", texture);
        paint->set_shader_parameter("surface_roughness", base->get_roughness());
        paint->set_shader_parameter("metal", base->get_metallic());
        paint->set_shader_parameter("glass", finish_name(base) == "set_glass");
        if (base->get_feature(M::FEATURE_EMISSION)) {
            // an image's glow replaces the colour, which the importer leaves black then
            auto texture = base->get_texture(M::TEXTURE_EMISSION);
            const Color e = texture.is_valid() ? Color(1, 1, 1) : base->get_emission().srgb_to_linear();
            paint->set_shader_parameter("glow", Vector3(e.r, e.g, e.b) * base->get_emission_energy_multiplier());
            if (texture.is_valid()) paint->set_shader_parameter("glow_map", texture);
        }
        paint->set_shader_parameter("light_map", light.image);
        paint->set_shader_parameter("light_place", place);
        paint->set_shader_parameter("light_range", light.range);
        mi->set_surface_override_material(i, paint);
    }
}

MeshInstance3D* WorldLighting::foot_shadow() {
    if (shadow_mesh_.is_null()) {
        shadow_mesh_.instantiate();
        shadow_mesh_->set_size(Vector2(1.05f, 0.75f));
        Ref<ShaderMaterial> m;
        m.instantiate();
        m->set_shader(ResourceLoader::get_singleton()->load("res://assets/lighting/foot_shadow.gdshader"));
        shadow_mesh_->set_material(m);
    }
    auto* patch = memnew(MeshInstance3D);
    patch->set_mesh(shadow_mesh_);
    patch->set_cast_shadows_setting(GeometryInstance3D::SHADOW_CASTING_SETTING_OFF);
    return patch;
}

} // namespace gba3d
