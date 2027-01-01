// Group terrain vertices that shade together without allocating a node for every position.
#pragma once

#include <bit>
#include <cmath>
#include <cstdint>
#include <vector>

#include "terrain_math.hpp"

namespace emerald {

class TerrainNormals {
public:
    // Each vertex contributes at most once. Keep the table at most half full so a
    // linear probe always finds an empty slot, even when every position is distinct.
    explicit TerrainNormals(size_t vertices) : slots_(std::bit_ceil(2 * vertices)), group_(vertices) {
        sums_.reserve(vertices);
    }

    void add(size_t vertex, V3 p, V3 normal) {
        auto quantize = [](float v) { return static_cast<int32_t>(std::lround(v * 4096)); };
        const Point point{quantize(p.x), quantize(p.y), quantize(p.z)};
        // Mix high bits into the low ones as tile corners are multiples of 4096.
        uint32_t hash = point.x * 73856093u ^ point.y * 19349663u ^ point.z * 83492791u;
        hash ^= hash >> 16;
        hash *= 0x7feb352du;
        hash ^= hash >> 15;
        const size_t mask = slots_.size() - 1;
        size_t slot = hash & mask;
        // Slots hold one-based indices. Compare all coordinates on a hash collision.
        while (slots_[slot] && sums_[slots_[slot] - 1].point != point) slot = (slot + 1) & mask;
        if (!slots_[slot]) {
            sums_.push_back({point, {}});
            slots_[slot] = static_cast<uint32_t>(sums_.size());
        }
        const uint32_t index = slots_[slot] - 1;
        group_[vertex] = index;
        auto& sum = sums_[index].normal;
        sum = sum + normal;
    }

    V3 at(size_t vertex) const { return sums_[group_[vertex]].normal; }

private:
    struct Point {
        int32_t x, y, z;
        bool operator==(const Point&) const = default;
    };
    struct Sum {
        Point point;
        V3 normal;
    };
    std::vector<uint32_t> slots_, group_;
    std::vector<Sum> sums_;
};

} // namespace emerald
