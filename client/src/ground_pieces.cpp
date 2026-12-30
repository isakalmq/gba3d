#include "ground_pieces.hpp"

#include <string_view>

namespace gba3d {

GroundPiece ground_piece(const std::vector<int>& cells, int w, int h, int qx, int qy,
                         const std::vector<emerald::GroundClass>& classes) {
    auto cell = [&](int x, int y) {
        return x < 0 || y < 0 || x >= w || y >= h ? -1 : cells[static_cast<size_t>(y) * w + x];
    };
    auto family = [&](int cls) {
        std::string_view name = classes[static_cast<size_t>(cls)].name;
        return name.substr(0, name.find('.'));
    };
    const int own = cell(qx, qy);
    if (own < 0) return GroundPiece::Middle;
    auto ends = [&](int x, int y) {
        const int other = cell(x, y);
        return other >= 0 && other != own && family(other) != family(own);
    };
    const bool west = qx % 2 == 0, north = qy % 2 == 0;
    // the nearest quarters of the tiles across the two sides this quarter lies at, and past its corner
    const int x = west ? qx - 1 : qx + 1, y = north ? qy - 1 : qy + 1;
    const bool side = ends(x, qy), end = ends(qx, y);
    using P = GroundPiece;
    if (side && end) return north ? (west ? P::NorthWest : P::NorthEast) : (west ? P::SouthWest : P::SouthEast);
    if (end) return north ? P::North : P::South;
    if (side) return west ? P::West : P::East;
    // before the inside corners: the game draws the seam all along the other paving
    const int next = qx - qx % 2 + 2, east = cell(next, qy);
    if (east >= 0 && east != own && !ends(next, qy)) return P::Seam;
    if (ends(x, y))
        return north ? (west ? P::InnerNorthWest : P::InnerNorthEast) : (west ? P::InnerSouthWest : P::InnerSouthEast);
    return P::Middle;
}

}  // namespace gba3d
