#include "objects.hpp"

#include <algorithm>
#include <cmath>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <unordered_set>

#include "nlohmann/json.hpp"
#include "tiles.hpp"

namespace emerald {

namespace {
using Json = nlohmann::json;

ObjectModel parse_model(const std::string& type, const Json& m) {
    ObjectModel out;
    if (auto p = m.find("props"); p != m.end())
        for (const auto& v : *p) out.props.push_back(v.get<std::string>());
    out.scene = m.value("scene", "");
    if (out.props.empty() == out.scene.empty())
        throw std::runtime_error("object type " + type + ": a model has props or a scene");
    if (auto a = m.find("at"); a != m.end()) out.at_x = a->at(0).get<float>(), out.at_z = a->at(1).get<float>();
    if (auto g = m.find("ground"); g != m.end()) out.ground_cell = std::pair{g->at(0).get<int>(), g->at(1).get<int>()};
    out.scale = m.value("scale", 1.f);
    out.scale_jitter = m.value("scale_jitter", 0.f);
    out.height_jitter = m.value("height_jitter", 0.f);
    if (out.height_jitter < 0 || out.height_jitter >= 2)
        throw std::runtime_error("object type " + type + ": height_jitter must keep the vertical scale positive");
    out.nudge = m.value("nudge", 0.f);
    std::string turn = m.value("turn", "none");
    if (turn != "none" && turn != "random")
        throw std::runtime_error("object type " + type + ": turn is none or random");
    out.random_turn = turn == "random";
    out.flat = m.value("flat", false);
    out.sways_from = m.value("sways_from", 0.f);
    out.connected = m.value("connected", false);
    if (out.connected && (out.props.empty() || out.random_turn || out.nudge || out.scale_jitter || out.height_jitter ||
                          out.scale != 1 || out.at_x != 0.5f || out.at_z != 0.5f))
        throw std::runtime_error("object type " + type + ": connected props must stay centred and tile-sized");
    out.across = m.value("across", "");
    if (!out.across.empty() && !out.connected)
        throw std::runtime_error("object type " + type + ": only a connected kit lays a mesh across its run");
    out.turned = m.value("turned", true);
    if (auto c = m.find("cable"); c != m.end()) {
        const auto& at = c->at("at");
        out.cable = {at.at(0).get<float>(), at.at(1).get<float>(), at.at(2).get<float>(), c->at("mesh")};
    }
    out.carries = m.value("carries", "");
    if (!out.carries.empty() && out.across.empty())
        throw std::runtime_error("object type " + type + ": only a tile of an across mesh carries a prop");
    out.waterline = m.value("waterline", "");
    if (!out.waterline.empty() && out.across.empty())
        throw std::runtime_error("object type " + type + ": a waterline mesh goes with an across mesh");
    out.across_low = m.value("across_low", "");
    out.low_clearance = m.value("low_clearance", 0.f);
    if (!out.across_low.empty() && out.across.empty())
        throw std::runtime_error("object type " + type + ": a low across mesh goes with an across mesh");
    return out;
}

Sway parse_sway(const Json& s) {
    Sway out;
    out.frames = s.at("frames").get<int>();
    for (const auto& step : s.at("steps")) out.steps.emplace_back(step.at(0).get<float>(), step.at(1).get<float>());
    if (auto runs = s.find("runs"); runs != s.end())
        for (const auto& first : *runs) out.runs.push_back(std::stoi(first.get<std::string>(), nullptr, 16));
    out.variants = s.value("variants", 1);
    if (out.frames < 1 || out.variants < 1 || out.steps.empty() || out.steps.size() > Sway::MaxSteps)
        throw std::runtime_error("a sway has 1 to 32 steps, of a frame or more each");
    return out;
}

Buoyancy parse_buoyancy(const std::string& type, const Json& b) {
    Buoyancy out;
    for (const auto& at : b.at("logs")) out.logs.push_back(at.get<float>());
    out.girth = b.at("girth").get<float>();
    out.sink = b.at("sink").get<float>();
    out.tilt = b.value("tilt", 0.f);
    out.bob = b.value("bob", out.bob);
    out.damping = b.value("damping", out.damping);
    // the client steps it 60 times a second: a faster bob would never settle
    if (out.logs.empty() || out.girth <= 0 || out.bob <= 0 || out.bob > 4 || out.damping < 0 || out.damping > 1)
        throw std::runtime_error("object type " + type +
                                 ": buoyancy needs logs with a girth, a bob up to 4 and a damping from 0 to 1");
    return out;
}

/// "1dc|1e4", "?048", ".": a pattern cell.
ObjectMap::Pattern::Cell parse_cell(std::string s) {
    ObjectMap::Pattern::Cell c;
    if (s == ".") {
        c.required = false;
        return c;
    }
    if (!s.empty() && s[0] == '?') c.required = false, s.erase(0, 1);
    std::stringstream in(s);
    for (std::string id; std::getline(in, id, '|');) c.ids.push_back(std::stoi(id, nullptr, 16));
    return c;
}
}  // namespace

int Sway::later(int metatile) const {
    for (int first : runs)
        if (metatile >= first && metatile < first + variants) return metatile - first;
    return 0;
}

std::pair<int, int> ObjectModel::ground(int width, int height) const {
    if (ground_cell) return *ground_cell;
    return {std::clamp(static_cast<int>(at_x), 0, width - 1), height - 1};
}

ObjectMap ObjectMap::parse(std::string_view types_json, std::string_view game_json, int metatiles_in_primary) {
    ObjectMap out;
    std::unordered_set<std::string> terrain_fragments;
    out.metatiles_in_primary_ = metatiles_in_primary;
    auto types = Json::parse(types_json.begin(), types_json.end());
    for (const auto& [name, t] : types.at("types").items()) {
        ObjectType ty;
        ty.name = name;
        ty.label = t.value("label", name);
        std::string ground = t.value("ground", "level");
        if (ground != "level" && ground != "free" && ground != "water" && ground != "shallow" && ground != "bridge" &&
            ground != "boulder" && ground != "recess" && ground != "overpass" && ground != "cliff")
            throw std::runtime_error(
                "object type " + name +
                ": ground is level, free, water, shallow, bridge, boulder, recess, overpass or cliff");
        if (ground == "free") ty.ground = ObjectType::Ground::Free;
        if (ground == "recess") ty.ground = ObjectType::Ground::Recess;
        if (ground == "water") ty.ground = ObjectType::Ground::Water;
        if (ground == "shallow") ty.ground = ObjectType::Ground::Shallow;
        if (ground == "bridge") ty.ground = ObjectType::Ground::Bridge;
        if (ground == "overpass") ty.ground = ObjectType::Ground::Overpass;
        if (ground == "cliff") ty.ground = ObjectType::Ground::Cliff;
        if (ground == "boulder") ty.ground = ObjectType::Ground::Boulder;
        ty.canopy = t.value("canopy", false);
        ty.wet = t.value("wet", false);
        const std::string opening = t.value("opening", "");
        if (opening == "niche") ty.opening = Opening::Niche;
        if (opening == "burrow") ty.opening = Opening::Burrow;
        if ((ty.ground == ObjectType::Ground::Cliff) != (ty.opening != Opening::None) ||
            (!opening.empty() && ty.opening == Opening::None))
            throw std::runtime_error("object type " + name + ": in a cliff there is an opening, a niche or a burrow");
        std::string frag = t.value("fragments", "crate");
        if (frag != "crate" && frag != "hide" && frag != "terrain")
            throw std::runtime_error("object type " + name + ": fragments is crate, hide or terrain");
        if (frag == "terrain") terrain_fragments.insert(name);
        ty.hide_fragments = frag == "hide";
        ty.stand_height = t.value("stand_height", 0.f);
        ty.risers = t.value("risers", std::vector<float>{});
        if (auto m = t.find("model"); m != t.end()) ty.model = parse_model(name, *m);
        ty.scatters = t.value("scatters", false);
        if (ty.scatters && (!ty.model || ty.model->props.size() != 1))
            throw std::runtime_error("object type " + name + ": what scatters is one prop");
        if (auto b = t.find("buoyancy"); b != t.end()) {
            ty.buoyancy = parse_buoyancy(name, *b);
            if (ty.ground != ObjectType::Ground::Water || !ty.model || ty.model->props.size() != 1)
                throw std::runtime_error("object type " + name + ": what floats is one prop on water");
        }
        const bool overpass = ty.ground == ObjectType::Ground::Overpass;
        ty.deck = t.value("deck", overpass && ty.model && ty.model->connected);
        ty.objects_under = t.value("objects_under", false);
        if ((ty.deck || ty.objects_under) && !overpass)
            throw std::runtime_error("object type " + name + ": only an overpass has a deck and objects under it");
        ty.identified = t.value("identified", true);
        ty.drawn = t.value("drawn", true);
        ty.joins = t.value("joins", "");
        out.types_.emplace(name, std::move(ty));
    }
    auto known = [&](const std::string& type, const std::string& where) {
        if (!out.types_.contains(type)) throw std::runtime_error(where + ": unknown object type " + type);
    };

    auto game = Json::parse(game_json.begin(), game_json.end());
    for (const auto& p : game.at("patterns")) {
        Pattern pat;
        pat.type = p.at("type").get<std::string>();
        known(pat.type, "pattern");
        pat.primary = p.value("primary", "");
        pat.secondary = p.value("secondary", "");
        pat.mirrored = p.value("mirrored", false);
        pat.piece = p.value("piece", "");
        if (const auto& model = out.types_.at(pat.type).model;
            !pat.piece.empty() && (!model || model->props.empty() || (model->connected && model->across.empty())))
            throw std::runtime_error("pattern " + pat.type + ": a piece is a mesh of the type's props");
        for (const auto& row : p.at("rows")) {
            std::stringstream in(row.get<std::string>());
            int w = 0;
            for (std::string cell; in >> cell; w++) pat.cells.push_back(parse_cell(cell));
            if (pat.height++ == 0) pat.width = w;
            else if (w != pat.width) throw std::runtime_error("pattern " + pat.type + ": rows of different widths");
        }
        // false for what lies under another object's own metatiles: a lone one is still that object's
        const bool names_parts = p.value("part", true);
        bool any_required = false;
        for (const auto& c : pat.cells) {
            any_required |= c.required;
            for (int id : c.ids) {
                const std::string& ts = id < metatiles_in_primary ? pat.primary : pat.secondary;
                if (ts.empty())
                    throw std::runtime_error("pattern " + pat.type + ": name the tileset of its metatile ids");
                if (names_parts && !terrain_fragments.contains(pat.type)) out.parts_[ts].try_emplace(id, pat.type);
            }
        }
        if (!any_required || pat.width == 0) throw std::runtime_error("pattern " + pat.type + ": no metatile it needs");
        out.patterns_.push_back(std::move(pat));
    }
    if (auto tiles = game.find("tiles"); tiles != game.end())
        for (const auto& [ts, ids] : tiles->items())
            for (const auto& [id, type] : ids.items()) {
                known(type.get<std::string>(), ts + " " + id);
                out.tiles_[ts][std::stoi(id, nullptr, 16)] = type.get<std::string>();
            }
    if (auto empty = game.find("empty"); empty != game.end())
        for (const auto& [ts, ids] : empty->items())
            for (const auto& id : ids) {
                int mt = std::stoi(id.get<std::string>(), nullptr, 16);
                if (out.tiles_[ts].contains(mt))
                    throw std::runtime_error(ts + " " + id.get<std::string>() +
                                             ": an empty metatile can't be an object tile");
                out.empty_[ts][mt] = "";
            }
    if (auto cables = game.find("cables"); cables != game.end())
        for (const auto& [ts, ids] : cables->items())
            for (const auto& id : ids) out.cables_[ts][std::stoi(id.get<std::string>(), nullptr, 16)] = "";
    if (auto limits = game.find("connection_limits"); limits != game.end())
        for (const auto& [ts, ids] : limits->items())
            for (const auto& [id, value] : ids.items()) {
                int mt = std::stoi(id, nullptr, 16);
                auto sides = value.get<std::string>();
                if (!out.tiles_[ts].contains(mt) || sides.find_first_not_of("ENWS") != std::string::npos)
                    throw std::runtime_error("invalid connection limits for " + ts + " " + id);
                out.connection_limits_[ts][mt] = sides;
            }
    if (auto sways = game.find("sways"); sways != game.end())
        for (const auto& s : *sways)
            for (const auto& type : s.at("types")) {
                known(type.get<std::string>(), "sways");
                out.types_.at(type.get<std::string>()).sway = parse_sway(s);
            }
    if (auto ov = game.find("overrides"); ov != game.end())
        for (const auto& o : *ov) {
            Override r;
            r.map = o.at("map").get<std::string>();
            if (auto a = o.find("at"); a != o.end()) r.at = std::pair{a->at(0).get<int>(), a->at(1).get<int>()};
            r.type = o.value("type", "");
            r.use = o.at("use").get<std::string>();
            if (!r.type.empty()) known(r.type, "override at " + r.map);
            known(r.use, "override at " + r.map);
            out.overrides_.push_back(std::move(r));
        }
    return out;
}

const ObjectType* ObjectMap::type(const std::string& name) const {
    auto it = types_.find(name);
    return it == types_.end() ? nullptr : &it->second;
}

const std::string* ObjectMap::lookup(const std::unordered_map<std::string, std::unordered_map<int, std::string>>& table,
                                     const MapGrid& g, int mt) const {
    if (!g.data) return nullptr;
    auto name = g.data->tileset_names.find(mt < metatiles_in_primary_ ? g.primary_tileset : g.secondary_tileset);
    if (name == g.data->tileset_names.end()) return nullptr;
    auto ts = table.find(name->second);
    if (ts == table.end()) return nullptr;
    auto it = ts->second.find(mt);
    return it == ts->second.end() ? nullptr : &it->second;
}

const std::string* ObjectMap::part(const MapGrid& g, int bx, int by) const {
    int mt = g.drawn_metatile(bx, by);
    if (const std::string* t = lookup(parts_, g, mt)) return t;
    return lookup(tiles_, g, mt);
}

const std::string& ObjectMap::overridden(const std::string& map, int x, int y, const std::string& type) const {
    for (const auto& o : overrides_)
        if (o.map == map && (!o.at || *o.at == std::pair{x, y}) && (o.type.empty() || o.type == type)) return o.use;
    return type;
}

std::vector<ObjectInstance> ObjectMap::find(const MapGrid& g, const std::string& map, int margin) const {
    std::vector<ObjectInstance> out;
    if (!g.data) return out;
    const std::string primary = g.data->tileset_name(g.primary_tileset);
    const std::string secondary = g.data->tileset_name(g.secondary_tileset);
    const int O = g.offset;
    const int x0 = -margin, y0 = -margin, w = g.width + 2 * margin, h = g.height + 2 * margin;
    std::vector<bool> covered(static_cast<size_t>(w) * h);
    auto cover = [&](int bx, int by) { covered[static_cast<size_t>(by - y0) * w + (bx - x0)] = true; };

    for (const auto& p : patterns_) {
        if ((!p.primary.empty() && p.primary != primary) || (!p.secondary.empty() && p.secondary != secondary))
            continue;
        const auto& model = types_.at(p.type).model;
        const bool connected = model && model->connected;
        for (int by = y0; by + p.height <= y0 + h; by++)
            for (int bx = x0; bx + p.width <= x0 + w; bx++) {
                bool match = true;
                for (int j = 0; j < p.height && match; j++)
                    for (int i = 0; i < p.width && match; i++) {
                        const auto& c = p.at(i, j);
                        if (!c.required) continue;
                        int mt = g.drawn_metatile(bx + i, by + j);
                        match = std::find(c.ids.begin(), c.ids.end(), mt) != c.ids.end();
                    }
                if (!match) continue;
                // A connected kit needs one piece per cell, even where another
                // pattern (e.g. a roof above a hedge) covers the same tiles.
                if (!connected)
                    out.push_back({p.type, bx - O, by - O, p.width, p.height, p.mirrored, false, p.type, 0, p.piece});
                for (int j = 0; j < p.height; j++)
                    for (int i = 0; i < p.width; i++) {
                        if (connected)
                            out.push_back({p.type, bx + i - O, by + j - O, 1, 1, false, false, p.type, 0, p.piece});
                        cover(bx + i, by + j);
                    }
            }
    }
    for (int by = y0; by < y0 + h; by++)
        for (int bx = x0; bx < x0 + w; bx++) {
            if (covered[static_cast<size_t>(by - y0) * w + (bx - x0)] || g.collision(bx, by) == 0) continue;
            int mt = g.drawn_metatile(bx, by);
            if (lookup(empty_, g, mt)) continue;   // plain ground the game blocks: nothing stands there
            if (const std::string* t = lookup(tiles_, g, mt))
                out.push_back({*t, bx - O, by - O, 1, 1, false, false, *t});
            else if (const std::string* p = lookup(parts_, g, mt))
                out.push_back({*p, bx - O, by - O, 1, 1, false, true, *p});
        }
    auto [mw, mh] = g.map_bounds();
    for (auto& o : out)
        if (o.x >= 0 && o.y >= 0 && o.x < mw && o.y < mh) o.type = overridden(map, o.x, o.y, o.type);

    // Work on actual placements after overrides, so openings and unblocked tiles stay empty.
    // Test each seam once and update both ends, including in the border.
    struct Link {
        ObjectInstance* object;
        const std::string* limits;
        bool allows(char side) const { return !limits || limits->find(side) != std::string::npos; }
    };
    std::map<std::pair<int, int>, Link> links;
    for (auto& o : out) {
        const auto& model = types_.at(o.type).model;
        if (!model || !model->connected || o.fragment || o.width != 1 || o.height != 1) continue;
        int mt = g.drawn_metatile(o.x + O, o.y + O);
        links.emplace(std::pair{o.x, o.y}, Link{&o, lookup(connection_limits_, g, mt)});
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
    return out;
}

std::vector<CableSpan> ObjectMap::cables(const MapGrid& g, const std::vector<ObjectInstance>& objects) const {
    using Tile = std::pair<int, int>;
    std::vector<CableSpan> out;
    if (!g.data || cables_.empty()) return out;
    std::map<Tile, size_t> held;   // the tiles of what cables are fastened to
    for (size_t i = 0; i < objects.size(); i++) {
        const auto& o = objects[i];
        const ObjectType* t = type(o.type);
        if (!t || !t->model || !t->model->cable || o.fragment) continue;
        for (int y = 0; y < o.height; y++)
            for (int x = 0; x < o.width; x++) held.emplace(Tile{o.x + x, o.y + y}, i);
    }
    auto drawn = [&](Tile t) {
        const int bx = t.first + g.offset, by = t.second + g.offset;
        return g.defined(bx, by) && !held.contains(t) && lookup(cables_, g, g.metatile(bx, by));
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
