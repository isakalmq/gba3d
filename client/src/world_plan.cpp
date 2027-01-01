#include "world_plan.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <map>
#include <numbers>
#include <optional>
#include <set>

#include "grass_growth.hpp"
#include "ledges.hpp"
#include "map_features.hpp"

using namespace emerald;

namespace gba3d {

namespace {

constexpr float Tau = 2 * std::numbers::pi_v<float>;

/// Ground colours (sRGB) where the heights have none: past the maps, in the border.
const Colour Ground{0.45f, 0.62f, 0.38f}, BorderGround{0.3f, 0.45f, 0.26f};

// props of the kits: our overworld models (tools/blender/overworld) and, for plain grass, the Kenney
// Nature Kit (CC0, see assets/kenney_nature/License.txt). Names are paths under assets/.
const char* GrassTuft = "kenney_nature/grass";

/// Our mesh for a tile of tall grass, by its kind; tufts come in four shapes, picked by `pick` (0-1).
std::string tall_grass(FeatureKind kind, float pick) {
    if (kind == FeatureKind::LongGrass) return "overworld/tall_grass#long";
    const std::string shape = std::to_string(std::min(static_cast<int>(pick * 4), 3));
    return (kind == FeatureKind::AshGrass ? "overworld/tall_grass#ash_" : "overworld/tall_grass#tuft_") + shape;
}

/// The boxes of the view's own, made by every plan in this order (WorldView3D has their meshes).
const char* const Boxes[] = {"floor", "floor_dark", "wall", "water", "door", "cliff", "blocked", "identified"};

float floor_height(int elev) { return elev == 0 || elev == 15 ? 0 : (elev - 3) * 0.5f; }

/// The terrain style whose colours the ledge kit is painted in (tools/blender/overworld/ledges.py).
constexpr const char* LedgeStyle = "rock";

/// The kit's mesh for a ledge shape; each is modelled dropping south and turned by yaw. A step has
/// ground behind it that really is higher.
std::string ledge_piece(LedgeShape shape, bool step) {
    const char* name = step ? "ledge_step" : "ledge_straight";
    switch (shape) {
        case LedgeShape::OuterCorner: name = step ? "ledge_step_outer" : "ledge_corner_outer"; break;
        case LedgeShape::InnerCorner: name = step ? "ledge_step_inner" : "ledge_corner_inner"; break;
        // a step ends at the cliff or the higher ground beside it, as straight as it runs
        case LedgeShape::EndLeft: name = step ? name : "ledge_end_left"; break;
        case LedgeShape::EndRight: name = step ? name : "ledge_end_right"; break;
        case LedgeShape::Single: name = step ? name : "ledge_single"; break;
        default: break;
    }
    return std::string("overworld/ledges#") + name;
}

/// The yaw that turns a model facing south to face d.
float yaw_of(Dir d) {
    constexpr float Pi = std::numbers::pi_v<float>;
    switch (d) {
        case Dir::North: return Pi;
        case Dir::East: return Pi / 2;
        case Dir::West: return -Pi / 2;
        default: return 0;
    }
}

uint8_t byte(float v) { return static_cast<uint8_t>(std::lround(std::clamp(v, 0.f, 1.f) * 255)); }

using ObjectsOn = std::map<std::pair<int, int>, const ObjectInstance*>;

/// A tile of a bridge (ObjectType::Ground::Bridge): the level of the water drawn under it and
/// the height its deck stands at.
struct Deck {
    float water = 0, top = 0;
};

/// The tiles of the bridges among the objects, by tile. A bridge is the tiles of one bridge type
/// that touch: the water under all of it lies as low as the lowest water beside it (a dock's
/// planks are the game's walkable ground, high over the sea), else at its own tiles' height
/// (a bridge over a pond, which the game draws at the land's level). Its deck stands at each
/// tile's own height, or where people can't stand on it (the tip of a dock), as high as the
/// highest of its tiles next to it they can.
std::map<std::pair<int, int>, Deck> bridge_decks(const MapGrid& grid, const Data& d, const ObjectsOn& object_on,
                                                 const auto& type_of, const auto& ground_of) {
    std::map<std::pair<int, int>, Deck> decks;
    auto bridge = [&](int x, int y) -> const std::string* {
        auto it = object_on.find({x, y});
        if (it == object_on.end()) return nullptr;
        const ObjectType* t = type_of(it->second->type);
        return t && t->ground == ObjectType::Ground::Bridge ? &it->second->type : nullptr;
    };
    auto walkable = [&](int x, int y) {
        return grid.defined(x + grid.offset, y + grid.offset) && grid.collision(x + grid.offset, y + grid.offset) == 0;
    };
    constexpr std::pair<int, int> Sides[] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
    for (const auto& [at, o] : object_on) {
        const std::string* type = bridge(at.first, at.second);
        if (!type || decks.contains(at)) continue;
        // the whole bridge, and the lowest water beside it
        std::vector<std::pair<int, int>> tiles{at}, todo{at};
        std::set<std::pair<int, int>> seen{at};
        std::optional<float> water;
        while (!todo.empty()) {
            auto [x, y] = todo.back();
            todo.pop_back();
            for (auto [dx, dy] : Sides) {
                std::pair<int, int> n{x + dx, y + dy};
                if (const std::string* t = bridge(n.first, n.second); t && *t == *type) {
                    if (seen.insert(n).second) tiles.push_back(n), todo.push_back(n);
                } else if (grid.defined(n.first + grid.offset, n.second + grid.offset) &&
                           d.surfable.contains(grid.behavior_at(n.first + grid.offset, n.second + grid.offset))) {
                    float h = ground_of(n.first, n.second);
                    water = water ? std::min(*water, h) : h;
                }
            }
        }
        for (auto [x, y] : tiles) {
            float top = ground_of(x, y);
            if (!walkable(x, y)) {
                std::optional<float> beside;
                for (auto [dx, dy] : Sides)
                    if (seen.contains({x + dx, y + dy}) && walkable(x + dx, y + dy))
                        beside = std::max(beside.value_or(-1e9f), ground_of(x + dx, y + dy));
                top = beside.value_or(top);
            }
            decks[{x, y}] = {std::min(water.value_or(top), ground_of(x, y)), top};
        }
    }
    return decks;
}

/// The edges of a tile of a kit where the kit stops (not joined), named as its mesh lies
/// before it's turned: n, e, s, w in that order. A quarter turn takes the model's north to
/// the world's west, its east to north, south to east and west to south.
std::string open_edges(unsigned connections, bool turned) {
    using O = ObjectInstance;
    const unsigned model[4][2] = {{O::North, O::West}, {O::East, O::North}, {O::South, O::East}, {O::West, O::South}};
    std::string edges;
    for (int i = 0; i < 4; i++)
        if (!(connections & model[i][turned ? 1 : 0])) edges += "nesw"[i];
    return edges;
}

/// Whether the connected run through a piece of a kit is longer north to south than east to
/// west, counting its joined tiles both ways (a tie, as at a junction, counts as north-south).
bool runs_north_south(const ObjectsOn& object_on, const ObjectInstance& o) {
    auto run = [&](unsigned forward, unsigned back, int dx, int dy) {
        int n = 1;
        for (auto [edge, step] : {std::pair{forward, 1}, std::pair{back, -1}}) {
            const ObjectInstance* at = &o;
            for (int i = 1; at->connections & edge; i++) {
                auto it = object_on.find({o.x + dx * step * i, o.y + dy * step * i});
                if (it == object_on.end()) break;
                at = it->second;
                n++;
            }
        }
        return n;
    };
    return run(ObjectInstance::South, ObjectInstance::North, 0, 1) >=
           run(ObjectInstance::East, ObjectInstance::West, 1, 0);
}

}  // namespace

// -- Xform ----------------------------------------------------------------------------------

Xform Xform::translate(float x, float y, float z) {
    Xform t;
    t.origin[0] = x, t.origin[1] = y, t.origin[2] = z;
    return t;
}

Xform Xform::place(float x, float y, float z, float yaw, float scale) {
    // Godot's Basis(Vector3(0, 1, 0), yaw), then scaled
    Xform t = translate(x, y, z);
    float c = std::cos(yaw), s = std::sin(yaw);
    float rows[3][3] = {{c, 0, s}, {0, 1, 0}, {-s, 0, c}};
    for (int i = 0; i < 3; i++)
        for (int j = 0; j < 3; j++) t.basis[i][j] = rows[i][j] * scale;
    return t;
}

Xform Xform::between(const float (&a)[3], const float (&b)[3]) {
    const float along[3] = {b[0] - a[0], b[1] - a[1], b[2] - a[2]};
    const float flat = std::hypot(along[0], along[2]), length = std::hypot(flat, along[1]);
    // z stays level, square to the way it goes, and y is square to both
    const float side[3] = {-along[2] / flat, 0, along[0] / flat};
    const float up[3] = {-along[0] * along[1] / (flat * length), flat / length, -along[2] * along[1] / (flat * length)};
    Xform t = translate(a[0], a[1], a[2]);
    for (int i = 0; i < 3; i++) t.basis[i][0] = along[i], t.basis[i][1] = up[i], t.basis[i][2] = side[i];
    return t;
}

FloatParts float_parts(const WorldPlan::Float& f, size_t log, FloatPose pose) {
    const FloatingBody& b = f.body;
    const float r = b.buoyancy.girth, across = b.buoyancy.logs[log];
    const bool east = b.lies_east();
    // the model lies north to south; one lying east to west has its south end in the east
    auto lying = [&](float height, float slope, float wide) {
        Xform t = Xform::translate(static_cast<float>(b.x) + static_cast<float>(b.width) / 2 + (east ? 0 : across),
                                   f.surface + height,
                                   static_cast<float>(b.y) + static_cast<float>(b.height) / 2 + (east ? across : 0));
        const float n = std::sqrt(1 + slope * slope);
        const float side[3] = {east ? 0.f : 1.f, 0, east ? -1.f : 0.f};
        const float along[3] = {east ? 1 / n : 0, slope / n, east ? 0 : 1 / n};
        const float up[3] = {east ? -slope / n : 0, 1 / n, east ? 0 : -slope / n};
        for (int i = 0; i < 3; i++) t.basis[i][0] = side[i] * wide, t.basis[i][1] = up[i], t.basis[i][2] = along[i];
        return t;
    };
    // the foam keeps to the log's sides: how wide the log is at the water's surface
    auto width_at = [&](float top) { return std::sqrt(std::max(0.f, r * r - (r - top) * (r - top))); };
    const float wide = std::max(width_at(std::min(pose.height, r)) / width_at(std::min(b.rest, r)), 0.3f);
    // the dark streak where it lies under water comes up as the log goes under, at each end for itself
    auto shown = [](float top) {
        const float t = std::clamp((0.02f - top) / 0.07f, 0.f, 1.f);
        return -0.045f * (1 - t * t * (3 - 2 * t));
    };
    const float north = shown(pose.height - pose.slope * 0.5f), south = shown(pose.height + pose.slope * 0.5f);
    return {lying(pose.height, pose.slope, 1), lying(0, 0, wide), lying((north + south) / 2, south - north, 1)};
}

Xform Xform::scaled(float sx, float sy, float sz) const {
    Xform t = *this;
    const float s[3] = {sx, sy, sz};
    for (int i = 0; i < 3; i++)
        for (int j = 0; j < 3; j++) t.basis[i][j] *= s[i];
    return t;
}

Xform Xform::scaled_local(float sx, float sy, float sz) const {
    Xform t = *this;
    const float s[3] = {sx, sy, sz};
    for (int i = 0; i < 3; i++)
        for (int j = 0; j < 3; j++) t.basis[i][j] *= s[j];
    return t;
}

Xform Xform::sloped(float east, float south) const {
    Xform t = *this;
    for (int j = 0; j < 3; j++) t.basis[1][j] += east * basis[0][j] + south * basis[2][j];
    return t;
}

// -- ground ---------------------------------------------------------------------------------

float GroundHeights::at(const MapGrid& grid, int x, int y) const {
    if (heights_ && !map_.empty()) {
        if (auto h = heights_->at(map_, x, y)) return *h * HalfStep;
        // no map covers the tile (past a corner, or a side without a connection): as high as
        // the nearest tile of the map
        auto [w, hh] = grid.map_bounds();
        return heights_->at(map_, std::clamp(x, 0, w - 1), std::clamp(y, 0, hh - 1)).value_or(0) * HalfStep;
    }
    int bx = x + grid.offset, by = y + grid.offset;
    return grid.defined(bx, by) ? floor_height(grid.elevation(bx, by)) : 0;
}

GroundShade::GroundShade(int x_, int z_, int width_tiles, int depth_tiles)
    : x(x_),
      z(z_),
      width(width_tiles * Samples),
      depth(depth_tiles * Samples),
      shade(static_cast<size_t>(width) * static_cast<size_t>(depth), 0) {}

void GroundShade::stamp(float cx, float cz, float half_x, float half_z, float reach) {
    if (reach <= 0.f) return;
    float px = cx - x, pz = cz - z;
    int x0 = std::max(0, static_cast<int>((px - half_x - reach) * Samples));
    int z0 = std::max(0, static_cast<int>((pz - half_z - reach) * Samples));
    int x1 = std::min(width, static_cast<int>(std::ceil((px + half_x + reach) * Samples)));
    int z1 = std::min(depth, static_cast<int>(std::ceil((pz + half_z + reach) * Samples)));
    for (int j = z0; j < z1; ++j) {
        float dz = std::max(0.f, std::abs((j + 0.5f) / Samples - pz) - half_z);
        for (int i = x0; i < x1; ++i) {
            float dx = std::max(0.f, std::abs((i + 0.5f) / Samples - px) - half_x);
            float weight = std::max(0.f, 1.f - std::sqrt(dx * dx + dz * dz) / reach);
            // Overlapping canopies share shade without turning the forest floor black.
            auto& dst = shade[static_cast<size_t>(j) * width + i];
            dst = std::max(dst, static_cast<uint8_t>(255.f * weight * weight));
        }
    }
}

float tile_hash(int x, int y, int salt) {
    // unsigned, so the products wrap (as the C# client's unchecked ints did)
    uint32_t h = static_cast<uint32_t>(x) * 73856093u ^ static_cast<uint32_t>(y) * 19349663u ^
                 static_cast<uint32_t>(salt) * 83492791u;
    h ^= h >> 13;
    h *= 0x5bd1e995;
    h ^= h >> 15;
    return (h & 0xFFFFFF) / static_cast<float>(0x1000000);
}

const WorldPlan::Batch* WorldPlan::batch(const std::string& name) const {
    for (const auto& b : batches)
        if (b.name == name) return &b;
    return nullptr;
}

// -- the plan -------------------------------------------------------------------------------

WorldPlan plan_world(const MapGrid& drawn, const Game& game, const std::string& map_name, WorldOrigin origin,
                     const WorldPlan* previous) {
    WorldPlan plan;
    const Data& d = game.data;
    const Heights& heights = game.heights;
    const MapHeights* solved = heights.map(map_name);
    // props' looks are seeded by where they stand in the world (origin), not in this map, so
    // the same tree is the same tree when it's seen from the map next door
    auto wh = [&](int x, int y, int salt) { return tile_hash(x + origin.x, y + origin.y, salt); };
    // one batch per kind of block / prop, so even large maps are a handful of draw calls
    std::map<std::string, size_t> index;
    for (const char* name : Boxes) {
        index[name] = plan.batches.size();
        plan.batches.push_back({name, {}});
    }
    auto at = [&](const char* name) -> std::vector<Xform>& { return plan.batches[index[name]].xf; };
    auto prop = [&](const std::string& name, const Xform& xf, const TerrainStyle* rock = nullptr) {
        auto [it, added] = index.try_emplace(rock ? name + " of " + rock->name : name, plan.batches.size());
        if (added) plan.batches.push_back({.name = name, .xf = {}, .rock = rock});
        plan.batches[it->second].xf.push_back(xf);
    };
    auto translate = [](float x, float y, float z) { return Xform::translate(x, y, z); };

    auto [mw, mh] = drawn.map_bounds();
    // Use solved heights only for the layout the buffer holds.
    plan.ground = GroundHeights(&heights, solved && solved->width == mw && solved->height == mh ? map_name : "");
    const std::string& heights_map = plan.ground.map();
    constexpr int Margin = BorderMargin;
    int x0 = -drawn.offset - Margin, y0 = -drawn.offset - Margin;
    int x1 = mw + drawn.offset + 1 + Margin, y1 = mh + drawn.offset + Margin;
    auto found = features::find(drawn, Margin);
    // ledge tiles, and the way to each one's foot: a ridge piece instead of a wall box (dressed below)
    std::map<std::pair<int, int>, std::pair<int, int>> ledges;
    for (const auto& f : found)
        if (f.kind == FeatureKind::Ledge) ledges[{f.x, f.y}] = ledges::to_foot(f.ledge, f.facing);
    // objects (objects.hpp: trees, signs, buildings, ...), and which one stands on each tile
    const ObjectMap& objects = game.objects;
    const Tiles& tiles = game.tiles;
    auto placed = objects.find(drawn, map_name, Margin);
    // Some boulder metatiles also form offshore outcrops. Leave those to the terrain.
    std::erase_if(placed, [&](const ObjectInstance& o) {
        const auto* type = objects.type(o.type);
        if (!type || type->ground != ObjectType::Ground::Boulder) return false;
        if (heights_map.empty()) return true;
        for (int dy = 0; dy < o.height; ++dy)
            for (int dx = 0; dx < o.width; ++dx)
                if (heights.rock_at(heights_map, o.x + dx, o.y + dy) & emerald::RockInSea) return true;
        return false;
    });
    // A ledge's inside corner is a plain blocked tile that the ledge finder recognises by the
    // ridges running into it; the object table may also list its metatile as an unnamed
    // object. The ridge piece is what it draws, not a crate.
    std::erase_if(placed, [&](const ObjectInstance& o) {
        const ObjectType* t = objects.type(o.type);
        if (t && t->identified) return false;
        for (int j = 0; j < o.height; j++)
            for (int i = 0; i < o.width; i++)
                if (ledges.contains({o.x + i, o.y + j})) return true;
        return false;
    });
    ObjectsOn object_on;
    for (const auto& o : placed)
        for (int j = 0; j < o.height; j++)
            for (int i = 0; i < o.width; i++)
                if (object_on.try_emplace({o.x + i, o.y + j}, &o).second)
                    if (const ObjectType* t = objects.type(o.type)) {
                        if (t->wet) plan.puddles.insert({o.x + i, o.y + j});
                        if (t->stand_height != 0) plan.stand_heights[{o.x + i, o.y + j}] = t->stand_height;
                        if (!t->risers.empty()) plan.risers[{o.x + i, o.y + j}] = t->risers;
                    }
    // from here on the grid is the ground's: that beside a bridge carries on under it
    std::map<std::pair<int, int>, std::pair<int, int>> under;   // where the ground of a deck's tile comes from
    std::map<std::pair<int, int>, ObjectInstance> below_decks;   // and the objects that stand on it there
    auto lay_open = [&](const ObjectType& type, int x, int y) {
        auto deck = heights.deck_at(heights_map, x, y);
        const int bx = x + drawn.offset, by = y + drawn.offset;
        if (!deck || !drawn.defined(bx, by)) return;
        const int ux = deck->under_x + drawn.offset, uy = deck->under_y + drawn.offset;
        if (type.deck) {   // its other parts (rails, pillars) are only beside it
            auto& on = plan.decks[{x, y}] = {deck->height * HalfStep, std::nullopt, deck->rise_x * HalfStep,
                                             deck->rise_y * HalfStep};
            if (drawn.elevation(bx, by) == gen3::MultiLevel) on.under = drawn.elevation(ux, uy);
        }
        if (!drawn.defined(ux, uy)) return;
        if (!plan.under_decks) plan.under_decks = drawn;
        MapGrid& open = *plan.under_decks;
        const auto to = static_cast<size_t>(by) * drawn.width + bx, from = static_cast<size_t>(uy) * drawn.width + ux;
        open.blocks[to] = drawn.blocks[from];
        open.behaviors[to] = drawn.behaviors[from];
        under[{x, y}] = {deck->under_x, deck->under_y};
        const auto beside = object_on.find({deck->under_x, deck->under_y});
        if (!type.objects_under || beside == object_on.end()) return;
        const ObjectInstance& o = *beside->second;
        if (o.width != 1 || o.height != 1 || o.fragment) return;
        auto& same = below_decks[{x, y}] = o;
        same.x = x, same.y = y;
    };
    for (const auto& o : placed) {
        const ObjectType* t = objects.type(o.type);
        if (!t || t->ground != ObjectType::Ground::Overpass) continue;
        for (int j = 0; j < o.height; j++)
            for (int i = 0; i < o.width; i++) lay_open(*t, o.x + i, o.y + j);
    }
    const MapGrid& grid = plan.under_decks ? *plan.under_decks : drawn;
    auto defined_at = [&](int x, int y) { return grid.defined(x + grid.offset, y + grid.offset); };
    auto ground_of = [&](int x, int y) { return plan.ground.at(grid, x, y); };
    auto decks = bridge_decks(grid, d, object_on, [&](const std::string& t) { return objects.type(t); }, ground_of);
    // with solved heights the ground is one terrain mesh (terrain.hpp) instead of boxes
    const bool terrain = plan.ground.solved();
    plan.terrain = terrain;
    TerrainInput& tin = plan.terrain_input;
    if (terrain) {
        tin.x0 = x0, tin.y0 = y0, tin.width = x1 - x0, tin.height = y1 - y0;
        tin.styles = &heights.styles;
        tin.origin[0] = static_cast<float>(origin.x);
        tin.origin[1] = origin.height;
        tin.origin[2] = static_cast<float>(origin.y);
    }
    // the open sea past the map (the border block) lies at the level most of the map's water has
    float border_sea = 0;
    {
        std::map<float, int> levels;
        for (int by = 0; by < grid.height; by++)
            for (int bx = 0; bx < grid.width; bx++)
                if (grid.defined(bx, by) && d.surfable.contains(grid.behavior_at(bx, by)))
                    levels[ground_of(bx - grid.offset, by - grid.offset)]++;
        if (!levels.empty())
            border_sea = std::max_element(levels.begin(), levels.end(), [](auto& a, auto& b) {
                             return a.second < b.second;
                         })->first;
    }
    const std::string primary = d.tileset_name(grid.primary_tileset);
    const std::string secondary = d.tileset_name(grid.secondary_tileset);
    // what the grid, the objects and the heights say of every tile, for the bridge to decide
    // what its surface is (terrain_plan.hpp)
    const bool grow = terrain && !heights.ground_classes.empty();
    std::vector<GrassSite> sites;
    if (grow) sites.reserve(static_cast<size_t>(tin.width) * tin.height);
    auto facts_of = [&](int x, int y) {
        using Source = TerrainFacts::Source;
        const int bx = x + grid.offset, by = y + grid.offset;
        const auto below = under.find({x, y});
        const auto it = object_on.find(below == under.end() ? std::pair{x, y} : below->second);
        const ObjectType* object = it == object_on.end() ? nullptr : objects.type(it->second->type);
        TerrainFacts f;
        f.height = ground_of(x, y);
        for (int q = 0; q < 4; ++q)
            f.ground[q] = heights.ground_class_at(heights_map, 2 * x + q % 2, 2 * y + q / 2).value_or(-1);
        if (grow) {
            auto& site = sites.emplace_back();
            site.canopy = object && object->canopy;
            site.building = object && object->model && !object->model->scene.empty() && !object->model->flat;
            if (object) {
                site.stairs = !object->risers.empty();
                site.object = GrassProfiles::match(game.grass_profiles.objects, object->name);
            }
            for (int q = 0; q < 4; ++q) {
                if (f.ground[q] < 0) continue;
                const auto& name = heights.ground_classes[static_cast<size_t>(f.ground[q])].name;
                site.ground[q] = GrassProfiles::match(game.grass_profiles.ground, name);
                site.path |= site.ground[q] && site.ground[q]->path;
            }
        }
        if (!defined_at(x, y)) {
            // outside the buffer the game draws the border block: the open sea past a
            // route's edge is water; border trees get ground to stand on
            f.water = !object && d.surfable.contains(grid.drawn_behavior(bx, by));
            f.top = BorderGround;
            if (f.water) f.height = border_sea;
            if (grow && f.water) sites.back().open_sea = true;
            if (f.water || object) f.source = Source::Border;
            return f;
        }
        const int beh = grid.behavior_at(bx, by);
        const TileClass cls = tiles.of_behavior(beh);
        const bool inside = x >= 0 && y >= 0 && x < mw && y < mh;
        f.source = Source::Map;
        f.style = heights.style_at(heights_map, x, y).value_or(0);
        f.top = heights.ground_at(heights_map, x, y).value_or(inside ? Ground : BorderGround);
        f.blocked = grid.collision(bx, by) != 0;
        f.water = d.surfable.contains(beh);
        f.shallow = cls == TileClass::Shallow;
        const int mt = grid.drawn_metatile(bx, by);
        f.cut_bank = cls == TileClass::Pond || tiles.water_ledge(mt, primary, secondary);
        f.bank_lip = tiles.bank_lip(mt, primary, secondary);
        f.waterfall = cls == TileClass::Waterfall;
        if (f.waterfall) plan.falls.insert({x, y});
        // An opening in a cliff leaves the tile to the terrain, which cuts it.
        if (object && object->ground == ObjectType::Ground::Cliff) f.opening = object->opening;
        else if (object) f.object = object->ground;
        f.raised = object && object->stand_height != 0;
        if (const auto ledge = ledges.find({x, y}); ledge != ledges.end())
            f.ledge = true, std::tie(f.drops_x, f.drops_y) = ledge->second;
        if (grow) {
            auto& site = sites.back();
            site.door = cls == TileClass::Door;
            site.freshwater = cls == TileClass::Pond || f.waterfall;
            site.water = cls == TileClass::Ocean;
            site.walkable = !f.blocked && !f.water && !f.ledge && !site.canopy && !site.building;
        }
        if (auto deck = decks.find({x, y}); deck != decks.end()) f.under_bridge = deck->second.water;
        if (auto coast = heights.coastal_at(heights_map, x, y)) {
            f.coast = coast->base * HalfStep;
            f.coast_wet = coast->wet;
        }
        if (int rock = heights.rock_at(heights_map, x, y); rock & emerald::RockInSea) {
            f.sea_rock = heights.rock_water_at(heights_map, x, y).value_or(0) * HalfStep;
            f.rock_edges = static_cast<uint8_t>(rock & emerald::RockEdges);
        }
        f.role = heights.surface_at(heights_map, x, y);
        // A cliff's corner the game left open, though nobody can get to it (Route 126), is rock too.
        if (!f.blocked && !object && f.role == SurfaceRole::Corner)
            f.blocked = grid.collision(bx - 1, by) && grid.collision(bx + 1, by) && grid.collision(bx, by - 1) &&
                        grid.collision(bx, by + 1);
        return f;
    };
    TerrainMap facts;
    facts.width = x1 - x0, facts.height = y1 - y0;
    facts.tiles.reserve(static_cast<size_t>(facts.width) * facts.height);
    for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++) facts.tiles.push_back(facts_of(x, y));
    for (const auto& o : placed)
        if (const auto* type = objects.type(o.type); type && type->ground == ObjectType::Ground::Boulder)
            facts.boulders.push_back({o.x - x0, o.y - y0, o.width, o.height});
    if (terrain) facts.ground_classes = heights.ground_classes, facts.ground_looks = game.ground_looks;
    TerrainPlan ground = classify_terrain(facts);
    auto window = [&](int x, int y) { return static_cast<size_t>(y - y0) * facts.width + (x - x0); };

    if (grow) {
        for (size_t i = 0; i < sites.size(); ++i) sites[i].terrain(ground.tiles[i]);
        plan.grass_growth = grass_growth(sites, tin.width, tin.height, game.grass_profiles);
    }

    using Surface = ShoreSurface;
    std::vector<ShoreCell> surfaces;
    surfaces.reserve(static_cast<size_t>(grid.width) * grid.height);
    for (int y = -grid.offset; y < grid.height - grid.offset; y++)
        for (int x = -grid.offset; x < grid.width - grid.offset; x++) {
            auto& cell = surfaces.emplace_back(ground.shore[window(x, y)]);
            // without solved heights the ground is boxes, with nothing steep at the water
            if (!terrain && cell.surface != Surface::Water) cell.surface = Surface::Default;
        }

    for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++) {
            const TerrainFacts& f = facts.at(x - x0, y - y0);
            const TerrainTile& t = ground.tiles[window(x, y)];
            if (f.source == TerrainFacts::Source::Absent) continue;
            const float cx = x + 0.5f, cz = y + 0.5f, h = t.height;
            const bool inside = x >= 0 && y >= 0 && x < mw && y < mh, defined = f.source == TerrainFacts::Source::Map;
            // A box a tenth high, its top at the water's level: over wet rock, which goes down into it, but
            // just under dry ground as low. Boxes have no bent edges to carry it on under.
            const float below = t.waterline() ? 0.05f : 0.054f;
            if (auto level = water_plane(t); level && (terrain || t.is_water()))
                at("water").push_back(translate(cx, *level - below, cz));
            if (!terrain) {
                // a cliff box down to the lowest neighbour: solved heights step up by whole tiles
                float low = h;
                for (Dir dir : Dirs) {
                    auto [dx, dy] = dir_vec(dir);
                    if (defined && defined_at(x + dx, y + dy)) low = std::min(low, ground_of(x + dx, y + dy));
                }
                if (h - low > 0.01f)
                    at("cliff").push_back(translate(cx, (h + low) / 2 - 0.2f, cz).scaled(1, h - low, 1));
                if (!t.is_water())
                    at(inside && defined ? "floor" : "floor_dark").push_back(translate(cx, h - 0.1f, cz));
            }
            // water, and what is dressed below, or shaped by the terrain
            if (!defined || t.is_water() || f.object || f.ledge) continue;
            const bool shaped = terrain && t.surface != TerrainTile::Surface::Floor;
            if (shaped && f.blocked) continue;
            if (tiles.of_behavior(grid.behavior_at(x + grid.offset, y + grid.offset)) == TileClass::Door &&
                !objects.plain_ground(grid, x + grid.offset, y + grid.offset))
                at("door").push_back(translate(cx, h + 0.5f, cz + 0.4f));
            else if (shaped) continue;
            else if (!terrain && f.blocked) at("wall").push_back(translate(cx, h + 0.6f, cz));
            else if (features::is_plain_grass(grid, x, y)) {
                float growth = grow ? plan.grass_growth[2 * window(x, y)] / 255.f : 0.42f;
                if (wh(x, y, 7) < 0.28f * growth) {
                    float px = cx + (wh(x, y, 8) - 0.5f) * 0.6f, pz = cz + (wh(x, y, 9) - 0.5f) * 0.6f;
                    prop(GrassTuft, Xform::place(px, h, pz, wh(x, y, 11) * Tau, 1.4f).scaled(1, 0.5f + growth, 1));
                }
            }
        }
    if (terrain) tin.tiles = ground.tiles;

    // the water's style per cell: filtered independently of distance. Blue counts water only,
    // so land cannot dilute a pond at the bank or create waves at a corner.
    plan.water = !at("water").empty();
    if (plan.water) {
        plan.water_styles.assign(4 * static_cast<size_t>(grid.width) * grid.height, 0);
        plan.water_ledges.assign(static_cast<size_t>(grid.width) * grid.height, 0);
        plan.water_banks.assign(plan.water_ledges.size(), 0);
        auto in_pond = [&](int x, int y) {
            for (int dy = -1; dy <= 1; ++dy)
                for (int dx = -1; dx <= 1; ++dx)
                    if (tiles.of_behavior(grid.drawn_behavior(x + dx, y + dy)) == TileClass::Pond) return true;
            return false;
        };
        for (int y = 0; y < grid.height; ++y)
            for (int x = 0; x < grid.width; ++x) {
                int beh = grid.drawn_behavior(x, y); // past the buffer, the border's sea
                auto surface = surfaces[static_cast<size_t>(y) * grid.width + x].surface;
                if (surface == Surface::Cliff || surface == Surface::Edge ||
                    (surface == Surface::Default && !d.surfable.contains(beh)))
                    continue;
                TileClass cls = tiles.of_behavior(beh);
                // the water under a rock's foot is the pond's or the sea's around it
                if (surface != Surface::Default && !d.surfable.contains(beh) && in_pond(x, y)) cls = TileClass::Pond;
                size_t i = 4 * (static_cast<size_t>(y) * grid.width + x);
                const bool pond = cls == TileClass::Pond;
                plan.water_styles[i] = pond ? 255 : 0;
                plan.water_styles[i + 1] = cls == TileClass::Ocean || (surface != Surface::Default && !pond) ? 255 : 0;
                plan.water_styles[i + 2] = 255;
                if (tiles.water_ledge(grid.drawn_metatile(x, y), primary, secondary)) plan.water_ledges[i / 4] = 255;
                if (surfaces[i / 4].banked && cls != TileClass::Pond) plan.water_banks[i / 4] = 255;
                // still water the game draws reflections in (a pond, Sootopolis's crater lake)
                if (surface == Surface::Default && d.reflective.contains(beh)) {
                    plan.water_styles[i + 3] = 255;
                    int mx = x - grid.offset, my = y - grid.offset;
                    plan.reflections.push_back({mx + 0.5f, my + 0.5f, ground_of(mx, my)});
                }
            }
        // The ledge starts at the drawn waterline, which can lie inside the wall's own tile: carry
        // the mark over the walls (not the rocks standing in the sea), so it isn't filtered away there.
        const auto marked = plan.water_ledges;
        auto ledge = [&](int x, int y) {
            return x >= 0 && y >= 0 && x < grid.width && y < grid.height &&
                   marked[static_cast<size_t>(y) * grid.width + x] != 0;
        };
        for (int y = 0; y < grid.height; ++y)
            for (int x = 0; x < grid.width; ++x) {
                const size_t i = static_cast<size_t>(y) * grid.width + x;
                const auto& f = facts.at(x - grid.offset - x0, y - grid.offset - y0);
                if ((surfaces[i].surface != Surface::Outcrop && surfaces[i].surface != Surface::Cliff) || f.sea_rock)
                    continue;
                for (int dy = -1; dy <= 1; ++dy)
                    for (int dx = -1; dx <= 1; ++dx)
                        if (ledge(x + dx, y + dy)) plan.water_ledges[i] = 255;
            }
    }

    std::vector<Waterline> waterlines;
    if (terrain) {
        // the ground's class per quarter tile, coloured and covered as its look says
        // (ground_looks.json)
        if (!heights.ground_classes.empty()) {
            plan.ground_textures = true;
            const int qw = 2 * tin.width, qh = 2 * tin.height;
            tin.ground.resize(ground.ground.size());
            for (int cls : ground.ground)
                tin.crisp.push_back(cls >= 0 && game.ground_looks[static_cast<size_t>(cls)].crisp);
            // the ground's colour and look per quarter, into rgba and coverage
            auto look_colour = [&](int cls) {
                const auto& own = game.ground_looks[static_cast<size_t>(cls)].colour;
                return own ? *own : heights.ground_classes[static_cast<size_t>(cls)].colour;
            };
            const auto& classes = heights.ground_classes;
            auto lawn =
                std::find_if(classes.begin(), classes.end(), [](const GroundClass& c) { return c.name == "grass"; });
            auto setts = std::find_if(game.ground_looks.begin(), game.ground_looks.end(), [](const GroundLook& look) {
                return look.pattern == GroundLook::Pattern::DiamondSetts;
            });
            const int sett_class = setts == game.ground_looks.end() || lawn == classes.end()
                                       ? -1
                                       : static_cast<int>(setts - game.ground_looks.begin());
            Colour lawn_colour{};
            if (sett_class >= 0) {
                lawn_colour = look_colour(static_cast<int>(lawn - classes.begin()));
                auto stone = look_colour(sett_class);
                plan.sett_tint = {stone.r - lawn_colour.r, stone.g - lawn_colour.g, stone.b - lawn_colour.b};
            }
            auto base_colour = [&](int cls) { return cls == sett_class ? lawn_colour : look_colour(cls); };
            auto textures = [&](const std::vector<int>& cells, bool keep, std::vector<uint8_t>& rgba,
                                std::vector<uint8_t>& coverage) {
                rgba.resize(cells.size() * 4);
                coverage.resize(cells.size() * 4);
                for (int qy = 0; qy < qh; qy++)
                    for (int qx = 0; qx < qw; qx++) {
                        size_t i = static_cast<size_t>(qy) * qw + qx;
                        int cls = cells[i];
                        const GroundLook look = cls >= 0 ? game.ground_looks[static_cast<size_t>(cls)] : GroundLook{};
                        Colour c = cls >= 0 ? base_colour(cls)
                                            : tin.tiles[static_cast<size_t>(qy / 2) * tin.width + qx / 2].top;
                        if (keep) tin.ground[i] = c;
                        rgba[4 * i] = byte(c.r);
                        rgba[4 * i + 1] = byte(c.g);
                        rgba[4 * i + 2] = byte(c.b);
                        rgba[4 * i + 3] = static_cast<uint8_t>(look.pattern);
                        if (look.pattern == GroundLook::Pattern::Cobbles)
                            rgba[4 * i + 3] = static_cast<uint8_t>(
                                FirstGroundPiece + static_cast<int>(ground_piece(cells, qw, qh, qx, qy, classes)));
                        coverage[4 * i] = byte(look.lawn);
                        coverage[4 * i + 1] = byte(look.sand);
                        coverage[4 * i + 2] = byte(look.litter);
                        coverage[4 * i + 3] = byte(look.stones);
                    }
            };
            textures(ground.ground, true, plan.ground_rgba, plan.ground_coverage);
            plan.ground_cells = ground.ground;
            plan.ground_palette = ground_palette(game.ground_looks, base_colour, plan.palette_width);
            // The water draws a gentle coast's land where it reaches into the water tiles
            // (Shoreline): its ground is the land's, carried out over the water.
            if (plan.water) {
                if (auto land = shore_ground(facts, ground); !land.empty()) {
                    textures(land, false, plan.shore_rgba, plan.shore_coverage);
                    plan.shore_cells = std::move(land);
                } else {
                    plan.shore_rgba = plan.ground_rgba;
                    plan.shore_coverage = plan.ground_coverage;
                    plan.shore_cells = plan.ground_cells;
                }
            }
        }
        if (previous && previous->terrain_mesh && previous->terrain_input == tin)
            plan.terrain_mesh = previous->terrain_mesh;
        else plan.terrain_mesh = std::make_shared<const TerrainMesh>(build_terrain(tin));
        waterlines = plan.terrain_mesh->waterlines;
        if (plan.ground_textures) {
            // the same terrain and ground as before: the same lines
            const WorldPlan* same = previous && previous->terrain_mesh == plan.terrain_mesh ? previous : nullptr;
            std::vector<float> levels;
            for (const auto& t : tin.tiles) levels.push_back(t.height);
            auto edges = [&](std::vector<int> cells) {
                if (same && same->ground_cells == cells) return same->ground_edges;
                if (same && same->shore_cells == cells) return same->shore_edges;
                // The half of a cliff's tile toward the higher ground is that ground's rim: a line
                // on the level of the cliff's foot has no part there.
                for (size_t i = 0; i < cells.size(); i++) {
                    const int qx = static_cast<int>(i) % (2 * tin.width), qy = static_cast<int>(i) / (2 * tin.width);
                    const int x = qx / 2, y = qy / 2, dx = qx % 2 ? 1 : -1, dy = qy % 2 ? 1 : -1;
                    const auto& t = tin.at(x, y);
                    if (!t.shaped()) continue;
                    for (auto [i2, j2] : {std::pair{x + dx, y}, {x, y + dy}, {x + dx, y + dy}})
                        if (tin.at(i2, j2).height > t.height) cells[i] = -1;
                }
                auto outline = [&](int x, int y) { return heights.outline_at(heights_map, x + x0, y + y0); };
                return ground_edges(tin.width, tin.height, cells, levels, outline, game.ground_looks);
            };
            plan.ground_edges = edges(plan.ground_cells);
            if (plan.shore_cells == plan.ground_cells) plan.shore_edges = plan.ground_edges;
            else if (!plan.shore_cells.empty()) plan.shore_edges = edges(plan.shore_cells);
        }
    }

    if (plan.water) {
        auto& key = plan.shore_input;
        // Land on the water needs the ground textures (terrain with ground classes).
        const bool beaches = terrain && !heights.ground_classes.empty();
        key.push_back(beaches);
        for (int v : {grid.width, grid.height, grid.offset})
            for (int b = 0; b < 4; b++) key.push_back(static_cast<uint8_t>(v >> (8 * b)));
        key.reserve(key.size() + surfaces.size());
        for (int y = 0; y < grid.height; y++)
            for (int x = 0; x < grid.width; x++) {
                const auto& cell = surfaces[static_cast<size_t>(y) * grid.width + x];
                auto surface = static_cast<uint8_t>(cell.surface);
                bool water = d.surfable.contains(grid.behavior_at(x, y));
                key.push_back(grid.defined(x, y) ? static_cast<uint8_t>(1 + (cell.banked << 7 | surface << 2 |
                                                                             cell.shallow << 1 | water))
                                                 : 0);
            }
        for (int i = 0; i < 4; i++)
            key.push_back(grid.has_border() ? 1 + d.surfable.contains(grid.border_behaviors[i]) : 0);
        // the waterlines come from the terrain mesh: the same mesh, the same lines
        if (previous && previous->water && previous->shore_input == key &&
            previous->terrain_mesh == plan.terrain_mesh) {
            plan.shore_width = previous->shore_width;
            plan.shore_height = previous->shore_height;
            plan.shore = previous->shore;
        } else {
            Shoreline shore(grid, d.surfable, surfaces, waterlines, beaches);
            plan.shore_width = shore.width;
            plan.shore_height = shore.height;
            plan.shore = std::move(shore.pixels);
        }
    }

    plan.shaded = terrain && !heights.ground_classes.empty();
    if (plan.shaded) plan.shade = GroundShade(x0, y0, tin.width, tin.height);
    std::map<const ObjectInstance*, std::array<float, 3>> fastened; // where cables are, on what they hang from
    std::vector<const ObjectInstance*> standing;
    for (const auto& o : placed) standing.push_back(&o);
    for (const auto& [tile, o] : below_decks) standing.push_back(&o);
    for (const auto* object : standing) {
        const ObjectInstance& o = *object;
        const ObjectType* type = objects.type(o.type);
        if (!type || !type->drawn || type->ground == ObjectType::Ground::Boulder ||
            type->ground == ObjectType::Ground::Cliff || (o.fragment && type->hide_fragments))
            continue;
        if (!type->model || o.fragment) {
            // nothing modelled yet: a crossed-out crate over its footprint, green when we know what it is
            float fh = ground_of(o.x + o.width / 2, o.y + o.height - 1);
            float tall = static_cast<float>(std::min(o.width, o.height));
            at(type->identified ? "identified" : "blocked")
                .push_back(translate(o.x + o.width / 2.f, fh, o.y + o.height / 2.f).scaled(o.width, tall, o.height));
            continue;
        }
        const ObjectModel& m = *type->model;
        if (type->buoyancy) {
            plan.floats.push_back({{o.x, o.y, o.width, o.height, type->stand_height, *type->buoyancy},
                                   m.props.front(),
                                   ground_of(o.x, o.y)});
            continue;
        }
        // the bottom-left tile seeds its look: a tree is the same tree wherever it's seen from
        int hx = o.x, hy = o.y + o.height - 1;
        auto [gx, gy] = m.ground(o.width, o.height);
        float fh = ground_of(o.x + (o.mirrored ? o.width - 1 - gx : gx), o.y + gy);
        const auto deck = type->ground == ObjectType::Ground::Bridge ? decks.find({o.x, o.y}) : decks.end();
        if (deck != decks.end()) fh = deck->second.top;
        const bool overpass = type->ground == ObjectType::Ground::Overpass;
        const auto over = overpass ? heights.deck_at(heights_map, o.x, o.y) : std::nullopt;
        if (over) fh = over->height * HalfStep;
        // what stands on another object people stand on (a house on a raft) stands as high as they do
        const auto floor = object_on.find({o.x + (o.mirrored ? o.width - 1 - gx : gx), o.y + gy});
        const ObjectType* floor_type =
            floor == object_on.end() || floor->second == &o ? nullptr : objects.type(floor->second->type);
        const bool on_object = floor_type && floor_type->stand_height != 0;
        if (on_object) fh += floor_type->stand_height;
        float px = o.x + (o.mirrored ? o.width - m.at_x : m.at_x) + (wh(hx, hy, 1) - 0.5f) * m.nudge, pz = o.y + m.at_z;
        float turn = m.random_turn ? wh(hx, hy, 3) * Tau : 0.f;
        float scale = m.scale + (wh(hx, hy, 4) - 0.5f) * m.scale_jitter;
        if (plan.shaded && !m.flat && deck == decks.end() && !overpass && !on_object) { // a bridge has no foot
            if (m.scene.empty()) {
                // Trunks and small props use their actual (jittered) anchor.
                plan.shade.stamp(px, pz, 0, 0, scale * (type->ground == ObjectType::Ground::Free ? 1.15f : 0.5f));
            } else {
                // Exclude the roof row behind a house. Its origin is centred
                // between the back and the door, near the south edge.
                plan.shade.stamp(px, pz, std::max(0.f, o.width * 0.5f - 0.17f),
                                 std::max(0.f, o.height - m.at_z - 0.17f), 0.73f);
            }
        }
        Xform xf = Xform::place(px, fh, pz, turn, scale);
        if (m.height_jitter) xf = xf.scaled(1, 1.f + (wh(hx, hy, 5) - 0.5f) * m.height_jitter, 1);
        // a mirrored object (May's house is Brendan's) is its model mirrored; Godot flips culling for that
        if (o.mirrored) xf = xf.scaled_local(-1, 1, 1);
        if (type->scatters) {
            plan.heaps.push_back({o.x, o.y, m.props.front(), xf});
            continue;
        }
        if (m.cable)
            fastened[object] = {px + (o.mirrored ? -m.cable->x : m.cable->x), fh + m.cable->up, pz + m.cable->z};
        if (!m.props.empty()) {
            size_t pick = std::min(m.props.size() - 1, static_cast<size_t>(wh(hx, hy, 2) * m.props.size()));
            if (m.connected) {
                // Kits point east. Rotate their canonical edge masks counterclockwise about Y.
                struct Piece {
                    const char* mesh;
                    int turns;
                };
                static constexpr Piece pieces[] = {
                    {"single", 0}, {"end", 0}, {"end", 1}, {"corner", 0}, {"end", 2},      {"straight", 0},
                    {"corner", 1}, {"tee", 0}, {"end", 3}, {"corner", 3}, {"straight", 1}, {"tee", 3},
                    {"corner", 2}, {"tee", 2}, {"tee", 1}, {"cross", 0},
                };
                if (m.across.empty()) {
                    auto [mesh, turns] = pieces[o.connections];
                    prop(m.props[pick] + "#" + mesh, Xform::place(px, fh, pz, turns * Tau / 4, 1.f));
                } else {
                    // one mesh laid across the run (a bridge's planks), modelled across a run
                    // east to west and turned a quarter (west to north) for one north to south
                    const bool turned = m.turned && runs_north_south(object_on, o);
                    // a ramp is open where it comes down to the land
                    unsigned joined = o.connections;
                    const float east = over ? over->rise_x * HalfStep : 0, south = over ? over->rise_y * HalfStep : 0;
                    if (east != 0) joined |= east > 0 ? ObjectInstance::West : ObjectInstance::East;
                    if (south != 0) joined |= south > 0 ? ObjectInstance::North : ObjectInstance::South;
                    const std::string edges = open_edges(joined, turned);
                    const std::string suffix = edges.empty() ? "" : "_" + edges;
                    const float yaw = turned ? Tau / 4 : 0.f;
                    // low over the water (a pond bridge at the land's level) or on the cliff
                    // the bridge starts from: no posts
                    const bool low = !m.across_low.empty() && deck != decks.end() &&
                                     (deck->second.top - deck->second.water < m.low_clearance ||
                                      !ground.tiles[window(o.x, o.y)].is_water());
                    const std::string part = o.piece.empty() ? "" : "_" + o.piece;
                    prop(m.props[pick] + "#" + (low ? m.across_low : m.across) + part + suffix,
                         Xform::place(px, fh, pz, yaw, 1.f).sloped(east, south));
                    if (!m.carries.empty()) prop(m.carries, Xform::place(px, fh + type->stand_height, pz, 0, 1.f));
                    // where its posts meet the water, at its surface (the top of the water's box)
                    if (!m.waterline.empty() && deck != decks.end() && !edges.empty() && !low)
                        prop(m.props[pick] + "#" + m.waterline + part + suffix,
                             Xform::place(px, deck->second.water, pz, yaw, 1.f));
                }
            } else {
                const std::string name = o.piece.empty() ? m.props[pick] : m.props[pick] + "#" + o.piece;
                prop(name, xf);
                if (type->sway) {
                    auto& batch = plan.batches[index[name]];
                    batch.sway = type->sway, batch.sways_from = m.sways_from;
                    batch.later.resize(batch.xf.size());
                    batch.later.back() = type->sway->later(grid.drawn_metatile_at(o.x, o.y));
                }
            }
        } else {
            plan.scenes.push_back({m.scene, xf});
        }
    }

    for (const auto& span : objects.cables(drawn, placed)) {
        const ObjectInstance& from = placed[span.from];
        const auto a = fastened.find(&from);
        if (a == fastened.end()) continue;
        const auto& hung = *objects.type(from.type)->model->cable;
        auto [x, y, z] = a->second;
        if (span.to) {
            const auto b = fastened.find(&placed[*span.to]);
            if (b == fastened.end()) continue;
            x = b->second[0], y = b->second[1], z = b->second[2];
        } else { // off the map: as high over the ground there as where it comes from
            x += span.east, z += span.south;
            y = ground_of(static_cast<int>(std::floor(x)), static_cast<int>(std::floor(z))) + hung.up;
        }
        const auto [ax, ay, az] = a->second;
        prop(hung.mesh, Xform::between({ax, ay, az}, {x, y, z}));
    }

    for (const auto& f : found) {
        int x = f.x, y = f.y;
        float h = ground_of(x, y);
        float cx = x + 0.5f, cz = y + 0.5f;
        switch (f.kind) {
            case FeatureKind::Ledge: {
                // the kit's pieces stand on the tile's centre and drop south; turn them to the ledge's drop
                const float foot = terrain ? ground.tiles[window(x, y)].drawn_level() : h;
                const bool step = foot < h;
                const auto& style =
                    heights.styles[static_cast<size_t>(heights.style_at(heights_map, x, y).value_or(0))];
                prop(ledge_piece(f.ledge, step),
                     Xform::place(cx, foot, cz, yaw_of(f.facing), 1.f).scaled(1, step ? (h - foot) / HalfStep : 1.f, 1),
                     terrain && style.name != LedgeStyle ? &style : nullptr);
                break;
            }
            // one to a tile, as the games draw it, but no two neighbours quite alike
            case FeatureKind::TallGrass:
            case FeatureKind::AshGrass:
                prop(tall_grass(f.kind, wh(x, y, 80)),
                     Xform::place(cx + (wh(x, y, 61) - 0.5f) * 0.12f, h, cz + (wh(x, y, 62) - 0.5f) * 0.12f,
                                  wh(x, y, 60) * Tau, 0.92f + 0.16f * wh(x, y, 70)));
                break;
            case FeatureKind::LongGrass: // fills its square, so quarter turns only
                prop(tall_grass(f.kind, 0), Xform::place(cx, h, cz, std::floor(wh(x, y, 60) * 4) * Tau / 4, 1.f));
                break;
        }
    }
    return plan;
}

} // namespace gba3d
