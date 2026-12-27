// The shared height at a grid intersection, before shaping the cliff faces.
#pragma once

#include <algorithm>
#include <array>
#include <utility>
#include <vector>
#include <optional>

#include "terrain.hpp"
#include "terrain_lips.hpp"

namespace emerald {

/// Whether a wall north of a grid intersection ends there, at a lip.
inline bool wall_ends_at(const TerrainInput& in, int cx, int cy) {
    return wall_ends_at_lip(in, cx - 1, cy) || wall_ends_at_lip(in, cx, cy);
}

/// Whether level land meets water in a cut bank at a grid intersection. The bank is drawn over the water from
/// the tiles' edges, so the land and the rock behind it stand there: they neither sink nor draw back.
template <class Tiles>
bool at_cut_bank(const Tiles& tiles, float level) {
    bool land = false, cut = false;
    for (const TerrainTile* t : tiles) {
        land |= t->surface == TerrainTile::Surface::Floor && t->height == level;
        cut |= t->cut_bank && t->height == level;
    }
    return land && cut;
}

/// Whether the outline of a cliff's far side runs through a grid intersection from one corner tile to
/// the next, a tier up. The game draws it as one line, so the cliff is as high there as the lower tier's top.
inline bool between_far_corners(const std::array<const TerrainTile*, 4>& tiles) {
    using Surface = TerrainTile::Surface;
    auto corner = [&](int i) { return tiles[i]->role == SurfaceRole::Corner && tiles[i]->surface == Surface::Slope; };
    for (int i : {0, 1}) {   // the ground beyond is to the north, the cliff opposite
        const auto &beyond = *tiles[i], &cliff = *tiles[i ^ 3];
        if (beyond.surface == Surface::Floor && cliff.surface == Surface::Slope && cliff.height > beyond.height &&
            corner(i ^ 1) && corner(i ^ 2))
            return true;
    }
    return false;
}

inline float terrain_corner(const TerrainInput& in, int cx, int cy, bool& submerged) {
    using Surface = TerrainTile::Surface;
    // Row-major, so flipping bit 0 crosses the column and bit 1 the row.
    const std::array tiles{&in.at(cx - 1, cy - 1), &in.at(cx, cy - 1), &in.at(cx - 1, cy), &in.at(cx, cy)};
    std::optional<float> high, wet_base;
    bool dry_coast = false;
    int path = -1;
    std::optional<float> boulder;
    // A wall that ends at a lip runs on below it. Drawn up to the lip, its last tile would fold.
    const bool wall_ends = wall_ends_at(in, cx, cy);
    bool interior = !wall_ends, mapped = false;
    std::optional<float> floor;
    for (int i = 0; i < 4; ++i) {
        const auto& t = *tiles[i];
        if (i >= 2 && wall_ends) continue;
        // The quarter touching this node is opposite the tile's
        // quadrant. A beach or raised lip reaches the local sea at its outer edge.
        const bool bank = t.surface == Surface::Bank;
        if (bank && ((t.sand & (1u << (3 - i))) || (t.role == SurfaceRole::Lip && t.height > t.foot))) {
            for (int step : {1, 2}) {
                const auto& n = *tiles[i ^ step];
                if (n.is_water() && n.height == t.foot) return n.height;
            }
        }
        if (t.surface == Surface::Boulder) boulder = t.height;
        interior &= (t.surface == Surface::Floor || t.surface == Surface::Slope) && !t.pinned;
        mapped |= t.role != SurfaceRole::Ground;
        if (t.surface == Surface::Floor && !t.pinned) floor = std::max(floor.value_or(t.height), t.height);
        if (bank && t.waterline()) wet_base = t.foot;
        else if (t.surface != Surface::None) {
            // An offshore peak is shaped separately. Its outline meets
            // the next bank at the waterline.
            float edge = t.sea_rock() && !t.walkable() ? t.foot : t.height;
            if (!high || *high < edge) high = edge;
            if (bank) dry_coast = true;
            if (t.surface == Surface::Floor) path = i;
        }
    }

    // Only the wet tile has water underneath. Sinking a shared beach
    // corner exposes the vertical side of the water box on the dry tile.
    // Rock away from the water stands clear of it, and so does rock at a drop: the water would run off.
    if (wet_base && (!high || *high <= *wet_base)) {
        bool water = false, drop = false;
        for (const auto* t : tiles) {
            if (t->is_water() || t->sea_rock()) water |= (t->is_water() ? t->height : t->foot) >= *wet_base;
            else if (t->surface != Surface::None) drop |= t->ground_level() < *wet_base;
        }
        submerged = !dry_coast && water && !drop && !at_cut_bank(tiles, *wet_base);
        return *wet_base;
    }

    // A peak adds relief to the floor, even when its footprint crosses a drop.
    if (boulder) return *boulder;
    // Level ground constrains a shared corner more strongly than a
    // blocked lip. Between floors, a receding ridge has no visible face
    // in the source artwork. Centre it between its four height samples.
    if (interior && mapped) {
        if (floor && !between_far_corners(tiles)) return *floor;
        float north = (tiles[0]->height + tiles[1]->height) * 0.5f;
        float south = (tiles[2]->height + tiles[3]->height) * 0.5f;
        if (south > north) return (north + south) * 0.5f;
    }

    // A diagonal cliff has two faces between the low path and a blocked
    // high lip. Raising their shared tip would expose two vertical triangles
    // against the path. Let the lip share the slope instead.
    if (path >= 0 && high && tiles[path]->height < *high) {
        float low = tiles[path]->height;
        auto face = [&](int offset, float height) {
            const auto& t = *tiles[path ^ offset];
            return t.surface == Surface::Slope && !t.pinned && t.height == height;
        };
        if (face(1, low) && face(2, low) && face(3, *high)) return low;
    }
    return high.value_or(0.f);
}

// Each grid intersection has one height and one downhill tangent shared
// by every adjoining face. The tangent is zero at real landings and rims.
class TerrainCorners {
    struct Node {
        float height, slope = 0;
        bool submerged = false;
        bool bare = false;  // submerged, and no artwork around it draws water: only bare stone
        float wall_ends = 0;  // 1 where the wall north of it ends at a lip
    };
    size_t stride_;
    std::vector<Node> nodes_;

    // Coastal face tiles store the foot of the cliff. Inside a narrow
    // spur all four samples can be feet. Carry the nearest crest through
    // fully enclosed intersections before computing the slope tangents.
    void extend_crests(const TerrainInput& in) {
        std::vector<size_t> queue;
        std::vector<std::optional<float>> bases(nodes_.size());
        using Surface = TerrainTile::Surface;
        for (int y = 1; y < in.height; ++y)
            for (int x = 1; x < in.width; ++x) {
                const auto& t = in.at(x, y);
                if (t.surface != Surface::Bank) continue;
                const std::array cells{&t, &in.at(x - 1, y), &in.at(x, y - 1), &in.at(x - 1, y - 1)};
                bool enclosed = true, summit = true;
                for (const auto* a : cells) {
                    enclosed &= a->surface == Surface::Bank && a->foot == t.foot && a->style == t.style && !a->pinned;
                    summit &= a->meets == TerrainTile::Foot::Water && a->role == SurfaceRole::Corner;
                }
                if (!enclosed) continue;
                size_t k = y * stride_ + x;
                bases[k] = t.foot;
                // Where all four corners depict rock over water, the
                // enclosed summit rises one sea-rock tier above its foot.
                if (summit && nodes_[k].height == *bases[k]) {
                    nodes_[k].height += 1;
                    nodes_[k].submerged = false;
                }
                if (nodes_[k].height > *bases[k]) queue.push_back(k);
            }
        for (size_t head = 0; head < queue.size(); ++head) {
            size_t k = queue[head];
            for (size_t n : {k - 1, k + 1, k - stride_, k + stride_}) {
                if (bases[n] != bases[k] || nodes_[n].height != *bases[k]) continue;
                nodes_[n].height = nodes_[k].height;
                nodes_[n].submerged = false;
                queue.push_back(n);
            }
        }
    }

public:
    template <class Join>
    TerrainCorners(const TerrainInput& in, Join join) : stride_(in.width + 1) {
        nodes_.reserve(stride_ * (in.height + 1));
        for (int y = 0; y <= in.height; ++y)
            for (int x = 0; x <= in.width; ++x) {
                auto& node = nodes_.emplace_back();
                node.height = terrain_corner(in, x, y, node.submerged);
                node.wall_ends = wall_ends_at(in, x, y);
                node.bare = node.submerged;
                for (int i : {0, 1, 2, 3}) {
                    const auto& t = in.at(x - i % 2, y - i / 2);
                    node.bare &= t.surface != TerrainTile::Surface::Bank || t.meets != TerrainTile::Foot::Water;
                }
            }
        extend_crests(in);
        for (int y = 1; y < in.height; ++y)
            for (int x = 0; x <= in.width; ++x) {
                auto& node = nodes_[y * stride_ + x];
                float north = at(x, y - 1).height - node.height;
                float south = node.height - at(x, y + 1).height;
                if (north <= 0 || south <= 0) continue;
                if ((x > 0 && join(x - 1, y)) || (x < in.width && join(x, y))) node.slope = -std::min(north, south);
            }
    }

    const Node& at(int x, int y) const { return nodes_[y * stride_ + x]; }

    // Cubic Hermite height and derivative down one side of the tile.
    // The smaller adjacent drop limits the tangent to prevent overshoot.
    std::pair<float, float> column(int x, int y, float v, float eased, float derivative) const {
        const auto& start = at(x, y);
        float top = start.height, m = start.slope;
        const auto& end = at(x, y + 1);
        float bottom = end.height, n = end.slope;
        float drop = bottom - top;
        // A steep receding face folds over itself in the elevated view.
        // Keep its middle linear and ease only the ends so the relief
        // has the same zero gradient on both sides of the join.
        if (drop > 0) {
            constexpr float ramp = 0.125f;
            float t = std::min(v, 1 - v);
            float slope = std::min(t / ramp, 1.f);
            float rise = slope * (t - 0.5f * ramp * slope) / (1 - ramp);
            return {top + drop * (v < 0.5f ? rise : 1 - rise), drop * slope / (1 - ramp)};
        }
        if (m == 0 && n == 0) return {top + drop * eased, drop * derivative};
        float q = 3 * drop - 2 * m - n, r = m + n - 2 * drop;
        return {top + v * (m + v * (q + v * r)), m + v * (2 * q + 3 * v * r)};
    }
};

} // namespace emerald
