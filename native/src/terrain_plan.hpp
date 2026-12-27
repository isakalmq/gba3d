// Which surface each tile of a map has, for the terrain mesh (terrain.hpp) and the water around
// it: level floor, shaped ground, a bank and what it meets at its foot, rock in the sea, water.
// Every stage after this reads the answer from TerrainTile and ShoreCell, so what counts as a
// wet bank, say, is decided here alone.
//
// The input is what the game and its solved heights say of each tile, as plain values: it needs
// no ROM, grid or files, so the tests write small maps by hand.
#pragma once

#include <cstdint>
#include <optional>
#include <vector>

#include "heights.hpp"
#include "objects.hpp"
#include "terrain.hpp"

namespace emerald {

/// World units per half-step of solved height: a cliff is a tile tall.
constexpr float HalfStep = 0.5f;

/// What is known of a tile before its surface is decided. Heights are in world units.
struct TerrainFacts {
    /// Absent: nothing is drawn there. Border: the border block, past the map buffer. Map: a
    /// tile of the buffer, the only ones with cliffs, objects and banks.
    enum class Source : uint8_t { Absent, Border, Map };
    Source source = Source::Absent;
    float height = 0;
    int style = 0;
    Colour top;
    bool blocked = false;    // nobody can walk there
    bool water = false;      // by its behavior, the game's surfable water
    bool shallow = false;    // water the player wades through
    bool cut_bank = false;   // water drawn with the cut bank of the level land beside it
    bool bank_lip = false;   // level land drawn with a cut bank's lip along its north edge
    bool waterfall = false;
    std::optional<ObjectType::Ground> object;  // the ground an object on it asks for
    bool ledge = false;
    /// The way from a ledge to the tile it drops to: a step each way for a corner.
    int drops_x = 0, drops_y = 0;
    bool raised = false;                 // the object is stood on above the ground (stairs)
    Opening opening = Opening::None;     // cut into the cliff face here
    /// The level of the water below a bridge. A cliff that meets the bridge on both sides runs
    /// on under it instead.
    std::optional<float> under_bridge;
    std::optional<float> coast;          // a coastal wall's foot
    bool coast_wet = false;              // its artwork has water at the foot
    std::optional<float> sea_rock;       // the level of the water around a rock in the sea
    uint8_t rock_edges = 0;              // the sides where that rock meets another (RockBits)
    SurfaceRole role = SurfaceRole::Unknown;
    int ground[4] = {-1, -1, -1, -1};    // ground class per quarter, NW NE SW SE; -1 unknown
};

struct TerrainMap {
    int width = 0, height = 0;
    std::vector<TerrainFacts> tiles;  // row-major
    /// The 2x2 (or larger) footprints of boulders on dry ground.
    struct Boulder {
        int x = 0, y = 0, width = 0, height = 0;
    };
    std::vector<Boulder> boulders;
    /// What the quarters' classes are and how they look, by index. Empty without ground classes.
    std::vector<GroundClass> ground_classes;
    std::vector<GroundLook> ground_looks;

    const TerrainFacts& at(int x, int y) const;  // an absent tile outside
};

/// How water beside a tile meets it.
enum class ShoreSurface : uint8_t {
    Default,  // by its behavior: surfable water, or else a gentle bank
    Water,    // water whatever its behavior
    Cliff,    // a steep bank at the tile's edge, which the terrain's mesh bends and traces
    Outcrop,  // rock in the water: its traced waterline is the coast
    Edge,     // a gentle bank that stays at the tile's edge (ground drawn as water, a puddle)
    Beach = 16,  // a cliff with sand at its foot, plus the sandy quarters' bits (NW NE SW SE)
};

struct ShoreCell {
    ShoreSurface surface = ShoreSurface::Default;
    bool shallow = false;  // the water there is shallow, also under a rock covering part of it
    bool banked = false;   // water in a cut bank (a pond, some of the sea): the bank starts at the tile's edge
    bool operator==(const ShoreCell&) const = default;
};

/// The bank of a cliff with sand in `quarters` of its foot.
constexpr ShoreSurface rock_bank(uint8_t quarters) {
    return quarters ? static_cast<ShoreSurface>(static_cast<uint8_t>(ShoreSurface::Beach) | quarters)
                    : ShoreSurface::Cliff;
}

struct TerrainPlan {
    std::vector<TerrainTile> tiles;  // row-major, as the map's
    std::vector<ShoreCell> shore;
    /// Every quarter tile's ground class with the unknown ones filled in (2 * width by
    /// 2 * height, row-major). Empty without ground classes.
    std::vector<int> ground;
};

TerrainPlan classify_terrain(const TerrainMap& map);

/// The ground the water draws where a gentle coast reaches over it: the plan's, with the land
/// around carried out over water and bare rock. Empty when the map shows no land.
std::vector<int> shore_ground(const TerrainMap& map, const TerrainPlan& plan);

/// The level of the water plane drawn in a tile. The land beside water has one too: its rounded
/// corners draw back inside the tile, and the water or the beach carries on underneath.
std::optional<float> water_plane(const TerrainTile& t);

}  // namespace emerald
