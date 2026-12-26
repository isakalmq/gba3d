#include "world_models.hpp"

#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

#include "world_meshes.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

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

}  // namespace

const WorldModels::Model* WorldModels::mesh(const std::string& name) {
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

Node3D* WorldModels::instance(const std::string& name, const char* dir) {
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

}  // namespace gba3d
