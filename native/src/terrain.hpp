// Terrain for the 3D view, generated from tile heights: the ground as one mesh, with cliffs
// and rock shaped by each tile's terrain style (heights.hpp). It knows nothing of the
// game or of Godot: the view says per tile how high it stands, whether it's ground the
// player stands on (flat), blocked ground the terrain may shape (free) or water, its style
// and, for flat ground, its colour.
//
// How it's shaped:
//  - Flat tiles are level quads at their height, so people stand where the game puts them.
//  - A free tile takes each corner from the highest tile meeting there, and blends between
//    its corners with the style's steepness. A cliff face, a blocked tile below higher
//    ground, so rises across its own tile, where the game draws its rock.
//  - Sea formations taper to their own waterline. Enclosed ridges rise above the shelf.
//    The same profile separates adjacent rocks whose edges are marked as cuts. A rock
//    standing partly on a beach (a coastal rock: sea_level set, land beside it) comes down
//    to the beach's height on that side instead, and is stone all over like the rest.
//  - The slope is then roughened by the style: creases (vertical crevices), strata
//    (horizontal ledges), jagged (sharp ridges and teeth), rounded (lumps) or smooth.
//  - A water tile's beach quarters (TerrainTile::beach) rise to its surface as sand, so a
//    shoreline metatile's beach shows; a waterline traces where it meets the water.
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
    /// Only for rock in the sea (sea formations, and coastal rocks standing partly on a
    /// beach): its water's surface. It's shaped down to it and coloured stone throughout.
    std::optional<float> sea_level = std::nullopt;
    /// The sides (bits of RockBits: 1 north, 2 east, 4 south, 8 west) where it meets another
    /// rock that the game draws apart from it (MapHeights::rocks): the two don't blend.
    uint8_t rock_edges = 0;
    /// Water only: the quarters (bits of BeachBits) the game draws as beach, the sand of a
    /// shoreline metatile the player surfs on. They're ground at the water's height, sloping
    /// into the water where they meet its quarters.
    uint8_t beach = 0;
};

/// TerrainTile::beach's bits, a tile's quarters.
enum BeachBits : uint8_t { BeachNW = 1, BeachNE = 2, BeachSW = 4, BeachSE = 8 };

struct TerrainInput {
    int x0 = 0, y0 = 0;       // world tile of tiles[0]
    int width = 0, height = 0;
    std::vector<TerrainTile> tiles;   // row-major
    const std::vector<TerrainStyle>* styles = nullptr;
    int detail = 6;           // quads along a tile's edge where it's shaped
    float water_depth = 0.6f; // how far below its surface a water tile's bed lies
    /// Optional: the ground's colour per quarter tile (2 * width by 2 * height, row-major;
    /// quarter (2x, 2y) is tile (x, y)'s north-west one), blended between quarters' centres.
    /// Level ground takes it, and so do the level parts of a shaped tile (rock only where it
    /// slopes). Empty: each tile's own top colour.
    std::vector<Colour> ground;
    /// Where these coordinates lie in the world that the rock's relief noise is drawn from
    /// (x, height, z, added to tile coordinates and heights): a view that rebuilds the same
    /// place from another map's coordinates passes the offset between them, so its cliffs
    /// keep their shape.
    float origin[3] = {0, 0, 0};

    const TerrainTile& at(int x, int y) const;   // local coordinates; a None tile outside
};

/// Intersection of a sea rock triangle with its water plane, in map coordinates.
struct Waterline {
    float x0, z0, x1, z1;
};

struct TerrainMesh {
    std::vector<Waterline> waterlines;
    std::vector<float> positions, normals, colours;   // 3 floats per vertex
    /// 4 floats per vertex, for a shader that draws the rock's fine detail: the style's
    /// shape (TerrainStyle::Shape as a number; -1 for ground), its detail (rib projection for strata),
    /// its bands, and
    /// the height within a strata face or the depth of a crevice for other styles (0..1).
    std::vector<float> attributes;
    std::vector<uint32_t> indices;                      // triangles, clockwise seen from the front (Godot's way)
    size_t vertex_count() const { return positions.size() / 3; }
};

TerrainMesh build_terrain(const TerrainInput& in);

}  // namespace emerald
