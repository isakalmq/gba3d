#include "ledges.hpp"

#include <algorithm>
#include <map>
#include <string>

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

std::vector<MapFeature> find(const MapGrid& g) {
    const Tiles& tiles = Game::of(*g.data).tiles;
    const std::string primary = g.data->tileset_name(g.primary_tileset);
    const std::string secondary = g.data->tileset_name(g.secondary_tileset);

    // 1. what tiles_<game>.json says: of the behaviors, runs (shape settled below) and outside
    // corners; of the metatiles, inside corners
    Pieces pieces;
    for (int by = 0; by < g.height; by++)
        for (int bx = 0; bx < g.width; bx++) {
            if (!g.defined(bx, by)) continue;
            int beh = g.behavior_at(bx, by);
            TileClass cls = tiles.of_behavior(beh);
            if (cls == TileClass::Ledge) pieces[{bx, by}] = {LedgeShape::Straight, tiles.ledge_facing(beh)};
            else if (cls == TileClass::LedgeCorner)
                pieces[{bx, by}] = {LedgeShape::OuterCorner, tiles.ledge_facing(beh)};
            else if (Dir turn = tiles.ledge_corner(g.metatile(bx, by), primary, secondary); turn != Dir::None)
                pieces[{bx, by}] = {LedgeShape::InnerCorner, turn};
        }

    // 2. corners the tables don't name: a blocked tile two ridges run into at a right angle
    Pieces inferred;
    const ObjectMap& objects = Game::of(*g.data).objects;
    for (int by = 0; by < g.height; by++)
        for (int bx = 0; bx < g.width; bx++) {
            if (pieces.contains({bx, by}) || !g.defined(bx, by) || g.collision(bx, by) == 0) continue;
            if (const std::string* t = objects.part(g, bx, by); t && *t == "tree") continue;
            std::vector<Port> incoming;
            for (Dir p : {Dir::South, Dir::North, Dir::West, Dir::East}) {
                auto [dx, dy] = dir_vec(p);
                auto n = pieces.find({bx + dx, by + dy});
                if (n == pieces.end()) continue;
                for (auto [np, ndrop] : ports(n->second.shape, n->second.f))
                    if (np == opposite(p)) incoming.push_back({p, ndrop});
            }
            if (incoming.size() != 2) continue;
            auto [p1, d1] = incoming[0];
            auto [p2, d2] = incoming[1];
            if (p2 == p1 || p2 == opposite(p1)) continue;   // not a turn
            if (d1 == p2 && d2 == p1)                       // the low ground is between the ports
                inferred[{bx, by}] = {LedgeShape::InnerCorner, ccw(p1) == p2 ? p1 : p2};
            else if (d1 == opposite(p2) && d2 == opposite(p1)) {   // the high ground is between them
                Dir o1 = opposite(p1), o2 = opposite(p2);
                inferred[{bx, by}] = {LedgeShape::OuterCorner, ccw(o1) == o2 ? o1 : o2};
            }
        }
    for (auto& [k, v] : inferred) pieces[k] = v;

    // 3. a run's shape: which of its two ports carry on into a neighbour
    std::vector<MapFeature> out;
    for (auto& [pos, piece] : pieces) {
        auto [bx, by] = pos;
        LedgeShape shape = piece.shape;
        Dir f = piece.f;
        if (shape == LedgeShape::Straight) {
            bool left = joins(pieces, bx, by, ccw(f), f), right = joins(pieces, bx, by, cw(f), f);
            shape = left && right ? LedgeShape::Straight
                    : left        ? LedgeShape::EndLeft
                    : right       ? LedgeShape::EndRight
                                  : LedgeShape::Single;
        }
        out.push_back({FeatureKind::Ledge, bx - g.offset, by - g.offset, f, shape});
    }
    std::sort(out.begin(), out.end(),
              [](const MapFeature& a, const MapFeature& b) { return a.y != b.y ? a.y < b.y : a.x < b.x; });
    return out;
}

}  // namespace emerald::ledges
