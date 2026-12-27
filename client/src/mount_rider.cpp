#include "mount_rider.hpp"

#include <algorithm>
#include <cmath>

#include <godot_cpp/core/math.hpp>

using namespace godot;

namespace gba3d {

namespace {

constexpr float Lean = 0.38f;        // how far the rider leans over a handlebar, radians
constexpr float GripSpread = 0.13f;  // the hands' distance from the handlebar's middle
constexpr float AnkleUp = 0.02f, AnkleBack = 0.06f;    // the ankle, over a pedal under the ball of the foot
constexpr float WristUp = 0.045f, WristBack = 0.055f;  // the wrist, over a grip in the fist
constexpr float LegReach = 0.97f; // of a leg's length: how far from the hip a resting foot goes, the knee a little bent
const char* Sides[2] = {"left", "right"};

} // namespace

Vector3 bend_limb(Vector3 root, Vector3 target, float upper, float lower, Vector3 pole) {
    Vector3 way = target - root;
    float far = way.length();
    if (far < 1e-5f) return root + pole.normalized() * upper;
    Vector3 along = way / far;
    // nearly straight at most, and never folded past what the bones allow
    far = std::clamp(far, std::abs(upper - lower) + 1e-4f, (upper + lower) * 0.999f);
    float a = (upper * upper - lower * lower + far * far) / (2 * far);
    float out = std::sqrt(std::max(0.f, upper * upper - a * a));
    Vector3 side = pole - along * pole.dot(along);
    if (side.length_squared() < 1e-8f) side = along.cross(Vector3(1, 0, 0));
    return root + along * a + side.normalized() * out;
}

MountRider::Limb MountRider::limb(const char* upper, const char* lower, const char* end) const {
    Limb l{skeleton_->find_bone(upper), skeleton_->find_bone(lower), skeleton_->find_bone(end)};
    if (l.upper < 0 || l.lower < 0 || l.end < 0) return {};
    auto at = [&](int bone) { return skeleton_->get_bone_global_rest(bone).origin; };
    l.upper_length = (at(l.lower) - at(l.upper)).length();
    l.lower_length = (at(l.end) - at(l.lower)).length();
    return l;
}

void MountRider::sit(Skeleton3D* skeleton, const Transform3D& to_skeleton, Node3D* mount) {
    skeleton_ = skeleton;
    to_skeleton_ = to_skeleton;
    if (!skeleton_) return;
    auto part = [&](const String& name) { return Object::cast_to<Node3D>(mount->find_child(name, true, false)); };
    cranks_ = part("cranks");
    auto* bar = part("grips");
    int hips = skeleton_->find_bone("Hips");
    const bool pedals = cranks_ && bar;
    bool whole = hips >= 0;
    for (int i = 0; i < 2; i++) {
        const String s = i == 0 ? "L" : "R";
        auto named = [&](const char* bone) { return (String(bone) + "." + s).utf8(); };
        // Godot's importer may turn the dots in the names into underscores
        auto either = [&](const char* a, const char* b, const char* c) {
            Limb l = limb(named(a).get_data(), named(b).get_data(), named(c).get_data());
            auto flat = [&](const char* bone) { return (String(bone) + "_" + s).utf8(); };
            return l.upper >= 0 ? l : limb(flat(a).get_data(), flat(b).get_data(), flat(c).get_data());
        };
        legs_[i] = either("UpperLeg", "LowerLeg", "Foot");
        arms_[i] = either("UpperArm", "LowerArm", "Fist");
        pedals_[i] = part(String("pedal_") + Sides[i]);
        auto* foot = part(String("foot_") + Sides[i]);
        auto* hand = part(String("hand_") + Sides[i]);
        whole = whole && (pedals ? pedals_[i] != nullptr : foot && hand) && legs_[i].upper >= 0 && arms_[i].upper >= 0;
        if (!whole) break;
        foot_level_[i] = skeleton_->get_bone_global_rest(legs_[i].end).basis.get_rotation_quaternion();
        if (pedals) {
            pedal_rest_[i] = pedals_[i]->get_position() - cranks_->get_position();
            const Vector3 wrist(i == 0 ? GripSpread : -GripSpread, WristUp, -WristBack);
            hands_[i] = to_skeleton_.xform(bar->get_position() + wrist);
        } else {
            feet_[i] = foot->get_position();
            hands_[i] = to_skeleton_.xform(hand->get_position());
        }
    }
    if (!whole) {
        skeleton_ = nullptr;
        return;
    }
    if (!pedals) cranks_ = nullptr;
    hips_ = hips;
    neck_ = skeleton_->find_bone("Neck");
    if (neck_ >= 0) head_up_ = skeleton_->get_bone_global_pose(neck_).basis;
    seated_ = skeleton_->get_bone_global_pose(hips);
    if (pedals) seated_.basis = Basis(Vector3(1, 0, 0), Lean) * seated_.basis;
}

void MountRider::pose(float angle) {
    if (!skeleton_) return;
    place(hips_, seated_);
    if (neck_ >= 0) { // looking ahead, not at the ground
        Transform3D neck = skeleton_->get_bone_global_pose(neck_);
        neck.basis = head_up_;
        place(neck_, neck);
    }
    for (int i = 0; i < 2; i++) reach(arms_[i], hands_[i], Vector3(i == 0 ? 0.7f : -0.7f, -1, -0.3f));
    if (cranks_) cranks_->set_rotation(Vector3(angle, 0, 0));
    for (int i = 0; i < 2; i++) {
        Vector3 foot;
        if (!cranks_) foot = within_reach(legs_[i], feet_[i]);
        else {
            Vector3 at = cranks_->get_position() + pedal_rest_[i].rotated(Vector3(1, 0, 0), angle);
            pedals_[i]->set_position(at);
            foot = at + Vector3(0, AnkleUp, -AnkleBack);
        }
        Vector3 ankle = to_skeleton_.xform(foot);
        reach(legs_[i], ankle, Vector3(i == 0 ? 0.25f : -0.25f, 0.4f, 1));
        place(legs_[i].end, Transform3D(Basis(foot_level_[i]), ankle));
    }
}

Vector3 MountRider::within_reach(const Limb& leg, Vector3 foot) const {
    const Transform3D to_mount = to_skeleton_.affine_inverse();
    const Vector3 hip = to_mount.xform(skeleton_->get_bone_global_pose(leg.upper).origin);
    const float most = LegReach * (leg.upper_length + leg.lower_length) * to_mount.basis.get_scale().y;
    const float down = foot.y - hip.y;
    const Vector3 along(foot.x - hip.x, 0, foot.z - hip.z);
    const float far = along.length(), level = std::sqrt(std::max(0.f, most * most - down * down));
    if (far <= level) return foot;
    return Vector3(hip.x, foot.y, hip.z) + along * (level / far);
}

void MountRider::reach(const Limb& l, Vector3 target, Vector3 pole) {
    Vector3 root = skeleton_->get_bone_global_pose(l.upper).origin;
    Vector3 middle = bend_limb(root, target, l.upper_length, l.lower_length, pole);
    aim(l.upper, middle);
    aim(l.lower, target);
}

void MountRider::aim(int bone, Vector3 at) {
    Transform3D pose = skeleton_->get_bone_global_pose(bone);
    Vector3 now = pose.basis.get_column(1).normalized(), want = (at - pose.origin).normalized();
    if (want.length_squared() < 0.5f) return;
    pose.basis = Basis(Quaternion(now, want)) * pose.basis;
    place(bone, pose);
}

void MountRider::place(int bone, const Transform3D& pose) {
    int parent = skeleton_->get_bone_parent(bone);
    Transform3D local = parent < 0 ? pose : skeleton_->get_bone_global_pose(parent).affine_inverse() * pose;
    skeleton_->set_bone_pose_position(bone, local.origin);
    skeleton_->set_bone_pose_rotation(bone, local.basis.get_rotation_quaternion());
}

} // namespace gba3d
