#include "heights.hpp"

#include <stdexcept>
#include <utility>

namespace emerald {

const MapHeights* Heights::map(const std::string& name) const {
    auto it = maps.find(name);
    return it == maps.end() ? nullptr : &it->second;
}

std::optional<Heights::Resolved> Heights::resolve(const std::string& name, int x, int y) const {
    const MapHeights* m = map(name);
    if (!m) return std::nullopt;
    return resolve(*m, x, y, 2);
}

std::optional<Heights::Resolved> Heights::resolve(const MapHeights& m, int x, int y, int hops) const {
    if (m.inside(x, y)) return Resolved{&m, x, y, 0};
    if (hops == 0) return std::nullopt;
    Dir side = gen3::side_past(x, y, m.width, m.height);
    for (const auto& c : m.connections) {
        if (c.direction != side) continue;
        const MapHeights* o = map(c.map);
        if (!o) continue;
        auto at = gen3::across(x, y, m.width, m.height, side, c.offset, o->width, o->height);
        if (!at) continue;
        if (auto r = resolve(*o, at->first, at->second, hops - 1))
            return Resolved{r->map, r->x, r->y, r->shift + c.shift};
    }
    return std::nullopt;
}

std::optional<int> Heights::at(const std::string& name, int x, int y) const {
    auto r = resolve(name, x, y);
    if (!r) return std::nullopt;
    return r->map->at(r->x, r->y) + r->shift;
}

std::optional<int> Heights::style_at(const std::string& name, int x, int y) const {
    auto r = resolve(name, x, y);
    if (!r) return std::nullopt;
    return r->map->style(r->x, r->y);
}

SurfaceRole Heights::surface_at(const std::string& name, int x, int y) const {
    auto r = resolve(name, x, y);
    if (!r || r->map->surfaces.empty()) return SurfaceRole::Unknown;
    return static_cast<SurfaceRole>(r->map->surfaces[static_cast<size_t>(r->y) * r->map->width + r->x]);
}

int Heights::rock_at(const std::string& name, int x, int y) const {
    auto r = resolve(name, x, y);
    return r ? r->map->rock(r->x, r->y) : 0;
}

std::optional<Heights::CoastalRock> Heights::coastal_at(const std::string& name, int x, int y) const {
    auto r = resolve(name, x, y);
    if (!r || r->map->coastal.empty()) return std::nullopt;
    int code = r->map->coastal[static_cast<size_t>(r->y) * r->map->width + r->x];
    if (!code) return std::nullopt;
    return CoastalRock{(code - 1) / 2 + r->shift, (code - 1) % 2 != 0};
}

std::optional<int> Heights::rock_water_at(const std::string& name, int x, int y) const {
    auto r = resolve(name, x, y);
    if (!r || !r->map->rock(r->x, r->y)) return std::nullopt;
    return r->map->rock_water[static_cast<size_t>(r->y) * r->map->width + r->x] + r->shift;
}

std::optional<Colour> Heights::ground_at(const std::string& name, int x, int y) const {
    auto r = resolve(name, x, y);
    if (!r) return std::nullopt;
    return r->map->ground_colours[static_cast<size_t>(r->map->ground_colour(r->x, r->y))];
}

std::optional<int> Heights::ground_class_at(const std::string& name, int qx, int qy) const {
    auto floor_half = [](int q) { return q >= 0 ? q / 2 : -((1 - q) / 2); };
    int x = floor_half(qx), y = floor_half(qy);
    auto r = resolve(name, x, y);
    if (!r || r->map->ground_classes.empty()) return std::nullopt;
    return r->map->ground_class(2 * r->x + (qx - 2 * x), 2 * r->y + (qy - 2 * y));
}

const GroundOutline* Heights::outline_at(const std::string& name, int x, int y) const {
    auto r = resolve(name, x, y);
    if (!r || r->map->outlines.empty()) return nullptr;
    int i = r->map->outlines[static_cast<size_t>(r->y) * r->map->width + r->x];
    return i ? &outlines[static_cast<size_t>(i - 1)] : nullptr;
}

std::optional<MapHeights::Deck> Heights::deck_at(const std::string& name, int x, int y) const {
    auto r = resolve(name, x, y);
    if (!r) return std::nullopt;
    auto it = r->map->decks.find({r->x, r->y});
    if (it == r->map->decks.end()) return std::nullopt;
    auto d = it->second;
    d.height += static_cast<float>(r->shift);
    d.under_x += x - r->x;
    d.under_y += y - r->y;
    return d;
}

namespace {

/// One fill_ground() pass: rings outward from the cells whose class `spreads`.
template <class Spreads>
void fill_rings(std::vector<int>& out, int w, int h, const std::vector<GroundClass>& classes,
                const std::vector<int>& levels, Spreads spreads) {
    auto neighbours = [&](int i, auto&& f) {
        int x = i % w, y = i / w;
        auto visit = [&](int j) {
            if (levels.empty() || levels[i] == levels[j]) f(j);
        };
        if (x > 0) visit(i - 1);
        if (x < w - 1) visit(i + 1);
        if (y > 0) visit(i - w);
        if (y < h - 1) visit(i + w);
    };
    std::vector<int> frontier;
    std::vector<char> seen(out.size(), 0);
    for (int i = 0; i < static_cast<int>(out.size()); i++) {
        if (out[i] >= 0) continue;
        bool next_to = false;
        neighbours(i, [&](int j) { next_to = next_to || spreads(out[j]); });
        if (next_to) frontier.push_back(i), seen[i] = 1;
    }
    std::vector<std::pair<int, int>> assigned;
    while (!frontier.empty()) {
        assigned.clear();
        for (int i : frontier) {
            std::pair<int, int> votes[4];   // (class, count)
            int n = 0;
            neighbours(i, [&](int j) {
                if (!spreads(out[j])) return;
                for (int k = 0; k < n; k++)
                    if (votes[k].first == out[j]) return void(votes[k].second++);
                votes[n++] = {out[j], 1};
            });
            int best = votes[0].first, count = votes[0].second;
            for (int k = 1; k < n; k++)
                if (votes[k].second > count ||
                    (votes[k].second == count && classes[votes[k].first].name < classes[best].name))
                    best = votes[k].first, count = votes[k].second;
            assigned.push_back({i, best});
        }
        for (auto [i, c] : assigned) out[i] = c;
        std::vector<int> next;
        for (int i : frontier)
            neighbours(i, [&](int j) {
                if (out[j] < 0 && !seen[j]) seen[j] = 1, next.push_back(j);
            });
        frontier = std::move(next);
    }
}

}  // namespace

void fill_ground(std::vector<int>& cells, int w, int h, const std::vector<GroundClass>& classes,
                 const std::vector<int>& levels) {
    if (!levels.empty() && levels.size() != cells.size()) throw std::invalid_argument("ground levels must match cells");
    const int n = static_cast<int>(classes.size());
    for (int& c : cells)
        if (c >= n || (c >= 0 && classes[c].unknown)) c = -1;
    fill_rings(cells, w, h, classes, levels, [&](int c) { return c >= 0 && !classes[c].fill_last; });
    fill_rings(cells, w, h, classes, levels, [&](int c) { return c >= 0; });
}

}  // namespace emerald
