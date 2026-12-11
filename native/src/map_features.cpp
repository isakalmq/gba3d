#include "map_features.hpp"

#include <algorithm>

#include "ledges.hpp"

namespace emerald::features {

namespace {
constexpr int TrunkLeft[] = {0x1DC, 0x1E4, 0x1E6};
constexpr int TrunkRight[] = {0x1DD, 0x1E5, 0x1E7};
constexpr int TreeTiles[] = {0x1CE, 0x1CF, 0x1D4, 0x1D5, 0x1D6, 0x1D7, 0x1DC, 0x1DD, 0x1E4, 0x1E5, 0x1E6, 0x1E7};

template <size_t N>
bool contains(const int (&set)[N], int v) { return std::find(set, set + N, v) != set + N; }

BuildingBlock block(FeatureKind kind, int w, int h, std::vector<int> cells, bool mirrored = false) {
    return {kind, w, h, std::move(cells), mirrored};
}

const std::vector<BuildingBlock> Buildings = {
    // Brendan's house in Littleroot (door in column 3 of the bottom row)
    block(FeatureKind::House, 5, 5, {
        0x208, 0x209, 0x209, 0x209, 0x20A,
        0x210, 0x211, 0x211, 0x211, 0x212,
        0x218, 0x219, 0x219, 0x219, 0x21A,
        0x222, 0x232, 0x230, 0x240, 0x221,
        0x22A, 0x23A, 0x238, 0x248, 0x229}),
    // May's, its mirror image
    block(FeatureKind::House, 5, 5, {
        0x208, 0x209, 0x209, 0x209, 0x20A,
        0x210, 0x211, 0x211, 0x211, 0x212,
        0x218, 0x219, 0x219, 0x219, 0x21A,
        0x220, 0x240, 0x231, 0x232, 0x223,
        0x228, 0x248, 0x239, 0x23A, 0x22B}, true),
    // Professor Birch's lab (columns 3-9, rows 12-16 of Littleroot): the roof row with the top
    // of its vent, two more rows of roof, then the wall with the door in column 4 of the
    // bottom row
    block(FeatureKind::Lab, 7, 5, {
        0x20C, 0x242, 0x243, 0x20D, 0x20D, 0x20D, 0x20E,
        0x214, 0x24A, 0x24B, 0x215, 0x215, 0x215, 0x216,
        0x214, 0x215, 0x215, 0x215, 0x215, 0x215, 0x216,
        0x21E, 0x20F, 0x20F, 0x22C, 0x241, 0x22D, 0x21F,
        0x226, 0x217, 0x217, 0x234, 0x249, 0x235, 0x227}),
    // The Pokémon Center as every town has it (General tileset 0x048-0x063): roof row, two
    // rows of roof and wall, then the wall with the door in column 1
    block(FeatureKind::PokemonCenter, 4, 4, {
        Any, Any, Any, Any,
        0x050, 0x051, 0x052, 0x053,
        0x058, 0x059, 0x05A, 0x05B,
        Any, 0x061, 0x062, Any}),
    // The Poké Mart (General tileset 0x028-0x043), laid out like the Pokémon Center
    block(FeatureKind::Mart, 4, 4, {
        Any, Any, Any, Any,
        0x030, 0x031, 0x032, 0x033,
        0x038, 0x039, 0x03A, 0x03B,
        Any, 0x041, 0x042, Any}),
    // Oldale Town's two houses (Petalburg tileset 0x26C-0x28F, door 0x287 in column 1)
    block(FeatureKind::OldaleHouse, 4, 4, {
        0x26C, 0x26D, 0x26D, 0x26E,
        0x274, 0x275, 0x275, 0x276,
        0x27C, 0x27F, 0x27D, 0x27E,
        0x284, 0x287, 0x28F, 0x286}),
};

bool matches(const MapGrid& g, int bx, int by, const BuildingBlock& b) {
    for (int j = 0; j < b.height; j++)
        for (int i = 0; i < b.width; i++) {
            int want = b.at(i, j);
            if (!g.defined(bx + i, by + j) || (want != Any && g.metatile(bx + i, by + j) != want)) return false;
        }
    return true;
}

bool general(const MapGrid& g) {
    auto it = g.data->sym.find("gTileset_General");
    return it != g.data->sym.end() && g.primary_tileset == it->second;
}
}  // namespace

std::span<const BuildingBlock> buildings() { return Buildings; }

bool is_building(FeatureKind k) {
    return k == FeatureKind::House || k == FeatureKind::Lab || k == FeatureKind::PokemonCenter ||
           k == FeatureKind::Mart || k == FeatureKind::OldaleHouse;
}

std::pair<int, int> block_size(FeatureKind kind) {
    for (auto& b : Buildings)
        if (b.kind == kind) return {b.width, b.height};
    return {1, 1};
}

bool is_grass(const Data& d, int behavior) {
    if (!d.encounter.contains(behavior) || d.surfable.contains(behavior)) return false;
    auto it = d.mb_names.find(behavior);
    return it != d.mb_names.end() && it->second.find("GRASS") != std::string::npos;
}

bool is_tree_tile(const MapGrid& g, int x, int y) { return general(g) && contains(TreeTiles, g.drawn_metatile_at(x, y)); }
bool is_flower_tile(const MapGrid& g, int x, int y) { return general(g) && g.drawn_metatile_at(x, y) == Flowers; }
bool is_sign_tile(const MapGrid& g, int x, int y) { return general(g) && g.drawn_metatile_at(x, y) == Sign; }
bool is_plain_grass(const MapGrid& g, int x, int y) { return general(g) && g.drawn_metatile_at(x, y) == PlainGrass; }

std::vector<MapFeature> find(const MapGrid& g, int margin) {
    std::vector<MapFeature> out;
    bool gen = general(g);
    const int O = G::MapOffset;
    if (gen)
        for (auto& b : Buildings)
            for (int by = 0; by + b.height <= g.height; by++)
                for (int bx = 0; bx + b.width <= g.width; bx++)
                    if (matches(g, bx, by, b)) out.push_back({b.kind, bx - O, by - O, b.mirrored});
    for (int by = -margin; by < g.height + margin; by++)
        for (int bx = -margin; bx < g.width + margin; bx++) {
            int x = bx - O, y = by - O;
            int mt = g.drawn_metatile(bx, by);
            if (gen) {
                if (contains(TrunkLeft, mt) && contains(TrunkRight, g.drawn_metatile(bx + 1, by))) {
                    out.push_back({FeatureKind::Tree, x, y});
                    continue;
                }
                if (mt == Flowers) { out.push_back({FeatureKind::Flowers, x, y}); continue; }
                if (mt == Sign) { out.push_back({FeatureKind::Sign, x, y}); continue; }
            }
            if (g.defined(bx, by) && g.collision(bx, by) == 0 && is_grass(*g.data, g.behavior_at(bx, by)))
                out.push_back({FeatureKind::TallGrass, x, y});
        }
    auto ledges = ledges::find(g);
    out.insert(out.end(), ledges.begin(), ledges.end());
    return out;
}

}  // namespace emerald::features
