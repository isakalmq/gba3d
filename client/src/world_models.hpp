// The models the 3D view draws, loaded once each. Names are paths under assets/ without .glb.
#pragma once

#include <map>
#include <optional>
#include <string>

#include <godot_cpp/classes/mesh.hpp>
#include <godot_cpp/classes/node3d.hpp>
#include <godot_cpp/classes/packed_scene.hpp>

namespace gba3d {

/// Props and buildings: our overworld models (tools/blender/overworld) and, for grass, the Kenney
/// Nature Kit (CC0, see assets/kenney_nature/License.txt). What objects (trees, signs, buildings)
/// are drawn with is data (native/data/object_types.json), and which props go where is the plan's
/// (world_plan.cpp).
inline constexpr const char* Assets = "res://assets/";
/// Rooms: interiors modelled piece by piece (tools/blender/interior).
inline constexpr const char* InteriorAssets = "res://assets/interior/";

class WorldModels {
public:
    struct Model {
        godot::Ref<godot::Mesh> mesh;
        godot::Transform3D local;  // its place within the file
    };
    /// The mesh of a model, for drawing many of it: the file's first, or with "file#node" that
    /// node's. Null (with a warning, once) when there is none.
    const Model* mesh(const std::string& name);
    /// A new copy of a whole model, from a folder (Assets, InteriorAssets); null when there is none.
    godot::Node3D* instance(const std::string& name, const char* dir = Assets);

private:
    std::map<std::string, std::optional<Model>> models_;
    std::map<std::string, godot::Ref<godot::PackedScene>> scenes_;
};

}  // namespace gba3d
