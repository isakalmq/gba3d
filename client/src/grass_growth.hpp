// A visual estimate of how much grass grows between mowing and foot traffic.
// All distances are in map tiles. The result is a linearly filtered RG8 texture.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

#include "grass_profiles.hpp"
#include "terrain.hpp"

namespace gba3d {

struct GrassSite {
    bool canopy = false, building = false, door = false, path = false, walkable = false, stairs = false;
    bool water = false, freshwater = false, open_sea = false;
    const emerald::GrassEffect* object = nullptr;
    const emerald::GrassEffect* ground[4] = {};
    float level = 0;
    enum class Rock { None, Wall, Lip, Boulder };
    Rock rock = Rock::None;

    void terrain(const emerald::TerrainTile& t) {
        using Surface = emerald::TerrainTile::Surface;
        using Role = emerald::SurfaceRole;
        level = t.ground_level();
        if (t.surface == Surface::Boulder) rock = Rock::Boulder;
        else if (t.role == Role::Lip) rock = Rock::Lip;
        else if (t.surface == Surface::Bank || t.role == Role::Face || t.role == Role::Corner) rock = Rock::Wall;
        water |= t.is_water() || t.waterline().has_value();
        open_sea |= t.sea_rock();
    }
};

inline std::vector<uint8_t> grass_growth(const std::vector<GrassSite>& sites, int width, int height,
                                         const emerald::GrassProfiles& profiles) {
    auto index = [width](int x, int y) { return y * width + x; };
    auto inside = [=](int x, int y) { return x >= 0 && x < width && y >= 0 && y < height; };
    // Trace short approaches from entrances to the nearest street. Flood once
    // from all paths, so the cost doesn't grow with the number of buildings.
    constexpr int Reach = 10;
    std::vector<int> distance(sites.size(), Reach + 1), street;
    std::vector<bool> landing(sites.size()), approach(sites.size());
    for (int i = 0; i < width * height; ++i) {
        if (sites[i].path && sites[i].walkable) {
            street.push_back(i);
            distance[i] = 0;
        }
    }
    auto neighbours = [&](int i, auto visit) {
        const int x = i % width, y = i / width;
        if (y + 1 < height) visit(i + width);
        if (x > 0) visit(i - 1);
        if (x + 1 < width) visit(i + 1);
        if (y > 0) visit(i - width);
    };
    for (size_t j = 0; j < street.size(); ++j) {
        int i = street[j];
        neighbours(i, [&](int n) {
            if (sites[n].walkable && sites[n].level == sites[i].level && distance[n] > distance[i] + 1) {
                distance[n] = distance[i] + 1;
                street.push_back(n);
            }
        });
    }
    for (int i = 0; i < width * height; ++i) {
        if (!sites[i].door) continue;
        landing[i] = true;
        // A doorway can itself be blocked. Start on its landing.
        int at = i + width;
        if (at >= width * height || !sites[at].walkable) continue;
        landing[at] = true;
        while (distance[at] > 0 && distance[at] <= Reach) {
            int next = at;
            neighbours(at, [&](int n) {
                if (sites[n].level == sites[at].level && distance[n] < distance[next]) next = n;
            });
            at = next;
            approach[at] = true;
        }
    }

    // Surfable inland lakes can use the ocean behaviour. Trace the sea
    // inward from open borders and offshore rock, including under bridges.
    // Marked ponds and waterfalls stop the flood even at a river mouth.
    std::vector<bool> sea(sites.size());
    std::vector<int> tide;
    auto visit_water = [&](int i) {
        if (!sea[i] && sites[i].water && !sites[i].freshwater) {
            sea[i] = true;
            tide.push_back(i);
        }
    };
    for (int i = 0; i < width * height; ++i)
        if (sites[i].open_sea) visit_water(i);
    for (size_t j = 0; j < tide.size(); ++j) neighbours(tide[j], visit_water);

    // Keep the strongest source in each direction. A long wall or a large
    // paved square should have the same reach as a single segment.
    struct Influence {
        float lush = 0, poor = 0, wet = 0, dry = 0, wear = 0;
        void apply(const emerald::GrassEffect& e, float strength) {
            lush = std::max(lush, e.growth * strength);
            poor = std::max(poor, -e.growth * strength);
            wet = std::max(wet, e.moisture * strength);
            dry = std::max(dry, -e.moisture * strength);
            wear = std::max(wear, e.wear * strength);
        }
    };
    std::vector<Influence> field(sites.size());
    const auto& terrain = profiles.terrain;
    using Rock = GrassSite::Rock;
    enum class Side { All, Front, Back, Top };
    for (int i = 0; i < width * height; ++i) {
        const auto& s = sites[i];
        auto spread = [&](const emerald::GrassEffect& e, Side side = Side::All) {
            int radius = static_cast<int>(std::ceil(e.radius));
            for (int dy = -radius; dy <= radius; ++dy) {
                if ((side == Side::Back && dy >= 0) || (side == Side::Front && dy < 0)) continue;
                for (int dx = -radius; dx <= radius; ++dx) {
                    int x = i % width + dx, y = i / width + dy;
                    if (!inside(x, y)) continue;
                    int j = index(x, y);
                    // A wall and the land at its foot share a level. The
                    // exposed rim belongs only to the higher terrace.
                    float rise = sites[j].level - s.level;
                    if (side == Side::Top ? rise <= 0 : rise != 0) continue;
                    float d = std::sqrt(static_cast<float>(dx * dx + dy * dy));
                    if (d >= e.radius) continue;
                    float t = std::min(1.f, (e.radius - d) / std::max(e.radius - 0.65f, 0.01f));
                    field[j].apply(e, t * t * (3 - 2 * t));
                }
            }
        };
        if (s.canopy) spread(terrain.at("canopy"));
        if (s.building) {
            spread(terrain.at("front"), Side::Front);
            spread(terrain.at("back"), Side::Back);
        }
        if (landing[i] || s.stairs) spread(terrain.at("entrance"));
        else if (approach[i]) spread(terrain.at("approach"));
        if (sea[i]) spread(terrain.at("coast"));
        else if (s.water || s.freshwater) spread(terrain.at("freshwater"));
        if (s.rock == Rock::Wall) {
            if (!s.water) spread(terrain.at("wall"));
            spread(terrain.at("lip"), Side::Top);
        } else if (s.rock == Rock::Lip) spread(terrain.at("lip"));
        else if (s.rock == Rock::Boulder) spread(terrain.at("boulder"));
        if (s.object) spread(*s.object);
        for (int q = 0; q < 4; ++q) {
            const auto* effect = s.ground[q];
            if (effect && std::find(s.ground, s.ground + q, effect) == s.ground + q) spread(*effect);
        }
    }
    // Red drives both the mesh tufts and painted blades. Green stores
    // moisture independently, so a mown riverside can stay green.
    std::vector<uint8_t> growth(2 * sites.size());
    for (size_t i = 0; i < sites.size(); ++i) {
        const auto& f = field[i];
        float lawn = std::clamp(0.42f + f.lush - f.poor, 0.f, 1.f) * (1 - f.wear);
        growth[2 * i] = sites[i].canopy ? 255 : static_cast<uint8_t>(std::lround(255 * lawn));
        growth[2 * i + 1] = static_cast<uint8_t>(std::lround(128 + 127 * (f.wet - f.dry)));
    }
    return growth;
}

}  // namespace gba3d
