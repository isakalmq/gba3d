#include "world_plan.hpp"

#include <algorithm>
#include <cmath>
#include <map>
#include <numbers>
#include <optional>
#include <set>

#include "ledges.hpp"
#include "map_features.hpp"

using namespace emerald;

namespace gba3d {

namespace {

constexpr float Tau = 2 * std::numbers::pi_v<float>;

/// Ground colours (sRGB) where the heights have none: past the maps, in the border.
const Colour Ground{0.45f, 0.62f, 0.38f}, BorderGround{0.3f, 0.45f, 0.26f};

// props of the kits: our overworld models (tools/blender/overworld) and, for grass, the Kenney
// Nature Kit (CC0, see assets/kenney_nature/License.txt). Names are paths under assets/.
const char *GrassTuft = "kenney_nature/grass", *TallGrass = "kenney_nature/grass_large",
           *TallGrassBush = "kenney_nature/plant_bush";

/// The boxes of the view's own, made by every plan in this order (WorldView3D has their meshes).
const char* const Boxes[] = {"floor", "floor_dark", "wall", "water", "door", "cliff", "blocked", "identified"};

float floor_height(int elev) { return elev == 0 || elev == 15 ? 0 : (elev - 3) * 0.5f; }

/// The kit's mesh for a ledge shape; each is modelled dropping south and turned by yaw.
std::string ledge_piece(LedgeShape shape) {
    const char* name = "ledge_straight";
    switch (shape) {
        case LedgeShape::EndLeft: name = "ledge_end_left"; break;
        case LedgeShape::EndRight: name = "ledge_end_right"; break;
        case LedgeShape::Single: name = "ledge_single"; break;
        case LedgeShape::OuterCorner: name = "ledge_corner_outer"; break;
        case LedgeShape::InnerCorner: name = "ledge_corner_inner"; break;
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

WorldPlan plan_world(const MapGrid& grid, const Game& game, const std::string& map_name, WorldOrigin origin,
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
    auto prop = [&](const std::string& name, const Xform& xf) {
        auto [it, added] = index.try_emplace(name, plan.batches.size());
        if (added) plan.batches.push_back({name, {}});
        plan.batches[it->second].xf.push_back(xf);
    };
    auto translate = [](float x, float y, float z) { return Xform::translate(x, y, z); };

    auto [mw, mh] = grid.map_bounds();
    // Use solved heights only for the layout the buffer holds.
    plan.ground = GroundHeights(&heights, solved && solved->width == mw && solved->height == mh ? map_name : "");
    const std::string& heights_map = plan.ground.map();
    constexpr int Margin = BorderMargin;
    int x0 = -grid.offset - Margin, y0 = -grid.offset - Margin;
    int x1 = mw + grid.offset + 1 + Margin, y1 = mh + grid.offset + Margin;
    auto found = features::find(grid, Margin);
    // ledge tiles: a ridge piece instead of a wall box (dressed below)
    std::set<std::pair<int, int>> ledges;
    for (const auto& f : found)
        if (f.kind == FeatureKind::Ledge) ledges.insert({f.x, f.y});
    // objects (objects.hpp: trees, signs, buildings, ...), and which one stands on each tile
    const ObjectMap& objects = game.objects;
    const Tiles& tiles = game.tiles;
    auto placed = objects.find(grid, map_name, Margin);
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
    // object (Route 104's 0x06F). The ridge piece is what it draws, not a crate.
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
                    if (const ObjectType* t = objects.type(o.type); t && t->stand_height != 0)
                        plan.stand_heights[{o.x + i, o.y + j}] = t->stand_height;
    auto defined_at = [&](int x, int y) { return grid.defined(x + grid.offset, y + grid.offset); };
    auto ground_of = [&](int x, int y) { return plan.ground.at(grid, x, y); };
    auto decks = bridge_decks(grid, d, object_on, [&](const std::string& t) { return objects.type(t); }, ground_of);
    // with solved heights the ground is one terrain mesh (terrain.hpp) instead of boxes
    const bool terrain = plan.ground.solved();
    plan.terrain = terrain;
    using Surface = Shoreline::Surface;
    std::vector<Shoreline::Cell> surfaces(static_cast<size_t>(grid.width) * grid.height);
    TerrainInput& tin = plan.terrain_input;
    if (terrain) {
        tin.x0 = x0, tin.y0 = y0, tin.width = x1 - x0, tin.height = y1 - y0;
        tin.tiles.resize(static_cast<size_t>(tin.width) * tin.height);
        tin.styles = &heights.styles;
        tin.origin[0] = static_cast<float>(origin.x);
        tin.origin[1] = origin.height;
        tin.origin[2] = static_cast<float>(origin.y);
    }
    auto terrain_tile = [&](int x, int y) -> TerrainTile& {
        return tin.tiles[static_cast<size_t>(y - y0) * tin.width + (x - x0)];
    };
    auto grass_tuft = [&](int x, int y, float cx, float h, float cz) {
        float px = cx + (wh(x, y, 8) - 0.5f) * 0.6f, pz = cz + (wh(x, y, 9) - 0.5f) * 0.6f;
        prop(GrassTuft, Xform::place(px, h, pz, wh(x, y, 11) * Tau, 1.4f));
    };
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
    for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++) {
            bool defined = defined_at(x, y);
            auto it = object_on.find({x, y});
            const ObjectInstance* instance = it == object_on.end() ? nullptr : it->second;
            const ObjectType* object = instance ? objects.type(instance->type) : nullptr;
            const bool boulder = object && object->ground == ObjectType::Ground::Boulder;
            if (!defined) {
                // outside the buffer the game draws the border block: the open sea past a
                // route's edge is water; border trees get ground to stand on
                if (!object && d.surfable.contains(grid.drawn_behavior(x + grid.offset, y + grid.offset))) {
                    if (terrain) terrain_tile(x, y) = {TerrainTile::Kind::Water, border_sea, 0, BorderGround};
                    at("water").push_back(translate(x + 0.5f, border_sea - 0.05f, y + 0.5f));
                } else if (object && terrain)
                    terrain_tile(x, y) = {TerrainTile::Kind::Flat, ground_of(x, y), 0, BorderGround};
                else if (object) at("floor_dark").push_back(translate(x + 0.5f, ground_of(x, y) - 0.1f, y + 0.5f));
                continue;
            }
            auto& cell = surfaces[static_cast<size_t>(y + grid.offset) * grid.width + x + grid.offset];
            Surface& surface = cell.surface;
            // a rock in the sea, or a bridge: drawn as the water under it (a bridge over water
            // the game has there keeps that water's look)
            const auto deck = decks.find({x, y});
            const bool watered = (object && object->ground == ObjectType::Ground::Water) || deck != decks.end();
            bool inside = x >= 0 && y >= 0 && x < mw && y < mh;
            int beh = grid.behavior_at(x + grid.offset, y + grid.offset);
            if (watered && (deck == decks.end() || !d.surfable.contains(beh))) surface = Surface::Water;
            const TileClass cls = tiles.of_behavior(beh);
            float h = deck != decks.end() ? deck->second.water : ground_of(x, y);
            float cx = x + 0.5f, cz = y + 0.5f;
            bool blocked = grid.collision(x + grid.offset, y + grid.offset) != 0;
            // objects and ledges are dressed below, in place of a box
            bool modelled = object || ledges.contains({x, y});
            // Water the player wades through is drawn as water, one surface with the sea
            // beside it; the Shoreline keeps it shallow. What stands in it (a crate, a
            // rock) stands in the water too, not on an island of its own. An object on
            // shallow ground (a rock drawn into the shallows) is shallow water under it.
            const bool shallow = (object && object->ground == ObjectType::Ground::Shallow) ||
                                 (cls == TileClass::Shallow && !ledges.contains({x, y}) &&
                                  !(object && object->ground == ObjectType::Ground::Free));
            cell.shallow = shallow;
            if (shallow) surface = Surface::Water;
            if (terrain) {
                // blocked ground (rock, a waterfall) and what stands on free ground (trees) is
                // the terrain's to shape; where people stand, objects and ledges stay level
                using K = TerrainTile::Kind;
                TerrainTile& t = terrain_tile(x, y);
                t.style = heights.style_at(heights_map, x, y).value_or(0);
                int rock = modelled ? 0 : heights.rock_at(heights_map, x, y);
                auto coast = blocked && !modelled && !watered ? heights.coastal_at(heights_map, x, y) : std::nullopt;
                if (boulder) {
                    t.kind = K::Free;
                    t.land_boulder = true;
                    t.rock_edges =
                        (x == instance->x ? RockEdgeW : RockEdgeE) | (y == instance->y ? RockEdgeN : RockEdgeS);
                } else if (coast) {
                    t.kind = K::Free;
                    t.coastal_base = coast->base * HalfStep;
                    t.over_water = coast->wet;
                    if (coast->wet) {
                        surface = Surface::Outcrop;
                        at("water").push_back(translate(cx, *t.coastal_base - 0.05f, cz));
                    }
                } else if (rock & emerald::RockInSea) {
                    surface = Surface::Outcrop;
                    // The outline encloses a level shelf even where the player
                    // cannot stand. Only the exposed rim slopes into the sea.
                    t.role = heights.surface_at(heights_map, x, y);
                    t.kind = blocked && t.role != SurfaceRole::Ground ? K::Free : K::Flat;
                    t.sea_level = heights.rock_water_at(heights_map, x, y).value_or(0) * HalfStep;
                    t.rock_edges = static_cast<uint8_t>(rock & emerald::RockEdges);
                    if (blocked) at("water").push_back(translate(cx, *t.sea_level - 0.05f, cz));
                } else if (object && object->ground == ObjectType::Ground::Recess) {
                    t.kind = K::Free;
                    t.recess = true;
                } else if (shallow || d.surfable.contains(beh) || watered) {
                    t.kind = K::Water;
                } else if (cls == TileClass::Waterfall || (blocked && !modelled) ||
                           (object && object->ground == ObjectType::Ground::Free)) {
                    t.kind = K::Free;
                } else {
                    t.kind = K::Flat;
                }
                // Only geometry that replaces ground pins the outline.
                // Props occupy the terrain without claiming its material.
                t.fixed_outline = ledges.contains({x, y}) || t.recess || (object && object->stand_height != 0);
                if (!t.fixed_outline && !t.sea_level && !t.land_boulder) {
                    auto role = heights.surface_at(heights_map, x, y);
                    if (t.kind == K::Free || (t.kind == K::Flat && role == SurfaceRole::Lip)) t.role = role;
                }
                t.height = h;
                t.top = heights.ground_at(heights_map, x, y).value_or(inside ? Ground : BorderGround);
                if (t.kind == K::Water) {
                    at("water").push_back(translate(cx, h - 0.05f, cz));
                    continue;
                }
                // The exported low side records the actual shoreline artwork. A
                // plateau behind a cliff says nothing about the bank at its foot.
                if (surface == Surface::Default) {
                    bool wet = !heights.ground_classes.empty();
                    uint8_t sand = 0;
                    for (int q = 0; q < 4 && (wet || coast); q++) {
                        auto c = heights.ground_class_at(heights_map, 2 * x + q % 2, 2 * y + q / 2);
                        if (!c || *c < 0) {
                            wet = false;
                            continue;
                        }
                        auto ground_index = static_cast<size_t>(*c);
                        wet = wet && heights.ground_classes[ground_index].fill_last;
                        if (coast && game.ground_looks[ground_index].sand > 0) sand |= 1 << q;
                    }
                    if (coast) {
                        surface = Shoreline::rock_bank(sand);
                        t.beach = sand;
                        // The bent foot can retreat inside the tile. Continue the beach
                        // plane underneath so the sand reaches the actual wall.
                        if (sand) at("water").push_back(translate(cx, *t.coastal_base - 0.05f, cz));
                        t.stone_to_base = !sand;
                    } else if (wet) surface = Surface::Edge;
                }
                // A blocked beach can use the cliff style too. Require a real
                // drop across the face before narrowing its shallow water.
                if (!modelled && t.kind == K::Free && !t.sea_level && !coast) {
                    for (auto [dx, dy] : {std::pair{0, 1}, {0, -1}, {1, 0}, {-1, 0}}) {
                        if (!defined_at(x + dx, y + dy) || !defined_at(x - dx, y - dy)) continue;
                        if (!d.surfable.contains(grid.behavior_at(x + dx + grid.offset, y + dy + grid.offset)))
                            continue;
                        if (std::max(h, ground_of(x - dx, y - dy)) >= ground_of(x + dx, y + dy) + HalfStep)
                            surface = Surface::Cliff;
                    }
                    // Rock rising from the water's level toward higher ground (the foot of a
                    // mound, a corner) keeps its bank at the tile edge too: it isn't a beach.
                    if (blocked && surface == Surface::Default)
                        for (int dy = -1; dy <= 1; dy++)
                            for (int dx = -1; dx <= 1; dx++)
                                if (defined_at(x + dx, y + dy) && ground_of(x + dx, y + dy) >= h + HalfStep)
                                    surface = Surface::Cliff;
                }
                if (modelled || t.kind == K::Free || t.sea_level) continue; // dressed below, or terrain
                if (cls == TileClass::Door) at("door").push_back(translate(cx, h + 0.5f, cz + 0.4f));
                else if (features::is_plain_grass(grid, x, y) && wh(x, y, 7) < 0.12f) grass_tuft(x, y, cx, h, cz);
                continue;
            }
            // a cliff box down to the lowest neighbour: solved heights step up by whole tiles
            float low = h;
            for (Dir dir : Dirs) {
                auto [dx, dy] = dir_vec(dir);
                if (defined_at(x + dx, y + dy)) low = std::min(low, ground_of(x + dx, y + dy));
            }
            if (h - low > 0.01f) at("cliff").push_back(translate(cx, (h + low) / 2 - 0.2f, cz).scaled(1, h - low, 1));
            if (shallow || d.surfable.contains(beh) || watered) {
                at("water").push_back(translate(cx, h - 0.05f, cz));
                continue; // a rock standing in it is dressed below
            }
            at(inside ? "floor" : "floor_dark").push_back(translate(cx, h - 0.1f, cz));
            if (modelled) continue; // dressed below
            if (cls == TileClass::Door) at("door").push_back(translate(cx, h + 0.5f, cz + 0.4f));
            else if (blocked) at("wall").push_back(translate(cx, h + 0.6f, cz));
            else if (features::is_plain_grass(grid, x, y) && wh(x, y, 7) < 0.12f)
                grass_tuft(x, y, cx, h, cz); // a little greenery
        }

    // A peak is drawn on its supporting floor. Height roles can place the
    // blocked footprint inside a wall. Use the edge-sharing floors when
    // they agree, keeping the solved height if two shelves meet here.
    if (terrain) {
        for (const auto& o : placed) {
            const auto* type = objects.type(o.type);
            if (!type || type->ground != ObjectType::Ground::Boulder) continue;
            std::optional<float> low, high;
            for (int j = -1; j <= o.height; ++j)
                for (int i = -1; i <= o.width; ++i) {
                    if ((i < 0 || i == o.width) && (j < 0 || j == o.height)) continue;
                    const auto& t = tin.at(o.x + i - x0, o.y + j - y0);
                    if (t.kind != TerrainTile::Kind::Flat || t.fixed_outline) continue;
                    low = std::min(low.value_or(t.height), t.height);
                    high = std::max(high.value_or(t.height), t.height);
                }
            if (!low || low != high) continue;
            for (int j = 0; j < o.height; ++j)
                for (int i = 0; i < o.width; ++i)
                    if (tin.at(o.x + i - x0, o.y + j - y0).land_boulder) terrain_tile(o.x + i, o.y + j).height = *low;
        }
    }

    // A cliff's solved height is its foot. Where the opposite side rises to
    // land, mark the water beneath its exposed face.
    if (terrain) {
        for (int y = -grid.offset; y < grid.height - grid.offset; ++y)
            for (int x = -grid.offset; x < grid.width - grid.offset; ++x) {
                auto& t = terrain_tile(x, y);
                if (t.over_water && t.height == t.coastal_base) {
                    t.sea_level = t.coastal_base;
                    continue;
                }
                if (!t.stone_to_base || t.height != t.coastal_base) continue;
                for (auto [dx, dy] : {std::pair{0, 1}, {0, -1}, {1, 0}, {-1, 0}}) {
                    const auto& sea = terrain_tile(x + dx, y + dy);
                    const auto& land = terrain_tile(x - dx, y - dy);
                    if (sea.kind != TerrainTile::Kind::Water || sea.height != t.height || land.height <= t.height ||
                        (land.kind != TerrainTile::Kind::Flat && land.kind != TerrainTile::Kind::Free) ||
                        land.sea_level || land.over_water)
                        continue;
                    t.sea_level = t.coastal_base;
                    surfaces[static_cast<size_t>(y + grid.offset) * grid.width + x + grid.offset].surface =
                        Surface::Outcrop;
                    at("water").push_back(translate(x + 0.5f, t.height - 0.05f, y + 0.5f));
                    break;
                }
            }

        // Two perpendicular banks can share a raised corner diagonally
        // opposite a water tile. Continue their shoulder into that corner.
        for (int y = -grid.offset; y < grid.height - grid.offset; ++y)
            for (int x = -grid.offset; x < grid.width - grid.offset; ++x) {
                auto& t = terrain_tile(x, y);
                if (t.kind != TerrainTile::Kind::Water || grid.collision(x + grid.offset, y + grid.offset)) continue;
                for (auto [dx, dy] : {std::pair{1, 1}, {1, -1}, {-1, 1}, {-1, -1}}) {
                    const auto& a = terrain_tile(x + dx, y);
                    const auto& b = terrain_tile(x, y + dy);
                    const auto& land = terrain_tile(x + dx, y + dy);
                    if (a.coastal_base && b.coastal_base && a.sea_level == t.height && b.sea_level == t.height &&
                        a.style == b.style && land.kind == TerrainTile::Kind::Flat && land.height > t.height) {
                        t.sea_level = t.height;
                        t.style = a.style;
                        break;
                    }
                }
            }
    }

    // the water's style per cell: filtered independently of distance. Blue counts water only,
    // so land cannot dilute a pond at the bank or create waves at a corner.
    plan.water = !at("water").empty();
    if (plan.water) {
        plan.water_styles.assign(4 * static_cast<size_t>(grid.width) * grid.height, 0);
        for (int y = 0; y < grid.height; ++y)
            for (int x = 0; x < grid.width; ++x) {
                int beh = grid.drawn_behavior(x, y);   // past the buffer, the border's sea
                auto surface = surfaces[static_cast<size_t>(y) * grid.width + x].surface;
                if (surface == Surface::Cliff || surface == Surface::Edge ||
                    (surface == Surface::Default && !d.surfable.contains(beh)))
                    continue;
                TileClass cls = tiles.of_behavior(beh);
                size_t i = 4 * (static_cast<size_t>(y) * grid.width + x);
                plan.water_styles[i] = cls == TileClass::Pond ? 255 : 0;
                plan.water_styles[i + 1] = cls == TileClass::Ocean || surface != Surface::Default ? 255 : 0;
                plan.water_styles[i + 2] = 255;
                // still water the game draws reflections in (a pond, Sootopolis's crater lake)
                if (surface == Surface::Default && d.reflective.contains(beh)) {
                    plan.water_styles[i + 3] = 255;
                    int mx = x - grid.offset, my = y - grid.offset;
                    plan.reflections.push_back({mx + 0.5f, my + 0.5f, ground_of(mx, my)});
                }
            }
    }

    std::vector<Waterline> waterlines;
    if (terrain) {
        // the ground's class per quarter tile (grounds_<game>.json), coloured and covered as its
        // look says (ground_looks.json); past the map's edge where no map is connected (the
        // border forest), the ground around it
        if (!heights.ground_classes.empty()) {
            plan.ground_textures = true;
            const int qw = 2 * tin.width, qh = 2 * tin.height;
            std::vector<int> classes(static_cast<size_t>(qw) * qh);
            for (int qy = 0; qy < qh; qy++)
                for (int qx = 0; qx < qw; qx++)
                    classes[static_cast<size_t>(qy) * qw + qx] =
                        heights.ground_class_at(heights_map, 2 * x0 + qx, 2 * y0 + qy).value_or(-1);
            // The border fill and the land carried onto water must respect
            // the same elevation boundaries as the offline ground fill.
            std::vector<int> levels(classes.size());
            for (int qy = 0; qy < qh; ++qy)
                for (int qx = 0; qx < qw; ++qx) {
                    const auto& tile = tin.at(qx / 2, qy / 2);
                    levels[static_cast<size_t>(qy) * qw + qx] =
                        static_cast<int>(std::lround(tile.coastal_base.value_or(tile.height) / HalfStep));
                }
            fill_ground(classes, qw, qh, heights.ground_classes, levels);
            // At a dry foot, sample the material of the adjoining level
            // ground on both sides of the seam. The upper slope stays stone.
            for (int y = 1; y + 1 < tin.height; ++y)
                for (int x = 1; x + 1 < tin.width; ++x) {
                    auto& t = terrain_tile(x + x0, y + y0);
                    if (!t.coastal_base || t.over_water || t.sea_level || t.height != *t.coastal_base) continue;
                    for (int q = 0; q < 4; ++q) {
                        int qx = 2 * x + q % 2, qy = 2 * y + q / 2;
                        for (auto [dx, dy] : {std::pair{2 * (q % 2) - 1, 0}, {0, 2 * (q / 2) - 1}}) {
                            const auto& land = tin.at((qx + dx) / 2, (qy + dy) / 2);
                            if (land.kind != TerrainTile::Kind::Flat || land.height != t.height || land.sea_level)
                                continue;
                            int c = classes[static_cast<size_t>(qy + dy) * qw + qx + dx];
                            if (c < 0 || heights.ground_classes[static_cast<size_t>(c)].fill_last) continue;
                            classes[static_cast<size_t>(qy) * qw + qx] = c;
                            t.stone_to_base = false;
                            break;
                        }
                    }
                }
            tin.ground.resize(classes.size());
            // the ground's colour and look per quarter, into rgb and coverage
            auto textures = [&](const std::vector<int>& cells, bool keep, std::vector<uint8_t>& rgb,
                                std::vector<uint8_t>& coverage) {
                rgb.resize(cells.size() * 3);
                coverage.resize(cells.size() * 2);
                for (int qy = 0; qy < qh; qy++)
                    for (int qx = 0; qx < qw; qx++) {
                        size_t i = static_cast<size_t>(qy) * qw + qx;
                        int cls = cells[i];
                        const GroundClass* surface =
                            cls >= 0 ? &heights.ground_classes[static_cast<size_t>(cls)] : nullptr;
                        const GroundLook look = cls >= 0 ? game.ground_looks[static_cast<size_t>(cls)] : GroundLook{};
                        Colour c = look.colour ? *look.colour
                                   : surface   ? surface->colour
                                               : tin.tiles[static_cast<size_t>(qy / 2) * tin.width + qx / 2].top;
                        if (keep) {
                            tin.ground[i] = c;
                            // Only a solid stone floor overrides the tile's ground shader.
                            auto& tile = tin.tiles[static_cast<size_t>(qy / 2) * tin.width + qx / 2];
                            if (qx % 2 == 0 && qy % 2 == 0)
                                tile.stone_ground = look.stone && !tile.sea_level && !tile.over_water;
                            else tile.stone_ground &= look.stone;
                        }
                        rgb[3 * i] = byte(c.r);
                        rgb[3 * i + 1] = byte(c.g);
                        rgb[3 * i + 2] = byte(c.b);
                        coverage[2 * i] = byte(look.lawn);
                        coverage[2 * i + 1] = byte(look.sand);
                    }
            };
            textures(classes, true, plan.ground_rgb, plan.ground_coverage);
            // The water draws a gentle coast's land where it reaches into the water tiles
            // (Shoreline): its ground is the land's, carried out over the water.
            if (plan.water) {
                std::vector<int> land = classes;
                bool any = false;
                // The water shader samples beyond the beach, even under a
                // neighbouring outcrop. Only exposed ground can supply the
                // colour there. The rock itself is drawn by the terrain mesh.
                for (size_t i = 0; i < land.size(); ++i) {
                    auto& c = land[i];
                    const auto& t = tin.at(static_cast<int>(i % qw) / 2, static_cast<int>(i / qw) / 2);
                    if (t.over_water || t.sea_level || t.stone_to_base ||
                        (c >= 0 && heights.ground_classes[static_cast<size_t>(c)].fill_last))
                        c = -1;
                    any = any || c >= 0;
                }
                if (any) {
                    fill_ground(land, qw, qh, heights.ground_classes, levels);
                    textures(land, false, plan.shore_rgb, plan.shore_coverage);
                } else {
                    plan.shore_rgb = plan.ground_rgb;
                    plan.shore_coverage = plan.ground_coverage;
                }
            }
        }
        if (previous && previous->terrain_mesh && previous->terrain_input == tin)
            plan.terrain_mesh = previous->terrain_mesh;
        else plan.terrain_mesh = std::make_shared<const TerrainMesh>(build_terrain(tin));
        waterlines = plan.terrain_mesh->waterlines;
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
                key.push_back(grid.defined(x, y) ? static_cast<uint8_t>(1 + (surface << 2 | cell.shallow << 1 | water))
                                                 : 0);
            }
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
    for (const auto& o : placed) {
        const ObjectType* type = objects.type(o.type);
        if (!type || type->ground == ObjectType::Ground::Boulder || (o.fragment && type->hide_fragments)) continue;
        if (!type->model || o.fragment) {
            // nothing modelled yet: a crossed-out crate over its footprint, green when we know what it is
            float fh = ground_of(o.x + o.width / 2, o.y + o.height - 1);
            float tall = static_cast<float>(std::min(o.width, o.height));
            at(type->identified ? "identified" : "blocked")
                .push_back(translate(o.x + o.width / 2.f, fh, o.y + o.height / 2.f).scaled(o.width, tall, o.height));
            continue;
        }
        const ObjectModel& m = *type->model;
        // the bottom-left tile seeds its look: a tree is the same tree wherever it's seen from
        int hx = o.x, hy = o.y + o.height - 1;
        auto [gx, gy] = m.ground(o.width, o.height);
        float fh = ground_of(o.x + (o.mirrored ? o.width - 1 - gx : gx), o.y + gy);
        const auto deck = type->ground == ObjectType::Ground::Bridge ? decks.find({o.x, o.y}) : decks.end();
        if (deck != decks.end()) fh = deck->second.top;
        float px = o.x + (o.mirrored ? o.width - m.at_x : m.at_x) + (wh(hx, hy, 1) - 0.5f) * m.nudge, pz = o.y + m.at_z;
        float turn = m.random_turn ? wh(hx, hy, 3) * Tau : 0.f;
        float scale = m.scale + (wh(hx, hy, 4) - 0.5f) * m.scale_jitter;
        if (plan.shaded && deck == decks.end()) {   // nothing to shade under a bridge but water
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
                    const bool turned = runs_north_south(object_on, o);
                    const std::string edges = open_edges(o.connections, turned);
                    const std::string suffix = edges.empty() ? "" : "_" + edges;
                    const float yaw = turned ? Tau / 4 : 0.f;
                    // low over the water (a pond bridge at the land's level): no posts
                    const bool low = !m.across_low.empty() && deck != decks.end() &&
                                     deck->second.top - deck->second.water < m.low_clearance;
                    prop(m.props[pick] + "#" + (low ? m.across_low : m.across) + suffix,
                         Xform::place(px, fh, pz, yaw, 1.f));
                    // where its posts meet the water, at its surface (the top of the water's box)
                    if (!m.waterline.empty() && deck != decks.end() && !edges.empty() && !low)
                        prop(m.props[pick] + "#" + m.waterline + suffix,
                             Xform::place(px, deck->second.water, pz, yaw, 1.f));
                }
            } else {
                prop(m.props[pick], xf);
            }
        } else {
            plan.scenes.push_back({m.scene, xf});
        }
    }

    for (const auto& f : found) {
        int x = f.x, y = f.y;
        float h = ground_of(x, y);
        float cx = x + 0.5f, cz = y + 0.5f;
        switch (f.kind) {
            case FeatureKind::Ledge:
                // the kit's pieces stand on the tile's centre and drop south; turn them to the ledge's drop
                prop(ledge_piece(f.ledge), Xform::place(cx, h, cz, yaw_of(f.facing), 1.f));
                break;
            case FeatureKind::TallGrass:
                for (int i = 0; i < 3; i++) {
                    float px = cx + (wh(x, y, 60 + i) - 0.5f) * 0.6f, pz = cz + (wh(x, y, 70 + i) - 0.5f) * 0.6f;
                    prop(i == 0 ? TallGrassBush : TallGrass, Xform::place(px, h, pz, wh(x, y, 80 + i) * Tau, 2.0f));
                }
                break;
        }
    }
    return plan;
}

} // namespace gba3d
