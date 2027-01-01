#include "objects.hpp"

#include <algorithm>
#include <cmath>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>

namespace emerald {

// -- what the files look like (decode.hpp) ----------------------------------------------------

using decode::optional;
using decode::required;

constexpr auto names(Tag<Placement::Turn>) { return std::array{"none", "random"}; }
constexpr auto names(Tag<ObjectType::Fragments>) { return std::array{"crate", "hide", "terrain"}; }
constexpr auto names(Tag<ObjectType::Ground>) {
    return std::array{"level",   "free",   "water",    "shallow", "bridge",
                      "boulder", "recess", "overpass", "niche",   "burrow"};
}

constexpr auto fields(Tag<Placement::Fastening>) {
    return std::tuple{required("at", &Placement::Fastening::at), required("mesh", &Placement::Fastening::mesh)};
}
/// A placed model's own fields, and its Placement's.
constexpr auto placed(auto... own) {
    return std::tuple{own...,
                      optional("at", &Placement::at),
                      optional("ground", &Placement::ground_cell),
                      optional("scale", &Placement::scale),
                      optional("scale_jitter", &Placement::scale_jitter),
                      optional("height_jitter", &Placement::height_jitter),
                      optional("nudge", &Placement::nudge),
                      optional("turn", &Placement::turn),
                      optional("flat", &Placement::flat),
                      optional("cable", &Placement::cable)};
}
constexpr auto fields(Tag<Crate>) { return std::tuple{}; }
constexpr auto fields(Tag<Undrawn>) { return std::tuple{}; }
constexpr auto fields(Tag<SceneModel>) { return placed(required(SceneModel::Name, &SceneModel::scene)); }
constexpr auto fields(Tag<PropModel>) {
    return placed(required(PropModel::Name, &PropModel::props), optional("sways_from", &PropModel::sways_from));
}
constexpr auto fields(Tag<HeapModel>) { return placed(required(HeapModel::Name, &HeapModel::heap)); }
constexpr auto fields(Tag<KitModel>) { return std::tuple{required(KitModel::Name, &KitModel::kit)}; }
constexpr auto fields(Tag<PlanksModel>) {
    using P = PlanksModel;
    return std::tuple{required(P::Name, &P::planks),
                      required("across", &P::across),
                      optional("turned", &P::turned),
                      optional("carries", &P::carries),
                      optional("waterline", &P::waterline),
                      optional("across_low", &P::across_low),
                      optional("low_clearance", &P::low_clearance)};
}
constexpr auto fields(Tag<LogsModel>) {
    using L = LogsModel;
    return std::tuple{required(L::Name, &L::logs),     required("offsets", &L::offsets), required("girth", &L::girth),
                      required("sink", &L::sink),      optional("tilt", &L::tilt),       optional("bob", &L::bob),
                      optional("damping", &L::damping)};
}
constexpr auto fields(Tag<ObjectType>) {
    using T = ObjectType;
    return std::tuple{optional("label", &T::label),
                      optional("ground", &T::ground),
                      optional("fragments", &T::fragments),
                      optional("wet", &T::wet),
                      optional("canopy", &T::canopy),
                      optional("stand_height", &T::stand_height),
                      optional("risers", &T::risers),
                      optional("deck", &T::deck),
                      decode::Unread{"deck_height"},   // the height solver's (tools/heights/overpasses.py)
                      optional("objects_under", &T::objects_under),
                      optional("model", &T::model),
                      optional("joins", &T::joins),
                      optional("identified", &T::identified)};
}
constexpr auto fields(Tag<Sway>) {
    return std::tuple{required("types", &Sway::types), required("steps", &Sway::steps),
                      required("frames", &Sway::frames), optional("runs", &Sway::runs),
                      optional("variants", &Sway::variants)};
}
constexpr auto fields(Tag<ObjectMap::Pattern>) {
    using P = ObjectMap::Pattern;
    return std::tuple{required("type", &P::type),         required("rows", &P::rows),
                      optional("primary", &P::primary),   optional("secondary", &P::secondary),
                      optional("mirrored", &P::mirrored), optional("piece", &P::piece),
                      optional("part", &P::part)};
}
constexpr auto fields(Tag<ObjectMap::Override>) {
    using O = ObjectMap::Override;
    return std::tuple{required("map", &O::map), optional("at", &O::at), optional("type", &O::type),
                      required("use", &O::use)};
}
constexpr auto fields(Tag<ObjectMap::Table>) {
    using T = ObjectMap::Table;
    return std::tuple{required("patterns", &T::patterns),
                      optional("tiles", &T::tiles),
                      optional("empty", &T::empty),
                      optional("cables", &T::cables),
                      optional("connection_limits", &T::connection_limits),
                      optional("sways", &T::sways),
                      optional("overrides", &T::overrides)};
}

const char* invalid(const Placement& p) {
    return p.height_jitter < 0 || p.height_jitter >= 2 ? "height_jitter must keep the vertical scale positive"
                                                       : nullptr;
}
const char* invalid(const PropModel& m) {
    return m.props.empty() ? "has no props" : invalid(static_cast<const Placement&>(m));
}
const char* invalid(const LogsModel& l) {
    // the client steps it 60 times a second: a faster bob would never settle
    return l.offsets.empty() || l.girth <= 0 || l.bob <= 0 || l.bob > 4 || l.damping < 0 || l.damping > 1
               ? "needs logs with a girth, a bob up to 4 and a damping from 0 to 1"
               : nullptr;
}
const char* invalid(const ObjectType& t) {
    if ((t.has_deck() || t.objects_under) && t.ground != ObjectType::Ground::Overpass)
        return "only an overpass has a deck and objects under it";
    if (t.drawn_as<LogsModel>() && t.ground != ObjectType::Ground::Water) return "logs float on water";
    return nullptr;
}
const char* invalid(const Sway& s) {
    return s.frames < 1 || s.variants < 1 || s.steps.empty() || s.steps.size() > Sway::MaxSteps
               ? "a sway has 1 to 32 steps, of a frame or more each"
               : nullptr;
}

namespace {

struct Catalogue {
    std::unordered_map<std::string, ObjectType> types;
};
constexpr auto fields(Tag<Catalogue>) { return std::tuple{required("types", &Catalogue::types)}; }

/// "1dc|1e4", "?048", ".": a pattern cell.
ObjectMap::Pattern::Cell parse_cell(std::string_view s) {
    ObjectMap::Pattern::Cell c{.ids = {}, .required = s != "." && !s.starts_with('?')};
    if (!c.required) s.remove_prefix(1);
    std::stringstream in{std::string(s)};
    for (std::string id; std::getline(in, id, '|');) c.ids.push_back(std::stoi(id, nullptr, 16));
    return c;
}

}  // namespace

// -- the types --------------------------------------------------------------------------------

int Sway::later(int metatile) const {
    for (auto [first] : runs)
        if (metatile >= first && metatile < first + variants) return metatile - first;
    return 0;
}

std::pair<int, int> Placement::ground(int width, int height) const {
    if (ground_cell) return *ground_cell;
    return {std::clamp(static_cast<int>(at.first), 0, width - 1), height - 1};
}

const Placement* ObjectType::placement() const {
    return std::visit(
        []<class Model>(const Model& m) -> const Placement* {
            if constexpr (std::is_base_of_v<Placement, Model>) return &m;
            else return nullptr;
        },
        model);
}

Opening ObjectType::opening() const {
    return ground == Ground::Niche ? Opening::Niche : ground == Ground::Burrow ? Opening::Burrow : Opening::None;
}

// -- the map of them --------------------------------------------------------------------------

ObjectMap ObjectMap::parse(std::string_view types_json, std::string_view game_json, int metatiles_in_primary) {
    ObjectMap out;
    out.metatiles_in_primary_ = metatiles_in_primary;
    out.types_ = decode::parse_or_throw<Catalogue>(types_json, "object types").types;
    for (auto& [name, t] : out.types_) {
        t.name = name;
        if (t.label.empty()) t.label = name;
    }
    out.game_ = decode::parse_or_throw<Table>(game_json, "objects");
    out.check_types();
    for (auto& p : out.game_.patterns) out.add_pattern(p);
    for (const auto& sway : out.game_.sways)
        for (const auto& type : sway.types) out.types_.at(type).sway = sway;
    return out;
}

/// Throws unless the game's table names types of the catalogue, and a metatile is one thing.
void ObjectMap::check_types() const {
    auto known = [&](const std::string& type) {
        if (!types_.contains(type)) throw std::runtime_error("objects: unknown type " + type);
    };
    for (const auto& p : game_.patterns) known(p.type);
    for (const auto& s : game_.sways) std::ranges::for_each(s.types, known);
    for (const auto& o : game_.overrides) known(o.use), known(o.type.empty() ? o.use : o.type);
    for (const auto& [tileset, ids] : game_.tiles)
        for (const auto& [id, type] : ids) known(type);
    auto tile = [&](const std::string& tileset, decode::Hex id) {
        const auto ids = game_.tiles.find(tileset);
        return ids != game_.tiles.end() && ids->second.contains(id);
    };
    for (const auto& [tileset, ids] : game_.empty)
        for (auto id : ids)
            if (tile(tileset, id)) throw std::runtime_error(tileset + ": an empty metatile can't be an object tile");
    for (const auto& [tileset, ids] : game_.connection_limits)
        for (const auto& [id, sides] : ids)
            if (!tile(tileset, id) || sides.find_first_not_of("ENWS") != std::string::npos)
                throw std::runtime_error(tileset + ": invalid connection limits " + sides);
}

/// Fills in a pattern's cells from its rows, and lists its metatiles as its type's parts.
void ObjectMap::add_pattern(Pattern& p) {
    auto check = [&](bool right, const char* why) {
        if (!right) throw std::runtime_error("pattern " + p.type + ": " + why);
    };
    const ObjectType& type = types_.at(p.type);
    check(p.piece.empty() || type.drawn_as<PropModel>() || type.drawn_as<PlanksModel>(),
          "a piece is a mesh of the type's props");
    for (const auto& row : p.rows) {
        std::stringstream in(row);
        for (std::string cell; in >> cell;) p.cells.push_back(parse_cell(cell));
        if (p.height++ == 0) p.width = static_cast<int>(p.cells.size());
        check(p.cells.size() == static_cast<size_t>(p.width) * p.height, "rows of different widths");
    }
    check(std::ranges::any_of(p.cells, &Pattern::Cell::required), "no metatile it needs");
    const Tilesets tilesets{p.primary, p.secondary, metatiles_in_primary_};
    for (const auto& c : p.cells)
        for (int id : c.ids) {
            check(!tilesets.of(id).empty(), "name the tileset of its metatile ids");
            if (p.part && type.fragments != ObjectType::Fragments::Terrain)
                parts_[tilesets.of(id)].try_emplace({id}, p.type);
        }
}

const ObjectType* ObjectMap::type(const std::string& name) const {
    auto it = types_.find(name);
    return it == types_.end() ? nullptr : &it->second;
}

const std::string* ObjectMap::part(const MapGrid& g, int bx, int by) const {
    const Tilesets tilesets = this->tilesets(g);
    const int mt = g.drawn_metatile(bx, by);
    const std::string* t = tilesets.find(parts_, mt);
    return t ? t : tilesets.find(game_.tiles, mt);
}

const std::string& ObjectMap::overridden(const std::string& map, int x, int y, const std::string& type) const {
    for (const auto& o : game_.overrides)
        if (o.map == map && (!o.at || *o.at == std::pair{x, y}) && (o.type.empty() || o.type == type)) return o.use;
    return type;
}

std::vector<ObjectInstance> ObjectMap::find(const MapGrid& g, const std::string& map, int margin) const {
    std::vector<ObjectInstance> out;
    if (!g.data) return out;
    const Tilesets tilesets = this->tilesets(g);
    const int O = g.offset;
    const int x0 = -margin, y0 = -margin, w = g.width + 2 * margin, h = g.height + 2 * margin;
    std::vector<bool> covered(static_cast<size_t>(w) * h);
    auto cover = [&](int bx, int by) { covered[static_cast<size_t>(by - y0) * w + (bx - x0)] = true; };

    auto matches = [&](const Pattern& p, int bx, int by) {
        for (size_t k = 0; k < p.cells.size(); k++) {
            const int i = static_cast<int>(k), mt = g.drawn_metatile(bx + i % p.width, by + i / p.width);
            if (p.cells[k].required && std::ranges::find(p.cells[k].ids, mt) == p.cells[k].ids.end()) return false;
        }
        return true;
    };
    for (const auto& p : game_.patterns) {
        if ((!p.primary.empty() && p.primary != tilesets.primary) ||
            (!p.secondary.empty() && p.secondary != tilesets.secondary))
            continue;
        // A connected kit needs one piece per cell, even where another
        // pattern (e.g. a roof above a hedge) covers the same tiles.
        const bool connected = types_.at(p.type).connected();
        const int pw = connected ? 1 : p.width, ph = connected ? 1 : p.height;
        for (int by = y0; by + p.height <= y0 + h; by++)
            for (int bx = x0; bx + p.width <= x0 + w; bx++) {
                if (!matches(p, bx, by)) continue;
                for (int j = 0; j < p.height; j++)
                    for (int i = 0; i < p.width; i++) {
                        if (i % pw == 0 && j % ph == 0)
                            out.push_back({p.type, bx + i - O, by + j - O, pw, ph, p.mirrored && !connected, false,
                                           p.type, 0, p.piece});
                        cover(bx + i, by + j);
                    }
            }
    }
    for (int by = y0; by < y0 + h; by++)
        for (int bx = x0; bx < x0 + w; bx++) {
            if (covered[static_cast<size_t>(by - y0) * w + (bx - x0)] || g.collision(bx, by) == 0) continue;
            int mt = g.drawn_metatile(bx, by);
            if (tilesets.find(game_.empty, mt)) continue;   // plain ground the game blocks: nothing stands there
            if (const std::string* t = tilesets.find(game_.tiles, mt))
                out.push_back({*t, bx - O, by - O, 1, 1, false, false, *t});
            else if (const std::string* p = tilesets.find(parts_, mt))
                out.push_back({*p, bx - O, by - O, 1, 1, false, true, *p});
        }
    auto [mw, mh] = g.map_bounds();
    for (auto& o : out)
        if (o.x >= 0 && o.y >= 0 && o.x < mw && o.y < mh) o.type = overridden(map, o.x, o.y, o.type);
    connect(g, out);
    return out;
}

/// Joins the tiles of each kit to those beside them.
void ObjectMap::connect(const MapGrid& g, std::vector<ObjectInstance>& objects) const {
    const Tilesets tilesets = this->tilesets(g);
    // Work on actual placements after overrides, so openings and unblocked tiles stay empty.
    // Test each seam once and update both ends, including in the border.
    struct Link {
        ObjectInstance* object;
        const std::string* limits;
        bool allows(char side) const { return !limits || limits->find(side) != std::string::npos; }
    };
    std::map<std::pair<int, int>, Link> links;
    for (auto& o : objects) {
        if (!types_.at(o.type).connected() || o.fragment || o.width != 1 || o.height != 1) continue;
        links.emplace(std::pair{o.x, o.y},
                      Link{&o, tilesets.find(game_.connection_limits, g.drawn_metatile_at(o.x, o.y))});
    }
    auto kit = [&](const std::string& type) -> const std::string& {
        const std::string& joins = types_.at(type).joins;
        return joins.empty() ? type : joins;
    };
    for (const auto& [pos, a] : links) {
        auto join = [&](int x, int y, char from, char to, unsigned edge, unsigned opposite) {
            auto b = links.find({x, y});
            if (b == links.end() || kit(b->second.object->type) != kit(a.object->type) || !a.allows(from) ||
                !b->second.allows(to))
                return;
            a.object->connections |= edge;
            b->second.object->connections |= opposite;
        };
        join(pos.first + 1, pos.second, 'E', 'W', ObjectInstance::East, ObjectInstance::West);
        join(pos.first, pos.second + 1, 'S', 'N', ObjectInstance::South, ObjectInstance::North);
    }
}

std::vector<CableSpan> ObjectMap::cables(const MapGrid& g, const std::vector<ObjectInstance>& objects) const {
    using Tile = std::pair<int, int>;
    std::vector<CableSpan> out;
    if (!g.data || game_.cables.empty()) return out;
    std::map<Tile, size_t> held;   // the tiles of what cables are fastened to
    for (size_t i = 0; i < objects.size(); i++) {
        const auto& o = objects[i];
        const Placement* placed = types_.at(o.type).placement();
        if (!placed || !placed->cable || o.fragment) continue;
        for (int y = 0; y < o.height; y++)
            for (int x = 0; x < o.width; x++) held.emplace(Tile{o.x + x, o.y + y}, i);
    }
    const Tilesets tilesets = this->tilesets(g);
    auto drawn = [&](Tile t) {
        const int bx = t.first + g.offset, by = t.second + g.offset;
        return g.defined(bx, by) && !held.contains(t) && tilesets.find(game_.cables, g.metatile(bx, by));
    };
    auto around = [](Tile t) {
        std::vector<Tile> tiles;
        for (int dy = -1; dy <= 1; dy++)
            for (int dx = -1; dx <= 1; dx++)
                if (dx || dy) tiles.push_back({t.first + dx, t.second + dy});
        return tiles;
    };
    // follow each run of cable tiles once, from an object it touches
    std::set<Tile> seen;
    for (const auto& [start, from] : held)
        for (Tile first : around(start)) {
            if (!drawn(first) || !seen.insert(first).second) continue;
            std::vector<Tile> run{first};
            std::set<size_t> reached;
            for (size_t k = 0; k < run.size(); k++)
                for (Tile next : around(run[k])) {
                    if (auto h = held.find(next); h != held.end() && h->second != from) reached.insert(h->second);
                    else if (drawn(next) && seen.insert(next).second) run.push_back(next);
                }
            for (size_t to : reached) out.push_back({from, to});
            if (!reached.empty()) continue;
            // its far end: the last column (or row) of tiles it is drawn on, out to their edge
            auto far = [&](auto along, int at) {
                int most = 0;
                for (Tile t : run)
                    if (int d = along(t) - at; std::abs(d) > std::abs(most)) most = d;
                return most;
            };
            const int east = far([](Tile t) { return t.first; }, start.first);
            const int south = far([](Tile t) { return t.second; }, start.second);
            const bool wide = std::abs(east) >= std::abs(south);
            float side = 0, count = 0;
            for (Tile t : run)
                if (wide ? t.first - start.first == east : t.second - start.second == south)
                    side += static_cast<float>(wide ? t.second - start.second : t.first - start.first), count++;
            const float reach = static_cast<float>(wide ? east : south), grown = 1 + 0.5f / std::abs(reach);
            out.push_back(
                {from, std::nullopt, (wide ? reach : side / count) * grown, (wide ? side / count : reach) * grown});
        }
    return out;
}

}  // namespace emerald
