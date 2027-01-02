#pragma once

#include <algorithm>
#include <cmath>
#include <vector>

#include "grass_growth.hpp"
#include "terrain_math.hpp"
#include "terrain_plan.hpp"

namespace gba3d {

// Sample the same dry-land displacement for the mesh, footsteps and planting.
// Each corner belongs to all four tiles. A single fixed tile pins all four
// of its corners, so foundations and the water plane stay exactly level.
struct GroundRelief {
    int x0 = 0, z0 = 0, width = 0, height = 0;
    std::vector<float> corners;
    std::vector<uint8_t> talus;
    bool operator==(const GroundRelief&) const = default;

    float at(float x, float z) const {
        x -= x0;
        z -= z0;
        if (corners.empty() || x < 0 || z < 0 || x >= width - 1 || z >= height - 1) return 0;
        int i = int(x), j = int(z);
        const auto* p = corners.data() + j * width + i;
        return std::lerp(std::lerp(p[0], p[1], x - i), std::lerp(p[width], p[width + 1], x - i), z - j);
    }

    void bend(emerald::TerrainMesh& mesh) const {
        if (corners.empty()) return;
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            auto* p = &mesh.positions[3 * i];
            auto* n = &mesh.normals[3 * i];
            float x = p[0], z = p[2];
            p[1] += at(x, z);
            // Centred differences soften the change of slope across a tile edge.
            n[0] -= n[1] * (at(x + .5f, z) - at(x - .5f, z));
            n[2] -= n[1] * (at(x, z + .5f) - at(x, z - .5f));
            float len = emerald::length({n[0], n[1], n[2]});
            if (len > 0)
                for (int k = 0; k < 3; ++k) n[k] /= len;
        }
    }
};

inline bool natural_ground(const emerald::GroundLook& look) {
    using Pattern = emerald::GroundLook::Pattern;
    return look.lawn > 0 || look.stone || look.sand > 0 || look.pattern == Pattern::Ripples ||
           look.pattern == Pattern::Ash || look.pattern == Pattern::Turf || look.pattern == Pattern::TroddenGrass ||
           look.pattern == Pattern::DirtPath;
}

inline bool flexible(const emerald::TerrainMap& map, const GrassSite& s, size_t i) {
    const auto& f = map.tiles[i];
    if (!s.walkable || s.water || s.freshwater || s.door || f.object || f.shallow || f.under_bridge || f.raised)
        return false;
    return std::ranges::all_of(f.ground, [&](int c) { return c >= 0 && natural_ground(map.ground_looks[size_t(c)]); });
}

inline bool allows_talus(const emerald::TerrainFacts& f, const GrassSite& site) {
    bool boulder = site.rock == GrassSite::Rock::Boulder;
    bool cliff = site.rock == GrassSite::Rock::Wall || boulder;
    return cliff && f.blocked && !site.water && !f.ledge && !f.raised && !f.waterfall &&
           f.opening == emerald::Opening::None && !f.under_bridge && (!f.object || boulder);
}

inline GroundRelief ground_relief(const emerald::TerrainMap& map, const std::vector<GrassSite>& sites,
                                  const std::vector<uint8_t>& field, int x0, int z0, int world_x, int world_z) {
    GroundRelief out{x0, z0, map.width + 1, map.height + 1, {}, {}};
    if (sites.empty()) return out;
    for (size_t i = 0; i < sites.size(); ++i) out.talus.push_back(allows_talus(map.tiles[i], sites[i]));
    out.corners.resize(size_t(out.width) * out.height);
    for (int z = 1; z < map.height; ++z)
        for (int x = 1; x < map.width; ++x) {
            int k = z * map.width + x;
            float rock = 0, wear = 0;
            bool free = true;
            for (int i : {k, k - 1, k - map.width, k - map.width - 1}) {
                const auto& site = sites[i];
                if (!flexible(map, site, i) || site.level != sites[k].level) {
                    free = false;
                    break;
                }
                rock += field[4 * (sites.size() + i) + 1] / 1020.f;
                wear += field[4 * i + 2] / 1020.f;
            }
            if (!free) continue;
            float u = float(x + x0 + world_x), v = float(z + z0 + world_z);
            float hills =
                .155f * emerald::noise(u * .22f, 12, v * .22f) + .048f * emerald::noise(u * .53f, 41, v * .53f);
            float apron = rock * (.17f + .07f * emerald::noise(u * .48f, 7, v * .48f));
            out.corners[size_t(z) * out.width + x] =
                std::clamp((hills + apron) * (1 - .76f * wear) - .032f * wear, -.13f, .21f);
        }
    return out;
}

} // namespace gba3d
