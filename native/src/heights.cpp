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
    for (auto& [name, v] : root.at("maps").items()) {
        MapHeights m;
        m.width = v.at("width").get<int>();
        m.height = v.at("height").get<int>();
        const auto& rows = v.at("rows");
        if (static_cast<int>(rows.size()) != m.height) throw std::runtime_error(name + ": wrong number of rows");
        m.heights.reserve(static_cast<size_t>(m.width * m.height));
        for (const auto& r : rows) {
            auto row = r.get<std::string>();
            if (static_cast<int>(row.size()) != m.width) throw std::runtime_error(name + ": a row of the wrong width");
            for (char c : row) m.heights.push_back(static_cast<uint8_t>(digit(c)));
        }
        for (const auto& c : v.at("connections"))
            m.connections.push_back({direction(c.at("direction").get<std::string>()), c.at("offset").get<int>(),
                                     c.at("map").get<std::string>()});
        out.maps.emplace(name, std::move(m));
    }
    return out;
}

const MapHeights* Heights::map(const std::string& name) const {
    auto it = maps.find(name);
    return it == maps.end() ? nullptr : &it->second;
}

std::optional<int> Heights::at(const std::string& name, int x, int y) const {
    const MapHeights* m = map(name);
    if (!m) return std::nullopt;
    if (m->inside(x, y)) return m->at(x, y);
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
        if (o->inside(ox, oy)) return o->at(ox, oy);
    }
    return std::nullopt;
}

}  // namespace emerald
