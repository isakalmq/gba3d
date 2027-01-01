#include "world_rooms.hpp"

#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/plane_mesh.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/classes/standard_material3d.hpp>
#include <godot_cpp/classes/texture2d.hpp>
#include <godot_cpp/core/math.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

#include "asset_json.hpp"
#include "world_meshes.hpp"

using namespace godot;
using emerald::Tag;
using emerald::decode::optional;
using emerald::decode::required;

namespace gba3d {

namespace {

Transform3D place(Vector3 at, float yaw, float scale) {
    return Transform3D(Basis(Vector3(0, 1, 0), yaw).scaled(Vector3(scale, scale, scale)), at);
}

}  // namespace

constexpr auto fields(Tag<RoomPiece>) {
    using P = RoomPiece;
    return std::tuple{required("name", &P::name), required("position", &P::position), optional("yaw", &P::yaw),
                      optional("scale", &P::scale), optional("light", &P::light)};
}
constexpr auto fields(Tag<RoomLight>) {
    using L = RoomLight;
    return std::tuple{required("image", &L::image), required("range", &L::range), required("sun", &L::sun)};
}
constexpr auto fields(Tag<FloorShade>) {
    using F = FloorShade;
    return std::tuple{required("image", &F::image), required("rect", &F::rect), required("height", &F::height)};
}
constexpr auto fields(Tag<RoomFile>) {
    using R = RoomFile;
    return std::tuple{required("map", &R::map), required("pieces", &R::pieces), optional("light", &R::light),
                      optional("floor_shade", &R::floor_shade), emerald::decode::Unread{"source"}};
}

std::optional<RoomFile> load_room(const std::string& map) {
    const String path = String(InteriorAssets) + "rooms/" + gstr(map) + ".json";
    return FileAccess::file_exists(path) ? load_json<RoomFile>(path) : std::nullopt;
}

void build_room(const RoomFile& room, WorldModels& models, WorldLighting& lighting, WorldDoors& doors,
                DirectionalLight3D* sun, Node3D* parent) {
    // Room coordinates are map coordinates: tile (x, y) spans [x, x+1] x [y, y+1], as for the
    // tiles, so the pieces need no offset.
    WorldLighting::BakedLight light;
    if (room.light) {
        String path = String(InteriorAssets) + "rooms/" + gstr(room.light->image);
        if (ResourceLoader::get_singleton()->exists(path)) light.image = ResourceLoader::get_singleton()->load(path);
        if (light.image.is_null()) UtilityFunctions::push_warning("the room's light ", path, " not found");
        light.range = room.light->range;
        // the people's shadows fall the way the baked ones do
        sun->set_basis(Basis::looking_at(room.light->sun));
    }
    for (const auto& p : room.pieces) {
        const Transform3D xf = place(p.position, Math::deg_to_rad(p.yaw), p.scale);
        Node3D* node = models.instance(p.name, InteriorAssets);
        if (!node) continue;
        if (light.image.is_null()) {
            lighting.shade(node);
            doors.find(node, xf);
        } else {
            for (const auto& [mesh, rect] : p.light)
                if (auto* mi = Object::cast_to<MeshInstance3D>(node->find_child(gstr(mesh), true, false)))
                    lighting.bake(mi, light, rect);
        }
        node->set_transform(xf);
        parent->add_child(node);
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
        parent->add_child(mi);
    }
}

}  // namespace gba3d
