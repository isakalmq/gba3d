// Terrain for the 3D view, generated from tile heights: the ground as one mesh, with cliffs
// and rock shaped by each tile's terrain style (heights.hpp). It knows nothing of the
// game or of Godot: each tile says how high it stands, what its surface is (level floor,
// shaped ground, a bank, rock in the sea, water...), its style and its ground colour.
// terrain_plan.hpp decides those from the map.
//
// How it's shaped:
//  - Floors are level quads at their height, so people stand where the game puts them.
//  - A shaped tile takes its corners from the tiles meeting there, mostly the highest
//    (terrain_corner.hpp), and blends between them with the style's steepness. A cliff
//    face, a blocked tile below higher ground, so rises across its own tile, where the
//    game draws its rock.
//  - Surface roles describe the mapped cliff independently of collision. The
//    shared contour bends nearby patches and skirts. On cliff faces, distance
//    to actual floors controls material coverage before relief.
//  - Sea formations taper to their own waterline. Enclosed ridges rise above the shelf.
//    The same profile separates adjacent rocks whose edges are marked as cuts.
//  - The slope is then roughened by the style: creases (vertical crevices), strata
//    (horizontal ledges), jagged (sharp ridges and teeth), rounded (lumps) or smooth.
//  - Ground is coloured per quarter tile when the input says so (TerrainInput::ground),
//    blended across quarters, so a path's edge or a beach shows where the game draws it.
//  - Where two tiles don't blend (a floor, water, another style, the region's edge)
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
#include "terrain_opening.hpp"

namespace emerald {

/// One tile of the ground: what its surface is, decided once (classify_terrain in
/// terrain_plan.hpp). The stages that build the mesh read it and never work it out again.
struct TerrainTile {
    enum class Surface : uint8_t {
        None,     // not drawn (outside what the view knows)
        Floor,    // level ground
        Slope,    // ground the terrain may shape: a cliff, or the ground under trees
        Bank,     // a wall along a coast, down to its own foot
        Recess,   // a south-facing opening cut into a cliff
        Boulder,  // a closed 2x2 peak on dry ground
        Outcrop,  // rock standing in the sea, apart from the land
        Shelf,    // the level top of an outcrop
        Landing,  // the same where people stand: exactly at its height
        Water,
        Shoulder,  // water that the corner between two banks reaches into
    };
    /// What a bank meets at its foot.
    enum class Foot : uint8_t {
        Ground,    // the ground carries on up to the wall
        Stone,     // bare stone
        WetStone,  // bare stone with water next to it
        Water,     // the game draws water at its foot
    };

    Surface surface = Surface::None;
    float height = 0;  // world units; for water, its surface
    int style = 0;     // index into TerrainInput::styles
    Colour top;        // its ground colour: a floor's, or a slope's where it is level
    /// The level a bank or a rock in the sea rises from. A bank as high as its foot is the foot
    /// of the wall, the taller ones are the wall above it. A step's is the
    /// ground below it. Other surfaces have no foot.
    float foot = 0;
    Foot meets = Foot::Ground;  // banks only
    uint8_t sand = 0;           // sandy quarters of a bank's foot, NW NE SW SE
    std::optional<float> water;  // the level of the water beside it, which carries on under it
    /// The sides (bits of RockBits: 1 north, 2 east, 4 south, 8 west) where it meets another
    /// rock that the game draws apart from it (MapHeights::rocks): the two don't blend.
    uint8_t rock_edges = 0;
    uint8_t sheer = 0;          // sides (RockEdgeN...) where water ends at the edge, as bent (ShoreSurface::Cliff)
    bool cut_bank = false;      // water whose level land ends in a cut bank, on the tile's edge (ShoreCell::banked)
    bool stone_ground = false;  // exposed rock continues across level ground
    Opening opening = Opening::None;  // cut into the rock face, which lies smooth around it
    bool step = false;          // a floor that ends in a modelled step down to its foot, which stands on that
    bool pinned = false;        // a structure or an opening must meet the tile's exact outline
    SurfaceRole role = SurfaceRole::Ground;
    bool operator==(const TerrainTile&) const = default;

    bool is_water() const { return surface == Surface::Water || surface == Surface::Shoulder; }
    /// Rock standing in the sea, apart from the land.
    bool sea_rock() const {
        return surface == Surface::Outcrop || surface == Surface::Shelf || surface == Surface::Landing;
    }
    /// Level where people stand.
    bool walkable() const { return surface == Surface::Floor || surface == Surface::Landing; }
    /// Rock and ground that the terrain may shape.
    bool shaped() const { return surface != Surface::None && !walkable() && !is_water(); }
    /// The level its ground lies at: a bank's foot, else its height.
    float ground_level() const { return surface == Surface::Bank ? foot : height; }
    /// The level the terrain draws a floor at: the ground a step's model stands on.
    float drawn_level() const { return step ? foot : height; }
    /// The water its rock goes down into.
    std::optional<float> waterline() const {
        if (sea_rock() || (surface == Surface::Bank && (meets == Foot::Water || meets == Foot::WetStone))) return foot;
        if (surface == Surface::Shoulder) return height;
        return std::nullopt;
    }
    /// The same, for rock that stands in the water with the whole tile. The upper part of a
    /// wet bank does not: it belongs to the wall above.
    std::optional<float> standing_water() const {
        return surface == Surface::Bank && height != foot ? std::nullopt : waterline();
    }
    /// Whether no ground shows on it: rock in the water, or bare down to its foot.
    bool bare() const { return waterline() || (surface == Surface::Bank && meets == Foot::Stone); }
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
    /// Optional: which of those quarters end in a line where they meet a wall's rock (sand),
    /// instead of blending into it.
    std::vector<uint8_t> crisp;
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
    /// 4 floats per vertex, for a shader that draws the rock's fine detail:
    ///  - the style's shape (TerrainStyle::Shape as a number; -1 for ground),
    ///  - its bands for strata, else its detail, or -2 where the next one is the rock's coverage,
    ///  - how much of the surface is rock and not the ground meeting it (0..1),
    ///  - the height within a strata face, else the depth of a crevice (0..1).
    std::vector<float> attributes;
    /// Where a crisp ground meets rock (TerrainInput::crisp): its colour times its share of the
    /// vertex colour, then that share. A shader takes the two apart and draws the line between
    /// them where the share is a half.
    struct CrispFloor {
        uint32_t vertex;
        Colour colour;
        float share;
    };
    std::vector<CrispFloor> crisp;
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
