#include "doctest/doctest.h"

#include "game.hpp"
#include "ground_pieces.hpp"

using gba3d::ground_piece;
using P = gba3d::GroundPiece;

namespace {

/// The piece at a tile's quarter (0 nw, 1 ne, 2 sw, 3 se) in Slateport.
P slateport(int x, int y, int quarter) {
    const auto& heights = emerald::Game::find("BPEE")->heights;
    const int w = 80, h = 120; // quarters: the city is 40 x 60 tiles
    std::vector<int> cells(static_cast<size_t>(w) * h);
    for (int qy = 0; qy < h; qy++)
        for (int qx = 0; qx < w; qx++)
            cells[static_cast<size_t>(qy) * w + qx] = heights.ground_class_at("SLATEPORT_CITY", qx, qy).value_or(-1);
    return ground_piece(cells, w, h, 2 * x + quarter % 2, 2 * y + quarter / 2, heights.ground_classes);
}

} // namespace

TEST_CASE("Slateport's cobbles show the piece the game draws at an edge or a corner") {
    // the short street by the market's gate, and the avenue it runs into
    CHECK(slateport(17, 10, 0) == P::NorthWest); // 0x208
    CHECK(slateport(18, 10, 0) == P::North); // 0x209
    CHECK(slateport(18, 10, 2) == P::Middle);
    CHECK(slateport(19, 10, 1) == P::NorthEast); // 0x20a
    CHECK(slateport(17, 11, 0) == P::West); // 0x210
    CHECK(slateport(18, 11, 0) == P::Middle); // 0x211
    CHECK(slateport(19, 11, 3) == P::East); // 0x212
    CHECK(slateport(17, 13, 0) == P::InnerNorthWest); // 0x232
    CHECK(slateport(19, 13, 1) == P::InnerNorthEast); // 0x233
}

TEST_CASE("paving that goes on as another kind is a seam, not an edge") {
    CHECK(slateport(19, 39, 0) == P::Seam); // 0x277, with the quay (0x202) to its east
    CHECK(slateport(19, 39, 1) == P::Seam);
}

TEST_CASE("unknown centers and neighbors do not create paving edges") {
    const std::vector<emerald::GroundClass> classes{{"paving.cobbles", {}}, {"grass", {}}};
    CHECK(ground_piece({0, -1, 1}, 3, 1, 1, 0, classes) == P::Middle);
    CHECK(ground_piece({0}, 1, 1, 0, 0, classes) == P::Middle);
    CHECK(ground_piece({0, 0, -1}, 3, 1, 1, 0, classes) == P::Middle);
    CHECK(ground_piece({0, -1, 1}, 3, 1, 1, 0, classes) == P::Middle);
}

TEST_CASE("southern paving corners depend on the outside quarters, with seams before diagonal cuts") {
    const std::vector<emerald::GroundClass> classes{{"paving.cobbles", {}}, {"grass", {}}, {"paving.quay", {}}};
    // The central tile spans columns 2 and 3. Row two is just beyond its south edge.
    std::vector<int> cells(18, 0);
    auto piece = [&](int x) { return ground_piece(cells, 6, 3, x, 1, classes); };
    cells[12 + 1] = cells[12 + 4] = 1;
    CHECK(piece(2) == P::InnerSouthWest);
    CHECK(piece(3) == P::InnerSouthEast);
    cells[6 + 4] = 2;
    CHECK(piece(2) == P::Seam);
    CHECK(piece(3) == P::Seam);
    cells[12 + 2] = cells[12 + 3] = 1;
    CHECK(piece(2) == P::South);
    CHECK(piece(3) == P::South);
    cells[6 + 1] = cells[6 + 4] = 1;
    CHECK(piece(2) == P::SouthWest);
    CHECK(piece(3) == P::SouthEast);
}
