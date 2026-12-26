// What a game's tiles mean to the views and the height solver (native/data/tiles_<game>.json,
// by hand; docs/game-data.md): each metatile behavior's class (a door, a ledge, tall grass,
// ...), the plain grass metatiles the views dress with tufts, and how the game splits
// metatile ids between a map's two tilesets. The classes are the same for every game; which
// behaviors have them is the game's.
#pragma once

#include <array>
#include <optional>
#include <set>
#include <string>
#include <string_view>
#include <unordered_map>

#include "data.hpp"

namespace emerald {

/// A behavior's class (tiles_<game>.json "behaviors").
enum class TileClass : uint8_t {
    None,
    Door,
    Warp,
    TallGrass,
    LongGrass,
    AshGrass,
    Pond,
    Ocean,
    Shallow,
    Waterfall,
    Ledge,
    LedgeCorner
};

class Tiles {
public:
    /// Parses tiles_<game>.json; behaviors are named as `d` names them (MB_...). Throws
    /// std::runtime_error (or nlohmann's errors) on an unknown class or behavior.
    static Tiles parse(std::string_view json, const Data& d);

    int metatiles_in_primary = 0, metatiles_total = 0;

    TileClass of_behavior(int behavior) const {
        return behavior >= 0 && behavior < 256 ? classes_[behavior] : TileClass::None;
    }
    /// A ledge's drop (Ledge), or for an outside corner (LedgeCorner) the drop whose quarter
    /// turn counter-clockwise is the other one (ledges.hpp): South for a south-east corner.
    /// The name of a behavior's class in tiles_<game>.json ("door", "ledge_s"), or "" for none.
    const char* class_name(int behavior) const {
        return behavior >= 0 && behavior < 256 && class_names_[behavior] ? class_names_[behavior] : "";
    }
    Dir ledge_facing(int behavior) const { return behavior >= 0 && behavior < 256 ? facing_[behavior] : Dir::None; }
    /// Plain grass that the views dress with a few tufts: metatile `mt` of a map whose
    /// tilesets are named `primary` and `secondary` (tileset symbols).
    bool grass_tuft(int mt, const std::string& primary, const std::string& secondary) const;
    /// Water drawn with a low rock ledge along the walls beside it. Beside
    /// level land it is the cut bank that land ends in.
    bool water_ledge(int mt, const std::string& primary, const std::string& secondary) const;
    /// Level land drawn with the lip of a cut bank along its north edge.
    bool bank_lip(int mt, const std::string& primary, const std::string& secondary) const;
    /// The turn of the inside ledge corner that metatile `mt` draws (ledges.hpp: South for the
    /// low ground's north-west corner), or None if it draws none.
    Dir ledge_corner(int mt, const std::string& primary, const std::string& secondary) const;

private:
    std::array<TileClass, 256> classes_{};
    std::array<Dir, 256> facing_{};
    std::array<const char*, 256> class_names_{};
    using Metatiles = std::unordered_map<std::string, std::set<int>>;   // tileset -> metatile ids
    bool listed(const Metatiles& in, int mt, const std::string& primary, const std::string& secondary) const;
    Metatiles tufts_, water_ledges_, bank_lips_;
    std::unordered_map<std::string, std::unordered_map<int, Dir>> corners_;   // tileset -> metatile id -> turn
};

}  // namespace emerald
