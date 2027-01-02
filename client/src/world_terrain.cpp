#include "world_terrain.hpp"

#include <godot_cpp/classes/image.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/classes/node3d.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/classes/packed_scene.hpp>
#include <godot_cpp/classes/shader.hpp>

#include "shoreline.hpp"
#include "terrain.hpp"
#include "terrain_horizon.hpp"
#include "world_meshes.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

const char* TerrainShader = "res://assets/terrain/terrain.gdshader";
/// The shader of each of WorldTerrain::Grounds: a ledge's grass, and the soft soil berries grow in.
const std::map<std::string, const char*> GroundShaders = {
    {"ledge_grass", "res://assets/terrain/ground.gdshader"},
    {"soft_soil", "res://assets/terrain/soil.gdshader"},
};

WorldTerrain::Grounds make_grounds() {
    WorldTerrain::Grounds out;
    for (const auto& [surface, shader] : GroundShaders) {
        Ref<ShaderMaterial>& ground = out[surface];
        ground.instantiate();
        ground->set_shader(ResourceLoader::get_singleton()->load(shader));
    }
    return out;
}

}  // namespace

void WorldTerrain::clear(bool keep_node) {
    water_.unref();
    if (!keep_node) node_ = nullptr;
}

std::vector<Ref<ShaderMaterial>> WorldTerrain::land(const Ref<ShaderMaterial>& water) const {
    std::vector<Ref<ShaderMaterial>> out;
    for (const auto& material : {terrain_, water})
        if (material.is_valid()) out.push_back(material);
    for (const auto& [_, ground] : grounds_) out.push_back(ground);
    return out;
}

void WorldTerrain::landscape(const MapGrid& grid, const std::string& map, Node3D* parent, bool enabled) {
    for (const auto& material : land(water_)) material->set_shader_parameter("enhanced_shade", enabled);
    if (!enabled || !node_) return;
    auto* loader = ResourceLoader::get_singleton();
    auto place = [&](const std::string& name, int x, int z) {
        String path = String("res://assets/landscape/") + gstr(name);
        if (!loader->exists(path + ".tscn")) return;
        Ref<PackedScene> scene = loader->load(path + ".tscn");
        if (scene.is_null()) return;
        Node* root = scene->instantiate();
        auto* art = Object::cast_to<Node3D>(root);
        if (!art) {
            if (root) root->queue_free();
            return;
        }
        art->set_position(Vector3(float(x), 0, float(z)));
        parent->add_child(art);
    };
    // Keep scenery visible from adjoining routes.
    auto [width, height] = grid.map_bounds();
    place(map, 0, 0);
    for (const auto& link : grid.links) {
        int x = link.offset, z = link.offset;
        switch (link.direction) {
            case Dir::North: z = -link.height; break;
            case Dir::South: z = height; break;
            case Dir::West: x = -link.width; break;
            case Dir::East: x = width; break;
            default: continue;
        }
        place(grid.data->map_name(link.group, link.num), x, z);
    }
}

void WorldTerrain::add_mesh(const WorldPlan& plan, Node3D* parent) {
    const TerrainInput& tin = plan.terrain_input;
    node_ = memnew(Node3D);
    node_->set_name("terrain");
    const TerrainHorizon horizon(*plan.terrain_mesh);
    const auto shade = ImageTexture::create_from_image(image(model_shade(tin, horizon), ModelShadeSamples * tin.width,
                                                             ModelShadeSamples * tin.height, Image::FORMAT_R8));
    for (const auto& [_, ground] : grounds_) ground->set_shader_parameter("model_shade", shade);
    for (const auto& mesh : terrain_meshes(*plan.terrain_mesh, horizon)) {
        auto* mi = memnew(MeshInstance3D);
        mi->set_mesh(mesh);
        mi->set_material_override(terrain_);
        node_->add_child(mi);
    }
    parent->add_child(node_);
}

void WorldTerrain::build(const WorldPlan& plan, const MapGrid& grid, Vector3 world_offset,
                         const Ref<Texture2D>& reflection, Node3D* parent) {
    const TerrainInput& tin = plan.terrain_input;

    Ref<ShaderMaterial>& water = water_;
    if (plan.water) {
        water.instantiate();
        water->set_shader(ResourceLoader::get_singleton()->load("res://assets/terrain/water.gdshader"));
        water->set_shader_parameter(
            "water_styles",
            ImageTexture::create_from_image(image(plan.water_styles, grid.width, grid.height, Image::FORMAT_RGBA8)));
        water->set_shader_parameter("water_ledges", ImageTexture::create_from_image(image(
                                                        plan.water_ledges, grid.width, grid.height, Image::FORMAT_R8)));
        water->set_shader_parameter("water_banks", ImageTexture::create_from_image(image(
                                                       plan.water_banks, grid.width, grid.height, Image::FORMAT_R8)));
        water->set_shader_parameter("reflection", reflection);
        water->set_shader_parameter("reach", float(Shoreline::Reach));
        water->set_shader_parameter("inland", Shoreline::Inland);
        water->set_shader_parameter("samples_per_tile", float(Shoreline::Samples));
        water->set_shader_parameter("grid_offset", float(grid.offset));
        water->set_shader_parameter("world_offset", world_offset);
        water->set_shader_parameter("shore", ImageTexture::create_from_image(image(
                                                 plan.shore, plan.shore_width, plan.shore_height, Image::FORMAT_RG8)));
    }

    if (plan.terrain) {
        if (terrain_.is_null()) {
            terrain_.instantiate();
            terrain_->set_shader(ResourceLoader::get_singleton()->load(TerrainShader));
        }
        terrain_->set_shader_parameter("world_offset", world_offset);
        if (plan.ground_textures) {
            Ref<ImageTexture> coverage = ImageTexture::create_from_image(
                image(plan.ground_coverage, 2 * tin.width, 2 * tin.height, Image::FORMAT_RGBA8));
            if (grounds_.empty()) grounds_ = make_grounds();
            ground_texture_ = ImageTexture::create_from_image(
                image(plan.ground_rgba, 2 * tin.width, 2 * tin.height, Image::FORMAT_RGBA8));
            for (const auto& [_, ground] : grounds_) ground->set_shader_parameter("world_offset", world_offset);
            Ref<Texture2D> meadow = ResourceLoader::get_singleton()->load("res://assets/terrain/meadow.png");
            auto edge_texture = [&](const GroundEdges& e) {
                return ImageTexture::create_from_image(image(e.texels, e.width, e.height, Image::FORMAT_RGBA8));
            };
            auto environment = ImageTexture::create_from_image(
                image(plan.ground_environment, tin.width, 2 * tin.height, Image::FORMAT_RGBA8));
            Ref<ImageTexture> edges = edge_texture(plan.ground_edges);
            Ref<ImageTexture> palette =
                ImageTexture::create_from_image(image(plan.ground_palette, plan.palette_width, 4, Image::FORMAT_RGBA8));
            for (const auto& material : land(water)) {
                material->set_shader_parameter("meadow", meadow);
                material->set_shader_parameter("ground_environment", environment);
                material->set_shader_parameter("ground_palette", palette);
                const auto& tint = plan.sett_tint;
                material->set_shader_parameter("sett_tint", Vector3(tint.r, tint.g, tint.b));
                material->set_shader_parameter("ground_edges",
                                               material == water ? edge_texture(plan.shore_edges) : edges);
                if (material == water) {
                    // the land's ground carried out over the water (WorldPlan::shore_rgba)
                    material->set_shader_parameter(
                        "coverage", ImageTexture::create_from_image(image(plan.shore_coverage, 2 * tin.width,
                                                                          2 * tin.height, Image::FORMAT_RGBA8)));
                    material->set_shader_parameter(
                        "ground_colours", ImageTexture::create_from_image(image(plan.shore_rgba, 2 * tin.width,
                                                                                2 * tin.height, Image::FORMAT_RGBA8)));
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
        if (!node_) add_mesh(plan, parent);
    }

    if (plan.shaded) {
        // Coarser levels spread the existing footprints into soft shade on nearby grass.
        auto shade = image(plan.shade.shade, plan.shade.width, plan.shade.depth, Image::FORMAT_R8);
        shade->generate_mipmaps();
        Ref<ImageTexture> mask = ImageTexture::create_from_image(shade);
        for (const auto& material : land(water)) material->set_shader_parameter("contact_shade", mask);
    }
}

}  // namespace gba3d
