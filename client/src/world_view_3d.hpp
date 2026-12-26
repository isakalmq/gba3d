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

#include <map>
#include <optional>
#include <string>
#include <vector>

#include <godot_cpp/classes/camera3d.hpp>
#include <godot_cpp/classes/directional_light3d.hpp>
#include <godot_cpp/classes/environment.hpp>
#include <godot_cpp/classes/input_event.hpp>
#include <godot_cpp/classes/image_texture.hpp>
#include <godot_cpp/classes/label3d.hpp>
#include <godot_cpp/classes/mesh.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/multi_mesh_instance3d.hpp>
#include <godot_cpp/classes/node3d.hpp>
#include <godot_cpp/classes/packed_scene.hpp>
#include <godot_cpp/classes/shader_material.hpp>
#include <godot_cpp/classes/sub_viewport.hpp>

#include "characters.hpp"
#include "data.hpp"
#include "map_grid.hpp"
#include "presentation.hpp"
#include "world_plan.hpp"
#include "world_lighting.hpp"

namespace gba3d {

class GameSession;
class CharacterModel;

class WorldView3D : public godot::Node3D {
    GDCLASS(WorldView3D, godot::Node3D)

public:
    GameSession* session = nullptr;
    /// Camera distance multiplier on top of the GBA-sized framing (mouse wheel), 0.6 .. 4.
    float zoom = 1.f;
    /// Force a player model (file name in assets/quaternius_characters); empty = by the save's gender.
    std::string player_model_override;
    /// Draw characters with the generated models (assets/characters/generated) where there is one.
    bool generated_characters = false;
    /// The player's current animation (for the HUD); empty when drawn as a capsule.
    const std::string& player_animation() const { return player_animation_; }

    static float yaw(emerald::Dir d);

    /// Show a map on its own, without a game (session null): its ground, terrain and
    /// props, no people. For rendering maps offline (MapRenderer).
    void show_map(const emerald::MapGrid& grid, const std::string& map_name);
    /// The ground height of each tile of the map show_map was given (its own tiles, row by
    /// row), as the 3D view stands it.
    std::vector<float> map_ground() const;
    godot::Camera3D* camera() const { return camera_; }
    godot::DirectionalLight3D* sun() const { return sun_; }
    godot::Environment* environment() const { return env_.ptr(); }

    void _ready() override;
    void _process(double delta) override;
    void _unhandled_input(const godot::Ref<godot::InputEvent>& event) override;

protected:
    static void _bind_methods() {}

private:
    struct Model {
        godot::Ref<godot::Mesh> mesh;
        godot::Transform3D local;
    };
    /// One drawn person: an animated character when their sprite has a look in characters,
    /// else a capsule with a nose. The label shows an NPC's local id.
    struct Person {
        godot::Node3D* root = nullptr;
        CharacterModel* model = nullptr;
        godot::MeshInstance3D* shadow = nullptr;
        godot::MeshInstance3D* body = nullptr;
        godot::Label3D* label = nullptr;
        std::optional<CharacterLook> look;
        std::string mount;
        /// Their models' painted materials (WorldLighting::paint, their own but for the bike's),
        /// and how much higher they stand in the reflection's pass (ReflectionLift).
        std::vector<godot::Ref<godot::ShaderMaterial>> paints;
        float lift = -1;
    };

    const Model* model(const std::string& name);
    void place_scene(const std::string& name, const godot::Transform3D& xf, const char* dir);
    godot::Node3D* instance_scene(const std::string& name, const char* dir);
    /// A door of a placed model: a mesh named door_swing_<side> (hinged on that side as seen
    /// from the front, at its origin, and opening inwards) or door_slide_<side> (sliding its
    /// own width that way, into the wall; door_slide_up its own height) or door_narrow_<side>
    /// (narrowing towards its origin on that side, for a plain pane whose wall is too short to
    /// slide into).
    /// See tools/blender/overworld/README.md, Doors.
    struct DoorLeaf {
        godot::Node3D* node = nullptr;
        godot::Transform3D closed;
        int x = 0, y = 0; // the map tile it stands on
        float turn = 0; // how far it swings, in radians
        godot::Vector3 slide; // or slides, along its own axes
        bool narrow = false; // or narrows to nothing, about its origin
        float open = 0; // as drawn now
    };
    /// Finds the doors under a placed model's node; `xf` is the node's place in the world.
    void find_doors(godot::Node* node, const godot::Transform3D& xf);
    /// Opens and closes them as the game does its own (Presentation::door_open).
    void update_doors(double frame);
    void build_room(const struct RoomFile& room);
    /// Builds the world around the session's live grid (widened with the connected maps).
    /// The live world: the bridge's widened grid of the map the game has loaded.
    void build_world(const emerald::MapGrid& grid);
    void rebuild(const emerald::MapGrid& grid, const std::string& map_name);
    /// Frees the built world's nodes but `keep` (the terrain's, or none).
    void clear_tiles(godot::Node* keep);
    /// The nodes of a plan (world_plan.hpp) of `grid`, under tiles_.
    void build(const struct WorldPlan& plan, const emerald::MapGrid& grid);
    Person make_person(const std::optional<CharacterLook>& look, const std::string& mount);
    /// What the object rides (a model under assets/: the player's bike), or nothing.
    std::string mount_for(const Presentation::Track& t) const;
    std::optional<CharacterLook> look_for(const Presentation::Track& t) const;
    /// Fly's bird (Snapshot::fly): drawn where the game shows it, or carrying the player.
    void update_fly_bird(Person& player, godot::Vector3 at, double delta);
    /// The marks people left (Snapshot::marks): footprints and tire tracks pressed into the
    /// ground (assets/terrain/ground_marks.gdshader), ripples on the water (ripples.gdshader).
    void update_marks(const emerald::MapGrid* grid, double frame);
    godot::Vector3 camera_offset() const;
    /// How high the ground of tile (x, y) (map coordinates) stands: its solved height where
    /// the map has them (heights_map_), else from the game's elevation.
    float ground(const emerald::MapGrid& grid, int x, int y) const;
    /// The ground under a point between tiles (tile coordinates, as tracks give them),
    /// blended between the tiles around it, so people walk smoothly up and down. On an
    /// object people stand higher on (ObjectType::stand_height: stairs, a bridge's deck), that
    /// much higher, unless they are `afloat` (surfing beneath a bridge). Where a bridge people
    /// also pass under covers the ground (WorldPlan::decks), `level` says which they are on
    /// (Presentation::Track::level); none: the ground below.
    /// What gives under them (Presentation::float_top) is as high as it is just now, or, `at_rest`,
    /// as with nobody on it.
    float ground_at(const emerald::MapGrid& grid, godot::Vector2 pos, bool afloat = false,
                    std::optional<int> level = std::nullopt, bool at_rest = false) const;

    /// Still water mirrors the world where the game draws reflections (WorldPlan::reflections):
    /// a second camera, mirrored in the water's surface, draws the world into reflection_view_
    /// for the water shader. Only while such water is near what the camera looks at.
    void update_reflection();
    godot::SubViewport* reflection_view_ = nullptr;
    godot::Camera3D* reflection_camera_ = nullptr;
    godot::DirectionalLight3D* reflection_sun_ = nullptr; // the sun without its shadows
    std::vector<WorldPlan::Reflection> reflections_;
    /// The water's material (water.gdshader): reflections, and the coast ripples keep inside.
    godot::Ref<godot::ShaderMaterial> water_material_;
    godot::Ref<godot::Environment> reflection_env_; // the world's, with a clear background

    WorldLighting lighting_;
    godot::Camera3D* camera_ = nullptr;
    godot::Vector3 camera_focus_;
    bool camera_ready_ = false, indoors_ = false;
    godot::Node3D* tiles_ = nullptr;
    godot::Ref<godot::Environment> env_;
    godot::DirectionalLight3D* sun_ = nullptr;
    std::map<int, Person> people_;
    std::vector<DoorLeaf> doors_;
    /// The nodes of one log of what floats (WorldPlan::floats), moved every frame.
    struct FloatNodes {
        size_t body = 0, log = 0; // of plan_->floats
        godot::Node3D *trunk = nullptr, *foam = nullptr, *deep = nullptr;
    };
    std::vector<FloatNodes> floats_;
    /// Lays them as they are at `frame` (Presentation::float_pose).
    void update_floats(double frame);
    std::optional<emerald::MapGrid> built_grid_; // what build_world built
    int built_version_ = -1;
    /// The map whose solved heights the ground uses (game_->heights); empty: none.
    std::string heights_map_;
    /// How high the ground stands, from the last plan.
    GroundHeights ground_;
    /// The plan built last (none in a room), and the node of its terrain mesh: a rebuild after
    /// a metatile change plans from it and keeps the node when the mesh stayed the same.
    std::optional<WorldPlan> plan_;
    godot::Node* terrain_node_ = nullptr;
    /// Tiles (map coordinates) where people stand above the ground (ObjectType::stand_height)
    std::map<std::pair<int, int>, float> stand_heights_;
    std::optional<emerald::MapGrid> static_grid_; // the map show_map was given
    const emerald::Game* game_ = nullptr; // the game of the grid last built (rebuild)
    /// Where map coordinates (0, 0) of the map built last (built_map_: group, num) lie in a
    /// world that carries on across connections; props are seeded in world coordinates.
    std::pair<int, int> origin_{0, 0};
    std::pair<int, int> built_map_{-1, -1};
    std::string built_map_name_;
    /// Where height 0 of the built map's heights lies in that world, in world units.
    float origin_height_ = 0;
    godot::Ref<godot::ShaderMaterial> terrain_material_; // the terrain's (assets/terrain)
    /// The ground's look for models standing in it (assets/terrain/ground.gdshader), and
    /// the ground colours it reads, one texel per quarter tile of the terrain's region.
    godot::Ref<godot::ShaderMaterial> ground_material_;
    godot::Ref<godot::ImageTexture> ground_texture_;
    /// MultiMesh props share a painted copy, with ground surfaces using the terrain shader.
    godot::Ref<godot::Mesh> painted(const WorldPlan::Batch& batch, const godot::Ref<godot::Mesh>& mesh);
    std::map<std::string, godot::Ref<godot::Mesh>> painted_[2]; // without / with terrain coverage
    std::string player_animation_;
    /// The marks' batches: in the ground, on the water.
    godot::MultiMeshInstance3D* marks_[2] = {nullptr, nullptr};
    /// The water material (water_material_) that the ripples last took the coast from.
    const godot::ShaderMaterial* ripples_water_ = nullptr;
    godot::Node3D* bird_ = nullptr;
    godot::Vector3 bird_last_;
    bool bird_last_set_ = false;
    float bird_yaw_ = 0;
    double bird_time_ = 0;
    std::map<std::string, std::optional<Model>> models_;
    std::map<std::string, godot::Ref<godot::PackedScene>> scenes_;
};

} // namespace gba3d
