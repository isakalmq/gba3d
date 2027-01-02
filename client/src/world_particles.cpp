#include "world_particles.hpp"

#include <algorithm>
#include <cmath>
#include <optional>
#include <string>

#include <godot_cpp/classes/file_access.hpp>
#include <godot_cpp/classes/multi_mesh.hpp>
#include <godot_cpp/classes/quad_mesh.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/classes/shader.hpp>
#include <godot_cpp/classes/shader_material.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

using namespace godot;

namespace gba3d {

namespace {

const char* LooksFile = "res://assets/particles/looks.json";
/// The most at once, and the floats of each in the batch's buffer: three rows of its place, a colour, and
/// particles.gdshader's own (shape, turn).
constexpr size_t Most = 512, Stride = 20;
constexpr double FramesPerSecond = 60;
constexpr float Lift = 0.03f;   // over the ground and the marks on it

/// The level of the person nearest a burst, if it is at their feet: on a bridge, or under it.
std::optional<int> level_at(const Presentation& presentation, const Burst& b, double frame) {
    std::optional<int> level;
    float nearest = 1.5f;
    for (const auto& [_, t] : presentation.tracks()) {
        const TileVec at = t.at(frame);
        const float away = std::hypot(at.x - b.x, at.y - b.y);
        if (away < nearest) nearest = away, level = t.level;
    }
    return level;
}

}  // namespace

void WorldParticles::setup(Node* parent) {
    std::string error;
    if (auto looks = ParticleLooks::parse(FileAccess::get_file_as_string(LooksFile).utf8().get_data(), error))
        looks_ = *looks;
    else UtilityFunctions::push_error(LooksFile, ": ", error.c_str());
    Ref<QuadMesh> quad;
    quad.instantiate();
    Ref<MultiMesh> mm;
    mm.instantiate();
    mm->set_transform_format(MultiMesh::TRANSFORM_3D);
    mm->set_use_colors(true);
    mm->set_use_custom_data(true);
    mm->set_mesh(quad);
    mm->set_instance_count(static_cast<int32_t>(Most));
    Ref<ShaderMaterial> material;
    material.instantiate();
    material->set_shader(ResourceLoader::get_singleton()->load("res://assets/particles/particles.gdshader"));
    material->set_render_priority(1);   // over the water, and the marks on it and on the ground
    node_ = memnew(MultiMeshInstance3D);
    node_->set_name("Particles");
    node_->set_multimesh(mm);
    node_->set_material_override(material);
    node_->set_cast_shadows_setting(GeometryInstance3D::SHADOW_CASTING_SETTING_OFF);
    node_->set_custom_aabb(AABB(Vector3(-4096, -512, -4096), Vector3(8192, 1024, 8192)));   // always in view
    node_->set_visible(false);
    parent->add_child(node_);
}

void WorldParticles::update(const Presentation& presentation, double frame, const emerald::MapGrid* grid,
                            const WorldGround& ground) {
    flying_.clear();
    if (grid)
        for (const Burst& b : presentation.bursts()) {
            const size_t first = flying_.size();
            looks_.add(b, static_cast<float>((frame - b.start) / FramesPerSecond), flying_);
            if (flying_.size() == first) continue;
            const float floor = ground.under(*grid, {b.x, b.y}, false, level_at(presentation, b, frame)) + Lift;
            for (size_t i = first; i < flying_.size(); i++) {
                Particle& p = flying_[i];
                p.x += b.x + 0.5f, p.y += floor, p.z += b.y + 0.5f;
            }
        }
    node_->set_visible(!flying_.empty());
    if (flying_.empty()) return;
    // the newest, if there are too many
    const size_t count = std::min(flying_.size(), Most), skip = flying_.size() - count;
    PackedFloat32Array buffer;
    buffer.resize(static_cast<int64_t>(Most * Stride));
    buffer.fill(0);
    float* to = buffer.ptrw();
    for (size_t i = skip; i < flying_.size(); i++, to += Stride) {
        const Particle& p = flying_[i];
        const float instance[Stride] = {p.size,
                                        0,
                                        0,
                                        p.x,
                                        0,
                                        p.size,
                                        0,
                                        p.y,
                                        0,
                                        0,
                                        p.size,
                                        p.z,
                                        p.colour[0],
                                        p.colour[1],
                                        p.colour[2],
                                        p.opacity,
                                        static_cast<float>(p.shape),
                                        p.turn};
        std::copy(std::begin(instance), std::end(instance), to);
    }
    const Ref<MultiMesh> mm = node_->get_multimesh();
    mm->set_buffer(buffer);
    mm->set_visible_instance_count(static_cast<int32_t>(count));
}

}  // namespace gba3d
