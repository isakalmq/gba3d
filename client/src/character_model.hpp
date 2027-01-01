// An animated 3D character (Quaternius "Ultimate Animated Character Pack", CC0) that plays
// Idle / Walk / Run in step with the game. Used for the player and for every NPC that has
// a look in characters.hpp.
//
// The game only moves objects tile by tile. Each object's Presentation track says when a
// step started and how long it lasts (16 frames walking, 8 running, 32 for a ledge jump),
// so the animation follows the real movement: Walk or Run while a step is in progress,
// with playback speed matched to the step length so the feet keep pace, and Idle once the
// character has stood still for a few frames. The body turns smoothly toward the facing
// direction.
//
// A ledge jump shows the pack's Jump clip, but only its pose: the clip is a jump of its own
// (crouch, a leap of about its own height, a landing squash), while the hop itself is the
// game's (WorldView3D lifts the whole character along Presentation::Track::hop). So the clip's
// airborne part plays while the game's hop is in the air and its landing squash after, and
// the model is lowered by however far the clip lifts the lower foot, so the feet follow the
// game's hop and not the clip's.
//
// A look with a mount (the player's bike) puts that model under the character, turning with
// it: the character sits on it in the last pose of the pack's SitDown clip, hips on the mount's
// "saddle" mark, and the mount's "wheel_front" and "wheel_back" turn as far as the character
// moves. If the mount has pedals, the character pedals it, and if it has marks for the hands and
// feet (the Pokémon the player surfs on), they rest there (mount_rider.hpp). A mount with
// "wing_left" and "wing_right" (the bird the player flies on) flaps them.
//
// A generated character has expressions, as cells of its face's texture (EXPRESSIONS in
// tools/blender/characters/generate.py). They blink now and then, and look surprised while the game
// shows a "!" over their head.
#pragma once

#include <optional>
#include <string>
#include <vector>

#include <godot_cpp/classes/animation_player.hpp>
#include <godot_cpp/classes/node3d.hpp>
#include <godot_cpp/classes/shader_material.hpp>
#include <godot_cpp/classes/skeleton3d.hpp>

#include "characters.hpp"
#include "mount_rider.hpp"
#include "presentation.hpp"

namespace gba3d {

class WorldLighting;

class CharacterModel : public godot::Node3D {
    GDCLASS(CharacterModel, godot::Node3D)

public:
    static constexpr const char* Folder = "res://assets/quaternius_characters/";

    /// The look currently loaded (none before the first successful load).
    const std::optional<CharacterLook>& look() const { return look_; }
    std::string current_animation() const;

    bool load(const CharacterLook& look, WorldLighting& lighting, const std::string& mount = "");
    /// Drops the loaded model scenes (when the extension unloads).
    static void release_scenes();
    /// Called every rendered frame with the character's presentation track.
    void update_from(const Presentation::Track& t, double frame, double delta);
    /// Turn to this yaw at once (a rider faces where its mount flies, not the game's facing).
    void face(float yaw);
    /// Flap a model's "wing_left" and "wing_right" (if it has them), at time t in seconds.
    static void flap_wings(godot::Node3D* model, double t);

protected:
    static void _bind_methods() {}

private:
    /// The height of the lower foot in the model's own space, as posed now.
    float lower_foot() const;
    /// Seat the character on its mount: the sitting pose, with the hips on the saddle.
    void mount(const std::string& name);
    /// The cells of a generated face, in the texture's order.
    enum class Expression : int { Neutral, Happy, Surprised, Angry, Shut };
    static constexpr int ExpressionCount = 5;
    /// Find the materials that change with the expression.
    void find_face(godot::Node* node);
    void show(Expression e);
    void update_face(const Presentation::Track& t, double delta);
    /// Seated (see mount()): the wheels roll as far as the character moved.
    void ride(TileVec tile, double delta);

    std::optional<CharacterLook> look_;
    godot::AnimationPlayer* player_ = nullptr;
    godot::Node3D* model_ = nullptr;
    float yaw_ = 0;
    bool yaw_set_ = false;
    double still_since_ = -1;
    bool has_jump_ = false;
    godot::Skeleton3D* skeleton_ = nullptr;
    int foot_l_ = -1, foot_r_ = -1;
    float foot_rest_ = 0;   // the lower foot's height standing (model space)
    godot::Node3D* mount_ = nullptr;
    godot::Node3D* wheels_[2] = {nullptr, nullptr};
    float wheel_radius_ = 0.175f, wheel_turn_ = 0;
    MountRider rider_;
    float crank_turn_ = 0;
    double flap_time_ = 0;
    std::vector<godot::Ref<godot::ShaderMaterial>> faces_, eyes_;   // a generated character's own
    Expression expression_ = Expression::Neutral;
    double blink_in_ = 0;   // seconds until the next blink; below 0 the eyes are shut
    godot::Vector2 last_at_;
    bool last_at_set_ = false;
};

}  // namespace gba3d
