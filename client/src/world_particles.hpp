// What flies from the Presentation's bursts in the 3D view: drops, dust, ash, leaves, bubbles and sparkles, all in
// one batch (assets/particles/particles.gdshader). How each looks is in particle_look.hpp.
#pragma once

#include <vector>

#include <godot_cpp/classes/multi_mesh_instance3d.hpp>

#include "map_grid.hpp"
#include "particle_look.hpp"
#include "presentation.hpp"
#include "world_ground.hpp"

namespace gba3d {

class WorldParticles {
public:
    /// Reads the looks and makes its node under the view.
    void setup(godot::Node* parent);
    void update(const Presentation& presentation, double frame, const emerald::MapGrid* grid,
                const WorldGround& ground);

private:
    ParticleLooks looks_;
    godot::MultiMeshInstance3D* node_ = nullptr;
    std::vector<Particle> flying_;   // kept for its memory
};

}  // namespace gba3d
