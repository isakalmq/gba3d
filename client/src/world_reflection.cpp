#include "world_reflection.hpp"

#include <algorithm>
#include <cstddef>

#include <godot_cpp/classes/rendering_server.hpp>
#include <godot_cpp/classes/viewport.hpp>

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

/// The reflection is drawn at this fraction of the view's size: the ripples blur it anyway.
constexpr float ReflectionScale = 0.5f;
/// How far from where the camera looks (in tiles) reflecting water still gets a reflection.
constexpr float ReflectionReach = 24.f;

}  // namespace

void WorldReflection::setup(Node* parent) {
    sun_ = memnew(DirectionalLight3D);
    sun_->set_layer_mask(ReflectionSun);   // a second shadow pass costs too much
    parent->add_child(sun_);
    view_ = memnew(SubViewport);
    view_->set_name("Reflection");
    view_->set_transparent_background(true);   // the water's own colour shows there
    view_->set_update_mode(SubViewport::UPDATE_DISABLED);
    view_->set_size(Vector2i(64, 64));
    parent->add_child(view_);
    camera_ = memnew(Camera3D);
    camera_->set_cull_mask(People | ReflectionPass | ReflectionSun);
    view_->add_child(camera_);
    camera_->set_current(true);
}

void WorldReflection::set_environment(const Ref<Environment>& env) {
    env_ = env->duplicate();
    env_->set_background(Environment::BG_CLEAR_COLOR);
    camera_->set_environment(env_);
}

void WorldReflection::set_ambient(Color colour, float energy) {
    if (env_.is_null()) return;
    env_->set_ambient_light_color(colour);
    env_->set_ambient_light_energy(energy);
}

void WorldReflection::set_water(std::vector<Ref<ShaderMaterial>> waters, std::vector<WorldPlan::Reflection> spots) {
    waters_ = std::move(waters);
    std::erase_if(waters_, [](const auto& water) { return water.is_null(); });
    spots_ = std::move(spots);
}

void WorldReflection::set_waters(const char* name, float value) const {
    for (const auto& water : waters_) water->set_shader_parameter(name, value);
}

void WorldReflection::update(const Camera3D* camera, const DirectionalLight3D* sun, float zoom) {
    // the reflecting water nearest to where the camera looks: its surface is the mirror
    const Transform3D eye = camera->get_global_transform();
    const Vector3 forward = -eye.basis.get_column(2);
    const bool ortho = camera->get_projection() == Camera3D::PROJECTION_ORTHOGONAL;
    float reach = ortho ? camera->get_size() : ReflectionReach * std::max(1.f, zoom);
    const WorldPlan::Reflection* mirror = nullptr;
    if (!waters_.empty() && forward.y < -0.05f) {
        float best = reach * reach;
        for (const auto& r : spots_) {
            Vector3 at = eye.origin + forward * ((r.height - eye.origin.y) / forward.y);
            float d2 = (at.x - r.x) * (at.x - r.x) + (at.z - r.z) * (at.z - r.z);
            if (d2 < best) best = d2, mirror = &r;
        }
    }
    if (!mirror) {
        view_->set_update_mode(SubViewport::UPDATE_DISABLED);
        set_waters("reflecting", 0);
        return;
    }
    // The camera mirrored in the plane y = h is a reflection (det -1), which a camera
    // can't be; with its X axis turned back it is a rotation again, and sees the reflection
    // mirrored left to right. The water shader reads it so (1 - x).
    const float h = mirror->height;
    Basis b = eye.basis;
    Vector3 x = b.get_column(0), y = b.get_column(1), z = b.get_column(2);
    b.set_column(0, Vector3(-x.x, x.y, -x.z));
    b.set_column(1, Vector3(y.x, -y.y, y.z));
    b.set_column(2, Vector3(z.x, -z.y, z.z));
    camera_->set_global_transform(Transform3D(b, Vector3(eye.origin.x, 2 * h - eye.origin.y, eye.origin.z)));
    camera_->set_projection(camera->get_projection());
    camera_->set_fov(camera->get_fov());
    camera_->set_size(camera->get_size());
    camera_->set_keep_aspect_mode(camera->get_keep_aspect_mode());
    camera_->set_near(camera->get_near());
    camera_->set_far(camera->get_far());
    Vector2 size = camera->get_viewport()->get_visible_rect().size * ReflectionScale;
    view_->set_size(Vector2i(std::max(1, static_cast<int>(size.x)), std::max(1, static_cast<int>(size.y))));
    view_->set_update_mode(SubViewport::UPDATE_ALWAYS);
    sun_->set_global_transform(sun->get_global_transform());
    sun_->set_color(sun->get_color());
    sun_->set_param(Light3D::PARAM_ENERGY, sun->get_param(Light3D::PARAM_ENERGY));
    set_waters("reflecting", 1);
    set_waters("reflection_height", h);
}

void WorldReflection::set_clouds(const CloudReflections& clouds, float since) {
    // one in each column: its middle in world units (a tile's middle is half a unit in), its strength
    Projection places{Vector4(), Vector4(), Vector4(), Vector4()};
    for (size_t i = 0; i < std::min<size_t>(clouds.clouds.size(), 4); i++) {
        const auto& c = clouds.clouds[i];
        places.columns[i] = Vector4(c.x + clouds.speed * since + 0.5f, c.y + 0.5f, clouds.opacity, 0);
    }
    if (places == clouds_) return;
    clouds_ = places;
    auto* rs = RenderingServer::get_singleton();
    rs->global_shader_parameter_set("clouds", places);
    rs->global_shader_parameter_set("cloud_repeat", Vector2(clouds.repeat_x, clouds.repeat_y));
}

}  // namespace gba3d
