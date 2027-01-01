#include "character_model.hpp"

#include <algorithm>
#include <map>

#include <godot_cpp/classes/animation.hpp>
#include <godot_cpp/classes/base_material3d.hpp>
#include <godot_cpp/classes/mesh.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/packed_scene.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/core/math.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

#include "world_lighting.hpp"
#include "world_view_3d.hpp"

using namespace godot;

namespace gba3d {

namespace {

// Playback speeds that keep the feet roughly in step with a 16-frame (walk) and an 8-frame
// (run) tile. Animation lengths: Walk 1.25 s, Run 0.875 s.
constexpr float WalkSpeed = 1.45f, RunSpeed = 1.25f;
constexpr float Turn = 6.2831853f;
constexpr float PedalGear = 0.4f;   // turns of a bike's cranks for each turn of its wheels
constexpr int IdleAfterFrames = 4;   // steps are back to back; don't flicker to Idle between them

// The Jump clip, as fractions of its length: the leap leaves the ground at 0.18 and lands at
// 0.60, then the knees take the landing until about 0.85. The game's hop is in the air until
// frame 28 of its 32 (sJumpY_High), so that maps to the leap and the rest to the landing.
constexpr float JumpClipTakeOff = 0.18f, JumpClipLand = 0.60f, JumpClipEnd = 0.85f, GameLand = 28.f / 32.f;

// A blink's length, and how long the eyes stay open between two, in seconds.
constexpr double BlinkTime = 0.13, BlinkAfterLeast = 1.8, BlinkAfterMost = 6.5;
// A generated character's materials (tools/blender/characters): the face, and what the eyes are made of.
constexpr const char* FaceMaterial = "Face";
constexpr const char* EyeMaterials[] = {"Eyes", "Iris", "Pupil"};

double next_blink() {
    return Math::lerp(BlinkAfterLeast, BlinkAfterMost, static_cast<double>(UtilityFunctions::randf()));
}

/// One loaded scene per model file, shared by every character that uses it; released when
/// the extension unloads (CharacterModel::release_scenes), before Godot checks for leaks.
std::map<std::string, Ref<PackedScene>>* scenes = nullptr;

Ref<PackedScene> scene(const std::string& name) {
    if (!scenes) scenes = new std::map<std::string, Ref<PackedScene>>();
    if (auto it = scenes->find(name); it != scenes->end()) return it->second;
    // a bare name is one of the pack's models; a name with a folder is under res://assets
    // (generated characters: "characters/generated/brendan_normal")
    String path = name.find('/') != std::string::npos ? String("res://assets/") + name.c_str() + ".glb"
                                                      : String(CharacterModel::Folder) + name.c_str() + ".glb";
    Ref<PackedScene> s;
    if (ResourceLoader::get_singleton()->exists(path)) s = ResourceLoader::get_singleton()->load(path);
    if (s.is_null()) UtilityFunctions::push_warning("character model ", path, " not found");
    (*scenes)[name] = s;
    return s;
}

int bone(Skeleton3D* sk, const char* a, const char* b) {
    int i = sk->find_bone(a);
    return i >= 0 ? i : sk->find_bone(b);
}

template <class T>
T* find_first(Node* node) {
    if (auto* t = Object::cast_to<T>(node)) return t;
    for (int i = 0; i < node->get_child_count(); i++)
        if (auto* found = find_first<T>(node->get_child(i))) return found;
    return nullptr;
}

/// Where in the Jump clip to be, as a fraction, at a point of the game's hop.
float jump_clip_at(float p) {
    return p < GameLand ? Math::lerp(JumpClipTakeOff, JumpClipLand, p / GameLand)
                        : Math::lerp(JumpClipLand, JumpClipEnd, (p - GameLand) / (1.f - GameLand));
}

AABB mesh_bounds(Node* node, const Transform3D& parent) {
    auto* n3 = Object::cast_to<Node3D>(node);
    Transform3D xf = n3 ? parent * n3->get_transform() : parent;
    AABB box;
    bool any = false;
    if (auto* mi = Object::cast_to<MeshInstance3D>(node); mi && mi->get_mesh().is_valid()) {
        box = xf.xform(mi->get_mesh()->get_aabb());
        any = true;
    }
    for (int i = 0; i < node->get_child_count(); i++) {
        AABB sub = mesh_bounds(node->get_child(i), xf);
        if (sub.size == Vector3()) continue;
        box = any ? box.merge(sub) : sub;
        any = true;
    }
    return box;
}

void apply_materials(Node* node, const std::map<std::string, Color>& colours, bool generated) {
    if (auto* mi = Object::cast_to<MeshInstance3D>(node); mi && mi->get_mesh().is_valid()) {
        Ref<Mesh> mesh = mi->get_mesh();
        for (int i = 0; i < mesh->get_surface_count(); i++) {
            Ref<BaseMaterial3D> m = mesh->surface_get_material(i);
            if (m.is_null()) continue;
            auto c = colours.find(m->get_name().utf8().get_data());
            if (!generated && c == colours.end()) continue;
            Ref<BaseMaterial3D> copy = m->duplicate();
            if (c != colours.end()) copy->set_albedo(c->second);
            if (generated) {
                // Generated meshes bake contact shade into COLOR_0. Enable it on
                // every surface, including Skin, so the atlas has no visible edge.
                copy->set_flag(BaseMaterial3D::FLAG_ALBEDO_FROM_VERTEX_COLOR, true);
                copy->set_flag(BaseMaterial3D::FLAG_SRGB_VERTEX_COLOR, true);
                // Wrap the key light around the rounded cheeks and sleeves.
                copy->set_diffuse_mode(BaseMaterial3D::DIFFUSE_LAMBERT_WRAP);
                copy->set_roughness(std::max(copy->get_roughness(), 0.65f));
                copy->set_feature(BaseMaterial3D::FEATURE_RIM, true);
                copy->set_rim(0.25f);
                copy->set_rim_tint(0.85f);
            }
            mi->set_surface_override_material(i, copy);
        }
    }
    for (int i = 0; i < node->get_child_count(); i++) apply_materials(node->get_child(i), colours, generated);
}

}  // namespace

void CharacterModel::release_scenes() {
    delete scenes;
    scenes = nullptr;
}

std::string CharacterModel::current_animation() const {
    return player_ ? std::string(String(player_->get_current_animation()).utf8().get_data()) : "";
}

bool CharacterModel::load(const CharacterLook& look, WorldLighting& lighting, const std::string& mount_name) {
    Ref<PackedScene> s = scene(look.model);
    if (s.is_null()) return false;
    if (model_) model_->queue_free();
    model_ = Object::cast_to<Node3D>(s->instantiate());
    add_child(model_);
    look_ = look;

    // Normalise the size: the rest pose's mesh bounds give the height. Width stretches the
    // body sideways and front to back (a heavier build from the same mesh).
    AABB aabb = mesh_bounds(model_, Transform3D());
    float k = aabb.size.y > 0.01f ? look.height / aabb.size.y : 1.f;
    model_->set_scale(Vector3(k * look.width, k, k * look.width));

    apply_materials(model_, look.colours, look.model.starts_with("characters/generated/"));
    // WorldLighting keeps the look of generated materials, with their baked vertex colours.
    lighting.shade(model_, true);
    faces_.clear();
    eyes_.clear();
    expression_ = Expression::Neutral;
    blink_in_ = next_blink();
    find_face(model_);
    player_ = find_first<AnimationPlayer>(model_);
    if (player_) {
        for (const char* anim : {"Idle", "Walk", "Run"})
            if (player_->has_animation(anim)) player_->get_animation(anim)->set_loop_mode(Animation::LOOP_LINEAR);
        has_jump_ = player_->has_animation("Jump");
        player_->set_default_blend_time(0.12);
        player_->play("Idle");
        // NPCs standing side by side shouldn't breathe in unison
        player_->seek(UtilityFunctions::randf() * player_->get_current_animation_length(), true);
    }
    skeleton_ = find_first<Skeleton3D>(model_);
    if (skeleton_) {
        foot_l_ = bone(skeleton_, "Foot.L", "Foot_L");
        foot_r_ = bone(skeleton_, "Foot.R", "Foot_R");
        if (foot_l_ >= 0 && foot_r_ >= 0) foot_rest_ = lower_foot();
    }
    if (mount_) mount_->queue_free();
    mount_ = nullptr;
    wheels_[0] = wheels_[1] = nullptr;
    rider_.clear();
    if (!mount_name.empty()) mount(mount_name);
    if (mount_) lighting.shade(mount_, false, true);
    return true;
}

void CharacterModel::face(float yaw) {
    yaw_ = yaw;
    yaw_set_ = true;
    set_rotation(Vector3(0, yaw_, 0));
}

void CharacterModel::flap_wings(Node3D* model, double t) {
    if (!model) return;
    // about two and a half beats a second, the wings sweeping from a little below level to
    // well above it, about the body's long axis (+Z, where the model faces)
    float a = 0.25f + 0.55f * static_cast<float>(std::sin(t * 6.2831853 * 2.5));
    if (auto* w = Object::cast_to<Node3D>(model->find_child("wing_left", true, false)))
        w->set_rotation(Vector3(0, 0, -a));
    if (auto* w = Object::cast_to<Node3D>(model->find_child("wing_right", true, false)))
        w->set_rotation(Vector3(0, 0, a));
}

void CharacterModel::mount(const std::string& name) {
    String path = String("res://assets/") + name.c_str() + ".glb";
    Ref<PackedScene> s;
    if (ResourceLoader::get_singleton()->exists(path)) s = ResourceLoader::get_singleton()->load(path);
    if (s.is_null()) {
        UtilityFunctions::push_warning("mount model ", path, " not found");
        return;
    }
    mount_ = Object::cast_to<Node3D>(s->instantiate());
    add_child(mount_);
    wheels_[0] = Object::cast_to<Node3D>(mount_->find_child("wheel_front", true, false));
    wheels_[1] = Object::cast_to<Node3D>(mount_->find_child("wheel_back", true, false));
    if (wheels_[0]) wheel_radius_ = std::max(0.05f, wheels_[0]->get_position().y);
    auto* saddle = Object::cast_to<Node3D>(mount_->find_child("saddle", true, false));
    if (!player_ || !skeleton_ || !player_->has_animation("SitDown")) return;
    // the clip ends seated: hold its last pose
    player_->play("SitDown", 0);   // no blend from the clip before: this pose stays
    player_->set_speed_scale(0.f);
    player_->seek(player_->get_current_animation_length(), true);
    int hips = bone(skeleton_, "Hips", "Hips");
    if (!saddle || hips < 0) return;
    Transform3D to_model;
    for (Node* n = skeleton_; n && n != model_; n = n->get_parent())
        if (auto* n3 = Object::cast_to<Node3D>(n)) to_model = n3->get_transform() * to_model;
    Vector3 at = model_->get_transform().xform((to_model * skeleton_->get_bone_global_pose(hips)).origin);
    model_->set_position(saddle->get_position() - at);
    // the pose is the rider's from here on, not the clip's
    player_->set_active(false);
    rider_.sit(skeleton_, (model_->get_transform() * to_model).affine_inverse(), mount_);
}

float CharacterModel::lower_foot() const {
    // the skeleton's place in the model from the local transforms in between (not the global
    // ones: load runs before the character is in the scene tree)
    Transform3D to_model;
    for (Node* n = skeleton_; n && n != model_; n = n->get_parent())
        if (auto* n3 = Object::cast_to<Node3D>(n)) to_model = n3->get_transform() * to_model;
    float l = (to_model * skeleton_->get_bone_global_pose(foot_l_)).origin.y;
    float r = (to_model * skeleton_->get_bone_global_pose(foot_r_)).origin.y;
    return std::min(l, r);
}

void CharacterModel::find_face(Node* node) {
    if (auto* mi = Object::cast_to<MeshInstance3D>(node); mi && mi->get_mesh().is_valid())
        for (int i = 0; i < mi->get_mesh()->get_surface_count(); i++) {
            Ref<Material> source = mi->get_mesh()->surface_get_material(i);
            Ref<ShaderMaterial> own = mi->get_surface_override_material(i);
            if (source.is_null() || own.is_null()) continue;
            const String name = source->get_name();
            if (name == FaceMaterial) faces_.push_back(own);
            for (const char* part : EyeMaterials)
                if (name == part) eyes_.push_back(own);
        }
    for (int i = 0; i < node->get_child_count(); i++) find_face(node->get_child(i));
}

void CharacterModel::show(Expression e) {
    if (e == expression_) return;
    expression_ = e;
    for (auto& m : faces_)
        m->set_shader_parameter("expression", static_cast<float>(e) / static_cast<float>(ExpressionCount));
    for (auto& m : eyes_) m->set_shader_parameter("hidden", e == Expression::Shut);
}

void CharacterModel::update_face(const Presentation::Track& t, double delta) {
    if (faces_.empty()) return;
    if (t.emote == emerald::Emote::Exclamation) {
        blink_in_ = next_blink();
        show(Expression::Surprised);
        return;
    }
    blink_in_ -= delta;
    if (blink_in_ < -BlinkTime) blink_in_ = next_blink();
    show(blink_in_ < 0 ? Expression::Shut : Expression::Neutral);
}

void CharacterModel::update_from(const Presentation::Track& t, double frame, double delta) {
    update_face(t, delta);
    // turn toward the facing direction (fast, like the GBA's instant turn, but not a snap); a
    // character that just appeared faces the right way at once
    float want = WorldView3D::yaw(t.facing);
    yaw_ = yaw_set_ ? Math::lerp_angle(yaw_, want, static_cast<float>(std::min(1.0, delta * 18))) : want;
    yaw_set_ = true;
    set_rotation(Vector3(0, yaw_, 0));
    if (mount_) {
        // seated (see mount()); the wheels roll as far as the character moved
        TileVec tile = t.at(frame);
        Vector2 at(tile.x, tile.y);
        float moved = last_at_set_ ? (at - last_at_).length() : 0.f;
        last_at_ = at;
        last_at_set_ = true;
        if (moved < 1.f) {
            wheel_turn_ = std::fmod(wheel_turn_ + moved / wheel_radius_, Turn);
            crank_turn_ = std::fmod(crank_turn_ + moved / wheel_radius_ * PedalGear, Turn);
        }
        for (auto* w : wheels_)
            if (w) w->set_rotation(Vector3(wheel_turn_, 0, 0));
        rider_.pose(crank_turn_);
        flap_time_ += delta;
        flap_wings(mount_, flap_time_);
        return;
    }
    if (!player_) return;

    bool stepping = frame - t.start_frame < t.duration && t.from != t.to;
    if (stepping) still_since_ = -1;
    else if (still_since_ < 0) still_since_ = frame;
    bool idle = !stepping && frame - still_since_ >= IdleAfterFrames;

    const char* anim;
    float speed;
    if (model_) model_->set_position(Vector3());
    if (idle) {
        anim = "Idle";
        speed = 1.f;
    } else if (t.jump && has_jump_) {
        // the clip follows the game's jump (see the top of the file)
        if (String(player_->get_current_animation()) != "Jump") player_->play("Jump");
        player_->set_speed_scale(0.f);
        player_->seek(jump_clip_at(t.progress(frame)) * player_->get_current_animation_length(), true);
        if (foot_l_ >= 0 && foot_r_ >= 0) {
            float lift = std::max(0.f, lower_foot() - foot_rest_);
            model_->set_position(Vector3(0, -lift * model_->get_scale().y, 0));
        }
        return;
    } else if (t.duration <= 8) {
        anim = "Run";
        speed = RunSpeed;
    } else {
        anim = "Walk";
        speed = WalkSpeed;
    }
    if (String(player_->get_current_animation()) != anim) player_->play(anim);
    player_->set_speed_scale(speed);
}

}  // namespace gba3d
