#include "grass_growth.hpp"

#include <algorithm>
#include <cmath>

#include "cells.hpp"

using emerald::Cells;
using emerald::GrassEffect;

namespace gba3d {

namespace {

/// The strongest source in each direction. A long wall or a large paved square should have the
/// same reach as a single segment.
struct Influence {
    float lush = 0, poor = 0, wet = 0, dry = 0, wear = 0;
    float canopy = 0, rock = 0, fresh = 0, salt = 0, traffic = 0;
    void apply(const GrassEffect& e, float strength) {
        lush = std::max(lush, e.growth * strength);
        poor = std::max(poor, -e.growth * strength);
        wet = std::max(wet, e.moisture * strength);
        dry = std::max(dry, -e.moisture * strength);
        wear = std::max(wear, e.wear * strength);
    }
};

/// Which way from its source an effect reaches.
enum class Side { All, Front, Back, Top };

class Environment {
    const std::vector<GrassSite>& sites_;
    const Cells cells_;
    const emerald::GrassProfiles& profiles_;
    std::vector<bool> landing_, approach_, sea_;
    std::vector<Influence> field_;

    template <class Visit>
    void neighbours(int i, Visit visit) const {
        const int x = i % cells_.width, y = i / cells_.width;
        if (y + 1 < cells_.height) visit(i + cells_.width);
        if (x > 0) visit(i - 1);
        if (x + 1 < cells_.width) visit(i + 1);
        if (y > 0) visit(i - cells_.width);
    }

    static constexpr int Reach = 10;   // tiles from an entrance to its street

    /// Each tile's walk to the nearest path. Flood once from all paths, so the cost doesn't grow
    /// with the number of buildings.
    std::vector<int> walk_to_street() const {
        std::vector<int> distance(sites_.size(), Reach + 1), street;
        for (size_t i = 0; i < sites_.size(); ++i) {
            if (!sites_[i].path || !sites_[i].walkable) continue;
            street.push_back(static_cast<int>(i));
            distance[i] = 0;
        }
        for (size_t j = 0; j < street.size(); ++j) {
            const int i = street[j];
            neighbours(i, [&](int n) {
                if (!sites_[n].walkable || sites_[n].level != sites_[i].level || distance[n] <= distance[i] + 1) return;
                distance[n] = distance[i] + 1;
                street.push_back(n);
            });
        }
        return distance;
    }

    /// Traces short approaches from entrances to the nearest street.
    void find_approaches() {
        const std::vector<int> distance = walk_to_street();
        const int count = static_cast<int>(sites_.size());
        for (int i = 0; i < count; ++i) {
            if (!sites_[i].door) continue;
            landing_[i] = true;
            // A doorway can itself be blocked. Start on its landing.
            int at = i + cells_.width;
            if (at >= count || !sites_[at].walkable) continue;
            landing_[at] = true;
            while (distance[at] > 0 && distance[at] <= Reach) {
                int next = at;
                neighbours(at, [&](int n) {
                    if (sites_[n].level == sites_[at].level && distance[n] < distance[next]) next = n;
                });
                at = next;
                approach_[at] = true;
            }
        }
    }

    /// Surfable inland lakes can use the ocean behaviour. Trace the sea inward from open borders and
    /// offshore rock, including under bridges. Marked ponds and waterfalls stop the flood even at a
    /// river mouth.
    void find_sea() {
        std::vector<int> tide;
        auto visit = [&](int i) {
            if (sea_[i] || !sites_[i].water || sites_[i].freshwater) return;
            sea_[i] = true;
            tide.push_back(i);
        };
        for (size_t i = 0; i < sites_.size(); ++i)
            if (sites_[i].open_sea) visit(static_cast<int>(i));
        for (size_t j = 0; j < tide.size(); ++j) neighbours(tide[j], visit);
    }

    void spread(size_t from, const GrassEffect& e, Side side = Side::All, float Influence::*source = nullptr) {
        const int x0 = static_cast<int>(from) % cells_.width, y0 = static_cast<int>(from) / cells_.width;
        const int radius = static_cast<int>(std::ceil(e.radius));
        const int top = side == Side::Front ? y0 : y0 - radius, bottom = side == Side::Back ? y0 - 1 : y0 + radius;
        cells_.each_in(x0 - radius, top, x0 + radius, bottom, [&](int x, int y) {
            const size_t to = cells_.at(x, y);
            // A wall and the land at its foot share a level. The
            // exposed rim belongs only to the higher terrace.
            const float rise = sites_[to].level - sites_[from].level;
            if (side == Side::Top ? rise <= 0 : rise != 0) return;
            const int dx = x - x0, dy = y - y0;
            const float d = std::sqrt(static_cast<float>(dx * dx + dy * dy));
            if (d >= e.radius) return;
            // Keep the distance linear for interpolation across the first strip of dry land.
            // Grass saturates near the source, which would flatten the wet sand band.
            if (source) field_[to].*source = std::max(field_[to].*source, 1.f - d / e.radius);
            const float t = std::min(1.f, (e.radius - d) / std::max(e.radius - 0.65f, 0.01f));
            field_[to].apply(e, t * t * (3 - 2 * t));
        });
    }
    void spread(size_t from, const char* terrain, Side side = Side::All, float Influence::*source = nullptr) {
        spread(from, profiles_.terrain.at(terrain), side, source);
    }

    void spread_rock(size_t i) {
        using Rock = GrassSite::Rock;
        switch (sites_[i].rock) {
            case Rock::None: break;
            case Rock::Wall:
                if (!sites_[i].water) spread(i, "wall", Side::All, &Influence::rock);
                spread(i, "lip", Side::Top);
                break;
            case Rock::Lip: spread(i, "lip"); break;
            case Rock::Boulder: spread(i, "boulder", Side::All, &Influence::rock); break;
        }
    }

    void spread_site(size_t i) {
        const auto& s = sites_[i];
        if (s.canopy) spread(i, "canopy", Side::All, &Influence::canopy);
        if (s.building) spread(i, "front", Side::Front), spread(i, "back", Side::Back);
        if (landing_[i] || s.stairs) spread(i, "entrance", Side::All, &Influence::traffic);
        else if (approach_[i]) spread(i, "approach", Side::All, &Influence::traffic);
        if (sea_[i]) spread(i, "coast", Side::All, &Influence::salt);
        else if (s.water || s.freshwater) spread(i, "freshwater", Side::All, &Influence::fresh);
        spread_rock(i);
        if (s.object) spread(i, *s.object);
        for (int q = 0; q < 4; ++q)
            if (s.ground[q] && std::find(s.ground, s.ground + q, s.ground[q]) == s.ground + q) spread(i, *s.ground[q]);
    }

    // A one-tile lane is worn throughout. Wider roads have quieter shoulders.
    // Count opposite pairs so a bend doesn't turn into an unusually bright spot.
    float traffic(int i) const {
        const auto& s = sites_[i];
        const float footfall = field_[i].traffic;
        if (!s.path || !s.walkable) return footfall;
        const int w = cells_.width, x = i % w;
        auto road = [&](int n) { return sites_[n].path && sites_[n].walkable && sites_[n].level == s.level; };
        const int across = int(x > 0 && road(i - 1)) + int(x + 1 < w && road(i + 1));
        const int along = int(i >= w && road(i - w)) + int(i + w < int(sites_.size()) && road(i + w));
        return std::max(footfall, std::min(across, along) == 1 ? 0.62f : 1.f);
    }

public:
    Environment(const std::vector<GrassSite>& sites, Cells cells, const emerald::GrassProfiles& profiles)
        : sites_(sites),
          cells_(cells),
          profiles_(profiles),
          landing_(sites.size()),
          approach_(sites.size()),
          sea_(sites.size()),
          field_(sites.size()) {
        find_approaches();
        find_sea();
        for (size_t i = 0; i < sites_.size(); ++i) spread_site(i);
    }

    /// Red drives both the mesh tufts and painted blades. Green stores
    /// moisture independently, so a mown riverside can stay green.
    std::vector<uint8_t> pixels() const {
        const size_t panel = 4 * sites_.size();
        std::vector<uint8_t> out(2 * panel);
        auto byte = [](float v) { return static_cast<uint8_t>(std::lround(255 * v)); };
        for (size_t i = 0; i < sites_.size(); ++i) {
            const auto& f = field_[i];
            const float lawn = std::clamp(0.42f + f.lush - f.poor, 0.f, 1.f) * (1 - f.wear);
            const size_t at = 4 * i;
            out[at] = sites_[i].canopy ? 255 : byte(lawn);
            out[at + 1] = static_cast<uint8_t>(std::lround(128 + 127 * (f.wet - f.dry)));
            out[at + 2] = byte(traffic(static_cast<int>(i)));
            out[at + 3] = byte(std::max(f.fresh, f.salt));
            out[panel + at] = byte(f.canopy);
            out[panel + at + 1] = byte(f.rock);
            out[panel + at + 2] = byte(f.fresh);
            out[panel + at + 3] = byte(f.salt);
        }
        return out;
    }
};

}  // namespace

std::vector<uint8_t> ground_environment(const std::vector<GrassSite>& sites, int width, int height,
                                        const emerald::GrassProfiles& profiles) {
    return Environment(sites, {width, height}, profiles).pixels();
}

}  // namespace gba3d
