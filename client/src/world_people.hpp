// The people of the 3D view: the player and the NPCs, from the Presentation's tracks, what they
// ride, the bird of Fly and the Pokémon of Surf.
#pragma once

#include <map>
#include <optional>
#include <string>
#include <vector>

#include <godot_cpp/classes/label3d.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/node3d.hpp>
#include <godot_cpp/classes/shader_material.hpp>

#include "characters.hpp"
#include "map_grid.hpp"
#include "presentation.hpp"
#include "world_ground.hpp"
#include "world_lighting.hpp"
#include "world_models.hpp"

namespace gba3d {

class GameSession;
class CharacterModel;

class WorldPeople {
public:
    WorldPeople(WorldModels& models, WorldLighting& lighting) : models_(models), lighting_(lighting) {}
    /// Force a player model (file name in assets/quaternius_characters); empty = by the save's gender.
    std::string player_model_override;
    /// Draw characters with the generated models (assets/characters/generated) where there is one.
    bool generated_characters = false;
    /// The player's current animation (for the HUD); empty when drawn as a capsule.
    const std::string& player_animation() const { return player_animation_; }

    /// Everyone at `frame`, standing on `ground`, under `parent`. `grid` is the live one, or null.
    void update(const GameSession& session, const emerald::MapGrid* grid, const WorldGround& ground, double frame,
                double delta, godot::Node* parent);

private:
    /// One drawn person: an animated character when their sprite has a look in characters,
    /// a thing that is never animated (a still look), else a capsule with a nose. The label
    /// shows an NPC's local id.
    struct Person {
        godot::Node3D* root = nullptr;
        CharacterModel* model = nullptr;
        godot::Node3D* thing = nullptr;
        godot::MeshInstance3D* shadow = nullptr;
        godot::MeshInstance3D* body = nullptr;
        godot::Label3D* label = nullptr;
        godot::Label3D* emote = nullptr;            // the "!" or "?" that pops up over their head
        godot::MeshInstance3D* heart = nullptr;     // the same for a heart, made when it is first shown
        std::optional<CharacterLook> look;
        std::string mount;
        std::optional<float> yaw;  // which way a thing that turns faces
        /// Their models' painted materials (WorldLighting::paint, their own but for the bike's),
        /// and how much higher they stand in the reflection's pass (ReflectionLift).
        std::vector<godot::Ref<godot::ShaderMaterial>> paints;
        float lift = -1;
    };

    static float head_height(const Person& p);
    Person make_person(const std::optional<CharacterLook>& look, const std::string& mount, godot::Node* parent);
    /// The track's person, made anew when their sprite or what they ride changed.
    Person& person_for(int slot, const GameSession& session, const Presentation::Track& t, godot::Node* parent);
    /// The icon over their head.
    void update_emote(Person& p, const Presentation::Track& t, double frame);
    /// What people are drawn from: the game, the map they are on, and when.
    struct Moment {
        const GameSession& session;
        const emerald::MapGrid* grid;
        const WorldGround& ground;
        double frame, delta;
    };
    void update_person(Person& p, const Presentation::Track& t, const Moment& now, godot::Node* parent);
    float standing_height(const Presentation::Track& t, TileVec at, const Moment& now) const;
    void lift_reflection(Person& p, const Presentation::Track& t, const Moment& now);
    void pose(Person& p, const Presentation::Track& t, const Moment& now);
    /// What the player rides (a model under assets/: the bike, say), or nothing. What someone
    /// else rides is in their look.
    std::string player_mount(const GameSession& session) const;
    std::optional<CharacterLook> look_for(const GameSession& session, const Presentation::Track& t) const;
    /// Fly's bird (Snapshot::fly): drawn where the game shows it, or carrying the player.
    void update_fly_bird(const GameSession& session, Person& player, godot::Vector3 at, double delta,
                         godot::Node* parent);
    /// The Pokémon the player surfs on (Snapshot::surf_mount) while they jump onto it or off it.
    /// Ridden, it is their mount.
    void update_surf_mount(const GameSession& session, const emerald::MapGrid* grid, const WorldGround& ground,
                           double frame, godot::Node* parent);

    WorldModels& models_;
    WorldLighting& lighting_;
    std::map<int, Person> people_;
    std::string player_animation_;
    godot::Node3D* bird_ = nullptr;
    godot::Vector3 bird_last_;
    bool bird_last_set_ = false;
    float bird_yaw_ = 0;
    double bird_time_ = 0;
    godot::Node3D* surf_mount_ = nullptr;
};

}  // namespace gba3d
