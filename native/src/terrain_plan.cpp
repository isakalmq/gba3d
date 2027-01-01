#include "terrain_plan.hpp"

#include <algorithm>
#include <cmath>
#include <set>
#include <utility>
#include <vector>

#include "terrain_far_corner.hpp"

namespace emerald {

namespace {

using Surface = TerrainTile::Surface;
using Foot = TerrainTile::Foot;
using Source = TerrainFacts::Source;
using ObjectGround = ObjectType::Ground;

constexpr std::pair<int, int> Sides[] = {{0, 1}, {0, -1}, {1, 0}, {-1, 0}};

/// An object or a ledge is modelled on the tile, so its artwork says nothing of the ground.
bool modelled(const TerrainFacts& f) { return f.object || f.ledge; }

/// Shallow water is one surface with the sea beside it. What stands in it (a crate, a rock)
/// stands in the water too, not on an island of its own.
bool shallow(const TerrainFacts& f) {
    return f.object == ObjectGround::Shallow || (f.shallow && !f.ledge && f.object != ObjectGround::Free);
}

class Classifier {
public:
    explicit Classifier(const TerrainMap& map) : map_(map) {
        carry_cliffs();
        plan_.tiles.resize(map.tiles.size());
        plan_.shore.resize(map.tiles.size());
    }

    TerrainPlan run() {
        each([&](int x, int y) { surface(x, y); });
        for (const auto& b : map_.boulders) settle(b);
        // Both read only what the passes before them settled, so the order of the tiles is
        // free and wetness cannot spread along a wall across a dry beach.
        drains();
        each([&](int x, int y) { wet_foot(x, y); });
        each([&](int x, int y) { shoulder(x, y); });
        each([&](int x, int y) { water_below(x, y); });
        banks();
        each([&](int x, int y) { shore(x, y); });
        if (!map_.ground_classes.empty()) ground();
        return std::move(plan_);
    }

private:
    TerrainMap map_;  // its own copy: carry_cliffs() fills in what bridges hide
    TerrainPlan plan_;
    std::vector<uint8_t> banked_;  // by tile: water in a cut bank (banks())
    std::vector<bool> drained_;   // level rock that no water stands on

    template <class F>
    void each(F f) const {
        for (int y = 0; y < map_.height; ++y)
            for (int x = 0; x < map_.width; ++x) f(x, y);
    }
    size_t index(int x, int y) const { return static_cast<size_t>(y) * map_.width + x; }
    bool inside(int x, int y) const { return x >= 0 && y >= 0 && x < map_.width && y < map_.height; }
    TerrainTile& tile(int x, int y) { return plan_.tiles[index(x, y)]; }
    const TerrainTile& at(int x, int y) const {
        static const TerrainTile none;
        return inside(x, y) ? plan_.tiles[index(x, y)] : none;
    }

    // -- what a bridge hides --

    static bool wall(const TerrainFacts& f) {
        return f.coast && f.blocked && !modelled(f) && f.role == SurfaceRole::Face;
    }

    /// A dock's planks cover the edge of the land it starts from, so the game says nothing of
    /// the cliff there. Where a coastal wall meets a bridge and carries on at its far side,
    /// facing the same way, it runs on underneath. Walls facing each other are the two banks
    /// the bridge crosses between, with water below.
    void carry_cliffs() {
        std::vector<std::pair<size_t, TerrainFacts>> carried;
        each([&](int x, int y) {
            if (!map_.at(x, y).under_bridge) return;
            for (auto [dx, dy] : {std::pair{0, 1}, {1, 0}}) {
                auto end = [&](int step) {
                    int n = step;
                    while (map_.at(x + n * dx, y + n * dy).under_bridge) n += step;
                    return std::pair{x + n * dx, y + n * dy};
                };
                const auto [ax, ay] = end(-1);
                const auto [bx, by] = end(1);
                const auto &a = map_.at(ax, ay), &b = map_.at(bx, by);
                if (!wall(a) || !wall(b) || a.height != b.height || a.coast != b.coast) continue;
                auto rises = [&](int side) {
                    return map_.at(ax + side * dy, ay + side * dx).height > a.height &&
                           map_.at(bx + side * dy, by + side * dx).height > b.height;
                };
                if (!rises(1) && !rises(-1)) continue;
                TerrainFacts under = a;
                under.coast_wet = false;
                std::fill(std::begin(under.ground), std::end(under.ground), -1);
                carried.emplace_back(index(x, y), under);
                return;
            }
        });
        for (const auto& [i, under] : carried) map_.tiles[i] = under;
    }

    // -- a tile by itself --

    /// What kind of ground a tile of the map has.
    Surface surface_of(int x, int y) const {
        const auto& f = map_.at(x, y);
        if (f.object == ObjectGround::Boulder) return Surface::Boulder;
        if (f.coast && f.blocked && !modelled(f) && !watered(f)) return Surface::Bank;
        if (f.sea_rock && !modelled(f)) return rock_in_sea(f);
        if (f.object == ObjectGround::Recess) return Surface::Recess;
        if (shallow(f) || f.water || watered(f)) return Surface::Water;
        return f.waterfall || rock_face(f) || unblocked_wall(x, y) ? Surface::Slope : Surface::Floor;
    }

    /// Whether what stands there is drawn in water.
    static bool watered(const TerrainFacts& f) { return f.object == ObjectGround::Water || f.under_bridge; }

    static Surface rock_in_sea(const TerrainFacts& f) {
        if (!f.blocked) return Surface::Landing;
        return role_of(f) == SurfaceRole::Ground ? Surface::Shelf : Surface::Outcrop;
    }

    /// Blocked ground no model stands on, or ground under one that the terrain may shape.
    bool rock_face(const TerrainFacts& f) const {
        if (f.object == ObjectGround::Free && f.role != SurfaceRole::Lip) return true;
        return (f.object == ObjectGround::Free || (f.blocked && !modelled(f))) && !plateau(f);
    }

    void surface(int x, int y) {
        const auto& f = map_.at(x, y);
        if (f.source == Source::Absent) return;
        auto& t = tile(x, y);
        t.height = f.under_bridge.value_or(f.height);
        t.style = f.style;
        t.top = f.top;
        if (f.source == Source::Border) {
            t.surface = f.water ? Surface::Water : Surface::Floor;
            return;
        }
        t.surface = surface_of(x, y);
        if (t.surface == Surface::Bank) {
            t.foot = *f.coast;
            t.sand = f.coast_wet ? 0 : sand(f);
            t.meets = f.coast_wet ? Foot::Water : t.sand ? Foot::Ground : Foot::Stone;
        } else if (t.sea_rock()) {
            t.foot = *f.sea_rock;
            t.rock_edges = f.rock_edges;
        }

        // Only geometry that replaces ground pins the outline. Props occupy the terrain
        // without claiming its material.
        t.pinned = f.ledge || f.raised || t.surface == Surface::Recess;
        if (f.ledge) step(x, y);
        t.opening = f.opening;
        // A floor can be a cliff's lip. The other roles belong to rock.
        const bool rock = t.surface == Surface::Slope || t.surface == Surface::Bank;
        if (t.sea_rock() || (!t.pinned && (rock || (t.surface == Surface::Floor && f.role == SurfaceRole::Lip))))
            t.role = role_of(f);
    }

    /// Where the ground behind a ledge really is higher, its model is the whole step, from the edge
    /// of that ground down to what it drops to.
    void step(int x, int y) {
        const auto& f = map_.at(x, y);
        const auto& below = map_.at(x + f.drops_x, y + f.drops_y);
        auto& t = tile(x, y);
        if (t.surface != Surface::Floor || below.source != Source::Map || below.height >= f.height) return;
        t.step = true, t.foot = below.height;
    }

    /// The front of a cliff that the game forgot to block, over the cave on Route 112: rock like the
    /// rest of its row, though a tile people could stand on is a floor.
    bool unblocked_wall(int x, int y) const {
        const auto& f = map_.at(x, y);
        return !f.blocked && !modelled(f) && f.role == SurfaceRole::Face && map_.at(x, y - 1).height > f.height &&
               map_.at(x - 1, y).role == SurfaceRole::Face && map_.at(x + 1, y).role == SurfaceRole::Face;
    }

    /// Its part in a cliff. One nobody has named has none.
    static SurfaceRole role_of(const TerrainFacts& f) {
        return f.role == SurfaceRole::Unknown ? SurfaceRole::Ground : f.role;
    }

    /// Blocked ground that the game draws like the ground people walk on, on top of a cliff they
    /// can't climb. It is as level as theirs, a lawn also at its lip. Bare rock rounds off at the
    /// lip instead, so that the elevated view shows who stands behind it.
    bool plateau(const TerrainFacts& f) const {
        const bool lip = f.role == SurfaceRole::Lip;
        return (f.role == SurfaceRole::Ground || lip) &&
               std::all_of(std::begin(f.ground), std::end(f.ground), [&](int c) {
                   return ground_class(c) && !ground_class(c)->fill_last &&
                          !(lip && map_.ground_looks[static_cast<size_t>(c)].stone);
               });
    }

    const GroundClass* ground_class(int c) const {
        return c < 0 ? nullptr : &map_.ground_classes[static_cast<size_t>(c)];
    }

    /// The quarters whose artwork shows sand.
    uint8_t sand(const TerrainFacts& f) const {
        uint8_t quarters = 0;
        for (int q = 0; q < 4; ++q)
            if (ground_class(f.ground[q]) && map_.ground_looks[static_cast<size_t>(f.ground[q])].sand > 0)
                quarters |= 1 << q;
        return quarters;
    }

    // -- a tile among its neighbours --

    /// A peak is drawn on its supporting floor. Height roles can place the blocked footprint
    /// inside a wall. Use the edge-sharing floors when they agree, keeping the solved height
    /// if two shelves meet here.
    void settle(const TerrainMap::Boulder& b) {
        std::optional<float> low, high;
        for (int j = -1; j <= b.height; ++j)
            for (int i = -1; i <= b.width; ++i) {
                if ((i < 0 || i == b.width) && (j < 0 || j == b.height)) continue;
                const auto& t = at(b.x + i, b.y + j);
                if (!t.walkable() || t.pinned) continue;
                low = std::min(low.value_or(t.height), t.height);
                high = std::max(high.value_or(t.height), t.height);
            }
        for (int j = 0; j < b.height; ++j)
            for (int i = 0; i < b.width; ++i) {
                if (at(b.x + i, b.y + j).surface != Surface::Boulder) continue;
                auto& t = tile(b.x + i, b.y + j);
                t.rock_edges = (i == 0 ? RockEdgeW : RockEdgeE) | (j == 0 ? RockEdgeN : RockEdgeS);
                if (low && low == high) t.height = *low;
            }
    }

    /// Level bare rock, which water beside it would cover.
    static bool level_rock(const TerrainTile& t) {
        return t.surface == Surface::Bank && t.meets == Foot::Stone && t.height == t.foot;
    }

    /// Which level rock the water runs off: a shelf that ends at a drop anywhere (the rock beside the edge of
    /// a waterfall) stays dry as far as it goes, up to the foot of a wall.
    void drains() {
        drained_.assign(plan_.tiles.size(), false);
        std::vector<std::pair<int, int>> shelf;
        auto foot_of_wall = [&](int x, int y) {
            return any_around(
                x, y, [&](const TerrainTile& n) { return !n.is_water() && !n.sea_rock() && n.height > at(x, y).foot; });
        };
        auto drain = [&](int x, int y) {
            if (!drained_[index(x, y)]) drained_[index(x, y)] = true, shelf.push_back({x, y});
        };
        each([&](int x, int y) {
            if (level_rock(at(x, y)) && runs_off(x, y, at(x, y).foot)) drain(x, y);
        });
        while (!shelf.empty()) {
            const auto [x, y] = shelf.back();
            shelf.pop_back();
            for (auto [dx, dy] : Sides)
                if (const auto& n = at(x + dx, y + dy);
                    level_rock(n) && n.foot == at(x, y).foot && !foot_of_wall(x + dx, y + dy))
                    drain(x + dx, y + dy);
        }
    }

    /// Bare stone also meets water next to it, open or beneath a separate outcrop.
    void wet_foot(int x, int y) {
        const auto& t = at(x, y);
        if (!level_rock(t) || drained_[index(x, y)]) return;
        for (auto [dx, dy] : Sides) {
            const auto& n = at(x + dx, y + dy);
            if ((n.surface == Surface::Water && n.height == t.foot) || (n.sea_rock() && n.foot == t.foot)) {
                tile(x, y).meets = Foot::WetStone;
                return;
            }
        }
    }

    /// The ground carries on over the water beside it: a rounded corner draws back and shows it.
    void water_below(int x, int y) {
        auto& t = tile(x, y);
        if (t.is_water() || t.surface == Surface::None || t.surface == Surface::Landing || drained_[index(x, y)])
            return;
        const float ground = t.ground_level();
        std::optional<float> level;
        any_around(x, y, [&](const TerrainTile& n) {
            if (n.is_water() && n.height <= ground) level = std::max(level.value_or(n.height), n.height);
            return false;
        });
        if (level && !runs_off(x, y, *level)) t.water = level;
    }

    /// Whether the ground falls away beside a tile, so that water at `level` on it would run out there.
    bool runs_off(int x, int y, float level) const {
        return any_around(x, y, [&](const TerrainTile& n) {
            return !n.is_water() && n.surface != Surface::None && n.ground_level() < level;
        });
    }

    /// Two perpendicular banks can share a raised corner diagonally opposite a water tile.
    /// Continue their shoulder into that corner.
    void shoulder(int x, int y) {
        const auto& t = at(x, y);
        if (t.surface != Surface::Water || map_.at(x, y).blocked) return;
        auto wet = [&](const TerrainTile& n) { return n.surface == Surface::Bank && n.standing_water() == t.height; };
        for (auto [dx, dy] : {std::pair{1, 1}, {1, -1}, {-1, 1}, {-1, -1}}) {
            const auto &a = at(x + dx, y), &b = at(x, y + dy), &land = at(x + dx, y + dy);
            if (wet(a) && wet(b) && a.style == b.style && land.walkable() && land.height > t.height) {
                tile(x, y).surface = Surface::Shoulder;
                tile(x, y).style = a.style;
                return;
            }
        }
    }

    /// Whether `is` holds for one of the eight tiles around.
    template <class F>
    bool any_around(int x, int y, F is) const {
        for (int dy : {-1, 0, 1})
            for (int dx : {-1, 0, 1})
                if ((dx || dy) && is(at(x + dx, y + dy))) return true;
        return false;
    }

    void shore(int x, int y) {
        const auto& f = map_.at(x, y);
        if (f.source != Source::Map) return;
        const auto& t = at(x, y);
        auto& cell = plan_.shore[index(x, y)];
        // A boulder is drawn on the floor beside it, also where its metatile stands in the shallows.
        cell.shallow = shallow(f) && t.surface != Surface::Boulder;
        cell.banked = banked_[index(x, y)] != 0;
        tile(x, y).cut_bank = cell.banked && t.is_water();
        if (t.surface == Surface::Bank) cell.surface = t.waterline() ? ShoreSurface::Outcrop : rock_bank(t.sand);
        else if (t.sea_rock()) cell.surface = ShoreSurface::Outcrop;
        // A bridge over water the game has there keeps that water's look.
        else if (cell.shallow || f.object == ObjectGround::Water || (f.under_bridge && !f.water))
            cell.surface = ShoreSurface::Water;
        else if (t.is_water()) cell.surface = f.water ? ShoreSurface::Default : ShoreSurface::Water;
        else if (t.surface == Surface::Slope && !modelled(f) && steep(x, y)) cell.surface = ShoreSurface::Cliff;
        else if (drawn_as_water(f)) cell.surface = ShoreSurface::Edge;
        else if (t.surface == Surface::Slope && !modelled(f) && f.blocked && below_a_rise(x, y))
            cell.surface = ShoreSurface::Cliff;
        // So is the lip of a cliff whose face the game doesn't draw.
        else if (t.surface == Surface::Floor && t.role == SurfaceRole::Lip && above_water(x, y))
            cell.surface = ShoreSurface::Cliff;
        if (cell.surface != ShoreSurface::Cliff) return;
        uint8_t sides = 0;
        bool coast = false;   // only the border's sea beyond the map's edge makes none
        auto side = [&](int dx, int dy, uint8_t edge) {
            if (!at(x + dx, y + dy).is_water()) return;
            sides |= edge;
            coast |= map_.at(x + dx, y + dy).source == Source::Map;
        };
        side(0, -1, RockEdgeN), side(1, 0, RockEdgeE), side(0, 1, RockEdgeS), side(-1, 0, RockEdgeW);
        if (coast) tile(x, y).sheer = sides;
    }

    // Which water lies in a cut bank. Most of it says so itself, but where a rock or a building
    // stands at the water the metatile draws that instead, and at the land's outer corners it is
    // the open water's: there the bank carries on between the stretches it joins.
    void banks() {
        banked_.assign(map_.tiles.size(), 0);
        auto wet = [](const TerrainFacts& f) { return f.water || f.object == ObjectGround::Water; };
        auto water = [&](int x, int y) { return inside(x, y) && wet(map_.at(x, y)); };
        auto land = [&](int x, int y) {
            const auto& f = map_.at(x, y);
            return f.source == Source::Map && !wet(f);
        };
        each([&](int x, int y) {
            const auto &f = map_.at(x, y), &south = map_.at(x, y + 1);
            banked_[index(x, y)] = wet(f) && (f.cut_bank || (south.bank_lip && !wet(south)));
        });
        auto open = [&](int x, int y) {
            if (!water(x, y) || banked_[index(x, y)]) return false;
            const auto& f = map_.at(x, y);
            bool shore = false, hidden = f.object.has_value();
            for (auto [dx, dy] : Sides)
                if (land(x + dx, y + dy)) shore = true, hidden = hidden || map_.at(x + dx, y + dy).object.has_value();
            if (shore) return hidden;
            for (int dx : {-1, 1})
                for (int dy : {-1, 1})
                    if (land(x + dx, y + dy)) return true;
            return false;
        };
        std::vector<uint8_t> seen(banked_.size(), 0);
        std::vector<size_t> filled;
        each([&](int x, int y) {
            if (seen[index(x, y)] || !open(x, y)) return;
            std::vector<std::pair<int, int>> gap{{x, y}};
            std::set<std::pair<int, int>> ends;
            seen[index(x, y)] = 1;
            for (size_t i = 0; i < gap.size(); ++i)
                for (auto [dx, dy] : Sides) {
                    const int nx = gap[i].first + dx, ny = gap[i].second + dy;
                    if (!water(nx, ny)) continue;
                    if (banked_[index(nx, ny)]) ends.insert({nx, ny});
                    else if (!seen[index(nx, ny)] && open(nx, ny)) seen[index(nx, ny)] = 1, gap.push_back({nx, ny});
                }
            if (ends.size() < 2) return;
            for (auto [gx, gy] : gap) filled.push_back(index(gx, gy));
        });
        for (size_t i : filled) banked_[i] = 1;
    }

    bool above_water(int x, int y) const {
        return std::any_of(std::begin(Sides), std::end(Sides), [&](auto side) {
            const auto& n = at(x + side.first, y + side.second);
            return n.surface == Surface::Water && n.height < at(x, y).height;
        });
    }

    bool drawn_as_water(const TerrainFacts& f) const {
        return std::all_of(std::begin(f.ground), std::end(f.ground), [&](int c) {
            const auto* g = ground_class(c);
            return g && g->fill_last;
        });
    }

    /// A blocked beach can use the cliff style too. Require a real drop across the face before
    /// narrowing its shallow water.
    bool steep(int x, int y) const {
        for (auto [dx, dy] : Sides) {
            const auto &low = map_.at(x + dx, y + dy), &high = map_.at(x - dx, y - dy);
            if (low.source == Source::Map && high.source == Source::Map && low.water &&
                std::max(map_.at(x, y).height, high.height) >= low.height + HalfStep)
                return true;
        }
        return false;
    }

    /// Rock rising from the water's level toward higher ground (the foot of a mound, a corner)
    /// keeps its bank at the tile edge too: it isn't a beach.
    bool below_a_rise(int x, int y) const {
        for (int dy = -1; dy <= 1; ++dy)
            for (int dx = -1; dx <= 1; ++dx) {
                const auto& n = map_.at(x + dx, y + dy);
                if (n.source == Source::Map && n.height >= map_.at(x, y).height + HalfStep) return true;
            }
        return false;
    }

    // -- the ground's material --

    void ground();
};

/// The level of every quarter's ground, in half-steps. Filling in ground must respect the same
/// boundaries as the offline fill (tools/heights/grounds.py).
std::vector<int> ground_levels(const TerrainMap& map, const std::vector<TerrainTile>& tiles) {
    std::vector<int> levels(4 * tiles.size());
    for (size_t i = 0; i < levels.size(); ++i) {
        size_t qw = 2 * static_cast<size_t>(map.width), x = i % qw / 2, y = i / qw / 2;
        levels[i] = static_cast<int>(std::lround(tiles[y * map.width + x].ground_level() / HalfStep));
    }
    return levels;
}

void Classifier::ground() {
    const int qw = 2 * map_.width, qh = 2 * map_.height;
    auto& classes = plan_.ground;
    auto quarter = [&](int x, int y, int q) -> int& {
        return classes[static_cast<size_t>(2 * y + q / 2) * qw + 2 * x + q % 2];
    };
    classes.resize(static_cast<size_t>(qw) * qh);
    each([&](int x, int y) {
        for (int q = 0; q < 4; ++q) quarter(x, y, q) = map_.at(x, y).ground[q];
    });
    fill_ground(classes, qw, qh, map_.ground_classes, ground_levels(map_, plan_.tiles));

    each([&](int x, int y) {
        auto& t = tile(x, y);
        // At a dry foot, sample the material of the adjoining level ground on both sides of
        // the seam. The upper slope stays stone. So does a step's foot: its rock comes down
        // halfway across the tile, and what shows below it is the low ground.
        const bool dry_foot = t.surface == Surface::Bank && !t.waterline() && t.height == t.foot;
        if (dry_foot || t.step)
            for (int q = 0; q < 4; ++q)
                for (int flip : {1, 2}) {
                    int across = (flip == 1 ? q % 2 : q / 2) ? 1 : -1;
                    int nx = x + (flip == 1 ? across : 0), ny = y + (flip == 2 ? across : 0);
                    const auto& land = at(nx, ny);
                    if (land.surface != Surface::Floor || land.step || land.height != t.foot) continue;
                    int c = quarter(nx, ny, q ^ flip);
                    if (!ground_class(c) || ground_class(c)->fill_last) continue;
                    quarter(x, y, q) = c;
                    if (dry_foot) t.meets = Foot::Ground;
                    break;
                }
        // The ground on top reaches out over a far corner.
        if (const auto far = far_corner([&](int i, int j) -> const TerrainTile& { return at(i, j); }, x, y); far.side)
            for (int q = 0; q < 4; ++q) quarter(x, y, q) = quarter(x - far.side, y, (q & 2) | (far.side > 0 ? 1 : 0));
        // Only a solid stone floor overrides the tile's ground shader.
        t.stone_ground = !t.waterline();
        for (int q = 0; q < 4; ++q) {
            int c = quarter(x, y, q);
            t.stone_ground &= c >= 0 && map_.ground_looks[static_cast<size_t>(c)].stone;
        }
    });
}

}  // namespace

const TerrainFacts& TerrainMap::at(int x, int y) const {
    static const TerrainFacts absent;
    if (x < 0 || y < 0 || x >= width || y >= height) return absent;
    return tiles[static_cast<size_t>(y) * width + x];
}

TerrainPlan classify_terrain(const TerrainMap& map) { return Classifier(map).run(); }

std::vector<int> shore_ground(const TerrainMap& map, const TerrainPlan& plan) {
    std::vector<int> land = plan.ground;
    const size_t qw = 2 * static_cast<size_t>(map.width);
    bool any = false;
    // The water shader samples beyond the beach, even under a neighbouring outcrop. Only
    // exposed ground can supply the colour there: the terrain mesh draws the rock itself.
    for (size_t i = 0; i < land.size(); ++i) {
        const auto& t = plan.tiles[i / qw / 2 * map.width + i % qw / 2];
        if (t.bare() || (land[i] >= 0 && map.ground_classes[static_cast<size_t>(land[i])].fill_last)) land[i] = -1;
        any = any || land[i] >= 0;
    }
    if (!any) return {};
    fill_ground(land, 2 * map.width, 2 * map.height, map.ground_classes, ground_levels(map, plan.tiles));
    return land;
}

std::optional<float> water_plane(const TerrainTile& t) {
    if (t.is_water()) return t.height;
    if (t.surface == Surface::Landing) return std::nullopt;
    return t.water ? t.water : t.waterline();
}

}  // namespace emerald
