#include "terrain.hpp"

#include <algorithm>
#include <array>
#include <cmath>

#include "terrain_corner.hpp"
#include "terrain_fracture.hpp"
#include "terrain_normals.hpp"
#include "terrain_lips.hpp"
#include "terrain_ribs.hpp"
#include "terrain_surfaces.hpp"
#include "terrain_cave.hpp"

namespace emerald {

namespace {

using Surface = TerrainTile::Surface;
using Shape = TerrainStyle::Shape;

// a tile's sides, as its edges are numbered: north, east, south, west
constexpr int SideX[] = {0, 1, 0, -1}, SideY[] = {-1, 0, 1, 0};

// Allow for small changes in height from the rock relief at a level join.
constexpr float GroundTolerance = 0.05f;

/// A point of a tile's surface, with what colours it.
struct Sample {
    V3 pos;
    V3 unbent;          // before the contour bent it (TerrainContours): the tile it is of lies there
    float slope = 0;    // how much of a slope the point is on, 0..1
    float crease = 0;   // 0..1: how deep in a crevice (or a strata band's shadow)
    float shelf = 0;    // coverage of a level rock top up to its rounded shoulder
    float floor_blend = 0;
    float wall = -1; // mapped rock coverage, before relief
    Colour floor_colour{};
    bool crisp = false;  // the floor ends in a line there
    float face_height = -1;  // from foot (0) to rim (1), negative outside a layered face
    float rim = 0;      // 0..1: on a convex edge (the light lip of a cliff)
    float hollow = 0;   // 0..1: at a slope's foot (darker)
    std::optional<V3> normal;  // where the triangles' own would show how the mesh is cut
};

/// The sample a share t of the way from a to b.
Sample between(const Sample& a, const Sample& b, float t) {
    Sample s = a;
    s.pos = a.pos + (b.pos - a.pos) * t;
    s.unbent = a.unbent + (b.unbent - a.unbent) * t;
    for (float Sample::*part : {&Sample::slope, &Sample::crease, &Sample::shelf, &Sample::floor_blend, &Sample::wall,
                                &Sample::face_height, &Sample::rim, &Sample::hollow})
        s.*part = lerp(a.*part, b.*part, t);
    // only what shows of either ground
    const float ground = (1 - t) * a.floor_blend + t * b.floor_blend;
    if (ground > 0) s.floor_colour = mix(a.floor_colour, b.floor_colour, t * b.floor_blend / ground);
    if (a.normal && b.normal) s.normal = *a.normal + (*b.normal - *a.normal) * t;
    return s;
}

class Builder {
public:
    explicit Builder(const TerrainInput& in)
        : in_(in),
          far_(in),
          corners_(in,
                   [&](int x, int y) {
                       return blends(x, y - 1, x, y) && continuous_wall(in.at(x, y - 1)) &&
                              continuous_wall(in.at(x, y));
                   }),
          surfaces_(
              in, far_, [&](const TerrainTile& t) { return is_rock(t); }, [&](int x, int y) { return rising(x, y); }),
          contours_(in, far_, [&](const TerrainTile& t) { return is_rock(t); }) {
        openings_ = std::ranges::any_of(in.tiles, [](const auto& t) { return t.opening != Opening::None; });
        small_.resize(in.tiles.size(), -1);
        for (int y = 0; y + 1 < in.height; ++y)
            for (int x = 0; x + 1 < in.width; ++x) find_small_rock(x, y);
        detailed_.assign(in.tiles.size(), false);
        varied_.assign(in.tiles.size(), false);
        find_varied();
        std::vector<bool> needs(in.tiles.size(), false);
        for (int y = 0; y < in.height; y++)
            for (int x = 0; x < in.width; x++) needs[index(x, y)] = needs_detail(x, y);
        for (int y = 0; y < in.height; y++)
            for (int x = 0; x < in.width; x++) {
                const auto& t = in.at(x, y);
                if (surfaces_.samples_rim(x, y) || behind_lip(x, y) || contours_.curved(x, y) || t.standing_water() ||
                    t.surface == Surface::Boulder) {
                    detailed_[index(x, y)] = true;
                    continue;
                }
                if (!t.shaped()) continue;
                for (int dy = -1; dy <= 1 && !detailed_[index(x, y)]; dy++)
                    for (int dx = -1; dx <= 1; dx++)
                        if (inside(x + dx, y + dy) && needs[index(x + dx, y + dy)]) detailed_[index(x, y)] = true;
            }
    }

    TerrainMesh build() {
        for (int y = 0; y < in_.height; y++)
            for (int x = 0; x < in_.width; x++)
                if (in_.at(x, y).surface != Surface::None) tile(x, y);
        weld_normals();
        for (int y = 0; y < in_.height; y++)
            for (int x = 0; x < in_.width; x++)
                if (in_.at(x, y).surface != Surface::None)
                    for (int e = 0; e < 4; e++) skirt(x, y, e);
        for (int y = 0; y < in_.height; y++)
            for (int x = 0; x < in_.width; x++) trace_edge(x, y);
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
    /// Rock, whatever its style: a waterfall is the one slope that is not.
    bool is_rock(const TerrainTile& t) const { return style(t).shape != Shape::Smooth; }
    /// A wall whose slope carries on from tile to tile. The layers of a layered cliff start
    /// again on every tile, so each of its faces ends level instead.
    bool continuous_wall(const TerrainTile& t) const {
        return !t.sea_rock() && t.surface != Surface::Boulder && is_rock(t) && !layered_wall(t);
    }
    /// Drawn as ribs and recesses, unlike sea rock and boulders of the same style.
    bool layered_wall(const TerrainTile& t) const {
        return style(t).shape == Shape::Strata && !t.sea_rock() && t.surface != Surface::Boulder;
    }
    /// The tile whose rock shows on tile (x, y): behind a lip, the lip's.
    const TerrainTile& rock_at(int x, int y) const { return surfaces_.material(x, behind_lip(x, y) ? y + 1 : y); }
    static int layer_count(const TerrainStyle& st) { return st.bands > 0 ? st.bands : 3; }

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
        const auto &a = in_.at(ax, ay), &b = in_.at(bx, by);
        // A closed sea outline and an adjacent coastal wall can have
        // water at the same elevation without sharing a rock surface.
        if (a.standing_water() && b.standing_water() && (a.surface == Surface::Bank) != (b.surface == Surface::Bank))
            return true;
        return (a.rock_edges >> e & 1) || (b.rock_edges >> ((e + 2) % 4) & 1);
    }
    /// Whether the edge between neighbouring tiles is drawn as one surface: both shaped, of one
    /// style, and not two rocks the game draws apart.
    bool blends(int ax, int ay, int bx, int by) const {
        const auto &a = in_.at(ax, ay), &b = in_.at(bx, by);
        return a.shaped() && b.shaped() && a.style == b.style && a.standing_water() == b.standing_water() &&
               (a.surface == Surface::Boulder) == (b.surface == Surface::Boulder) && !far_.at(ax, ay).side &&
               !far_.at(bx, by).side && !cut(ax, ay, bx, by);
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
                if (t.is_water() || t.surface == Surface::None || t.bare()) continue;
                if (std::abs(t.drawn_level() - point.y) > GroundTolerance) continue;
                float wgt = (i ? tx : 1 - tx) * (j ? tz : 1 - tz) + 1e-4f;
                const Colour& c = ground_quarter(ax, az);
                sum = {sum.r + c.r * wgt, sum.g + c.g * wgt, sum.b + c.b * wgt};
                total += wgt;
            }
        return total > 0 ? scale(sum, 1 / total) : own;
    }

    bool crisp_ground(float px, float pz) const {
        if (in_.crisp.empty()) return false;
        int qx = std::clamp(static_cast<int>(px * 2), 0, 2 * in_.width - 1);
        int qy = std::clamp(static_cast<int>(pz * 2), 0, 2 * in_.height - 1);
        return in_.crisp[static_cast<size_t>(qy) * 2 * in_.width + qx] != 0;
    }

    float floor_height(const TerrainTile& t) const { return t.is_water() ? t.height - in_.water_depth : t.height; }
    /// The same as it is drawn: a step's model stands on a lower floor than the ground it ends.
    float drawn_floor(const TerrainTile& t) const { return t.step ? t.drawn_level() : floor_height(t); }

    bool rising(int x, int y) const {
        auto [lo, hi] = std::minmax({corner(x, y), corner(x + 1, y), corner(x, y + 1), corner(x + 1, y + 1)});
        return hi - lo > 1e-4f;
    }

    /// Whether rock beside level ground stands higher. The view shades the ground's vertices by it, and
    /// over one big quad that shade would spread across the whole tile.
    bool below_rock(int x, int y) const {
        const auto& t = in_.at(x, y);
        if (t.surface != Surface::Floor) return false;
        for (int oy = y - 1; oy <= y + 1; ++oy)
            for (int ox = x - 1; ox <= x + 1; ++ox)
                if (inside(ox, oy) && in_.at(ox, oy).shaped() &&
                    std::max({corner(ox, oy), corner(ox + 1, oy), corner(ox, oy + 1), corner(ox + 1, oy + 1)}) >
                        t.height + GroundTolerance)
                    return true;
        return false;
    }

    /// The tiles drawn in smaller quads, though nothing shapes them.
    void find_varied() {
        if (!in_.ground.empty()) {
            // a tile whose ground colour changes within it or toward a neighbour is drawn in
            // smaller quads, so the blend shows
            for (int y = 0; y < in_.height; y++)
                for (int x = 0; x < in_.width; x++) {
                    const Colour& c = ground_quarter(2 * x, 2 * y);
                    for (int qy = 2 * y - 1; qy <= 2 * y + 2 && !varied_[index(x, y)]; qy++)
                        for (int qx = 2 * x - 1; qx <= 2 * x + 2; qx++) {
                            const Colour& o = ground_quarter(qx, qy);
                            if (std::fabs(o.r - c.r) + std::fabs(o.g - c.g) + std::fabs(o.b - c.b) > 1e-3f)
                                varied_[index(x, y)] = true;
                        }
                }
        }
        for (int y = 0; y < in_.height; y++)
            for (int x = 0; x < in_.width; x++)
                if (below_rock(x, y)) varied_[index(x, y)] = true;
    }

    bool needs_detail(int x, int y) const {
        const auto& t = in_.at(x, y);
        if (!t.shaped()) return false;
        if (cliff_face(t) || t.surface == Surface::Recess || t.surface == Surface::Bank || t.sea_rock()) return true;
        if (rising(x, y)) return true;
        for (int e = 0; e < 4; e++) {   // a rim to round off: toward lower ground, or another rock
            int ox = x + SideX[e], oy = y + SideY[e];
            const auto& o = in_.at(ox, oy);
            if (o.surface != Surface::None && !blends(x, y, ox, oy) &&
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
        if (!t.shaped() && t.surface != Surface::Shoulder) {
            if (gx) *gx = *gz = 0;
            return drawn_floor(t);
        }
        if (const auto& far = far_.at(x, y); far.side) {
            const float low = corner(far.side > 0 ? x + 1 : x, y), drop = low - far.level;
            if (gx) {
                constexpr float e = 0.01f;
                *gx = drop * (far.fall(u + e, v) - far.fall(u - e, v)) / (2 * e);
                *gz = drop * (far.fall(u, v + e) - far.fall(u, v - e)) / (2 * e);
            }
            return far.level + drop * far.fall(u, v);
        }
        float steep = style(t).steepness, du, dv;
        float pu = profile(u, steep, &du), pv = profile(v, steep, &dv);
        float a = corner(x, y), b = corner(x + 1, y), c = corner(x, y + 1), d = corner(x + 1, y + 1);
        if (continuous_wall(t)) {
            auto [left, dl] = corners_.column(x, y, v, pv, dv);
            auto [right, dr] = corners_.column(x + 1, y, v, pv, dv);
            // A flank ending at an exposed rim spans the whole last
            // edge. Blend back into the shelf profile on the next row.
            float twist = 0;
            if (y > 0 && a != b && in_.at(x, y - 1).walkable() && cliff_face(t)) {
                float slope;
                float crest = profile(u, 1, &slope);
                twist = (pu - crest) * dv;
                pu = lerp(crest, pu, pv);
                du = lerp(slope, du, pv);
            }
            if (gx) {
                *gx = (right - left) * du;
                *gz = lerp(dl, dr, pu) + (right - left) * twist;
            }
            return lerp(left, right, pu);
        }
        if (gx) {
            *gx = lerp(b - a, d - c, pv) * du;
            *gz = lerp(c - a, d - b, pu) * dv;
        }
        return lerp(lerp(a, b, pu), lerp(c, d, pu), pv);
    }

    float lip_top(int x, int y) const {
        const auto& s = in_.at(x, y + 1);
        return s.shaped() ? std::max(corner(x, y + 1), corner(x + 1, y + 1)) : s.height;
    }
    bool behind_lip(int x, int y) const {
        return inside(x, y) && inside(x, y + 1) && NorthLip::behind(in_, x, y, lip_top(x, y));
    }

    /// How far up the slope behind a northern lip a point is, 0 to 1 (NorthLip).
    float lip_rise(int x, int y, float u, float v) const {
        const auto& t = in_.at(x, y);
        const float high = lip_top(x, y);
        return NorthLip::rise(u, v, [&](int e) -> std::optional<float> {
            const int beside = e ? x + 1 : x - 1;
            const auto& n = in_.at(beside, y);
            if (n.surface == Surface::None || n.pinned || far_.at(beside, y).side) return std::nullopt;
            // the foot of a face, which rises to the same corner over its whole tile
            if (n.shaped()) return clamp01((base(beside, y, 1.f - e, v) - t.height) / (high - t.height));
            if (n.height > t.height || behind_lip(beside, y)) return std::nullopt;
            return 0.f;
        });
    }

    /// Curvature follows the visible surface. At a shared edge floor() can
    /// select water, where the submerged bed would create a false hollow.
    float base_at(float px, float pz) const {
        int x = std::clamp(static_cast<int>(std::floor(px)), 0, in_.width - 1);
        int y = std::clamp(static_cast<int>(std::floor(pz)), 0, in_.height - 1);
        const auto& t = in_.at(x, y);
        return t.is_water() ? t.height : base(x, y, px - x, pz - y);
    }

    /// The surface that shows at a point of a tile: over the bed, the water's. Where higher water lies beside
    /// it the water comes down from there across the tile (a waterfall).
    float visible(int x, int y, float u, float v) const {
        const auto& t = in_.at(x, y);
        if (!t.is_water()) return base(x, y, u, v);
        const float away[] = {v, 1 - u, 1 - v, u};
        float level = t.height;
        for (int e = 0; e < 4; ++e)
            if (const auto& n = in_.at(x + SideX[e], y + SideY[e]); n.is_water() && n.height > t.height)
                level = std::max(level, lerp(n.height, t.height, away[e]));
        return level;
    }

    // -- the shaped surface --

    // A closed 2x2 outline has one summit. Check all four sides so an
    // exposed tip of a longer ridge never gets its own, disconnected profile.
    struct Peak {
        float x, z, dx, dz, height, cut, corner;
    };
    std::vector<Peak> peaks_;
    std::vector<int> small_;

    void find_small_rock(int x, int y) {
        const auto& first = in_.at(x, y);
        if (first.surface != Surface::Boulder && !first.sea_rock()) return;
        for (int j = y; j <= y + 1; ++j)
            for (int i = x; i <= x + 1; ++i) {
                const auto& t = in_.at(i, j);
                if (!t.shaped() || t.standing_water() != first.standing_water() || t.height != first.height ||
                    (t.surface == Surface::Boulder) != (first.surface == Surface::Boulder))
                    return;
                int dx = i == x ? -1 : 1, dy = j == y ? -1 : 1;
                if (cut(i, j, i - dx, j) || cut(i, j, i, j - dy)) return;
                auto closed = [&](int a, int b) {
                    return cut(i, j, a, b) || (first.surface != Surface::Boulder && in_.at(a, b).is_water());
                };
                if (!closed(i + dx, j) || !closed(i, j + dy)) return;
            }
        int wx = x + in_.x0 + int(in_.origin[0]), wz = y + in_.y0 + int(in_.origin[2]);
        auto seed = [&](int channel) { return lattice(wx, channel, wz); };
        int id = static_cast<int>(peaks_.size());
        peaks_.push_back({x + 1.f, y + 1.f, 0.21f * seed(1), 0.21f * seed(2), 1.09f + 0.17f * seed(3), seed(4),
                          0.39f + 0.23f * seed(5)});
        for (int j : {y, y + 1})
            for (int i : {x, x + 1}) small_[index(i, j)] = id;
    }

    // Keep bed depth out of the visible profile. Only the contact
    // band at the bottom of the rock continues below the water plane.
    float submerged_height(float height, float water, float wet = 1) const {
        // The beach join snaps to the water plane. Carry that plane under
        // the adjacent shallow corner, or a finer mesh reveals a thin shelf
        // before the depth has ramped up. Keep dry and fully wet edges fixed.
        const float foot = std::max(0.f, height - water);
        const float corner = smoothstep(0, 0.075f, wet) * (1 - smoothstep(0.2f, 0.8f, wet));
        height -= foot * corner * (1 - smoothstep(0.7f * GroundTolerance, GroundTolerance, foot));
        return height - in_.water_depth * 0.35f * wet * (1 - smoothstep(water, water + GroundTolerance, height));
    }

    /// A rock standing apart from the walls, on the ground or in the water at `base`: the
    /// caller's outline says how high it is here, and its foot is the same for all of them.
    Sample raised(const TerrainTile& t, V3 pos, float base) const {
        Sample s;
        if (t.sea_rock()) pos.y = submerged_height(pos.y, base);
        if (t.walkable()) pos.y = t.height;
        s.pos = pos;
        s.hollow = 1 - smoothstep(base, base + 0.35f, pos.y);
        return s;
    }

    Sample small_rock(const Peak& peak, float px, float pz, const TerrainTile& t) const {
        // The side planes lean toward an offset summit. Each reaches zero
        // at the original boundary, even where another rock shares that edge.
        auto distance = [](float x, float offset) {
            return std::abs(x - offset) / (x < offset ? 1 + offset : 1 - offset);
        };
        float a = distance(px - peak.x, peak.dx), b = distance(pz - peak.z, peak.dz);
        float radius = std::max(a, b) + peak.corner * std::min(a, b);
        float rise = cut_peak(radius, peak.cut, {px - peak.x, 0, pz - peak.z}, {peak.dx, 0, peak.dz});
        const bool boulder = t.surface == Surface::Boulder;
        const float base = boulder ? t.height : t.foot;
        const float relief = boulder ? 1.f : t.height - base;
        Sample s = raised(t, {px, base + relief * peak.height * rise, pz}, base);
        if (boulder) {
            if (t.stone_ground) {
                // Follow the cut outline and fade before the neighbouring tile.
                s.hollow *= (1 - smoothstep(0.95f, 1.17f, radius)) * (1 - smoothstep(0.88f, 1.f, std::max(a, b)));
            }
            s.floor_blend = 1 - smoothstep(0, 0.18f, s.pos.y - base);
        }
        s.rim = smoothstep(0.45f, 1, rise);
        return s;
    }

    // Sample the outline in world space. Combine perpendicular edge distances
    // to round convex corners. A cut is a shoreline on both sides. The compact
    // support (one tile) keeps shared samples independent of the requesting tile.
    Sample outcrop(float px, float pz, const TerrainTile& t) const {
        const float water = t.foot;
        const auto& st = style(t);
        const float wx = px + in_.x0 + in_.origin[0], wz = pz + in_.y0 + in_.origin[2];
        // Tilt the interpolation between solved tiers, never the walkable surface.
        // Broad changes in the direction of the tilt give a ridge saddles and spurs.
        float lean = noise(wx * 0.32f, 17, wz * 0.32f);
        float crest = noise(wx * 0.46f, 31, wz * 0.46f);
        float side[2] = {}, sum = 0, weight = 0, plateau = 0, flat_height = 0;
        float landing = 0, landing_height = 0;
        int cx = static_cast<int>(std::floor(px)), cy = static_cast<int>(std::floor(pz));
        for (int y = cy - 1; y <= cy + 1; ++y)
            for (int x = cx - 1; x <= cx + 1; ++x) {
                const auto& a = in_.at(x, y);
                float u = px - x, v = pz - y;
                if (!a.sea_rock() || a.foot != t.foot) continue;
                float w = std::max(0.f, 1 - std::abs(u - 0.5f)) * std::max(0.f, 1 - std::abs(v - 0.5f));
                w *= (1 + 0.75f * lean * (u - 0.5f)) * (1 + 0.75f * crest * (v - 0.5f));
                sum += w * a.height;
                weight += w;
                float du = u - clamp01(u), dv = v - clamp01(v);
                if (a.surface != Surface::Outcrop) {
                    float blend = 1 - smoothstep(0, 0.4f, std::hypot(du, dv));
                    if (a.surface == Surface::Landing && blend > landing) {
                        landing = blend;
                        landing_height = a.height;
                    }
                    if (blend > plateau) {
                        plateau = blend;
                        flat_height = a.height;
                    }
                }
                for (int e = 0; e < 4; ++e) {
                    int ox = x + SideX[e], oy = y + SideY[e];
                    const auto& other = in_.at(ox, oy);
                    if (other.standing_water() == t.foot && !cut(x, y, ox, oy)) continue;
                    // At a connection a shelf can meet higher land instead of sea.
                    if (!other.standing_water() && (other.walkable() || other.shaped()) && other.height >= a.height)
                        continue;
                    float d = e % 2 ? std::hypot(u - (e == 1), dv) : std::hypot(du, v - (e == 2));
                    side[e % 2] = std::max(side[e % 2], 1 - d);
                }
            }
        float grain = noise(wx * st.detail * 0.32f, 0, wz * st.detail * 0.32f);
        float edge = std::hypot(side[0], side[1]);
        // A shelf ends one tile from the cut, just like a land face.
        // Lean affects the tiers inland, never the run of the exposed rock.
        float rise = 1 - clamp01(edge);
        float top = sum / weight;
        // Flatten the crown before tapering to the outline. A diagonal
        // contact with water still has to reach the waterline, even
        // when the shelf covers this sample. Only a landing pins height.
        float crown = lerp(top + st.relief * (1.45f * crest + 0.55f * grain), flat_height, plateau);
        Sample s = raised(t, {px, lerp(lerp(water, crown, rise), landing_height, landing), pz}, water);
        s.crease = 1 - smoothstep(0, 0.3f, std::abs(grain));
        s.shelf = plateau * smoothstep(0.55f, 1.f, rise);
        s.rim = smoothstep(0.5f, 1, rise) * 0.65f;
        return s;
    }

    // A passage can cut a short way into the same wall on either side.
    // Never lower a separate bank, a ledge at another level or walkable ground.
    bool beside_recess(int x, int y, int dx) const {
        const auto& t = in_.at(x, y);
        const auto& door = in_.at(x + dx, y);
        return door.surface == Surface::Recess && t.surface != Surface::Recess && t.height == door.height &&
               t.ground_level() == t.height && blends(x, y, x + dx, y);
    }

    /// Tile (x, y)'s surface at (u, v). The point's shaping depends on where it is, not on
    /// which tile asks, so neighbours that blend agree on their shared edge.
    Sample surface(int x, int y, float u, float v) const {
        Sample s = shape(x, y, u, v);
        const auto& t = in_.at(x, y);
        if (surfaces_.wall(x, y) || surfaces_.samples_rim(x, y)) {
            float h = t.standing_water() ? s.pos.y : base(x, y, u, v);
            // Only the contact changes. An isolated peak blends into
            // its own supporting floor, a cliff into adjacent land.
            if (t.surface == Surface::Boulder) {
                s.floor_colour = ground_colour({x + u, t.height, y + v}, t.top);
                if (t.stone_ground) s.floor_colour = scale(s.floor_colour, 1 - 0.16f * s.hollow);
                s.crisp = !t.stone_ground && crisp_ground(x + u, y + v);
                s.wall = t.stone_ground ? 1.f : 1 - s.floor_blend;
            } else if (surfaces_.wall(x, y)) wall_material(s, x, y, {x + u, h, y + v});
            else {
                s.floor_blend = 1;
                s.floor_colour = ground_colour({x + u, t.height, y + v}, t.top);
                s.wall = t.stone_ground ? 1.f : 0.f;
                s.crisp = !t.stone_ground && crisp_ground(x + u, y + v);
            }
            float floor_weight = smoothstep(0.06f, 0.42f, surfaces_.rim_distance(x, y, x + u, y + v, h));
            s.floor_blend *= floor_weight;
            s.wall = 1 - (1 - s.wall) * floor_weight;
        }
        if (behind_lip(x, y)) lip_material(s, x, y, u, v);
        s.unbent = s.pos;
        s.pos = s.pos + contours_.bend(x, y, u, v);
        return s;
    }

    /// The slope behind a lip is the lip's rock, down to the ground or into the water.
    void lip_material(Sample& s, int x, int y, float u, float v) const {
        const auto& t = in_.at(x, y);
        const float low = floor_height(t), drop = lip_top(x, y) - low;
        if (s.wall < 0) s.wall = t.stone_ground ? 1.f : 0.f, s.floor_blend = 1;
        if (t.is_water()) {
            s.wall = 1, s.floor_blend = 0;
            return;
        }
        s.floor_colour = ground_colour({x + u, t.height, y + v}, t.top);
        s.crisp = !t.stone_ground && crisp_ground(x + u, y + v);
        if (s.crisp) {
            // the line lies at the slope's foot, and fades where the lip itself comes down
            const float line = clamp01(0.5f - 3 * (v - (1 - NorthLip::Run)));
            const float top = (shape(x, y + 1, u, 0).pos.y - low) * lip_rise(x, y, u, 1);
            const float up = (s.pos.y - low) / drop;
            s.floor_blend *= std::min(lerp(1, line, smoothstep(0.1f * drop, 0.5f * drop, top)), clamp01(1 - 5 * up));
        } else s.floor_blend *= 1 - smoothstep(0.f, 0.35f, (s.pos.y - low) / drop);
        s.wall = t.stone_ground ? 1.f : 1 - s.floor_blend;
    }

    // A mapped wall only meets ground where a real floor reaches it.
    // Measure against adjacent floor rectangles in the undeformed grid,
    // including the vertical distance so grass cannot cross a drop.
    void wall_material(Sample& s, int x, int y, V3 p) const {
        constexpr float width = 0.38f;
        float nearest = width * width;
        s.wall = 1;
        const auto& own = in_.at(x, y);
        // The ground on top reaches out over a far corner, to its rim.
        const auto& far = far_.at(x, y);
        const float beyond = far.side ? std::max(0.f, far.out(p.x - x, p.z - y) - 1) : 0;
        for (int j = y - 1; j <= y + 1; ++j)
            for (int i = x - 1; i <= x + 1; ++i) {
                const auto& floor = in_.at(i, j);
                if (floor.is_water() || floor.surface == Surface::None || floor.pinned) continue;
                // The ground runs on around a boulder's foot.
                if (surfaces_.wall(i, j) && floor.surface != Surface::Boulder) continue;
                V3 q{std::clamp(p.x, i + 0.f, i + 1.f), floor.height, std::clamp(p.z, j + 0.f, j + 1.f)};
                V3 d = p - q;
                const bool top = far.side && floor.height == far.level;
                float dist = (top ? beyond * beyond : d.x * d.x + d.z * d.z) + 4 * d.y * d.y;
                if (dist >= nearest) continue;
                nearest = dist;
                // At the wall's own level its tile knows the ground at its foot, as the artwork
                // shows it there: the grass between a path and the rock. Elsewhere, and where that
                // is only the wall's stone, sample inside the floor: the face may have inherited a
                // completely different ground class at its lower elevation.
                if (own.height == floor.height && !own.stone_ground) q.x = p.x, q.z = p.z;
                else {
                    q.x = std::clamp(q.x, i + 0.25f, i + 0.75f);
                    q.z = std::clamp(q.z, j + 0.25f, j + 0.75f);
                }
                s.floor_colour = ground_colour(q, floor.top);
                s.wall = floor.stone_ground ? 1.f : 0.f;
                s.crisp = !floor.stone_ground && crisp_ground(q.x, q.z);
            }
        // the line of a crisp floor lies a tenth of a tile up the wall, where the share is a half
        constexpr float line = 0.2f;
        s.floor_blend =
            s.crisp ? clamp01(1 - std::sqrt(nearest) / line) : 1 - smoothstep(0.04f, width, std::sqrt(nearest));
        if (s.wall == 0) s.wall = 1 - s.floor_blend;
    }

    /// The hard edges around a point: how far the nearest is, and how much the rim there drops
    /// toward the lower ground beyond it.
    struct Rim {
        float nearest = 1e9f, bevel = 0;
    };
    // The edges of the four tiles around the nearest corner are the ones in reach.
    Rim rim_at(float px, float pz, float reach) const {
        int cx = static_cast<int>(std::lround(px)), cy = static_cast<int>(std::lround(pz));
        Rim rim;
        // How far the nearest floor at the wall's own height is. The bevel ends before it, so that the crest
        // runs on into the floor's lip without a notch.
        float flush = reach;
        for (int ty = cy - 1; ty <= cy; ty++)
            for (int tx = cx - 1; tx <= cx; tx++) {
                const auto& a = in_.at(tx, ty);
                for (int e = 0; e < 4; e++) {
                    int bx = tx + SideX[e], by = ty + SideY[e];
                    const auto& b = in_.at(bx, by);
                    if (blends(tx, ty, bx, by) || (a.surface == Surface::None && b.surface == Surface::None)) continue;
                    // the edge's segment, and the rim.nearest point of it
                    bool vertical = SideX[e] != 0;
                    float qx, qz;
                    if (vertical) {
                        qx = static_cast<float>(SideX[e] > 0 ? tx + 1 : tx);
                        qz = std::clamp(pz, static_cast<float>(ty), ty + 1.f);
                    } else {
                        qx = std::clamp(px, static_cast<float>(tx), tx + 1.f);
                        qz = static_cast<float>(SideY[e] > 0 ? ty + 1 : ty);
                    }
                    float d = std::hypot(px - qx, pz - qz);
                    rim.nearest = std::min(rim.nearest, d);
                    // which side of the edge the point is on; a rim drops toward the other
                    bool on_a = vertical ? (px - qx) * SideX[e] <= 0 : (pz - qz) * SideY[e] <= 0;
                    const TerrainTile& mine = on_a ? a : b;
                    const TerrainTile& other = on_a ? b : a;
                    if (!mine.shaped() || other.surface == Surface::None) continue;
                    int mx = on_a ? tx : bx, my = on_a ? ty : by;
                    // A mapped face already meets the floor along its
                    // profile. A second rim.bevel cuts a notch into the crest.
                    if (other.surface == Surface::Shoulder || far_.at(mx, my).side) continue;
                    float here = base(mx, my, clamp01(qx - mx), clamp01(qz - my));
                    if (other.walkable()) flush = std::min(flush, d + std::abs(here - other.height));
                    if (other.walkable() && (surfaces_.wall(mx, my) || (other.pinned && mine.height == other.height)))
                        continue;
                    int ox = on_a ? bx : tx, oy = on_a ? by : ty;
                    float there = visible(ox, oy, clamp01(qx - ox), clamp01(qz - oy));
                    // Only the visible drop rounds the bank. Using the submerged bed
                    // here exposes a strip of rock under otherwise level trees.
                    float drop = here - there;
                    if (drop > 0)
                        rim.bevel = std::max(rim.bevel, std::min(drop * 0.3f, 0.35f) * (1 - smoothstep(0.f, reach, d)));
                }
            }
        rim.bevel *= smoothstep(0.f, reach, flush);
        return rim;
    }

    /// How far the style's relief stands out at a point. Everything that holds it back is
    /// here: the slope itself, the hard edges, the water and the far side of a ridge. Each is
    /// a function of the position and of what joined tiles share, so neighbours agree.
    float relief_strength(int x, int y, float u, float v, const Sample& s, float h, float gz, float nearest) const {
        const auto& t = in_.at(x, y);
        if (t.is_water()) return 0;
        float a = style(t).relief * s.slope * smoothstep(0.f, 0.3f, nearest);
        // Toward a lip that the wall ends at it settles over the whole tile: a crevice that stops short of
        // the lip looks like a corner cut off the wall.
        const float settled = v * lerp(corners_.at(x, y + 1).wall_ends, corners_.at(x + 1, y + 1).wall_ends, u);
        a *= std::pow(1 - settled, 3.f);
        // Smooth round an opening in the face, on this tile or beside it.
        for (int j = y - 1; openings_ && j <= y + 1; ++j)
            for (int i = x - 1; i <= x + 1; ++i)
                if (const auto kind = in_.at(i, j).opening; kind != Opening::None)
                    a *= opening_relief(kind, x + u - i - 0.5f, y + v - j - 0.5f);
        // Settle toward the waterline. blends() only joins tiles that stand in the
        // same water, so both sides of a joined edge fade by the same amount.
        if (auto water = t.standing_water()) a *= smoothstep(0.f, 0.4f, h - *water);
        // Relief on a receding slope can fold its silhouette back over
        // itself in the elevated game view. Fade it toward the far rim.
        if (continuous_wall(t)) {
            // The analytic gradient is zero right on a crest. Sample
            // across the join as well so relief cannot spike back up
            // between two rear-facing slopes.
            constexpr float reach = 0.35f;
            float rear = (h - base_at(s.pos.x, s.pos.z - reach)) / reach;
            a *= 1 - smoothstep(0.f, 0.8f, std::max(gz, rear));
        }
        return a;
    }

    /// Moves a slope's sample by its style's relief: a horizontal push out of (or into) the
    /// slope of gradient (gx, gz), and some lift. `a` is relief_strength's.
    void relieve(Sample& s, int x, int y, float u, float v, float h, float gx, float gz, float a) const {
        const TerrainStyle& st = style(in_.at(x, y));
        float px = s.pos.x, pz = s.pos.z, f = st.detail;
        float g = std::sqrt(gx * gx + gz * gz);
        float dx = g > 1e-5f ? -gx / g : 0, dz = g > 1e-5f ? -gz / g : 0;   // downhill: out of the cliff
        float push = 0, lift = 0;
        // the noise is drawn in world coordinates, so a cliff keeps its shape whichever map
        // it is built from (TerrainInput::origin)
        const float wx = px + in_.x0 + in_.origin[0], wh = h + in_.origin[1], wz = pz + in_.y0 + in_.origin[2];
        switch (st.shape) {
            case Shape::Creased: {   // rock columns with leaning joints
                f *= 0.32f;
                float n = rock_joint({wx, wh, wz}, f);
                push = a * (std::min(n * 3.2f, 1.18f) - 0.68f + 0.42f * noise(wx * f, wh, wz * f));
                s.crease = 1 - smoothstep(0.f, 0.25f, n);
                break;
            }
            case Shape::Jagged: {    // sharper and deeper, with teeth along the top
                float n = clamp01(rock_joint({wx, wh, wz}, f * 0.52f) * 1.65f);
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
                    float depth = 1.22f + 0.48f * noise(rib.id, wh * 0.91f, 13);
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
    }

    /// Where a wall meets what is at its foot. The water covers only the foot itself, so the
    /// whole exposed drop keeps the ordinary cliff profile, and a beach takes the plane.
    void meet_foot(Sample& s, const TerrainTile& t, int x, int y, float u, float v) const {
        if (t.waterline()) submerge(s, t, x, y, u, v);
        snap_beach(s, t, x, y, u, v);
    }

    void snap_beach(Sample& s, const TerrainTile& t, int x, int y, float u, float v) const {
        // Both sides of the wet/dry join must agree on the beach plane.
        // Even a small lift here exposes a triangular sliver of the wet
        // rock above the water next to the flat beach.
        if (t.surface == Surface::Bank && s.pos.y > t.foot && s.pos.y <= t.foot + GroundTolerance) {
            using Foot = TerrainTile::Foot;
            auto joins_beach = [&](int tx, int ty) {
                const auto& other = in_.at(tx, ty);
                return other.surface == Surface::Bank && other.foot == t.foot &&
                       ((t.meets == Foot::Water && other.meets == Foot::Ground) ||
                        (t.meets == Foot::Ground && other.meets == Foot::Water));
            };
            if ((u == 0 && joins_beach(x - 1, y)) || (u == 1 && joins_beach(x + 1, y)) ||
                (v == 0 && joins_beach(x, y - 1)) || (v == 1 && joins_beach(x, y + 1)))
                s.pos.y = t.foot;
        }
    }

    // Sink the foot, fading to zero depth along shared dry beach edges.
    void submerge(Sample& s, const TerrainTile& t, int x, int y, float u, float v) const {
        float water = t.ground_level();
        // Bare stone that goes from the water to a beach: the waterline eases from the wet foot
        // to the edge of the beach. With the depth alone fading it would hardly move until the
        // foot, level a little way in, came out of the water all at once at the tile's edge. So
        // the stone behind the edge also rises a little there.
        constexpr float ledge = 0.02f, behind = 0.15f;  // its height, and how far in it starts
        float wet = 0, raised = 0;
        for (int j : {0, 1})
            for (int i : {0, 1}) {
                if (!corners_.at(x + i, y + j).submerged) continue;
                auto beach = [&](int cx, int cy) {
                    const auto& node = corners_.at(cx, cy);
                    return corners_.at(x + i, y + j).bare && !node.submerged && node.height <= water;
                };
                float du = i ? 1 - u : u, dv = j ? 1 - v : v, wu = 1 - du, wv = 1 - dv;
                // Only a wall right behind the edge rises: elsewhere the tile's open middle would
                // surface. Nothing rises on the tile's own edges, which its neighbours share.
                auto ease = [&](float& weight, float along, float across, bool wall) {
                    float line = 1 - smoothstep(0, 1, along);
                    if (wall) raised += ledge * 4 * along * (1 - along) * smoothstep(0, behind, across) * (1 - across);
                    weight = 0.1f * line / (1.1f - line);
                };
                if (beach(x + 1 - i, y + j))
                    ease(wu, du, dv, corner(x, y + 1 - j) > water && corner(x + 1, y + 1 - j) > water);
                if (beach(x + i, y + 1 - j))
                    ease(wv, dv, du, corner(x + 1 - i, y) > water && corner(x + 1 - i, y + 1) > water);
                wet += wu * wv;
            }
        raised *= 1 - smoothstep(water, water + GroundTolerance, s.pos.y);
        s.pos.y = submerged_height(s.pos.y, water, wet) + raised;
        // A diagonal extension shares both face edges, but must leave
        // the surfable centre of the water tile clear.
        if (t.surface == Surface::Shoulder) {
            float inset = 1;
            for (int j : {0, 1})
                for (int i : {0, 1})
                    if (corner(x + i, y + j) > water) inset = std::min(inset, std::abs((u - i) * (v - j)));
            s.pos.y = lerp(s.pos.y, submerged_height(water, water), smoothstep(0, 0.25f, inset));
        }
    }

    Sample shape(int x, int y, float u, float v) const {
        const auto& t = in_.at(x, y);
        float px = x + u, pz = y + v;
        int peak = small_[index(x, y)];
        if (peak >= 0) return small_rock(peaks_[peak], px, pz, t);
        if (t.sea_rock()) return outcrop(px, pz, t);
        Sample s;
        s.pos = {px, drawn_floor(t), pz};
        if (behind_lip(x, y)) {
            // up to the lip as it is drawn, with its rounded corners
            const float up = lip_rise(x, y, u, v);
            if (up > 0) s.pos.y = lerp(s.pos.y, std::max(s.pos.y, shape(x, y + 1, u, 0).pos.y), up);
        }
        if (!t.shaped() && t.surface != Surface::Shoulder) return s;
        const TerrainStyle& st = style(t);
        float gx, gz;
        float h = base(x, y, u, v, &gx, &gz);
        s.slope = smoothstep(0.05f, 0.8f, std::sqrt(gx * gx + gz * gz));
        const float reach = st.shape == Shape::Rounded ? 0.55f : 0.35f;
        const Rim rim = rim_at(px, pz, reach);
        if (st.shape == Shape::Strata) {
            // The artwork repeats once per face tile, even on a half-height
            // drop. Measure before the bevel and any displacement.
            auto [lo, hi] = std::minmax({corner(x, y), corner(x + 1, y), corner(x, y + 1), corner(x + 1, y + 1)});
            if (hi > lo) s.face_height = clamp01((h - lo) / (hi - lo));
        }
        h -= rim.bevel;
        if (rim.bevel > 0) s.rim = 0.6f * (1 - smoothstep(0.f, reach, rim.nearest));
        relieve(s, x, y, u, v, h, gx, gz, relief_strength(x, y, u, v, s, h, gz, rim.nearest));
        s.pos.x += cave_offset(x, u, v, t.surface == Surface::Recess,
                               [&](int wall, int direction) { return beside_recess(wall, y, direction); });
        meet_foot(s, t, x, y, u, v);

        // curvature of the unshaped ground: convex is a lip, concave a foot
        const float D = 0.2f;
        float k = (base_at(px + D, pz) + base_at(px - D, pz) + base_at(px, pz + D) + base_at(px, pz - D)) / 4 -
                  base_at(px, pz);
        s.rim = std::max(s.rim, smoothstep(0.015f, 0.08f, -k) * s.slope);
        s.hollow = smoothstep(0.015f, 0.1f, k);
        return s;
    }

    // -- output --
    uint32_t vertex(V3 p, V3 n, Colour c, const TerrainTile& t, float crease, float face_height = 0) {
        auto i = static_cast<uint32_t>(out_.vertex_count());
        out_.positions.insert(out_.positions.end(), {p.x + in_.x0, p.y, p.z + in_.y0});
        out_.normals.insert(out_.normals.end(), {n.x, n.y, n.z});
        out_.colours.insert(out_.colours.end(), {c.r, c.g, c.b});
        const TerrainStyle& st = style(t);
        const bool layered = layered_wall(t);
        // Boulders and sea rock have no layers, whatever the wall behind them has.
        const Shape shape = st.shape == Shape::Strata && !layered ? Shape::Creased : st.shape;
        out_.attributes.insert(out_.attributes.end(),
                               {t.shaped() || t.waterline() ? static_cast<float>(shape) : -1.f,
                                layered ? static_cast<float>(layer_count(st)) : st.detail, t.stone_ground ? 1.f : 0.f,
                                layered ? std::max(0.f, face_height) : crease});
        return i;
    }
    void triangle(uint32_t a, uint32_t b, uint32_t c) { out_.indices.insert(out_.indices.end(), {a, b, c}); }

    /// Rock of any style, by how deep in a crevice, near a rim, at a foot or on a level top.
    static Colour rock_colour(const TerrainStyle& st, const Sample& s) {
        // The ribs of a layered cliff are mesh. Light both sides of the same stone.
        const float crease = s.face_height >= 0 ? 0.5f : s.crease;
        Colour rock = mix(st.face, st.top, 0.36f);
        rock = mix(rock, st.crease, 0.12f + 0.06f * crease + 0.09f * s.hollow);
        return mix(mix(rock, st.top, 0.40f * s.rim), mix(st.top, st.lip, 0.25f), 0.68f * s.shelf);
    }

    /// A vertex's colour. A shaped tile's level parts are its style's top where it's part of
    /// a slope, else its own ground (grass under trees).
    Colour colour(const TerrainTile& t, const Sample& s, V3 normal, bool detailed) const {
        if (s.wall >= 0) return mix(rock_colour(style(t), s), s.floor_colour, s.floor_blend);
        // where a bent corner reaches over lower ground, the colour of the corner's own
        if (t.walkable()) return ground_colour(s.pos, ground_colour(s.unbent, t.top));
        if (t.is_water()) return {0.12f, 0.16f, 0.26f};
        const TerrainStyle& st = style(t);
        float rock = smoothstep(0.03f, 0.18f, 1 - normal.y);   // a slope of 20° is rock, 35° all rock
        // the level parts: the ground's colour where it's known, else the style's top on a slope
        Colour level = detailed ? st.top : t.top;
        if (!in_.ground.empty()) level = ground_colour(s.pos, ground_colour(s.unbent, level));
        if (st.shape != Shape::Smooth) return mix(level, rock_colour(st, s), rock);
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

    /// The coast along a cliff that stands at the water's edge: that edge, as bent.
    void trace_edge(int x, int y) {
        const auto sides = in_.at(x, y).sheer;
        if (!sides) return;
        const int n = subdivisions(x, y);
        for (int e = 0; e < 4; ++e) {
            if (!(sides & 1 << e)) continue;   // RockEdgeN, E, S, W
            V3 from{};
            for (int k = 0; k <= n; ++k) {
                const float s = static_cast<float>(k) / n;
                const float u = SideX[e] ? (e == 1 ? 1.f : 0.f) : s, v = SideX[e] ? s : (e == 2 ? 1.f : 0.f);
                const V3 to = V3{x + u, 0, y + v} + contours_.bend(x, y, u, v);
                if (k > 0) out_.waterlines.push_back({from.x + in_.x0, from.z + in_.y0, to.x + in_.x0, to.z + in_.y0});
                from = to;
            }
        }
    }

    int subdivisions(int x, int y) const {
        if (!detailed_[index(x, y)]) return 1;
        // the slope behind a lip shares the lip's edge, vertex for vertex
        if (behind_lip(x, y)) return std::max(in_.detail, subdivisions(x, y + 1));
        const auto& t = in_.at(x, y);
        if (layered_wall(t)) {
            int steps = Rib::Steps * ribs_per_tile(style(t));
            return steps * std::max(1, (in_.detail + steps - 1) / steps);
        }
        // Resolve the curved footprint against an exposed floor.
        if (t.surface == Surface::Boulder && t.stone_ground) return std::max(1, in_.detail * 2);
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
        if (!detailed_[index(x, y)] || !layered_wall(t)) return {};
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
        floor.surface = Surface::Floor;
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

    /// A tile of a cliff's face with an opening cut into it.
    void open_face(int x, int y, int n, size_t first, std::vector<Sample>& samples) {
        const auto& tile = in_.at(x, y);
        auto add = [&](const Sample& s) {
            samples.push_back(s);
            return vertex(s.pos, {}, {}, tile, s.crease, s.face_height);
        };
        // The face as the closed tile would have it: the same points, and between them the same shading.
        std::vector<Sample> grid;
        for (int j = 0; j <= n; ++j)
            for (int i = 0; i <= n; ++i) {
                const float u = static_cast<float>(i) / n, v = static_cast<float>(j) / n;
                auto along = [&](float du, float dv) {
                    return surface(x, y, clamp01(u + du), clamp01(v + dv)).pos -
                           surface(x, y, clamp01(u - du), clamp01(v - dv)).pos;
                };
                const V3 normal = cross(along(0, 0.5f / n), along(0.5f / n, 0));
                grid.push_back(surface(x, y, u, v));
                grid.back().normal = normal * (1 / std::max(length(normal), 1e-9f));
            }
        auto face = [&](float u, float v) {
            const int i = std::clamp(static_cast<int>(u * n), 0, n - 1),
                      j = std::clamp(static_cast<int>(v * n), 0, n - 1);
            auto row = [&](int k) {
                const auto* at = &grid[static_cast<size_t>(k) * (n + 1) + i];
                return between(at[0], at[1], u * n - i);
            };
            return between(row(j), row(j + 1), v * n - j);
        };
        const float foot = face(0.5f, 1).pos.y, top = face(0.5f, 0).pos.y;
        auto height = [&](OpeningPoint p) { return lerp(foot, top, p.up); };
        // where the face, which rises to the north, is as high as a point of the outline
        auto uv = [&](OpeningPoint p) {
            const float u = 0.5f + p.across;
            float low = 1, high = 0;
            for (int i = 0; i < 12; ++i) {
                const float v = (low + high) / 2;
                (face(u, v).pos.y <= height(p) ? low : high) = v;
            }
            return std::pair{u, low};
        };
        // It is cut straight into the face, whichever way the rock leans on either side.
        std::array<float, 17> profile{};
        for (size_t k = 0; k < profile.size(); ++k)
            for (float across : {-0.25f, 0.f, 0.25f}) {
                const auto [u, v] = uv({across, static_cast<float>(k) / (profile.size() - 1)});
                profile[k] += face(u, v).pos.z / 3;
            }
        auto z = [&](float up) {
            const float at = clamp01(up) * (profile.size() - 1);
            const auto k = std::min(static_cast<size_t>(at), profile.size() - 2);
            return lerp(profile[k], profile[k + 1], at - static_cast<float>(k));
        };
        // A niche goes in square to the slope, a burrow level into the cliff.
        V3 in{0, 0, -1};
        if (tile.opening == Opening::Niche) {
            const float bottom = 0.3f, up = 0.75f;
            const float run = z(bottom) - z(up), rise = height({0, up}) - height({0, bottom});
            in = V3{0, -run, -rise} * (1 / std::hypot(run, rise));
        }
        opening_patch(
            tile.opening, n,
            [&](float u, float v, float near) {
                Sample s = face(u, v);
                s.pos.z = lerp(s.pos.z, z((s.pos.y - foot) / std::max(top - foot, 1e-3f)), near * near);
                return add(s);
            },
            uv,
            [&](OpeningPoint p, float depth, float dark) {
                Sample s = face(0.5f + p.across, uv(p).second);
                if (depth > 0) s.normal.reset();
                s.pos = V3{x + 0.5f + p.across, height(p), z(p.up)} + in * depth;
                const auto i = add(s);
                out_.shadows.push_back({i, dark});
                return i;
            },
            [&](uint32_t a, uint32_t b, uint32_t c) { triangle(a, b, c); });
        surface_tiles_.push_back({x, y, first, n, static_cast<size_t>(4 * n), std::move(samples)});
    }

    /// The surface of one tile: a grid of quads (one quad if nothing shapes it).
    void tile(int x, int y) {
        int n = detailed_[index(x, y)] ? subdivisions(x, y) : varied_[index(x, y)] ? GroundQuads : 1;
        size_t first = out_.vertex_count(), first_index = out_.indices.size();
        std::vector<Sample> samples;
        const auto& tile = in_.at(x, y);
        if (tile.surface == Surface::Recess) {
            auto add = [&](Sample s) {
                samples.push_back(s);
                return vertex(s.pos, {}, {}, tile, s.crease, s.face_height);
            };
            auto inside = [&](float dx, float h, float dz, float shade) {
                Sample s;
                s.pos = {x + 0.5f + dx, tile.height + h, y + 0.5f + dz};
                auto i = add(s);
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
        if (tile.opening != Opening::None) {
            open_face(x, y, n, first, samples);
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
        if (tile.surface == Surface::Bank && tile.meets == TerrainTile::Foot::Ground && !cliff_face(tile))
            dry_floor(tile, tile.foot, first, first_index, samples);
        // Stone floors and boulders share a material and can shade continuously.
        else if (tile.surface == Surface::Boulder && !tile.stone_ground && small_[index(x, y)] >= 0)
            dry_floor(tile, tile.height, first, first_index, samples);
        if (auto water = tile.waterline()) trace_waterline(first_index, *water);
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
        TerrainNormals shared(nv);
        // The extra vertices at rib corners deliberately shade independently.
        for (const auto& st : surface_tiles_)
            for (size_t k = 0; k < st.shared; ++k) {
                const size_t i = st.first + k;
                // as much as the quads it stands for
                const auto& own = st.samples[k].normal;
                shared.add(i, pos(static_cast<uint32_t>(i)),
                           own ? *own * (1.f / static_cast<float>(st.n * st.n)) : acc[i]);
            }
        for (const auto& st : surface_tiles_) {
            const auto& t = in_.at(st.x, st.y);
            for (size_t k = 0; k < st.samples.size(); k++) {
                size_t i = st.first + k;
                V3 nrm = k < st.shared ? shared.at(i) : st.samples[k].normal.value_or(acc[i]);
                float len = length(nrm);
                nrm = len > 1e-9f ? nrm * (1 / len) : V3{0, 1, 0};
                out_.normals[i * 3] = nrm.x, out_.normals[i * 3 + 1] = nrm.y, out_.normals[i * 3 + 2] = nrm.z;
                const auto& sample = st.samples[k];
                if (sample.wall >= 0) {
                    if (!layered_wall(t)) out_.attributes[4 * i + 1] = -2.f;
                    out_.attributes[4 * i + 2] = sample.wall;
                }
                Colour c = colour(sample.wall >= 0 ? rock_at(st.x, st.y) : t, sample, nrm, st.n > 1);
                if (sample.crisp && sample.floor_blend > 0)
                    out_.crisp.push_back(
                        {static_cast<uint32_t>(i), scale(sample.floor_colour, sample.floor_blend), sample.floor_blend});
                out_.colours[i * 3] = c.r, out_.colours[i * 3 + 1] = c.g, out_.colours[i * 3 + 2] = c.b;
            }
        }
    }

    /// A wall down from edge e (0 north, 1 east, 2 south, 3 west) of tile (x, y) to the
    /// neighbour's surface, where the neighbour doesn't blend with it and is lower.
    void skirt(int x, int y, int e) {
        const auto& t = in_.at(x, y);
        int ox = x + SideX[e], oy = y + SideY[e];
        const auto& o = in_.at(ox, oy);
        if (o.surface == Surface::None || blends(x, y, ox, oy)) return;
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
        const auto water = o.is_water() ? std::optional(o.height) : o.water;
        bool any = false;
        for (int k = 0; k <= n; k++) {
            auto [u, v] = uv(k);
            top[static_cast<size_t>(k)] = shape(x, y, u, v).pos.y;
            // Ground as low as the water beside it shows no wall: it starts under the water, off the edge.
            if (water && top[static_cast<size_t>(k)] <= *water) top[static_cast<size_t>(k)] -= 0.01f;
            bottom[static_cast<size_t>(k)] = shape(ox, oy, u - SideX[e], v - SideY[e]).pos.y - 0.02f;
            any |= top[static_cast<size_t>(k)] > bottom[static_cast<size_t>(k)] + 0.03f;
        }
        if (!any) return;

        const auto& st = style(surfaces_.material(x, y));
        bool exposed = is_rock(t);
        Colour wall = exposed ? rock_colour(st, {}) : st.face;
        Colour dark = mix(wall, st.crease, exposed ? 0.18f : 0.6f);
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
            as_rock.surface = Surface::Slope;   // a wall is rock, whatever stands on top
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
    FarCorners far_;
    TerrainCorners corners_;
    TerrainSurfaces surfaces_;
    TerrainContours<V3> contours_;
    static constexpr int GroundQuads = 4;   // quads along a tile's edge where its ground colour changes
    std::vector<bool> detailed_;
    std::vector<bool> varied_;
    bool openings_ = false;  // whether any tile has one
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
