// The weather over the 3D view (Snapshot::weather): rain in the air and what it does where it
// lands, falling ash, a sandstorm's grains and dust, fog, and what floats under water. WorldLighting turns the light for it; how it all looks is in weather_look.hpp.
#pragma once

#include <random>

#include <godot_cpp/classes/camera3d.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/multi_mesh_instance3d.hpp>
#include <godot_cpp/classes/shader_material.hpp>

#include "map_grid.hpp"
#include "weather_look.hpp"
#include "world_ground.hpp"

namespace gba3d {

class WorldWeather {
public:
    /// Reads the looks and makes its nodes under the view.
    void setup(godot::Node* parent);
    const WeatherLooks& looks() const { return looks_; }
    /// Draws it round `focus`, what the camera looks at. `water` is the water's material (null for
    /// none): its coast keeps the rings on the water.
    void update(const emerald::Weather& weather, const godot::Camera3D* camera, godot::Vector3 focus,
                const emerald::MapGrid* grid, const WorldGround& ground, const godot::Ref<godot::ShaderMaterial>& water,
                float delta);
    /// The world was built anew: what landed in the last one is gone.
    void clear();

private:
    /// Marks where drops land, used over and over.
    struct Landings {
        godot::MultiMeshInstance3D* node = nullptr;
        int next = 0;
    };
    void land(const emerald::MapGrid& grid, const WorldGround& ground, float x, float z);
    /// Fills the air round `focus` with `share` of what the look has, over `size` tiles of ground.
    void fly(godot::MultiMeshInstance3D* batch, const AirLook& look, float share, godot::Vector3 focus,
             godot::Vector2 size, float distance) const;
    /// Draws the veil over the picture, `haze` of it.
    void cover(const VeilLook& look, float haze, godot::Vector3 focus) const;
    void put(Landings& in, godot::Vector3 at, const godot::Color& custom) const;
    float random() { return std::uniform_real_distribution<float>(0, 1)(random_); }

    WeatherLooks looks_;
    godot::MultiMeshInstance3D *streaks_ = nullptr, *flakes_ = nullptr, *swirls_ = nullptr;
    godot::MeshInstance3D* veil_ = nullptr;
    Landings rings_, splashes_;
    const godot::ShaderMaterial* rings_water_ = nullptr; // the water the rings last took the coast from
    std::minstd_rand random_;
    float now_ = 0; // seconds, from 0 again now and then so the shaders' numbers stay exact
    float due_ = 0; // the landings owed, as a fraction of one
};

} // namespace gba3d
