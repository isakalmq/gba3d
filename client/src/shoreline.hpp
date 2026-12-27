#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <set>
#include <vector>

#include "map_grid.hpp"
#include "terrain.hpp"
#include "terrain_plan.hpp"

namespace gba3d {

/// Visual distance to land, in the widened grid's buffer coordinates. Samples
/// lie on tile boundaries so a one-tile channel has two distinct banks.
///
/// A gentle bank (a beach, a lawn) isn't drawn at the tile edge: like the game's
/// shore metatiles, its land reaches into the water tiles beside it and rounds
/// the staircase of tile corners into a curving coast. Its distance is signed,
/// negative on that land, so the water draws the ground there. A steep bank
/// (a cliff, a sea rock) stays at its tile edge or traced waterline, and so does shallow
/// water's.
struct Shoreline {
    static constexpr int Samples = 8;
    static constexpr int Reach = 3;   // tiles until fully deep
    static constexpr float Inland = 0.5f;   // how far below zero the signed distance goes, in tiles
    // A beach's drawn coast, in tiles: how far it reaches into the water tiles, how
    // round its outer corners are (on top of the reach) and how round its inner ones.
    static constexpr float Spread = 0.25f, Convex = 0.25f, Concave = 0.5f;
    // The coast of water in a cut bank (a pond, the sea along some lawns) is its tiles' edge: the
    // bank is drawn over the water from there. Only its inner corners are filled, so far.
    static constexpr float BankConcave = 0.25f;
    // Half the width of water kept along a channel one tile wide, banked on both sides.
    static constexpr float Channel = 0.4f;
    int width, height;
    // RG8: signed distance to the drawn coast for foam and land, effective depth for colour.
    std::vector<uint8_t> pixels;

    // Water the player wades through: how deep it looks, in tiles of distance to a bank,
    // and how fast the sea beside it deepens (tiles of depth per tile out).
    // Its edge is softened over ShallowSoften tiles so the tiles' corners don't show.
    static constexpr float ShallowDepth = 0.35f, ShallowSlope = 2.f, ShallowSoften = 0.25f;

    /// What the bridge decided of each cell's bank (terrain_plan.hpp).
    using Surface = emerald::ShoreSurface;
    using Cell = emerald::ShoreCell;

    Shoreline(const emerald::MapGrid& grid, const std::set<int>& surfable, const std::vector<Cell>& surfaces = {},
              const std::vector<emerald::Waterline>& lines = {}, bool beaches = true)
        : width(grid.width * Samples + 1), height(grid.height * Samples + 1), pixels(size_t(width) * height * 2, 255) {
        auto surface = [&](int x, int y) {
            return surfaces.empty() ? Surface::Default : surfaces[y * grid.width + x].surface;
        };
        auto water = [&](int x, int y) {
            if (!grid.defined(x, y)) return false;   // the open sea past the map has no coast of its own
            auto kind = surface(x, y);
            return kind == Surface::Water || (kind == Surface::Default && surfable.contains(grid.behavior_at(x, y)));
        };
        // Past the map the game draws its border block. Its land is a bank to water in a cut bank (a pond
        // at the map's edge), whose tiles draw one there; the open sea just stops at it.
        auto land_past_map = [&](int x, int y) {
            if (surfaces.empty() || !grid.has_border() || surfable.contains(grid.drawn_behavior(x, y))) return false;
            bool banked = false;
            for (int j = std::max(y - 1, 0); j <= std::min(y + 1, grid.height - 1); ++j)
                for (int i = std::max(x - 1, 0); i <= std::min(x + 1, grid.width - 1); ++i) {
                    if (!water(i, j)) continue;
                    if (!surfaces[size_t(j) * grid.width + i].banked) return false;
                    banked = true;
                }
            return banked;
        };
        // Stamp only land touching water.
        std::vector<uint8_t> gentle(size_t(grid.width) * grid.height, 0), wet(gentle.size(), 0);
        bool any = false;
        for (int y = 0; y < grid.height; ++y)
            for (int x = 0; x < grid.width; ++x) {
                if (!grid.defined(x, y) && !land_past_map(x, y)) continue;
                if (water(x, y)) {
                    wet[size_t(y) * grid.width + x] = 1;
                    continue;
                }
                if (surface(x, y) == Surface::Outcrop) continue;
                bool shore = water(x - 1, y) || water(x + 1, y) || water(x, y - 1) || water(x, y + 1);
                // Without `beaches` the view can't draw land on the water: every bank stays put.
                if (surface(x, y) == Surface::Cliff || surface(x, y) == Surface::Edge || !beaches) {
                    // The terrain has traced the edge of a cliff, with its corners bent.
                    const bool cliff = surface(x, y) == Surface::Cliff;
                    if (shore && !(cliff && !lines.empty())) stamp(x * Samples, y * Samples, cliff);
                } else {
                    auto kind = surface(x, y);
                    gentle[size_t(y) * grid.width + x] = kind >= Surface::Beach ? static_cast<uint8_t>(kind) & 15 : 15;
                    if (shore && kind >= Surface::Beach) stamp(x * Samples, y * Samples, true);
                    any = any || shore;
                }
            }
        if (!surfaces.empty())
            for (size_t i = 0; i < wet.size(); ++i)
                if (wet[i] && surfaces[i].banked) wet[i] = Banked;
        if (any) coast(grid.width, grid.height, gentle, wet);
        for (const auto& line : lines) trace(line, grid.offset);
        if (!surfaces.empty()) shallows(grid, surfaces);
    }

private:
    static constexpr uint8_t Banked = 2;   // of a cell with water in it: in a cut bank
    static uint8_t encode(float tiles) {
        return static_cast<uint8_t>(std::lround(std::clamp((tiles + Inland) / (Reach + Inland), 0.f, 1.f) * 255));
    }
    static uint8_t encode_depth(float tiles) {
        return static_cast<uint8_t>(std::lround(std::clamp(tiles / Reach, 0.f, 1.f) * 255));
    }

    // Squared Euclidean distance, in samples, from each sample to the nearest one
    // that is set: down each column by scanning it, then along each row (Felzenszwalb
    // and Huttenlocher's transform).
    std::vector<float> distance_to(const std::vector<uint8_t>& set) const {
        constexpr double Far = 1e10, Infinity = std::numeric_limits<double>::infinity();
        // The columns side by side, row by row: how far up, then down, the nearest set sample is.
        constexpr int None = 1 << 20;   // in a column without one; far more than any map's height
        std::vector<int> away(set.size());
        const size_t w = size_t(width);
        for (size_t i = 0; i < w; ++i) away[i] = set[i] ? 0 : None;
        for (size_t i = w; i < set.size(); ++i) away[i] = set[i] ? 0 : std::min(away[i - w] + 1, None);
        for (size_t i = set.size() - w; i-- > 0;) away[i] = std::min(away[i], away[i + w] + 1);

        std::vector<double> f(w), z(w + 1);
        std::vector<int> v(w);
        std::vector<float> result(set.size());
        for (int y = 0; y < height; ++y) {
            const int* row = away.data() + size_t(y) * w;
            float* out = result.data() + size_t(y) * w;
            for (int x = 0; x < width; ++x) f[x] = row[x] >= None ? Far : double(row[x]) * row[x];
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
        return result;
    }

    // The gentle coast: the land tiles opened (outer corners rounded) and spread into
    // the water, with fillets in the inner corners, all on the samples.
    void coast(int tiles_w, int tiles_h, const std::vector<uint8_t>& gentle, const std::vector<uint8_t>& wet) {
        const size_t count = size_t(width) * height;
        // A sample is in a tile when it lies on the tile's square, edges included.
        auto covered = [&](const std::vector<uint8_t>& tiles, int i, int j) {
            for (int ty : {j / Samples - (j % Samples == 0), j / Samples})
                for (int tx : {i / Samples - (i % Samples == 0), i / Samples})
                    if (tx >= 0 && ty >= 0 && tx < tiles_w && ty < tiles_h) {
                        int q = (i - tx * Samples >= Samples / 2) + 2 * (j - ty * Samples >= Samples / 2);
                        if (tiles[size_t(ty) * tiles_w + tx] & (1 << q)) return true;
                    }
            return false;
        };
        // The kind of water a sample has all around it, banked before others, or 0.
        auto only = [&](const std::vector<uint8_t>& tiles, int i, int j) {
            int kind = 0;
            for (int ty : {j / Samples - (j % Samples == 0), std::min(j / Samples, tiles_h - 1)})
                for (int tx : {i / Samples - (i % Samples == 0), std::min(i / Samples, tiles_w - 1)})
                    if (tx < 0 || ty < 0 || !tiles[size_t(ty) * tiles_w + tx]) return 0;
                    else kind = std::max(kind, int(tiles[size_t(ty) * tiles_w + tx]));
            return kind;
        };
        std::vector<uint8_t> land(count), sea(count), mask(count);
        for (int j = 0; j < height; ++j)
            for (int i = 0; i < width; ++i) {
                land[size_t(j) * width + i] = covered(gentle, i, j);
                sea[size_t(j) * width + i] = static_cast<uint8_t>(only(wet, i, j));
            }
        const float s = Samples;
        auto within = [&](const std::vector<float>& d2, size_t k, float tiles) {
            return d2[k] <= tiles * tiles * s * s + 1e-3f;
        };
        // Outer corners: erode the land away from the sea, then grow it back past the tile edge.
        auto from_sea = distance_to(sea);
        for (size_t k = 0; k < count; ++k) mask[k] = land[k] && !within(from_sea, k, Convex);
        auto from_core = distance_to(mask);
        for (size_t k = 0; k < count; ++k) mask[k] = land[k] || (sea[k] == 1 && within(from_core, k, Convex + Spread));
        // Inner corners: where a water tile has land on two neighbouring sides, a
        // fillet tangent to both spread edges. Only there, so a channel stays open.
        auto is = [&](const std::vector<uint8_t>& tiles, int tx, int ty) {
            return tx >= 0 && ty >= 0 && tx < tiles_w && ty < tiles_h && tiles[size_t(ty) * tiles_w + tx];
        };
        for (int ty = 0; ty < tiles_h; ++ty)
            for (int tx = 0; tx < tiles_w; ++tx) {
                if (!is(wet, tx, ty)) continue;
                for (auto [sx, sy] : {std::pair{-1, -1}, {1, -1}, {-1, 1}, {1, 1}}) {
                    if (!is(gentle, tx + sx, ty) || !is(gentle, tx, ty + sy)) continue;
                    // Both quarters facing the inside corner must be land.
                    if (!(gentle[size_t(ty) * tiles_w + tx + sx] & (1 << ((sx < 0) + 2 * (sy > 0)))) ||
                        !(gentle[size_t(ty + sy) * tiles_w + tx] & (1 << ((sx > 0) + 2 * (sy < 0)))))
                        continue;
                    const bool banked = wet[size_t(ty) * tiles_w + tx] == Banked;
                    const float spread = banked ? 0 : Spread, round = banked ? BankConcave : Concave;
                    // The corner the two land tiles meet at, and the fillet's centre.
                    float cx = (tx + (sx > 0)) * s, cy = (ty + (sy > 0)) * s;
                    float ox = cx - sx * (spread + round) * s, oy = cy - sy * (spread + round) * s;
                    int i0 = int(std::floor(std::min(cx, ox))), i1 = int(std::ceil(std::max(cx, ox)));
                    int j0 = int(std::floor(std::min(cy, oy))), j1 = int(std::ceil(std::max(cy, oy)));
                    for (int j = std::max(0, j0); j <= std::min(height - 1, j1); ++j)
                        for (int i = std::max(0, i0); i <= std::min(width - 1, i1); ++i) {
                            float di = i - ox, dj = j - oy;
                            if (di * di + dj * dj >= round * round * s * s) mask[size_t(j) * width + i] = 1;
                        }
                }
            }
        // A channel one tile wide keeps most of its width: the banks spread less into it.
        auto keep = [&](int i0, int j0, int i1, int j1) {
            int r = int(std::ceil(Channel * s));
            for (int j = std::max(0, std::min(j0, j1) - r); j <= std::min(height - 1, std::max(j0, j1) + r); ++j)
                for (int i = std::max(0, std::min(i0, i1) - r); i <= std::min(width - 1, std::max(i0, i1) + r); ++i) {
                    float di = float(i - std::clamp(i, std::min(i0, i1), std::max(i0, i1)));
                    float dj = float(j - std::clamp(j, std::min(j0, j1), std::max(j0, j1)));
                    if (di * di + dj * dj <= Channel * Channel * s * s) mask[size_t(j) * width + i] = 0;
                }
        };
        auto banked = [&](int tx, int ty, int dx, int dy) {   // water between gentle banks across (dx, dy)
            return is(wet, tx, ty) && is(gentle, tx - dx, ty - dy) && is(gentle, tx + dx, ty + dy);
        };
        for (int ty = 0; ty < tiles_h; ++ty)
            for (int tx = 0; tx < tiles_w; ++tx) {
                int ci = tx * Samples + Samples / 2, cj = ty * Samples + Samples / 2;
                // from the middle of the tile on toward the water at either end
                const int h = Samples / 2;
                if (banked(tx, ty, 0, 1))
                    keep(is(wet, tx - 1, ty) ? ci - h : ci, cj, is(wet, tx + 1, ty) ? ci + h : ci, cj);
                if (banked(tx, ty, 1, 0))
                    keep(ci, is(wet, tx, ty - 1) ? cj - h : cj, ci, is(wet, tx, ty + 1) ? cj + h : cj);
            }
        // Signed distance, from the sample to the edge between land and water samples.
        auto outside = distance_to(mask);
        for (auto& m : mask) m = !m;
        auto inside = distance_to(mask);
        std::vector<float> field(count);
        for (size_t k = 0; k < count; ++k)   // half a sample either way puts the edge between two samples
            field[k] = outside[k] > 0 ? (std::sqrt(outside[k]) - 0.5f) / s : -(std::sqrt(inside[k]) - 0.5f) / s;
        // Smooth away the samples' stair steps; a straight edge stays where it is.
        for (int round = 0; round < 2; ++round) {
            std::vector<float> line(count);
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
        for (size_t k = 0; k < count; ++k) {
            pixels[2 * k] = std::min(pixels[2 * k], encode(field[k]));
            pixels[2 * k + 1] = std::min(pixels[2 * k + 1], encode_depth(field[k]));
        }
    }

    // Shallow water stays shallow however far it is from a bank, and the sea beside it
    // deepens away from it as it would from a beach: no edge, one surface.
    void shallows(const emerald::MapGrid& grid, const std::vector<Cell>& surfaces) {
        std::vector<uint8_t> set(size_t(width) * height, 0);
        bool any = false;
        for (int y = 0; y < grid.height; ++y)
            for (int x = 0; x < grid.width; ++x) {
                if (!grid.defined(x, y) || !surfaces[size_t(y) * grid.width + x].shallow) continue;
                any = true;
                for (int j = y * Samples; j <= (y + 1) * Samples; ++j)
                    for (int i = x * Samples; i <= (x + 1) * Samples; ++i) set[size_t(j) * width + i] = 1;
            }
        if (!any) return;
        // Signed distance to the shallows' edge, softened so that their tile corners
        // don't show as steps in the colour.
        auto outside = distance_to(set);
        for (auto& v : set) v = !v;
        auto inside = distance_to(set);
        std::vector<float> field(outside.size());
        for (size_t k = 0; k < field.size(); ++k)
            field[k] = (outside[k] > 0 ? std::sqrt(outside[k]) : -std::sqrt(inside[k])) / Samples;
        smooth(field, ShallowSoften);
        for (size_t k = 0; k < field.size(); ++k) {
            float depth = ShallowDepth + ShallowSlope * std::max(field[k], 0.f);
            pixels[2 * k + 1] = std::min(pixels[2 * k + 1], encode_depth(depth));
        }
    }

    // A few rounds of a [1 2 1] blur each way: about Gaussian, `tiles` wide (one sigma).
    void smooth(std::vector<float>& field, float tiles) const {
        const int rounds = std::max(1, int(std::lround(2 * tiles * tiles * Samples * Samples)));
        std::vector<float> line(field.size());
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

    // Only the first tile matters at a steep bank. Beyond it depth is
    // saturated and the foam, wash and glint masks have all faded out.
    void trace(const emerald::Waterline& line, int offset) {
        float x = (line.x0 + offset) * Samples, y = (line.z0 + offset) * Samples;
        float dx = (line.x1 - line.x0) * Samples, dy = (line.z1 - line.z0) * Samples;
        float length2 = dx * dx + dy * dy;
        if (length2 == 0) return;
        int left = std::max(0, int(std::floor(std::min(x, x + dx))) - Samples);
        int right = std::min(width - 1, int(std::ceil(std::max(x, x + dx))) + Samples);
        int top = std::max(0, int(std::floor(std::min(y, y + dy))) - Samples);
        int bottom = std::min(height - 1, int(std::ceil(std::max(y, y + dy))) + Samples);
        for (int j = top; j <= bottom; ++j)
            for (int i = left; i <= right; ++i) {
                float t = std::clamp(((i - x) * dx + (j - y) * dy) / length2, 0.f, 1.f);
                float u = i - x - t * dx, v = j - y - t * dy;
                float d2 = u * u + v * v;
                if (d2 <= Samples * Samples) bank(i, j, std::sqrt(d2) / Samples);
            }
    }

    // The colour falls away faster at a steep bank, independently of the foam position.
    void bank(int i, int j, float distance, bool steep = true) {
        auto k = 2 * (size_t(j) * width + i);
        pixels[k] = std::min(pixels[k], encode(distance));
        pixels[k + 1] = std::min(pixels[k + 1], encode_depth(steep ? 0.85f + 2.4f * distance : distance));
    }

    void stamp(int x, int y, bool steep) {
        constexpr int radius = Reach * Samples;
        // Distance to the nearest point on the land square, including its
        // corners. Taking the minimum joins banks across tile boundaries.
        for (int j = std::max(0, y - radius); j <= std::min(height - 1, y + Samples + radius); ++j) {
            int dy = j - std::clamp(j, y, y + Samples);
            for (int i = std::max(0, x - radius); i <= std::min(width - 1, x + Samples + radius); ++i) {
                int dx = i - std::clamp(i, x, x + Samples);
                float distance = std::sqrt(float(dx * dx + dy * dy));
                if (distance >= radius) continue;
                bank(i, j, distance / Samples, steep);
            }
        }
    }
};

}  // namespace gba3d
