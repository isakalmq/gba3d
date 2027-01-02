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

/// What the four tiles round a grid intersection say of its height.
class CornerTiles {
    using Surface = TerrainTile::Surface;
    // Row-major, so flipping bit 0 crosses the column and bit 1 the row.
    std::array<const TerrainTile*, 4> tiles_;
    // A wall that ends at a lip runs on below it. Drawn up to the lip, its last tile would fold.
    bool wall_ends_;
    std::optional<float> high_, wet_base_, boulder_, floor_;
    bool dry_coast_ = false, interior_ = true, mapped_ = false;
    int path_ = -1;

    /// The local sea, where a beach or raised lip reaches it at its outer edge. The quarter of tile i
    /// touching this node is opposite the tile's quadrant.
    std::optional<float> sea_beside(int i) const {
        const auto& t = *tiles_[i];
        if (t.surface != Surface::Bank) return std::nullopt;
        if (!(t.sand & (1u << (3 - i))) && !(t.role == SurfaceRole::Lip && t.height > t.foot)) return std::nullopt;
        for (int step : {1, 2})
            if (const auto& n = *tiles_[i ^ step]; n.is_water() && n.height == t.foot) return n.height;
        return std::nullopt;
    }

    /// Whether the ground a step drops to runs on here, past the tile beside the step, open or as the
    /// foot of a cliff: a cliff that the step carries on stands on that ground too.
    bool at_step_foot(int i) const {
        const auto& t = *tiles_[i];
        auto foot = [&](int across) {
            const auto& n = *tiles_[i ^ across];
            const bool ground = n.surface == Surface::Floor || n.role == SurfaceRole::Face;
            return ground && !n.step && n.height == t.foot;
        };
        return t.step && foot(3) && (foot(1) || foot(2));
    }

    void add(int i) {
        const auto& t = *tiles_[i];
        const bool level = t.surface == Surface::Floor, bank = t.surface == Surface::Bank;
        if (t.surface == Surface::Boulder) boulder_ = t.height;
        interior_ &= (level || t.surface == Surface::Slope) && !t.pinned;
        mapped_ |= t.role != SurfaceRole::Ground;
        if (level && !t.pinned) floor_ = std::max(floor_.value_or(t.height), t.height);
        if (bank && t.waterline()) wet_base_ = t.foot;
        else if (t.surface != Surface::None) {
            // An offshore peak is shaped separately. Its outline meets
            // the next bank at the waterline.
            const float edge = (t.sea_rock() && !t.walkable()) || at_step_foot(i) ? t.foot : t.height;
            high_ = std::max(high_.value_or(edge), edge);
            dry_coast_ |= bank;
            if (level) path_ = i;
        }
    }

    /// Only the wet tile has water underneath. Sinking a shared beach
    /// corner exposes the vertical side of the water box on the dry tile.
    /// Rock away from the water stands clear of it, and so does rock at a drop: the water would run off.
    bool sinks() const {
        bool water = false, drop = false;
        for (const auto* t : tiles_) {
            if (t->is_water() || t->sea_rock()) water |= (t->is_water() ? t->height : t->foot) >= *wet_base_;
            else if (t->surface != Surface::None) drop |= t->ground_level() < *wet_base_;
        }
        return !dry_coast_ && water && !drop && !at_cut_bank(tiles_, *wet_base_);
    }

    /// Level ground constrains a shared corner more strongly than a
    /// blocked lip. Between floors, a receding ridge has no visible face
    /// in the source artwork. Centre it between its four height samples.
    std::optional<float> inside() const {
        if (!interior_ || wall_ends_ || !mapped_) return std::nullopt;
        if (floor_ && !between_far_corners(tiles_)) return floor_;
        const float north = (tiles_[0]->height + tiles_[1]->height) * 0.5f;
        const float south = (tiles_[2]->height + tiles_[3]->height) * 0.5f;
        return south > north ? std::optional((north + south) * 0.5f) : std::nullopt;
    }

    /// A diagonal cliff has two faces between the low path and a blocked
    /// high lip. Raising their shared tip would expose two vertical triangles
    /// against the path. Let the lip share the slope instead.
    bool diagonal() const {
        if (path_ < 0) return false;
        const float low = tiles_[path_]->height;
        auto face = [&](int offset, float height) {
            const auto& t = *tiles_[path_ ^ offset];
            return t.surface == Surface::Slope && !t.pinned && t.height == height;
        };
        return low < *high_ && face(1, low) && face(2, low) && face(3, *high_);
    }

public:
    struct Height {
        float height;
        bool submerged = false;
    };

    CornerTiles(const TerrainInput& in, int cx, int cy)
        : tiles_{&in.at(cx - 1, cy - 1), &in.at(cx, cy - 1), &in.at(cx - 1, cy), &in.at(cx, cy)},
          wall_ends_(wall_ends_at(in, cx, cy)) {}

    Height height() {
        for (int i = 0; i < (wall_ends_ ? 2 : 4); ++i) {
            if (const auto sea = sea_beside(i)) return {*sea};
            add(i);
        }
        if (wet_base_ && (!high_ || *high_ <= *wet_base_)) return {*wet_base_, sinks()};
        // A peak adds relief to the floor, even when its footprint crosses a drop.
        if (boulder_) return {*boulder_};
        if (const auto level = inside()) return {*level};
        return {diagonal() ? tiles_[path_]->height : high_.value_or(0.f)};
    }
};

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
                const auto corner = CornerTiles(in, x, y).height();
                node.height = corner.height;
                node.submerged = corner.submerged;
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
