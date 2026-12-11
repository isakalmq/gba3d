// What stands on the map, in terms a 3D view can dress: trees, flowers, signs, tall grass,
// buildings (Littleroot's two houses and Professor Birch's lab, Oldale's houses, and the
// Pokémon Center and Poké Mart every town has), and ledges (ledges.hpp).
//
// The GBA map only has metatile ids, so this knows which ids of the General tileset (the
// primary tileset of Littleroot and most outdoor maps) draw trees, flowers and signs.
// Ids were read off the decomp's tileset data:
//   trees   2x2 metatiles: canopy 0x1D4-0x1D7 or overhanging canopy 0x1CE/0x1CF on top,
//           trunk pairs 0x1DC/0x1DD, 0x1E4/0x1E5, 0x1E6/0x1E7 below (0x1E4-0x1E7 are trunks
//           with the next tree's canopy drawn over them, as in packed forests)
//   flowers 0x004
//   signs   0x003
//   plain grass 0x001 (for the views' tufts)
// Tall grass comes from the metatile behavior instead (MB_*GRASS with encounters), so it
// works in any tileset.
//
// Buildings are matched by their whole block of metatiles (buildings()): Littleroot's 5x5
// houses and 7x5 lab and Oldale's 4x4 house are in the Petalburg secondary tileset, which
// Littleroot shares with Oldale, Petalburg and Routes 101-103; a whole-block match on a
// General-tileset map is specific enough without knowing the secondary tileset. The Pokémon
// Center and Mart are in the General tileset itself, the same in every town except the roof
// row and the bottom corners (another tileset's grass or a tree drawn over them), which match
// Any. These blocks are Emerald's; another game supplies its own table.
#pragma once

#include <span>
#include <utility>
#include <vector>

#include "map_grid.hpp"

namespace emerald {

enum class FeatureKind : int { Tree, Flowers, Sign, TallGrass, House, Lab, PokemonCenter, Mart, OldaleHouse, Ledge };

/// Which piece of a ledge a tile is, seen from its low side (see ledges.hpp).
enum class LedgeShape : int { Straight, EndLeft, EndRight, Single, OuterCorner, InnerCorner };

/// A feature at map coordinates. Trees are anchored at their trunk's left tile and cover
/// (x..x+1, y-1..y). Buildings are anchored at the top-left of their block. A house is
/// mirrored when its door is on the left (May's house). A ledge tile has its piece and turn.
struct MapFeature {
    FeatureKind kind;
    int x, y;
    bool mirrored = false;
    Dir facing = Dir::None;
    LedgeShape ledge = LedgeShape::Straight;
    bool operator==(const MapFeature&) const = default;
};

/// A building found by its whole block of metatiles, by row, top row first.
struct BuildingBlock {
    FeatureKind kind;
    int width, height;
    std::vector<int> cells;   // height x width; Any matches every metatile
    bool mirrored = false;
    int at(int i, int j) const { return cells[static_cast<size_t>(j) * width + i]; }
};

namespace features {
constexpr int PlainGrass = 0x001, Flowers = 0x004, Sign = 0x003;
/// Any metatile, in a building block.
constexpr int Any = -1;

/// The buildings find() looks for: Brendan's house, May's (its mirror image), Birch's lab,
/// the Pokémon Center, the Mart and Oldale's house.
std::span<const BuildingBlock> buildings();

bool is_building(FeatureKind kind);
/// The tiles a feature covers from its anchor: a building's block, else one tile.
std::pair<int, int> block_size(FeatureKind kind);

/// Tall/long grass (encounter tiles that aren't water or cave floor).
bool is_grass(const Data& d, int behavior);
bool is_tree_tile(const MapGrid& g, int x, int y);
bool is_flower_tile(const MapGrid& g, int x, int y);
bool is_sign_tile(const MapGrid& g, int x, int y);
bool is_plain_grass(const MapGrid& g, int x, int y);

/// All features in the map buffer (the map plus the 7-tile margin of connected maps) and,
/// outside it, in the border block the game draws there, out to `margin` tiles beyond the
/// buffer. Map coordinates.
std::vector<MapFeature> find(const MapGrid& g, int margin = 0);
}  // namespace features

}  // namespace emerald
