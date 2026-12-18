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
#include <godot_cpp/classes/world_environment.hpp>
#include <godot_cpp/core/math.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

#include "character_model.hpp"
#include "json_read.hpp"
#include "game_session.hpp"
#include "map_features.hpp"
#include "map_view_2d.hpp"
#include "objects.hpp"
#include "shoreline.hpp"
#include "terrain.hpp"
#include "tiles.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

constexpr float Pi = static_cast<float>(Math::PI), Tau = static_cast<float>(Math::TAU);

const Color Sky(0.55f, 0.72f, 0.9f);

/// Camera tilt below the horizon; the GBA is top-down, so fairly steep.
constexpr float CameraPitchDeg = 52.f;
constexpr float RoomPitchDeg = 55.f;
constexpr float RoomDistanceScale = 0.91f;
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
/// How far past the game's map buffer the connected maps are drawn on (GridReader::widen),
/// on top of its gen3::MapOffset tiles: enough that the camera doesn't see where they stop.
constexpr int WideDepth = 20;
/// The ground the GBA screen shows around the player: 240x160 px = 15x10 tiles.
constexpr float GbaTilesAcross = 15.f, GbaTilesDown = 10.f;

// -- props: our overworld models (tools/blender/overworld) and, for grass, the Kenney Nature
//    Kit (CC0, see assets/kenney_nature/License.txt). Names are paths under assets/.
const char* Assets = "res://assets/";
// what objects (trees, signs, buildings) are drawn with is data: native/data/object_types.json
const char *GrassTuft = "kenney_nature/grass", *TallGrass = "kenney_nature/grass_large", *TallGrassBush = "kenney_nature/plant_bush";

// -- rooms: interiors modelled piece by piece (tools/blender/interior)
const char* InteriorAssets = "res://assets/interior/";

const char* TerrainShader = "res://assets/terrain/terrain.gdshader";
const char* GroundShader = "res://assets/terrain/ground.gdshader";
/// Materials of models (by name, as their glb has them) that are ground: drawn with the
/// terrain's ground under them (ground.gdshader) instead, so they run into it.
const std::set<std::string> GroundSurfaces = {"ledge_grass"};
/// Ground colours (sRGB) where the heights have none: past the maps, in the border.
const Colour Ground{0.45f, 0.62f, 0.38f}, BorderGround{0.3f, 0.45f, 0.26f};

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
    idx.resize(static_cast<int64_t>(t.indices.size()));
    for (size_t i = 0; i < t.indices.size(); i++) idx.set(static_cast<int64_t>(i), static_cast<int32_t>(t.indices[i]));
    Array arrays;
    arrays.resize(Mesh::ARRAY_MAX);
    arrays[Mesh::ARRAY_VERTEX] = pos;
    arrays[Mesh::ARRAY_NORMAL] = nrm;
    arrays[Mesh::ARRAY_COLOR] = col;
    arrays[Mesh::ARRAY_TEX_UV] = uv;
    arrays[Mesh::ARRAY_TEX_UV2] = uv2;
    arrays[Mesh::ARRAY_INDEX] = idx;
    Ref<ArrayMesh> mesh;
    mesh.instantiate();
    if (n) mesh->add_surface_from_arrays(Mesh::PRIMITIVE_TRIANGLES, arrays);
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
Ref<StandardMaterial3D> marker_material(Color fill = Color(0.95f, 0.95f, 0.95f), Color frame = Color(0.35f, 0.35f, 0.38f)) {
    constexpr int N = 64;
    Ref<Image> img = Image::create_empty(N, N, true, Image::FORMAT_RGB8);
    for (int y = 0; y < N; y++)
        for (int x = 0; x < N; x++) {
            bool line = std::abs(x - y) <= 2 || std::abs(x + y - (N - 1)) <= 2 || x < 3 || y < 3 || x >= N - 3 || y >= N - 3;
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

float floor_height(int elev) { return elev == 0 || elev == 15 ? 0 : (elev - 3) * 0.5f; }

constexpr float HalfStep = 0.5f;   // world units per half-step of solved height: a cliff is a tile tall

/// The kit's mesh for a ledge shape; each is modelled dropping south and turned by yaw.
std::string ledge_piece(LedgeShape shape) {
    const char* name = "ledge_straight";
    switch (shape) {
        case LedgeShape::EndLeft: name = "ledge_end_left"; break;
        case LedgeShape::EndRight: name = "ledge_end_right"; break;
        case LedgeShape::Single: name = "ledge_single"; break;
        case LedgeShape::OuterCorner: name = "ledge_corner_outer"; break;
        case LedgeShape::InnerCorner: name = "ledge_corner_inner"; break;
        default: break;
    }
    return std::string("overworld/ledges#") + name;
}

/// Stable pseudo-random value in [0, 1) per tile and salt, so props don't reshuffle on rebuild.
float hash(int x, int y, int salt) {
    // unsigned, so the products wrap (as the C# client's unchecked ints did)
    uint32_t h = static_cast<uint32_t>(x) * 73856093u ^ static_cast<uint32_t>(y) * 19349663u ^ static_cast<uint32_t>(salt) * 83492791u;
    h ^= h >> 13;
    h *= 0x5bd1e995;
    h ^= h >> 15;
    return (h & 0xFFFFFF) / static_cast<float>(0x1000000);
}

Transform3D place(Vector3 at, float yaw, float scale) {
    return Transform3D(Basis(Vector3(0, 1, 0), yaw).scaled(Vector3(scale, scale, scale)), at);
}

std::optional<std::pair<Ref<Mesh>, Transform3D>> find_mesh(Node* node, const Transform3D& parent, const String& named) {
    auto* n3 = Object::cast_to<Node3D>(node);
    Transform3D xf = n3 ? parent * n3->get_transform() : parent;
    if (auto* mi = Object::cast_to<MeshInstance3D>(node); mi && mi->get_mesh().is_valid() && (named.is_empty() || node->get_name() == StringName(named)))
        return std::pair(mi->get_mesh(), xf);
    for (int i = 0; i < node->get_child_count(); i++)
        if (auto r = find_mesh(node->get_child(i), xf, named)) return r;
    return std::nullopt;
}

String gstr(const std::string& s) { return String::utf8(s.c_str()); }

}  // namespace

struct RoomPiece {
    std::string name;
    Vector3 position;
    float yaw = 0;
    /// Uniform scale about the piece's origin (optional; 1 when absent).
    float scale = 1.f;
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
        room.pieces.push_back(std::move(piece));
    }
    if (const auto& fs = J::field(j, "floor_shade"); fs.is_object())
        room.floor_shade = FloorShade{J::string(fs, "image", ""), J::numbers(fs, "rect"), J::number(fs, "height", 0.f)};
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
    add_child(sun_);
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

Ref<Mesh> WorldView3D::painted(const std::string& name, const Ref<Mesh>& mesh) {
    bool grounded = !heights_map_.empty() && ground_material_.is_valid();
    auto& cache = painted_[grounded];
    if (auto it = cache.find(name); it != cache.end()) return it->second;
    Ref<ArrayMesh> copy = mesh->duplicate();
    if (copy.is_null()) return mesh;
    for (int i = 0; i < copy->get_surface_count(); i++) {
        Ref<Material> m = copy->surface_get_material(i);
        if (grounded && m.is_valid() && GroundSurfaces.contains(std::string(m->get_name().utf8().get_data())))
            copy->surface_set_material(i, ground_material_);
        else
            copy->surface_set_material(i, lighting_.paint(mesh, m));
    }
    cache[name] = copy;
    return copy;
}

void WorldView3D::place_scene(const std::string& name, const Transform3D& xf, const char* dir) {
    String path = String(dir) + gstr(name) + ".glb";
    std::string key = path.utf8().get_data();
    auto it = scenes_.find(key);
    if (it == scenes_.end()) {
        Ref<PackedScene> s;
        if (ResourceLoader::get_singleton()->exists(path)) s = ResourceLoader::get_singleton()->load(path);
        if (s.is_null()) UtilityFunctions::push_warning("model ", gstr(name), " not found");
        it = scenes_.emplace(key, s).first;
    }
    if (it->second.is_null()) return;
    auto* node = Object::cast_to<Node3D>(it->second->instantiate());
    if (!node) return;
    lighting_.shade(node);
    node->set_transform(xf);
    tiles_->add_child(node);
}

void WorldView3D::build_room(const RoomFile& room) {
    // Room coordinates are map coordinates: tile (x, y) spans [x, x+1] x [y, y+1], as for the
    // tiles, so the pieces need no offset.
    for (const auto& p : room.pieces) place_scene(p.name, place(p.position, Math::deg_to_rad(p.yaw), p.scale), InteriorAssets);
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
        m->set_texture(BaseMaterial3D::TEXTURE_ALBEDO, ResourceLoader::get_singleton()->load(String(InteriorAssets) + "rooms/" + gstr(fs.image)));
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

void WorldView3D::build_world(const MapGrid& live) {
    const auto& s = session->snapshot();
    if (!reader_) reader_.emplace(GameSession::game_data());
    // the camera sees past the game's buffer: draw the connected maps on, from the ROM
    auto& core = session->host().core();
    auto wide = reader_->widen(core, live, s.map_group, s.map_num, WideDepth);
    // a read the ROM couldn't serve: draw the game's buffer alone, and don't let the failed
    // read (the view's, not the game's) stop the game
    if (!core.error().empty()) {
        core.clear_error();
        wide.reset();
    }
    const MapGrid& grid = wide ? *wide : live;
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
            if (const MapHeights* mh = GameSession::heights().map(s.map_name))
                for (const auto& c : mh->connections)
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
    for (int i = 0; i < tiles_->get_child_count(); i++) tiles_->get_child(i)->queue_free();
    stand_heights_.clear();
    // a modelled room replaces the tiles; around it is the dark of the indoor border
    auto room = load_room(map_name);
    // The height table covers outdoor maps. Use the same room lighting for
    // interiors still drawn as tiles, and keep daylight for games without a table.
    const Heights& heights = GameSession::heights();
    const MapHeights* solved = heights.map(map_name);
    indoors_ = room.has_value() || (!heights.maps.empty() && !solved);
    lighting_.set_room(sun_, env_.ptr(), indoors_);
    if (room) {
        heights_map_.clear();
        env_->set_bg_color(Color(0, 0, 0));
        build_room(*room);
        return;
    }
    env_->set_bg_color(Sky);
    const Data& d = GameSession::game_data();
    // props' looks are seeded by where they stand in the world (origin_), not in this map, so
    // the same tree is the same tree when it's seen from the map next door
    auto wh = [&](int x, int y, int salt) { return hash(x + origin_.first, y + origin_.second, salt); };
    // one MultiMesh per kind of block / prop, so even large maps are a handful of draw calls
    struct Batch {
        std::string name;
        Ref<Mesh> mesh;
        Ref<Material> material;
        Transform3D local;   // the prop's place within its model
        std::vector<Transform3D> xf;
    };
    std::vector<Batch> batches;
    std::map<std::string, size_t> index;
    auto add_batch = [&](const std::string& name, Ref<Mesh> mesh, Ref<Material> material, Transform3D local = Transform3D()) {
        index[name] = batches.size();
        batches.push_back({name, mesh, material, local, {}});
    };
    add_batch("floor", box(Vector3(1, 0.2f, 1)), mat(Color(0.33f, 0.5f, 0.26f)));
    add_batch("floor_dark", box(Vector3(1, 0.2f, 1)), mat(Color(0.24f, 0.38f, 0.2f)));
    add_batch("wall", box(Vector3(1, 1.2f, 1)), mat(Color(0.5f, 0.48f, 0.46f)));
    // Keep the shallow sides to close the gap against the terrain bed.
    add_batch("water", box(Vector3(1, 0.1f, 1)), Ref<Material>());
    add_batch("door", box(Vector3(0.9f, 1.0f, 0.2f)), mat(Color(0.55f, 0.32f, 0.15f)));
    add_batch("cliff", box(Vector3(1, 1, 1)), mat(Color(0.55f, 0.45f, 0.35f)));
    add_batch("blocked", marker_box(0.9f), marker_material());
    // an object we know (it has a type) but have no model for yet: the crate in green
    add_batch("identified", marker_box(0.9f), marker_material(Color(0.45f, 0.82f, 0.42f), Color(0.13f, 0.38f, 0.14f)));
    auto at = [&](const char* name) -> std::vector<Transform3D>& { return batches[index[name]].xf; };
    auto prop = [&](const std::string& name, const Transform3D& xf) {
        auto it = index.find(name);
        if (it == index.end()) {
            const Model* m = model(name);
            if (!m) return;
            add_batch(name, painted(name, m->mesh), Ref<Material>(), m->local);
            it = index.find(name);
        }
        Batch& b = batches[it->second];
        b.xf.push_back(xf * b.local);
    };
    auto translate = [](Vector3 v) { return Transform3D(Basis(), v); };

    auto [mw, mh] = grid.map_bounds();
    // Use solved heights only for the layout the buffer holds.
    heights_map_ = solved && solved->width == mw && solved->height == mh ? map_name : "";
    constexpr int Margin = 6;   // border forest drawn beyond the map buffer
    int x0 = -grid.offset - Margin, y0 = -grid.offset - Margin;
    int x1 = mw + grid.offset + 1 + Margin, y1 = mh + grid.offset + Margin;
    auto found = features::find(grid, Margin);
    // ledge tiles: a ridge piece instead of a wall box (dressed below)
    std::set<std::pair<int, int>> ledges;
    for (const auto& f : found)
        if (f.kind == FeatureKind::Ledge) ledges.insert({f.x, f.y});
    // objects (objects.hpp: trees, signs, buildings, ...), and which one stands on each tile
    const ObjectMap& objects = ObjectMap::of(d);
    const Tiles& tiles = Tiles::of(d);
    const auto placed = objects.find(grid, map_name, Margin);
    std::map<std::pair<int, int>, const ObjectInstance*> object_on;
    for (const auto& o : placed)
        for (int j = 0; j < o.height; j++)
            for (int i = 0; i < o.width; i++)
                if (object_on.try_emplace({o.x + i, o.y + j}, &o).second)
                    if (const ObjectType* t = objects.type(o.type); t && t->stand_height != 0)
                        stand_heights_[{o.x + i, o.y + j}] = t->stand_height;
    auto object_at = [&](int x, int y) -> const ObjectType* {
        auto it = object_on.find({x, y});
        return it == object_on.end() ? nullptr : objects.type(it->second->type);
    };
    auto defined_at = [&](int x, int y) { return grid.defined(x + grid.offset, y + grid.offset); };
    auto ground_of = [&](int x, int y) { return ground(grid, x, y); };
    // with solved heights the ground is one terrain mesh (terrain.hpp) instead of boxes
    const bool terrain = !heights_map_.empty();
    using Surface = Shoreline::Surface;
    std::vector<Surface> surfaces(grid.width * grid.height);
    TerrainInput tin;
    if (terrain) {
        tin.x0 = x0, tin.y0 = y0, tin.width = x1 - x0, tin.height = y1 - y0;
        tin.tiles.resize(static_cast<size_t>(tin.width) * tin.height);
        tin.styles = &GameSession::heights().styles;
        tin.origin[0] = static_cast<float>(origin_.first);
        tin.origin[1] = origin_height_;
        tin.origin[2] = static_cast<float>(origin_.second);
    }
    auto terrain_tile = [&](int x, int y) -> TerrainTile& {
        return tin.tiles[static_cast<size_t>(y - y0) * tin.width + (x - x0)];
    };
    for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++) {
            bool defined = defined_at(x, y);
            const ObjectType* object = object_at(x, y);
            if (!defined) {
                // outside the buffer the game draws the border block; give border trees ground to stand on
                if (object && terrain) terrain_tile(x, y) = {TerrainTile::Kind::Flat, ground_of(x, y), 0, BorderGround};
                else if (object) at("floor_dark").push_back(translate(Vector3(x + 0.5f, ground_of(x, y) - 0.1f, y + 0.5f)));
                continue;
            }
            Surface& surface = surfaces[(y + grid.offset) * grid.width + x + grid.offset];
            if (object && object->ground == ObjectType::Ground::Water) surface = Surface::Water;
            bool inside = x >= 0 && y >= 0 && x < mw && y < mh;
            int beh = grid.behavior_at(x + grid.offset, y + grid.offset);
            const TileClass cls = tiles.of_behavior(beh);
            float h = ground_of(x, y);
            Vector3 c(x + 0.5f, h, y + 0.5f);
            bool blocked = grid.collision(x + grid.offset, y + grid.offset) != 0;
            // objects and ledges are dressed below, in place of a box
            bool modelled = object || ledges.contains({x, y});
            if (terrain) {
                // blocked ground (rock, a waterfall) and what stands on free ground (trees) is
                // the terrain's to shape; where people stand, objects and ledges stay level
                using K = TerrainTile::Kind;
                const Heights& hs = GameSession::heights();
                TerrainTile& t = terrain_tile(x, y);
                t.style = hs.style_at(heights_map_, x, y).value_or(0);
                int rock = modelled ? 0 : hs.rock_at(heights_map_, x, y);
                if (rock & emerald::RockInSea) {
                    surface = Surface::Outcrop;
                    // Walkable plateaus stay at the solved elevation.
                    t.kind = blocked ? K::Free : K::Flat;
                    t.sea_level = *hs.rock_water_at(heights_map_, x, y) * HalfStep;
                    t.rock_edges = static_cast<uint8_t>(rock & emerald::RockEdges);
                    if (blocked) at("water").push_back(translate(Vector3(c.x, *t.sea_level - 0.05f, c.z)));
                } else if (d.surfable.contains(beh) || (object && object->ground == ObjectType::Ground::Water)) {
                    t.kind = K::Water;
                } else if (cls == TileClass::Waterfall || (blocked && !modelled) ||
                           (object && object->ground == ObjectType::Ground::Free)) {
                    t.kind = K::Free;
                } else {
                    t.kind = K::Flat;
                }
                t.height = h;
                Colour g = hs.ground_at(heights_map_, x, y).value_or(inside ? Ground : BorderGround);
                t.top = g;
                if (t.kind == K::Water) {
                    at("water").push_back(translate(c + Vector3(0, -0.05f, 0)));
                    continue;
                }
                // Ground drawn as water (shallow water) isn't a beach for the sea to round.
                if (surface == Surface::Default) {
                    bool wet = !hs.ground_classes.empty();
                    for (int q = 0; q < 4 && wet; q++) {
                        auto cls = hs.ground_class_at(heights_map_, 2 * x + q % 2, 2 * y + q / 2);
                        wet = cls && *cls >= 0 && hs.ground_classes[static_cast<size_t>(*cls)].fill_last;
                    }
                    if (wet) surface = Surface::Edge;
                }
                // A blocked beach can use the cliff style too. Require a real
                // drop across the face before narrowing its shallow water.
                if (!modelled && t.kind == K::Free && !t.sea_level) {
                    for (auto [dx, dy] : {std::pair{0, 1}, {0, -1}, {1, 0}, {-1, 0}}) {
                        if (!defined_at(x + dx, y + dy) || !defined_at(x - dx, y - dy)) continue;
                        if (!d.surfable.contains(grid.behavior_at(x + dx + grid.offset, y + dy + grid.offset))) continue;
                        if (std::max(h, ground_of(x - dx, y - dy)) >= ground_of(x + dx, y + dy) + HalfStep)
                            surface = Surface::Cliff;
                    }
                    // Rock rising from the water's level toward higher ground (the foot of a
                    // mound, a corner) keeps its bank at the tile edge too: it isn't a beach.
                    if (blocked && surface == Surface::Default)
                        for (int dy = -1; dy <= 1; dy++)
                            for (int dx = -1; dx <= 1; dx++)
                                if (defined_at(x + dx, y + dy) && ground_of(x + dx, y + dy) >= h + HalfStep)
                                    surface = Surface::Cliff;
                }
                if (modelled || t.kind == K::Free || t.sea_level) continue;   // dressed below, or terrain
                if (cls == TileClass::Door) at("door").push_back(translate(c + Vector3(0, 0.5f, 0.4f)));
                else if (features::is_plain_grass(grid, x, y) && wh(x, y, 7) < 0.12f) {
                    Vector3 p = c + Vector3(wh(x, y, 8) - 0.5f, 0, wh(x, y, 9) - 0.5f) * 0.6f;
                    prop(GrassTuft, place(p, wh(x, y, 11) * Tau, 1.4f));
                }
                continue;
            }
            // a cliff box down to the lowest neighbour: solved heights step up by whole tiles
            float low = h;
            for (Dir dir : Dirs) {
                auto [dx, dy] = dir_vec(dir);
                if (defined_at(x + dx, y + dy)) low = std::min(low, ground_of(x + dx, y + dy));
            }
            if (h - low > 0.01f)
                at("cliff").push_back(Transform3D(Basis().scaled(Vector3(1, h - low, 1)), Vector3(c.x, (h + low) / 2 - 0.2f, c.z)));
            if (d.surfable.contains(beh) || (object && object->ground == ObjectType::Ground::Water)) {
                at("water").push_back(translate(c + Vector3(0, -0.05f, 0)));
                continue;   // a rock standing in it is dressed below
            }
            at(inside ? "floor" : "floor_dark").push_back(translate(c + Vector3(0, -0.1f, 0)));
            if (modelled) continue;   // dressed below
            if (cls == TileClass::Door) at("door").push_back(translate(c + Vector3(0, 0.5f, 0.4f)));
            else if (blocked) at("wall").push_back(translate(c + Vector3(0, 0.6f, 0)));
            else if (features::is_plain_grass(grid, x, y) && wh(x, y, 7) < 0.12f) {
                // a little greenery on plain grass
                Vector3 p = c + Vector3(wh(x, y, 8) - 0.5f, 0, wh(x, y, 9) - 0.5f) * 0.6f;
                prop(GrassTuft, place(p, wh(x, y, 11) * Tau, 1.4f));
            }
        }

    std::vector<emerald::Waterline> waterlines;
    Ref<ShaderMaterial> water;
    if (!at("water").empty()) {
        water.instantiate();
        water->set_shader(ResourceLoader::get_singleton()->load("res://assets/terrain/water.gdshader"));
        // Filter style independently of distance. Blue counts water only, so
        // land cannot dilute a pond at the bank or create waves at a corner.
        PackedByteArray styles;
        styles.resize(3LL * grid.width * grid.height);
        styles.fill(0);
        auto* pixels = styles.ptrw();
        for (int y = 0; y < grid.height; ++y)
            for (int x = 0; x < grid.width; ++x) {
                int beh = grid.behavior_at(x, y);
                auto surface = surfaces[y * grid.width + x];
                if (!grid.defined(x, y) || surface == Surface::Cliff || surface == Surface::Edge ||
                    (surface == Surface::Default && !d.surfable.contains(beh))) continue;
                TileClass cls = tiles.of_behavior(beh);
                auto i = 3 * (y * grid.width + x);
                pixels[i] = cls == TileClass::Pond ? 255 : 0;
                pixels[i + 1] = cls == TileClass::Ocean || surface != Surface::Default ? 255 : 0;
                pixels[i + 2] = 255;
            }
        Ref<Image> kinds = Image::create_from_data(grid.width, grid.height, false, Image::FORMAT_RGB8, styles);
        water->set_shader_parameter("water_styles", ImageTexture::create_from_image(kinds));
        water->set_shader_parameter("reach", float(Shoreline::Reach));
        water->set_shader_parameter("inland", Shoreline::Inland);
        water->set_shader_parameter("samples_per_tile", float(Shoreline::Samples));
        water->set_shader_parameter("grid_offset", float(grid.offset));
        water->set_shader_parameter("world_offset", Vector3(origin_.first, origin_height_, origin_.second));
        batches[index["water"]].material = water;
    }

    if (terrain) {
        if (terrain_material_.is_null()) {
            terrain_material_.instantiate();
            terrain_material_->set_shader(ResourceLoader::get_singleton()->load(TerrainShader));
        }
        const Vector3 world_offset(static_cast<float>(origin_.first), origin_height_, static_cast<float>(origin_.second));
        terrain_material_->set_shader_parameter("world_offset", world_offset);
        // the ground's class per quarter tile (grounds_<game>.json), in its class's plain colour;
        // past the map's edge where no map is connected (the border forest), the ground around it
        const Heights& hs = GameSession::heights();
        if (!hs.ground_classes.empty()) {
            const int qw = 2 * tin.width, qh = 2 * tin.height;
            std::vector<int> classes(static_cast<size_t>(qw * qh));
            for (int qy = 0; qy < qh; qy++)
                for (int qx = 0; qx < qw; qx++)
                    classes[static_cast<size_t>(qy) * qw + qx] = hs.ground_class_at(heights_map_, 2 * x0 + qx, 2 * y0 + qy).value_or(-1);
            fill_ground(classes, qw, qh, hs.ground_classes);
            tin.ground.resize(classes.size());
            // The ground's colour and its grass and sand coverage per quarter, as textures.
            auto textures = [&](const std::vector<int>& cells, bool keep) {
                PackedByteArray bytes, weights;
                weights.resize(static_cast<int64_t>(cells.size() * 2));
                bytes.resize(static_cast<int64_t>(cells.size() * 3));
                for (int qy = 0; qy < qh; qy++)
                    for (int qx = 0; qx < qw; qx++) {
                        size_t i = static_cast<size_t>(qy) * qw + qx;
                        int cls = cells[i];
                        const GroundClass* surface = cls >= 0 ? &hs.ground_classes[static_cast<size_t>(cls)] : nullptr;
                        Colour c = surface ? surface->colour : tin.tiles[static_cast<size_t>(qy / 2) * tin.width + qx / 2].top;
                        bool path = surface && surface->name == "grass.path";
                        bool lawn = surface && (surface->name == "grass" || surface->name == "grass.short");
                        if (path) c = Colour{0.61f, 0.815f, 0.68f};
                        if (keep) tin.ground[i] = c;
                        auto offset = static_cast<int64_t>(3 * i);
                        bytes.set(offset, static_cast<uint8_t>(std::lround(std::clamp(c.r, 0.f, 1.f) * 255)));
                        bytes.set(offset + 1, static_cast<uint8_t>(std::lround(std::clamp(c.g, 0.f, 1.f) * 255)));
                        bytes.set(offset + 2, static_cast<uint8_t>(std::lround(std::clamp(c.b, 0.f, 1.f) * 255)));
                        weights.set(2 * i, lawn ? 255 : path ? 155 : 0);
                        weights.set(2 * i + 1, surface && surface->name == "sand" ? 255 : 0);
                    }
                Ref<Image> img = Image::create_from_data(qw, qh, false, Image::FORMAT_RGB8, bytes);
                Ref<Image> mask = Image::create_from_data(qw, qh, false, Image::FORMAT_RG8, weights);
                return std::pair{ImageTexture::create_from_image(img), ImageTexture::create_from_image(mask)};
            };
            Ref<ImageTexture> coverage;
            std::tie(ground_texture_, coverage) = textures(classes, true);
            // The water draws a gentle coast's land where it reaches into the water
            // tiles (Shoreline): its ground is the land's, carried out over the water.
            std::pair<Ref<ImageTexture>, Ref<ImageTexture>> shore_ground{ground_texture_, coverage};
            if (water.is_valid()) {
                std::vector<int> land = classes;
                bool any = false;
                for (int& c : land) {
                    if (c >= 0 && hs.ground_classes[static_cast<size_t>(c)].fill_last) c = -1;
                    any = any || c >= 0;
                }
                if (any) {
                    fill_ground(land, qw, qh, hs.ground_classes);
                    shore_ground = textures(land, false);
                }
            }
            if (ground_material_.is_null()) {
                ground_material_.instantiate();
                ground_material_->set_shader(ResourceLoader::get_singleton()->load(GroundShader));
            }
            ground_material_->set_shader_parameter("world_offset", world_offset);
            Ref<Texture2D> meadow = ResourceLoader::get_singleton()->load("res://assets/terrain/meadow.png");
            for (const auto& material : {ground_material_, terrain_material_, water}) {
                if (material.is_null()) continue;
                bool shore = material == water;
                material->set_shader_parameter("meadow", meadow);
                material->set_shader_parameter("coverage", shore ? shore_ground.second : coverage);
                material->set_shader_parameter("ground_colours", shore ? shore_ground.first : ground_texture_);
                material->set_shader_parameter("ground_origin", Vector2(static_cast<float>(x0), static_cast<float>(y0)));
                material->set_shader_parameter("ground_size", Vector2(static_cast<float>(tin.width), static_cast<float>(tin.height)));
            }
        }
        auto* mi = memnew(MeshInstance3D);
        mi->set_name("terrain");
        auto mesh = build_terrain(tin);
        waterlines = std::move(mesh.waterlines);
        mi->set_mesh(terrain_mesh(mesh));
        mi->set_material_override(terrain_material_);
        tiles_->add_child(mi);
    }

    if (water.is_valid()) {
        // Land on the water needs the ground textures (terrain with ground classes).
        Shoreline shore(grid, d.surfable, surfaces, waterlines, terrain && !heights.ground_classes.empty());
        PackedByteArray bytes;
        bytes.resize(shore.pixels.size());
        std::copy(shore.pixels.begin(), shore.pixels.end(), bytes.ptrw());
        Ref<Image> image = Image::create_from_data(shore.width, shore.height, false, Image::FORMAT_RG8, bytes);
        water->set_shader_parameter("shore", ImageTexture::create_from_image(image));
    }

    std::optional<GroundShade> shade;
    if (terrain && !heights.ground_classes.empty()) shade.emplace(x0, y0, tin.width, tin.height);
    for (const auto& o : placed) {
        const ObjectType* type = objects.type(o.type);
        if (!type || (o.fragment && type->hide_fragments)) continue;
        if (!type->model || o.fragment) {
            // nothing modelled yet: a crossed-out crate over its footprint, green when we know what it is
            float fh = ground_of(o.x + o.width / 2, o.y + o.height - 1);
            float tall = static_cast<float>(std::min(o.width, o.height));
            at(type->identified ? "identified" : "blocked").push_back(Transform3D(Basis().scaled(Vector3(o.width, tall, o.height)),
                                                Vector3(o.x + o.width / 2.f, fh, o.y + o.height / 2.f)));
            continue;
        }
        const ObjectModel& m = *type->model;
        // the bottom-left tile seeds its look: a tree is the same tree wherever it's seen from
        int hx = o.x, hy = o.y + o.height - 1;
        auto [gx, gy] = m.ground(o.width, o.height);
        float fh = ground_of(o.x + (o.mirrored ? o.width - 1 - gx : gx), o.y + gy);
        Vector3 p(o.x + (o.mirrored ? o.width - m.at_x : m.at_x) + (wh(hx, hy, 1) - 0.5f) * m.nudge, fh, o.y + m.at_z);
        float turn = m.random_turn ? wh(hx, hy, 3) * Tau : 0.f;
        float scale = m.scale + (wh(hx, hy, 4) - 0.5f) * m.scale_jitter;
        if (shade) {
            if (m.scene.empty()) {
                // Trunks and small props use their actual (jittered) anchor.
                shade->stamp(p, 0, 0, scale * (type->ground == ObjectType::Ground::Free ? 1.15f : 0.5f));
            } else {
                // Exclude the roof row behind a house. Its origin is centred
                // between the back and the door, near the south edge.
                shade->stamp(p, std::max(0.f, o.width * 0.5f - 0.17f), std::max(0.f, o.height - m.at_z - 0.17f), 0.73f);
            }
        }
        Transform3D xf = place(p, turn, scale);
        if (m.height_jitter) {
            float stretch = 1.f + (wh(hx, hy, 5) - 0.5f) * m.height_jitter;
            xf.basis = xf.basis.scaled(Vector3(1, stretch, 1));
        }
        // a mirrored object (May's house is Brendan's) is its model mirrored; Godot flips culling for that
        if (o.mirrored) xf.basis = xf.basis * Basis::from_scale(Vector3(-1, 1, 1));
        if (!m.props.empty()) {
            size_t pick = std::min(m.props.size() - 1, static_cast<size_t>(wh(hx, hy, 2) * m.props.size()));
            if (m.connected) {
                // Kits point east. Rotate their canonical edge masks counterclockwise about Y.
                struct Piece { const char* mesh; int turns; };
                static constexpr Piece pieces[] = {
                    {"single", 0}, {"end", 0}, {"end", 1}, {"corner", 0},
                    {"end", 2}, {"straight", 0}, {"corner", 1}, {"tee", 0},
                    {"end", 3}, {"corner", 3}, {"straight", 1}, {"tee", 3},
                    {"corner", 2}, {"tee", 2}, {"tee", 1}, {"cross", 0},
                };
                auto [mesh, turns] = pieces[o.connections];
                prop(m.props[pick] + "#" + mesh, place(p, turns * Tau / 4, 1.f));
            } else {
                prop(m.props[pick], xf);
            }
        } else {
            place_scene(m.scene, xf, Assets);
        }
    }

    if (shade) {
        Ref<ImageTexture> mask = shade->texture();
        if (water.is_valid()) water->set_shader_parameter("contact_shade", mask);
        terrain_material_->set_shader_parameter("contact_shade", mask);
        ground_material_->set_shader_parameter("contact_shade", mask);
    }

    for (const auto& f : found) {
        int x = f.x, y = f.y;
        float h = ground_of(x, y);
        Vector3 centre(x + 0.5f, h, y + 0.5f);
        switch (f.kind) {
            case FeatureKind::Ledge:
                // the kit's pieces stand on the tile's centre and drop south; turn them to the ledge's drop
                prop(ledge_piece(f.ledge), Transform3D(Basis(Vector3(0, 1, 0), yaw(f.facing)), centre));
                break;
            case FeatureKind::TallGrass:
                for (int i = 0; i < 3; i++) {
                    Vector3 p = centre + Vector3(wh(x, y, 60 + i) - 0.5f, 0, wh(x, y, 70 + i) - 0.5f) * 0.6f;
                    prop(i == 0 ? TallGrassBush : TallGrass, place(p, wh(x, y, 80 + i) * Tau, 2.0f));
                }
                break;
        }
    }

    for (const auto& b : batches) {
        if (b.xf.empty()) continue;
        Ref<MultiMesh> mm;
        mm.instantiate();
        mm->set_transform_format(MultiMesh::TRANSFORM_3D);
        mm->set_mesh(b.mesh);
        mm->set_instance_count(static_cast<int>(b.xf.size()));
        for (size_t i = 0; i < b.xf.size(); i++) mm->set_instance_transform(static_cast<int>(i), b.xf[i]);
        auto* mmi = memnew(MultiMeshInstance3D);
        std::string name = b.name;
        std::replace(name.begin(), name.end(), '/', '_');
        mmi->set_name(gstr(name));
        mmi->set_multimesh(mm);
        if (b.material.is_valid()) mmi->set_material_override(b.material);
        tiles_->add_child(mmi);
    }
}

float WorldView3D::ground(const MapGrid& grid, int x, int y) const {
    if (!heights_map_.empty()) {
        const Heights& hs = GameSession::heights();
        if (auto h = hs.at(heights_map_, x, y)) return *h * HalfStep;
        // no map covers the tile (past a corner, or a side without a connection): as high as
        // the nearest tile of the map
        auto [w, hh] = grid.map_bounds();
        return *hs.at(heights_map_, std::clamp(x, 0, w - 1), std::clamp(y, 0, hh - 1)) * HalfStep;
    }
    int bx = x + grid.offset, by = y + grid.offset;
    return grid.defined(bx, by) ? floor_height(grid.elevation(bx, by)) : 0;
}

float WorldView3D::ground_at(const MapGrid& grid, Vector2 pos) const {
    int x0 = static_cast<int>(std::floor(pos.x)), y0 = static_cast<int>(std::floor(pos.y));
    float fx = pos.x - x0, fy = pos.y - y0;
    auto g = [&](int x, int y) {
        auto it = stand_heights_.find({x, y});
        return ground(grid, x, y) + (it == stand_heights_.end() ? 0.f : it->second);
    };
    float top = g(x0, y0) + (fx > 0 ? (g(x0 + 1, y0) - g(x0, y0)) * fx : 0);
    if (fy <= 0) return top;
    float bottom = g(x0, y0 + 1) + (fx > 0 ? (g(x0 + 1, y0 + 1) - g(x0, y0 + 1)) * fx : 0);
    return top + (bottom - top) * fy;
}

WorldView3D::Person WorldView3D::make_person(const std::optional<CharacterLook>& look,
                                              const std::string& mount) {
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
        const CharacterLook* l = characters::for_gfx(it->second);
        if (generated_characters)
            if (auto g = generated(it->second, l)) return g;
        if (l) return *l;
        return std::nullopt;
    }
    const auto& player = session->snapshot().player;
    CharacterLook look = characters::for_player(player ? player->gender : 0);
    if (generated_characters)
        if (auto g = generated(player && player->gender == 1 ? "MAY_NORMAL" : "BRENDAN_NORMAL", &look)) look = *g;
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
    if (!session) return;   // a map shown on its own (show_map): no game, no people
    // The grid is re-read whenever the map is loaded, so its version alone says when to
    // rebuild. (The snapshot's map id changes before the new map is loaded, during a warp.)
    const MapGrid* grid = session->grid();
    if (grid && session->host().grid_version() != built_version_) {
        build_world(*grid);
        built_version_ = session->host().grid_version();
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
        float h = grid ? ground_at(*grid, pos) : 0;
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
        if (p.model) {
            p.model->update_from(t, frame, delta);
            if (t.is_player) player_animation_ = p.model->current_animation();
            if (t.is_player && !p.mount.empty() && p.mount == FlyBirdModel) p.model->face(bird_yaw_);
            continue;
        }
        p.root->set_rotation(Vector3(0, yaw(t.facing), 0));
        Color color = t.is_player ? Color(1, 1, 1) : t.trainer_type != 0 ? Color(0.9f, 0.47f, 0.35f) : Color(0.75f, 0.55f, 0.95f);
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

    if (const auto* pl = pres.player()) {
        TileVec pa = pl->at(frame);
        Vector2 a(pa.x, pa.y);
        Vector3 target(a.x + 0.5f, 0.5f + (grid ? ground_at(*grid, a) : 0), a.y + 0.5f);
        // Filter only the camera. A ~29 ms half-life keeps steps responsive at any render rate.
        if (!camera_ready_ || camera_focus_.distance_squared_to(target) > 1.5f * 1.5f)
            camera_focus_ = target;
        else
            camera_focus_ = camera_focus_.lerp(target, 1.0 - std::exp(-24.0 * delta));
        camera_ready_ = true;
        camera_->set_position(camera_focus_ + camera_offset() * zoom);
        camera_->look_at(camera_focus_, Vector3(0, 1, 0));
    } else {
        camera_ready_ = false;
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
