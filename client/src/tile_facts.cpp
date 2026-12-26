#include "tile_facts.hpp"

#include <functional>

#include "game.hpp"

using namespace godot;

namespace gba3d {

const emerald::TileInfo& TileFacts::at(const emerald::MapGrid& grid, const emerald::Game& game, const std::string& map,
                                       int version, int x, int y) {
    if (version != version_ || map != map_) {
        objects_ = game.objects.find(grid, map);
        cache_.clear();
        version_ = version;
        map_ = map;
    }
    if (cache_.size() > 20000) cache_.clear();   // a long walk across a big map
    auto [it, added] = cache_.try_emplace({x, y});
    if (added) it->second = emerald::describe_tile(grid, game, map, x, y, objects_);
    return it->second;
}

const char* layer_name(TileLayer layer) {
    switch (layer) {
        case TileLayer::None: return "none";
        case TileLayer::Collision: return "walkable";
        case TileLayer::Elevation: return "elevation";
        case TileLayer::Class: return "tile class";
        case TileLayer::Height: return "height";
        case TileLayer::Surface: return "cliff role";
        case TileLayer::Ground: return "ground";
        case TileLayer::Object: return "object";
    }
    return "";
}

std::string layer_value(TileLayer layer, const emerald::TileInfo& t, int quarter) {
    switch (layer) {
        case TileLayer::None: return "";
        case TileLayer::Collision:
            if (t.collision != 0) return "blocked";
            for (const auto& m : t.marks)
                if (m == "surfable") return "surfable";
            return "walkable";
        case TileLayer::Elevation: return "elevation " + std::to_string(t.elevation);
        case TileLayer::Class: return t.tile_class;
        case TileLayer::Height: return t.height ? "height " + std::to_string(*t.height) : "";
        case TileLayer::Surface: return t.surface == "ground" ? "" : t.surface;
        case TileLayer::Ground: return t.ground[static_cast<size_t>(quarter)];
        case TileLayer::Object: return t.object ? t.object->type : "";
    }
    return "";
}

namespace {
/// A colour of its own for each name, the same every time.
Color by_name(const std::string& name) {
    float hue = static_cast<float>(std::hash<std::string>{}(name) % 360) / 360.f;
    return Color::from_hsv(hue, 0.65f, 0.95f);
}
}  // namespace

Color layer_colour(TileLayer layer, const std::string& value, const emerald::TileInfo& t, const emerald::Game& game,
                   int quarter) {
    switch (layer) {
        case TileLayer::Collision:
            return value == "blocked"    ? Color(0.9f, 0.25f, 0.2f)
                   : value == "surfable" ? Color(0.25f, 0.5f, 1.f)
                                         : Color(0.3f, 0.85f, 0.35f);
        case TileLayer::Elevation:   // as the map viewer colours them
            return Color::from_hsv(static_cast<float>((t.elevation * 47 + 200) % 360) / 360.f, 0.7f, 0.9f);
        case TileLayer::Height:   // a step of hue per level, so neighbours differ
            return Color::from_hsv(static_cast<float>(((t.height ? *t.height : 0) * 40 % 360 + 360) % 360) / 360.f,
                                   0.75f, 0.95f);
        case TileLayer::Surface:
            return value == "face"     ? Color(0.9f, 0.27f, 0.27f)
                   : value == "lip"    ? Color(0.69f, 0.37f, 0.88f)
                   : value == "corner" ? Color(0.24f, 0.78f, 0.7f)
                                       : Color(0.6f, 0.6f, 0.6f);
        case TileLayer::Ground:
            for (const auto& c : game.heights.ground_classes)
                if (c.name == t.ground[static_cast<size_t>(quarter)]) return Color(c.colour.r, c.colour.g, c.colour.b);
            return by_name(value);
        default: return by_name(value);
    }
}

}  // namespace gba3d
