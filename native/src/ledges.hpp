// Ledges (one-way ridges) as a 3D view needs them: for each ledge tile, which way it drops
// and which piece of the ridge it is (a straight run, an end, a corner).
//
// The game itself only knows behaviors: a tile you can jump over in one direction
// (Emerald's MB_JUMP_SOUTH, ...), and the outside corners of a ledge (MB_JUMP_SOUTHEAST,
// ...), which look like ledges but can't be jumped; the game's tiles_<game>.json says which
// behaviors are which (TileClass::Ledge, LedgeCorner). Inside corners, where a ridge turns
// back on the high side, are plain blocked tiles (Route 101's 0x06E). Their shape is read
// from the two ridges that meet there. Where only one does, because the ledge runs on into a
// cliff (Lilycove City), the metatile says it: tiles_<game>.json's ledge_corners.
//
// On the GBA the ridge runs through a ledge tile on the side it drops to (the lower half of
// a south ledge), with the high ground behind it. Each piece's ridge reaches its tile's edge
// at "ports" where it carries on into the next tile; two tiles join when they offer each
// other a port and drop the same way there.
#pragma once

#include <utility>
#include <vector>

#include "map_features.hpp"

namespace emerald::ledges {

/// A quarter turn counter-clockwise on the map as seen from above with north up (south,
/// east, north, west).
Dir ccw(Dir d);
inline Dir cw(Dir d) { return ccw(ccw(ccw(d))); }
inline Dir opposite(Dir d) { return ccw(ccw(d)); }

/// A port of a piece: where its ridge leaves the tile, and which way the ridge drops there.
struct Port {
    Dir port = Dir::None, drop = Dir::None;
};

/// The ports of a piece. `f` is the piece's turn: a straight run's drop, and for corners the
/// drop such that the low side lies between it and its ccw.
/// Straight: ports ccw(f) and cw(f), both dropping f. Outer corner (f = south is the
/// south-east corner of the high ground): ports west (dropping south) and north (dropping
/// east). Inner corner (f = south: the low ground's north-west corner): ports east (dropping
/// south) and south (dropping east).
std::vector<Port> ports(LedgeShape shape, Dir f);

/// The way from a piece's tile to the low ground at its foot: a tile the way a run drops, one
/// each way diagonally from a corner.
std::pair<int, int> to_foot(LedgeShape shape, Dir f);

/// Every ledge tile in the map buffer, in map coordinates, with its shape and facing.
std::vector<MapFeature> find(const MapGrid& g);

}  // namespace emerald::ledges
