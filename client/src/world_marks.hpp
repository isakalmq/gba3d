// The marks people left (Snapshot::marks): footprints and tire tracks pressed into the ground
// (assets/terrain/ground_marks.gdshader), ripples on the water (ripples.gdshader).
#pragma once

#include <vector>

#include <godot_cpp/classes/multi_mesh_instance3d.hpp>
#include <godot_cpp/classes/shader_material.hpp>

#include "map_grid.hpp"
#include "snapshot.hpp"
#include "world_ground.hpp"
#include "world_terrain.hpp"

namespace gba3d {

/// Gives a material of the rings on water (assets/terrain/rings_on_water.gdshaderinc) the terrain's coast and
/// the outlines of its puddles.
void keep_to_water(const godot::Ref<godot::ShaderMaterial>& rings, const WorldTerrain& terrain);

class WorldMarks {
public:
    /// Draws them under `parent`, `since` frames after the snapshot. The ripples keep
    /// inside the water of `terrain`.
    void update(const std::vector<emerald::GroundMark>& marks, float since, const emerald::MapGrid* grid,
                const WorldGround& ground, const WorldTerrain& terrain, godot::Node* parent);

private:
    /// One batch in the ground, one on the water.
    godot::MultiMeshInstance3D* marks_[2] = {nullptr, nullptr};
    /// The build of the terrain that the ripples last took the water from.
    int ripples_build_ = -1;
};

}  // namespace gba3d
