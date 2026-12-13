#include "terrain.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <unordered_map>

namespace emerald {

namespace {

using Kind = TerrainTile::Kind;
using Shape = TerrainStyle::Shape;

struct V3 {
    float x = 0, y = 0, z = 0;
    V3 operator+(V3 o) const { return {x + o.x, y + o.y, z + o.z}; }
    V3 operator-(V3 o) const { return {x - o.x, y - o.y, z - o.z}; }
    V3 operator*(float k) const { return {x * k, y * k, z * k}; }
};
V3 cross(V3 a, V3 b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
float length(V3 a) { return std::sqrt(a.x * a.x + a.y * a.y + a.z * a.z); }

float clamp01(float t) { return std::clamp(t, 0.f, 1.f); }
float smoothstep(float a, float b, float t) {
    t = clamp01((t - a) / (b - a));
    return t * t * (3 - 2 * t);
}
float lerp(float a, float b, float t) { return a + (b - a) * t; }
Colour mix(Colour a, Colour b, float t) { return {lerp(a.r, b.r, t), lerp(a.g, b.g, t), lerp(a.b, b.b, t)}; }
Colour scale(Colour a, float k) { return {a.r * k, a.g * k, a.b * k}; }

// -- value noise: smooth, in [-1, 1], the same everywhere for the same point ---------------

float lattice(int x, int y, int z) {
    uint32_t h = static_cast<uint32_t>(x) * 374761393u + static_cast<uint32_t>(y) * 668265263u +
                 static_cast<uint32_t>(z) * 2147483647u;
    h = (h ^ (h >> 13)) * 1274126177u;
    h ^= h >> 16;
    return (h & 0xFFFF) / 32767.5f - 1.f;
}

float noise(float x, float y, float z) {
    int ix = static_cast<int>(std::floor(x)), iy = static_cast<int>(std::floor(y)), iz = static_cast<int>(std::floor(z));
    float fx = x - ix, fy = y - iy, fz = z - iz;
    auto fade = [](float t) { return t * t * t * (t * (t * 6 - 15) + 10); };
    float u = fade(fx), v = fade(fy), w = fade(fz);
    float c[2][2][2];
    for (int k = 0; k < 2; k++)
        for (int j = 0; j < 2; j++)
            for (int i = 0; i < 2; i++) c[k][j][i] = lattice(ix + i, iy + j, iz + k);
    auto l2 = [&](int k) { return lerp(lerp(c[k][0][0], c[k][0][1], u), lerp(c[k][1][0], c[k][1][1], u), v); };
    return lerp(l2(0), l2(1), w);
}

/// A point of a tile's surface, with what colours it.
struct Sample {
    V3 pos;
    float slope = 0;    // how much of a slope the point is on, 0..1
    float crease = 0;   // 0..1: how deep in a crevice (or a strata band's shadow)
    float rim = 0;      // 0..1: on a convex edge (the light lip of a cliff)
    float hollow = 0;   // 0..1: at a slope's foot (darker)
};

class Builder {
public:
    explicit Builder(const TerrainInput& in) : in_(in) {
        corners_.assign(static_cast<size_t>((in.width + 1) * (in.height + 1)), 0.f);
        for (int cy = 0; cy <= in.height; cy++)
            for (int cx = 0; cx <= in.width; cx++) {
                // the highest tile meeting here; a mound's tiles (a boulder) don't lift a
                // corner they share with other ground: a mound is shaped on its own (dome())
                float h = -1e9f, ground = -1e9f;
                for (int dy = -1; dy <= 0; dy++)
                    for (int dx = -1; dx <= 0; dx++) {
                        const auto& t = in.at(cx + dx, cy + dy);
                        if (t.kind == Kind::None) continue;
                        // water meets the rest with its bed: a rock's sunk foot (rock_foot) slopes
                        // down into it
                        float th = floor_height(t);
                        h = std::max(h, th);
                        if (!(t.kind == Kind::Free && style(t).mound)) ground = std::max(ground, th);
                    }
                if (ground > -1e8f) h = ground;
                corners_[static_cast<size_t>(cy * (in.width + 1) + cx)] = h < -1e8f ? 0 : h;
            }
        find_mounds();
        detailed_.assign(in.tiles.size(), false);
        varied_.assign(in.tiles.size(), false);
        if (!in.ground.empty()) {
            // a tile whose ground colour changes within it or toward a neighbour is drawn in
            // smaller quads, so the blend shows
            for (int y = 0; y < in.height; y++)
                for (int x = 0; x < in.width; x++) {
                    const Colour& c = ground_quarter(2 * x, 2 * y);
                    for (int qy = 2 * y - 1; qy <= 2 * y + 2 && !varied_[index(x, y)]; qy++)
                        for (int qx = 2 * x - 1; qx <= 2 * x + 2; qx++) {
                            const Colour& o = ground_quarter(qx, qy);
                            if (std::fabs(o.r - c.r) + std::fabs(o.g - c.g) + std::fabs(o.b - c.b) > 1e-3f) varied_[index(x, y)] = true;
                        }
                }
        }
        std::vector<bool> needs(in.tiles.size(), false);
        for (int y = 0; y < in.height; y++)
            for (int x = 0; x < in.width; x++) needs[index(x, y)] = needs_detail(x, y);
        for (int y = 0; y < in.height; y++)
            for (int x = 0; x < in.width; x++) {
                if (in.at(x, y).kind != Kind::Free) continue;
                for (int dy = -1; dy <= 1 && !detailed_[index(x, y)]; dy++)
                    for (int dx = -1; dx <= 1; dx++)
                        if (inside(x + dx, y + dy) && needs[index(x + dx, y + dy)]) detailed_[index(x, y)] = true;
            }
    }

    TerrainMesh build() {
        for (int y = 0; y < in_.height; y++)
            for (int x = 0; x < in_.width; x++)
                if (in_.at(x, y).kind != Kind::None) tile(x, y);
        weld_normals();
        for (int y = 0; y < in_.height; y++)
            for (int x = 0; x < in_.width; x++)
                if (in_.at(x, y).kind != Kind::None)
                    for (int e = 0; e < 4; e++) skirt(x, y, e);
        return std::move(out_);
    }

private:
    // -- tiles and their corners --
    bool inside(int x, int y) const { return x >= 0 && y >= 0 && x < in_.width && y < in_.height; }
    size_t index(int x, int y) const { return static_cast<size_t>(y * in_.width + x); }
    float corner(int cx, int cy) const { return corners_[static_cast<size_t>(cy * (in_.width + 1) + cx)]; }
    const TerrainStyle& style(const TerrainTile& t) const {
        static const TerrainStyle plain;
        return in_.styles && t.style >= 0 && t.style < static_cast<int>(in_.styles->size()) ? (*in_.styles)[t.style] : plain;
    }
    /// Whether the edge between two tiles is drawn as one surface (both free, one style).
    bool blends(const TerrainTile& a, const TerrainTile& b) const {
        return a.kind == Kind::Free && b.kind == Kind::Free && a.style == b.style;
    }
    /// A quarter's ground colour (clamped to the region).
    const Colour& ground_quarter(int qx, int qy) const {
        qx = std::clamp(qx, 0, 2 * in_.width - 1), qy = std::clamp(qy, 0, 2 * in_.height - 1);
        return in_.ground[static_cast<size_t>(qy) * 2 * in_.width + qx];
    }
    /// The ground's colour at a point (tile-local coordinates): the quarters' colours blended
    /// between their centres, leaving out water and what isn't drawn. `own` if there's none.
    Colour ground_colour(float px, float pz, Colour own) const {
        if (in_.ground.empty()) return own;
        float fx = px * 2 - 0.5f, fz = pz * 2 - 0.5f;
        int qx = static_cast<int>(std::floor(fx)), qz = static_cast<int>(std::floor(fz));
        float tx = fx - qx, tz = fz - qz;
        Colour sum{};
        float total = 0;
        for (int j = 0; j < 2; j++)
            for (int i = 0; i < 2; i++) {
                int ax = qx + i, az = qz + j;
                const auto& t = in_.at(static_cast<int>(std::floor(ax / 2.f)), static_cast<int>(std::floor(az / 2.f)));
                if (t.kind == Kind::Water || t.kind == Kind::None) continue;
                float wgt = (i ? tx : 1 - tx) * (j ? tz : 1 - tz) + 1e-4f;
                const Colour& c = ground_quarter(ax, az);
                sum = {sum.r + c.r * wgt, sum.g + c.g * wgt, sum.b + c.b * wgt};
                total += wgt;
            }
        return total > 0 ? scale(sum, 1 / total) : own;
    }

    float floor_height(const TerrainTile& t) const { return t.kind == Kind::Water ? t.height - in_.water_depth : t.height; }

    bool needs_detail(int x, int y) const {
        const auto& t = in_.at(x, y);
        if (t.kind != Kind::Free) return false;
        if (is_mound(t)) return true;
        float a = corner(x, y), b = corner(x + 1, y), c = corner(x, y + 1), d = corner(x + 1, y + 1);
        if (std::max({a, b, c, d}) - std::min({a, b, c, d}) > 1e-4f) return true;
        const int nx[] = {0, 1, 0, -1}, ny[] = {-1, 0, 1, 0};
        for (int e = 0; e < 4; e++) {   // a rim to round off
            const auto& o = in_.at(x + nx[e], y + ny[e]);
            if (o.kind != Kind::None && !blends(t, o) && floor_height(o) < t.height - 1e-4f) return true;
        }
        return false;
    }

    /// The profile a style's slopes follow across a tile, and its derivative.
    static float profile(float t, float steep, float* dt) {
        float a = std::clamp(0.5f - 0.5f / std::max(steep, 1.f), 0.f, 0.45f);
        float s = clamp01((t - a) / (1 - 2 * a));
        *dt = (t > a && t < 1 - a) ? 6 * s * (1 - s) / (1 - 2 * a) : 0;
        return s * s * (3 - 2 * s);
    }

    /// The unshaped height of tile (x, y) at (u, v) within it, and its gradient (per tile).
    float base(int x, int y, float u, float v, float* gx = nullptr, float* gz = nullptr) const {
        const auto& t = in_.at(x, y);
        if (t.kind != Kind::Free) {
            if (gx) *gx = *gz = 0;
            return floor_height(t);
        }
        if (is_mound(t)) {
            float px = x + u, pz = y + v;
            if (gx) {
                const float e = 0.01f;
                *gx = (dome(x, y, px + e, pz) - dome(x, y, px - e, pz)) / (2 * e);
                *gz = (dome(x, y, px, pz + e) - dome(x, y, px, pz - e)) / (2 * e);
            }
            return dome(x, y, px, pz);
        }
        float steep = style(t).steepness, du, dv;
        float pu = profile(u, steep, &du), pv = profile(v, steep, &dv);
        float a = corner(x, y), b = corner(x + 1, y), c = corner(x, y + 1), d = corner(x + 1, y + 1);
        if (gx) {
            *gx = lerp(b - a, d - c, pv) * du;
            *gz = lerp(c - a, d - b, pu) * dv;
        }
        return lerp(lerp(a, b, pu), lerp(c, d, pu), pv);
    }

    /// The unshaped height at a world point (tile-local coordinates), from the tile it's in.
    float base_at(float px, float pz) const {
        int x = std::clamp(static_cast<int>(std::floor(px)), 0, in_.width - 1);
        int y = std::clamp(static_cast<int>(std::floor(pz)), 0, in_.height - 1);
        return base(x, y, px - x, pz - y);
    }

    // -- mounds: rock standing on its own (TerrainStyle::mound, a boulder) --
    //
    // A mound is a round dome per rock, whatever its size. Its peaks are the middles of the
    // biggest squares of its tiles (of one style): where four tiles meet for a rock of four,
    // the middle tile of a 3x3 one, each tile of a rock one tile tall. A peak's dome reaches
    // a little past its square (MoundReach x its half-width), so its outline rounds off
    // inside the square and its foot, at the square's edges, lies below the ground around it
    // (the water's bed). Peaks of one size side by side are joined, so a long rock is a ridge
    // rather than a row of knobs, and a dome is no steeper than MoundSteep, so a small rock is
    // low.

    /// How far a peak's dome reaches, per tile of its square's half-width.
    static constexpr float MoundReach = 1.12f;
    /// The most a dome rises per tile of its reach (a rock of four standing a step above
    /// water 0.6 deep, 1.6 over its 1.12, is less steep).
    static constexpr float MoundSteep = 2.0f;

    /// A peak: a point, or a ridge from (x, z) to (x2, z2), r the half-width of its square of
    /// mound tiles, h and h2 its height at either end.
    struct Peak {
        float x, z, x2, z2, r, h, h2;
    };

    bool is_mound(const TerrainTile& t) const { return t.kind == Kind::Free && style(t).mound; }
    bool mound_at(int x, int y) const { return inside(x, y) && is_mound(in_.at(x, y)); }
    float foot_at(int cx, int cy) const { return feet_[static_cast<size_t>(cy * (in_.width + 1) + cx)]; }

    /// Whether the size x size tiles from (x0, y0) are all mound tiles of style `st`, and
    /// the highest of them.
    bool mound_square(int x0, int y0, int size, int st, float* top) const {
        for (int y = y0; y < y0 + size; y++)
            for (int x = x0; x < x0 + size; x++) {
                if (!mound_at(x, y) || in_.at(x, y).style != st) return false;
                *top = std::max(*top, in_.at(x, y).height);
            }
        return true;
    }

    void find_mounds() {
        const int W = in_.width, H = in_.height;
        const size_t n = corners_.size();
        feet_.assign(n, std::nanf(""));
        std::vector<bool> touches(n, false);   // a corner of a mound tile
        for (int cy = 0; cy <= H; cy++)
            for (int cx = 0; cx <= W; cx++) {
                // the foot: the highest ground other than a mound meeting here (water: its bed)
                float f = -1e9f;
                size_t i = static_cast<size_t>(cy * (W + 1) + cx);
                for (int dy = -1; dy <= 0; dy++)
                    for (int dx = -1; dx <= 0; dx++) {
                        const auto& t = in_.at(cx + dx, cy + dy);
                        if (t.kind == Kind::None) continue;
                        if (!is_mound(t)) f = std::max(f, floor_height(t));
                        else touches[i] = true;
                    }
                if (f > -1e8f) feet_[i] = f;
            }
        // a corner inside a rock takes the feet of the corners beside it, from the outside in
        for (bool changed = true; changed;) {
            changed = false;
            std::vector<float> next = feet_;
            for (int cy = 0; cy <= H; cy++)
                for (int cx = 0; cx <= W; cx++) {
                    size_t i = static_cast<size_t>(cy * (W + 1) + cx);
                    if (!touches[i] || !std::isnan(feet_[i])) continue;
                    float sum = 0;
                    int k = 0;
                    const int ox[] = {1, -1, 0, 0}, oy[] = {0, 0, 1, -1};
                    for (int e = 0; e < 4; e++) {
                        int x = cx + ox[e], y = cy + oy[e];
                        if (x < 0 || y < 0 || x > W || y > H) continue;
                        float f = foot_at(x, y);
                        if (!std::isnan(f)) sum += f, k++;
                    }
                    if (k) next[i] = sum / static_cast<float>(k), changed = true;
                }
            feet_.swap(next);
        }

        // the biggest square of one style's mound tiles round each corner (r: whole tiles)
        // and each tile (r: half tiles), and its top
        std::vector<float> corner_r(n, 0), corner_h(n, 0);
        std::vector<float> tile_r(in_.tiles.size(), 0), tile_h(in_.tiles.size(), 0);
        for (int cy = 1; cy < H; cy++)
            for (int cx = 1; cx < W; cx++) {
                if (!mound_at(cx - 1, cy - 1)) continue;
                int st = in_.at(cx - 1, cy - 1).style;
                size_t i = static_cast<size_t>(cy * (W + 1) + cx);
                for (int k = 1;; k++) {
                    float top = -1e9f;
                    if (!mound_square(cx - k, cy - k, 2 * k, st, &top)) break;
                    corner_r[i] = static_cast<float>(k), corner_h[i] = top;
                }
            }
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++) {
                if (!mound_at(x, y)) continue;
                int st = in_.at(x, y).style;
                for (int k = 0;; k++) {
                    float top = -1e9f;
                    if (!mound_square(x - k, y - k, 2 * k + 1, st, &top)) break;
                    tile_r[index(x, y)] = static_cast<float>(k) + 0.5f, tile_h[index(x, y)] = top;
                }
            }
        // a peak is a square that no bigger one holds: one half a tile bigger would be
        // centred on a diagonal neighbour (a tile beside a corner, a corner of a tile)
        auto cr = [&](int cx, int cy) { return cx < 0 || cy < 0 || cx > W || cy > H ? 0.f : corner_r[static_cast<size_t>(cy * (W + 1) + cx)]; };
        auto tr = [&](int x, int y) { return inside(x, y) ? tile_r[index(x, y)] : 0.f; };
        std::vector<bool> corner_peak(n, false), tile_peak(in_.tiles.size(), false);
        for (int cy = 0; cy <= H; cy++)
            for (int cx = 0; cx <= W; cx++) {
                float r = cr(cx, cy);
                corner_peak[static_cast<size_t>(cy * (W + 1) + cx)] =
                    r >= 1 && std::max({tr(cx - 1, cy - 1), tr(cx, cy - 1), tr(cx - 1, cy), tr(cx, cy)}) < r + 0.5f;
            }
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++) {
                float r = tr(x, y);
                tile_peak[index(x, y)] = r > 0 && std::max({cr(x, y), cr(x + 1, y), cr(x, y + 1), cr(x + 1, y + 1)}) < r + 0.5f;
            }
        peaks_.clear();
        auto add = [&](float x, float z, float r, float h) { peaks_.push_back({x, z, x, z, r, h, h}); };
        auto join = [&](float x, float z, float x2, float z2, float r, float h, float h2) { peaks_.push_back({x, z, x2, z2, r, h, h2}); };
        for (int cy = 0; cy <= H; cy++)
            for (int cx = 0; cx <= W; cx++) {
                size_t i = static_cast<size_t>(cy * (W + 1) + cx);
                if (!corner_peak[i]) continue;
                float x = static_cast<float>(cx), z = static_cast<float>(cy), r = corner_r[i], h = corner_h[i];
                add(x, z, r, h);
                if (cx < W && corner_peak[i + 1] && corner_r[i + 1] == r) join(x, z, x + 1, z, r, h, corner_h[i + 1]);
                size_t j = i + static_cast<size_t>(W + 1);
                if (cy < H && corner_peak[j] && corner_r[j] == r) join(x, z, x, z + 1, r, h, corner_h[j]);
            }
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++) {
                size_t i = index(x, y);
                if (!tile_peak[i]) continue;
                float px = x + 0.5f, pz = y + 0.5f, r = tile_r[i], h = tile_h[i];
                add(px, pz, r, h);
                if (inside(x + 1, y) && tile_peak[index(x + 1, y)] && tile_r[index(x + 1, y)] == r)
                    join(px, pz, px + 1, pz, r, h, tile_h[index(x + 1, y)]);
                if (inside(x, y + 1) && tile_peak[index(x, y + 1)] && tile_r[index(x, y + 1)] == r)
                    join(px, pz, px, pz + 1, r, h, tile_h[index(x, y + 1)]);
            }
        // the peaks whose domes reach each tile
        near_.assign(in_.tiles.size(), {});
        for (size_t k = 0; k < peaks_.size(); k++) {
            const Peak& p = peaks_[k];
            float reach = p.r * MoundReach;
            int x0 = static_cast<int>(std::floor(std::min(p.x, p.x2) - reach)), x1 = static_cast<int>(std::floor(std::max(p.x, p.x2) + reach));
            int y0 = static_cast<int>(std::floor(std::min(p.z, p.z2) - reach)), y1 = static_cast<int>(std::floor(std::max(p.z, p.z2) + reach));
            for (int y = std::max(0, y0); y <= std::min(H - 1, y1); y++)
                for (int x = std::max(0, x0); x <= std::min(W - 1, x1); x++)
                    if (mound_at(x, y)) near_[index(x, y)].push_back(static_cast<uint32_t>(k));
        }
    }

    /// A mound's foot at a world point of its tile (x, y): the ground around it (the water's
    /// bed), blended across the tile from its corners.
    float mound_foot(int x, int y, float px, float pz) const {
        float f[4], sum = 0;
        int known = 0;
        for (int c = 0; c < 4; c++)
            if (!std::isnan(f[c] = foot_at(x + c % 2, y + c / 2))) sum += f[c], known++;
        for (float& c : f)
            if (std::isnan(c)) c = known ? sum / static_cast<float>(known) : in_.at(x, y).height;
        float u = clamp01(px - x), v = clamp01(pz - y);
        return lerp(lerp(f[0], f[1], u), lerp(f[2], f[3], u), v);
    }

    /// How far a world point lies from peak `p`, as a share of its dome's reach squared (1:
    /// the dome's edge), and in *s where along a ridge its nearest point is (0..1).
    static float peak_d2(const Peak& p, float px, float pz, float* s) {
        float ax = p.x2 - p.x, az = p.z2 - p.z, len2 = ax * ax + az * az;
        *s = len2 > 0 ? clamp01(((px - p.x) * ax + (pz - p.z) * az) / len2) : 0;
        float dx = px - (p.x + *s * ax), dz = pz - (p.z + *s * az);
        float reach = p.r * MoundReach;
        return (dx * dx + dz * dz) / (reach * reach);
    }

    /// A mound's height at a world point (tile-local coordinates) of its tile (x, y): its foot
    /// there (the ground around it, blended across the tile) and the highest of the domes of
    /// the peaks that reach it.
    float dome(int x, int y, float px, float pz) const {
        float foot = mound_foot(x, y, px, pz);
        float rise = 0;
        for (uint32_t k : near_[index(x, y)]) {
            const Peak& p = peaks_[k];
            float s, d2 = peak_d2(p, px, pz, &s);
            if (d2 >= 1) continue;
            // a paraboloid: a rounded top, steeper toward its foot
            float amp = std::min(std::max(0.f, lerp(p.h, p.h2, s) - foot), MoundSteep * p.r * MoundReach);
            rise = std::max(rise, (1 - d2) * amp);
        }
        return foot + rise;
    }

    /// The height of the highest peak whose dome reaches a world point of mound tile (x, y)
    /// (a big rock's middle stands higher than its edge tiles), or the tile's own.
    float mound_top(int x, int y, float px, float pz) const {
        float top = -1e9f;
        for (uint32_t k : near_[index(x, y)]) {
            const Peak& p = peaks_[k];
            float s, d2 = peak_d2(p, px, pz, &s);
            if (d2 < 1) top = std::max(top, lerp(p.h, p.h2, s));
        }
        return top > -1e8f ? top : in_.at(x, y).height;
    }

    // -- the shaped surface --

    /// Tile (x, y)'s surface at (u, v). The point's shaping depends on where it is, not on
    /// which tile asks, so neighbours that blend agree on their shared edge.
    Sample surface(int x, int y, float u, float v) const {
        const auto& t = in_.at(x, y);
        float px = x + u, pz = y + v;
        Sample s;
        s.pos = {px, floor_height(t), pz};
        if (t.kind != Kind::Free) return s;
        const TerrainStyle& st = style(t);
        float gx, gz;
        float h = base(x, y, u, v, &gx, &gz);
        float g = std::sqrt(gx * gx + gz * gz);
        s.slope = smoothstep(0.05f, 0.8f, g);

        // the hard edges nearby (those of the four tiles around the nearest corner):
        // shaping fades out toward them, and a rim drops toward lower ground beyond them
        int cx = static_cast<int>(std::lround(px)), cy = static_cast<int>(std::lround(pz));
        float nearest = 1e9f, bevel = 0;
        const float BevelReach = st.shape == Shape::Rounded ? 0.55f : 0.35f;
        const int nx[] = {0, 1, 0, -1}, ny[] = {-1, 0, 1, 0};   // north, east, south, west
        for (int ty = cy - 1; ty <= cy; ty++)
            for (int tx = cx - 1; tx <= cx; tx++) {
                const auto& a = in_.at(tx, ty);
                for (int e = 0; e < 4; e++) {
                    int bx = tx + nx[e], by = ty + ny[e];
                    const auto& b = in_.at(bx, by);
                    if (blends(a, b) || (a.kind == Kind::None && b.kind == Kind::None)) continue;
                    // the edge's segment, and the nearest point of it
                    bool vertical = nx[e] != 0;
                    float qx, qz;
                    if (vertical) {
                        qx = static_cast<float>(nx[e] > 0 ? tx + 1 : tx);
                        qz = std::clamp(pz, static_cast<float>(ty), ty + 1.f);
                    } else {
                        qx = std::clamp(px, static_cast<float>(tx), tx + 1.f);
                        qz = static_cast<float>(ny[e] > 0 ? ty + 1 : ty);
                    }
                    float d = std::hypot(px - qx, pz - qz);
                    nearest = std::min(nearest, d);
                    // which side of the edge the point is on; a rim drops toward the other
                    bool on_a = vertical ? (px - qx) * nx[e] <= 0 : (pz - qz) * ny[e] <= 0;
                    const TerrainTile& mine = on_a ? a : b;
                    const TerrainTile& other = on_a ? b : a;
                    if (mine.kind != Kind::Free || other.kind == Kind::None) continue;
                    int mx = on_a ? tx : bx, my = on_a ? ty : by;
                    float here = base(mx, my, clamp01(qx - mx), clamp01(qz - my));
                    int ox = on_a ? bx : tx, oy = on_a ? by : ty;
                    float there = base(ox, oy, clamp01(qx - ox), clamp01(qz - oy));
                    float drop = here - there;
                    if (drop > 0)
                        bevel = std::max(bevel, std::min(drop * 0.3f, 0.35f) * (1 - smoothstep(0.f, BevelReach, d)));
                }
            }
        float fade = smoothstep(0.f, 0.3f, nearest);
        h -= bevel;
        s.rim = std::max(s.rim, bevel > 0 ? 0.6f * (1 - smoothstep(0.f, BevelReach, nearest)) : 0.f);

        // the style's relief: horizontal pushes out of (or into) the slope, and some lift
        float a = st.relief * s.slope * fade, f = st.detail;
        float dx = g > 1e-5f ? -gx / g : 0, dz = g > 1e-5f ? -gz / g : 0;   // downhill: out of the cliff
        float push = 0, lift = 0;
        // the noise is drawn in world coordinates, so a cliff keeps its shape whichever map
        // it is built from (TerrainInput::origin)
        const float wx = px + in_.x0 + in_.origin[0], wh = h + in_.origin[1], wz = pz + in_.y0 + in_.origin[2];
        switch (st.shape) {
            case Shape::Creased: {   // vertical crevices: noise that changes fast sideways, slowly with height
                float n = std::fabs(noise(wx * f, wh * f * 0.25f, wz * f));
                push = a * (2.2f * std::sqrt(n) - 1.f);
                s.crease = 1 - smoothstep(0.f, 0.25f, n);
                break;
            }
            case Shape::Jagged: {    // sharper and deeper, with teeth along the top
                float n = std::fabs(noise(wx * f, wh * f * 0.3f, wz * f));
                push = a * (2.5f * n - 0.8f) * 1.3f;
                lift = a * 1.2f * std::pow(1 - n, 4.f) * s.slope;
                s.crease = 1 - smoothstep(0.f, 0.18f, n);
                break;
            }
            case Shape::Strata: {    // horizontal ledges: each band juts out at its foot
                float bands = st.bands > 0 ? static_cast<float>(st.bands) : 3.f;
                float b = wh * bands - std::floor(wh * bands);
                float n = noise(wx * f * 0.5f, wh * bands, wz * f * 0.5f);
                push = a * (1.2f * smoothstep(0.55f, 0.95f, 1 - b) - 0.6f + 0.35f * n);
                s.crease = smoothstep(0.6f, 0.9f, b);
                break;
            }
            case Shape::Rounded: {   // soft lumps
                float n = noise(wx * f * 0.6f, wh * f * 0.6f, wz * f * 0.6f);
                push = a * n;
                lift = a * 0.4f * n;
                s.crease = smoothstep(0.2f, 0.7f, -n) * 0.5f;
                break;
            }
            case Shape::Smooth: {    // no relief; streaks for colour only
                s.crease = smoothstep(0.3f, 0.9f, std::fabs(noise(wx * 6, wh * 0.5f, wz * 6)));
                break;
            }
        }
        s.pos = {px + dx * push, h + lift, pz + dz * push};

        // curvature of the unshaped ground: convex is a lip, concave a foot
        const float D = 0.2f;
        float k = (base_at(px + D, pz) + base_at(px - D, pz) + base_at(px, pz + D) + base_at(px, pz - D)) / 4 -
                  base_at(px, pz);
        s.rim = std::max(s.rim, smoothstep(0.015f, 0.08f, -k) * s.slope);
        s.hollow = smoothstep(0.015f, 0.1f, k);
        return s;
    }

    // -- output --
    uint32_t vertex(V3 p, V3 n, Colour c, const TerrainTile& t, float crease) {
        auto i = static_cast<uint32_t>(out_.vertex_count());
        out_.positions.insert(out_.positions.end(), {p.x + in_.x0, p.y, p.z + in_.y0});
        out_.normals.insert(out_.normals.end(), {n.x, n.y, n.z});
        out_.colours.insert(out_.colours.end(), {c.r, c.g, c.b});
        const TerrainStyle& st = style(t);
        bool rock = t.kind == Kind::Free;
        out_.attributes.insert(out_.attributes.end(), {rock ? static_cast<float>(st.shape) : -1.f, st.detail,
                                                       static_cast<float>(st.bands), crease});
        return i;
    }
    void triangle(uint32_t a, uint32_t b, uint32_t c) { out_.indices.insert(out_.indices.end(), {a, b, c}); }

    /// A vertex's colour. A free tile's level parts are its style's top where it's part of
    /// a slope, else its own ground (grass under trees).
    Colour colour(const TerrainTile& t, const Sample& s, V3 normal, bool detailed) const {
        if (t.kind == Kind::Flat) return ground_colour(s.pos.x, s.pos.z, t.top);
        if (t.kind == Kind::Water) return {0.12f, 0.16f, 0.26f};
        const TerrainStyle& st = style(t);
        float rock = smoothstep(0.03f, 0.18f, 1 - normal.y);   // a slope of 20° is rock, 35° all rock
        if (st.mound && t.kind == Kind::Free) {
            // a boulder is rock all over, lit pale toward its top as the game draws it (the
            // style's lip colour) and its own colour lower down, whatever its size
            int x = std::clamp(static_cast<int>(std::floor(s.pos.x)), 0, in_.width - 1);
            int y = std::clamp(static_cast<int>(std::floor(s.pos.z)), 0, in_.height - 1);
            float foot = mound_foot(x, y, s.pos.x, s.pos.z);
            float top = mound_top(x, y, s.pos.x, s.pos.z);
            float up = clamp01((s.pos.y - foot) / std::max(1e-3f, top - foot));
            Colour c = mix(st.face, st.lip, 0.85f * smoothstep(0.55f, 1.f, up));
            c = mix(c, st.crease, rock * s.crease * 0.5f);
            return scale(c, 1 - 0.25f * s.hollow);
        }
        // the level parts: the ground's colour where it's known, else the style's top on a slope
        Colour level = !in_.ground.empty() ? ground_colour(s.pos.x, s.pos.z, t.top) : detailed ? st.top : t.top;
        Colour c = mix(level, st.face, rock);
        c = mix(c, st.crease, rock * s.crease * (st.shape == Shape::Strata ? 0.4f : 0.5f));
        c = mix(c, st.lip, s.rim * 0.85f);
        return scale(c, 1 - 0.25f * s.hollow);
    }

    /// The surface of one tile: a grid of quads (one quad if nothing shapes it).
    void tile(int x, int y) {
        int n = detailed_[index(x, y)] ? std::max(1, in_.detail) : varied_[index(x, y)] ? GroundQuads : 1;
        size_t first = out_.vertex_count();
        std::vector<Sample> samples;
        samples.reserve(static_cast<size_t>((n + 1) * (n + 1)));
        for (int j = 0; j <= n; j++)
            for (int i = 0; i <= n; i++) samples.push_back(surface(x, y, static_cast<float>(i) / n, static_cast<float>(j) / n));
        for (const auto& s : samples) vertex(s.pos, {0, 0, 0}, {0, 0, 0}, in_.at(x, y), s.crease);
        auto at = [&](int i, int j) { return static_cast<uint32_t>(first + static_cast<size_t>(j * (n + 1) + i)); };
        for (int j = 0; j < n; j++)
            for (int i = 0; i < n; i++) {
                // split each quad along the diagonal that follows the slope better
                uint32_t a = at(i, j), b = at(i + 1, j), c = at(i, j + 1), d = at(i + 1, j + 1);
                if (std::fabs(py(a) - py(d)) <= std::fabs(py(b) - py(c))) {
                    triangle(a, b, d);
                    triangle(a, d, c);
                } else {
                    triangle(a, b, c);
                    triangle(b, d, c);
                }
            }
        surface_tiles_.push_back({x, y, first, n, std::move(samples)});
    }
    float py(uint32_t i) const { return out_.positions[i * 3 + 1]; }
    V3 pos(uint32_t i) const { return {out_.positions[i * 3], out_.positions[i * 3 + 1], out_.positions[i * 3 + 2]}; }

    /// Normals from the triangles, averaged over every vertex at the same place (so tiles
    /// that blend shade as one), then the colours, which depend on them.
    void weld_normals() {
        size_t nv = out_.vertex_count();
        std::vector<V3> acc(nv);
        for (size_t k = 0; k < out_.indices.size(); k += 3) {
            uint32_t a = out_.indices[k], b = out_.indices[k + 1], c = out_.indices[k + 2];
            V3 nrm = cross(pos(c) - pos(a), pos(b) - pos(a));   // clockwise from the front: up
            for (uint32_t i : {a, b, c}) acc[i] = acc[i] + nrm;
        }
        auto key = [&](size_t i) {
            auto q = [](float v) { return static_cast<int64_t>(std::lround(v * 4096)); };
            return (q(out_.positions[i * 3]) * 73856093) ^ (q(out_.positions[i * 3 + 1]) * 19349663) ^
                   (q(out_.positions[i * 3 + 2]) * 83492791);
        };
        std::unordered_map<int64_t, V3> shared;
        for (size_t i = 0; i < nv; i++) shared[key(i)] = shared[key(i)] + acc[i];
        for (const auto& st : surface_tiles_) {
            const auto& t = in_.at(st.x, st.y);
            for (size_t k = 0; k < st.samples.size(); k++) {
                size_t i = st.first + k;
                V3 nrm = shared[key(i)];
                float len = length(nrm);
                nrm = len > 1e-9f ? nrm * (1 / len) : V3{0, 1, 0};
                out_.normals[i * 3] = nrm.x, out_.normals[i * 3 + 1] = nrm.y, out_.normals[i * 3 + 2] = nrm.z;
                Colour c = colour(t, st.samples[k], nrm, st.n > 1);
                out_.colours[i * 3] = c.r, out_.colours[i * 3 + 1] = c.g, out_.colours[i * 3 + 2] = c.b;
            }
        }
    }

    /// A wall down from edge e (0 north, 1 east, 2 south, 3 west) of tile (x, y) to the
    /// neighbour's surface, where the neighbour doesn't blend with it and is lower.
    void skirt(int x, int y, int e) {
        const auto& t = in_.at(x, y);
        const int nx[] = {0, 1, 0, -1}, ny[] = {-1, 0, 1, 0};
        int ox = x + nx[e], oy = y + ny[e];
        const auto& o = in_.at(ox, oy);
        if (o.kind == Kind::None || blends(t, o)) return;
        int n = std::max(detailed_[index(x, y)] ? in_.detail : 1, inside(ox, oy) && detailed_[index(ox, oy)] ? in_.detail : 1);
        // along the edge, in the order that keeps the wall clockwise seen from the neighbour
        auto uv = [&](int k) -> std::pair<float, float> {
            float s = static_cast<float>(k) / n;
            switch (e) {
                case 0: return {1 - s, 0};
                case 1: return {1, 1 - s};
                case 2: return {s, 1};
                default: return {0, s};
            }
        };
        std::vector<float> top(static_cast<size_t>(n + 1)), bottom(top.size());
        bool any = false;
        for (int k = 0; k <= n; k++) {
            auto [u, v] = uv(k);
            top[static_cast<size_t>(k)] = surface(x, y, u, v).pos.y;
            bottom[static_cast<size_t>(k)] = surface(ox, oy, u - nx[e], v - ny[e]).pos.y - 0.02f;
            any |= top[static_cast<size_t>(k)] > bottom[static_cast<size_t>(k)] + 0.03f;
        }
        if (!any) return;
        V3 normal{static_cast<float>(nx[e]), 0, static_cast<float>(ny[e])};
        Colour wall = style(t).face, dark = mix(style(t).face, style(t).crease, 0.6f);
        for (int k = 0; k < n; k++) {
            size_t a = static_cast<size_t>(k), b = a + 1;
            if (top[a] <= bottom[a] && top[b] <= bottom[b]) continue;
            auto [u0, v0] = uv(k);
            auto [u1, v1] = uv(k + 1);
            float x0 = x + u0, z0 = y + v0, x1 = x + u1, z1 = y + v1;
            TerrainTile as_rock = t;
            as_rock.kind = Kind::Free;   // a wall is rock, whatever stands on top
            uint32_t ta = vertex({x0, top[a], z0}, normal, wall, as_rock, 0), tb = vertex({x1, top[b], z1}, normal, wall, as_rock, 0);
            uint32_t ba = vertex({x0, std::min(bottom[a], top[a]), z0}, normal, dark, as_rock, 0.5f);
            uint32_t bb = vertex({x1, std::min(bottom[b], top[b]), z1}, normal, dark, as_rock, 0.5f);
            triangle(ta, tb, bb);
            triangle(ta, bb, ba);
        }
    }

    struct SurfaceTile {
        int x, y;
        size_t first;
        int n;
        std::vector<Sample> samples;
    };

    const TerrainInput& in_;
    std::vector<float> corners_;
    std::vector<float> feet_;    // per corner: the ground other than a mound meeting there (NaN: none)
    std::vector<Peak> peaks_;    // the mounds' peaks (find_mounds)
    std::vector<std::vector<uint32_t>> near_;   // per tile: the peaks whose domes reach it
    static constexpr int GroundQuads = 4;   // quads along a tile's edge where its ground colour changes
    std::vector<bool> detailed_;
    std::vector<bool> varied_;
    std::vector<SurfaceTile> surface_tiles_;
    TerrainMesh out_;
};

}  // namespace

const TerrainTile& TerrainInput::at(int x, int y) const {
    static const TerrainTile none;
    if (x < 0 || y < 0 || x >= width || y >= height) return none;
    return tiles[static_cast<size_t>(y * width + x)];
}

namespace {

bool is_mound_tile(const TerrainInput& in, const TerrainTile& t) {
    return t.kind == Kind::Free && in.styles && t.style >= 0 && t.style < static_cast<int>(in.styles->size()) &&
           (*in.styles)[static_cast<size_t>(t.style)].mound;
}

/// The highest water among a tile's eight neighbours.
std::optional<float> water_beside(const TerrainInput& in, int x, int y) {
    std::optional<float> out;
    for (int dy = -1; dy <= 1; dy++)
        for (int dx = -1; dx <= 1; dx++) {
            const auto& o = in.at(x + dx, y + dy);
            if (o.kind == Kind::Water) out = std::max(out.value_or(o.height), o.height);
        }
    return out;
}

}  // namespace

std::optional<float> rock_foot(const TerrainInput& in, int x, int y) {
    const auto& t = in.at(x, y);
    if (t.kind != Kind::Free || !t.rock || is_mound_tile(in, t)) return std::nullopt;
    for (int dy = -1; dy <= 1; dy++)
        for (int dx = -1; dx <= 1; dx++)
            if (in.at(x + dx, y + dy).kind == Kind::Flat) return std::nullopt;
    auto w = water_beside(in, x, y);
    if (!w || t.height > *w + 1e-3f) return std::nullopt;
    return w;
}

std::optional<float> water_under(const TerrainInput& in, int x, int y) {
    if (is_mound_tile(in, in.at(x, y))) return water_beside(in, x, y);
    return rock_foot(in, x, y);
}

TerrainMesh build_terrain(const TerrainInput& in) {
    if (in.width <= 0 || in.height <= 0 || in.tiles.size() != static_cast<size_t>(in.width * in.height)) return {};
    // a rock's foot in the sea lies on the water's bed
    std::optional<TerrainInput> sunk;
    for (int y = 0; y < in.height; y++)
        for (int x = 0; x < in.width; x++)
            if (auto w = rock_foot(in, x, y)) {
                if (!sunk) sunk = in;
                sunk->tiles[static_cast<size_t>(y * in.width + x)].height = *w - in.water_depth;
            }
    return Builder(sunk ? *sunk : in).build();
}

}  // namespace emerald
