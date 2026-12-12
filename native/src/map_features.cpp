#include "map_features.hpp"

#include "ledges.hpp"

namespace emerald::features {

namespace {
bool general(const MapGrid& g) {
    auto it = g.data->sym.find("gTileset_General");
    return it != g.data->sym.end() && g.primary_tileset == it->second;
}
}  // namespace

bool is_grass(const Data& d, int behavior) {
    if (!d.encounter.contains(behavior) || d.surfable.contains(behavior)) return false;
    auto it = d.mb_names.find(behavior);
    return it != d.mb_names.end() && it->second.find("GRASS") != std::string::npos;
}

bool is_plain_grass(const MapGrid& g, int x, int y) { return general(g) && g.drawn_metatile_at(x, y) == PlainGrass; }

std::vector<MapFeature> find(const MapGrid& g, int margin) {
    std::vector<MapFeature> out;
    const int O = G::MapOffset;
    for (int by = -margin; by < g.height + margin; by++)
        for (int bx = -margin; bx < g.width + margin; bx++)
            if (g.defined(bx, by) && g.collision(bx, by) == 0 && is_grass(*g.data, g.behavior_at(bx, by)))
                out.push_back({FeatureKind::TallGrass, bx - O, by - O});
    auto ledges = ledges::find(g);
    out.insert(out.end(), ledges.begin(), ledges.end());
    return out;
}

}  // namespace emerald::features
