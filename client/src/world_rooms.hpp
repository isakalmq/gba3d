// Rooms modelled piece by piece (tools/blender/interior): a room file (assets/interior/rooms/<MAP>.json,
// written by tools/blender/interior/room.py) says where each piece of furniture stands.
#pragma once

#include <map>
#include <optional>
#include <string>
#include <vector>

#include <godot_cpp/classes/directional_light3d.hpp>
#include <godot_cpp/classes/node3d.hpp>
#include <godot_cpp/variant/vector4.hpp>

#include "world_doors.hpp"
#include "world_lighting.hpp"
#include "world_models.hpp"

namespace gba3d {

struct RoomPiece {
    std::string name;
    godot::Vector3 position;
    float yaw = 0;
    /// Uniform scale about the piece's origin (optional; 1 when absent).
    float scale = 1.f;
    /// In a room with baked light: each mesh's place in its image, by the mesh's name.
    std::map<std::string, godot::Vector4> light;
};

/// A sunlit room's baked light (room.py): the image with the light on every surface, the
/// brightest light it holds, and the way its sun shines, for the people's shadows.
struct RoomLight {
    std::string image;
    float range = 1;
    godot::Vector3 sun;
};

/// The room's baked floor shading (room.py): a greyscale image multiplied over the floor
/// rectangle [x0, z0] .. [x1, z1], just above it.
struct FloorShade {
    std::string image;
    std::array<float, 4> rect{};
    float height = 0;
};

struct RoomFile {
    std::string map;
    std::vector<RoomPiece> pieces;
    std::optional<FloorShade> floor_shade;
    std::optional<RoomLight> light;
};

/// The room file for a map (named by the bridge's map name), or none: most maps have none and
/// are drawn from their tiles.
std::optional<RoomFile> load_room(const std::string& map);

/// Puts a room's pieces under `parent`. The sun turns to where the room's baked one shines from.
void build_room(const RoomFile& room, WorldModels& models, WorldLighting& lighting, WorldDoors& doors,
                godot::DirectionalLight3D* sun, godot::Node3D* parent);

}  // namespace gba3d
