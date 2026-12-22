// Terrain for the 3D view, generated from tile heights: the ground as one mesh, with cliffs
// and rock shaped by each tile's terrain style (heights.hpp). It knows nothing of the
// game or of Godot: the view says per tile how high it stands, whether it's ground the
// player stands on (flat), blocked ground the terrain may shape (free) or water, its style
// and, for flat ground, its colour.
//
// How it's shaped:
//  - Flat tiles are level quads at their height, so people stand where the game puts them.
//  - A free tile takes each corner from the highest tile meeting there, and blends between
//    its corners with the style's steepness. A diagonal lip shares the low path's
//    corner with its two faces. A cliff face, a blocked tile below higher
//    ground, so rises across its own tile, where the game draws its rock.
//  - Surface roles describe the mapped cliff independently of collision. The
//    shared contour bends nearby patches and skirts. On cliff faces, distance
//    to actual floors controls material coverage before relief.
//  - Sea formations taper to their own waterline. Enclosed ridges rise above the shelf.
//    The same profile separates adjacent rocks whose edges are marked as cuts.
//  - The slope is then roughened by the style: creases (vertical crevices), strata
//    (horizontal ledges), jagged (sharp ridges and teeth), rounded (lumps) or smooth.
//  - Ground is coloured per quarter tile when the input says so (TerrainInput::ground),
//    blended across quarters, so a path's edge or a beach shows where the game draws it.
//  - Where two tiles don't blend (a flat tile, water, another style, the region's edge)
//    the higher tile's rim is rounded off and a wall closes the drop.
// Everything is a function of world position, so tiles that blend share their edges
// exactly, and the same map builds the same mesh every time.
//
// Coordinates as the 3D view's: tile (x, y) covers x..x+1 on X and y..y+1 on Z, Y is up.
#pragma once

#include <cstdint>
#include <optional>
#include <vector>

#include "heights.hpp"

namespace emerald {

struct TerrainTile {
    enum class Kind : uint8_t { None, Flat, Free, Water };
    Kind kind = Kind::None;   // None: not drawn (outside what the view knows)
    float height = 0;         // world units; for water, its surface
    int style = 0;            // index into TerrainInput::styles
    Colour top;               // its ground colour: a flat tile's, or a free one's away from slopes
    std::optional<float> sea_level = std::nullopt;  // sea rocks and coastal banks shaped down into the water
    /// The sides (bits of RockBits: 1 north, 2 east, 4 south, 8 west) where it meets another
    /// rock that the game draws apart from it (MapHeights::rocks): the two don't blend.
    uint8_t rock_edges = 0;
    bool rock_shelf = false;  // level interior, with a shoulder where it meets the outline
    std::optional<float> coastal_base = std::nullopt;
    bool over_water = false;
    uint8_t beach = 0;  // sandy quarters of a coastal bank, NW NE SW SE
    bool stone_to_base = false;   // exposed stone meets the water directly
    bool land_boulder = false;   // a closed 2x2 peak rooted in dry ground
    bool recess = false;   // south-facing opening cut into a cliff
    bool stone_ground = false;  // exposed rock continues across level ground
    bool fixed_outline = false;  // placed structures and openings must meet their exact footprint
    SurfaceRole role = SurfaceRole::Ground;
    bool operator==(const TerrainTile&) const = default;
};

struct TerrainInput {
    int x0 = 0, y0 = 0;       // world tile of tiles[0]
    int width = 0, height = 0;
    std::vector<TerrainTile> tiles;   // row-major
    const std::vector<TerrainStyle>* styles = nullptr;
    int detail = 6;           // quads along a tile's edge where it's shaped
    float water_depth = 0.6f; // how far below its surface a water tile's bed lies
    /// Optional: the ground's colour per quarter tile (2 * width by 2 * height, row-major;
    /// quarter (2x, 2y) is tile (x, y)'s north-west one), blended between quarters' centres.
    /// Level ground takes it, including floors meeting a mapped wall. Empty
    /// input uses each tile's own top colour.
    std::vector<Colour> ground;
    /// Where these coordinates lie in the world that the rock's relief noise is drawn from
    /// (x, height, z, added to tile coordinates and heights): a view that rebuilds the same
    /// place from another map's coordinates passes the offset between them, so its cliffs
    /// keep their shape.
    float origin[3] = {0, 0, 0};

    const TerrainTile& at(int x, int y) const;   // local coordinates; a None tile outside
    /// Whether build_terrain makes the same mesh of both: a view that rebuilds after a
    /// metatile change keeps its terrain when the change didn't touch it.
    bool operator==(const TerrainInput&) const = default;
};

/// Intersection of a sea rock triangle with its water plane, in map coordinates.
struct Waterline {
    float x0 = 0, z0 = 0, x1 = 0, z1 = 0;
};

struct TerrainMesh {
    std::vector<Waterline> waterlines;
    std::vector<float> positions, normals, colours;   // 3 floats per vertex
    /// 4 floats per vertex, for a shader that draws the rock's fine detail: the style's
    /// shape (TerrainStyle::Shape as a number; -1 for ground), its detail (-2 for blended walls
    /// and rims, rib projection for strata),
    /// its bands for strata or exposed stone coverage otherwise, and
    /// the height within a strata face or the depth of a crevice for other styles (0..1).
    std::vector<float> attributes;
    std::vector<uint32_t> indices; // triangles, clockwise seen from the front (Godot's way)
    // Sparse so maps without caves pay no per-vertex cost. Packed into colour alpha by the client.
    struct Shadow {
        uint32_t vertex;
        float depth;
    };
    std::vector<Shadow> shadows;
    size_t vertex_count() const { return positions.size() / 3; }
};

TerrainMesh build_terrain(const TerrainInput& in);

} // namespace emerald
