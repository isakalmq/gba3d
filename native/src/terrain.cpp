#include "terrain.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <unordered_map>

#include "terrain_corner.hpp"
#include "terrain_surfaces.hpp"
#include "terrain_cave.hpp"

namespace emerald {

namespace {

using Kind = TerrainTile::Kind;
using Shape = TerrainStyle::Shape;

// Allow for small changes in height from the rock relief at a level join.
constexpr float GroundTolerance = 0.05f;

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
    int ix = static_cast<int>(std::floor(x)), iy = static_cast<int>(std::floor(y)),
        iz = static_cast<int>(std::floor(z));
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
    float land_blend = 0; // the raised ground at the top of a coastal bank
    float slope = 0;    // how much of a slope the point is on, 0..1
    float crease = 0;   // 0..1: how deep in a crevice (or a strata band's shadow)
    float floor_blend = 0;
    float wall = -1; // mapped rock coverage, before relief
    Colour floor_colour{};
    float stone_cover = 0;  // coverage across joins between strata tiles
    float face_height = -1;  // from foot (0) to rim (1), negative outside a layered face
    float rim = 0;      // 0..1: on a convex edge (the light lip of a cliff)
    float hollow = 0;   // 0..1: at a slope's foot (darker)
};

class Builder {
public:
    explicit Builder(const TerrainInput& in)
        : in_(in),
          corners_(in,
                   [&](int x, int y) {
                       return blends(x, y - 1, x, y) && continuous_wall(in.at(x, y - 1)) &&
                              continuous_wall(in.at(x, y));
                   }),
          surfaces_(
              in, [&](const TerrainTile& t) { return ordinary_rock(t); }, [&](int x, int y) { return rising(x, y); }),
          contours_(in, [&](const TerrainTile& t) { return ordinary_rock(t); }) {
        small_.resize(in.tiles.size(), -1);
        for (int y = 0; y + 1 < in.height; ++y)
            for (int x = 0; x + 1 < in.width; ++x)
                if (in.at(x, y).sea_level || in.at(x, y).land_boulder) find_small_rock(x, y);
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
                            if (std::fabs(o.r - c.r) + std::fabs(o.g - c.g) + std::fabs(o.b - c.b) > 1e-3f)
                                varied_[index(x, y)] = true;
                        }
                }
        }
        std::vector<bool> needs(in.tiles.size(), false);
        for (int y = 0; y < in.height; y++)
            for (int x = 0; x < in.width; x++) needs[index(x, y)] = needs_detail(x, y);
        for (int y = 0; y < in.height; y++)
            for (int x = 0; x < in.width; x++) {
                if (surfaces_.samples_rim(x, y) || contours_.curved(x, y) || in.at(x, y).sea_level ||
                    in.at(x, y).land_boulder) {
                    detailed_[index(x, y)] = true;
                    continue;
                }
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
    size_t index(int x, int y) const {
        return static_cast<size_t>(y) * static_cast<size_t>(in_.width) + static_cast<size_t>(x);
    }
    float corner(int cx, int cy) const { return corners_.at(cx, cy).height; }
    const TerrainStyle& style(const TerrainTile& t) const {
        static const TerrainStyle plain;
        return in_.styles && t.style >= 0 && t.style < static_cast<int>(in_.styles->size()) ? (*in_.styles)[t.style]
                                                                                            : plain;
    }
    bool ordinary_rock(const TerrainTile& t) const {
        auto shape = style(t).shape;
        return shape != Shape::Strata && shape != Shape::Smooth;
    }
    bool continuous_wall(const TerrainTile& t) const {
        return !t.sea_level && !t.over_water && !t.land_boulder && ordinary_rock(t);
    }
    static int layer_count(const TerrainStyle& st) { return st.bands > 0 ? st.bands : 3; }

    // Whole ribs per tile keep the flat recess continuous at tile boundaries.
    static int ribs_per_tile(const TerrainStyle& st) {
        return std::max(1, static_cast<int>(std::round(st.detail / 2.5f)));
    }

    // The full-height core and the wider part share one flat front. Their
    // slanted sides each occupy one grid interval, with a recess at each end.
    struct Rib {
        static constexpr int Steps = 12;
        struct Span {
            int left, right;
            float projection(float u) const { return clamp01(std::min(u - left, right - u)); }
        };
        int id;
        Span wide, core;
        float extent, end;
        bool diagonal = false;

        Rib(int rib_id, int row) : id(rib_id) {
            // Both neighbours give space to the same gap. Local peaks
            // separate clusters without putting two large gaps around a rib.
            auto margin = [&](int edge) {
                float value = lattice(edge, row, 17);
                float adjacent = std::max(lattice(edge - 1, row, 17), lattice(edge + 1, row, 17));
                if (value <= adjacent) return value > 0 ? 2 : 1;
                return value - adjacent > 0.65f ? 5 : 3;
            };
            wide.left = margin(id);
            int right = margin(id + 1);
            // Reserve two ramps and at least four columns of flat front.
            if (wide.left + right > Steps - 6) {
                if (wide.left > right) --wide.left;
                else --right;
            }
            wide.right = Steps - right;
            core = wide;
            extent = lattice(id, row, 19);
            end = 0.5f + 0.17f * lattice(id, row, 23);
            if (std::abs(extent) > 0.86f) {
                core = {0, 0};  // occasional short ridge
            } else if (std::abs(extent) > 0.32f) {
                // Shorten just one side, leaving at least two flat intervals.
                float side = lattice(id, row, 29);
                int width = std::min(wide.right - wide.left - 4, 2 + static_cast<int>(std::round(2 * std::abs(side))));
                if (side > 0) core.left += width;
                else core.right -= width;
                diagonal = lattice(id, row, 31) < 0;
            }
        }
        // Slide the two corners of one flank together. Redistribute the
        // samples on the front and recess so neither the opposite flank
        // nor the tile boundary moves.
        float diagonal_offset(float u, float height) const {
            float across = clamp01((u - wide.left - 1) / (wide.right - wide.left - 2));
            float left = (core.left - wide.left) * clamp01(u / wide.left);
            float right = (core.right - wide.right) * clamp01((Steps - u) / (Steps - wide.right));
            return lerp(left, right, across) * (extent > 0 ? 1 - height : height);
        }

        float projection(float u, float height) const {
            float distance = extent > 0 ? height - end : end - height;
            return lerp(core.projection(u), wide.projection(u), clamp01(0.5f + distance / 0.24f));
        }
    };

    bool level_along(int x, int y, bool along_x) const {
        if (along_x) return corner(x, y) == corner(x + 1, y) && corner(x, y + 1) == corner(x + 1, y + 1);
        return corner(x, y) == corner(x, y + 1) && corner(x + 1, y) == corner(x + 1, y + 1);
    }

    // The row and column stay fixed when the map origin changes.
    Rib wall_rib(int x, int y, bool along_x, int ribs, int i) const {
        int tx = x + in_.x0 + static_cast<int>(in_.origin[0]);
        int tz = y + in_.y0 + static_cast<int>(in_.origin[2]);
        return along_x ? Rib(tx * ribs + i, tz) : Rib(tz * ribs + i, tx);
    }

    /// Whether the side between neighbouring tiles (ax, ay) and (bx, by) parts two rocks the
    /// game draws apart (TerrainTile::rock_edges, marked on either tile).
    bool cut(int ax, int ay, int bx, int by) const {
        int e = by < ay ? 0 : bx > ax ? 1 : by > ay ? 2 : 3;
        return (in_.at(ax, ay).rock_edges >> e & 1) || (in_.at(bx, by).rock_edges >> ((e + 2) % 4) & 1);
    }
    /// Whether the edge between neighbouring tiles is drawn as one surface: both free, of one
    /// style, and not two rocks the game draws apart.
    bool blends(int ax, int ay, int bx, int by) const {
        const auto &a = in_.at(ax, ay), &b = in_.at(bx, by);
        return a.kind == Kind::Free && b.kind == Kind::Free && a.style == b.style && a.sea_level == b.sea_level &&
               a.land_boulder == b.land_boulder && !cut(ax, ay, bx, by);
    }
    /// A quarter's ground colour (clamped to the region).
    const Colour& ground_quarter(int qx, int qy) const {
        qx = std::clamp(qx, 0, 2 * in_.width - 1), qy = std::clamp(qy, 0, 2 * in_.height - 1);
        return in_.ground[static_cast<size_t>(qy) * 2 * in_.width + qx];
    }
    /// The ground's colour at a point (tile-local coordinates): the quarters' colours blended
    /// between their centres on the same level. Never carry a cliff's low ground up to its rim.
    Colour ground_colour(V3 point, Colour own) const {
        float px = point.x, pz = point.z;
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
                if (t.stone_to_base || t.over_water || t.sea_level) continue;
                if (std::abs(t.height - point.y) > GroundTolerance) continue;
                float wgt = (i ? tx : 1 - tx) * (j ? tz : 1 - tz) + 1e-4f;
                const Colour& c = ground_quarter(ax, az);
                sum = {sum.r + c.r * wgt, sum.g + c.g * wgt, sum.b + c.b * wgt};
                total += wgt;
            }
        return total > 0 ? scale(sum, 1 / total) : own;
    }

    float floor_height(const TerrainTile& t) const {
        return t.kind == Kind::Water ? t.height - in_.water_depth : t.height;
    }

    bool rising(int x, int y) const {
        auto [lo, hi] = std::minmax({corner(x, y), corner(x + 1, y), corner(x, y + 1), corner(x + 1, y + 1)});
        return hi - lo > 1e-4f;
    }

    bool needs_detail(int x, int y) const {
        const auto& t = in_.at(x, y);
        if (t.kind != Kind::Free) return false;
        if (cliff_face(t) || t.recess || t.sea_level || t.coastal_base) return true;
        if (rising(x, y)) return true;
        const int nx[] = {0, 1, 0, -1}, ny[] = {-1, 0, 1, 0};
        for (int e = 0; e < 4; e++) {   // a rim to round off: toward lower ground, or another rock
            int ox = x + nx[e], oy = y + ny[e];
            const auto& o = in_.at(ox, oy);
            if (o.kind != Kind::None && !blends(x, y, ox, oy) &&
                (floor_height(o) < t.height - 1e-4f || cut(x, y, ox, oy)))
                return true;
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
        float steep = style(t).steepness, du, dv;
        float pu = profile(u, steep, &du), pv = profile(v, steep, &dv);
        float a = corner(x, y), b = corner(x + 1, y), c = corner(x, y + 1), d = corner(x + 1, y + 1);
        if (continuous_wall(t) && (corners_.sloping(x, y) || c > a || d > b)) {
            auto [left, dl] = corners_.column(x, y, v, pv, dv);
            auto [right, dr] = corners_.column(x + 1, y, v, pv, dv);
            if (gx) {
                *gx = (right - left) * du;
                *gz = lerp(dl, dr, pu);
            }
            return lerp(left, right, pu);
        }
        if (gx) {
            *gx = lerp(b - a, d - c, pv) * du;
            *gz = lerp(c - a, d - b, pu) * dv;
        }
        float h = lerp(lerp(a, b, pu), lerp(c, d, pu), pv);
        // The eased rock profile flattens near a dry corner. Let submerged
        // corners pull the foot under water at least linearly, so the last
        // strip of the wet tile cannot form a stone shelf beside the beach.
        if (t.over_water && t.coastal_base) {
            auto depth = [&](float height) { return std::max(0.f, *t.coastal_base - height); };
            auto submerged = [&](float sx, float sy) {
                return lerp(lerp(depth(a), depth(b), sx), lerp(depth(c), depth(d), sx), sy);
            };
            // Keep the rock relief driven by the original slope above.
            h -= std::max(0.f, submerged(u, v) - submerged(pu, pv));
        }
        return h;
    }

    /// Curvature follows the visible surface. At a shared edge floor() can
    /// select water, where the submerged bed would create a false hollow.
    float base_at(float px, float pz) const {
        int x = std::clamp(static_cast<int>(std::floor(px)), 0, in_.width - 1);
        int y = std::clamp(static_cast<int>(std::floor(pz)), 0, in_.height - 1);
        const auto& t = in_.at(x, y);
        return t.kind == Kind::Water ? t.height : base(x, y, px - x, pz - y);
    }

    // -- the shaped surface --

    // A closed 2x2 outline has one summit. Check all four sides so an
    // exposed tip of a longer ridge never gets its own, disconnected profile.
    struct Peak {
        float x, z, dx, dz, height, exponent, corner;
    };
    std::vector<Peak> peaks_;
    std::vector<int> small_;

    void find_small_rock(int x, int y) {
        const auto& first = in_.at(x, y);
        if (first.coastal_base) return;
        for (int j = y; j <= y + 1; ++j)
            for (int i = x; i <= x + 1; ++i) {
                const auto& t = in_.at(i, j);
                if (t.kind != Kind::Free || t.sea_level != first.sea_level || t.height != first.height ||
                    t.land_boulder != first.land_boulder)
                    return;
                int dx = i == x ? -1 : 1, dy = j == y ? -1 : 1;
                if (cut(i, j, i - dx, j) || cut(i, j, i, j - dy)) return;
                auto closed = [&](int a, int b) {
                    return cut(i, j, a, b) || (!first.land_boulder && in_.at(a, b).kind == Kind::Water);
                };
                if (!closed(i + dx, j) || !closed(i, j + dy)) return;
            }
        int wx = x + in_.x0 + int(in_.origin[0]), wz = y + in_.y0 + int(in_.origin[2]);
        auto seed = [&](int channel) { return lattice(wx, channel, wz); };
        int id = static_cast<int>(peaks_.size());
        peaks_.push_back({x + 1.f, y + 1.f, 0.21f * seed(1), 0.21f * seed(2), 1.09f + 0.17f * seed(3),
                          0.76f + 0.19f * seed(4), 0.39f + 0.18f * seed(5)});
        for (int j : {y, y + 1})
            for (int i : {x, x + 1}) small_[index(i, j)] = id;
    }

    Sample small_rock(const Peak& peak, float px, float pz, const TerrainTile& t) const {
        // Piecewise linear slopes meet at an offset apex. Each reaches zero
        // at the original boundary, even where another rock shares that edge.
        auto distance = [](float x, float offset) {
            return std::abs(x - offset) / (x < offset ? 1 + offset : 1 - offset);
        };
        float a = distance(px - peak.x, peak.dx), b = distance(pz - peak.z, peak.dz);
        float radius = std::max(a, b) + peak.corner * std::min(a, b);
        float rise = std::pow(clamp01(1 - radius), peak.exponent);
        float base = t.sea_level.value_or(t.height);
        float relief = t.land_boulder ? 1.f : t.height - base;
        float y = lerp(base - in_.water_depth * 0.35f, base + relief * peak.height, rise);
        Sample s;
        // Preserve the unclamped profile for a soft contact shadow just
        // outside the footprint, fading to zero before the next tile.
        s.hollow = 1 - smoothstep(base, base + 0.35f, y);
        if (t.land_boulder) {
            if (t.stone_ground) s.hollow *= smoothstep(0.f, 0.14f, rise);
            y = std::max(y, base);
            s.land_blend = 1 - smoothstep(0, 0.18f, y - base);
        }
        s.pos = {px, y, pz};
        s.rim = smoothstep(0.45f, 1, rise);
        return s;
    }

    // Sample the outline in world space. Combine perpendicular edge distances
    // to round convex corners. A cut is a shoreline on both sides. The compact
    // support (one tile) keeps shared samples independent of the requesting tile.
    Sample outcrop(float px, float pz, const TerrainTile& t) const {
        const float water = *t.sea_level;
        const auto& st = style(t);
        const float wx = px + in_.x0 + in_.origin[0], wz = pz + in_.y0 + in_.origin[2];
        // Tilt the interpolation between solved tiers, never the walkable surface.
        // Broad changes in the direction of the tilt give a ridge saddles and spurs.
        float lean = noise(wx * 0.32f, 17, wz * 0.32f);
        float crest = noise(wx * 0.46f, 31, wz * 0.46f);
        const bool bank = t.coastal_base || t.kind == Kind::Water;
        float distance = 1, horizontal = 1, vertical = 1, diagonal = 0;
        float side[2] = {}, sum = 0, weight = 0, plateau = 0, flat_height = 0;
        int cx = static_cast<int>(std::floor(px)), cy = static_cast<int>(std::floor(pz));
        for (int y = cy - 1; y <= cy + 1; ++y)
            for (int x = cx - 1; x <= cx + 1; ++x) {
                const auto& a = in_.at(x, y);
                float u = px - x, v = pz - y;
                if (bank) {
                    // Measure from the raised land, including its diagonal
                    // corners, so adjacent faces turn as a single shoulder.
                    if (a.sea_level || a.over_water || (a.kind != Kind::Flat && a.kind != Kind::Free) ||
                        a.height <= water)
                        continue;
                    float d = std::hypot(u - clamp01(u), v - clamp01(v));
                    if (v >= 0 && v <= 1) horizontal = std::min(horizontal, d);
                    if (u >= 0 && u <= 1) vertical = std::min(vertical, d);
                    if (d < distance) {
                        distance = d;
                        diagonal = std::min(std::abs(u - clamp01(u)), std::abs(v - clamp01(v)));
                        // A raised coastal tile can slope down to the sea
                        // along this very edge. Continue its actual profile.
                        flat_height = a.coastal_base ? base(x, y, clamp01(u), clamp01(v)) : a.height;
                    }
                    continue;
                }
                if (a.sea_level != t.sea_level || a.coastal_base || a.kind == Kind::Water) continue;
                float w = std::max(0.f, 1 - std::abs(u - 0.5f)) * std::max(0.f, 1 - std::abs(v - 0.5f));
                w *= (1 + 0.75f * lean * (u - 0.5f)) * (1 + 0.75f * crest * (v - 0.5f));
                sum += w * a.height;
                weight += w;
                float du = u - clamp01(u), dv = v - clamp01(v);
                if (a.kind == Kind::Flat) {
                    float blend = 1 - smoothstep(0, 0.4f, std::hypot(du, dv));
                    if (blend > plateau) {
                        plateau = blend;
                        flat_height = a.height;
                    }
                }
                for (int e = 0; e < 4; ++e) {
                    int ox = x + (e == 1) - (e == 3), oy = y + (e == 2) - (e == 0);
                    const auto& other = in_.at(ox, oy);
                    if (other.sea_level == t.sea_level && !cut(x, y, ox, oy)) continue;
                    // At a connection a shelf can meet higher land instead of sea.
                    if (!other.sea_level && (other.kind == Kind::Flat || other.kind == Kind::Free) &&
                        other.height >= a.height)
                        continue;
                    float d = e % 2 ? std::hypot(u - (e == 1), dv) : std::hypot(du, v - (e == 2));
                    side[e % 2] = std::max(side[e % 2], 1 - d);
                }
            }
        float grain = noise(wx * st.detail * 0.32f, 0, wz * st.detail * 0.32f);
        float edge = std::hypot(side[0], side[1]);
        if (bank) {
            // Soften the inside of a turn where two perpendicular banks meet.
            constexpr float radius = 0.36f;
            float join = clamp01(1 - std::abs(horizontal - vertical) / radius);
            distance = std::min(distance, std::min(horizontal, vertical) - radius * join * join / 4);
            // Keep the centre of a diagonal surfable tile below the waves.
            float width = 0.78f + 0.16f * crest + 0.06f * grain;
            width = lerp(width, 0.70f, smoothstep(0, 0.5f, diagonal));
            edge = smoothstep(0, width, distance);
            plateau = 1 - smoothstep(0, 0.32f, distance);
        }
        // Vary shoulder width and steepness independently. At a cut the
        // profile always sinks to the same submerged base on either side.
        float rise = clamp01(1 - edge * (1 + 0.56f * lean * (1 - clamp01(edge))));
        float exponent = 0.96f + 0.40f * grain;
        float top = bank ? flat_height : sum / weight;
        Sample s;
        float h = lerp(water - in_.water_depth * 0.35f, top, std::pow(rise, exponent));
        float shoulder = lerp(h + st.relief * (1.45f * crest + 0.55f * grain) * rise, flat_height, plateau);
        if (bank) s.land_blend = plateau;
        s.pos = {px, t.kind == Kind::Flat ? t.height : shoulder, pz};
        s.crease = 1 - smoothstep(0, 0.3f, std::abs(grain));
        s.rim = smoothstep(0.5f, 1, rise) * 0.65f;
        s.hollow = 1 - smoothstep(water, water + 0.35f, s.pos.y);
        return s;
    }

    // A passage can cut a short way into the same wall on either side.
    // Never lower a separate bank, a ledge at another level or walkable ground.
    bool beside_recess(int x, int y, int dx) const {
        const auto& t = in_.at(x, y);
        const auto& door = in_.at(x + dx, y);
        return door.recess && !t.recess && !t.land_boulder && t.height == door.height && !t.over_water &&
               t.coastal_base.value_or(t.height) == t.height && blends(x, y, x + dx, y);
    }

    /// Tile (x, y)'s surface at (u, v). The point's shaping depends on where it is, not on
    /// which tile asks, so neighbours that blend agree on their shared edge.
    Sample surface(int x, int y, float u, float v) const {
        Sample s = shape(x, y, u, v);
        const auto& t = in_.at(x, y);
        if (surfaces_.wall(x, y) || surfaces_.samples_rim(x, y)) {
            float h = t.sea_level ? s.pos.y : base(x, y, u, v);
            if (surfaces_.wall(x, y)) wall_material(s, x, y, {x + u, h, y + v});
            else {
                s.floor_blend = 1;
                s.floor_colour = ground_colour({x + u, t.height, y + v}, t.top);
                s.wall = t.stone_ground ? 1.f : 0.f;
            }
            float floor_weight = smoothstep(0.06f, 0.42f, surfaces_.rim_distance(x, y, x + u, y + v, h));
            s.floor_blend *= floor_weight;
            s.wall = 1 - (1 - s.wall) * floor_weight;
        }
        s.pos = s.pos + contours_.bend(x, y, u, v);
        return s;
    }

    // A mapped wall only meets ground where a real floor reaches it.
    // Measure against adjacent floor rectangles in the undeformed grid,
    // including the vertical distance so grass cannot cross a drop.
    void wall_material(Sample& s, int x, int y, V3 p) const {
        constexpr float width = 0.38f;
        float nearest = width * width;
        s.wall = 1;
        for (int j = y - 1; j <= y + 1; ++j)
            for (int i = x - 1; i <= x + 1; ++i) {
                const auto& floor = in_.at(i, j);
                if (floor.kind == Kind::Water || floor.kind == Kind::None || floor.fixed_outline || floor.recess ||
                    floor.sea_level || surfaces_.wall(i, j))
                    continue;
                V3 q{std::clamp(p.x, i + 0.f, i + 1.f), floor.height, std::clamp(p.z, j + 0.f, j + 1.f)};
                V3 d = p - q;
                float dist = d.x * d.x + d.z * d.z + 4 * d.y * d.y;
                if (dist >= nearest) continue;
                nearest = dist;
                // Sample inside the floor. The face may have inherited a
                // completely different ground class at its lower elevation.
                q.x = std::clamp(q.x, i + 0.25f, i + 0.75f);
                q.z = std::clamp(q.z, j + 0.25f, j + 0.75f);
                s.floor_colour = ground_colour(q, floor.top);
                s.wall = floor.stone_ground ? 1.f : 0.f;
            }
        s.floor_blend = 1 - smoothstep(0.04f, width, std::sqrt(nearest));
        if (s.wall == 0) s.wall = 1 - s.floor_blend;
    }

    void snap_beach(Sample& s, const TerrainTile& t, int x, int y, float u, float v) const {
        // Both sides of the wet/dry join must agree on the beach plane.
        // Even a small lift here exposes a triangular sliver of the wet
        // rock above the water next to the flat beach.
        if (t.coastal_base && s.pos.y > *t.coastal_base && s.pos.y <= *t.coastal_base + GroundTolerance) {
            auto joins_beach = [&](int tx, int ty) {
                const auto& other = in_.at(tx, ty);
                return other.coastal_base == t.coastal_base && other.over_water != t.over_water &&
                       !other.stone_to_base && !t.stone_to_base;
            };
            if ((u == 0 && joins_beach(x - 1, y)) || (u == 1 && joins_beach(x + 1, y)) ||
                (v == 0 && joins_beach(x, y - 1)) || (v == 1 && joins_beach(x, y + 1)))
                s.pos.y = *t.coastal_base;
        }
    }

    Sample shape(int x, int y, float u, float v) const {
        const auto& t = in_.at(x, y);
        float px = x + u, pz = y + v;
        Sample s;
        s.pos = {px, floor_height(t), pz};
        int peak = small_[index(x, y)];
        if (peak >= 0) return small_rock(peaks_[peak], px, pz, t);
        if (t.sea_level) {
            Sample wet = outcrop(px, pz, t);
            // Where a bank continues onto land, taper the submerged
            // profile into the same shared edge used by the dry face.
            if (t.coastal_base) {
                float distance = 1;
                for (int j = y - 1; j <= y + 1; ++j)
                    for (int i = x - 1; i <= x + 1; ++i) {
                        const auto& a = in_.at(i, j);
                        if (a.coastal_base != t.coastal_base || a.sea_level || a.style != t.style) continue;
                        distance = std::min(distance, std::hypot(px - i - clamp01(px - i), pz - j - clamp01(pz - j)));
                    }
                constexpr float join = 0.35f;
                if (distance < join) wet.pos.y = lerp(base(x, y, u, v), wet.pos.y, smoothstep(0, join, distance));
            }
            snap_beach(wet, t, x, y, u, v);
            return wet;
        }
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
                    if (blends(tx, ty, bx, by) || (a.kind == Kind::None && b.kind == Kind::None)) continue;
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
                    // A wall that rises beside a level opening (stairs)
                    // must meet the upper landing without a bevel cut into it.
                    if (other.kind == Kind::Flat && mine.height == other.height &&
                        (other.fixed_outline || surfaces_.wall(mx, my)))
                        continue;
                    float here = base(mx, my, clamp01(qx - mx), clamp01(qz - my));
                    int ox = on_a ? bx : tx, oy = on_a ? by : ty;
                    float there = base(ox, oy, clamp01(qx - ox), clamp01(qz - oy));
                    // Only the visible drop rounds the bank. Using the submerged bed
                    // here exposes a strip of rock under otherwise level trees.
                    float drop = here - (other.kind == Kind::Water ? other.height : there);
                    if (drop > 0)
                        bevel = std::max(bevel, std::min(drop * 0.3f, 0.35f) * (1 - smoothstep(0.f, BevelReach, d)));
                }
            }
        float fade = smoothstep(0.f, 0.3f, nearest);
        if (st.shape == Shape::Strata) {
            // The artwork repeats once per face tile, even on a half-height
            // drop. Measure before the bevel and any displacement.
            auto [lo, hi] = std::minmax({corner(x, y), corner(x + 1, y), corner(x, y + 1), corner(x + 1, y + 1)});
            if (hi > lo) s.face_height = clamp01((h - lo) / (hi - lo));
        }
        h -= bevel;
        s.rim = std::max(s.rim, bevel > 0 ? 0.6f * (1 - smoothstep(0.f, BevelReach, nearest)) : 0.f);

        // the style's relief: horizontal pushes out of (or into) the slope, and some lift
        float a = st.relief * s.slope * fade, f = st.detail;
        // Relief on a receding slope can fold its silhouette back over
        // itself in the elevated game view. Fade it toward the far rim.
        if (continuous_wall(t)) a *= 1 - smoothstep(0.f, 0.8f, gz);
        float dx = g > 1e-5f ? -gx / g : 0, dz = g > 1e-5f ? -gz / g : 0;   // downhill: out of the cliff
        float push = 0, lift = 0;
        // the noise is drawn in world coordinates, so a cliff keeps its shape whichever map
        // it is built from (TerrainInput::origin)
        const float wx = px + in_.x0 + in_.origin[0], wh = h + in_.origin[1], wz = pz + in_.y0 + in_.origin[2];
        switch (st.shape) {
            case Shape::Creased: {   // vertical crevices: noise that changes fast sideways, slowly with height
                f *= 0.32f;
                float n = std::fabs(noise(wx * f, wh * f * 0.25f, wz * f));
                push = a * (2.2f * std::sqrt(n) - 1.f);
                s.crease = 1 - smoothstep(0.f, 0.25f, n);
                break;
            }
            case Shape::Jagged: {    // sharper and deeper, with teeth along the top
                float n = std::fabs(noise(wx * f, wh * f * 0.3f, wz * f));
                push = a * (1.65f * n - 0.55f);
                lift = a * 0.95f * std::pow(1 - n, 3.f) * s.slope;
                s.crease = 1 - smoothstep(0.f, 0.18f, n);
                break;
            }
            case Shape::Strata: {
                // Align the profile breaks with mesh columns.
                // Vary the width and depth per rib, never across its flat face.
                int ribs = ribs_per_tile(st);
                auto relief_at = [&](bool along_x, float along) {
                    float phase = along * ribs;
                    int i = static_cast<int>(phase);
                    Rib rib = wall_rib(x, y, along_x, ribs, i);
                    float step = (phase - i) * Rib::Steps;
                    float depth = 1.20f + 0.38f * noise(rib.id, wh * 0.91f, 13);
                    if (rib.diagonal && s.face_height > 0 && s.face_height < 1 && level_along(x, y, along_x)) {
                        float offset = rib.diagonal_offset(step, s.face_height) / (Rib::Steps * ribs);
                        if (along_x) px += offset;
                        else pz += offset;
                        return rib.wide.projection(step) * depth;
                    }
                    return rib.projection(step, s.face_height) * depth;
                };
                float relief = dz * dz * relief_at(true, u) + dx * dx * relief_at(false, v);
                push = a * (0.8f * relief - 0.14f);
                s.rim = std::max(s.rim, 0.5f * s.slope);
                s.crease = 1 - clamp01(relief) * s.slope;
                break;
            }
            case Shape::Rounded: {   // soft lumps
                float n = noise(wx * f * 0.6f, wh * f * 0.45f, wz * f * 0.6f);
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

        s.pos.x +=
            cave_offset(x, u, v, t.recess, [&](int wall, int direction) { return beside_recess(wall, y, direction); });

        snap_beach(s, t, x, y, u, v);

        // curvature of the unshaped ground: convex is a lip, concave a foot
        const float D = 0.2f;
        float k = (base_at(px + D, pz) + base_at(px - D, pz) + base_at(px, pz + D) + base_at(px, pz - D)) / 4 -
                  base_at(px, pz);
        s.rim = std::max(s.rim, smoothstep(0.015f, 0.08f, -k) * s.slope);
        s.hollow = smoothstep(0.015f, 0.1f, k);
        // Keep the rock colour across level joins and inside corners. Only
        // blend to the surrounding ground where this formation actually ends.
        if (s.face_height >= 0) s.stone_cover = fade;
        return s;
    }

    // -- output --
    uint32_t vertex(V3 p, V3 n, Colour c, const TerrainTile& t, float crease, float face_height = 0) {
        auto i = static_cast<uint32_t>(out_.vertex_count());
        out_.positions.insert(out_.positions.end(), {p.x + in_.x0, p.y, p.z + in_.y0});
        out_.normals.insert(out_.normals.end(), {n.x, n.y, n.z});
        out_.colours.insert(out_.colours.end(), {c.r, c.g, c.b});
        const TerrainStyle& st = style(t);
        bool rock = t.kind == Kind::Free || t.sea_level;
        bool layered = rock && st.shape == Shape::Strata;
        float coverage = t.stone_ground ? 1.f : 0.f;
        out_.attributes.insert(
            out_.attributes.end(),
            {rock ? static_cast<float>(st.shape) : -1.f, layered ? 1 - crease : st.detail,
             layered ? static_cast<float>(layer_count(st)) : coverage, layered ? std::max(0.f, face_height) : crease});
        return i;
    }
    void triangle(uint32_t a, uint32_t b, uint32_t c) { out_.indices.insert(out_.indices.end(), {a, b, c}); }

    static Colour stone(const TerrainStyle& st, const Sample& s, float crown) {
        Colour c = mix(st.face, st.top, 0.24f + 0.76f * crown);
        c = mix(c, st.lip, 0.12f + 0.42f * s.rim);
        return mix(c, st.crease, s.crease * 0.065f + s.hollow * 0.13f);
    }

    static Colour wall_colour(const TerrainStyle& st, const Sample& s) {
        Colour rock = mix(st.face, st.top, 0.27f);
        rock = mix(rock, st.crease, 0.16f + 0.08f * s.crease + 0.11f * s.hollow);
        return mix(rock, st.top, 0.45f * s.rim);
    }

    /// A vertex's colour. A free tile's level parts are its style's top where it's part of
    /// a slope, else its own ground (grass under trees).
    Colour colour(const TerrainTile& t, const Sample& s, V3 normal, bool detailed) const {
        if (s.wall >= 0) return mix(wall_colour(style(t), s), s.floor_colour, s.floor_blend);
        if (t.stone_ground && t.kind == Kind::Free) {
            // The shelf and the wall are one stone. Let the normal do most
            // of the shading and keep a little occlusion at the foot.
            const auto& st = style(t);
            float slope = smoothstep(0.03f, 0.18f, 1 - normal.y);
            float crown = t.land_boulder ? smoothstep(0.f, 0.95f, s.pos.y - t.height) : 1 - slope;
            Colour c = mix(stone(st, s, crown), st.top, 0.6f);
            float floor = t.land_boulder ? s.land_blend : 1 - slope;
            if (floor > 0) c = mix(c, ground_colour(s.pos, t.top), floor);
            return scale(c, 1 - s.hollow * (t.land_boulder ? 0.095f : 0.035f));
        }
        if (t.sea_level || t.land_boulder) {
            // The same stone runs across the rock's summit and its sloping sides.
            const auto& st = style(t);
            float above = s.pos.y - t.sea_level.value_or(t.height);
            float crown = smoothstep(0.1f, 0.95f, above);
            float plane = smoothstep(0.35f, 1, normal.y);
            Colour rock = stone(st, s, crown * (0.66f + 0.34f * plane));
            if (s.land_blend > 0) return mix(rock, ground_colour(s.pos, t.land_boulder ? t.top : rock), s.land_blend);
            return rock;
        }
        if (t.coastal_base) {
            float above = s.pos.y - *t.coastal_base;
            Colour rock = stone(style(t), s, smoothstep(0.f, 1.f, above));
            if (t.over_water || t.stone_to_base) return rock;
            return above <= 0 ? ground_colour(s.pos, t.top) : rock;
        }
        if (t.kind == Kind::Flat) return ground_colour(s.pos, t.top);
        if (t.kind == Kind::Water) return {0.12f, 0.16f, 0.26f};
        const TerrainStyle& st = style(t);
        float rock = smoothstep(0.03f, 0.18f, 1 - normal.y);   // a slope of 20° is rock, 35° all rock
        // the level parts: the ground's colour where it's known, else the style's top on a slope
        Colour level = detailed ? st.top : t.top;
        if (!in_.ground.empty()) level = ground_colour(s.pos, level);
        if (s.face_height >= 0) {
            // The rib projection is mesh data. Light both sides of the same stone.
            Sample neutral = s;
            neutral.crease = 0.5f;
            Colour face = stone(st, neutral, 0.30f * (1 - rock));
            return mix(level, face, std::max(rock, s.stone_cover));
        }
        if (st.shape != Shape::Smooth) return mix(level, stone(st, s, 1 - rock), rock);
        Colour c = mix(level, st.face, rock);
        c = mix(c, st.crease, rock * s.crease * 0.5f);
        c = mix(c, st.lip, s.rim * 0.85f);
        return scale(c, 1 - 0.25f * s.hollow);
    }

    // Use the actual diagonal selected by tile(). Treat vertices on the
    // plane as submerged so a grazing triangle cannot add a spurious bank.
    void trace_waterline(size_t first, float water) {
        for (size_t k = first; k < out_.indices.size(); k += 3) {
            V3 hit[2];
            int count = 0;
            for (int e = 0; e < 3; ++e) {
                V3 a = pos(out_.indices[k + e]), b = pos(out_.indices[k + (e + 1) % 3]);
                if ((a.y > water) == (b.y > water)) continue;
                hit[count++] = a + (b - a) * ((water - a.y) / (b.y - a.y));
            }
            if (count == 2 && (hit[0].x != hit[1].x || hit[0].z != hit[1].z))
                out_.waterlines.push_back({hit[0].x, hit[0].z, hit[1].x, hit[1].z});
        }
    }

    int subdivisions(int x, int y) const {
        if (!detailed_[index(x, y)]) return 1;
        const auto& t = in_.at(x, y);
        if (!t.sea_level && !t.land_boulder && style(t).shape == Shape::Strata) {
            int steps = Rib::Steps * ribs_per_tile(style(t));
            return steps * std::max(1, (in_.detail + steps - 1) / steps);
        }
        // Resolve the curved footprint against an exposed floor.
        if (t.land_boulder && t.stone_ground) return std::max(1, in_.detail * 2);
        return std::max(1, in_.detail);
    }

    struct RibEdges {
        bool along_x = false;
        std::vector<uint32_t> split;
    };

    // Give each side of a sharp edge its own normal by copying the vertices
    // along that edge. Turning walls blend the two profiles and stay welded.
    RibEdges rib_edges(int x, int y, int n, std::vector<Sample>& samples) {
        const auto& t = in_.at(x, y);
        if (!detailed_[index(x, y)] || t.sea_level || t.land_boulder || style(t).shape != Shape::Strata) return {};
        bool along_x = level_along(x, y, true), along_z = level_along(x, y, false);
        if (along_x == along_z) return {};

        // A shorter section only needs a sharp edge where it actually projects.
        // Leave the flat part of the shared front and the ends of the wall welded.
        RibEdges edges{along_x, std::vector<uint32_t>(samples.size())};
        int stride = along_x ? 1 : n + 1;
        auto depth = [&](int k) { return along_x ? samples[k].pos.z : samples[k].pos.x; };
        for (int j = 1; j < n; ++j)
            for (int i = 1; i < n; ++i) {
                int k = j * (n + 1) + i;
                float before = depth(k) - depth(k - stride);
                float after = depth(k + stride) - depth(k);
                if (std::abs(after - before) < 1e-4f) continue;
                Sample s = samples[k];
                samples.push_back(s);
                edges.split[k] = vertex(s.pos, {}, {}, t, s.crease, s.face_height);
            }
        return edges;
    }

    // A cliff can end partway through a tile. Give triangles on the dry
    // floor their own vertices so the wall's normals and rock shader cannot
    // interpolate onto them. Keep positions identical along the join.
    void dry_floor(const TerrainTile& t, float base, size_t first, size_t first_index,
                   const std::vector<Sample>& samples) {
        std::vector<uint32_t> copies(samples.size());
        TerrainTile floor;
        floor.kind = Kind::Flat;
        for (size_t k = first_index; k < out_.indices.size(); k += 3) {
            auto* tri = out_.indices.data() + k;
            if (std::max({py(tri[0]), py(tri[1]), py(tri[2])}) > base + GroundTolerance) continue;
            for (int j = 0; j < 3; ++j) {
                auto& copy = copies[tri[j] - first];
                if (!copy) {
                    auto p = samples[tri[j] - first].pos;
                    copy = vertex(p, {0, 1, 0}, ground_colour(p, t.top), floor, 0);
                }
                tri[j] = copy;
            }
        }
    }

    /// The surface of one tile: a grid of quads (one quad if nothing shapes it).
    void tile(int x, int y) {
        int n = detailed_[index(x, y)] ? subdivisions(x, y) : varied_[index(x, y)] ? GroundQuads : 1;
        size_t first = out_.vertex_count(), first_index = out_.indices.size();
        std::vector<Sample> samples;
        const auto& tile = in_.at(x, y);
        if (tile.recess) {
            auto add = [&](Sample s) {
                samples.push_back(s);
                return vertex(s.pos, {}, {}, tile, s.crease, s.face_height);
            };
            auto inside = [&](float dx, float h, float dz, float shade) {
                auto i = add({{x + 0.5f + dx, tile.height + h, y + 0.5f + dz}});
                out_.shadows.push_back({i, shade});
                return i;
            };
            cave_patch(
                n, beside_recess(x - 1, y, 1), beside_recess(x + 1, y, -1),
                [&](float u, float v) { return add(surface(x, y, u, v)); }, inside,
                [&](uint32_t a, uint32_t b, uint32_t c) { triangle(a, b, c); });
            surface_tiles_.push_back({x, y, first, n, static_cast<size_t>(4 * n), std::move(samples)});
            return;
        }
        samples.reserve(static_cast<size_t>(n + 1) * static_cast<size_t>(n + 1));
        for (int j = 0; j <= n; j++)
            for (int i = 0; i <= n; i++)
                samples.push_back(surface(x, y, static_cast<float>(i) / n, static_cast<float>(j) / n));
        for (const auto& s : samples) vertex(s.pos, {0, 0, 0}, {0, 0, 0}, in_.at(x, y), s.crease, s.face_height);
        auto at = [&](int i, int j) { return static_cast<uint32_t>(first + static_cast<size_t>(j * (n + 1) + i)); };

        auto edges = rib_edges(x, y, n, samples);
        for (int j = 0; j < n; j++)
            for (int i = 0; i < n; i++) {
                // split each quad along the diagonal that follows the slope better
                uint32_t a = at(i, j), b = at(i + 1, j), c = at(i, j + 1), d = at(i + 1, j + 1);
                if (!edges.split.empty()) {
                    auto& other = edges.along_x ? c : b;
                    if (uint32_t copy = edges.split[a - first]) a = copy;
                    if (uint32_t copy = edges.split[other - first]) other = copy;
                }
                if (std::fabs(py(a) - py(d)) <= std::fabs(py(b) - py(c))) {
                    triangle(a, b, d);
                    triangle(a, d, c);
                } else {
                    triangle(a, b, c);
                    triangle(b, d, c);
                }
            }
        if (!cliff_face(tile) && tile.coastal_base && !tile.over_water && !tile.stone_to_base && !tile.sea_level)
            dry_floor(tile, *tile.coastal_base, first, first_index, samples);
        // Stone floors and boulders share a material and can shade continuously.
        else if (tile.land_boulder && !tile.stone_ground && small_[index(x, y)] >= 0)
            dry_floor(tile, tile.height, first, first_index, samples);
        if (auto water = tile.over_water ? tile.coastal_base : tile.sea_level) trace_waterline(first_index, *water);
        surface_tiles_.push_back({x, y, first, n, static_cast<size_t>((n + 1) * (n + 1)), std::move(samples)});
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
        // The extra vertices at rib corners deliberately shade independently.
        for (const auto& st : surface_tiles_)
            for (size_t i = st.first; i < st.first + st.shared; ++i) shared[key(i)] = shared[key(i)] + acc[i];
        for (const auto& st : surface_tiles_) {
            const auto& t = in_.at(st.x, st.y);
            for (size_t k = 0; k < st.samples.size(); k++) {
                size_t i = st.first + k;
                V3 nrm = k < st.shared ? shared[key(i)] : acc[i];
                float len = length(nrm);
                nrm = len > 1e-9f ? nrm * (1 / len) : V3{0, 1, 0};
                out_.normals[i * 3] = nrm.x, out_.normals[i * 3 + 1] = nrm.y, out_.normals[i * 3 + 2] = nrm.z;
                const auto& sample = st.samples[k];
                if (sample.wall >= 0) {
                    out_.attributes[4 * i + 1] = -2.f;
                    out_.attributes[4 * i + 2] = sample.wall;
                }
                Colour c = colour(sample.wall >= 0 ? surfaces_.material(st.x, st.y) : t, sample, nrm, st.n > 1);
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
        if (o.kind == Kind::None || blends(x, y, ox, oy)) return;
        int n = std::max(subdivisions(x, y), subdivisions(ox, oy));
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
            top[static_cast<size_t>(k)] = shape(x, y, u, v).pos.y;
            bottom[static_cast<size_t>(k)] = shape(ox, oy, u - nx[e], v - ny[e]).pos.y - 0.02f;
            any |= top[static_cast<size_t>(k)] > bottom[static_cast<size_t>(k)] + 0.03f;
        }
        if (!any) return;

        const auto& st = style(surfaces_.material(x, y));
        bool exposed = ordinary_rock(t);
        Colour wall = exposed ? wall_colour(st, {}) : st.shape == Shape::Smooth ? st.face : stone(st, {}, 0.f);
        Colour dark = mix(wall, st.crease, st.shape == Shape::Smooth ? 0.6f : 0.18f);
        for (int k = 0; k < n; k++) {
            size_t a = static_cast<size_t>(k), b = a + 1;
            if (top[a] <= bottom[a] && top[b] <= bottom[b]) continue;
            auto [u0, v0] = uv(k);
            auto [u1, v1] = uv(k + 1);
            auto p0 = V3{x + u0, 0, y + v0} + contours_.bend(x, y, u0, v0);
            auto p1 = V3{x + u1, 0, y + v1} + contours_.bend(x, y, u1, v1);
            V3 tangent = p1 - p0;
            V3 normal = V3{-tangent.z, 0, tangent.x} * (1.f / length(tangent));
            TerrainTile as_rock = t;
            if (exposed) as_rock.stone_ground = true;
            as_rock.kind = Kind::Free;   // a wall is rock, whatever stands on top
            uint32_t ta = vertex({p0.x, top[a], p0.z}, normal, wall, as_rock, 0, 1),
                     tb = vertex({p1.x, top[b], p1.z}, normal, wall, as_rock, 0, 1);
            uint32_t ba = vertex({p0.x, std::min(bottom[a], top[a]), p0.z}, normal, dark, as_rock, 0.5f);
            uint32_t bb = vertex({p1.x, std::min(bottom[b], top[b]), p1.z}, normal, dark, as_rock, 0.5f);
            triangle(ta, tb, bb);
            triangle(ta, bb, ba);
        }
    }

    struct SurfaceTile {
        int x, y;
        size_t first;
        int n;
        size_t shared;
        std::vector<Sample> samples;
    };

    const TerrainInput& in_;
    TerrainCorners corners_;
    TerrainSurfaces surfaces_;
    TerrainContours<V3> contours_;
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
    return tiles[static_cast<size_t>(y) * static_cast<size_t>(width) + static_cast<size_t>(x)];
}

TerrainMesh build_terrain(const TerrainInput& in) {
    if (in.width <= 0 || in.height <= 0 ||
        in.tiles.size() != static_cast<size_t>(in.width) * static_cast<size_t>(in.height))
        return {};
    return Builder(in).build();
}

}  // namespace emerald
