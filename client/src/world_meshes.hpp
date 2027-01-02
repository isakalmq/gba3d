// The plain meshes, materials and conversions the 3D view builds with: WorldPlan's data as Godot's.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include <godot_cpp/classes/array_mesh.hpp>
#include <godot_cpp/classes/box_mesh.hpp>
#include <godot_cpp/classes/image.hpp>
#include <godot_cpp/classes/standard_material3d.hpp>

#include "world_plan.hpp"

namespace gba3d {

/// The side, in tiles, of the square chunks props (a MultiMesh each) and the terrain are drawn
/// in, so that Godot can leave out those the camera and the sun's shadows don't see.
constexpr float ChunkTiles = 8.f;

/// A matte material in one colour.
godot::Ref<godot::StandardMaterial3D> plain_material(godot::Color c);

/// The terrain mesh as Godot's, cut into its chunks (ChunkTiles): its shader (assets/terrain)
/// reads the rock's detail attributes from UV and UV2.
std::vector<godot::Ref<godot::ArrayMesh>> terrain_meshes(const emerald::TerrainMesh& t);

/// A blocked tile with nothing modelled on it: a white box, a cross on each side.
godot::Ref<godot::ArrayMesh> marker_box(float size);
/// White with a grey frame and a diagonal cross, for marker_box.
godot::Ref<godot::StandardMaterial3D> marker_material(godot::Color fill = godot::Color(0.95f, 0.95f, 0.95f),
                                                      godot::Color frame = godot::Color(0.35f, 0.35f, 0.38f));

godot::Ref<godot::BoxMesh> box(godot::Vector3 size);

inline godot::String gstr(const std::string& s) { return godot::String::utf8(s.c_str()); }

/// A plan's transform as Godot's.
godot::Transform3D xform(const Xform& t);

/// An image of a plan's bytes.
godot::Ref<godot::Image> image(const std::vector<uint8_t>& bytes, int width, int height, godot::Image::Format format);
/// An image of a number per pixel.
godot::Ref<godot::Image> image(const std::vector<float>& values, int width, int height);

} // namespace gba3d
