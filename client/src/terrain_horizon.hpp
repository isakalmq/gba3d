#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <vector>

#include "terrain.hpp"

namespace gba3d {

// Bake sky obstruction before splitting the mesh into draw chunks. Only the
// densely sampled rock needs to cast a shadow. Open floors receive it too.
class TerrainHorizon {
    static constexpr int Scale = 5;
    int x0_, z0_, width_, depth_;
    std::vector<float> roof_;

    static int cell(float x) { return static_cast<int>(std::floor(x * Scale + 0.5f)); }
    int xcell(float x) const { return cell(x) - x0_; }
    int zcell(float z) const { return cell(z) - z0_; }

    // Test the elevation of the visible horizon along a spoke. Reject
    // samples below the tangent plane so a slope doesn't shade itself.
    float spoke(const float* p, const float* n, int dx, int dz) const {
        const int x = xcell(p[0]), z = zcell(p[2]);
        float blocked = 0;
        for (int step : {1, 2, 4, 7, 10}) {
            const int i = x + step * dx, j = z + step * dz;
            if (i < 0 || j < 0 || i >= width_ || j >= depth_) break;
            const float rise = roof_[size_t(j) * width_ + i] - p[1] - 0.075f;
            if (rise <= 0) continue;
            const float run = float(step) / Scale;
            const float facing = rise * n[1] + run * (dx * n[0] + dz * n[2]);
            const float distance = run * (dx && dz ? 1.414214f : 1.f);
            const float obstruction = std::min(rise, facing) / std::sqrt(rise * rise + distance * distance);
            blocked = std::max(blocked, obstruction * (1 - 0.32f * distance));
        }
        return blocked;
    }

public:
    explicit TerrainHorizon(const emerald::TerrainMesh& mesh) {
        float left = 0, right = 0, north = 0, south = 0;
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            const auto* p = &mesh.positions[3 * i];
            if (!i) left = right = p[0], north = south = p[2];
            left = std::min(left, p[0]);
            north = std::min(north, p[2]);
            right = std::max(right, p[0]);
            south = std::max(south, p[2]);
        }
        x0_ = cell(left);
        z0_ = cell(north);
        width_ = xcell(right) + 1;
        depth_ = zcell(south) + 1;
        roof_.assign(size_t(width_) * depth_, std::numeric_limits<float>::lowest());
        for (size_t i = 0; i < mesh.vertex_count(); ++i) {
            if (mesh.attributes[4 * i] < 0) continue;
            const auto* p = &mesh.positions[3 * i];
            auto& top = roof_[size_t(zcell(p[2])) * width_ + xcell(p[0])];
            top = std::max(top, p[1]);
        }
    }

    float obstruction(const float* p, const float* normal) const {
        float total = 0;
        for (int z = -1; z <= 1; ++z)
            for (int x = -1; x <= 1; ++x)
                if (x || z) total += spoke(p, normal, x, z);
        return total / 8;
    }
};

/// Samples along each side of a tile in model_shade, from edge to edge: as far apart as the
/// corners of the terrain's level ground, so that the two fade alike where they meet.
constexpr int ModelShadeSamples = 5;

/// The sky obstruction on the level ground that models bring to the tiles they stand on (the grass of
/// a ledge), a byte per sample (0.68, the most the shaders use, is 255): every tile has its own, as the
/// tiles beside it can lie lower. Zero on all other tiles: the terrain's vertices carry theirs.
inline std::vector<uint8_t> model_shade(const emerald::TerrainInput& in, const TerrainHorizon& horizon) {
    constexpr int N = ModelShadeSamples;
    constexpr float up[] = {0, 1, 0};
    std::vector<uint8_t> out(size_t(in.width) * in.height * N * N);
    for (int y = 0; y < in.height; ++y)
        for (int x = 0; x < in.width; ++x) {
            const auto& tile = in.at(x, y);
            if (!tile.pinned) continue;
            for (int j = 0; j < N; ++j)
                for (int i = 0; i < N; ++i) {
                    const float p[] = {in.x0 + x + float(i) / (N - 1), tile.height, in.y0 + y + float(j) / (N - 1)};
                    out[size_t(y * N + j) * in.width * N + x * N + i] =
                        uint8_t(std::lround(255 * std::min(1.f, horizon.obstruction(p, up) / 0.68f)));
                }
        }
    return out;
}

}  // namespace gba3d
