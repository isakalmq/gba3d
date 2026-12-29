// Everything a plan puts on the ground: the batches of props and blocks (trees, grass, ledges,
// marker boxes), whole models with parts of their own (buildings), what floats and what is scattered.
#pragma once

#include <map>
#include <string>
#include <vector>

#include <godot_cpp/classes/node3d.hpp>
#include <godot_cpp/classes/shader_material.hpp>

#include "presentation.hpp"
#include "world_doors.hpp"
#include "world_lighting.hpp"
#include "world_models.hpp"
#include "world_plan.hpp"
#include "world_terrain.hpp"

namespace gba3d {

class WorldProps {
public:
    WorldProps(WorldModels& models, WorldLighting& lighting, WorldDoors& doors)
        : models_(models), lighting_(lighting), doors_(doors) {}
    /// The nodes of a plan under `parent`, on a terrain already built.
    void build(const WorldPlan& plan, const WorldTerrain& terrain, godot::Node3D* parent);
    /// Before a rebuild: forgets the nodes, which their parent frees.
    void clear() { floats_.clear(), heaps_.clear(); }
    /// Lays the logs that float as they are at `frame` (Presentation::float_pose).
    void update_floats(const WorldPlan& plan, const Presentation& presentation, double frame);
    /// Scatters the heaps someone has jumped out of (Presentation::scattered).
    void update_heaps(const WorldPlan& plan, const Presentation& presentation, double frame);

private:
    struct Look {
        godot::Ref<godot::Mesh> mesh;
        godot::Ref<godot::Material> material;
        godot::Transform3D local;  // the prop's place within its model
    };
    /// What a batch is drawn with; none for a prop with no model. Ground surfaces of models use
    /// `ground` (WorldTerrain::ground), where it isn't null.
    std::optional<Look> look_of(const WorldPlan::Batch& batch, const godot::Ref<godot::ShaderMaterial>& ground);
    /// MultiMesh props share a painted copy, with ground surfaces using the terrain shader.
    godot::Ref<godot::Mesh> painted(const WorldPlan::Batch& batch, const godot::Ref<godot::Mesh>& mesh,
                                    const godot::Ref<godot::ShaderMaterial>& ground);
    void build_floats(const WorldPlan& plan, const godot::Ref<godot::ShaderMaterial>& ground, godot::Node3D* parent);
    void build_heaps(const WorldPlan& plan, const godot::Ref<godot::ShaderMaterial>& ground, godot::Node3D* parent);
    void build_batches(const WorldPlan& plan, const WorldTerrain& terrain,
                       const godot::Ref<godot::ShaderMaterial>& ground, godot::Node3D* parent);

    WorldModels& models_;
    WorldLighting& lighting_;
    WorldDoors& doors_;
    std::map<std::string, godot::Ref<godot::Mesh>> painted_[2];  // without / with terrain coverage
    /// The nodes of one log of what floats (WorldPlan::floats), moved every frame.
    struct FloatNodes {
        size_t body = 0, log = 0;  // of the plan's floats
        godot::Node3D *trunk = nullptr, *foam = nullptr, *deep = nullptr;
    };
    std::vector<FloatNodes> floats_;
    struct HeapNode {
        godot::Node3D* node = nullptr;
        godot::Transform3D whole;   // as it stands before anyone comes out of it
    };
    std::vector<HeapNode> heaps_;   // one for each of WorldPlan::heaps
};

}  // namespace gba3d
