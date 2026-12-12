// Materials and light shared by a single 3D view, including the offline map renderer.
#pragma once

#include <map>
#include <utility>

#include <godot_cpp/classes/directional_light3d.hpp>
#include <godot_cpp/classes/environment.hpp>
#include <godot_cpp/classes/image_texture.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/plane_mesh.hpp>
#include <godot_cpp/classes/shader_material.hpp>

namespace gba3d {

class WorldLighting {
public:
    void set_room(godot::DirectionalLight3D* sun, godot::Environment* env, bool indoors) const;
    /// Shade instantiated models without modifying the GLB shared with other views.
    void shade(godot::Node* node, bool character = false);
    godot::Ref<godot::Material> paint(const godot::Ref<godot::Mesh>& mesh, const godot::Ref<godot::Material>& source,
                                     bool character = false);

    godot::MeshInstance3D* foot_shadow();

private:
    godot::Ref<godot::PlaneMesh> shadow_mesh_;
    using Surface = std::pair<godot::Ref<godot::Mesh>, godot::Ref<godot::Material>>;
    std::map<Surface, godot::Ref<godot::Material>> materials_;
};

/// One filtered channel for the ground under stationary objects. Bake at map
/// rebuild so the shade follows slopes and needs no per-tree draw calls.
class GroundShade {
public:
    GroundShade(int x, int z, int width, int depth);
    /// A rounded footprint in tile units. Zero half extents make a circular patch.
    void stamp(godot::Vector3 centre, float half_x, float half_z, float reach);
    godot::Ref<godot::ImageTexture> texture() const;

private:
    int x_, z_, width_, depth_;
    godot::PackedByteArray shade_;
};

}  // namespace gba3d
