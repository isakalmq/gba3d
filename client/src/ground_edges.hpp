// The lines between two kinds of ground as the game's artwork draws them: a path's edge and
// its rounded corners, sand running out into the grass. The ground's classes come per quarter
// tile (heights.hpp), which the terrain blends over half a tile; where a class has an edge
// against its neighbour (GroundLook::edges) the shader (ground.gdshaderinc) draws a crisp line
// with a rim instead, from the texture made here.
//
// Every pixel of the ground gets a class: its tile's outline (Heights::outline_at) where the
// artwork has one, else its quarter's. Those are softened just enough to lose the pixels'
// steps, and what is left is, per texel, which two classes meet there and how much of it is
// the first one's: the line runs where that is a half.
#pragma once

#include <cstdint>
#include <functional>
#include <vector>

#include "heights.hpp"

namespace gba3d {

struct GroundEdges {
    static constexpr int Samples = 8;   // texels a tile's side
    /// The fourth byte: no line here, draw the blended ground; or two grounds that meet near
    /// a line without one of their own. Anything between is 1 + an index into `edges`.
    static constexpr uint8_t Blended = 0, Plain = 255;

    int width = 0, height = 0;   // in texels
    /// RGBA per texel: the class with the line along it, the other one, the first one's
    /// share (0-255), and which line. Away from a line the two classes are the same.
    std::vector<uint8_t> texels;
};

/// All the lines the looks have, in the order GroundEdges numbers them.
std::vector<emerald::GroundEdge> ground_edge_looks(const std::vector<emerald::GroundLook>& looks);

/// What the shader draws the lines with: RGBA, four rows of `width` texels. A texel per class
/// in the first two (colour with pattern index, then meadow, sand, litter and stones) and per
/// line in the others (its rim, its band: factors, each to be divided by its alpha).
std::vector<uint8_t> ground_palette(const std::vector<emerald::GroundLook>& looks,
                                    const std::function<emerald::Colour(int)>& colour, int& width);

/// The edges of `width` x `height` tiles. `quarters`: the class of each quarter tile (-1:
/// none), row-major. `outline(x, y)`: a tile's outline or nullptr. `levels`: each tile's
/// height: ground on another level has no part in a line.
GroundEdges ground_edges(int width, int height, const std::vector<int>& quarters, const std::vector<float>& levels,
                         const std::function<const emerald::GroundOutline*(int, int)>& outline,
                         const std::vector<emerald::GroundLook>& looks);

}  // namespace gba3d
