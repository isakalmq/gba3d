#include "heights.hpp"

#include <stdexcept>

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
    for (const auto& c : root.at("object_classes")) out.object_classes.push_back(c.get<std::string>());
    if (root.contains("ground_classes"))
        for (const auto& c : root.at("ground_classes"))
            out.ground_classes.push_back({c.at("name").get<std::string>(), colour(c.at("color").get<std::string>())});
    for (auto& [name, v] : root.at("maps").items()) {
        MapHeights m;
        m.width = v.at("width").get<int>();
        m.height = v.at("height").get<int>();
        const auto& rows = v.at("rows");
        auto read_rows = [&](const nlohmann::json& rs, std::vector<uint8_t>& into, const char* what) {
            if (static_cast<int>(rs.size()) != m.height) throw std::runtime_error(name + ": wrong number of " + what);
            for (const auto& r : rs) {
                auto row = r.get<std::string>();
                if (static_cast<int>(row.size()) != m.width) throw std::runtime_error(name + ": a row of " + what + " of the wrong width");
                for (char c : row) into.push_back(static_cast<uint8_t>(digit(c)));
            }
        };
        read_rows(rows, m.heights, "rows");
        read_rows(v.at("style_rows"), m.styles, "style_rows");
        for (const auto& c : v.at("ground_colors")) m.ground_colours.push_back(colour(c.get<std::string>()));
        read_rows(v.at("ground_rows"), m.ground, "ground_rows");
        read_rows(v.at("object_rows"), m.objects, "object_rows");
        if (v.contains("ground_class_rows")) {
            const auto& rs = v.at("ground_class_rows");
            if (static_cast<int>(rs.size()) != 2 * m.height) throw std::runtime_error(name + ": wrong number of ground_class_rows");
            for (const auto& r : rs) {
                auto row = r.get<std::string>();
                if (static_cast<int>(row.size()) != 2 * m.width) throw std::runtime_error(name + ": a row of ground_class_rows of the wrong width");
                for (char c : row) {
                    int k = digit(c);
                    if (k >= static_cast<int>(out.ground_classes.size())) throw std::runtime_error(name + ": a ground class is out of range");
                    m.ground_classes.push_back(static_cast<uint8_t>(k));
                }
            }
        }
        for (auto o : m.objects)
            if (o > out.object_classes.size()) throw std::runtime_error(name + ": a tile's object class is out of range");
        for (auto s : m.styles)
            if (s >= out.styles.size()) throw std::runtime_error(name + ": a tile's style is out of range");
        for (auto g : m.ground)
            if (g >= m.ground_colours.size()) throw std::runtime_error(name + ": a tile's ground colour is out of range");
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
    if (m->inside(x, y)) return Resolved{m, x, y, 0};
    Dir side = y >= m->height ? Dir::South : y < 0 ? Dir::North : x >= m->width ? Dir::East : Dir::West;
    for (const auto& c : m->connections) {
        if (c.direction != side) continue;
        const MapHeights* o = map(c.map);
        if (!o) continue;
        int ox = x, oy = y;
        switch (side) {
            case Dir::South: ox = x - c.offset, oy = y - m->height; break;
            case Dir::North: ox = x - c.offset, oy = y + o->height; break;
            case Dir::East: ox = x - m->width, oy = y - c.offset; break;
            case Dir::West: ox = x + o->width, oy = y - c.offset; break;
            default: break;
        }
        if (o->inside(ox, oy)) return Resolved{o, ox, oy, c.shift};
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

const std::string* Heights::object_at(const std::string& name, int x, int y) const {
    auto r = resolve(name, x, y);
    if (!r) return nullptr;
    int o = r->map->object(r->x, r->y);
    return o ? &object_classes[static_cast<size_t>(o - 1)] : nullptr;
}

}  // namespace emerald
