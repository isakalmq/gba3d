#include "map_features.hpp"

#include "ledges.hpp"
#include "game.hpp"

namespace emerald::features {

std::optional<FeatureKind> grass_kind(const Data& d, int behavior) {
    switch (Game::of(d).tiles.of_behavior(behavior)) {
        case TileClass::TallGrass: return FeatureKind::TallGrass;
        case TileClass::LongGrass: return FeatureKind::LongGrass;
        case TileClass::AshGrass: return FeatureKind::AshGrass;
        default: return std::nullopt;
    }
}

bool is_plain_grass(const MapGrid& g, int x, int y) {
    const Data& d = *g.data;
    auto name = [&](uint32_t ts) {
        auto it = d.tileset_names.find(ts);
        return it != d.tileset_names.end() ? it->second : std::string();
    };
    return Game::of(d).tiles.grass_tuft(g.drawn_metatile_at(x, y), name(g.primary_tileset), name(g.secondary_tileset));
}

std::vector<MapFeature> find(const MapGrid& g, int margin) {
    std::vector<MapFeature> out;
    const int O = g.offset;
    for (int by = -margin; by < g.height + margin; by++)
        for (int bx = -margin; bx < g.width + margin; bx++)
            if (g.defined(bx, by) && g.collision(bx, by) == 0)
                if (auto grass = grass_kind(*g.data, g.behavior_at(bx, by))) out.push_back({*grass, bx - O, by - O});
    auto ledges = ledges::find(g);
    out.insert(out.end(), ledges.begin(), ledges.end());
    return out;
}

}  // namespace emerald::features
