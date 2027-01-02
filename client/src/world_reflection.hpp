// Still water mirrors the world where the game draws reflections (WorldPlan::reflections):
// a second camera, mirrored in the water's surface, draws the people into a picture for the
// water's shader. Only while such water is near what the camera looks at. In some weather the
// game mirrors clouds there too, which the water's shaders draw themselves.
#pragma once

#include <cstdint>
#include <vector>

#include <godot_cpp/classes/camera3d.hpp>
#include <godot_cpp/classes/directional_light3d.hpp>
#include <godot_cpp/classes/environment.hpp>
#include <godot_cpp/classes/shader_material.hpp>
#include <godot_cpp/classes/sub_viewport.hpp>
#include <godot_cpp/classes/viewport_texture.hpp>

#include "snapshot.hpp"
#include "world_plan.hpp"

namespace gba3d {

/// Render layers that say which camera draws. The reflection's camera sees only people
/// (People, which their models are on besides layer 1) and the shadowless sun on
/// ReflectionSun, as the GBA reflects only sprites; only the view's own camera sees the sun on
/// ViewSun. ReflectionPass is on no node: the people's shader reads it from
/// CAMERA_VISIBLE_LAYERS (assets/lighting/paint.gdshaderinc).
inline constexpr uint32_t People = 1u << 1, ReflectionPass = 1u << 19, ReflectionSun = 1u << 18, ViewSun = 1u << 17;

class WorldReflection {
public:
    /// Adds its camera and light under the view.
    void setup(godot::Node* parent);
    /// The world was rebuilt: the sky and light it is seen in, without the background.
    void set_environment(const godot::Ref<godot::Environment>& env);
    /// The light of the sky changed (the weather).
    void set_ambient(godot::Color colour, float energy);
    /// The water that mirrors (its materials, null for one the map has none of) and where it lies.
    void set_water(std::vector<godot::Ref<godot::ShaderMaterial>> waters, std::vector<WorldPlan::Reflection> spots);
    /// The picture, for the water's shader.
    godot::Ref<godot::Texture2D> texture() const { return view_->get_texture(); }
    /// Follows the view's camera, at its zoom, and its sun.
    void update(const godot::Camera3D* camera, const godot::DirectionalLight3D* sun, float zoom);
    /// The clouds the game mirrors in still water (assets/terrain/clouds.gdshaderinc draws them),
    /// `since` frames after the snapshot.
    void set_clouds(const emerald::CloudReflections& clouds, float since);
    /// The view isn't on screen: draw no picture until the next update.
    void pause() { view_->set_update_mode(godot::SubViewport::UPDATE_DISABLED); }

private:
    /// Sets a parameter of every water's shader.
    void set_waters(const char* name, float value) const;

    godot::SubViewport* view_ = nullptr;
    godot::Camera3D* camera_ = nullptr;
    godot::DirectionalLight3D* sun_ = nullptr;  // the sun without its shadows
    std::vector<WorldPlan::Reflection> spots_;
    std::vector<godot::Ref<godot::ShaderMaterial>> waters_;
    godot::Ref<godot::Environment> env_;
    /// What the shaders have now: none, as the project's settings start them.
    godot::Projection clouds_{godot::Vector4(), godot::Vector4(), godot::Vector4(), godot::Vector4()};
};

}  // namespace gba3d
