// Which piece of a paving a quarter tile shows. Along the edges of some pavings the game lays the
// stones differently: Slateport's cobbles have a row of upright stones along the lawn and a big one in
// each inside corner. The pieces are drawn in the ground's atlas by tools/cobble_pieces.py, in this order.
#pragma once

#include <vector>

#include "heights.hpp"

namespace gba3d {

enum class GroundPiece {
    Middle,
    North,
    South,
    West,
    East,
    NorthWest,
    NorthEast,
    SouthWest,
    SouthEast,
    // only the ground diagonally past the corner is another
    InnerNorthWest,
    InnerNorthEast,
    InnerSouthWest,
    InnerSouthEast,
    // another paving goes on to the east
    Seam,
};

/// Stored in the colour texture's alpha: this plus the piece, in place of GroundLook::Pattern
/// (PIECES in ground.gdshaderinc).
constexpr int FirstGroundPiece = 32;

/// The piece at quarter (qx, qy) of `cells`, a w x h grid (row-major) of ground classes (-1: none), by the
/// tiles around its tile. Another class of its family (the name before the dot) is no edge, nor is unknown ground.
GroundPiece ground_piece(const std::vector<int>& cells, int w, int h, int qx, int qy,
                         const std::vector<emerald::GroundClass>& classes);

}  // namespace gba3d
