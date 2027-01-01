#include "ledges.hpp"

#include <algorithm>
#include <map>
#include <optional>
#include <string>

#include "cells.hpp"
#include "objects.hpp"
#include "game.hpp"

namespace emerald::ledges {

namespace {
struct Piece {
    LedgeShape shape;
    Dir f;
};
using Pieces = std::map<std::pair<int, int>, Piece>;   // by (bx, by)

/// True if the ridge leaving (bx, by) at `port`, dropping `drop`, carries on into the
/// neighbour there. A neighbouring run offers both of its side ports until its own shape is
/// known.
bool joins(const Pieces& pieces, int bx, int by, Dir port, Dir drop) {
    auto [dx, dy] = dir_vec(port);
    auto it = pieces.find({bx + dx, by + dy});
    if (it == pieces.end()) return false;
    for (auto [np, ndrop] : ports(it->second.shape, it->second.f))
        if (np == opposite(port) && ndrop == drop) return true;
    return false;
}
}  // namespace

Dir ccw(Dir d) {
    switch (d) {
        case Dir::South: return Dir::East;
        case Dir::East: return Dir::North;
        case Dir::North: return Dir::West;
        case Dir::West: return Dir::South;
        default: return Dir::None;
    }
}

std::vector<Port> ports(LedgeShape shape, Dir f) {
    switch (shape) {
        case LedgeShape::Straight: return {{ccw(f), f}, {cw(f), f}};
        case LedgeShape::EndLeft: return {{ccw(f), f}};
        case LedgeShape::EndRight: return {{cw(f), f}};
        case LedgeShape::OuterCorner: return {{opposite(ccw(f)), f}, {opposite(f), ccw(f)}};
        case LedgeShape::InnerCorner: return {{ccw(f), f}, {f, ccw(f)}};
        default: return {};
    }
}

std::pair<int, int> to_foot(LedgeShape shape, Dir f) {
    auto [x, y] = dir_vec(f);
    if (shape == LedgeShape::OuterCorner || shape == LedgeShape::InnerCorner) {
        const auto [dx, dy] = dir_vec(ccw(f));
        x += dx, y += dy;
    }
    return {x, y};
}

namespace {

/// What tiles_<game>.json says: of the behaviors, runs (shape settled later) and outside
/// corners; of the metatiles, inside corners.
Pieces named_pieces(const MapGrid& g) {
    const Tiles& tiles = Game::of(*g.data).tiles;
    const std::string primary = g.data->tileset_name(g.primary_tileset);
    const std::string secondary = g.data->tileset_name(g.secondary_tileset);
    Pieces pieces;
    Cells{g.width, g.height}.each([&](int bx, int by) {
        if (!g.defined(bx, by)) return;
        const int beh = g.behavior_at(bx, by);
        const TileClass cls = tiles.of_behavior(beh);
        if (cls == TileClass::Ledge) pieces[{bx, by}] = {LedgeShape::Straight, tiles.ledge_facing(beh)};
        else if (cls == TileClass::LedgeCorner) pieces[{bx, by}] = {LedgeShape::OuterCorner, tiles.ledge_facing(beh)};
        else if (Dir turn = tiles.ledge_corner(g.metatile(bx, by), primary, secondary); turn != Dir::None)
            pieces[{bx, by}] = {LedgeShape::InnerCorner, turn};
    });
    return pieces;
}

/// The corner that two ridges running into a tile make, each from its port: none unless they turn.
std::optional<Piece> corner_between(Port a, Port b) {
    const auto [p1, d1] = a;
    const auto [p2, d2] = b;
    if (p2 == p1 || p2 == opposite(p1)) return std::nullopt;
    if (d1 == p2 && d2 == p1)   // the low ground is between the ports
        return Piece{LedgeShape::InnerCorner, ccw(p1) == p2 ? p1 : p2};
    const Dir o1 = opposite(p1), o2 = opposite(p2);
    if (d1 == o2 && d2 == o1)   // the high ground is between them
        return Piece{LedgeShape::OuterCorner, ccw(o1) == o2 ? o1 : o2};
    return std::nullopt;
}

/// The ridges that run into a tile from its neighbours.
std::vector<Port> incoming(const Pieces& pieces, int bx, int by) {
    std::vector<Port> out;
    for (Dir p : {Dir::South, Dir::North, Dir::West, Dir::East}) {
        const auto [dx, dy] = dir_vec(p);
        const auto n = pieces.find({bx + dx, by + dy});
        if (n == pieces.end()) continue;
        for (auto [port, drop] : ports(n->second.shape, n->second.f))
            if (port == opposite(p)) out.push_back({p, drop});
    }
    return out;
}

/// Corners the tables don't name: a blocked tile two ridges run into at a right angle.
Pieces inferred_corners(const MapGrid& g, const Pieces& pieces) {
    const ObjectMap& objects = Game::of(*g.data).objects;
    Pieces out;
    Cells{g.width, g.height}.each([&](int bx, int by) {
        if (pieces.contains({bx, by}) || !g.defined(bx, by) || g.collision(bx, by) == 0) return;
        if (const std::string* t = objects.part(g, bx, by); t && *t == "tree") return;
        const auto ridges = incoming(pieces, bx, by);
        if (ridges.size() != 2) return;
        if (const auto corner = corner_between(ridges[0], ridges[1])) out[{bx, by}] = *corner;
    });
    return out;
}

/// A piece's shape, a run's by which of its two ports carry on into a neighbour.
LedgeShape settled_shape(const Pieces& pieces, int bx, int by, const Piece& piece) {
    if (piece.shape != LedgeShape::Straight) return piece.shape;
    const bool left = joins(pieces, bx, by, ccw(piece.f), piece.f);
    const bool right = joins(pieces, bx, by, cw(piece.f), piece.f);
    if (left) return right ? LedgeShape::Straight : LedgeShape::EndLeft;
    return right ? LedgeShape::EndRight : LedgeShape::Single;
}

}  // namespace

std::vector<MapFeature> find(const MapGrid& g) {
    Pieces pieces = named_pieces(g);
    pieces.merge(inferred_corners(g, pieces));
    std::vector<MapFeature> out;
    for (const auto& [pos, piece] : pieces) {
        const auto [bx, by] = pos;
        out.push_back(
            {FeatureKind::Ledge, bx - g.offset, by - g.offset, piece.f, settled_shape(pieces, bx, by, piece)});
    }
    std::sort(out.begin(), out.end(),
              [](const MapFeature& a, const MapFeature& b) { return a.y != b.y ? a.y < b.y : a.x < b.x; });
    return out;
}

}  // namespace emerald::ledges
