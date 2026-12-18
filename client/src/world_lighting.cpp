#include "world_lighting.hpp"

#include <algorithm>
#include <cmath>

#include <godot_cpp/classes/base_material3d.hpp>
#include <godot_cpp/classes/image.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/classes/shader.hpp>
#include <godot_cpp/classes/texture2d.hpp>

using namespace godot;

namespace gba3d {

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

Ref<Material> WorldLighting::paint(const Ref<Mesh>& mesh, const Ref<Material>& source, bool character) {
    using M = BaseMaterial3D;
    Ref<M> base = source;
    // Leave light sources, decals and custom shaders on their own rendering paths.
    if (base.is_null() || base->get_feature(M::FEATURE_EMISSION) || base->get_flag(M::FLAG_ALBEDO_FROM_VERTEX_COLOR) ||
        base->get_transparency() != M::TRANSPARENCY_DISABLED || base->get_shading_mode() != M::SHADING_MODE_PER_PIXEL ||
        base->get_cull_mode() == M::CULL_FRONT)
        return source;
    // Character recolours belong to one instance, so don't retain them across warps.
    if (!character) {
        auto it = materials_.find({mesh, source});
        if (it != materials_.end()) return it->second;
    }
    const char* path = base->get_cull_mode() == M::CULL_DISABLED ? "res://assets/lighting/paint_double.gdshader"
                                                                : "res://assets/lighting/paint.gdshader";
    Ref<ShaderMaterial> paint;
    paint.instantiate();
    paint->set_shader(ResourceLoader::get_singleton()->load(path));
    // The Blender kit bakes a 0.5 exposure into its linear palette. Apply the
    // same convention to the unscaled sRGB swatches from the looks file (looks_<game>.json).
    Color c = base->get_albedo();
    if (character) c = (c.srgb_to_linear() * 0.50f).linear_to_srgb();
    // Kenney's grass is authored as fully metallic cyan. A matte material
    // needs a darker diffuse green to keep its brightness close to the lawn.
    bool grass = base->get_name() == StringName("grass") && base->get_metallic() > 0.99f;
    if (grass) c = Color(0.205f, 0.45f, 0.245f);
    paint->set_shader_parameter("pigment", Vector3(c.r, c.g, c.b));
    float metal = grass ? 0.f : base->get_metallic();
    paint->set_shader_parameter("surface_roughness", base->get_roughness() * (1.f - 0.55f * metal));
    // Give tall static models a shared gradient across their material seams.
    const AABB bounds = mesh->get_aabb();
    if (!character && bounds.size.y > 1.5f)
        paint->set_shader_parameter("height_range", Vector2(bounds.position.y, 1.f / bounds.size.y));
    paint->set_shader_parameter("rim_strength", character ? 0.32f : 0.f);
    if (auto texture = base->get_texture(M::TEXTURE_ALBEDO); texture.is_valid())
        paint->set_shader_parameter("paint_map", texture);
    if (base->get_feature(M::FEATURE_NORMAL_MAPPING) && base->get_texture(M::TEXTURE_NORMAL).is_valid()) {
        paint->set_shader_parameter("relief", base->get_texture(M::TEXTURE_NORMAL));
        paint->set_shader_parameter("relief_scale", base->get_normal_scale());
    }
    if (!character) materials_.emplace(Surface{mesh, source}, paint);
    return paint;
}

void WorldLighting::shade(Node* node, bool character) {
    if (auto* mi = Object::cast_to<MeshInstance3D>(node); mi && mi->get_mesh().is_valid()) {
        for (int i = 0; i < mi->get_mesh()->get_surface_count(); i++) {
            Ref<Material> source = mi->get_active_material(i);
            Ref<Material> next = paint(mi->get_mesh(), source, character);
            if (next != source) mi->set_surface_override_material(i, next);
        }
    }
    for (int i = 0; i < node->get_child_count(); i++) shade(node->get_child(i), character);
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

namespace {
constexpr int Samples = 6;   // per tile edge
}

GroundShade::GroundShade(int x, int z, int width, int depth)
    : x_(x), z_(z), width_(width * Samples), depth_(depth * Samples) {
    shade_.resize(static_cast<int64_t>(width_) * depth_);
    shade_.fill(0);
}

void GroundShade::stamp(Vector3 centre, float half_x, float half_z, float reach) {
    if (reach <= 0.f) return;
    float x = centre.x - x_, z = centre.z - z_;
    int x0 = std::max(0, static_cast<int>((x - half_x - reach) * Samples));
    int z0 = std::max(0, static_cast<int>((z - half_z - reach) * Samples));
    int x1 = std::min(width_, static_cast<int>(std::ceil((x + half_x + reach) * Samples)));
    int z1 = std::min(depth_, static_cast<int>(std::ceil((z + half_z + reach) * Samples)));
    uint8_t* bytes = shade_.ptrw();
    for (int j = z0; j < z1; ++j) {
        float dz = std::max(0.f, std::abs((j + 0.5f) / Samples - z) - half_z);
        for (int i = x0; i < x1; ++i) {
            float dx = std::max(0.f, std::abs((i + 0.5f) / Samples - x) - half_x);
            float weight = std::max(0.f, 1.f - std::sqrt(dx * dx + dz * dz) / reach);
            // Overlapping canopies share shade without turning the forest floor black.
            auto& dst = bytes[j * width_ + i];
            dst = std::max(dst, static_cast<uint8_t>(255.f * weight * weight));
        }
    }
}

Ref<ImageTexture> GroundShade::texture() const {
    return ImageTexture::create_from_image(Image::create_from_data(width_, depth_, false, Image::FORMAT_R8, shade_));
}

}  // namespace gba3d
