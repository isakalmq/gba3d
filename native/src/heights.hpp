// How high every tile of a map stands, as solved ahead of time by tools/heights (see
// docs/height-solver.md) and compiled in from native/data/heights_<game>.json. Heights are
// in half-steps: a cliff (a south face row) is a step, two half-steps; a ledge is mostly half
// a step. Maps that touch share one scale, so heights agree across their seams. Only maps
// the generator covered (the outdoor ones) have heights. Each tile also has a terrain style:
// how its cliffs and rock look in 3D (terrain.hpp builds them), a ground colour, and per
// quarter of a tile a ground class (grass, sand, paving ...; tools/heights/grounds.py).
#pragma once

#include <array>
#include <cstdint>
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <tuple>
#include <utility>
#include <vector>

#include "data.hpp"

namespace emerald {

struct Colour {
    float r = 0, g = 0, b = 0;
    bool operator==(const Colour&) const = default;
};

/// One look of cliffs and rock (tools/heights/styles_<game>.json; colours sampled from the
/// game's graphics of the style's cliff metatiles).
struct TerrainStyle {
    enum class Shape { Creased, Strata, Rounded, Jagged, Smooth };
    std::string name;
    Shape shape = Shape::Creased;
    float steepness = 1.5f;   // 1: a slope across the whole tile; higher: a steeper face with shelves above and below
    float relief = 0.15f;     // how far the rock's creases, bands or lumps stand out, in tiles
    float detail = 2.5f;      // their frequency, per tile
    int bands = 0;            // strata per world unit of height
    Colour top, lip, face, crease;
};

/// A kind of ground (tools/heights/grounds_<game>.json): "grass", "paving.brick", ... A
/// dotted name belongs to a family (the part before the dot). The colour is a plain one to
/// draw it in until the view has a real look for it.
struct GroundClass {
    std::string name;
    Colour colour;
    bool fill_last = false; // only fills ground the others can't reach (water: a tree by a pond stands on the grass)
    bool unknown = false; // not ground ("covered", "none"): filled in like a quarter with no class
};

/// Where two grounds meet inside a tile, as the artwork draws the line (tools/heights/edges.py):
/// the ground class (an index into Heights::ground_classes) of each of its pixels, row-major.
struct GroundOutline {
    static constexpr int Size = 16;   // a tile's pixels each way
    std::array<uint8_t, Size * Size> classes{};
};

/// The line along the edge of a ground where it meets another: factors on its own colour, for
/// a narrow rim and a softer band behind it.
struct GroundEdge {
    Colour rim{1, 1, 1}, band{1, 1, 1};
    bool operator==(const GroundEdge&) const = default;
};

/// How the views draw a ground class (native/data/ground_looks.json, for any game): how much
/// of the 3D terrain's meadow and sand looks it gets (0-1), how thickly fallen leaves and small
/// stones lie on it (0-1), a colour that replaces the class's plain one, and the lines it ends in.
struct GroundLook {
    float lawn = 0, sand = 0, litter = 0, stones = 0;
    std::optional<Colour> colour;
    // Stored in the colour texture's alpha channel for ground.gdshaderinc.
    enum class Pattern : uint8_t {
        Plain,
        Herringbone,
        Cobbles,
        Quay,
        FineGravel,
        DiamondSetts,
        Turf,
        // painted: the atlas's cells, in tools/ground_textures.py's order
        Ash,
        LooseCobbles,
        TroddenGrass,
        Ripples,
        DugSoil,
        DirtPath,
        BedSoil,
    };
    Pattern pattern = Pattern::Plain;
    bool stone = false;  // continuous exposed rock on the ground and its cliffs
    std::map<int, GroundEdge> edges;   // by the class it meets; with any other it blends
    bool crisp = false;  // ends in a line at a wall's foot ("rock" or "*")
};

/// Parse ground_looks.json's text into one look per class of `classes` (by name; a class it
/// doesn't list gets the default look). Throws std::runtime_error (or nlohmann's errors) if it
/// isn't valid.
std::vector<GroundLook> parse_ground_looks(std::string_view json, const std::vector<GroundClass>& classes);

/// Fill in unknown ground: `cells` is a w x h grid (row-major) of ground classes, indices
/// into `classes`, -1 (or a class marked unknown) where the ground isn't known, such as past
/// a map's edge where no map is connected. Like tools/heights/grounds.py's resolve(): in
/// rings outward from the known cells, each takes the commonest class among its four
/// neighbours (ties to the class whose name sorts first), the fill_last classes only where
/// the others can't reach. Cells with no known ground anywhere stay -1.
/// Optional levels (one per cell) keep each pass on connected ground at one elevation.
void fill_ground(std::vector<int>& cells, int w, int h, const std::vector<GroundClass>& classes,
                 const std::vector<int>& levels = {});

/// What MapHeights::rocks says of a tile, as bits: part of a rock standing in the sea, and
/// the sides where it meets another such rock that the game draws apart from it.
enum RockBits : uint8_t { RockEdgeN = 1, RockEdgeE = 2, RockEdgeS = 4, RockEdgeW = 8, RockEdges = 15, RockInSea = 16 };

/// Footprint of the mapped cliff, independent of elevation and collision. Unknown: blocked, and
/// nobody has said what its artwork is.
enum class SurfaceRole : uint8_t { Ground, Face, Lip, Corner, Unknown };

struct MapHeights {
    struct Connection {
        Dir direction = Dir::None; // where the other map lies: South for the game's "down"
        int offset = 0; // where it starts along the shared edge, in this map's tiles
        std::string map;
        int shift = 0; // half-steps to add to its heights to see them from this map
    };
    int width = 0, height = 0;
    std::vector<uint8_t> heights; // row-major, half-steps (in the file one digit each: 0-9, a-z, A-Z)
    std::vector<uint8_t> styles; // row-major, an index into Heights::styles
    std::vector<uint8_t> ground; // row-major, an index into ground_colours
    /// Row-major, bits of RockBits for each tile of a rock standing in the sea (the game gives
    /// some of its pieces water's behaviour; it is rock all the same). Empty on a map with none.
    std::vector<uint8_t> rocks;
    std::vector<uint8_t> surfaces; // SurfaceRole, empty where the map has no cliffs (all Unknown)
    std::vector<uint8_t> coastal; // 0 absent, otherwise 1 + twice the base height + wet bit
    std::vector<uint8_t> rock_water; // measured water plane, in local half-steps
    /// The colours the map's ground is drawn in: each tile's metatile's commonest pixel (a
    /// tree's or a flower's tile takes the ground's around it).
    std::vector<Colour> ground_colours;
    /// Each quarter tile's ground class, an index into Heights::ground_classes: row-major,
    /// twice the map's width and height (quarter (2x + 1, 2y) is tile (x, y)'s north-east
    /// one). Where something covers the ground, or a cliff, it's the ground around it.
    /// Empty if the file has none.
    std::vector<uint8_t> ground_classes;
    /// Each tile's ground outline: 0 none, otherwise 1 + an index into Heights::outlines.
    /// Row-major; empty on a map with none.
    std::vector<uint16_t> outlines;
    /// The bridges people cross and pass under, by the tiles they cover. All of the above is
    /// of the ground under them.
    struct Deck {
        float height = 0;               // half-steps, in the tile's middle
        int under_x = 0, under_y = 0;   // the tile whose metatile lies under it, as the game doesn't say
        float rise_x = 0, rise_y = 0;   // a ramp's: half-steps up a tile east, a tile south
    };
    std::map<std::pair<int, int>, Deck> decks;
    std::vector<Connection> connections;

    bool inside(int x, int y) const { return x >= 0 && y >= 0 && x < width && y < height; }
    int at(int x, int y) const { return heights[static_cast<size_t>(y) * width + x]; }
    int style(int x, int y) const { return styles[static_cast<size_t>(y) * width + x]; }
    int ground_colour(int x, int y) const { return ground[static_cast<size_t>(y) * width + x]; }
    int rock(int x, int y) const { return rocks.empty() ? 0 : rocks[static_cast<size_t>(y) * width + x]; }
    /// Quarter (qx, qy)'s ground class, in quarter coordinates (0 .. 2 * width - 1).
    int ground_class(int qx, int qy) const { return ground_classes[static_cast<size_t>(qy) * 2 * width + qx]; }
};

class Heights {
public:
    /// Parse heights_<game>.json's text. Throws std::runtime_error (or nlohmann's errors)
    /// if it isn't valid.
    static Heights parse(std::string_view json);

    std::string game_code;
    std::vector<TerrainStyle> styles;
    std::vector<GroundClass> ground_classes; // (tools/heights/grounds.py)
    std::vector<GroundOutline> outlines;
    std::map<std::string, MapHeights> maps; // by map name, as Data::maps names them

    const MapHeights* map(const std::string& name) const;

    /// The height of tile (x, y), in map coordinates of `map` and in its scale. Past the
    /// map's edge it reads the map connected on that side, and past that one the map
    /// connected to it (the 3D view draws further than the game's map buffer reaches,
    /// GridReader::widen), shifted into this map's scale: each map has its own, and only
    /// neighbours agree (so it can be below 0). Nothing for a map without heights, or a tile
    /// no map covers (beyond a side without a connection).
    std::optional<int> at(const std::string& map, int x, int y) const;
    /// The terrain style of tile (x, y) (an index into styles), found the same way.
    std::optional<int> style_at(const std::string& map, int x, int y) const;
    SurfaceRole surface_at(const std::string& map, int x, int y) const;
    /// Tile (x, y)'s bits of RockBits, found the same way; 0 where no map covers it.
    int rock_at(const std::string& map, int x, int y) const;
    struct CoastalRock {
        int base;
        bool wet;
    };
    std::optional<CoastalRock> coastal_at(const std::string& map, int x, int y) const;
    /// Water under a formation, shifted into the requesting map's height scale.
    std::optional<int> rock_water_at(const std::string& map, int x, int y) const;
    /// The ground colour of tile (x, y), found the same way.
    std::optional<Colour> ground_at(const std::string& map, int x, int y) const;
    /// The ground class (an index into ground_classes) of quarter (qx, qy), in quarter
    /// coordinates of `map` (tile x covers quarters 2x and 2x + 1), found the same way.
    std::optional<int> ground_class_at(const std::string& map, int qx, int qy) const;
    /// The line between two grounds that tile (x, y)'s artwork draws, found the same way;
    /// nullptr where it draws none (the quarters' classes are all there is to know).
    const GroundOutline* outline_at(const std::string& map, int x, int y) const;
    /// The bridge's deck over tile (x, y), found the same way, with the tile under it in
    /// `map`'s coordinates; nothing where none is.
    std::optional<MapHeights::Deck> deck_at(const std::string& map, int x, int y) const;

private:
    /// The map and tile that (x, y) of `map` is, across a connection if it's past the edge,
    /// and the shift that puts its heights in `map`'s scale.
    struct Resolved {
        const MapHeights* map = nullptr;
        int x = 0, y = 0, shift = 0;
    };
    std::optional<Resolved> resolve(const std::string& map, int x, int y) const;
    std::optional<Resolved> resolve(const MapHeights& map, int x, int y, int hops) const;
};

} // namespace emerald
