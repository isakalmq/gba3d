// The ground, cliffs and water of the 3D view: the plan's terrain mesh and the materials that
// draw it and everything that runs into it (assets/terrain).
#pragma once

#include <map>
#include <string>
#include <vector>

#include <godot_cpp/classes/image_texture.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/shader_material.hpp>
#include <godot_cpp/classes/texture2d.hpp>

#include "map_grid.hpp"
#include "world_plan.hpp"

namespace gba3d {

class WorldTerrain {
public:
    /// Sets the materials up for a plan of `grid` and adds the terrain's node under `parent`,
    /// unless it kept the last one. `world_offset` is where map coordinates (0, 0) and height 0
    /// lie in the world; the water and the puddles show `reflection`.
    void build(const WorldPlan& plan, const emerald::MapGrid& grid, godot::Vector3 world_offset,
               const godot::Ref<godot::Texture2D>& reflection, godot::Node3D* parent);
    /// Optional lawn shade and decorative scenes in map coordinates.
    void landscape(const emerald::MapGrid& grid, const std::string& map, godot::Node3D* parent, bool enabled);
    /// Before a rebuild: forgets the water, and the terrain's node unless it is kept.
    void clear(bool keep_node);
    /// The terrain mesh's node, or null.
    godot::Node* node() const { return node_; }
    /// The water's material (water.gdshader), null without water: reflections, and the coast
    /// ripples keep inside.
    const godot::Ref<godot::ShaderMaterial>& water() const { return water_; }
    /// The puddles' material (puddle_ground.gdshader), null before the first map. It has their outlines also
    /// where no ground is drawn.
    const godot::Ref<godot::ShaderMaterial>& puddle() const { return puddle_; }
    bool has_puddles() const { return has_puddles_; }
    /// Goes up whenever the water and the puddles are others than before.
    int builds() const { return builds_; }
    /// Materials of models that are ground, by the name their glb gives them, and what draws them instead
    /// with the terrain's ground around them, so they run into it. Empty until a terrain is built.
    using Grounds = std::map<std::string, godot::Ref<godot::ShaderMaterial>>;
    const Grounds& grounds() const { return grounds_; }

private:
    /// Every material that shows the ground: the terrain's, the water's if there is any, and grounds().
    std::vector<godot::Ref<godot::ShaderMaterial>> land() const;
    /// The ground's textures, for the terrain and everything that runs into it.
    void set_ground(const WorldPlan& plan, godot::Vector3 world_offset);
    void set_puddles(const WorldPlan& plan, const emerald::MapGrid& grid, godot::Vector3 world_offset,
                     const godot::Ref<godot::Texture2D>& reflection);

    godot::Node* node_ = nullptr;
    int builds_ = 0;
    bool has_puddles_ = false;
    godot::Ref<godot::ShaderMaterial> water_, terrain_, puddle_;
    Grounds grounds_;   // puddle_ is one of them
    /// The ground colours the materials read, one texel per quarter tile of the terrain's region.
    godot::Ref<godot::ImageTexture> ground_texture_;
};

}  // namespace gba3d
