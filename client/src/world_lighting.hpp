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
#include <godot_cpp/classes/texture2d.hpp>
#include <godot_cpp/variant/vector4.hpp>

#include "heights.hpp"
#include "objects.hpp"
#include "weather_look.hpp"

namespace gba3d {

class WorldLighting {
public:
    void set_room(godot::DirectionalLight3D* sun, godot::Environment* env, bool indoors) const;
    /// The light of set_room as the weather turns it.
    void set_weather(godot::DirectionalLight3D* sun, godot::Environment* env, bool indoors,
                     const LightTint& tint) const;
    /// Whose model it is: a thing's, what someone rides, or a character's.
    enum class Of { Thing, Mount, Character };

    /// Shade instantiated models without modifying the GLB shared with other views. A person
    /// (a character, or what they ride) gets materials of its own that the water's reflection
    /// can lift (paint_person.gdshader, or paint_figure.gdshader for a generated one; WorldPeople's ReflectionLift).
    void shade(godot::Node* node, Of of = Of::Thing);
    godot::Ref<godot::Material> paint(const godot::Ref<godot::Mesh>& mesh, const godot::Ref<godot::Material>& source,
                                      Of of = Of::Thing);
    /// The paint of rock in the colours of a cliff's style (paint_rock.gdshader).
    godot::Ref<godot::Material> rock(const godot::Ref<godot::Mesh>& mesh, const godot::Ref<godot::Material>& source,
                                     const emerald::TerrainStyle& style);
    /// The paint of a plant that sways in the wind as the game's frames of it do, above the
    /// height `from` (paint_sway.gdshader). How many steps late a plant is, is its instance's custom data. Its materials are single-sided and painted.
    godot::Ref<godot::Material> sway(const godot::Ref<godot::Mesh>& mesh, const godot::Ref<godot::Material>& source,
                                     const emerald::Sway& sway, float from);

    /// The light of a sunlit room, baked by tools/blender/interior/room.py.
    struct BakedLight {
        godot::Ref<godot::Texture2D> image;
        float range = 1.f; // the brightest light the image holds
    };
    /// Paint a mesh with its baked light only (baked.gdshader). `place` is its rectangle in the
    /// image: x, y, width, height. The meshes cast no shadows: theirs are in the image.
    void bake(godot::MeshInstance3D* mi, const BakedLight& light, const godot::Vector4& place) const;

    godot::MeshInstance3D* foot_shadow();

private:
    godot::Ref<godot::PlaneMesh> shadow_mesh_;
    using Surface = std::pair<godot::Ref<godot::Mesh>, godot::Ref<godot::Material>>;
    std::map<Surface, godot::Ref<godot::Material>> materials_;
};

} // namespace gba3d
