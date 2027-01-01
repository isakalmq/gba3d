#pragma once

#include "world_plan.hpp"

namespace gba3d {

/// Encode the quarter tiles for the terrain mesh and shaders. Takes ownership of ground.ground.
void prepare_ground_materials(WorldPlan& plan, const emerald::Game& game, const emerald::TerrainMap& facts,
                              emerald::TerrainPlan& ground);

/// After mesh selection, reuse edge textures only when the mesh and the quarter tiles agree.
void prepare_ground_edges(WorldPlan& plan, const emerald::Game& game, int x0, int y0, const WorldPlan* previous);

}  // namespace gba3d
