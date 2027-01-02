// What the 3D view builds for a map, worked out without Godot: which tiles are level ground,
// shaped terrain or water, the terrain's input and mesh, the ground's colours and looks per
// quarter tile, the water's styles and shoreline, every prop and scene with its transform,
// the contact shade under objects, and where people stand higher. WorldView3D turns a plan
// into nodes (MultiMeshes, materials, textures); the client's tests check plans directly.
//
// Coordinates as the 3D view's: tile (x, y) covers x..x+1 on X and y..y+1 on Z, Y is up.
#pragma once

#include <array>
#include <cstdint>
#include <map>
#include <memory>
#include <optional>
#include <set>
#include <string>
#include <utility>
#include <vector>

#include "floats.hpp"
#include "game.hpp"
#include "ground_edges.hpp"
#include "ground_pieces.hpp"
#include "map_grid.hpp"
#include "objects.hpp"
#include "shoreline.hpp"
#include "terrain.hpp"
#include "terrain_plan.hpp"

namespace gba3d {

/// An affine transform, as Godot's Transform3D: a basis given by its rows, then the origin.
struct Xform {
    float basis[3][3] = {{1, 0, 0}, {0, 1, 0}, {0, 0, 1}};
    float origin[3] = {0, 0, 0};

    static Xform translate(float x, float y, float z);
    /// Turned `yaw` radians about Y and scaled evenly, at (x, y, z).
    static Xform place(float x, float y, float z, float yaw, float scale);
    /// What lies along x from 0 to 1, drawn out from `a` to `b` (not straight above it) without getting
    /// thicker.
    static Xform between(const std::array<float, 3>& a, const std::array<float, 3>& b);
    /// The basis scaled along the world's axes (Godot's Basis::scaled): its rows times (sx, sy, sz).
    Xform scaled(float sx, float sy, float sz) const;
    /// The basis scaled along its own axes (basis * Basis::from_scale): its columns times (sx, sy, sz).
    Xform scaled_local(float sx, float sy, float sz) const;
    /// Slanted along the world's axes: `east` higher for each tile east of the origin, `south` for
    /// each tile south. What stands on it stays upright.
    Xform sloped(float east, float south) const;
    bool operator==(const Xform&) const = default;
};

using emerald::HalfStep;
/// Tiles of border drawn past the map buffer on every side.
constexpr int BorderMargin = 6;

/// How high a tile's ground stands: its solved height where the map has them, else the
/// game's elevation. Copied out of a plan for the view, which puts people on the ground.
class GroundHeights {
public:
    GroundHeights() = default;
    GroundHeights(const emerald::Heights* heights, std::string map) : heights_(heights), map_(std::move(map)) {}
    /// Tile (x, y), map coordinates of `grid`.
    float at(const emerald::MapGrid& grid, int x, int y) const;
    /// The map whose solved heights these are; empty when the ground comes from elevations.
    const std::string& map() const { return map_; }
    bool solved() const { return !map_.empty(); }

private:
    const emerald::Heights* heights_ = nullptr;
    std::string map_;
};

/// The contact shade under objects, Samples a tile edge: one byte a sample (0 none, 255 full).
struct GroundShade {
    static constexpr int Samples = 6;
    int x = 0, z = 0, width = 0, depth = 0;   // its corner in tiles, its size in samples
    std::vector<uint8_t> shade;

    GroundShade() = default;
    GroundShade(int x, int z, int width_tiles, int depth_tiles);
    /// A rounded footprint in tile units. Zero half extents make a circular patch.
    void stamp(float cx, float cz, float half_x, float half_z, float reach);
};

struct WorldPlan {
    /// Instances of one mesh: a box of the view's own ("floor", "floor_dark", "wall", "water",
    /// "door", "cliff", and the crates "blocked" and "identified") or a prop of its kits (a path
    /// under assets/, "kenney_nature/grass", "overworld/ledges#ledge_straight"...).
    struct Batch {
        std::string name;
        std::vector<Xform> xf;
        /// How the wind moves it (a flower), and the height up to which it stands still.
        std::optional<emerald::Sway> sway = {};
        float sways_from = 0;
        std::vector<int> later = {};   // with sway: how many steps late each instance is (Sway::later)
        /// The terrain style whose colours its rock takes; its own where null.
        const emerald::TerrainStyle* rock = nullptr;
        int later_of(size_t i) const { return i < later.size() ? later[i] : 0; }
    };
    /// A whole scene under assets/ (a building), placed once.
    struct Scene {
        std::string name;
        Xform xf;
    };

    /// Something afloat that moves under people (floats.hpp): its model has the meshes `log`, one
    /// log with its top at height 0, `foam`, round it at the water's surface, and `deep`, what is
    /// seen of it from above when it is under water.
    struct Float {
        FloatingBody body;
        std::string model;
        float surface = 0;   // the water's height
    };

    /// A heap that is scattered when who hides in it jumps out (HeapModel).
    struct Heap {
        int x = 0, y = 0;   // its tile
        std::string model;
        Xform xf;
    };

    GroundHeights ground;
    /// Where people stand above the ground (ObjectType::stand_height), by tile.
    std::map<std::pair<int, int>, float> stand_heights;
    /// The tiles of puddles (ObjectType::wet).
    std::set<std::pair<int, int>> puddles;
    /// The tiles of waterfalls: a surfer is as high on their slope as `stand_heights` says, where
    /// other water is level under them.
    std::set<std::pair<int, int>> falls;
    /// Where people step up on a flight of stairs (ObjectType::risers), by tile.
    std::map<std::pair<int, int>, std::vector<float>> risers;
    /// The tiles of bridges that carry on over the ground (ObjectType::Ground::Overpass).
    /// `ground` is the height of what lies under them.
    struct Deck {
        float height = 0;               // in the tile's middle
        std::optional<int> under;       // the game's elevation of who passes below, if anyone can
        float rise_x = 0, rise_y = 0;   // a ramp's: tiles up a tile east, a tile south
    };
    std::map<std::pair<int, int>, Deck> decks;
    /// The grid without those bridges, the metatiles of the ground under them in their place;
    /// nothing on a map with none.
    std::optional<emerald::MapGrid> under_decks;
    /// The boxes first, then the props in the order they were first placed.
    std::vector<Batch> batches;
    std::vector<Scene> scenes;
    std::vector<Float> floats;
    std::vector<Heap> heaps;

    /// With solved heights, the ground is one terrain mesh, its input and the ground textures
    /// below; without, boxes (floor, wall, cliff).
    bool terrain = false;
    emerald::TerrainInput terrain_input;
    /// Shared with the plan before it when its input is the same (plan_world's previous), so
    /// a view can tell by the pointer that the terrain it built still stands.
    std::shared_ptr<const emerald::TerrainMesh> terrain_mesh;
    /// Per quarter tile of the terrain (2 * width x 2 * height, row-major): the ground's colour
    /// (RGB and pattern index) and its look (RGBA: meadow, sand, litter, stones).
    bool ground_textures = false;
    std::vector<uint8_t> ground_rgba, ground_coverage;
    std::vector<uint8_t> ground_environment;   // two stacked RGBA8 fields, see grass_growth.hpp
    /// The same for the water, where water quarters take the land's ground around them: the
    /// water draws it where a gentle coast reaches over it (Shoreline). Only with water.
    std::vector<uint8_t> shore_rgba, shore_coverage;
    /// The ground class of each of those quarters (-1: none), on land and as the water draws it.
    std::vector<int> ground_cells, shore_cells;
    /// The lines between grounds that end crisply (ground_edges.hpp), on the terrain and on
    /// the shore's ground, and the palette they are drawn with: a texel per ground class, its
    /// colour then its look (RGBA: meadow, sand, litter, stones), and per line its rim then its band.
    GroundEdges ground_edges, shore_edges;
    int palette_width = 0;
    emerald::Colour sett_tint{};  // the stones' colour relative to the lawn underneath
    std::vector<uint8_t> ground_palette;   // RGBA, four rows of palette_width
    GroundShade shade;
    bool shaded = false;
    /// How high the flat thing on each tile of the terrain's region lies (a berry bed, a puddle), plus
    /// LyingBase; 0 where there is none. A ledge's ridge on level ground is open over them (ground.gdshader).
    static constexpr float LyingBase = 100;
    std::vector<float> lying;

    /// Water: per grid cell (buffer coordinates) its style (RGBA: pond, ocean, water,
    /// reflective), and the shoreline (Shoreline: RG per sample). Only when some water is drawn.
    bool water = false;
    std::vector<uint8_t> water_styles;
    /// Per grid cell, 255 where the water has a low ledge along its walls (Tiles::water_ledge).
    std::vector<uint8_t> water_ledges;
    /// Per grid cell, 255 where the sea lies in a cut bank (ShoreCell::banked); a pond always does.
    std::vector<uint8_t> water_banks;
    /// The water that mirrors the world: the centre of each such tile (map coordinates) and the
    /// height of its surface. The game draws reflections there (Data::reflective).
    struct Reflection {
        float x = 0, z = 0, height = 0;
    };
    std::vector<Reflection> reflections;
    int shore_width = 0, shore_height = 0;
    std::vector<uint8_t> shore;
    /// What the shoreline is drawn from besides the terrain's waterlines: the grid's size and
    /// offset, then per cell whether it is defined, water and its surface.
    std::vector<uint8_t> shore_input;

    const Batch* batch(const std::string& name) const;
};

/// Where a map lies in a world that carries on across connections (WorldView3D's origin_):
/// props are seeded by world position, and the terrain's relief is drawn from it.
struct WorldOrigin {
    int x = 0, y = 0;
    float height = 0;
};

/// The plan for `grid` (a map of `game`, named as its data names maps), seen from `origin`.
/// With the plan built before it (`previous`: the same place before a metatile changed), the
/// terrain mesh and the shoreline are taken over from it where their inputs didn't change:
/// those are most of a plan's time.
WorldPlan plan_world(const emerald::MapGrid& grid, const emerald::Game& game, const std::string& map_name,
                     WorldOrigin origin = {}, const WorldPlan* previous = nullptr);

/// Where the meshes of log `log` of a floating thing are when it lies so.
struct FloatParts {
    Xform log, foam, deep;
};
FloatParts float_parts(const WorldPlan::Float& f, size_t log, FloatPose pose);

/// Stable pseudo-random value in [0, 1) per tile and salt, so props don't reshuffle on rebuild.
float tile_hash(int x, int y, int salt);

}  // namespace gba3d
