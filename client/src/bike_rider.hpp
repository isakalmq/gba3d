// A rider pedalling: the feet follow a mount's pedals round and the hands hold its grips.
//
// The character sits on the mount in a still pose (CharacterModel::mount). Its rig moves its
// feet by themselves, as the pack's clips key them, so each leg and arm is bent to reach here:
// two bones from a fixed joint to a target, the knee or elbow towards a side (bend_limb).
#pragma once

#include <godot_cpp/classes/node3d.hpp>
#include <godot_cpp/classes/skeleton3d.hpp>

namespace gba3d {

/// Where the middle joint of a limb goes: from `root`, bones of length `upper` and `lower`
/// reach for `target` (or as far towards it as they can), bent towards `pole`.
godot::Vector3 bend_limb(godot::Vector3 root, godot::Vector3 target, float upper, float lower, godot::Vector3 pole);

class BikeRider {
public:
    /// Takes the seated pose of `skeleton`, whose space `to_skeleton` leads to from the space
    /// the mount stands in. Does nothing for a mount without pedals (the bird) or another rig.
    void sit(godot::Skeleton3D* skeleton, const godot::Transform3D& to_skeleton, godot::Node3D* mount);
    /// Turns the cranks to `angle` (radians, forward) and poses the rider with them. Only in
    /// the scene tree: outside it the skeleton doesn't carry a bone's pose on to the next.
    void pedal(float angle);
    void clear() { skeleton_ = nullptr; }

private:
    struct Limb {
        int upper = -1, lower = -1, end = -1;   // the bones, and the one at the limb's end
        float upper_length = 0, lower_length = 0;
    };
    Limb limb(const char* upper, const char* lower, const char* end) const;
    void reach(const Limb& limb, godot::Vector3 target, godot::Vector3 pole);
    /// Turns a bone about its joint so that it points at `at` (bones point along their Y).
    void aim(int bone, godot::Vector3 at);
    /// Puts a bone at a pose in the skeleton's space.
    void place(int bone, const godot::Transform3D& pose);

    godot::Skeleton3D* skeleton_ = nullptr;
    godot::Transform3D to_skeleton_;
    godot::Node3D* cranks_ = nullptr;
    godot::Node3D* pedals_[2] = {nullptr, nullptr};   // left, right
    godot::Vector3 pedal_rest_[2];                    // from the cranks' middle
    godot::Vector3 grips_[2];                         // in the skeleton's space
    int hips_ = -1, neck_ = -1;
    godot::Transform3D seated_;   // the hips on the saddle, leaning over the handlebar
    godot::Basis head_up_;        // the neck as it was before the lean
    Limb legs_[2], arms_[2];
    godot::Quaternion foot_level_[2];   // the feet flat on the ground, as the rig rests
};

}  // namespace gba3d
