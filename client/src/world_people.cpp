#include "world_people.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <set>

#include <godot_cpp/classes/capsule_mesh.hpp>
#include <godot_cpp/classes/geometry_instance3d.hpp>
#include <godot_cpp/classes/image_texture.hpp>
#include <godot_cpp/classes/quad_mesh.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/classes/standard_material3d.hpp>

#include "character_model.hpp"
#include "data.hpp"
#include "game_session.hpp"
#include "world_meshes.hpp"
#include "world_reflection.hpp"
#include "world_view_3d.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

/// How high a ledge hop goes, in tiles.
constexpr float HopHeight = 0.75f;
/// How deep someone buried in a heap of ash (0.42 tiles high) stands, as a share of their height, and how
/// far behind its crest, in tiles: only the top of the head shows over it, as in the game.
constexpr float BuriedDepth = 0.57f, BuriedBehind = 0.25f;
/// How fast a thing turns to face another way, as the people do (CharacterModel::update_from).
constexpr double TurnSpeed = 18;
/// The player's bike (tools/blender/overworld/bike.py), ridden while the game says so.
constexpr const char* BikeModel = "overworld/bike";
// the bird the player flies on (tools/blender/overworld/fly_bird.py)
constexpr const char* FlyBirdModel = "overworld/fly_bird";
// the Pokémon the player surfs on (tools/blender/overworld/surf_pokemon.py)
constexpr const char* SurfModel = "overworld/surf_pokemon";
/// How high its back is above the water: whoever jumps onto it lands there, and jumps off from there.
constexpr float SurfBack = 0.39f;
/// How much of its bobbing on the GBA's screen (SurfMount::rise) is height here.
constexpr float SurfBob = 0.5f;

/// How far above its lowest the Pokémon the player surfs on is at `frame`.
float surf_rise(const SurfMount& m, double since) {
    return SurfBob * (m.rise + m.rise_speed * static_cast<float>(since));
}

/// Where the fly bird is in the world, from where the snapshot says it is on the GBA screen (in
/// tiles from the player's tile): east-west as it is, and as it goes up the screen it climbs as
/// well as heading north, since the GBA's top-down screen shows flying away as going up it. At
/// the player's tile it is on the ground, where the player gets on and off.
Vector3 fly_bird_at(Vector3 player, float x, float y) {
    float up = std::max(0.f, -y);
    return player + Vector3(x, up * 0.9f, y * 0.5f);
}

/// How much higher someone on land stands in the reflection's pass. The GBA draws a person's
/// reflection whole, on the tile below them. A true mirror, at the camera's pitch, shows only
/// the top of the head of someone standing a tile north of the water; lifted this much, their
/// reflection starts at the water's edge (as if the mirror lay half as far below the water).
/// Someone on the water (the player surfing) or in a puddle isn't lifted: their reflection stays under them.
constexpr float ReflectionLift = 1.5f;

/// With --generated-characters: the generated model for a sprite, if there is one
/// (tools/blender/characters), at the height of the hand-made look or the player's.
/// A proof of concept; the real switch belongs in the looks data.
std::optional<CharacterLook> generated(const std::string& gfx, const CharacterLook* hand_made) {
    std::string name = gfx;
    for (char& c : name) c = char(std::tolower(static_cast<unsigned char>(c)));
    std::string model = "characters/generated/" + name;
    if (!ResourceLoader::get_singleton()->exists(String("res://assets/") + model.c_str() + ".glb")) return std::nullopt;
    CharacterLook look;
    look.model = model;
    if (hand_made) look.height = hand_made->height, look.mount = hand_made->mount;
    return look;
}

/// Lets the reflection's camera see everything under `root` but `except`, and returns its paints.
std::vector<Ref<ShaderMaterial>> reflect(Node* root, const Node* except = nullptr) {
    std::vector<Ref<ShaderMaterial>> paints;
    std::vector<Node*> todo{root};
    while (!todo.empty()) {
        Node* n = todo.back();
        todo.pop_back();
        for (int i = 0; i < n->get_child_count(); i++) todo.push_back(n->get_child(i));
        if (auto* g = Object::cast_to<GeometryInstance3D>(n); g && g != except) {
            g->set_layer_mask(g->get_layer_mask() | People);
            auto* mi = Object::cast_to<MeshInstance3D>(n);
            for (int i = 0; mi && mi->get_mesh().is_valid() && i < mi->get_mesh()->get_surface_count(); i++)
                if (Ref<ShaderMaterial> m = mi->get_active_material(i); m.is_valid()) paints.push_back(m);
        }
    }
    return paints;
}

/// How far over someone's head the middle of an emote's icon is, once it has popped up, in tiles.
constexpr float EmoteAbove = 0.5f;

const Color EmoteColour(0.90f, 0.20f, 0.18f), EmoteRim(1, 1, 1);

/// The heart, in the letters' colours. It is drawn here because the fonts have none.
MeshInstance3D* make_heart() {
    constexpr int N = 64, Samples = 3, Around = 12;
    constexpr float Size = 0.62f, Rim = 0.15f;
    Ref<Image> img = Image::create_empty(N, N, true, Image::FORMAT_RGBA8);
    auto inside = [](float x, float y) {
        x /= Size, y = y / Size + 0.1f;
        const float r = x * x + y * y - 1;
        return r * r * r <= x * x * y * y * y;
    };
    // the rim is wherever a heart is that close
    auto near = [&](float x, float y) {
        for (int i = 0; i < Around; i++) {
            const float a = static_cast<float>(i) * static_cast<float>(Math::TAU) / Around;
            if (inside(x + Rim * std::cos(a), y + Rim * std::sin(a))) return true;
        }
        return false;
    };
    for (int y = 0; y < N; y++)
        for (int x = 0; x < N; x++) {
            int red = 0, covered = 0;
            for (int s = 0; s < Samples * Samples; s++) {
                auto at = [](int pixel, int sample) {
                    return (static_cast<float>(pixel) + (static_cast<float>(sample) + 0.5f) / Samples) / N * 2 - 1;
                };
                const float u = at(x, s % Samples), v = -at(y, s / Samples);
                const bool heart = inside(u, v);
                red += heart;
                covered += heart || near(u, v);
            }
            Color c = EmoteRim.lerp(EmoteColour, covered ? static_cast<float>(red) / static_cast<float>(covered) : 0.f);
            c.a = static_cast<float>(covered) / (Samples * Samples);
            img->set_pixel(x, y, c);
        }
    img->generate_mipmaps();
    Ref<StandardMaterial3D> m;
    m.instantiate();
    m->set_texture(BaseMaterial3D::TEXTURE_ALBEDO, ImageTexture::create_from_image(img));
    m->set_shading_mode(BaseMaterial3D::SHADING_MODE_UNSHADED);
    m->set_transparency(BaseMaterial3D::TRANSPARENCY_ALPHA);
    m->set_billboard_mode(BaseMaterial3D::BILLBOARD_ENABLED);
    m->set_flag(BaseMaterial3D::FLAG_DISABLE_DEPTH_TEST, true);
    Ref<QuadMesh> quad;
    quad.instantiate();
    quad->set_size(Vector2(0.6f, 0.6f));
    auto* heart = memnew(MeshInstance3D);
    heart->set_mesh(quad);
    heart->set_material_override(m);
    heart->set_cast_shadows_setting(GeometryInstance3D::SHADOW_CASTING_SETTING_OFF);
    return heart;
}

}  // namespace

void WorldPeople::update(const GameSession& session, const MapGrid* grid, const WorldGround& ground, double frame,
                         double delta, Node* parent) {
    std::set<int> seen;
    player_animation_.clear();
    for (const auto& [slot, t] : session.presentation().tracks()) {
        seen.insert(slot);
        Person& p = person_for(slot, session, t, parent);
        update_person(p, t, {session, grid, ground, frame, delta}, parent);
        update_emote(p, t, frame);
    }
    update_surf_mount(session, grid, ground, frame, parent);
    for (auto it = people_.begin(); it != people_.end();) {
        if (seen.contains(it->first)) ++it;
        else {
            it->second.root->queue_free();
            it = people_.erase(it);
        }
    }
}

WorldPeople::Person& WorldPeople::person_for(int slot, const GameSession& session, const Presentation::Track& t,
                                             Node* parent) {
    auto look = look_for(session, t);
    auto mount = t.is_player ? player_mount(session) : look ? look->mount : std::string();
    if (auto it = people_.find(slot); it != people_.end() && (it->second.look != look || it->second.mount != mount)) {
        // sprite changed (or the player's gender, or they got on or off the bike): rebuild
        it->second.root->queue_free();
        people_.erase(it);
    }
    auto it = people_.find(slot);
    if (it == people_.end()) it = people_.emplace(slot, make_person(look, mount, parent)).first;
    return it->second;
}

void WorldPeople::update_emote(Person& p, const Presentation::Track& t, double frame) {
    const bool heart = t.emote == Emote::Heart;
    if (heart && !p.heart) p.root->add_child(p.heart = make_heart());
    const Vector3 over(0, head_height(p) + EmoteAbove + t.emote_rise(frame), 0);
    p.emote->set_visible(t.emote != Emote::None && !heart);
    p.emote->set_text(t.emote == Emote::Question ? "?" : "!");
    p.emote->set_position(over);
    if (!p.heart) return;
    p.heart->set_visible(heart);
    p.heart->set_position(over);
}

/// How high someone stands: on the ground, or the water, and on what they surf on.
float WorldPeople::standing_height(const Presentation::Track& t, TileVec at, const Moment& now) const {
    const Snapshot& game = now.session.snapshot();
    // surfing, the player passes under a bridge's deck, at the water's level
    const bool surfing = t.is_player && game.player && game.player->surfing;
    const float ground = now.grid ? now.ground.under(*now.grid, at, surfing, t.level) : 0;
    if (!t.is_player || !game.surf_mount) return ground;
    const auto& mount = *game.surf_mount;
    const float rise = surf_rise(mount, now.frame - now.session.presentation().frame());
    if (mount.ridden) return ground + rise;
    // jumping onto its back, or off it
    const float away = std::max(std::abs(at.x - mount.x), std::abs(at.y - mount.y));
    return ground + std::max(0.f, 1 - away) * (SurfBack + rise);
}

/// On the water (surfing) or in a puddle, the reflection stays under them; eased as they get in or out.
void WorldPeople::lift_reflection(Person& p, const Presentation::Track& t, const Moment& now) {
    const MapGrid* grid = now.grid;
    const int offset = grid ? grid->offset : 0;
    const int bx = static_cast<int>(std::floor(t.to.x)) + offset, by = static_cast<int>(std::floor(t.to.y)) + offset;
    const bool in_water =
        grid && grid->defined(bx, by) &&
        (grid->data->surfable.contains(grid->behavior_at(bx, by)) || now.ground.water(*grid, bx - offset, by - offset));
    const float lift = in_water ? 0.f : ReflectionLift;
    if (p.lift < 0) p.lift = lift;
    else p.lift += (lift - p.lift) * static_cast<float>(1.0 - std::exp(-10.0 * now.delta));
    for (auto& m : p.paints) m->set_shader_parameter("reflection_lift", p.lift);
}

/// Turns and animates them: a character's model, a thing, or the plain body of those without a look.
void WorldPeople::pose(Person& p, const Presentation::Track& t, const Moment& now) {
    if (p.model) {
        p.model->update_from(t, now.frame, now.delta);
        if (!t.is_player) return;
        player_animation_ = p.model->current_animation();
        if (p.mount == FlyBirdModel) p.model->face(bird_yaw_);
        return;
    }
    const float want = WorldView3D::yaw(t.facing);
    if (p.thing) {
        if (!p.look->turns) return;
        p.yaw = p.yaw ? Math::lerp_angle(*p.yaw, want, static_cast<float>(std::min(1.0, now.delta * TurnSpeed))) : want;
        p.root->set_rotation(Vector3(0, *p.yaw, 0));
        return;
    }
    p.root->set_rotation(Vector3(0, want, 0));
    const Color color = t.is_player           ? Color(1, 1, 1)
                        : t.trainer_type != 0 ? Color(0.9f, 0.47f, 0.35f)
                                              : Color(0.75f, 0.55f, 0.95f);
    Ref<StandardMaterial3D> m = p.body->get_material_override();
    if (m.is_null() || m->get_albedo() != color) p.body->set_material_override(plain_material(color));
}

float WorldPeople::head_height(const Person& p) { return p.model ? p.look->height : 1.0f; }

void WorldPeople::update_person(Person& p, const Presentation::Track& t, const Moment& now, Node* parent) {
    p.root->set_visible(t.visible);
    const TileVec at = t.at(now.frame);
    // a ledge hop peaks at 3/4 of a tile, as the GBA's (12 of 16 pixels): it clears the ledge
    // models' lip (tools/blender/overworld/ledges.py, HEIGHT) as it passes over it
    const float hop = t.hop(now.frame) * HopHeight;
    const float buried = t.sunk(now.frame), sunk = buried * BuriedDepth * head_height(p);
    p.root->set_position(
        Vector3(at.x + 0.5f, standing_height(t, at, now) + hop - sunk, at.y + 0.5f - buried * BuriedBehind));
    // Stay just above the floor (including rugs), even during a jump.
    p.shadow->set_visible(!p.thing && p.mount != FlyBirdModel && p.mount != SurfModel);
    p.shadow->set_position(Vector3(0, 0.025f - hop + sunk, 0));
    const float size = (p.mount == BikeModel ? 1.3f : 1.f) - 0.5f * hop;
    p.shadow->set_scale(Vector3(size, 1, size));
    p.label->set_visible(now.session.debug.npc_ids && !t.is_player);
    if (p.label->is_visible()) p.label->set_text(String::num_int64(t.local_id));
    if (t.is_player) update_fly_bird(now.session, p, p.root->get_position(), now.delta, parent);
    lift_reflection(p, t, now);
    pose(p, t, now);
}

WorldPeople::Person WorldPeople::make_person(const std::optional<CharacterLook>& look, const std::string& mount,
                                             Node* parent) {
    Person p;
    p.root = memnew(Node3D);
    p.shadow = lighting_.foot_shadow();
    p.root->add_child(p.shadow);
    p.look = look;
    p.mount = mount;
    if (look && look->still) {
        if (const auto* model = models_.mesh(look->model)) {
            auto* m = memnew(MeshInstance3D);
            m->set_mesh(model->mesh);
            m->set_transform(model->local);
            p.thing = m;
            lighting_.shade(p.thing);
            p.root->add_child(p.thing);
        }
    } else if (look) {
        auto* m = memnew(CharacterModel);
        if (m->load(*look, lighting_, mount)) {
            p.model = m;
            p.root->add_child(m);
        } else memdelete(m);
    }
    if (!p.model && !p.thing) {
        Ref<CapsuleMesh> capsule;
        capsule.instantiate();
        capsule->set_radius(0.3f);
        capsule->set_height(1.0f);
        p.body = memnew(MeshInstance3D);
        p.body->set_mesh(capsule);
        p.body->set_position(Vector3(0, 0.5f, 0));
        auto* nose = memnew(MeshInstance3D);
        nose->set_mesh(box(Vector3(0.15f, 0.15f, 0.25f)));
        nose->set_position(Vector3(0, 0.75f, 0.3f));
        nose->set_material_override(plain_material(Color(0, 0, 0)));
        p.root->add_child(p.body);
        p.root->add_child(nose);
    }
    float top = head_height(p);
    // the reflection's camera sees the person (not their shadow or label), but no things
    if (!p.thing) p.paints = reflect(p.root, p.shadow);
    p.label = memnew(Label3D);
    p.label->set_position(Vector3(0, top + 0.3f, 0));
    p.label->set_billboard_mode(BaseMaterial3D::BILLBOARD_ENABLED);
    p.label->set_font_size(48);
    p.label->set_pixel_size(0.006f);
    p.root->add_child(p.label);
    p.emote = memnew(Label3D);
    p.emote->set_billboard_mode(BaseMaterial3D::BILLBOARD_ENABLED);
    p.emote->set_draw_flag(Label3D::FLAG_DISABLE_DEPTH_TEST, true);
    p.emote->set_font_size(110);
    p.emote->set_outline_size(36);
    p.emote->set_pixel_size(0.006f);
    p.emote->set_modulate(EmoteColour);
    p.emote->set_outline_modulate(EmoteRim);
    p.emote->set_visible(false);
    p.root->add_child(p.emote);
    parent->add_child(p.root);
    return p;
}

std::optional<CharacterLook> WorldPeople::look_for(const GameSession& session, const Presentation::Track& t) const {
    if (!t.is_player) {
        if (t.plant)
            if (auto l = session.looks.for_plant(t.plant->kind, t.plant->stage)) return l;
        const auto& names = session.data().gfx_names;
        auto it = names.find(t.gfx_id);
        if (it == names.end()) return std::nullopt;
        const CharacterLook* l = session.looks.for_gfx(it->second);
        if (generated_characters)
            if (auto g = generated(it->second, l)) return g;
        if (l) return *l;
        return std::nullopt;
    }
    const auto& player = session.snapshot().player;
    int gender = player ? player->gender : 0;
    const CharacterLook* found = session.looks.for_player(gender);
    if (!found) return std::nullopt;
    CharacterLook look = *found;
    if (generated_characters)
        if (auto g = generated(session.looks.player_gfx(gender), &look)) look = *g;
    if (!player_model_override.empty()) look.model = player_model_override;

    return look;
}

std::string WorldPeople::player_mount(const GameSession& session) const {
    if (const auto& fly = session.snapshot().fly; fly && fly->bird && fly->rider) return FlyBirdModel;
    if (const auto& surf = session.snapshot().surf_mount; surf && surf->ridden) return SurfModel;
    const auto& player = session.snapshot().player;
    return player && player->on_bike ? BikeModel : "";
}

void WorldPeople::update_surf_mount(const GameSession& session, const MapGrid* grid, const WorldGround& ground,
                                    double frame, Node* parent) {
    const auto& mount = session.snapshot().surf_mount;
    const bool shown = mount && !mount->ridden && grid;
    if (shown && !surf_mount_) {
        surf_mount_ = models_.instance(SurfModel);
        if (surf_mount_) {
            lighting_.shade(surf_mount_, WorldLighting::Of::Mount);
            reflect(surf_mount_);
            parent->add_child(surf_mount_);
        }
    }
    if (!surf_mount_) return;
    surf_mount_->set_visible(shown);
    if (!shown) return;
    const float water = ground.under(*grid, TileVec(mount->x, mount->y), true);
    const float rise = surf_rise(*mount, frame - session.presentation().frame());
    surf_mount_->set_position(Vector3(mount->x + 0.5f, water + rise, mount->y + 0.5f));
    surf_mount_->set_rotation(Vector3(0, WorldView3D::yaw(mount->facing), 0));
}

void WorldPeople::update_fly_bird(const GameSession& session, Person& player, Vector3 at, double delta, Node* parent) {
    const auto& fly = session.snapshot().fly;
    bool out = fly && fly->bird;
    if (out && !bird_) {
        bird_ = models_.instance(FlyBirdModel);
        if (bird_) {
            lighting_.shade(bird_);
            parent->add_child(bird_);
        }
    }
    if (!out) {
        bird_last_set_ = false;
        if (bird_) bird_->set_visible(false);
        return;
    }
    Vector3 b = fly_bird_at(at, fly->bird_x, fly->bird_y);
    // it faces the way it flies
    if (bird_last_set_) {
        Vector3 v = b - bird_last_;
        if (Vector2(v.x, v.z).length() > 0.01f) bird_yaw_ = std::atan2(v.x, v.z);
    }
    bird_last_ = b;
    bird_last_set_ = true;
    bird_time_ += delta;
    if (fly->rider) player.root->set_position(b);   // the player is drawn on the bird
    if (bird_) {
        bird_->set_visible(!fly->rider);
        bird_->set_position(b);
        bird_->set_rotation(Vector3(0, bird_yaw_, 0));
        CharacterModel::flap_wings(bird_, bird_time_);
    }
}

}  // namespace gba3d
