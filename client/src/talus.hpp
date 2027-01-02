#pragma once

#include <array>
#include <cmath>
#include <numbers>
#include <vector>

#include "terrain_math.hpp"
#include "terrain_plan.hpp"

namespace gba3d {
namespace talus {

using emerald::V3;

// Two fractured rings with a tilted cap. Split the vertices to light
// each fracture separately. Godot sees the clockwise side of a triangle.
inline void flake(emerald::TerrainMesh& mesh, V3 centre, float radius, float seed, emerald::Colour colour) {
    auto face = [&](V3 a, V3 b, V3 c) {
        V3 n = emerald::cross(c - a, b - a);
        n = n * (1 / emerald::length(n));
        for (auto p : {a, b, c}) {
            mesh.indices.push_back(static_cast<uint32_t>(mesh.vertex_count()));
            mesh.positions.insert(mesh.positions.end(), {p.x, p.y, p.z});
            mesh.normals.insert(mesh.normals.end(), {n.x, n.y, n.z});
            auto rgb = emerald::scale(colour, .85f + .18f * (p.y - centre.y) / radius);
            mesh.colours.insert(mesh.colours.end(), {rgb.r, rgb.g, rgb.b});
            mesh.attributes.insert(mesh.attributes.end(), {0, 2, 1, 0});
        }
    };
    constexpr int sides = 6;
    std::array<V3, sides> foot, cap;
    float height = .56f + .26f * seed;
    for (int k = 0; k < sides; ++k) {
        float theta = 2 * std::numbers::pi_v<float> * k / sides + seed * 3;
        float r = .85f + .12f * std::sin(k * 4 + seed);
        float x = r * std::cos(theta), z = r * std::sin(theta);
        foot[k] = centre + V3{x, -.36f, z * .77f} * radius;
        cap[k] = centre + V3{.68f * x + .12f * seed, height + .23f * x - .15f * z, .51f * z} * radius;
    }
    for (int k = 0; k < sides; ++k) {
        int next = (k + 1) % sides;
        face(foot[k], foot[next], cap[k]);
        face(cap[k], foot[next], cap[next]);
        if (k > 0 && next != 0) {
            face(cap[0], cap[k], cap[next]);
            face(foot[0], foot[next], foot[k]);
        }
    }
}

struct Anchor {
    V3 point;
    float distance = 10;
    emerald::Colour colour;
};

inline void emit_groups(emerald::TerrainMesh& mesh, const emerald::TerrainInput& in,
                        const std::vector<std::array<Anchor, 3>>& groups) {
    for (size_t k = 0; k < groups.size(); ++k)
        for (int j = 0; j < 3; ++j) {
            auto [p, d, colour] = groups[k][j];
            if (d > 1) continue;
            float x = p.x - std::floor(p.x), z = p.z - std::floor(p.z);
            float seed = emerald::lattice(int(k % in.width) + in.x0 + int(in.origin[0]), 81 + j,
                                          int(k / in.width) + in.y0 + int(in.origin[2]));
            float r = std::min({x, 1 - x, z, 1 - z, (.19f + .068f * seed) / (1 + j)});
            if (r < .045f) continue;
            flake(mesh, p, r, seed, emerald::scale(colour, 1.02f + .065f * seed));
        }
}

// Snap each fragment to the actual displaced face. Keep the entire footprint
// within its blocked tile even where the cliff curves into an adjacent lawn.
inline void scatter(emerald::TerrainMesh& mesh, const emerald::TerrainInput& in, const std::vector<uint8_t>& blocked) {
    if (blocked.empty()) return;
    std::vector<std::array<Anchor, 3>> groups(in.tiles.size());
    for (size_t i = 0; i < mesh.vertex_count(); ++i) {
        auto* p = &mesh.positions[3 * i];
        const int x = int(std::floor(p[0])), z = int(std::floor(p[2]));
        int tx = x - in.x0, tz = z - in.y0;
        if (unsigned(tx) >= unsigned(in.width) || unsigned(tz) >= unsigned(in.height)) continue;
        size_t k = size_t(tz) * in.width + tx;
        if (!blocked[k] || mesh.normals[3 * i + 1] < .28f) continue;
        int u = x + int(in.origin[0]), v = z + int(in.origin[2]);
        float seed = emerald::lattice(u, 77, v);
        if (seed < .18f) continue;
        if (in.tiles[k].surface == emerald::TerrainTile::Surface::Boulder && p[1] > in.tiles[k].height + .28f) continue;
        const auto* rgb = &mesh.colours[3 * i];
        for (int j = 0; j < 3; ++j) {
            float dx = p[0] - x - .5f - .24f * emerald::lattice(u, 52 + j, v);
            float dz = p[2] - z - .58f - .22f * emerald::lattice(u, 32 + j, v);
            float distance = dx * dx + dz * dz + .055f * (p[1] - in.tiles[k].height);
            auto& target = groups[k][j];
            if (distance < target.distance) target = {{p[0], p[1], p[2]}, distance, {rgb[0], rgb[1], rgb[2]}};
        }
    }
    emit_groups(mesh, in, groups);
}

} // namespace talus
} // namespace gba3d
