#pragma once

#include <cstdint>
#include <set>
#include <vector>

#include "map_grid.hpp"
#include "terrain.hpp"
#include "terrain_plan.hpp"

namespace gba3d {

/// Visual distance to land, in the widened grid's buffer coordinates. Samples
/// lie on tile boundaries so a one-tile channel has two distinct banks.
///
/// A gentle bank (a beach, a lawn) isn't drawn at the tile edge: like the game's
/// shore metatiles, its land reaches into the water tiles beside it and rounds
/// the staircase of tile corners into a curving coast. Its distance is signed,
/// negative on that land, so the water draws the ground there. A steep bank
/// (a cliff, a sea rock) stays at its tile edge or traced waterline, and so does shallow
/// water's.
struct Shoreline {
    static constexpr int Samples = 8;
    static constexpr int Reach = 3;   // tiles until fully deep
    static constexpr float Inland = 0.5f;   // how far below zero the signed distance goes, in tiles
    // A beach's drawn coast, in tiles: how far it reaches into the water tiles, how
    // round its outer corners are (on top of the reach) and how round its inner ones.
    static constexpr float Spread = 0.25f, Convex = 0.25f, Concave = 0.5f;
    // The coast of water in a cut bank (a pond, the sea along some lawns) is its tiles' edge: the
    // bank is drawn over the water from there. Only its inner corners are filled, so far.
    static constexpr float BankConcave = 0.25f;
    // Half the width of water kept along a channel one tile wide, banked on both sides.
    static constexpr float Channel = 0.4f;
    int width, height;
    // RG8: signed distance to the drawn coast for foam and land, effective depth for colour.
    std::vector<uint8_t> pixels;

    // Water the player wades through: how deep it looks, in tiles of distance to a bank,
    // and how fast the sea beside it deepens (tiles of depth per tile out).
    // Its edge is softened over ShallowSoften tiles so the tiles' corners don't show.
    static constexpr float ShallowDepth = 0.35f, ShallowSlope = 2.f, ShallowSoften = 0.25f;

    /// What the bridge decided of each cell's bank (terrain_plan.hpp).
    using Surface = emerald::ShoreSurface;
    using Cell = emerald::ShoreCell;

    Shoreline(const emerald::MapGrid& grid, const std::set<int>& surfable, const std::vector<Cell>& surfaces = {},
              const std::vector<emerald::Waterline>& lines = {}, bool beaches = true);
};

}  // namespace gba3d
