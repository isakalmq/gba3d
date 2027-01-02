// Optional 3D layer: a 3D mirror of the overworld built from the same map grid and
// Presentation as the 2D view. What stands on the map (trees, flowers, signs, Littleroot's
// houses and lab, Oldale's houses, every town's Pokémon Center and Poké Mart) is found by
// emerald::ObjectMap and drawn with its type's model (native/data/object_types.json: our own
// models in assets/overworld, assets/nature and assets/littleroot, built in Blender by
// tools/blender/), or a crossed-out crate the size of its footprint for a type without one
// (docs/objects.md). Tall grass is ours too, at the places features::find finds it; the
// small tufts on plain grass are a Kenney Nature Kit model (CC0). Ledges are pieces of a kit
// (assets/overworld/ledges.glb, tools/blender/overworld/ledges.py), one per ledge tile as
// map_features/ledges describe it.
// Rooms with a room
// file (assets/interior/rooms/<MAP>.json, written by tools/blender/interior/room.py) are their
// furniture models instead of tile boxes. People are animated Quaternius characters (CC0)
// chosen by sprite in the game's looks file (characters.hpp), or capsules for sprites without one. Tiles come from the map grid (rebuilt when the host's
// grid version changes), people from Presentation tracks.
//
// Coordinates: tile (x, y) occupies world [x, x+1] x [y, y+1] on the XZ plane; +Z is south.
// The ground's height is the tile's solved height (emerald::Heights, half a unit per
// half-step) on maps that have one, with a plain cliff box wherever a tile stands above a
// neighbour; elsewhere it comes from the game's elevation.
#pragma once

#include <array>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include <godot_cpp/classes/camera3d.hpp>
#include <godot_cpp/classes/directional_light3d.hpp>
#include <godot_cpp/classes/environment.hpp>
#include <godot_cpp/classes/input_event.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/multi_mesh_instance3d.hpp>
#include <godot_cpp/classes/node3d.hpp>

#include "map_grid.hpp"
#include "world_doors.hpp"
#include "world_ground.hpp"
#include "world_lighting.hpp"
#include "world_marks.hpp"
#include "world_particles.hpp"
#include "world_models.hpp"
#include "world_people.hpp"
#include "world_plan.hpp"
#include "world_props.hpp"
#include "world_reflection.hpp"
#include "world_terrain.hpp"
#include "world_weather.hpp"

namespace gba3d {

class GameSession;

class WorldView3D : public godot::Node3D {
    GDCLASS(WorldView3D, godot::Node3D)

public:
    GameSession* session = nullptr;
    /// Camera distance multiplier on top of the GBA-sized framing (mouse wheel), 0.6 .. 4.
    float zoom = 1.f;
    /// Whether the view is on screen; when it isn't, nothing of it needs drawing.
    bool on_screen = true;
    /// The player and the NPCs, and how they are drawn.
    WorldPeople& people() { return people_; }

    static float yaw(emerald::Dir d);

    /// Show a map on its own, without a game (session null): its ground, terrain and
    /// props, no people. For rendering maps offline (MapRenderer).
    void show_map(const emerald::MapGrid& grid, const std::string& map_name);
    /// The ground height of each tile of the map show_map was given (its own tiles, row by
    /// row), as the 3D view stands it.
    std::vector<float> map_ground() const;
    /// How far below the horizon the game's camera looks at the map shown, in degrees: more
    /// steeply in a room.
    float camera_pitch() const;
    godot::Camera3D* camera() const { return camera_; }
    godot::DirectionalLight3D* sun() const { return sun_; }
    godot::Environment* environment() const { return env_.ptr(); }

    void _ready() override;
    void _process(double delta) override;
    void _unhandled_input(const godot::Ref<godot::InputEvent>& event) override;

protected:
    static void _bind_methods() {}

private:
    /// The live world: the bridge's widened grid of the map the game has loaded.
    void build_world(const emerald::MapGrid& grid);
    void rebuild(const emerald::MapGrid& grid, const std::string& map_name);
    /// Frees the built world's nodes, but for the terrain's with `keep_terrain`.
    void clear_tiles(bool keep_terrain);
    /// The tile (map coordinates) whose ground a point of the view shows, for the tile inspector.
    std::optional<std::pair<int, int>> tile_under(godot::Vector2 screen) const;
    /// How far from the camera the sun casts shadows: as far as the view shows ground.
    /// `offset` is the camera's place from the player.
    float shadow_reach(godot::Vector3 offset) const;
    godot::Vector3 camera_offset() const;
    /// Follow the player, smoothly.
    void update_camera(const Presentation& pres, const emerald::MapGrid* grid, double frame, double delta);
    /// Turn the light to the game's weather, or the debug mode's, and draw it.
    void update_weather(const emerald::MapGrid* grid, double delta);
    /// Mark the tile the inspector shows (GameSession::debug.picked).
    void update_pick_mark();
    /// Lay the debug mode's tile layer (GameSession::debug.layer) on the ground round the player.
    void update_layer(double delta);

    WorldLighting lighting_;
    WorldModels models_;
    WorldDoors doors_;
    WorldTerrain terrain_;
    bool scenery_enabled_ = true;
    WorldProps props_{models_, lighting_, doors_};
    WorldPeople people_{models_, lighting_};
    WorldMarks marks_;
    WorldParticles particles_;
    WorldReflection reflection_;
    WorldWeather weather_;
    WeatherEase weather_ease_;
    double weather_seconds_ = 0; // how long the debug mode's weather has been on
    /// How high the ground stands, from the last plan.
    WorldGround ground_;

    godot::Camera3D* camera_ = nullptr;
    godot::MeshInstance3D* pick_mark_ = nullptr;
    godot::MultiMeshInstance3D* layer_mesh_ = nullptr;
    using LayerKey = std::array<int, 4>; // layer, player x and y, grid version
    std::optional<LayerKey> layer_key_;
    double layer_age_ = 0;
    godot::Vector3 camera_focus_;
    bool camera_ready_ = false, indoors_ = false;
    godot::Node3D* tiles_ = nullptr;
    godot::Ref<godot::Environment> env_;
    godot::DirectionalLight3D* sun_ = nullptr;
    std::optional<emerald::MapGrid> built_grid_; // what build_world built
    int built_version_ = -1;
    /// The plan built last (none in a room): a rebuild after a metatile change plans from it and
    /// keeps the terrain's node when the mesh stayed the same.
    std::optional<WorldPlan> plan_;
    std::optional<emerald::MapGrid> static_grid_; // the map show_map was given
    const emerald::Game* game_ = nullptr; // the game of the grid last built (rebuild)
    /// Where map coordinates (0, 0) of the map built last (built_map_: group, num) lie in a
    /// world that carries on across connections; props are seeded in world coordinates.
    std::pair<int, int> origin_{0, 0};
    std::pair<int, int> built_map_{-1, -1};
    std::string built_map_name_;
    /// Where height 0 of the built map's heights lies in that world, in world units.
    float origin_height_ = 0;
};

} // namespace gba3d
