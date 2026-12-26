#include "world_view_3d.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <map>
#include <set>
#include <vector>

#include <godot_cpp/classes/array_mesh.hpp>
#include <godot_cpp/classes/box_mesh.hpp>
#include <godot_cpp/classes/capsule_mesh.hpp>
#include <godot_cpp/classes/file_access.hpp>
#include <godot_cpp/classes/image.hpp>
#include <godot_cpp/classes/image_texture.hpp>
#include <godot_cpp/classes/input_event_mouse_button.hpp>
#include <godot_cpp/classes/multi_mesh.hpp>
#include <godot_cpp/classes/multi_mesh_instance3d.hpp>
#include <godot_cpp/classes/plane_mesh.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/classes/shader.hpp>
#include <godot_cpp/classes/shader_material.hpp>
#include <godot_cpp/classes/standard_material3d.hpp>
#include <godot_cpp/classes/texture2d.hpp>
#include <godot_cpp/classes/viewport.hpp>
#include <godot_cpp/classes/viewport_texture.hpp>
#include <godot_cpp/classes/world_environment.hpp>
#include <godot_cpp/core/math.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

#include "character_model.hpp"
#include "json_read.hpp"
#include "game_session.hpp"
#include "ground_marks.hpp"
#include "map_features.hpp"
#include "map_view_2d.hpp"
#include "objects.hpp"
#include "shoreline.hpp"
#include "terrain.hpp"
#include "game.hpp"
#include "tiles.hpp"
#include "world_plan.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

constexpr float Pi = static_cast<float>(Math::PI);

const Color Sky(0.55f, 0.72f, 0.9f);

/// Camera tilt below the horizon; the GBA is top-down, so fairly steep.
constexpr float CameraPitchDeg = 52.f;
constexpr float RoomPitchDeg = 55.f;
constexpr float RoomDistanceScale = 0.91f;
constexpr float DoorSwingDeg = 88.f;   // a wide open door stands against the side of its doorway
constexpr float HopHeight = 0.75f;
/// The player's bike (tools/blender/overworld/bike.py), ridden while the game says so.
constexpr const char* BikeModel = "overworld/bike";
// the bird the player flies on (tools/blender/overworld/fly_bird.py)
constexpr const char* FlyBirdModel = "overworld/fly_bird";

/// Where the fly bird is in the world, from where the snapshot says it is on the GBA screen (in
/// tiles from the player's tile): east-west as it is, and as it goes up the screen it climbs as
/// well as heading north, since the GBA's top-down screen shows flying away as going up it. At
/// the player's tile it is on the ground, where the player gets on and off.
Vector3 fly_bird_at(Vector3 player, float x, float y) {
    float up = std::max(0.f, -y);
    return player + Vector3(x, up * 0.9f, y * 0.5f);
}
constexpr float CameraFovDeg = 40.f;
/// Render layers that say which camera draws. The reflection's camera sees only people
/// (People, which their models are on besides layer 1) and the shadowless sun on
/// ReflectionSun, as the GBA reflects only sprites; only the view's own camera sees the sun on
/// ViewSun. ReflectionPass is on no node: the people's shader reads it from
/// CAMERA_VISIBLE_LAYERS (assets/lighting/paint.gdshaderinc).
constexpr uint32_t People = 1u << 1, ReflectionPass = 1u << 19, ReflectionSun = 1u << 18, ViewSun = 1u << 17;
/// The reflection is drawn at this fraction of the view's size: the ripples blur it anyway.
constexpr float ReflectionScale = 0.5f;
/// How far from where the camera looks (in tiles) reflecting water still gets a reflection.
constexpr float ReflectionReach = 24.f;
/// How much higher someone on land stands in the reflection's pass. The GBA draws a person's
/// reflection whole, on the tile below them. A true mirror, at the camera's pitch, shows only
/// the top of the head of someone standing a tile north of the water; lifted this much, their
/// reflection starts at the water's edge (as if the mirror lay half as far below the water).
/// Someone on the water (the player surfing) isn't lifted: their reflection stays under them.
constexpr float ReflectionLift = 1.5f;
/// How far past the game's map buffer the connected maps are drawn on (GridReader::widen),
/// on top of its gen3::MapOffset tiles: enough that the camera doesn't see where they stop.
constexpr int WideDepth = 20;
/// The side, in tiles, of the square chunks props are drawn in (one MultiMesh each), so
/// Godot can leave out those the camera and each shadow cascade don't see.
constexpr float ChunkTiles = 16.f;
/// How far from the camera the sun casts shadows at zoom 1, in two cascades. Godot's default
/// (four cascades to 100 units) drew every tree up to five times a frame. At zoom 1 the top of
/// the view is about 20 (portrait) to 36 units (landscape) from the camera; zooming out
/// reaches further.
constexpr float ShadowReach = 40.f;
/// How far above the ground or water marks are drawn, and how wide a ripple's quad is (tiles).
constexpr float MarkLift = 0.02f, RippleTiles = 1.25f;   // ripples.gdshader QUAD_TILES
const char* MarkShaders[2] = {"res://assets/terrain/ground_marks.gdshader", "res://assets/terrain/ripples.gdshader"};
/// The ground the GBA screen shows around the player: 240x160 px = 15x10 tiles.
constexpr float GbaTilesAcross = 15.f, GbaTilesDown = 10.f;

// -- props: our overworld models (tools/blender/overworld) and, for grass, the Kenney Nature
//    Kit (CC0, see assets/kenney_nature/License.txt). Names are paths under assets/.
const char* Assets = "res://assets/";
// what objects (trees, signs, buildings) are drawn with is data (native/data/object_types.json),
// and which props go where is the plan's (world_plan.cpp)

// -- rooms: interiors modelled piece by piece (tools/blender/interior)
const char* InteriorAssets = "res://assets/interior/";

const char* TerrainShader = "res://assets/terrain/terrain.gdshader";
const char* GroundShader = "res://assets/terrain/ground.gdshader";
/// Materials of models (by name, as their glb has them) that are ground: drawn with the
/// terrain's ground under them (ground.gdshader) instead, so they run into it.
const std::set<std::string> GroundSurfaces = {"ledge_grass"};

Ref<StandardMaterial3D> mat(Color c) {
    Ref<StandardMaterial3D> m;
    m.instantiate();
    m->set_albedo(c);
    m->set_roughness(0.9f);
    return m;
}

/// The terrain mesh as Godot's: its shader (assets/terrain) reads the rock's detail
/// attributes from UV and UV2.
Ref<ArrayMesh> terrain_mesh(const TerrainMesh& t) {
    size_t n = t.vertex_count();
    PackedVector3Array pos, nrm;
    PackedColorArray col;
    PackedVector2Array uv, uv2;
    PackedInt32Array idx;
    pos.resize(static_cast<int64_t>(n));
    nrm.resize(static_cast<int64_t>(n));
    col.resize(static_cast<int64_t>(n));
    uv.resize(static_cast<int64_t>(n));
    uv2.resize(static_cast<int64_t>(n));
    for (size_t i = 0; i < n; i++) {
        auto k = static_cast<int64_t>(i);
        pos.set(k, Vector3(t.positions[i * 3], t.positions[i * 3 + 1], t.positions[i * 3 + 2]));
        nrm.set(k, Vector3(t.normals[i * 3], t.normals[i * 3 + 1], t.normals[i * 3 + 2]));
        col.set(k, Color(t.colours[i * 3], t.colours[i * 3 + 1], t.colours[i * 3 + 2]));
        uv.set(k, Vector2(t.attributes[i * 4], t.attributes[i * 4 + 1]));
        uv2.set(k, Vector2(t.attributes[i * 4 + 2], t.attributes[i * 4 + 3]));
    }
    for (auto [i, depth] : t.shadows) {
        Color c = col[i];
        c.a = 1.f - depth;
        col.set(i, c);
    }
    PackedFloat32Array crisp;
    if (!t.crisp.empty()) {
        crisp.resize(static_cast<int64_t>(4 * n));
        crisp.fill(0);
        float* out = crisp.ptrw();
        for (const auto& f : t.crisp) {
            const float v[] = {f.colour.r, f.colour.g, f.colour.b, f.share};
            for (int k = 0; k < 4; k++) out[4 * f.vertex + k] = v[k];
        }
    }
    idx.resize(static_cast<int64_t>(t.indices.size()));
    for (size_t i = 0; i < t.indices.size(); i++) idx.set(static_cast<int64_t>(i), static_cast<int32_t>(t.indices[i]));
    Array arrays;
    arrays.resize(Mesh::ARRAY_MAX);
    arrays[Mesh::ARRAY_VERTEX] = pos;
    arrays[Mesh::ARRAY_NORMAL] = nrm;
    arrays[Mesh::ARRAY_COLOR] = col;
    arrays[Mesh::ARRAY_TEX_UV] = uv;
    arrays[Mesh::ARRAY_TEX_UV2] = uv2;
    if (!crisp.is_empty()) arrays[Mesh::ARRAY_CUSTOM0] = crisp;
    arrays[Mesh::ARRAY_INDEX] = idx;
    Ref<ArrayMesh> mesh;
    mesh.instantiate();
    const auto floats = static_cast<int64_t>(Mesh::ARRAY_CUSTOM_RGBA_FLOAT) << Mesh::ARRAY_FORMAT_CUSTOM0_SHIFT;
    if (n) mesh->add_surface_from_arrays(Mesh::PRIMITIVE_TRIANGLES, arrays, {}, {}, crisp.is_empty() ? 0 : floats);
    return mesh;
}

/// A blocked tile with nothing modelled on it: a white box, a cross on each side.
Ref<ArrayMesh> marker_box(float size) {
    PackedVector3Array pos, nrm;
    PackedVector2Array uv;
    PackedInt32Array idx;
    const Vector3 axes[3] = {Vector3(1, 0, 0), Vector3(0, 1, 0), Vector3(0, 0, 1)};
    for (int a = 0; a < 3; a++)
        for (float sign : {1.f, -1.f}) {
            Vector3 n = axes[a] * sign, u = axes[(a + 1) % 3], v = axes[(a + 2) % 3];
            if (sign < 0) std::swap(u, v);   // keep each face's winding outward
            auto base = static_cast<int32_t>(pos.size());
            const float corners[4][2] = {{-1, -1}, {1, -1}, {1, 1}, {-1, 1}};
            for (const auto& c : corners) {
                Vector3 p = (n + u * c[0] + v * c[1]) * (size / 2) + Vector3(0, size / 2, 0);
                pos.push_back(p);
                nrm.push_back(n);
                uv.push_back(Vector2((c[0] + 1) / 2, (c[1] + 1) / 2));
            }
            for (int k : {0, 2, 1, 0, 3, 2}) idx.push_back(base + k);   // clockwise from outside
        }
    Array arrays;
    arrays.resize(Mesh::ARRAY_MAX);
    arrays[Mesh::ARRAY_VERTEX] = pos;
    arrays[Mesh::ARRAY_NORMAL] = nrm;
    arrays[Mesh::ARRAY_TEX_UV] = uv;
    arrays[Mesh::ARRAY_INDEX] = idx;
    Ref<ArrayMesh> mesh;
    mesh.instantiate();
    mesh->add_surface_from_arrays(Mesh::PRIMITIVE_TRIANGLES, arrays);
    return mesh;
}

/// White with a grey frame and a diagonal cross, for marker_box.
Ref<StandardMaterial3D> marker_material(Color fill = Color(0.95f, 0.95f, 0.95f),
                                        Color frame = Color(0.35f, 0.35f, 0.38f)) {
    constexpr int N = 64;
    Ref<Image> img = Image::create_empty(N, N, true, Image::FORMAT_RGB8);
    for (int y = 0; y < N; y++)
        for (int x = 0; x < N; x++) {
            bool line =
                std::abs(x - y) <= 2 || std::abs(x + y - (N - 1)) <= 2 || x < 3 || y < 3 || x >= N - 3 || y >= N - 3;
            img->set_pixel(x, y, line ? frame : fill);
        }
    img->generate_mipmaps();
    Ref<StandardMaterial3D> m = mat(Color(1, 1, 1));
    m->set_texture(BaseMaterial3D::TEXTURE_ALBEDO, ImageTexture::create_from_image(img));
    return m;
}

Ref<BoxMesh> box(Vector3 size) {
    Ref<BoxMesh> b;
    b.instantiate();
    b->set_size(size);
    return b;
}

Transform3D place(Vector3 at, float yaw, float scale) {
    return Transform3D(Basis(Vector3(0, 1, 0), yaw).scaled(Vector3(scale, scale, scale)), at);
}

std::optional<std::pair<Ref<Mesh>, Transform3D>> find_mesh(Node* node, const Transform3D& parent, const String& named) {
    auto* n3 = Object::cast_to<Node3D>(node);
    Transform3D xf = n3 ? parent * n3->get_transform() : parent;
    if (auto* mi = Object::cast_to<MeshInstance3D>(node);
        mi && mi->get_mesh().is_valid() && (named.is_empty() || node->get_name() == StringName(named)))
        return std::pair(mi->get_mesh(), xf);
    for (int i = 0; i < node->get_child_count(); i++)
        if (auto r = find_mesh(node->get_child(i), xf, named)) return r;
    return std::nullopt;
}

String gstr(const std::string& s) { return String::utf8(s.c_str()); }

/// A plan's transform as Godot's.
Transform3D xform(const Xform& t) {
    const auto& b = t.basis;
    return Transform3D(Basis(b[0][0], b[0][1], b[0][2], b[1][0], b[1][1], b[1][2], b[2][0], b[2][1], b[2][2]),
                       Vector3(t.origin[0], t.origin[1], t.origin[2]));
}

/// An image of a plan's bytes.
Ref<Image> image(const std::vector<uint8_t>& bytes, int width, int height, Image::Format format) {
    PackedByteArray data;
    data.resize(static_cast<int64_t>(bytes.size()));
    std::copy(bytes.begin(), bytes.end(), data.ptrw());
    return Image::create_from_data(width, height, false, format, data);
}

}  // namespace

struct RoomPiece {
    std::string name;
    Vector3 position;
    float yaw = 0;
    /// Uniform scale about the piece's origin (optional; 1 when absent).
    float scale = 1.f;
    /// In a room with baked light: each mesh's place in its image, by the mesh's name.
    std::map<std::string, Vector4> light;
};

/// A sunlit room's baked light (room.py): the image with the light on every surface, the
/// brightest light it holds, and the way its sun shines, for the people's shadows.
struct RoomLight {
    std::string image;
    float range = 1;
    Vector3 sun;
};

/// The room's baked floor shading (room.py): a greyscale image multiplied over the floor
/// rectangle [x0, z0] .. [x1, z1], just above it.
struct FloorShade {
    std::string image;
    std::vector<float> rect;
    float height = 0;
};

struct RoomFile {
    std::string map;
    std::vector<RoomPiece> pieces;
    std::optional<FloorShade> floor_shade;
    std::optional<RoomLight> light;
};

namespace {

/// The room file for a map (named by the bridge's map name), or none: most maps have none and
/// are drawn from their tiles.
std::optional<RoomFile> load_room(const std::string& map) {
    String path = String(InteriorAssets) + "rooms/" + gstr(map) + ".json";
    if (!FileAccess::file_exists(path)) return std::nullopt;
    namespace J = json_read;
    auto j = J::parse(FileAccess::get_file_as_string(path).utf8().get_data());
    if (!j.is_object()) {
        UtilityFunctions::push_warning("room file ", path, ": not a JSON object");
        return std::nullopt;
    }
    RoomFile room;
    room.map = J::string(j, "map", "");
    for (const auto& p : J::array(j, "pieces")) {
        RoomPiece piece;
        piece.name = J::string(p, "name", "");
        auto pos = J::numbers(p, "position");
        if (piece.name.empty() || pos.size() != 3) {
            UtilityFunctions::push_warning("room file ", path, ": a piece needs a name and a position [x, y, z]");
            return std::nullopt;
        }
        piece.position = Vector3(pos[0], pos[1], pos[2]);
        piece.yaw = J::number(p, "yaw", 0.f);
        piece.scale = J::number(p, "scale", 1.f);
        if (const auto& places = J::field(p, "light"); places.is_object())
            for (const auto& [mesh, place] : places.items())
                if (auto r = J::numbers(places, mesh.c_str()); r.size() == 4)
                    piece.light[mesh] = Vector4(r[0], r[1], r[2], r[3]);
        room.pieces.push_back(std::move(piece));
    }
    if (const auto& fs = J::field(j, "floor_shade"); fs.is_object())
        room.floor_shade = FloorShade{J::string(fs, "image", ""), J::numbers(fs, "rect"), J::number(fs, "height", 0.f)};
    if (const auto& l = J::field(j, "light"); l.is_object())
        if (auto sun = J::numbers(l, "sun"); sun.size() == 3)
            room.light =
                RoomLight{J::string(l, "image", ""), J::number(l, "range", 1.f), Vector3(sun[0], sun[1], sun[2])};
    return room;
}

}  // namespace

float WorldView3D::yaw(Dir d) {
    switch (d) {
        case Dir::North: return Pi;
        case Dir::East: return Pi / 2;
        case Dir::West: return -Pi / 2;
        default: return 0;
    }
}

void WorldView3D::_ready() {
    camera_ = memnew(Camera3D);
    camera_->set_fov(CameraFovDeg);
    camera_->set_current(true);
    add_child(camera_);
    sun_ = memnew(DirectionalLight3D);
    sun_->set_shadow(true);
    sun_->set_shadow_mode(DirectionalLight3D::SHADOW_PARALLEL_2_SPLITS);
    sun_->set_param(Light3D::PARAM_SHADOW_MAX_DISTANCE, ShadowReach);
    sun_->set_layer_mask(ViewSun);
    add_child(sun_);
    camera_->set_cull_mask(camera_->get_cull_mask() & ~(ReflectionPass | ReflectionSun));
    reflection_sun_ = memnew(DirectionalLight3D);
    reflection_sun_->set_layer_mask(ReflectionSun);   // a second shadow pass costs too much
    add_child(reflection_sun_);
    reflection_view_ = memnew(SubViewport);
    reflection_view_->set_name("Reflection");
    reflection_view_->set_transparent_background(true);   // the water's own colour shows there
    reflection_view_->set_update_mode(SubViewport::UPDATE_DISABLED);
    reflection_view_->set_size(Vector2i(64, 64));
    add_child(reflection_view_);
    reflection_camera_ = memnew(Camera3D);
    reflection_camera_->set_cull_mask(People | ReflectionPass | ReflectionSun);
    reflection_view_->add_child(reflection_camera_);
    reflection_camera_->set_current(true);
    env_.instantiate();
    env_->set_background(Environment::BG_COLOR);
    env_->set_bg_color(Sky);
    env_->set_ambient_source(Environment::AMBIENT_SOURCE_COLOR);
    env_->set_tonemapper(Environment::TONE_MAPPER_FILMIC);
    auto* we = memnew(WorldEnvironment);
    we->set_environment(env_);
    add_child(we);
    tiles_ = memnew(Node3D);
    tiles_->set_name("Tiles");
    add_child(tiles_);
}

const WorldView3D::Model* WorldView3D::model(const std::string& name) {
    if (auto it = models_.find(name); it != models_.end()) return it->second ? &*it->second : nullptr;
    std::optional<Model> m;
    auto hash_at = name.find('#');
    String path = String(Assets) + gstr(hash_at == std::string::npos ? name : name.substr(0, hash_at)) + ".glb";
    if (ResourceLoader::get_singleton()->exists(path)) {
        Ref<PackedScene> scene = ResourceLoader::get_singleton()->load(path);
        if (scene.is_valid()) {
            Node* root = scene->instantiate();
            String named = hash_at == std::string::npos ? String() : gstr(name.substr(hash_at + 1));
            if (auto found = find_mesh(root, Transform3D(), named)) m = Model{found->first, found->second};
            memdelete(root);
        }
    }
    if (!m) UtilityFunctions::push_warning("model ", gstr(name), " not found");
    auto& slot = models_[name] = m;
    return slot ? &*slot : nullptr;
}

Ref<Mesh> WorldView3D::painted(const WorldPlan::Batch& batch, const Ref<Mesh>& mesh) {
    bool grounded = !heights_map_.empty() && ground_material_.is_valid();
    auto& cache = painted_[grounded];
    if (auto it = cache.find(batch.name); it != cache.end()) return it->second;
    Ref<ArrayMesh> copy = mesh->duplicate();
    if (copy.is_null()) return mesh;
    for (int i = 0; i < copy->get_surface_count(); i++) {
        Ref<Material> m = copy->surface_get_material(i);
        if (grounded && m.is_valid() && GroundSurfaces.contains(std::string(m->get_name().utf8().get_data())))
            copy->surface_set_material(i, ground_material_);
        else
            copy->surface_set_material(
                i, batch.sway ? lighting_.sway(mesh, m, *batch.sway, batch.sways_from) : lighting_.paint(mesh, m));
    }
    cache[batch.name] = copy;
    return copy;
}

Node3D* WorldView3D::instance_scene(const std::string& name, const char* dir) {
    String path = String(dir) + gstr(name) + ".glb";
    std::string key = path.utf8().get_data();
    auto it = scenes_.find(key);
    if (it == scenes_.end()) {
        Ref<PackedScene> s;
        if (ResourceLoader::get_singleton()->exists(path)) s = ResourceLoader::get_singleton()->load(path);
        if (s.is_null()) UtilityFunctions::push_warning("model ", gstr(name), " not found");
        it = scenes_.emplace(key, s).first;
    }
    return it->second.is_valid() ? Object::cast_to<Node3D>(it->second->instantiate()) : nullptr;
}

void WorldView3D::place_scene(const std::string& name, const Transform3D& xf, const char* dir) {
    Node3D* node = instance_scene(name, dir);
    if (!node) return;
    lighting_.shade(node);
    node->set_transform(xf);
    tiles_->add_child(node);
    find_doors(node, xf);
}

void WorldView3D::find_doors(Node* node, const Transform3D& xf) {
    if (auto* mi = Object::cast_to<MeshInstance3D>(node); mi && mi->get_mesh().is_valid()) {
        const String name = mi->get_name();
        const bool swings = name.begins_with("door_swing_"), slides = name.begins_with("door_slide_");
        const bool narrows = name.begins_with("door_narrow_");
        if (swings || slides || narrows) {
            const AABB box = mi->get_mesh()->get_aabb();
            const Vector3 at = xf.xform(box.get_center());
            const float side = name.contains("_right") ? 1.f : -1.f;
            DoorLeaf leaf;
            leaf.node = mi;
            leaf.closed = mi->get_transform();
            leaf.x = static_cast<int>(std::floor(at.x));
            leaf.y = static_cast<int>(std::floor(at.z));
            // hinged on the right, the free edge is to the left and goes back (-z)
            if (swings) leaf.turn = -side * Math::deg_to_rad(DoorSwingDeg);
            else if (slides) leaf.slide = side * box.size.x;
            else leaf.narrow = true;
            doors_.push_back(leaf);
        }
    }
    for (int i = 0; i < node->get_child_count(); i++) {
        Node* child = node->get_child(i);
        auto* spatial = Object::cast_to<Node3D>(child);
        find_doors(child, spatial ? xf * spatial->get_transform() : xf);
    }
}

void WorldView3D::update_floats(double frame) {
    if (!plan_) return;
    for (const auto& f : floats_) {
        const auto& spot = plan_->floats[f.body];
        const auto pose = session->presentation().float_pose(spot.body.x, spot.body.y, f.log, frame);
        if (!pose) continue;   // beyond the game's own buffer: it lies still
        const FloatParts at = float_parts(spot, f.log, *pose);
        f.trunk->set_transform(xform(at.log));
        f.foam->set_transform(xform(at.foam));
        f.deep->set_transform(xform(at.deep));
    }
}

void WorldView3D::update_doors(double frame) {
    for (auto& leaf : doors_) {
        float open = session->presentation().door_open(leaf.x, leaf.y, frame);
        if (open == leaf.open) continue;
        leaf.open = open;
        float eased = open * open * (3 - 2 * open);   // it starts and stops gently
        Transform3D move(Basis(Vector3(0, 1, 0), leaf.turn * eased), Vector3(leaf.slide * eased, 0, 0));
        // all but nothing: a width of 0 would have no normals to light
        if (leaf.narrow) move.basis = Basis::from_scale(Vector3(std::max(1 - eased, 0.01f), 1, 1));
        leaf.node->set_transform(leaf.closed * move);
    }
}

void WorldView3D::build_room(const RoomFile& room) {
    // Room coordinates are map coordinates: tile (x, y) spans [x, x+1] x [y, y+1], as for the
    // tiles, so the pieces need no offset.
    WorldLighting::BakedLight light;
    if (room.light) {
        String path = String(InteriorAssets) + "rooms/" + gstr(room.light->image);
        if (ResourceLoader::get_singleton()->exists(path)) light.image = ResourceLoader::get_singleton()->load(path);
        if (light.image.is_null()) UtilityFunctions::push_warning("the room's light ", path, " not found");
        light.range = room.light->range;
        // the people's shadows fall the way the baked ones do
        sun_->set_basis(Basis::looking_at(room.light->sun));
    }
    for (const auto& p : room.pieces) {
        const Transform3D xf = place(p.position, Math::deg_to_rad(p.yaw), p.scale);
        if (light.image.is_null()) {
            place_scene(p.name, xf, InteriorAssets);
            continue;
        }
        Node3D* node = instance_scene(p.name, InteriorAssets);
        if (!node) continue;
        for (const auto& [mesh, rect] : p.light)
            if (auto* mi = Object::cast_to<MeshInstance3D>(node->find_child(gstr(mesh), true, false)))
                lighting_.bake(mi, light, rect);
        node->set_transform(xf);
        tiles_->add_child(node);
    }
    if (room.floor_shade && room.floor_shade->rect.size() == 4 &&
        ResourceLoader::get_singleton()->exists(String(InteriorAssets) + "rooms/" + gstr(room.floor_shade->image))) {
        // contact shadows and wear, as the GBA draws them into its floor tiles; Godot's
        // Compatibility renderer has no ambient occlusion of its own
        const auto& fs = *room.floor_shade;
        float x0 = fs.rect[0], z0 = fs.rect[1], x1 = fs.rect[2], z1 = fs.rect[3];
        Ref<PlaneMesh> plane;
        plane.instantiate();
        plane->set_size(Vector2(x1 - x0, z1 - z0));
        Ref<StandardMaterial3D> m;
        m.instantiate();
        m->set_texture(BaseMaterial3D::TEXTURE_ALBEDO,
                       ResourceLoader::get_singleton()->load(String(InteriorAssets) + "rooms/" + gstr(fs.image)));
        m->set_shading_mode(BaseMaterial3D::SHADING_MODE_UNSHADED);
        m->set_blend_mode(BaseMaterial3D::BLEND_MODE_MUL);
        auto* mi = memnew(MeshInstance3D);
        mi->set_name("FloorShade");
        mi->set_mesh(plane);
        mi->set_position(Vector3((x0 + x1) / 2, fs.height, (z0 + z1) / 2));
        mi->set_cast_shadows_setting(GeometryInstance3D::SHADOW_CASTING_SETTING_OFF);
        mi->set_material_override(m);
        tiles_->add_child(mi);
    }
}

void WorldView3D::show_map(const MapGrid& grid, const std::string& map_name) {
    static_grid_ = grid;
    rebuild(*static_grid_, map_name);
}

void WorldView3D::build_world(const MapGrid& grid) {
    const auto& s = session->snapshot();
    // walked across a connection: the world's origin moves with the maps, so what was drawn
    // from the last map is drawn the same from this one (map coords + origin_ stay put)
    std::pair<int, int> map{s.map_group, s.map_num};
    if (map != built_map_) {
        camera_ready_ = false;
        auto [mw, mh] = grid.map_bounds();
        bool linked = false;
        for (const auto& l : grid.links) {
            if (std::pair{l.group, l.num} != built_map_) continue;
            // the last map's coords are this map's plus d
            int dx = 0, dy = 0;
            switch (l.direction) {
                case Dir::South: dx = -l.offset, dy = -mh; break;
                case Dir::North: dx = -l.offset, dy = l.height; break;
                case Dir::West: dx = l.width, dy = -l.offset; break;
                case Dir::East: dx = -mw, dy = -l.offset; break;
                default: break;
            }
            origin_ = {origin_.first + dx, origin_.second + dy};
            // and each map's heights have a scale of their own: the last map's are this one's
            // less the connection's shift
            if (const MapHeights* heights = session->game().heights.map(s.map_name))
                for (const auto& c : heights->connections)
                    if (c.map == built_map_name_) origin_height_ -= c.shift * HalfStep;
            linked = true;
            break;
        }
        if (!linked) origin_ = {0, 0}, origin_height_ = 0;   // a warp: a world of its own
        built_map_ = map;
        built_map_name_ = s.map_name;
    }
    rebuild(grid, s.map_name);
}

std::vector<float> WorldView3D::map_ground() const {
    std::vector<float> out;
    if (!static_grid_) return out;
    auto [w, h] = static_grid_->map_bounds();
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) out.push_back(ground(*static_grid_, x, y));
    return out;
}

void WorldView3D::rebuild(const MapGrid& grid, const std::string& map_name) {
    // the game the grid is from: its tables, heights and ground looks
    game_ = &Game::of(*grid.data);
    stand_heights_.clear();
    // a modelled room replaces the tiles; around it is the dark of the indoor border
    auto room = load_room(map_name);
    // The height table covers outdoor maps. Use the same room lighting for
    // interiors still drawn as tiles, and keep daylight for games without a table.
    const Heights& heights = game_->heights;
    const MapHeights* solved = heights.map(map_name);
    indoors_ = room.has_value() || (!heights.maps.empty() && !solved);
    lighting_.set_room(sun_, env_.ptr(), indoors_);
    reflections_.clear();
    water_material_.unref();
    if (room) {
        clear_tiles(nullptr);
        heights_map_.clear();
        ground_ = GroundHeights();
        env_->set_bg_color(Color(0, 0, 0));
        build_room(*room);
        return;
    }
    env_->set_bg_color(Sky);
    reflection_env_ = env_->duplicate();
    reflection_env_->set_background(Environment::BG_CLEAR_COLOR);
    reflection_camera_->set_environment(reflection_env_);
    WorldPlan plan =
        plan_world(grid, *game_, map_name, {origin_.first, origin_.second, origin_height_}, plan_ ? &*plan_ : nullptr);
    // the same terrain as before (a metatile changed that it doesn't draw): keep its node
    bool keep = plan.terrain_mesh && plan_ && plan.terrain_mesh == plan_->terrain_mesh;
    clear_tiles(keep ? terrain_node_ : nullptr);
    ground_ = plan.ground;
    heights_map_ = plan.ground.map();
    stand_heights_ = plan.stand_heights;
    build(plan, grid);
    plan_ = std::move(plan);
}

void WorldView3D::clear_tiles(Node* keep) {
    doors_.clear();
    floats_.clear();
    for (int i = 0; i < tiles_->get_child_count(); i++)
        if (Node* child = tiles_->get_child(i); child != keep) child->queue_free();
    terrain_node_ = keep;
    if (!keep) plan_.reset();
}

void WorldView3D::build(const WorldPlan& plan, const MapGrid& grid) {
    // one MultiMesh per kind of block / prop, so even large maps are a handful of draw calls
    struct Look {
        Ref<Mesh> mesh;
        Ref<Material> material;
        Transform3D local;   // the prop's place within its model
    };
    auto look_of = [&](const WorldPlan::Batch& batch) -> std::optional<Look> {
        const std::string& name = batch.name;
        if (name == "floor") return Look{box(Vector3(1, 0.2f, 1)), mat(Color(0.33f, 0.5f, 0.26f)), {}};
        if (name == "floor_dark") return Look{box(Vector3(1, 0.2f, 1)), mat(Color(0.24f, 0.38f, 0.2f)), {}};
        if (name == "wall") return Look{box(Vector3(1, 1.2f, 1)), mat(Color(0.5f, 0.48f, 0.46f)), {}};
        // Keep the shallow sides to close the gap against the terrain bed.
        if (name == "water") return Look{box(Vector3(1, 0.1f, 1)), Ref<Material>(), {}};
        if (name == "door") return Look{box(Vector3(0.9f, 1.0f, 0.2f)), mat(Color(0.55f, 0.32f, 0.15f)), {}};
        if (name == "cliff") return Look{box(Vector3(1, 1, 1)), mat(Color(0.55f, 0.45f, 0.35f)), {}};
        if (name == "blocked") return Look{marker_box(0.9f), marker_material(), {}};
        // an object we know (it has a type) but have no model for yet: the crate in green
        if (name == "identified")
            return Look{marker_box(0.9f), marker_material(Color(0.45f, 0.82f, 0.42f), Color(0.13f, 0.38f, 0.14f)), {}};
        const Model* m = model(name);
        if (!m) return std::nullopt;
        return Look{painted(batch, m->mesh), Ref<Material>(), m->local};
    };
    const TerrainInput& tin = plan.terrain_input;
    const Vector3 world_offset(static_cast<float>(origin_.first), origin_height_, static_cast<float>(origin_.second));

    Ref<ShaderMaterial> water;
    if (plan.water) {
        water.instantiate();
        water->set_shader(ResourceLoader::get_singleton()->load("res://assets/terrain/water.gdshader"));
        water->set_shader_parameter(
            "water_styles",
            ImageTexture::create_from_image(image(plan.water_styles, grid.width, grid.height, Image::FORMAT_RGBA8)));
        water->set_shader_parameter("water_ledges", ImageTexture::create_from_image(image(
                                                        plan.water_ledges, grid.width, grid.height, Image::FORMAT_R8)));
        water->set_shader_parameter("reflection", reflection_view_->get_texture());
        water_material_ = water;
        reflections_ = plan.reflections;
        water->set_shader_parameter("reach", float(Shoreline::Reach));
        water->set_shader_parameter("inland", Shoreline::Inland);
        water->set_shader_parameter("samples_per_tile", float(Shoreline::Samples));
        water->set_shader_parameter("grid_offset", float(grid.offset));
        water->set_shader_parameter("world_offset", world_offset);
        water->set_shader_parameter("shore", ImageTexture::create_from_image(image(
                                                 plan.shore, plan.shore_width, plan.shore_height, Image::FORMAT_RG8)));
    }

    if (plan.terrain) {
        if (terrain_material_.is_null()) {
            terrain_material_.instantiate();
            terrain_material_->set_shader(ResourceLoader::get_singleton()->load(TerrainShader));
        }
        terrain_material_->set_shader_parameter("world_offset", world_offset);
        if (plan.ground_textures) {
            Ref<ImageTexture> coverage = ImageTexture::create_from_image(
                image(plan.ground_coverage, 2 * tin.width, 2 * tin.height, Image::FORMAT_RGBA8));
            if (ground_material_.is_null()) {
                ground_material_.instantiate();
                ground_material_->set_shader(ResourceLoader::get_singleton()->load(GroundShader));
            }
            ground_texture_ = ImageTexture::create_from_image(
                image(plan.ground_rgb, 2 * tin.width, 2 * tin.height, Image::FORMAT_RGB8));
            ground_material_->set_shader_parameter("world_offset", world_offset);
            Ref<Texture2D> meadow = ResourceLoader::get_singleton()->load("res://assets/terrain/meadow.png");
            auto edge_texture = [&](const GroundEdges& e) {
                return ImageTexture::create_from_image(image(e.texels, e.width, e.height, Image::FORMAT_RGBA8));
            };
            Ref<ImageTexture> edges = edge_texture(plan.ground_edges);
            Ref<ImageTexture> palette =
                ImageTexture::create_from_image(image(plan.ground_palette, plan.palette_width, 4, Image::FORMAT_RGBA8));
            for (const auto& material : {ground_material_, terrain_material_, water}) {
                if (material.is_null()) continue;
                material->set_shader_parameter("meadow", meadow);
                material->set_shader_parameter("ground_palette", palette);
                material->set_shader_parameter("ground_edges",
                                               material == water ? edge_texture(plan.shore_edges) : edges);
                if (material == water) {
                    // the land's ground carried out over the water (WorldPlan::shore_rgb)
                    material->set_shader_parameter(
                        "coverage", ImageTexture::create_from_image(image(plan.shore_coverage, 2 * tin.width,
                                                                          2 * tin.height, Image::FORMAT_RGBA8)));
                    material->set_shader_parameter(
                        "ground_colours", ImageTexture::create_from_image(image(plan.shore_rgb, 2 * tin.width,
                                                                                2 * tin.height, Image::FORMAT_RGB8)));
                } else {
                    material->set_shader_parameter("coverage", coverage);
                    material->set_shader_parameter("ground_colours", ground_texture_);
                }
                material->set_shader_parameter("ground_origin",
                                               Vector2(static_cast<float>(tin.x0), static_cast<float>(tin.y0)));
                material->set_shader_parameter("ground_size",
                                               Vector2(static_cast<float>(tin.width), static_cast<float>(tin.height)));
            }
        }
        if (!terrain_node_) {
            auto* mi = memnew(MeshInstance3D);
            mi->set_name("terrain");
            mi->set_mesh(terrain_mesh(*plan.terrain_mesh));
            mi->set_material_override(terrain_material_);
            tiles_->add_child(mi);
            terrain_node_ = mi;
        }
    }

    if (plan.shaded) {
        Ref<ImageTexture> mask = ImageTexture::create_from_image(
            image(plan.shade.shade, plan.shade.width, plan.shade.depth, Image::FORMAT_R8));
        if (water.is_valid()) water->set_shader_parameter("contact_shade", mask);
        terrain_material_->set_shader_parameter("contact_shade", mask);
        ground_material_->set_shader_parameter("contact_shade", mask);
    }

    for (const auto& s : plan.scenes) place_scene(s.name, xform(s.xf), Assets);

    for (size_t i = 0; i < plan.floats.size(); i++) {
        const auto& f = plan.floats[i];
        auto part = [&](const char* mesh, const Xform& at) -> Node3D* {
            const WorldPlan::Batch batch{f.model + "#" + mesh, {}};
            auto look = look_of(batch);
            auto* mi = memnew(MeshInstance3D);
            if (look) mi->set_mesh(look->mesh);
            mi->set_transform(xform(at));
            if (std::string_view(mesh) != "log")
                mi->set_cast_shadows_setting(GeometryInstance3D::SHADOW_CASTING_SETTING_OFF);
            tiles_->add_child(mi);
            return mi;
        };
        for (size_t log = 0; log < f.body.buoyancy.logs.size(); log++) {
            const FloatParts at = float_parts(f, log, {f.body.rest, 0});
            floats_.push_back({i, log, part("log", at.log), part("foam", at.foam), part("deep", at.deep)});
        }
    }

    // Each batch is cut into square chunks of the world: Godot culls a MultiMesh as a whole,
    // by its bounds, so one MultiMesh for all of a map's trees (over a thousand where a forest
    // rings the map and its widened neighbours) is drawn whole every frame, and again for
    // every shadow cascade, however few of them the camera sees. The camera looks north, so
    // the chunks drawn reach about twice as far north of the player as south. Finer or
    // non-square chunks were at most about 10% faster, with up to 65% more draw calls.
    for (const auto& b : plan.batches) {
        if (b.xf.empty()) continue;
        auto look = look_of(b);
        if (!look) continue;   // a prop with no model in the kits
        std::map<std::pair<int, int>, std::vector<const Xform*>> chunks;
        for (const Xform& xf : b.xf) {
            auto chunk = [](float at) { return static_cast<int>(std::floor(at / ChunkTiles)); };
            chunks[{chunk(xf.origin[0]), chunk(xf.origin[2])}].push_back(&xf);
        }
        std::string name = b.name;
        std::replace(name.begin(), name.end(), '/', '_');
        Ref<Material> material = b.name == "water" ? Ref<Material>(water) : look->material;
        for (const auto& [at, xfs] : chunks) {
            Ref<MultiMesh> mm;
            mm.instantiate();
            mm->set_transform_format(MultiMesh::TRANSFORM_3D);
            mm->set_use_custom_data(b.sway.has_value());
            mm->set_mesh(look->mesh);
            mm->set_instance_count(static_cast<int>(xfs.size()));
            for (size_t i = 0; i < xfs.size(); i++) {
                mm->set_instance_transform(static_cast<int>(i), xform(*xfs[i]) * look->local);
                if (b.sway) {
                    const float later = static_cast<float>(b.later_of(static_cast<size_t>(xfs[i] - b.xf.data())));
                    mm->set_instance_custom_data(static_cast<int>(i), Color(later, 0, 0, 0));
                }
            }
            auto* mmi = memnew(MultiMeshInstance3D);
            mmi->set_name(gstr(name));
            mmi->set_multimesh(mm);
            if (material.is_valid()) mmi->set_material_override(material);
            tiles_->add_child(mmi);
        }
    }
}

float WorldView3D::ground(const MapGrid& grid, int x, int y) const { return ground_.at(grid, x, y); }

float WorldView3D::ground_at(const MapGrid& grid, Vector2 pos, bool afloat, std::optional<int> level,
                             bool at_rest) const {
    int x0 = static_cast<int>(std::floor(pos.x)), y0 = static_cast<int>(std::floor(pos.y));
    float fx = pos.x - x0, fy = pos.y - y0;
    // the deck they're on over a tile, if any
    auto deck = [&](int x, int y) -> const WorldPlan::Deck* {
        if (!plan_ || !level) return nullptr;
        auto it = plan_->decks.find({x, y});
        return it == plan_->decks.end() || it->second.under == level ? nullptr : &it->second;
    };
    auto g = [&](int x, int y) {
        auto it = afloat ? stand_heights_.end() : stand_heights_.find({x, y});
        float stand = it == stand_heights_.end() ? 0.f : it->second;
        if (it != stand_heights_.end() && session && !at_rest)
            stand = session->presentation().float_top(x, y, session->render_frame()).value_or(stand);
        if (const auto* on = deck(x, y)) return on->height + stand;
        return ground(grid, x, y) + (plan_ && plan_->decks.contains({x, y}) ? 0.f : stand);
    };
    // on a bridge's ramp and its ends: the slope under their feet, which bends between the tiles' middles
    auto ramp = [&](int x, int y) {
        const auto* on = deck(x, y);
        return on && (on->rise_x != 0 || on->rise_y != 0);
    };
    if (ramp(x0, y0) || (fx > 0 && ramp(x0 + 1, y0)) || (fy > 0 && ramp(x0, y0 + 1))) {
        const int x = x0 + (fx >= 0.5f), y = y0 + (fy >= 0.5f);
        const auto* on = deck(x, y);
        return g(x, y) + (on ? on->rise_x * (pos.x - x) + on->rise_y * (pos.y - y) : 0.f);
    }
    float top = g(x0, y0) + (fx > 0 ? (g(x0 + 1, y0) - g(x0, y0)) * fx : 0);
    if (fy <= 0) return top;
    float bottom = g(x0, y0 + 1) + (fx > 0 ? (g(x0 + 1, y0 + 1) - g(x0, y0 + 1)) * fx : 0);
    return top + (bottom - top) * fy;
}

WorldView3D::Person WorldView3D::make_person(const std::optional<CharacterLook>& look, const std::string& mount) {
    Person p;
    p.root = memnew(Node3D);
    p.shadow = lighting_.foot_shadow();
    p.root->add_child(p.shadow);
    p.look = look;
    p.mount = mount;
    if (look) {
        auto* m = memnew(CharacterModel);
        if (m->load(*look, lighting_, mount)) {
            p.model = m;
            p.root->add_child(m);
        } else memdelete(m);
    }
    if (!p.model) {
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
        nose->set_material_override(mat(Color(0, 0, 0)));
        p.root->add_child(p.body);
        p.root->add_child(nose);
    }
    float top = p.model ? look->height : 1.0f;
    // the reflection's camera sees the person (not their shadow or label)
    std::vector<Node*> todo{p.root};
    while (!todo.empty()) {
        Node* n = todo.back();
        todo.pop_back();
        for (int i = 0; i < n->get_child_count(); i++) todo.push_back(n->get_child(i));
        if (auto* g = Object::cast_to<GeometryInstance3D>(n); g && g != p.shadow) {
            g->set_layer_mask(g->get_layer_mask() | People);
            auto* mi = Object::cast_to<MeshInstance3D>(n);
            for (int i = 0; mi && mi->get_mesh().is_valid() && i < mi->get_mesh()->get_surface_count(); i++)
                if (Ref<ShaderMaterial> m = mi->get_active_material(i); m.is_valid()) p.paints.push_back(m);
        }
    }
    p.label = memnew(Label3D);
    p.label->set_position(Vector3(0, top + 0.3f, 0));
    p.label->set_billboard_mode(BaseMaterial3D::BILLBOARD_ENABLED);
    p.label->set_font_size(48);
    p.label->set_pixel_size(0.006f);
    p.root->add_child(p.label);
    add_child(p.root);
    return p;
}

namespace {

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
    if (hand_made) look.height = hand_made->height;
    return look;
}

}  // namespace

std::optional<CharacterLook> WorldView3D::look_for(const Presentation::Track& t) const {
    if (!t.is_player) {
        const auto& names = session->data().gfx_names;
        auto it = names.find(t.gfx_id);
        if (it == names.end()) return std::nullopt;
        const CharacterLook* l = session->looks.for_gfx(it->second);
        if (generated_characters)
            if (auto g = generated(it->second, l)) return g;
        if (l) return *l;
        return std::nullopt;
    }
    const auto& player = session->snapshot().player;
    int gender = player ? player->gender : 0;
    const CharacterLook* found = session->looks.for_player(gender);
    if (!found) return std::nullopt;
    CharacterLook look = *found;
    if (generated_characters)
        if (auto g = generated(session->looks.player_gfx(gender), &look)) look = *g;
    if (!player_model_override.empty()) look.model = player_model_override;

    return look;
}

void WorldView3D::update_fly_bird(Person& player, Vector3 at, double delta) {
    const auto& fly = session->snapshot().fly;
    bool out = fly && fly->bird;
    if (out && !bird_) {
        String path = String(Assets) + FlyBirdModel + ".glb";
        Ref<PackedScene> s;
        if (ResourceLoader::get_singleton()->exists(path)) s = ResourceLoader::get_singleton()->load(path);
        if (s.is_null()) UtilityFunctions::push_warning("model ", path, " not found");
        else {
            bird_ = Object::cast_to<Node3D>(s->instantiate());
            lighting_.shade(bird_);
            add_child(bird_);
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

std::string WorldView3D::mount_for(const Presentation::Track& t) const {
    if (!t.is_player) return "";
    if (const auto& fly = session->snapshot().fly; fly && fly->bird && fly->rider) return FlyBirdModel;
    const auto& player = session->snapshot().player;
    return player && player->on_bike ? BikeModel : "";
}

void WorldView3D::_process(double delta) {
    if (!session) {   // a map shown on its own (show_map): no game, no people
        update_reflection();
        return;
    }
    // The grid is re-read whenever the map is loaded, so its version alone says when to
    // rebuild. (The snapshot's map id changes before the new map is loaded, during a warp.)
    // the camera sees past the game's buffer: the bridge draws the connected maps on
    session->need_grid_margin(WideDepth);
    const MapGrid* grid = session->grid();
    if (const MapGrid* wide = session->wide_grid(); wide && session->grid_version() != built_version_) {
        // the game sank or raised a log: that is drawn as it moves (update_floats)
        if (!built_grid_ || std::pair{session->snapshot().map_group, session->snapshot().map_num} != built_map_ ||
            !same_but_floats(*built_grid_, *wide, session->game()))
            build_world(*wide);
        built_grid_ = *wide;
        built_version_ = session->grid_version();
    }
    const auto& pres = session->presentation();
    double frame = session->render_frame();
    std::set<int> seen;
    player_animation_.clear();
    for (const auto& [slot, t] : pres.tracks()) {
        seen.insert(slot);
        auto look = look_for(t);
        auto mount = mount_for(t);
        if (auto it = people_.find(slot);
            it != people_.end() && (it->second.look != look || it->second.mount != mount)) {
            // sprite changed (or the player's gender, or they got on or off the bike): rebuild
            it->second.root->queue_free();
            people_.erase(it);
        }
        auto it = people_.find(slot);
        if (it == people_.end()) it = people_.emplace(slot, make_person(look, mount)).first;
        Person& p = it->second;

        p.root->set_visible(t.visible);
        TileVec at = t.at(frame);
        Vector2 pos(at.x, at.y);
        // rounded half to even, as the C# client did (Mathf.RoundToInt)
        // surfing, the player passes under a bridge's deck, at the water's level
        const auto& player = session->snapshot().player;
        const bool surfing = t.is_player && player && player->surfing;
        float h = grid ? ground_at(*grid, pos, surfing, t.level) : 0;
        // a ledge hop peaks at 3/4 of a tile, as the GBA's (12 of 16 pixels): it clears the ledge
        // models' lip (tools/blender/overworld/ledges.py, HEIGHT) as it passes over it
        float hop = t.hop(frame) * HopHeight;
        p.root->set_position(Vector3(pos.x + 0.5f, h + hop, pos.y + 0.5f));
        // Stay just above the floor (including rugs), even during a jump.
        p.shadow->set_visible(p.mount != FlyBirdModel);
        p.shadow->set_position(Vector3(0, 0.025f - hop, 0));
        float size = (p.mount == BikeModel ? 1.3f : 1.f) - 0.5f * hop;
        p.shadow->set_scale(Vector3(size, 1, size));
        p.label->set_visible(session->debug_overlays && !t.is_player);
        if (p.label->is_visible()) p.label->set_text(String::num_int64(t.local_id));
        if (t.is_player) update_fly_bird(p, p.root->get_position(), delta);
        // on the water (surfing), the reflection stays under them; eased as they jump on or off
        int bx = static_cast<int>(std::floor(t.to.x)) + (grid ? grid->offset : 0);
        int by = static_cast<int>(std::floor(t.to.y)) + (grid ? grid->offset : 0);
        bool afloat = grid && grid->defined(bx, by) && grid->data->surfable.contains(grid->behavior_at(bx, by));
        float lift = afloat ? 0.f : ReflectionLift;
        if (p.lift < 0) p.lift = lift;
        else p.lift += (lift - p.lift) * static_cast<float>(1.0 - std::exp(-10.0 * delta));
        for (auto& m : p.paints) m->set_shader_parameter("reflection_lift", p.lift);
        if (p.model) {
            p.model->update_from(t, frame, delta);
            if (t.is_player) player_animation_ = p.model->current_animation();
            if (t.is_player && !p.mount.empty() && p.mount == FlyBirdModel) p.model->face(bird_yaw_);
            continue;
        }
        p.root->set_rotation(Vector3(0, yaw(t.facing), 0));
        Color color = t.is_player           ? Color(1, 1, 1)
                      : t.trainer_type != 0 ? Color(0.9f, 0.47f, 0.35f)
                                            : Color(0.75f, 0.55f, 0.95f);
        Ref<StandardMaterial3D> m = p.body->get_material_override();
        if (m.is_null() || m->get_albedo() != color) p.body->set_material_override(mat(color));
    }
    for (auto it = people_.begin(); it != people_.end();) {
        if (seen.contains(it->first)) ++it;
        else {
            it->second.root->queue_free();
            it = people_.erase(it);
        }
    }

    update_marks(grid, frame);
    update_doors(frame);
    update_floats(frame);

    if (const auto* pl = pres.player()) {
        TileVec pa = pl->at(frame);
        Vector2 a(pa.x, pa.y);
        const auto& player = session->snapshot().player;
        // the camera doesn't bob with what floats under them
        const float under = grid ? ground_at(*grid, a, player && player->surfing, pl->level, true) : 0;
        Vector3 target(a.x + 0.5f, 0.5f + under, a.y + 0.5f);
        // Filter only the camera. A ~29 ms half-life keeps steps responsive at any render rate.
        if (!camera_ready_ || camera_focus_.distance_squared_to(target) > 1.5f * 1.5f) camera_focus_ = target;
        else camera_focus_ = camera_focus_.lerp(target, 1.0 - std::exp(-24.0 * delta));
        camera_ready_ = true;
        camera_->set_position(camera_focus_ + camera_offset() * zoom);
        sun_->set_param(Light3D::PARAM_SHADOW_MAX_DISTANCE, ShadowReach * std::max(1.f, zoom));
        camera_->look_at(camera_focus_, Vector3(0, 1, 0));
    } else {
        camera_ready_ = false;
    }
    update_reflection();
}

void WorldView3D::update_reflection() {
    // the reflecting water nearest to where the camera looks: its surface is the mirror
    const Transform3D eye = camera_->get_global_transform();
    const Vector3 forward = -eye.basis.get_column(2);
    const bool ortho = camera_->get_projection() == Camera3D::PROJECTION_ORTHOGONAL;
    float reach = ortho ? camera_->get_size() : ReflectionReach * std::max(1.f, zoom);
    const WorldPlan::Reflection* mirror = nullptr;
    if (water_material_.is_valid() && forward.y < -0.05f) {
        float best = reach * reach;
        for (const auto& r : reflections_) {
            Vector3 at = eye.origin + forward * ((r.height - eye.origin.y) / forward.y);
            float d2 = (at.x - r.x) * (at.x - r.x) + (at.z - r.z) * (at.z - r.z);
            if (d2 < best) best = d2, mirror = &r;
        }
    }
    if (!mirror) {
        reflection_view_->set_update_mode(SubViewport::UPDATE_DISABLED);
        if (water_material_.is_valid()) water_material_->set_shader_parameter("reflecting", 0.f);
        return;
    }
    // The camera mirrored in the plane y = h is a reflection (det -1), which a camera
    // can't be; with its X axis turned back it is a rotation again, and sees the reflection
    // mirrored left to right. The water shader reads it so (1 - x).
    const float h = mirror->height;
    Basis b = eye.basis;
    Vector3 x = b.get_column(0), y = b.get_column(1), z = b.get_column(2);
    b.set_column(0, Vector3(-x.x, x.y, -x.z));
    b.set_column(1, Vector3(y.x, -y.y, y.z));
    b.set_column(2, Vector3(z.x, -z.y, z.z));
    reflection_camera_->set_global_transform(Transform3D(b, Vector3(eye.origin.x, 2 * h - eye.origin.y, eye.origin.z)));
    reflection_camera_->set_projection(camera_->get_projection());
    reflection_camera_->set_fov(camera_->get_fov());
    reflection_camera_->set_size(camera_->get_size());
    reflection_camera_->set_keep_aspect_mode(camera_->get_keep_aspect_mode());
    reflection_camera_->set_near(camera_->get_near());
    reflection_camera_->set_far(camera_->get_far());
    Vector2 size = get_viewport()->get_visible_rect().size * ReflectionScale;
    reflection_view_->set_size(Vector2i(std::max(1, static_cast<int>(size.x)), std::max(1, static_cast<int>(size.y))));
    reflection_view_->set_update_mode(SubViewport::UPDATE_ALWAYS);
    reflection_sun_->set_global_transform(sun_->get_global_transform());
    reflection_sun_->set_color(sun_->get_color());
    reflection_sun_->set_param(Light3D::PARAM_ENERGY, sun_->get_param(Light3D::PARAM_ENERGY));
    water_material_->set_shader_parameter("reflecting", 1.f);
    water_material_->set_shader_parameter("reflection_height", h);
}

void WorldView3D::update_marks(const MapGrid* grid, double frame) {
    struct Instance {
        Transform3D xf;
        Color custom;
        float progress;
    };
    std::vector<Instance> batches[2];
    float since = static_cast<float>(frame - session->presentation().frame());
    for (const auto& m : session->snapshot().marks) {
        if (!grid) break;
        // the marks of a bridge people also pass under are on the ground below it
        const MapGrid& below = plan_ && plan_->under_decks ? *plan_->under_decks : *grid;
        MarkDraw d = mark_draw(m, since);
        if (d.opacity <= 0) continue;
        bool ripple = d.kind == emerald::MarkKind::Ripple;
        Vector2 at(d.at.x, d.at.y);
        Transform3D xf;
        if (ripple) xf.basis.scale(Vector3(RippleTiles, 1, RippleTiles));
        xf.origin = Vector3(at.x + 0.5f, ground_at(*grid, at) + MarkLift, at.y + 0.5f);
        Color custom;
        if (ripple) {
            // on surfable water it keeps inside the coast; a puddle's ripple is its own
            int beh = below.behavior_at(static_cast<int>(at.x) + below.offset, static_cast<int>(at.y) + below.offset);
            bool water = game_ && game_->data.surfable.contains(beh);
            // w: the next picture + 1 in its whole part, how far toward it in its fraction
            float next = static_cast<float>(d.next_shape + 1) + std::min(d.shape_blend, 0.999f);
            custom = Color(static_cast<float>(d.shape), d.opacity, water ? 1.f : 0.f, next);
        } else custom = Color(static_cast<float>(d.kind), static_cast<float>(d.shape), d.opacity, 0);
        batches[ripple ? 1 : 0].push_back({xf, custom, d.progress});
    }
    // newest first: where marks overlap, the first drawn keeps the pixel (the shaders' stencil)
    for (auto& b : batches)
        std::stable_sort(b.begin(), b.end(),
                         [](const Instance& a, const Instance& c) { return a.progress < c.progress; });
    for (int i = 0; i < 2; i++) {
        if (!marks_[i]) {
            if (batches[i].empty()) continue;
            Ref<PlaneMesh> quad;
            quad.instantiate();
            quad->set_size(Vector2(1, 1));
            Ref<MultiMesh> mm;
            mm.instantiate();
            mm->set_transform_format(MultiMesh::TRANSFORM_3D);
            mm->set_use_custom_data(true);
            mm->set_mesh(quad);
            Ref<ShaderMaterial> material;
            material.instantiate();
            material->set_shader(ResourceLoader::get_singleton()->load(MarkShaders[i]));
            marks_[i] = memnew(MultiMeshInstance3D);
            marks_[i]->set_name(i == 0 ? "GroundMarks" : "Ripples");
            marks_[i]->set_multimesh(mm);
            marks_[i]->set_material_override(material);
            marks_[i]->set_cast_shadows_setting(GeometryInstance3D::SHADOW_CASTING_SETTING_OFF);
            add_child(marks_[i]);
        }
        if (i == 1 && water_material_.ptr() != ripples_water_) {
            // the coast of the world built last
            Ref<ShaderMaterial> material = marks_[i]->get_material_override();
            ripples_water_ = water_material_.ptr();
            material->set_shader_parameter("has_shore", water_material_.is_valid());
            if (water_material_.is_valid())
                for (const char* name : {"shore", "reach", "inland", "samples_per_tile", "grid_offset"})
                    material->set_shader_parameter(name, water_material_->get_shader_parameter(name));
        }
        Ref<MultiMesh> mm = marks_[i]->get_multimesh();
        int n = static_cast<int>(batches[i].size());
        // the game has at most 64 sprites, so the buffer rarely grows
        if (mm->get_instance_count() < n) mm->set_instance_count(std::max(n, 32));
        mm->set_visible_instance_count(n);
        for (int k = 0; k < n; k++) {
            mm->set_instance_transform(k, batches[i][static_cast<size_t>(k)].xf);
            mm->set_instance_custom_data(k, batches[i][static_cast<size_t>(k)].custom);
        }
    }
}

Vector3 WorldView3D::camera_offset() const {
    // Outdoors, frames the same 15x10 tiles as the GBA screen (at least that much in both directions,
    // whatever the window's shape). Fov is vertical; seen at a pitch, the ground's depth is
    // foreshortened by sin(pitch).
    Vector2 size = get_viewport()->get_visible_rect().size;
    float aspect = size.y > 0 ? size.x / size.y : 1.5f;
    float pitch = Math::deg_to_rad(indoors_ ? RoomPitchDeg : CameraPitchDeg);
    float half_height = std::max(GbaTilesDown / 2 * std::sin(pitch), GbaTilesAcross / 2 / aspect);
    float distance = half_height / std::tan(Math::deg_to_rad(CameraFovDeg) / 2);
    if (indoors_) distance *= RoomDistanceScale;
    return Vector3(0, std::sin(pitch), std::cos(pitch)) * distance;
}

void WorldView3D::_unhandled_input(const Ref<InputEvent>& event) {
    if (!session) return;
    Ref<InputEventMouseButton> mb = event;
    if (mb.is_null() || !mb->is_pressed()) return;
    if (mb->get_button_index() == MOUSE_BUTTON_WHEEL_UP || mb->get_button_index() == MOUSE_BUTTON_WHEEL_DOWN) {
        zoom = std::clamp(zoom * (mb->get_button_index() == MOUSE_BUTTON_WHEEL_UP ? 0.9f : 1.1f), 0.6f, 4.f);
        get_viewport()->set_input_as_handled();
    }
}

}  // namespace gba3d
