#include "tile_info.hpp"

#include <cstdio>

#include "game.hpp"
#include "heights.hpp"
#include "tiles.hpp"

namespace emerald {

namespace {

const char* surface_name(SurfaceRole r) {
    switch (r) {
        case SurfaceRole::Ground: return "ground";
        case SurfaceRole::Face: return "face";
        case SurfaceRole::Lip: return "lip";
        case SurfaceRole::Corner: return "corner";
        case SurfaceRole::Unknown: return "unknown";
    }
    return "";
}

std::string hex(int v, int digits) {
    char buf[16];
    std::snprintf(buf, sizeof buf, "0x%0*X", digits, v);
    return buf;
}

std::string join(const std::vector<std::string>& parts, const char* sep) {
    std::string out;
    for (const auto& p : parts) out += (out.empty() ? "" : sep) + p;
    return out;
}

}  // namespace

TileInfo describe_tile(const MapGrid& grid, const Game& game, const std::string& map, int x, int y,
                       const std::vector<ObjectInstance>& objects) {
    const Data& d = game.data;
    const Tiles& tiles = game.tiles;
    const Heights& heights = game.heights;
    TileInfo t;
    t.x = x;
    t.y = y;
    auto [w, h] = grid.map_bounds();
    t.in_map = x >= 0 && y >= 0 && x < w && y < h;
    const int bx = x + grid.offset, by = y + grid.offset;
    t.in_buffer = grid.defined(bx, by);
    t.metatile = grid.drawn_metatile(bx, by);
    const std::string primary = d.tileset_name(grid.primary_tileset),
                      secondary = d.tileset_name(grid.secondary_tileset);
    if (t.metatile >= 0) t.tileset = t.metatile < tiles.metatiles_in_primary ? primary : secondary;
    t.behavior = grid.drawn_behavior(bx, by);
    if (auto it = d.mb_names.find(t.behavior); it != d.mb_names.end()) t.behavior_name = it->second;
    t.tile_class = tiles.class_name(t.behavior);
    if (t.in_buffer) {
        t.collision = grid.collision(bx, by);
        t.elevation = grid.elevation(bx, by);
    }
    if (d.surfable.contains(t.behavior)) t.marks.emplace_back("surfable");
    if (d.encounter.contains(t.behavior)) t.marks.emplace_back("encounter");
    if (d.reflective.contains(t.behavior)) t.marks.emplace_back("reflective");
    if (t.metatile >= 0) {
        if (tiles.grass_tuft(t.metatile, primary, secondary)) t.marks.emplace_back("grass_tuft");
        if (tiles.water_ledge(t.metatile, primary, secondary)) t.marks.emplace_back("water_ledge");
        if (tiles.bank_lip(t.metatile, primary, secondary)) t.marks.emplace_back("bank_lip");
        if (tiles.ledge_corner(t.metatile, primary, secondary) != Dir::None) t.marks.emplace_back("ledge_corner");
    }
    if (heights.map(map)) {
        t.height = heights.at(map, x, y);
        if (auto style = heights.style_at(map, x, y); style && *style >= 0 && *style < int(heights.styles.size()))
            t.style = heights.styles[*style].name;
        t.surface = surface_name(heights.surface_at(map, x, y));
        for (int q = 0; q < 4; q++)
            if (auto c = heights.ground_class_at(map, 2 * x + (q & 1), 2 * y + (q >> 1));
                c && *c >= 0 && *c < int(heights.ground_classes.size()))
                t.ground[q] = heights.ground_classes[*c].name;
        t.rock = heights.rock_at(map, x, y);
        if (auto deck = heights.deck_at(map, x, y)) t.deck_height = deck->height;
    }
    for (const auto& o : objects)
        if (o.covers(x, y)) {
            t.object = o;
            break;
        }
    return t;
}

std::vector<std::pair<std::string, std::string>> TileInfo::lines() const {
    std::vector<std::pair<std::string, std::string>> out;
    out.emplace_back("tile", std::to_string(x) + "," + std::to_string(y) +
                                 (in_map      ? ""
                                  : in_buffer ? " (past the map's edge)"
                                              : " (border)"));
    out.emplace_back("metatile", metatile < 0 ? "-" : hex(metatile, 3) + (tileset.empty() ? "" : " " + tileset));
    out.emplace_back("behaviour", hex(behavior, 2) + " " + behavior_name);
    out.emplace_back("class", tile_class.empty() ? "-" : tile_class);
    out.emplace_back("collision", std::to_string(collision) + "  elevation " + std::to_string(elevation));
    if (!marks.empty()) out.emplace_back("marks", join(marks, ", "));
    if (height || !surface.empty()) {
        out.emplace_back("height", (height ? std::to_string(*height) : "-") + "  " + surface +
                                       (style.empty() ? "" : "  style " + style));
        std::vector<std::string> g;
        for (const auto& c : ground) g.push_back(c.empty() ? "?" : c);
        out.emplace_back("ground", g[0] + " " + g[1] + " / " + g[2] + " " + g[3]);
    }
    if (rock)
        out.emplace_back("rock",
                         (rock & RockInSea ? "in the sea" : "") + std::string(rock & RockEdges ? " edges" : ""));
    if (deck_height) out.emplace_back("deck", "height " + std::to_string(*deck_height));
    if (object) {
        std::string o = object->type;
        if (!object->mapped.empty() && object->mapped != object->type) o += " (table: " + object->mapped + ")";
        o += " at " + std::to_string(object->x) + "," + std::to_string(object->y) + " " +
             std::to_string(object->width) + "x" + std::to_string(object->height);
        if (object->fragment) o += " fragment";
        out.emplace_back("object", o);
    }
    return out;
}

std::string TileInfo::one_line(const std::string& map) const {
    std::string s = map;
    for (const auto& [label, value] : lines()) s += "  " + label + ": " + value;
    return s;
}

}  // namespace emerald
