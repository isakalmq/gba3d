#include "tiles.hpp"

#include <stdexcept>

#include "nlohmann/json.hpp"

namespace emerald {

namespace {
struct Named {
    const char* name;
    TileClass cls;
    Dir facing;
};
constexpr Named Classes[] = {
    {"door", TileClass::Door, Dir::None},
    {"warp", TileClass::Warp, Dir::None},
    {"tall_grass", TileClass::TallGrass, Dir::None},
    {"long_grass", TileClass::LongGrass, Dir::None},
    {"ash_grass", TileClass::AshGrass, Dir::None},
    {"waterfall", TileClass::Waterfall, Dir::None},
    {"pond", TileClass::Pond, Dir::None},
    {"ocean", TileClass::Ocean, Dir::None},
    {"shallow", TileClass::Shallow, Dir::None},
    {"ledge_s", TileClass::Ledge, Dir::South},
    {"ledge_n", TileClass::Ledge, Dir::North},
    {"ledge_e", TileClass::Ledge, Dir::East},
    {"ledge_w", TileClass::Ledge, Dir::West},
    // an outside corner faces the drop whose ccw is the other (ledges.hpp)
    {"ledge_se", TileClass::LedgeCorner, Dir::South},
    {"ledge_ne", TileClass::LedgeCorner, Dir::East},
    {"ledge_nw", TileClass::LedgeCorner, Dir::North},
    {"ledge_sw", TileClass::LedgeCorner, Dir::West},
};

/// An inside corner's turn (ledges.hpp) by which corner of the low ground it is.
Dir corner_turn(std::string_view corner) {
    if (corner == "nw") return Dir::South;
    if (corner == "sw") return Dir::East;
    if (corner == "se") return Dir::North;
    if (corner == "ne") return Dir::West;
    return Dir::None;
}
}  // namespace

Tiles Tiles::parse(std::string_view text, const Data& d) {
    auto root = nlohmann::json::parse(text.begin(), text.end());
    Tiles t;
    const auto& mt = root.at("metatiles");
    t.metatiles_in_primary = mt.at("primary").get<int>();
    t.metatiles_total = mt.at("total").get<int>();
    if (t.metatiles_in_primary <= 0 || t.metatiles_total <= t.metatiles_in_primary)
        throw std::runtime_error("tiles: bad metatile counts");
    for (const auto& [beh, v] : root.at("behaviors").items()) {
        auto cls = v.get<std::string>();
        const Named* named = nullptr;
        for (const auto& n : Classes)
            if (cls == n.name) named = &n;
        if (!named) throw std::runtime_error("tiles: unknown class " + cls + " for " + beh);
        auto it = d.mb.find(beh);
        if (it == d.mb.end()) throw std::runtime_error("tiles: unknown behavior " + beh);
        if (it->second < 0 || it->second >= 256) throw std::runtime_error("tiles: behavior out of range " + beh);
        t.classes_[it->second] = named->cls;
        t.facing_[it->second] = named->facing;
        t.class_names_[it->second] = named->name;
    }
    auto metatiles = [&](const char* key, Metatiles& out) {
        if (auto list = root.find(key); list != root.end())
            for (const auto& [ts, ids] : list->items())
                for (const auto& id : ids) out[ts].insert(std::stoi(id.get<std::string>(), nullptr, 16));
    };
    metatiles("grass_tufts", t.tufts_);
    metatiles("water_ledges", t.water_ledges_);
    metatiles("bank_lips", t.bank_lips_);
    if (auto corners = root.find("ledge_corners"); corners != root.end())
        for (const auto& [ts, ids] : corners->items())
            for (const auto& [id, v] : ids.items()) {
                auto corner = v.get<std::string>();
                const Dir turn = corner_turn(corner);
                if (turn == Dir::None) throw std::runtime_error("tiles: unknown ledge corner " + corner + " for " + id);
                t.corners_[ts][std::stoi(id, nullptr, 16)] = turn;
            }
    return t;
}

bool Tiles::listed(const Metatiles& in, int mt, const std::string& primary, const std::string& secondary) const {
    auto it = in.find(mt < metatiles_in_primary ? primary : secondary);
    return it != in.end() && it->second.contains(mt);
}

bool Tiles::grass_tuft(int mt, const std::string& primary, const std::string& secondary) const {
    return listed(tufts_, mt, primary, secondary);
}

bool Tiles::water_ledge(int mt, const std::string& primary, const std::string& secondary) const {
    return listed(water_ledges_, mt, primary, secondary);
}

bool Tiles::bank_lip(int mt, const std::string& primary, const std::string& secondary) const {
    return listed(bank_lips_, mt, primary, secondary);
}

Dir Tiles::ledge_corner(int mt, const std::string& primary, const std::string& secondary) const {
    auto ts = corners_.find(mt < metatiles_in_primary ? primary : secondary);
    if (ts == corners_.end()) return Dir::None;
    auto it = ts->second.find(mt);
    return it != ts->second.end() ? it->second : Dir::None;
}

}  // namespace emerald
