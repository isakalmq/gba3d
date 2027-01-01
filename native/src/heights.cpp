#include "heights.hpp"

#include <stdexcept>
#include <utility>

#include "nlohmann/json.hpp"

namespace emerald {

namespace {

Dir direction(const std::string& s) {
    if (s == "down") return Dir::South;
    if (s == "up") return Dir::North;
    if (s == "left") return Dir::West;
    if (s == "right") return Dir::East;
    throw std::runtime_error("bad connection direction " + s);
}

Colour colour(const std::string& hex) {
    if (hex.size() != 7 || hex[0] != '#') throw std::runtime_error("bad colour " + hex);
    auto byte = [&](int i) { return std::stoi(hex.substr(static_cast<size_t>(i), 2), nullptr, 16) / 255.f; };
    return {byte(1), byte(3), byte(5)};
}

TerrainStyle::Shape shape(const std::string& s) {
    using S = TerrainStyle::Shape;
    if (s == "creased") return S::Creased;
    if (s == "strata") return S::Strata;
    if (s == "rounded") return S::Rounded;
    if (s == "jagged") return S::Jagged;
    if (s == "smooth") return S::Smooth;
    throw std::runtime_error("bad terrain shape " + s);
}

int digit(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'z') return c - 'a' + 10;
    if (c >= 'A' && c <= 'Z') return c - 'A' + 36;
    throw std::runtime_error(std::string("bad height digit ") + c);
}

}  // namespace

Heights Heights::parse(std::string_view text) {
    auto root = nlohmann::json::parse(text.begin(), text.end());
    Heights out;
    out.game_code = root.at("game_code").get<std::string>();
    for (const auto& v : root.at("styles")) {
        TerrainStyle st;
        st.name = v.at("name").get<std::string>();
        st.shape = shape(v.at("shape").get<std::string>());
        st.steepness = v.value("steepness", st.steepness);
        st.relief = v.value("relief", st.relief);
        st.detail = v.value("detail", st.detail);
        st.bands = v.value("bands", st.bands);
        const auto& c = v.at("colors");
        st.top = colour(c.at("top").get<std::string>());
        st.lip = colour(c.at("lip").get<std::string>());
        st.face = colour(c.at("face").get<std::string>());
        st.crease = colour(c.at("crease").get<std::string>());
        out.styles.push_back(std::move(st));
    }
    if (root.contains("ground_classes"))
        for (const auto& c : root.at("ground_classes"))
            out.ground_classes.push_back({c.at("name").get<std::string>(), colour(c.at("color").get<std::string>()),
                                          c.value("fill_last", false), c.value("unknown", false)});
    auto ground_class = [&](char c, const std::string& where) {
        int k = digit(c);
        if (k >= static_cast<int>(out.ground_classes.size()))
            throw std::runtime_error(where + ": a ground class is out of range");
        return static_cast<uint8_t>(k);
    };
    if (root.contains("ground_outlines"))
        for (const auto& rs : root.at("ground_outlines")) {
            std::string cells;
            for (const auto& r : rs) cells += r.get<std::string>();
            GroundOutline o;
            if (rs.size() != GroundOutline::Size || cells.size() != o.classes.size())
                throw std::runtime_error("a ground outline of the wrong size");
            for (size_t i = 0; i < cells.size(); i++) o.classes[i] = ground_class(cells[i], "ground outlines");
            out.outlines.push_back(o);
        }
    for (auto& [name, v] : root.at("maps").items()) {
        MapHeights m;
        m.width = v.at("width").get<int>();
        m.height = v.at("height").get<int>();
        const auto& rows = v.at("rows");
        auto read_rows = [&](const nlohmann::json& rs, std::vector<uint8_t>& into, const char* what) {
            if (static_cast<int>(rs.size()) != m.height) throw std::runtime_error(name + ": wrong number of " + what);
            for (const auto& r : rs) {
                auto row = r.get<std::string>();
                if (static_cast<int>(row.size()) != m.width)
                    throw std::runtime_error(name + ": a row of " + what + " of the wrong width");
                for (char c : row) into.push_back(static_cast<uint8_t>(digit(c)));
            }
        };
        read_rows(rows, m.heights, "rows");
        if (v.contains("surface_rows")) {
            read_rows(v.at("surface_rows"), m.surfaces, "surface_rows");
            for (auto role : m.surfaces)
                if (role > static_cast<uint8_t>(SurfaceRole::Unknown))
                    throw std::runtime_error(name + ": unknown terrain surface");
        }
        read_rows(v.at("style_rows"), m.styles, "style_rows");
        for (const auto& c : v.at("ground_colors")) m.ground_colours.push_back(colour(c.get<std::string>()));
        read_rows(v.at("ground_rows"), m.ground, "ground_rows");
        if (v.contains("coastal_rows")) read_rows(v.at("coastal_rows"), m.coastal, "coastal_rows");
        if (v.contains("rock_rows") != v.contains("rock_water_rows"))
            throw std::runtime_error(name + ": rock coverage and water levels must be supplied together");
        if (v.contains("rock_rows")) {
            read_rows(v.at("rock_rows"), m.rocks, "rock_rows");
            read_rows(v.at("rock_water_rows"), m.rock_water, "rock_water_rows");
            for (size_t i = 0; i < m.rocks.size(); ++i) {
                auto r = m.rocks[i];
                if (r && (!(r & RockInSea) || r > (RockInSea | RockEdges)))
                    throw std::runtime_error(name + ": invalid rock flags");
                if (r && m.rock_water[i] >= m.heights[i])
                    throw std::runtime_error(name + ": sea rock must rise above its water");
            }
        }
        if (v.contains("ground_class_rows")) {
            const auto& rs = v.at("ground_class_rows");
            if (static_cast<int>(rs.size()) != 2 * m.height)
                throw std::runtime_error(name + ": wrong number of ground_class_rows");
            for (const auto& r : rs) {
                auto row = r.get<std::string>();
                if (static_cast<int>(row.size()) != 2 * m.width)
                    throw std::runtime_error(name + ": a row of ground_class_rows of the wrong width");
                for (char c : row) m.ground_classes.push_back(ground_class(c, name));
            }
        }
        if (v.contains("outline_rows")) {
            auto used = v.at("outlines").get<std::vector<size_t>>();
            for (auto i : used)
                if (i >= out.outlines.size()) throw std::runtime_error(name + ": a ground outline is out of range");
            std::vector<uint8_t> tiles;
            read_rows(v.at("outline_rows"), tiles, "outline_rows");
            for (auto t : tiles) {
                if (t > used.size()) throw std::runtime_error(name + ": a tile's ground outline is out of range");
                m.outlines.push_back(t ? static_cast<uint16_t>(used[t - 1u] + 1) : uint16_t{0});
            }
        }
        for (auto s : m.styles)
            if (s >= out.styles.size()) throw std::runtime_error(name + ": a tile's style is out of range");
        for (auto g : m.ground)
            if (g >= m.ground_colours.size())
                throw std::runtime_error(name + ": a tile's ground colour is out of range");
        if (v.contains("decks"))
            for (const auto& d : v.at("decks")) {
                int x = d.at(0).get<int>(), y = d.at(1).get<int>();
                int ux = d.at(3).get<int>(), uy = d.at(4).get<int>();
                if (!m.inside(x, y) || !m.inside(ux, uy))
                    throw std::runtime_error(name + ": a bridge's deck outside the map");
                auto& deck = m.decks[{x, y}] = {d.at(2).get<float>(), ux, uy};
                if (d.size() > 5) deck.rise_x = d.at(5).get<float>(), deck.rise_y = d.at(6).get<float>();
            }
        for (const auto& c : v.at("connections"))
            m.connections.push_back({direction(c.at("direction").get<std::string>()), c.at("offset").get<int>(),
                                     c.at("map").get<std::string>(), c.value("shift", 0)});
        out.maps.emplace(name, std::move(m));
    }
    return out;
}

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

std::vector<GroundLook> parse_ground_looks(std::string_view text, const std::vector<GroundClass>& classes) {
    auto root = nlohmann::json::parse(text.begin(), text.end());
    const auto& looks = root.at("looks");
    auto number = [](const nlohmann::json& v, const std::string& what, float most) {
        float f = v.get<float>();
        if (f < 0 || f > most)
            throw std::runtime_error("ground looks: " + what + " out of 0-" + (most > 1 ? "1.5" : "1"));
        return f;
    };
    auto unit = [&](const nlohmann::json& v, const std::string& what) { return number(v, what, 1); };
    std::vector<GroundLook> out(classes.size());
    for (size_t i = 0; i < classes.size(); i++) {
        auto it = looks.find(classes[i].name);
        if (it == looks.end()) continue;
        GroundLook& l = out[i];
        if (auto v = it->find("pattern"); v != it->end()) {
            using Pattern = GroundLook::Pattern;
            if (*v == "herringbone") l.pattern = Pattern::Herringbone;
            else if (*v == "cobbles") l.pattern = Pattern::Cobbles;
            else if (*v == "quay") l.pattern = Pattern::Quay;
            else if (*v == "fine_gravel") l.pattern = Pattern::FineGravel;
            else if (*v == "diamond_setts") l.pattern = Pattern::DiamondSetts;
            else if (*v == "turf") l.pattern = Pattern::Turf;
            else if (*v == "ash") l.pattern = Pattern::Ash;
            else if (*v == "loose_cobbles") l.pattern = Pattern::LooseCobbles;
            else if (*v == "trodden_grass") l.pattern = Pattern::TroddenGrass;
            else if (*v == "ripples") l.pattern = Pattern::Ripples;
            else if (*v == "dug_soil") l.pattern = Pattern::DugSoil;
            else if (*v == "dirt_path") l.pattern = Pattern::DirtPath;
            else throw std::runtime_error("ground looks: unknown pattern for " + classes[i].name);
        }
        l.stone = it->value("stone", false);
        if (auto v = it->find("lawn"); v != it->end()) l.lawn = unit(*v, classes[i].name + " lawn");
        if (auto v = it->find("sand"); v != it->end()) l.sand = unit(*v, classes[i].name + " sand");
        if (auto v = it->find("litter"); v != it->end()) l.litter = unit(*v, classes[i].name + " litter");
        if (auto v = it->find("stones"); v != it->end()) l.stones = unit(*v, classes[i].name + " stones");
        auto rgb = [&](const nlohmann::json& v, const char* what, float most = 1) {
            if (!v.is_array() || v.size() != 3)
                throw std::runtime_error("ground looks: " + classes[i].name + " " + what + " is not [r, g, b]");
            return Colour{number(v.at(0), what, most), number(v.at(1), what, most), number(v.at(2), what, most)};
        };
        if (auto v = it->find("colour"); v != it->end()) l.colour = rgb(*v, "colour");
        if (auto v = it->find("edges"); v != it->end()) {
            l.crisp = v->contains("*") || v->contains("rock");
            for (size_t k = 0; k < classes.size(); k++) {
                if (k == i) continue;
                // the most exact entry: the class, its family, any
                const std::string& other = classes[k].name;
                auto e = v->find(other);
                if (e == v->end()) e = v->find(other.substr(0, other.find('.')));
                if (e == v->end()) e = v->find("*");
                if (e == v->end()) continue;
                GroundEdge edge;
                if (auto c = e->find("rim"); c != e->end()) edge.rim = rgb(*c, "rim", 1.5f);
                if (auto c = e->find("band"); c != e->end()) edge.band = rgb(*c, "band", 1.5f);
                l.edges[static_cast<int>(k)] = edge;
            }
        }
    }
    return out;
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
