// A visual estimate of how much grass grows between mowing and foot traffic.
// All distances are in map tiles. The result is a linearly filtered R8 texture.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace gba3d {

struct GrassSite {
    bool canopy = false, building = false, door = false, path = false, walkable = false;
};

inline std::vector<uint8_t> grass_growth(const std::vector<GrassSite>& sites, int width, int height) {
    auto index = [width](int x, int y) { return y * width + x; };
    auto inside = [=](int x, int y) { return x >= 0 && x < width && y >= 0 && y < height; };
    // Trace short approaches from entrances to the nearest street. Flood once
    // from all paths, so the cost doesn't grow with the number of buildings.
    constexpr int Reach = 10;
    std::vector<int> distance(sites.size(), Reach + 1), street;
    std::vector<float> wear(sites.size());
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
            if (sites[n].walkable && distance[n] > distance[i] + 1) {
                distance[n] = distance[i] + 1;
                street.push_back(n);
            }
        });
    }
    for (int i = 0; i < width * height; ++i) {
        if (!sites[i].door) continue;
        wear[i] = 1;
        // A doorway can itself be blocked. Start on its landing.
        int at = i + width;
        if (at >= width * height || !sites[at].walkable) continue;
        wear[at] = 1;
        while (distance[at] > 0 && distance[at] <= Reach) {
            int next = at;
            neighbours(at, [&](int n) {
                if (distance[n] < distance[next]) next = n;
            });
            at = next;
            wear[at] = std::max(wear[at], 0.48f);
        }
    }

    // Overlapping crowns share a plateau. Use the strongest influence of each
    // kind, so a long wall or a large paved square cannot swamp the whole lawn.
    struct Influence {
        float trees = 0, verge = 0, trim = 0, steps = 0;
    };
    std::vector<Influence> field(sites.size());
    auto falloff = [](float d, float start, float end) {
        float t = std::clamp((end - d) / (end - start), 0.f, 1.f);
        return t * t * (3 - 2 * t);
    };
    for (int i = 0; i < width * height; ++i) {
        const auto& s = sites[i];
        if (!s.canopy && !s.building && !s.path && !wear[i]) continue;
        const int radius = s.canopy ? 5 : 3;
        for (int dy = -radius; dy <= radius; ++dy)
            for (int dx = -radius; dx <= radius; ++dx) {
                int x = i % width + dx, y = i / width + dy;
                if (!inside(x, y)) continue;
                float d = std::sqrt(static_cast<float>(dx * dx + dy * dy));
                auto& f = field[index(x, y)];
                if (s.canopy) f.trees = std::max(f.trees, falloff(d, 0.7f, 4.7f));
                if (s.building) f.trim = std::max(f.trim, falloff(d, 0, 3));
                if (s.path || wear[i] > 0) f.verge = std::max(f.verge, falloff(d, 1.f, 2.8f) * (s.path ? 1.f : 0.5f));
                if (wear[i] > 0) f.steps = std::max(f.steps, wear[i] * falloff(d, 0, 1.8f));
            }
    }
    std::vector<uint8_t> growth(sites.size());
    for (size_t i = 0; i < sites.size(); ++i) {
        const auto& f = field[i];
        float lawn = 0.42f + 0.23f * f.verge - 0.23f * f.trim;
        lawn += (1 - lawn) * f.trees;
        lawn *= 1 - 0.92f * f.steps;
        growth[i] = sites[i].canopy ? 255 : static_cast<uint8_t>(std::lround(255 * lawn));
    }
    return growth;
}

}  // namespace gba3d
