#include "tiles.hpp"

#include <algorithm>
#include <stdexcept>

namespace emerald {

using decode::optional;
using decode::required;

constexpr auto names(Tag<Tiles::Corner>) { return std::array{"nw", "sw", "se", "ne"}; }

namespace {

constexpr Tiles::Kind NoKind{"", TileClass::None, Dir::None};
constexpr Tiles::Kind Kinds[] = {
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
    {"ledge_se", TileClass::LedgeCorner, Dir::South},
    {"ledge_ne", TileClass::LedgeCorner, Dir::East},
    {"ledge_nw", TileClass::LedgeCorner, Dir::North},
    {"ledge_sw", TileClass::LedgeCorner, Dir::West},
};
/// By Tiles::Corner.
constexpr Dir CornerTurns[] = {Dir::South, Dir::East, Dir::North, Dir::West};

struct File {
    struct Counts {
        int primary = 0, total = 0;
    } metatiles;
    std::map<std::string, std::string> behaviors;
    MetatileSet grass_tufts, water_ledges, bank_lips;
    MetatileTable<Tiles::Corner> ledge_corners;
};
constexpr auto fields(Tag<File::Counts>) {
    return std::tuple{required("primary", &File::Counts::primary), required("total", &File::Counts::total)};
}
constexpr auto fields(Tag<File>) {
    return std::tuple{required("metatiles", &File::metatiles),     required("behaviors", &File::behaviors),
                      optional("grass_tufts", &File::grass_tufts), optional("water_ledges", &File::water_ledges),
                      optional("bank_lips", &File::bank_lips),     optional("ledge_corners", &File::ledge_corners)};
}
const char* invalid(const File::Counts& c) {
    return c.primary <= 0 || c.total <= c.primary ? "isn't a split of the ids" : nullptr;
}

}  // namespace

Tiles Tiles::parse(std::string_view text, const Data& d) {
    auto file = decode::parse_or_throw<File>(text, "tiles");
    Tiles t;
    t.metatiles_in_primary = file.metatiles.primary;
    t.metatiles_total = file.metatiles.total;
    for (const auto& [name, kind] : file.behaviors) {
        const auto* named = std::ranges::find(Kinds, kind, [](const Kind& k) { return std::string_view(k.name); });
        if (named == std::end(Kinds)) throw std::runtime_error("tiles: unknown class " + kind + " for " + name);
        t.kinds_.at(static_cast<size_t>(d.behavior(name))) = named;
    }
    t.tufts_ = std::move(file.grass_tufts);
    t.water_ledges_ = std::move(file.water_ledges);
    t.bank_lips_ = std::move(file.bank_lips);
    t.corners_ = std::move(file.ledge_corners);
    return t;
}

const Tiles::Kind& Tiles::kind(int behavior) const {
    const bool known = behavior >= 0 && static_cast<size_t>(behavior) < kinds_.size() && kinds_[behavior];
    return known ? *kinds_[behavior] : NoKind;
}

bool Tiles::listed(const MetatileSet& in, int mt, const std::string& primary, const std::string& secondary) const {
    return Tilesets{primary, secondary, metatiles_in_primary}.find(in, mt) != nullptr;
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
    const Corner* corner = Tilesets{primary, secondary, metatiles_in_primary}.find(corners_, mt);
    return corner ? CornerTurns[static_cast<size_t>(*corner)] : Dir::None;
}

}  // namespace emerald
