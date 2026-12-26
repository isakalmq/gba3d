// Everything the bridge knows about one tile of a map, for the debug mode's tile inspector and
// the map viewer: what the game's grid says (metatile, behaviour, collision, elevation), what
// the game's data files say about it (its tile class, the object it draws, its solved height,
// its ground), gathered in one place so both show the same facts.
#pragma once

#include <array>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "map_grid.hpp"
#include "objects.hpp"

namespace emerald {

class Game;

struct TileInfo {
    int x = 0, y = 0;            // map coordinates
    bool in_map = false;         // on the map itself, not in the margin past its edge
    bool in_buffer = false;      // the game's map buffer holds it (else the layout's border block)
    int metatile = -1;           // the metatile drawn there
    std::string tileset;         // the tileset it comes from (its symbol), if known
    int behavior = 0;
    std::string behavior_name;   // MB_...
    std::string tile_class;      // its class in tiles_<game>.json, "" for none
    int collision = 0, elevation = 0;
    /// What the game's data and our tables mark it as: surfable, encounter, reflective,
    /// grass_tuft, water_ledge, bank_lip, ledge_corner.
    std::vector<std::string> marks;
    /// The solved height (heights_<game>.json), its terrain style and what the cliff
    /// footprint makes of it; nothing for a map without heights.
    std::optional<int> height;
    std::string style, surface;
    /// The ground class of each quarter: north-west, north-east, south-west, south-east.
    std::array<std::string, 4> ground;
    int rock = 0;                    // RockBits
    std::optional<int> deck_height;  // a bridge's deck over it
    /// The object it is part of (objects.hpp), as found on the grid; empty if none.
    std::optional<ObjectInstance> object;

    /// The facts as (label, value) lines, in the order the inspector lists them.
    std::vector<std::pair<std::string, std::string>> lines() const;
    /// All of it on one line, for a bug report or an override file.
    std::string one_line(const std::string& map) const;
};

/// Tile (x, y) of `grid` (map coordinates), which holds map `map` (its name in the game's
/// data). `objects` is what ObjectMap::find gave for the grid (finding them is the slow part,
/// so a caller keeps them while the grid stays the same).
TileInfo describe_tile(const MapGrid& grid, const Game& game, const std::string& map, int x, int y,
                       const std::vector<ObjectInstance>& objects);

}  // namespace emerald
