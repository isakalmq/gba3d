#include "shoreline.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

#include "cells.hpp"

using emerald::Cells;

namespace gba3d {

namespace {

constexpr int Samples = Shoreline::Samples, Reach = Shoreline::Reach;
using Surface = Shoreline::Surface;

uint8_t encode(float tiles) {
    return static_cast<uint8_t>(
        std::lround(std::clamp((tiles + Shoreline::Inland) / (Reach + Shoreline::Inland), 0.f, 1.f) * 255));
}
uint8_t encode_depth(float tiles) {
    return static_cast<uint8_t>(std::lround(std::clamp(tiles / Reach, 0.f, 1.f) * 255));
}

// Squared Euclidean distance, in samples, from each sample to the nearest one
// that is set: down each column by scanning it, then along each row (Felzenszwalb
// and Huttenlocher's transform).
void distance_to(Cells samples, const std::vector<uint8_t>& set, std::vector<float>& result) {
    const int width = samples.width, height = samples.height;
    constexpr double Far = 1e10, Infinity = std::numeric_limits<double>::infinity();
    // The columns side by side, row by row: how far up, then down, the nearest set sample is.
    constexpr float None = 1 << 20;   // in a column without one; far more than any map's height
    // Whole column distances fit exactly in a float. After copying a row to f,
    // overwrite that row with its squared distances.
    result.resize(set.size());
    const size_t w = size_t(width);
    for (size_t i = 0; i < w; ++i) result[i] = set[i] ? 0 : None;
    for (size_t i = w; i < set.size(); ++i) result[i] = set[i] ? 0 : std::min(result[i - w] + 1, None);
    for (size_t i = set.size() - w; i-- > 0;) result[i] = std::min(result[i], result[i + w] + 1);

    std::vector<double> f(w), z(w + 1);
    std::vector<int> v(w);
    for (int y = 0; y < height; ++y) {
        float* out = result.data() + size_t(y) * w;
        for (int x = 0; x < width; ++x) f[x] = out[x] >= None ? Far : double(out[x]) * out[x];
        int k = 0;
        v[0] = 0, z[0] = -Infinity, z[1] = Infinity;
        for (int q = 1; q < width; ++q) {
            auto meet = [&](int p) { return ((f[q] + double(q) * q) - (f[p] + double(p) * p)) / (2.0 * (q - p)); };
            double s = meet(v[k]);
            while (s <= z[k]) s = meet(v[--k]);
            ++k;
            v[k] = q, z[k] = s, z[k + 1] = Infinity;
        }
        k = 0;
        for (int q = 0; q < width; ++q) {
            while (z[k + 1] < q) ++k;
            double dq = q - v[k];
            out[q] = float(dq * dq + f[v[k]]);
        }
    }
}

// Turn the mask into a signed distance field. The inverted mask is consumed,
// and its distance buffer becomes scratch for the separable [1 2 1] blur.
void smooth_distance(Cells samples, std::vector<uint8_t>& mask, std::vector<float>& field, float inset, int rounds) {
    const int width = samples.width, height = samples.height;
    distance_to(samples, mask, field);
    for (auto& m : mask) m = !m;
    std::vector<float> line;
    distance_to(samples, mask, line);
    for (size_t k = 0; k < field.size(); ++k)
        field[k] = field[k] > 0 ? (std::sqrt(field[k]) - inset) / float(Samples)
                                : -(std::sqrt(line[k]) - inset) / float(Samples);
    for (int round = 0; round < rounds; ++round) {
        for (int j = 0; j < height; ++j)
            for (int i = 0; i < width; ++i) {
                auto at = [&](int ii) { return field[size_t(j) * width + std::clamp(ii, 0, width - 1)]; };
                line[size_t(j) * width + i] = 0.25f * at(i - 1) + 0.5f * at(i) + 0.25f * at(i + 1);
            }
        for (int j = 0; j < height; ++j)
            for (int i = 0; i < width; ++i) {
                auto at = [&](int jj) { return line[size_t(std::clamp(jj, 0, height - 1)) * width + i]; };
                field[size_t(j) * width + i] = 0.25f * at(j - 1) + 0.5f * at(j) + 0.25f * at(j + 1);
            }
    }
}

/// The tiles as the coast sees them.
struct Tiles {
    enum Water : uint8_t { Dry, Open, Banked };   // Banked: in a cut bank

    Cells cells;
    std::vector<uint8_t> gentle;   // the quarters (NW NE SW SE) that are land of a gentle bank
    std::vector<uint8_t> wet;      // Water

    explicit Tiles(Cells c) : cells(c), gentle(c.count(), 0), wet(c.count(), Dry) {}
    bool is(const std::vector<uint8_t>& tiles, int x, int y) const { return cells.has(x, y) && tiles[cells.at(x, y)]; }
    /// Water between gentle banks across (dx, dy).
    bool channel(int x, int y, int dx, int dy) const {
        return is(wet, x, y) && is(gentle, x - dx, y - dy) && is(gentle, x + dx, y + dy);
    }
    /// Whether both quarters facing the inside corner of water tile (x, y) toward (sx, sy) are land.
    bool inner_corner(int x, int y, int sx, int sy) const {
        return is(gentle, x + sx, y) && is(gentle, x, y + sy) &&
               (gentle[cells.at(x + sx, y)] & (1 << ((sx < 0) + 2 * (sy > 0)))) &&
               (gentle[cells.at(x, y + sy)] & (1 << ((sx > 0) + 2 * (sy < 0))));
    }
};

/// The gentle coast: the land tiles opened (outer corners rounded) and spread into
/// the water, with fillets in the inner corners, all on the samples.
class GentleCoast {
    static constexpr float S = Samples;
    const Tiles& tiles_;
    const Cells samples_;
    std::vector<uint8_t> mask_;

    /// Whether a sample is on gentle land. It is in a tile when it lies on the tile's square, edges included.
    bool on_land(int i, int j) const {
        for (int ty : {j / Samples - (j % Samples == 0), j / Samples})
            for (int tx : {i / Samples - (i % Samples == 0), i / Samples}) {
                if (!tiles_.cells.has(tx, ty)) continue;
                const int q = (i - tx * Samples >= Samples / 2) + 2 * (j - ty * Samples >= Samples / 2);
                if (tiles_.gentle[tiles_.cells.at(tx, ty)] & (1 << q)) return true;
            }
        return false;
    }
    /// The kind of water a sample has all around it, banked before others, or Dry.
    uint8_t water_around(int i, int j) const {
        uint8_t kind = Tiles::Dry;
        for (int ty : {j / Samples - (j % Samples == 0), std::min(j / Samples, tiles_.cells.height - 1)})
            for (int tx : {i / Samples - (i % Samples == 0), std::min(i / Samples, tiles_.cells.width - 1)}) {
                if (!tiles_.is(tiles_.wet, tx, ty)) return Tiles::Dry;
                kind = std::max(kind, tiles_.wet[tiles_.cells.at(tx, ty)]);
            }
        return kind;
    }

    /// Outer corners: erode the land away from the sea, then grow it back past the tile edge.
    void round_outer_corners() {
        std::vector<uint8_t> land(samples_.count()), sea(samples_.count());
        samples_.each([&](int i, int j) {
            land[samples_.at(i, j)] = on_land(i, j);
            sea[samples_.at(i, j)] = water_around(i, j);
        });
        std::vector<float> field;
        auto within = [&](size_t k, float tiles) { return field[k] <= tiles * tiles * S * S + 1e-3f; };
        constexpr float Convex = Shoreline::Convex;
        distance_to(samples_, sea, field);
        for (size_t k = 0; k < mask_.size(); ++k) mask_[k] = land[k] && !within(k, Convex);
        distance_to(samples_, mask_, field);
        for (size_t k = 0; k < mask_.size(); ++k)
            mask_[k] = land[k] || (sea[k] == Tiles::Open && within(k, Convex + Shoreline::Spread));
    }

    /// Where a water tile has land on two neighbouring sides, a fillet tangent to both spread edges.
    /// Only there, so a channel stays open.
    void fill_inner_corner(int tx, int ty, int sx, int sy) {
        const bool banked = tiles_.wet[tiles_.cells.at(tx, ty)] == Tiles::Banked;
        const float spread = banked ? 0 : Shoreline::Spread,
                    round = banked ? Shoreline::BankConcave : Shoreline::Concave;
        // The corner the two land tiles meet at, and the fillet's centre.
        const float cx = (tx + (sx > 0)) * S, cy = (ty + (sy > 0)) * S;
        const float ox = cx - sx * (spread + round) * S, oy = cy - sy * (spread + round) * S;
        samples_.each_in(int(std::floor(std::min(cx, ox))), int(std::floor(std::min(cy, oy))),
                         int(std::ceil(std::max(cx, ox))), int(std::ceil(std::max(cy, oy))), [&](int i, int j) {
                             const float di = i - ox, dj = j - oy;
                             if (di * di + dj * dj >= round * round * S * S) mask_[samples_.at(i, j)] = 1;
                         });
    }

    /// Keeps the water around the line from (i0, j0) to (i1, j1), which runs along an axis.
    void keep_open(int i0, int j0, int i1, int j1) {
        constexpr float Channel = Shoreline::Channel;
        const int r = int(std::ceil(Channel * S));
        samples_.each_in(i0 - r, j0 - r, i1 + r, j1 + r, [&](int i, int j) {
            const float di = float(i - std::clamp(i, i0, i1)), dj = float(j - std::clamp(j, j0, j1));
            if (di * di + dj * dj <= Channel * Channel * S * S) mask_[samples_.at(i, j)] = 0;
        });
    }
    /// A channel one tile wide keeps most of its width: the banks spread less into it. It is kept from the
    /// middle of the tile on toward the water at either end.
    void keep_channel(int tx, int ty) {
        constexpr int Half = Samples / 2;
        const int i = tx * Samples + Half, j = ty * Samples + Half;
        auto wet = [&](int x, int y) { return tiles_.is(tiles_.wet, x, y) ? Half : 0; };
        if (tiles_.channel(tx, ty, 0, 1)) keep_open(i - wet(tx - 1, ty), j, i + wet(tx + 1, ty), j);
        if (tiles_.channel(tx, ty, 1, 0)) keep_open(i, j - wet(tx, ty - 1), i, j + wet(tx, ty + 1));
    }

public:
    GentleCoast(const Tiles& tiles, Cells samples) : tiles_(tiles), samples_(samples), mask_(samples.count()) {
        round_outer_corners();
        tiles_.cells.each([&](int tx, int ty) {
            if (!tiles_.is(tiles_.wet, tx, ty)) return;
            for (auto [sx, sy] : {std::pair{-1, -1}, {1, -1}, {-1, 1}, {1, 1}})
                if (tiles_.inner_corner(tx, ty, sx, sy)) fill_inner_corner(tx, ty, sx, sy);
        });
        tiles_.cells.each([&](int tx, int ty) { keep_channel(tx, ty); });
    }

    /// The signed distance to it. Half a sample either way puts the edge between two samples.
    std::vector<float> distance() {
        std::vector<float> field;
        smooth_distance(samples_, mask_, field, 0.5f, 2);
        return field;
    }
};

/// What the map says of each tile and its bank.
class Banks {
    const emerald::MapGrid& grid_;
    const std::set<int>& surfable_;
    const std::vector<Shoreline::Cell>& surfaces_;

public:
    Banks(const emerald::MapGrid& grid, const std::set<int>& surfable, const std::vector<Shoreline::Cell>& surfaces)
        : grid_(grid), surfable_(surfable), surfaces_(surfaces) {}

    const Shoreline::Cell& cell(int x, int y) const {
        static const Shoreline::Cell none;
        return surfaces_.empty() ? none : surfaces_[size_t(y) * grid_.width + x];
    }
    bool water(int x, int y) const {
        if (!grid_.defined(x, y)) return false;   // the open sea past the map has no coast of its own
        const Surface kind = cell(x, y).surface;
        return kind == Surface::Water || (kind == Surface::Default && surfable_.contains(grid_.behavior_at(x, y)));
    }
    bool beside_water(int x, int y) const {
        return water(x - 1, y) || water(x + 1, y) || water(x, y - 1) || water(x, y + 1);
    }
    /// Past the map the game draws its border block. Its land is a bank to water in a cut bank (a pond
    /// at the map's edge), whose tiles draw one there; the open sea just stops at it.
    bool land_past_map(int x, int y) const {
        if (surfaces_.empty() || !grid_.has_border() || surfable_.contains(grid_.drawn_behavior(x, y))) return false;
        bool banked = false, open = false;
        Cells{grid_.width, grid_.height}.each_near(x, y, 1, [&](int i, int j) {
            if (water(i, j)) (cell(i, j).banked ? banked : open) = true;
        });
        return banked && !open;
    }
};

/// Draws the banks on the samples.
class Drawing {
    const Cells samples_;
    std::vector<uint8_t>& pixels_;

    // The colour falls away faster at a steep bank, independently of the foam position.
    void bank(int i, int j, float distance, bool steep = true) {
        auto k = 2 * samples_.at(i, j);
        pixels_[k] = std::min(pixels_[k], encode(distance));
        pixels_[k + 1] = std::min(pixels_[k + 1], encode_depth(steep ? 0.85f + 2.4f * distance : distance));
    }

    void lower(const std::vector<float>& field) {
        for (size_t k = 0; k < field.size(); ++k) {
            pixels_[2 * k] = std::min(pixels_[2 * k], encode(field[k]));
            pixels_[2 * k + 1] = std::min(pixels_[2 * k + 1], encode_depth(field[k]));
        }
    }

public:
    Drawing(Cells samples, std::vector<uint8_t>& pixels) : samples_(samples), pixels_(pixels) {}

    /// The bank of a whole tile of land.
    void stamp(int tx, int ty, bool steep) {
        constexpr int Radius = Reach * Samples;
        const int x = tx * Samples, y = ty * Samples;
        // Distance to the nearest point on the land square, including its
        // corners. Taking the minimum joins banks across tile boundaries.
        samples_.each_in(x - Radius, y - Radius, x + Samples + Radius, y + Samples + Radius, [&](int i, int j) {
            const int dx = i - std::clamp(i, x, x + Samples), dy = j - std::clamp(j, y, y + Samples);
            const float distance = std::sqrt(float(dx * dx + dy * dy));
            if (distance < Radius) bank(i, j, distance / Samples, steep);
        });
    }

    void coast(const Tiles& tiles) { lower(GentleCoast(tiles, samples_).distance()); }

    // Only the first tile matters at a steep bank. Beyond it depth is
    // saturated and the foam, wash and glint masks have all faded out.
    void trace(const emerald::Waterline& line, int offset) {
        float x = (line.x0 + offset) * Samples, y = (line.z0 + offset) * Samples;
        float dx = (line.x1 - line.x0) * Samples, dy = (line.z1 - line.z0) * Samples;
        float length2 = dx * dx + dy * dy;
        if (length2 == 0) return;
        int left = int(std::floor(std::min(x, x + dx))) - Samples;
        int right = int(std::ceil(std::max(x, x + dx))) + Samples;
        int top = int(std::floor(std::min(y, y + dy))) - Samples;
        int bottom = int(std::ceil(std::max(y, y + dy))) + Samples;
        samples_.each_in(left, top, right, bottom, [&](int i, int j) {
            float t = std::clamp(((i - x) * dx + (j - y) * dy) / length2, 0.f, 1.f);
            float u = i - x - t * dx, v = j - y - t * dy;
            float d2 = u * u + v * v;
            if (d2 <= Samples * Samples) bank(i, j, std::sqrt(d2) / Samples);
        });
    }

    /// Shallow water stays shallow however far it is from a bank, and the sea beside it
    /// deepens away from it as it would from a beach: no edge, one surface.
    void shallows(const emerald::MapGrid& grid, const Banks& banks) {
        std::vector<uint8_t> set(samples_.count(), 0);
        bool any = false;
        Cells{grid.width, grid.height}.each([&](int x, int y) {
            if (!grid.defined(x, y) || !banks.cell(x, y).shallow) return;
            any = true;
            samples_.each_in(x * Samples, y * Samples, (x + 1) * Samples, (y + 1) * Samples,
                             [&](int i, int j) { set[samples_.at(i, j)] = 1; });
        });
        if (!any) return;
        // Signed distance to the shallows' edge, softened so that their tile corners
        // don't show as steps in the colour.
        constexpr float Soften = Shoreline::ShallowSoften;
        std::vector<float> field;
        const int rounds = std::max(1, int(std::lround(2 * Soften * Soften * Samples * Samples)));
        smooth_distance(samples_, set, field, 0.f, rounds);
        for (size_t k = 0; k < field.size(); ++k) {
            const float depth = Shoreline::ShallowDepth + Shoreline::ShallowSlope * std::max(field[k], 0.f);
            pixels_[2 * k + 1] = std::min(pixels_[2 * k + 1], encode_depth(depth));
        }
    }
};

/// Draws the bank of a tile of land that stays at the tile's edge, except a cliff's where the
/// terrain has `traced` it, with its corners bent.
void edge_land(const Banks& banks, int x, int y, bool traced, Drawing& drawing) {
    const bool cliff = banks.cell(x, y).surface == Surface::Cliff;
    if (banks.beside_water(x, y) && !(cliff && traced)) drawing.stamp(x, y, cliff);
}

/// Notes a tile of land with a gentle bank; whether it is at the water.
bool gentle_land(const Banks& banks, int x, int y, Tiles& tiles, Drawing& drawing) {
    const Surface kind = banks.cell(x, y).surface;
    const bool sandy = kind >= Surface::Beach;   // rock with sand in some quarters
    tiles.gentle[tiles.cells.at(x, y)] = sandy ? static_cast<uint8_t>(kind) & 15 : 15;
    const bool shore = banks.beside_water(x, y);
    if (shore && sandy) drawing.stamp(x, y, true);
    return shore;
}

}  // namespace

Shoreline::Shoreline(const emerald::MapGrid& grid, const std::set<int>& surfable, const std::vector<Cell>& surfaces,
                     const std::vector<emerald::Waterline>& lines, bool beaches)
    : width(grid.width * Samples + 1), height(grid.height * Samples + 1), pixels(size_t(width) * height * 2, 255) {
    const Banks banks(grid, surfable, surfaces);
    Drawing drawing({width, height}, pixels);
    Tiles tiles({grid.width, grid.height});
    bool any = false;   // gentle land at the water
    tiles.cells.each([&](int x, int y) {
        if (!grid.defined(x, y) && !banks.land_past_map(x, y)) return;
        const Cell& cell = banks.cell(x, y);
        if (banks.water(x, y)) tiles.wet[tiles.cells.at(x, y)] = cell.banked ? Tiles::Banked : Tiles::Open;
        // Without `beaches` the view can't draw land on the water: every bank stays put.
        else if (cell.surface == Surface::Outcrop) return;
        else if (beaches && cell.surface != Surface::Cliff && cell.surface != Surface::Edge)
            any |= gentle_land(banks, x, y, tiles, drawing);
        else edge_land(banks, x, y, !lines.empty(), drawing);
    });
    if (any) drawing.coast(tiles);
    for (const auto& line : lines) drawing.trace(line, grid.offset);
    if (!surfaces.empty()) drawing.shallows(grid, banks);
}

}  // namespace gba3d
