#include "world_marks.hpp"

#include <algorithm>
#include <initializer_list>

#include <godot_cpp/classes/multi_mesh.hpp>
#include <godot_cpp/classes/plane_mesh.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/classes/shader.hpp>

#include "data.hpp"
#include "ground_marks.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

/// How far above the ground or water marks are drawn, and how wide a ripple's quad is (tiles).
constexpr float MarkLift = 0.02f, RippleTiles = 1.25f;   // ripples.gdshader QUAD_TILES
const char* MarkShaders[2] = {"res://assets/terrain/ground_marks.gdshader", "res://assets/terrain/ripples.gdshader"};

}  // namespace

void keep_to_water(const Ref<ShaderMaterial>& rings, const WorldTerrain& terrain) {
    auto take = [&](const Ref<ShaderMaterial>& from, std::initializer_list<const char*> names) {
        for (const char* name : names) rings->set_shader_parameter(name, from->get_shader_parameter(name));
    };
    const bool shore = terrain.water().is_valid(), puddles = terrain.has_puddles();
    rings->set_shader_parameter("has_shore", shore);
    rings->set_shader_parameter("has_puddles", puddles);
    if (shore) take(terrain.water(), {"shore", "reach", "inland", "samples_per_tile", "grid_offset"});
    if (puddles) take(terrain.puddle(), {"puddles", "world_offset", "grid_offset"});
}

void WorldMarks::update(const std::vector<GroundMark>& marks, float since, const MapGrid* grid,
                        const WorldGround& ground, const WorldTerrain& terrain, Node* parent) {
    struct Instance {
        Transform3D xf;
        Color custom;
        float progress;
    };
    std::vector<Instance> batches[2];
    for (const auto& m : marks) {
        if (!grid) break;
        // the marks of a bridge people also pass under are on the ground below it
        const MapGrid& below = ground.below(*grid);
        MarkDraw d = mark_draw(m, since);
        if (d.opacity <= 0) continue;
        bool ripple = d.kind == emerald::MarkKind::Ripple;
        if (ripple && !ground.wet(below, static_cast<int>(d.at.x), static_cast<int>(d.at.y))) continue;
        Vector2 at(d.at.x, d.at.y);
        Transform3D xf;
        if (ripple) xf.basis.scale(Vector3(RippleTiles, 1, RippleTiles));
        xf.origin = Vector3(at.x + 0.5f, ground.under(*grid, {at.x, at.y}) + MarkLift, at.y + 0.5f);
        Color custom;
        if (ripple) {
            // on surfable water it keeps inside the coast, in a puddle inside its waterline
            int beh = below.behavior_at(static_cast<int>(at.x) + below.offset, static_cast<int>(at.y) + below.offset);
            bool on_water = below.data->surfable.contains(beh);
            // w: the next picture + 1 in its whole part, how far toward it in its fraction
            float next = static_cast<float>(d.next_shape + 1) + std::min(d.shape_blend, 0.999f);
            custom = Color(static_cast<float>(d.shape), d.opacity, on_water ? 1.f : 0.f, next);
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
            parent->add_child(marks_[i]);
        }
        if (i == 1 && terrain.builds() != ripples_build_) {
            ripples_build_ = terrain.builds();
            keep_to_water(marks_[i]->get_material_override(), terrain);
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

}  // namespace gba3d
