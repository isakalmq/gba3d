// The marks people left (Snapshot::marks): footprints and tire tracks pressed into the ground
// (assets/terrain/ground_marks.gdshader), ripples on the water (ripples.gdshader).
#pragma once

#include <vector>

#include <godot_cpp/classes/multi_mesh_instance3d.hpp>
#include <godot_cpp/classes/shader_material.hpp>

#include "map_grid.hpp"
#include "snapshot.hpp"
#include "world_ground.hpp"

namespace gba3d {

/// Give a material of the rings on water (ripples.gdshader's coast uniforms) the water's coast, null for none.
void keep_to_coast(const godot::Ref<godot::ShaderMaterial>& rings, const godot::Ref<godot::ShaderMaterial>& water);

class WorldMarks {
public:
    /// Draws them under `parent`, `since` frames after the snapshot. `water` is the water's material
    /// (null for none): its coast keeps the ripples inside.
    void update(const std::vector<emerald::GroundMark>& marks, float since, const emerald::MapGrid* grid,
                const WorldGround& ground, const godot::Ref<godot::ShaderMaterial>& water, godot::Node* parent);

private:
    /// One batch in the ground, one on the water.
    godot::MultiMeshInstance3D* marks_[2] = {nullptr, nullptr};
    /// The water material that the ripples last took the coast from.
    const godot::ShaderMaterial* ripples_water_ = nullptr;
};

}  // namespace gba3d
