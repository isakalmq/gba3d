#include "world_props.hpp"

#include <algorithm>
#include <cmath>
#include <optional>
#include <set>
#include <string_view>

#include <godot_cpp/classes/array_mesh.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/multi_mesh.hpp>
#include <godot_cpp/classes/multi_mesh_instance3d.hpp>

#include "world_meshes.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

/// Materials of models (by name, as their glb has them) that are ground: drawn with the
/// terrain's ground under them (ground.gdshader) instead, so they run into it.
const std::set<std::string> GroundSurfaces = {"ledge_grass"};

/// How much wider a heap gets as it falls apart.
constexpr float HeapSpread = 0.3f;

/// Materials of models that are the rock of the cliffs around, in the colours of their style.
const std::set<std::string> RockSurfaces = {"ledge_rock"};

std::string material_name(const Ref<Material>& m) {
    return m.is_valid() ? std::string(m->get_name().utf8().get_data()) : std::string();
}

}  // namespace

void WorldProps::build(const WorldPlan& plan, const WorldTerrain& terrain, Node3D* parent) {
    // models run into the ground only where the terrain is solved
    const Ref<ShaderMaterial> ground = plan.ground.solved() ? terrain.ground() : Ref<ShaderMaterial>();
    for (const auto& s : plan.scenes) {
        Node3D* node = models_.instance(s.name);
        if (!node) continue;
        lighting_.shade(node);
        node->set_transform(xform(s.xf));
        parent->add_child(node);
        doors_.find(node, xform(s.xf));
    }
    build_floats(plan, ground, parent);
    build_heaps(plan, ground, parent);
    build_batches(plan, terrain, ground, parent);
}

std::optional<WorldProps::Look> WorldProps::look_of(const WorldPlan::Batch& batch, const Ref<ShaderMaterial>& ground) {
    const std::string& name = batch.name;
    if (name == "floor") return Look{box(Vector3(1, 0.2f, 1)), plain_material(Color(0.33f, 0.5f, 0.26f)), {}};
    if (name == "floor_dark") return Look{box(Vector3(1, 0.2f, 1)), plain_material(Color(0.24f, 0.38f, 0.2f)), {}};
    if (name == "wall") return Look{box(Vector3(1, 1.2f, 1)), plain_material(Color(0.5f, 0.48f, 0.46f)), {}};
    // Keep the shallow sides to close the gap against the terrain bed.
    if (name == "water") return Look{box(Vector3(1, 0.1f, 1)), Ref<Material>(), {}};
    if (name == "door") return Look{box(Vector3(0.9f, 1.0f, 0.2f)), plain_material(Color(0.55f, 0.32f, 0.15f)), {}};
    if (name == "cliff") return Look{box(Vector3(1, 1, 1)), plain_material(Color(0.55f, 0.45f, 0.35f)), {}};
    if (name == "blocked") return Look{marker_box(0.9f), marker_material(), {}};
    // an object we know (it has a type) but have no model for yet: the crate in green
    if (name == "identified")
        return Look{marker_box(0.9f), marker_material(Color(0.45f, 0.82f, 0.42f), Color(0.13f, 0.38f, 0.14f)), {}};
    const WorldModels::Model* m = models_.mesh(name);
    if (!m) return std::nullopt;
    return Look{painted(batch, m->mesh, ground), Ref<Material>(), m->local};
}

Ref<Mesh> WorldProps::painted(const WorldPlan::Batch& batch, const Ref<Mesh>& mesh, const Ref<ShaderMaterial>& ground) {
    bool grounded = ground.is_valid();
    auto& cache = painted_[grounded];
    const std::string key = batch.rock ? batch.name + " of " + batch.rock->name : batch.name;
    if (auto it = cache.find(key); it != cache.end()) return it->second;
    Ref<ArrayMesh> copy = mesh->duplicate();
    if (copy.is_null()) return mesh;
    for (int i = 0; i < copy->get_surface_count(); i++) {
        Ref<Material> m = copy->surface_get_material(i);
        const std::string name = material_name(m);
        if (grounded && GroundSurfaces.contains(name)) copy->surface_set_material(i, ground);
        else if (batch.rock && RockSurfaces.contains(name))
            copy->surface_set_material(i, lighting_.rock(mesh, m, *batch.rock));
        else
            copy->surface_set_material(
                i, batch.sway ? lighting_.sway(mesh, m, *batch.sway, batch.sways_from) : lighting_.paint(mesh, m));
    }
    cache[key] = copy;
    return copy;
}

void WorldProps::build_floats(const WorldPlan& plan, const Ref<ShaderMaterial>& ground, Node3D* parent) {
    for (size_t i = 0; i < plan.floats.size(); i++) {
        const auto& f = plan.floats[i];
        auto part = [&](const char* mesh, const Xform& at) -> Node3D* {
            const WorldPlan::Batch batch{f.model + "#" + mesh, {}};
            auto look = look_of(batch, ground);
            auto* mi = memnew(MeshInstance3D);
            if (look) mi->set_mesh(look->mesh);
            mi->set_transform(xform(at));
            if (std::string_view(mesh) != "log")
                mi->set_cast_shadows_setting(GeometryInstance3D::SHADOW_CASTING_SETTING_OFF);
            parent->add_child(mi);
            return mi;
        };
        for (size_t log = 0; log < f.body.buoyancy.offsets.size(); log++) {
            const FloatParts at = float_parts(f, log, {f.body.rest, 0});
            floats_.push_back({i, log, part("log", at.log), part("foam", at.foam), part("deep", at.deep)});
        }
    }
}

void WorldProps::build_heaps(const WorldPlan& plan, const Ref<ShaderMaterial>& ground, Node3D* parent) {
    for (const auto& heap : plan.heaps) {
        auto* mi = memnew(MeshInstance3D);
        Transform3D whole;
        if (auto look = look_of({heap.model, {}}, ground)) {
            mi->set_mesh(look->mesh);
            whole = xform(heap.xf) * look->local;
            mi->set_transform(whole);
        }
        parent->add_child(mi);
        heaps_.push_back({mi, whole});
    }
}

void WorldProps::update_heaps(const WorldPlan& plan, const Presentation& presentation, double frame) {
    for (size_t i = 0; i < heaps_.size(); i++) {
        const auto& heap = plan.heaps[i];
        const float gone = presentation.scattered(heap.x, heap.y, frame);
        const auto& [node, whole] = heaps_[i];
        node->set_visible(gone < 1);
        if (gone >= 1) continue;
        const float wide = 1 + gone * HeapSpread;
        node->set_transform(whole * Transform3D(Basis::from_scale(Vector3(wide, 1 - gone, wide)), Vector3()));
    }
}

void WorldProps::build_batches(const WorldPlan& plan, const WorldTerrain& terrain, const Ref<ShaderMaterial>& ground,
                               Node3D* parent) {
    // one MultiMesh per kind of block / prop, so even large maps are a handful of draw calls.
    // Each batch is cut into square chunks of the world: Godot culls a MultiMesh as a whole,
    // by its bounds, so one MultiMesh for all of a map's trees (over a thousand where a forest
    // rings the map and its widened neighbours) is drawn whole every frame, and again for
    // the shadows, however few of them the camera sees. The view is some 15 tiles across:
    // chunks of 16 tiles drew twice the triangles of a dense forest, and chunks of 4 save a
    // fifth more for a third more draw calls.
    for (const auto& b : plan.batches) {
        if (b.xf.empty()) continue;
        auto look = look_of(b, ground);
        if (!look) continue;   // a prop with no model in the kits
        std::map<std::pair<int, int>, std::vector<const Xform*>> chunks;
        for (const Xform& xf : b.xf) {
            auto chunk = [](float at) { return static_cast<int>(std::floor(at / ChunkTiles)); };
            chunks[{chunk(xf.origin[0]), chunk(xf.origin[2])}].push_back(&xf);
        }
        std::string name = b.name;
        std::replace(name.begin(), name.end(), '/', '_');
        Ref<Material> material = b.name == "water" ? Ref<Material>(terrain.water()) : look->material;
        for (const auto& [at, xfs] : chunks) {
            Ref<MultiMesh> mm;
            mm.instantiate();
            mm->set_transform_format(MultiMesh::TRANSFORM_3D);
            mm->set_use_custom_data(b.sway.has_value());
            mm->set_mesh(look->mesh);
            mm->set_instance_count(static_cast<int>(xfs.size()));
            // all at once: a call into Godot for each of a forest's trees takes longer than planning them.
            // An instance is its transform's three rows, then its custom data.
            const size_t stride = b.sway ? 16 : 12;
            PackedFloat32Array instances;
            instances.resize(static_cast<int64_t>(stride * xfs.size()));
            instances.fill(0);
            float* to = instances.ptrw();
            for (const Xform* xf : xfs) {
                const Transform3D at_tile = xform(*xf) * look->local;
                for (int row = 0; row < 3; row++) {
                    for (int k = 0; k < 3; k++) to[4 * row + k] = at_tile.basis.rows[row][k];
                    to[4 * row + 3] = at_tile.origin[row];
                }
                if (b.sway) to[12] = static_cast<float>(b.later_of(static_cast<size_t>(xf - b.xf.data())));
                to += stride;
            }
            mm->set_buffer(instances);
            auto* mmi = memnew(MultiMeshInstance3D);
            mmi->set_name(gstr(name));
            mmi->set_multimesh(mm);
            if (material.is_valid()) mmi->set_material_override(material);
            parent->add_child(mmi);
        }
    }
}

void WorldProps::update_floats(const WorldPlan& plan, const Presentation& presentation, double frame) {
    for (const auto& f : floats_) {
        const auto& spot = plan.floats[f.body];
        const auto pose = presentation.float_pose(spot.body.x, spot.body.y, f.log, frame);
        if (!pose) continue;   // beyond the game's own buffer: it lies still
        const FloatParts at = float_parts(spot, f.log, *pose);
        f.trunk->set_transform(xform(at.log));
        f.foam->set_transform(xform(at.foam));
        f.deep->set_transform(xform(at.deep));
    }
}

}  // namespace gba3d
