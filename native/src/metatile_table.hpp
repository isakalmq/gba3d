// What a game's tables say of single metatiles, by the tileset that draws them and the metatile's id.
#pragma once

#include <map>
#include <set>
#include <string>
#include <string_view>

#include "decode.hpp"
#include "map_grid.hpp"

namespace emerald {

template <class V>
using MetatileTable = std::map<std::string, std::map<decode::Hex, V>, std::less<>>;
using MetatileSet = std::map<std::string, std::set<decode::Hex>, std::less<>>;

/// A map's two tilesets, by name: metatile ids below `in_primary` are the first one's.
struct Tilesets {
    std::string primary, secondary;
    int in_primary = 0;

    static Tilesets of(const MapGrid& g, int in_primary) {
        if (!g.data) return {};
        return {g.data->tileset_name(g.primary_tileset), g.data->tileset_name(g.secondary_tileset), in_primary};
    }
    const std::string& of(int metatile) const { return metatile < in_primary ? primary : secondary; }

    /// What a table says of a metatile (for a set, its id): nullptr if nothing.
    const auto* find(const auto& table, int metatile) const {
        const auto ids = table.find(of(metatile));
        using Found = decltype(&value(ids->second.begin()));
        if (ids == table.end()) return Found{};
        const auto it = ids->second.find(decode::Hex{metatile});
        return it == ids->second.end() ? Found{} : &value(it);
    }

private:
    static const auto& value(const auto& it) {
        if constexpr (requires { it->second; }) return it->second;
        else return *it;
    }
};

}  // namespace emerald
