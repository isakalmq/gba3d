// A lightning bolt that strikes the ground in view when the game's sky flashes (Snapshot::weather):
// a jagged stroke with branches and a glow where it hits. The flash itself is WorldLighting's.
#pragma once

#include <random>
#include <vector>

#include <godot_cpp/classes/array_mesh.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/shader_material.hpp>

namespace gba3d {

class WorldLightning {
public:
    void setup(godot::Node* parent);
    /// Strikes `at` on the ground, from `height` over it, as seen from `eye`.
    void strike(godot::Vector3 at, float height, godot::Vector3 eye);
    /// The stroke burns out.
    void update(float delta);
    void clear();

private:
    struct Ribbons;
    /// A jagged line from one point to another.
    std::vector<godot::Vector3> jagged(godot::Vector3 from, godot::Vector3 to, float swing, int halvings);
    float random(float from, float to) { return std::uniform_real_distribution<float>(from, to)(random_); }

    godot::MeshInstance3D* node_ = nullptr;
    godot::Ref<godot::ArrayMesh> mesh_;
    godot::Ref<godot::ShaderMaterial> material_;
    std::minstd_rand random_;
    float age_ = 0;   // seconds since it struck
};

}  // namespace gba3d
