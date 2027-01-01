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

class Growth {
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

    void spread(size_t from, const GrassEffect& e, Side side = Side::All) {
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
            const float t = std::min(1.f, (e.radius - d) / std::max(e.radius - 0.65f, 0.01f));
            field_[to].apply(e, t * t * (3 - 2 * t));
        });
    }
    void spread(size_t from, const char* terrain, Side side = Side::All) {
        spread(from, profiles_.terrain.at(terrain), side);
    }

    void spread_rock(size_t i) {
        using Rock = GrassSite::Rock;
        switch (sites_[i].rock) {
            case Rock::None: break;
            case Rock::Wall:
                if (!sites_[i].water) spread(i, "wall");
                spread(i, "lip", Side::Top);
                break;
            case Rock::Lip: spread(i, "lip"); break;
            case Rock::Boulder: spread(i, "boulder"); break;
        }
    }

    void spread_site(size_t i) {
        const auto& s = sites_[i];
        if (s.canopy) spread(i, "canopy");
        if (s.building) spread(i, "front", Side::Front), spread(i, "back", Side::Back);
        if (landing_[i] || s.stairs) spread(i, "entrance");
        else if (approach_[i]) spread(i, "approach");
        if (sea_[i]) spread(i, "coast");
        else if (s.water || s.freshwater) spread(i, "freshwater");
        spread_rock(i);
        if (s.object) spread(i, *s.object);
        for (int q = 0; q < 4; ++q)
            if (s.ground[q] && std::find(s.ground, s.ground + q, s.ground[q]) == s.ground + q) spread(i, *s.ground[q]);
    }

public:
    Growth(const std::vector<GrassSite>& sites, Cells cells, const emerald::GrassProfiles& profiles)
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
        std::vector<uint8_t> out(2 * sites_.size());
        for (size_t i = 0; i < sites_.size(); ++i) {
            const auto& f = field_[i];
            const float lawn = std::clamp(0.42f + f.lush - f.poor, 0.f, 1.f) * (1 - f.wear);
            out[2 * i] = sites_[i].canopy ? 255 : static_cast<uint8_t>(std::lround(255 * lawn));
            out[2 * i + 1] = static_cast<uint8_t>(std::lround(128 + 127 * (f.wet - f.dry)));
        }
        return out;
    }
};

}  // namespace

std::vector<uint8_t> grass_growth(const std::vector<GrassSite>& sites, int width, int height,
                                  const emerald::GrassProfiles& profiles) {
    return Growth(sites, {width, height}, profiles).pixels();
}

}  // namespace gba3d
