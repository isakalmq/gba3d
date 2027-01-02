#include "world_plan.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <map>
#include <numbers>
#include <optional>
#include <set>

#include "grass_growth.hpp"
#include "ground_materials.hpp"
#include "ledges.hpp"
#include "map_features.hpp"
#include "talus.hpp"

using namespace emerald;

namespace gba3d {

namespace {

constexpr float Tau = 2 * std::numbers::pi_v<float>;

/// Ground colours (sRGB) where the heights have none: past the maps, in the border.
const Colour LandColour{0.45f, 0.62f, 0.38f}, BorderColour{0.3f, 0.45f, 0.26f};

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
                                                 const ObjectMap& objects, const auto& ground_of) {
    std::map<std::pair<int, int>, Deck> decks;
    auto bridge = [&](int x, int y) -> const std::string* {
        auto it = object_on.find({x, y});
        if (it == object_on.end()) return nullptr;
        const ObjectType* t = objects.type(it->second->type);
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

Xform Xform::between(const std::array<float, 3>& a, const std::array<float, 3>& b) {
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
    const float r = b.buoyancy.girth, across = b.buoyancy.offsets[log];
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

namespace {

using Tile = std::pair<int, int>;
using Surface = ShoreSurface;

/// The six pieces of a kit (KitModel) by the sides it joins (ObjectInstance::connections): the mesh,
/// and how many quarter turns counterclockwise. Kits point east.
struct KitPiece {
    const char* mesh;
    int turns;
};
constexpr KitPiece KitPieces[] = {
    {"single", 0}, {"end", 0}, {"end", 1}, {"corner", 0}, {"end", 2},      {"straight", 0},
    {"corner", 1}, {"tee", 0}, {"end", 3}, {"corner", 3}, {"straight", 1}, {"tee", 3},
    {"corner", 2}, {"tee", 2}, {"tee", 1}, {"cross", 0},
};

/// Calls `visit(x, y)` for each tile of an object.
void each_tile(const ObjectInstance& o, auto&& visit) {
    for (int j = 0; j < o.height; j++)
        for (int i = 0; i < o.width; i++) visit(o.x + i, o.y + j);
}
bool any_tile(const ObjectInstance& o, auto&& test) {
    bool any = false;
    each_tile(o, [&](int x, int y) { any = any || test(x, y); });
    return any;
}

/// What a map has for a key, or nullptr.
template <class Map>
auto* look_up(Map& map, const typename Map::key_type& at) {
    const auto it = map.find(at);
    return it == map.end() ? nullptr : &it->second;
}

/// Makes a plan step by step; each step reads what those before it found.
class Planner {
public:
    Planner(const MapGrid& drawn, const Game& game, const std::string& map_name, WorldOrigin origin,
            const WorldPlan* previous)
        : drawn_(drawn), game_(game), map_name_(map_name), origin_(origin), previous_(previous) {}

    WorldPlan make() {
        for (const char* name : Boxes) batch(name, name);
        const auto [width, height] = drawn_.map_bounds();
        map_width_ = width, map_height_ = height;
        // Use solved heights only for the layout the buffer holds.
        const MapHeights* solved = game_.heights.map(map_name_);
        const bool fits = solved && solved->width == width && solved->height == height;
        plan_.ground = GroundHeights(&game_.heights, fits ? map_name_ : "");
        plan_.terrain = plan_.ground.solved();
        plan_.shaded = plan_.terrain && !game_.heights.ground_classes.empty();
        x0_ = y0_ = -drawn_.offset - BorderMargin;
        facts_.width = width + drawn_.offset + 1 + BorderMargin - x0_;
        facts_.height = height + drawn_.offset + BorderMargin - y0_;

        find_objects();
        open_overpasses();
        survey();
        // The water mesh extends underneath dry shore tiles. Pin those too,
        // after measuring actual water proximity for vegetation and materials.
        for (size_t i = 0; i < sites_.size(); ++i)
            if (water_plane(terrain_.tiles[i]) || plan_.ground_environment[4 * i + 3] > 64) sites_[i].water = true;
        plan_.relief = ground_relief(facts_, sites_, plan_.ground_environment, x0_, y0_, origin_.x, origin_.y);
        lay_ground();
        if (plan_.water) style_water();
        if (plan_.terrain) build_ground();
        if (plan_.water) trace_shore();
        place_objects();
        hang_cables();
        for (const auto& f : features_) place_feature(f);
        return std::move(plan_);
    }

private:
    const MapGrid& drawn_;
    const Game& game_;
    const std::string& map_name_;
    const WorldOrigin origin_;
    const WorldPlan* const previous_;
    WorldPlan plan_;

    int map_width_ = 0, map_height_ = 0;
    int x0_ = 0, y0_ = 0;                  // the plan's top-left tile; facts_ has its size
    std::map<std::string, size_t> index_;  // of plan_.batches
    std::vector<MapFeature> features_;
    std::map<Tile, Tile> ledges_;   // the way to each ledge tile's foot
    std::vector<ObjectInstance> placed_;
    ObjectsOn object_on_;
    std::map<Tile, Tile> under_;                    // where the ground of an overpass's tile comes from
    std::map<Tile, ObjectInstance> below_decks_;    // and the objects that stand on it there
    std::map<Tile, Deck> bridges_;
    float border_sea_ = 0;
    TerrainMap facts_;
    std::vector<GrassSite> sites_;   // with plan_.shaded: sources for the ground environment
    TerrainPlan terrain_;
    std::vector<ShoreCell> surfaces_;   // of the grid's cells
    /// Where cables are fastened, on what they hang from.
    std::map<const ObjectInstance*, std::array<float, 3>> fastened_;

    // -- what the steps share --

    /// The ground's grid: that beside an overpass carries on under it.
    const MapGrid& grid() const { return plan_.under_decks ? *plan_.under_decks : drawn_; }
    const Data& data() const { return game_.data; }
    const std::string& heights_map() const { return plan_.ground.map(); }
    const ObjectType& type(const ObjectInstance& o) const { return *game_.objects.type(o.type); }
    float ground_at(int x, int y) const { return plan_.ground.at(grid(), x, y); }
    bool defined_at(int x, int y) const { return grid().defined(x + grid().offset, y + grid().offset); }
    bool on_map(int x, int y) const { return x >= 0 && y >= 0 && x < map_width_ && y < map_height_; }
    bool surfable(int behavior) const { return data().surfable.contains(behavior); }
    size_t window(int x, int y) const { return static_cast<size_t>(y - y0_) * facts_.width + (x - x0_); }
    size_t cell(int bx, int by) const { return static_cast<size_t>(by) * grid().width + bx; }
    /// Random, but seeded by where it stands in the world, not in this map, so the same tree is the
    /// same tree when it's seen from the map next door.
    float chance(int x, int y, int salt) const { return tile_hash(x + origin_.x, y + origin_.y, salt); }

    void each_cell(auto&& visit) const {
        for (int y = 0; y < grid().height; y++)
            for (int x = 0; x < grid().width; x++) visit(x, y);
    }
    void each_planned(auto&& visit) const {
        for (int y = y0_; y < y0_ + facts_.height; y++)
            for (int x = x0_; x < x0_ + facts_.width; x++) visit(x, y);
    }

    /// One batch per kind of block or prop, so even large maps are a handful of draw calls.
    WorldPlan::Batch& batch(const std::string& key, const std::string& name) {
        const auto [it, added] = index_.try_emplace(key, plan_.batches.size());
        if (added) plan_.batches.push_back({.name = name, .xf = {}});
        return plan_.batches[it->second];
    }
    void box(const char* name, const Xform& xf) { batch(name, name).xf.push_back(xf); }
    void prop(const std::string& name, const Xform& xf) { batch(name, name).xf.push_back(xf); }

    // -- the objects --

    void find_objects() {
        features_ = features::find(drawn_, BorderMargin);
        for (const auto& f : features_)
            if (f.kind == FeatureKind::Ledge) ledges_[{f.x, f.y}] = ledges::to_foot(f.ledge, f.facing);
        placed_ = game_.objects.find(drawn_, map_name_, BorderMargin);
        std::erase_if(placed_, [&](const ObjectInstance& o) { return is_terrain(o); });
        for (const auto& o : placed_) {
            const ObjectType& t = type(o);
            each_tile(o, [&](int x, int y) {
                if (!object_on_.try_emplace({x, y}, &o).second) return;
                if (t.wet) plan_.puddles.insert({x, y});
                if (t.stand_height != 0) plan_.stand_heights[{x, y}] = t.stand_height;
                if (!t.risers.empty()) plan_.risers[{x, y}] = t.risers;
            });
        }
    }

    /// Whether what the table calls an object is the terrain's to draw.
    bool is_terrain(const ObjectInstance& o) const {
        // Some boulder metatiles also form offshore outcrops.
        if (type(o).ground == ObjectType::Ground::Boulder)
            return !plan_.terrain || any_tile(o, [&](int x, int y) {
                return (game_.heights.rock_at(heights_map(), x, y) & RockInSea) != 0;
            });
        // A ledge's inside corner is a plain blocked tile that the ledge finder recognises by the
        // ridges running into it; the object table may also list its metatile as an unnamed
        // object. The ridge piece is what it draws, not a crate.
        return !type(o).identified && any_tile(o, [&](int x, int y) { return ledges_.contains({x, y}); });
    }

    /// Lays the ground beside each overpass open under it.
    void open_overpasses() {
        for (const auto& o : placed_)
            if (type(o).ground == ObjectType::Ground::Overpass)
                each_tile(o, [&](int x, int y) { open_overpass(type(o), x, y); });
        bridges_ =
            bridge_decks(grid(), data(), object_on_, game_.objects, [&](int x, int y) { return ground_at(x, y); });
    }

    void open_overpass(const ObjectType& type, int x, int y) {
        const auto deck = game_.heights.deck_at(heights_map(), x, y);
        const int bx = x + drawn_.offset, by = y + drawn_.offset;
        if (!deck || !drawn_.defined(bx, by)) return;
        const int ux = deck->under_x + drawn_.offset, uy = deck->under_y + drawn_.offset;
        if (type.has_deck()) {   // its other parts (rails, pillars) are only beside it
            auto& on = plan_.decks[{x, y}] = {deck->height * HalfStep, std::nullopt, deck->rise_x * HalfStep,
                                              deck->rise_y * HalfStep};
            if (drawn_.elevation(bx, by) == gen3::MultiLevel) on.under = drawn_.elevation(ux, uy);
        }
        if (!drawn_.defined(ux, uy)) return;
        if (!plan_.under_decks) plan_.under_decks = drawn_;
        MapGrid& open = *plan_.under_decks;
        open.blocks[cell(bx, by)] = drawn_.blocks[cell(ux, uy)];
        open.behaviors[cell(bx, by)] = drawn_.behaviors[cell(ux, uy)];
        const Tile beside{deck->under_x, deck->under_y};
        under_[{x, y}] = beside;
        const auto* o = look_up(object_on_, beside);
        if (!type.objects_under || !o || (*o)->width != 1 || (*o)->height != 1 || (*o)->fragment) return;
        auto& same = below_decks_[{x, y}] = **o;
        same.x = x, same.y = y;
    }

    // -- the ground --

    /// What the grid, the objects and the heights say of every tile, for the bridge to decide
    /// what its surface is (terrain_plan.hpp).
    void survey() {
        // the open sea past the map (the border block) lies at the level most of the map's water has
        std::map<float, int> levels;
        each_cell([&](int bx, int by) {
            if (grid().defined(bx, by) && surfable(grid().behavior_at(bx, by)))
                levels[ground_at(bx - grid().offset, by - grid().offset)]++;
        });
        if (!levels.empty())
            border_sea_ = std::ranges::max_element(levels, {}, &std::pair<const float, int>::second)->first;

        each_planned([&](int x, int y) {
            facts_.tiles.push_back(facts_of(x, y));
            if (plan_.shaded) sites_.push_back(site_of(facts_.tiles.back(), x, y));
        });
        for (const auto& o : placed_)
            if (type(o).ground == ObjectType::Ground::Boulder)
                facts_.boulders.push_back({o.x - x0_, o.y - y0_, o.width, o.height});
        if (plan_.terrain)
            facts_.ground_classes = game_.heights.ground_classes, facts_.ground_looks = game_.ground_looks;
        terrain_ = classify_terrain(facts_);

        if (plan_.shaded) {
            for (size_t i = 0; i < sites_.size(); ++i) sites_[i].terrain(terrain_.tiles[i]);
            plan_.ground_environment = ground_environment(sites_, facts_.width, facts_.height, game_.grass_profiles);
        }
        each_cell([&](int bx, int by) {
            auto& shore = surfaces_.emplace_back(terrain_.shore[window(bx - grid().offset, by - grid().offset)]);
            // without solved heights the ground is boxes, with nothing steep at the water
            if (!plan_.terrain && shore.surface != Surface::Water) shore.surface = Surface::Default;
        });
    }

    /// The type of the object on a tile of the ground, or of the ground beside an overpass over it.
    const ObjectType* object_at(int x, int y) const {
        const Tile* beside = look_up(under_, {x, y});
        const auto* o = look_up(object_on_, beside ? *beside : Tile{x, y});
        return o ? &type(**o) : nullptr;
    }

    TerrainFacts facts_of(int x, int y) const {
        using Source = TerrainFacts::Source;
        const Heights& heights = game_.heights;
        const int bx = x + grid().offset, by = y + grid().offset;
        const ObjectType* object = object_at(x, y);
        TerrainFacts f;
        f.height = ground_at(x, y);
        for (int q = 0; q < 4; ++q)
            f.ground[q] = heights.ground_class_at(heights_map(), 2 * x + q % 2, 2 * y + q / 2).value_or(-1);
        if (!defined_at(x, y)) {
            // outside the buffer the game draws the border block: the open sea past a
            // route's edge is water; border trees get ground to stand on
            f.top = BorderColour;
            f.water = !object && surfable(grid().drawn_behavior(bx, by));
            if (f.water) f.height = border_sea_;
            if (f.water || object) f.source = Source::Border;
            return f;
        }
        const int behavior = grid().behavior_at(bx, by);
        const TileClass cls = game_.tiles.of_behavior(behavior);
        f.source = Source::Map;
        f.style = heights.style_at(heights_map(), x, y).value_or(0);
        f.top = heights.ground_at(heights_map(), x, y).value_or(on_map(x, y) ? LandColour : BorderColour);
        f.blocked = grid().collision(bx, by) != 0;
        f.water = surfable(behavior);
        f.shallow = cls == TileClass::Shallow;
        const Marks marks = marks_at(bx, by);
        f.cut_bank = cls == TileClass::Pond || marks.water_ledge;
        f.bank_lip = marks.bank_lip;
        f.waterfall = cls == TileClass::Waterfall;
        if (object) {
            // An opening in a cliff leaves the tile to the terrain, which cuts it.
            f.opening = object->opening();
            if (f.opening == Opening::None) f.object = object->ground;
            f.raised = object->stand_height != 0;
        }
        if (const Tile* foot = look_up(ledges_, {x, y})) f.ledge = true, std::tie(f.drops_x, f.drops_y) = *foot;
        if (const Deck* bridge = look_up(bridges_, {x, y})) f.under_bridge = bridge->water;
        if (auto coast = heights.coastal_at(heights_map(), x, y)) {
            f.coast = coast->base * HalfStep;
            f.coast_wet = coast->wet;
        }
        if (const int rock = heights.rock_at(heights_map(), x, y); rock & RockInSea) {
            f.sea_rock = heights.rock_water_at(heights_map(), x, y).value_or(0) * HalfStep;
            f.rock_edges = static_cast<uint8_t>(rock & RockEdges);
        }
        f.role = heights.surface_at(heights_map(), x, y);
        // A cliff's corner the game left open, though nobody can get to it (Route 126), is rock too.
        if (!f.blocked && !object && f.role == SurfaceRole::Corner)
            f.blocked = std::ranges::all_of(
                Dirs, [&](Dir d) { return grid().collision(bx + dir_vec(d).first, by + dir_vec(d).second) != 0; });
        return f;
    }

    /// What the game's table says of the metatile drawn at a cell.
    struct Marks {
        bool water_ledge = false, bank_lip = false;
    };
    Marks marks_at(int bx, int by) const {
        const int mt = grid().drawn_metatile(bx, by);
        return {game_.tiles.water_ledge(mt, primary_, secondary_), game_.tiles.bank_lip(mt, primary_, secondary_)};
    }
    const std::string primary_ = data().tileset_name(drawn_.primary_tileset);
    const std::string secondary_ = data().tileset_name(drawn_.secondary_tileset);

    GrassSite site_of(const TerrainFacts& f, int x, int y) const {
        const ObjectType* object = object_at(x, y);
        GrassSite site;
        if (object) {
            const auto* scene = object->drawn_as<SceneModel>();
            site.canopy = object->canopy;
            site.building = scene && !scene->flat;
            site.stairs = !object->risers.empty();
            site.object = GrassProfiles::match(game_.grass_profiles.objects, object->name);
        }
        for (int q = 0; q < 4; ++q) {
            if (f.ground[q] < 0) continue;
            const auto& name = game_.heights.ground_classes[static_cast<size_t>(f.ground[q])].name;
            site.ground[q] = GrassProfiles::match(game_.grass_profiles.ground, name);
            site.path |= site.ground[q] && site.ground[q]->path;
        }
        if (f.source != TerrainFacts::Source::Map) {
            site.open_sea = f.water;
            return site;
        }
        const TileClass cls = class_at(x, y);
        site.door = cls == TileClass::Door;
        site.freshwater = cls == TileClass::Pond || f.waterfall;
        site.water = cls == TileClass::Ocean;
        site.walkable = !f.blocked && !f.water && !f.ledge && !site.canopy && !site.building;
        return site;
    }
    TileClass class_at(int x, int y) const {
        return game_.tiles.of_behavior(grid().behavior_at(x + grid().offset, y + grid().offset));
    }

    /// The water, the boxes of a map without solved heights, its doors and what grows on plain grass.
    void lay_ground() {
        each_planned([&](int x, int y) {
            const TerrainFacts& f = facts_.tiles[window(x, y)];
            if (f.source == TerrainFacts::Source::Absent) return;
            const TerrainTile& t = terrain_.tiles[window(x, y)];
            if (f.waterfall) plan_.falls.insert({x, y});
            // A box a tenth high, its top at the water's level: over wet rock, which goes down into it, but
            // just under dry ground as low. Boxes have no bent edges to carry it on under.
            const float below = t.waterline() ? 0.05f : 0.054f;
            if (const auto level = water_plane(t); level && (plan_.terrain || t.is_water()))
                box("water", Xform::translate(x + 0.5f, *level - below, y + 0.5f));
            if (!plan_.terrain) lay_boxes(f, t, x, y);
            // water, and what is dressed below, or shaped by the terrain
            if (f.source == TerrainFacts::Source::Map && !t.is_water() && !f.object && !f.ledge) dress(f, t, x, y);
        });
        plan_.water = !plan_.batches[index_.at("water")].xf.empty();
    }

    void lay_boxes(const TerrainFacts& f, const TerrainTile& t, int x, int y) {
        const bool defined = f.source == TerrainFacts::Source::Map;
        const float cx = x + 0.5f, cz = y + 0.5f, h = t.height;
        // a cliff box down to the lowest neighbour: solved heights step up by whole tiles
        float low = h;
        for (Dir dir : Dirs)
            if (const auto [dx, dy] = dir_vec(dir); defined && defined_at(x + dx, y + dy))
                low = std::min(low, ground_at(x + dx, y + dy));
        if (h - low > 0.01f) box("cliff", Xform::translate(cx, (h + low) / 2 - 0.2f, cz).scaled(1, h - low, 1));
        if (!t.is_water()) box(on_map(x, y) && defined ? "floor" : "floor_dark", Xform::translate(cx, h - 0.1f, cz));
    }

    void dress(const TerrainFacts& f, const TerrainTile& t, int x, int y) {
        const float cx = x + 0.5f, cz = y + 0.5f, h = t.height;
        const bool shaped = plan_.terrain && t.surface != TerrainTile::Surface::Floor;
        if (shaped && f.blocked) return;
        if (class_at(x, y) == TileClass::Door &&
            !game_.objects.plain_ground(grid(), x + grid().offset, y + grid().offset))
            return box("door", Xform::translate(cx, h + 0.5f, cz + 0.4f));
        if (shaped) return;
        if (!plan_.terrain && f.blocked) return box("wall", Xform::translate(cx, h + 0.6f, cz));
        if (!features::is_plain_grass(grid(), x, y)) return;
        const float growth = plan_.shaded ? plan_.ground_environment[4 * window(x, y)] / 255.f : 0.42f;
        if (chance(x, y, 7) >= 0.28f * growth) return;
        const float px = cx + (chance(x, y, 8) - 0.5f) * 0.6f, pz = cz + (chance(x, y, 9) - 0.5f) * 0.6f;
        prop(GrassTuft, Xform::place(px, h + plan_.relief.at(px, pz), pz, chance(x, y, 11) * Tau, 1.4f)
                            .scaled(1, 0.5f + growth, 1));
    }

    void build_ground() {
        TerrainInput& in = plan_.terrain_input;
        in.x0 = x0_, in.y0 = y0_, in.width = facts_.width, in.height = facts_.height;
        in.styles = &game_.heights.styles;
        in.detail = 10; // resolve narrow joints and boulder shoulders
        in.origin[0] = static_cast<float>(origin_.x);
        in.origin[1] = origin_.height;
        in.origin[2] = static_cast<float>(origin_.y);
        in.tiles = terrain_.tiles;
        prepare_ground_materials(plan_, game_, facts_, terrain_);
        const bool same =
            previous_ && previous_->terrain_mesh && previous_->terrain_input == in && previous_->relief == plan_.relief;
        if (same) plan_.terrain_mesh = previous_->terrain_mesh;
        else {
            auto mesh = std::make_shared<TerrainMesh>(build_terrain(in));
            plan_.relief.bend(*mesh);
            talus::scatter(*mesh, in, plan_.relief.talus);
            plan_.terrain_mesh = std::move(mesh);
        }
        prepare_ground_edges(plan_, game_, x0_, y0_, previous_);
        if (plan_.shaded) plan_.shade = GroundShade(x0_, y0_, facts_.width, facts_.height);
    }

    // -- the water --

    /// The water's style per cell: filtered independently of distance. Blue counts water only,
    /// so land cannot dilute a pond at the bank or create waves at a corner.
    void style_water() {
        const size_t cells = surfaces_.size();
        plan_.water_styles.assign(4 * cells, 0);
        plan_.water_ledges.assign(cells, 0);
        plan_.water_banks.assign(cells, 0);
        each_cell([&](int bx, int by) { style_water(bx, by); });

        // The ledge starts at the drawn waterline, which can lie inside the wall's own tile: carry
        // the mark over the walls (not the rocks standing in the sea), so it isn't filtered away there.
        const auto marked = plan_.water_ledges;
        each_cell([&](int bx, int by) {
            const Surface surface = surfaces_[cell(bx, by)].surface;
            if ((surface != Surface::Outcrop && surface != Surface::Cliff) ||
                facts_.tiles[window(bx - grid().offset, by - grid().offset)].sea_rock)
                return;
            if (around(bx, by, [&](int x, int y) { return grid().inside(x, y) && marked[cell(x, y)] != 0; }))
                plan_.water_ledges[cell(bx, by)] = 255;
        });
    }

    /// Whether `test` holds for a cell or one of the eight round it.
    static bool around(int bx, int by, auto&& test) {
        for (int dy = -1; dy <= 1; ++dy)
            for (int dx = -1; dx <= 1; ++dx)
                if (test(bx + dx, by + dy)) return true;
        return false;
    }

    void style_water(int bx, int by) {
        const size_t i = cell(bx, by);
        const int behavior = grid().drawn_behavior(bx, by); // past the buffer, the border's sea
        const Surface surface = surfaces_[i].surface;
        const bool plain = surface == Surface::Default;
        if (surface == Surface::Cliff || surface == Surface::Edge || (plain && !surfable(behavior))) return;
        auto is_pond = [&](int x, int y) {
            return game_.tiles.of_behavior(grid().drawn_behavior(x, y)) == TileClass::Pond;
        };
        // the water under a rock's foot is the pond's or the sea's around it
        const bool pond = is_pond(bx, by) || (!plain && !surfable(behavior) && around(bx, by, is_pond));
        const bool ocean = !pond && (!plain || game_.tiles.of_behavior(behavior) == TileClass::Ocean);
        // still water the game draws reflections in (a pond, Sootopolis's crater lake)
        const bool mirror = plain && data().reflective.contains(behavior);
        const bool style[] = {pond, ocean, true, mirror};
        for (size_t k = 0; k < 4; k++) plan_.water_styles[4 * i + k] = style[k] ? 255 : 0;
        if (marks_at(bx, by).water_ledge) plan_.water_ledges[i] = 255;
        if (surfaces_[i].banked && !pond) plan_.water_banks[i] = 255;
        if (const int x = bx - grid().offset, y = by - grid().offset; mirror)
            plan_.reflections.push_back({x + 0.5f, y + 0.5f, ground_at(x, y)});
    }

    void trace_shore() {
        // Land on the water needs the ground textures (terrain with ground classes).
        const bool beaches = plan_.shaded;
        plan_.shore_input = shore_key(beaches);
        // the waterlines come from the terrain mesh: the same mesh, the same lines
        if (previous_ && previous_->water && previous_->shore_input == plan_.shore_input &&
            previous_->terrain_mesh == plan_.terrain_mesh) {
            plan_.shore_width = previous_->shore_width;
            plan_.shore_height = previous_->shore_height;
            plan_.shore = previous_->shore;
            return;
        }
        Shoreline shore(grid(), data().surfable, surfaces_,
                        plan_.terrain_mesh ? plan_.terrain_mesh->waterlines : std::vector<Waterline>{}, beaches);
        plan_.shore_width = shore.width;
        plan_.shore_height = shore.height;
        plan_.shore = std::move(shore.pixels);
    }

    /// Everything the shoreline depends on besides the terrain's mesh.
    std::vector<uint8_t> shore_key(bool beaches) const {
        std::vector<uint8_t> key{beaches};
        key.reserve(key.size() + 16 + surfaces_.size());
        for (int v : {grid().width, grid().height, grid().offset})
            for (int b = 0; b < 4; b++) key.push_back(static_cast<uint8_t>(v >> (8 * b)));
        each_cell([&](int x, int y) {
            const auto& c = surfaces_[cell(x, y)];
            const int bits = c.banked << 7 | static_cast<uint8_t>(c.surface) << 2 | c.shallow << 1 |
                             surfable(grid().behavior_at(x, y));
            key.push_back(grid().defined(x, y) ? static_cast<uint8_t>(1 + bits) : 0);
        });
        for (int behavior : grid().border_behaviors) key.push_back(grid().has_border() ? 1 + surfable(behavior) : 0);
        return key;
    }

    // -- what stands on it --

    void place_objects() {
        for (const auto& o : placed_) place_object(o);
        for (const auto& [tile, o] : below_decks_) place_object(o);
    }

    void place_object(const ObjectInstance& o) {
        const ObjectType& t = type(o);
        if (!o.fragment) std::visit([&](const auto& model) { place(model, o); }, t.model);
        else if (!t.drawn_as<Undrawn>() && t.fragments != ObjectType::Fragments::Hide) place(Crate{}, o);
    }

    void place(const Undrawn&, const ObjectInstance&) {}

    /// A crossed-out crate over its footprint, green when we know what it is.
    void place(const Crate&, const ObjectInstance& o) {
        const auto tall = static_cast<float>(std::min(o.width, o.height));
        const float h = ground_at(o.x + o.width / 2, o.y + o.height - 1);
        box(type(o).identified ? "identified" : "blocked",
            Xform::translate(o.x + o.width / 2.f, h, o.y + o.height / 2.f).scaled(o.width, tall, o.height));
    }

    void place(const LogsModel& m, const ObjectInstance& o) {
        plan_.floats.push_back({{o.x, o.y, o.width, o.height, type(o).stand_height, m}, m.logs, ground_at(o.x, o.y)});
    }

    void place(const SceneModel& m, const ObjectInstance& o) {
        // Exclude the roof row behind a house. Its origin is centred
        // between the back and the door, near the south edge.
        const Shade shade{std::max(0.f, o.width * 0.5f - 0.17f), std::max(0.f, o.height - m.at.second - 0.17f), 0.73f};
        plan_.scenes.push_back({m.scene, stand(m, o, shade)});
    }

    void place(const HeapModel& m, const ObjectInstance& o) {
        plan_.heaps.push_back({o.x, o.y, m.heap, stand(m, o, foot_shade(o))});
    }

    void place(const PropModel& m, const ObjectInstance& o) {
        const float pick = chance(o.x, o.y + o.height - 1, 2);
        const std::string& mesh =
            m.props[std::min(m.props.size() - 1, static_cast<size_t>(pick * static_cast<float>(m.props.size())))];
        const std::string name = o.piece.empty() ? mesh : mesh + "#" + o.piece;
        prop(name, stand(m, o, foot_shade(o)));
        if (const auto& sway = type(o).sway) {
            auto& moving = batch(name, name);
            moving.sway = sway, moving.sways_from = m.sways_from;
            moving.later.resize(moving.xf.size());
            moving.later.back() = sway->later(grid().drawn_metatile_at(o.x, o.y));
        }
    }

    void place(const KitModel& m, const ObjectInstance& o) {
        const Floor floor = floor_of(o, {0, 0});
        shade_round(floor, o.x + 0.5f, o.y + 0.5f, foot_shade(o));
        const auto& [mesh, turns] = KitPieces[o.connections];
        prop(m.kit + "#" + mesh, Xform::place(o.x + 0.5f, floor.height, o.y + 0.5f, turns * Tau / 4, 1.f));
    }

    /// One mesh laid across the run (a bridge's planks), modelled across a run east to west and turned
    /// a quarter (west to north) for one north to south.
    void place(const PlanksModel& m, const ObjectInstance& o) {
        const float x = o.x + 0.5f, z = o.y + 0.5f;
        const Floor floor = floor_of(o, {0, 0});
        shade_round(floor, x, z, foot_shade(o));
        const bool turned = m.turned && runs_north_south(object_on_, o);
        // a ramp is open where it comes down to the land
        unsigned joined = o.connections;
        const float east = floor.rise_x, south = floor.rise_y;
        if (east != 0) joined |= east > 0 ? ObjectInstance::West : ObjectInstance::East;
        if (south != 0) joined |= south > 0 ? ObjectInstance::North : ObjectInstance::South;
        const std::string edges = open_edges(joined, turned);
        const std::string variant = (o.piece.empty() ? "" : "_" + o.piece) + (edges.empty() ? "" : "_" + edges);
        const float yaw = turned ? Tau / 4 : 0.f;
        // low over the water (a pond bridge at the land's level) or on the cliff
        // the bridge starts from: no posts
        const bool low =
            !m.across_low.empty() && floor.bridge &&
            (floor.bridge->top - floor.bridge->water < m.low_clearance || !terrain_.tiles[window(o.x, o.y)].is_water());
        prop(m.planks + "#" + (low ? m.across_low : m.across) + variant,
             Xform::place(x, floor.height, z, yaw, 1.f).sloped(east, south));
        if (!m.carries.empty()) prop(m.carries, Xform::place(x, floor.height + type(o).stand_height, z, 0, 1.f));
        // where its posts meet the water, at its surface (the top of the water's box)
        if (!m.waterline.empty() && floor.bridge && !edges.empty() && !low)
            prop(m.planks + "#" + m.waterline + variant, Xform::place(x, floor.bridge->water, z, yaw, 1.f));
    }

    /// What an object stands on.
    struct Floor {
        float height = 0;
        float rise_x = 0, rise_y = 0; // a ramp's: tiles up a tile east, a tile south
        const Deck* bridge = nullptr; // the bridge it is a tile of
        bool earth = true; // the ground, which darkens round its foot
    };
    /// `cell`: the tile of its footprint that its model stands on.
    Floor floor_of(const ObjectInstance& o, Tile cell) const {
        using Ground = ObjectType::Ground;
        const ObjectType& t = type(o);
        const Tile at{o.x + (o.mirrored ? o.width - 1 - cell.first : cell.first), o.y + cell.second};
        Floor floor{.height = ground_at(at.first, at.second)};
        if (t.ground == Ground::Bridge) floor.bridge = look_up(bridges_, {o.x, o.y});
        if (floor.bridge) floor.height = floor.bridge->top;
        if (t.ground == Ground::Overpass)
            if (const auto deck = game_.heights.deck_at(heights_map(), o.x, o.y))
                floor.height = deck->height * HalfStep, floor.rise_x = deck->rise_x * HalfStep,
                floor.rise_y = deck->rise_y * HalfStep;
        // what stands on another object people stand on (a house on a raft) stands as high as they do
        const auto* below = look_up(object_on_, at);
        const float raised = below && *below != &o ? type(**below).stand_height : 0;
        floor.height += raised;
        floor.earth = !floor.bridge && t.ground != Ground::Overpass && raised == 0;
        return floor;
    }

    /// The dark ground round a foot: half its extents, and how far it reaches past them.
    struct Shade {
        float half_x = 0, half_z = 0, reach = 0;
        bool grows = false; // with the model
    };
    /// Trunks and small props use their actual (jittered) anchor.
    Shade foot_shade(const ObjectInstance& o) const {
        return {0, 0, type(o).ground == ObjectType::Ground::Free ? 1.15f : 0.5f, true};
    }
    void shade_round(const Floor& floor, float x, float z, const Shade& s) {
        if (plan_.shaded && floor.earth) plan_.shade.stamp(x, z, s.half_x, s.half_z, s.reach);
    }

    /// Where a placed model stands, and the shade round its foot.
    Xform stand(const Placement& m, const ObjectInstance& o, Shade shade) {
        // the bottom-left tile seeds its look: a tree is the same tree wherever it's seen from
        auto chance = [&](int salt) { return this->chance(o.x, o.y + o.height - 1, salt); };
        const Floor floor = floor_of(o, m.ground(o.width, o.height));
        const auto [at_x, at_z] = m.at;
        const float x = o.x + (o.mirrored ? o.width - at_x : at_x) + (chance(1) - 0.5f) * m.nudge, z = o.y + at_z;
        const float turn = m.turn == Placement::Turn::Random ? chance(3) * Tau : 0.f;
        const float scale = m.scale + (chance(4) - 0.5f) * m.scale_jitter;
        if (shade.grows) shade.reach *= scale;
        if (!m.flat) shade_round(floor, x, z, shade);
        if (m.cable) {
            const auto [east, up, south] = m.cable->at;
            fastened_[&o] = {x + (o.mirrored ? -east : east), floor.height + up, z + south};
        }
        Xform xf = Xform::place(x, floor.height, z, turn, scale);
        if (m.height_jitter) xf = xf.scaled(1, 1.f + (chance(5) - 0.5f) * m.height_jitter, 1);
        // a mirrored object (May's house is Brendan's) is its model mirrored; Godot flips culling for that
        return o.mirrored ? xf.scaled_local(-1, 1, 1) : xf;
    }

    void hang_cables() {
        for (const auto& span : game_.objects.cables(drawn_, placed_)) {
            const ObjectInstance& from = placed_[span.from];
            const auto* a = look_up(fastened_, &from);
            const auto* b = span.to ? look_up(fastened_, &placed_[*span.to]) : a;
            if (!a || !b) continue;
            const auto& hung = *type(from).placement()->cable;
            auto [x, y, z] = *b;
            if (!span.to) { // off the map: as high over the ground there as where it comes from
                x += span.east, z += span.south;
                y = ground_at(static_cast<int>(std::floor(x)), static_cast<int>(std::floor(z))) + hung.at[1];
            }
            prop(hung.mesh, Xform::between(*a, {x, y, z}));
        }
    }

    void place_feature(const MapFeature& f) {
        const float x = f.x + 0.5f, z = f.y + 0.5f, h = ground_at(f.x, f.y) + plan_.relief.at(x, z);
        auto chance = [&](int salt) { return this->chance(f.x, f.y, salt); };
        switch (f.kind) {
            case FeatureKind::Ledge: return place_ledge(f, x, h, z);
            // one to a tile, as the games draw it, but no two neighbours quite alike
            case FeatureKind::TallGrass:
            case FeatureKind::AshGrass:
                return prop(tall_grass(f.kind, chance(80)),
                            Xform::place(x + (chance(61) - 0.5f) * 0.12f, h, z + (chance(62) - 0.5f) * 0.12f,
                                         chance(60) * Tau, 0.92f + 0.16f * chance(70)));
            case FeatureKind::LongGrass: // fills its square, so quarter turns only
                return prop(tall_grass(f.kind, 0), Xform::place(x, h, z, std::floor(chance(60) * 4) * Tau / 4, 1.f));
        }
    }

    /// The kit's pieces stand on the tile's centre and drop south; turn them to the ledge's drop.
    void place_ledge(const MapFeature& f, float x, float h, float z) {
        const float foot = plan_.terrain ? terrain_.tiles[window(f.x, f.y)].drawn_level() : h;
        const bool step = foot < h;
        const std::string name = ledge_piece(f.ledge, step);
        const int style = game_.heights.style_at(heights_map(), f.x, f.y).value_or(0);
        const TerrainStyle& rock = game_.heights.styles[static_cast<size_t>(style)];
        const bool own = !plan_.terrain || rock.name == LedgeStyle;
        auto& pieces = batch(own ? name : name + " of " + rock.name, name);
        pieces.rock = own ? nullptr : &rock;
        pieces.xf.push_back(
            Xform::place(x, foot, z, yaw_of(f.facing), 1.f).scaled(1, step ? (h - foot) / HalfStep : 1.f, 1));
    }
};

} // namespace

WorldPlan plan_world(const MapGrid& grid, const Game& game, const std::string& map_name, WorldOrigin origin,
                     const WorldPlan* previous) {
    return Planner(grid, game, map_name, origin, previous).make();
}

} // namespace gba3d
