// What surface each tile of a map has (terrain_plan.hpp), on small hand-made maps: no ROM needed.
#include <functional>
#include <string>
#include <vector>

#include "support.hpp"
#include "terrain_plan.hpp"

using namespace emerald;

namespace {

using Surface = TerrainTile::Surface;
using Foot = TerrainTile::Foot;
using ObjectGround = ObjectType::Ground;

// the ground classes of these maps
enum : int { Grass, Sand, Slab, Sea };

/// A map from rows of tiles, all known to the game: '.' where people walk, '#' blocked ground,
/// '~' water, 'w' a coastal wall whose foot is at 0, 'W' one with water in its artwork, 'r' a
/// rock in a sea at 0 and 'R' its walkable top, 'B' a boulder's tile. Heights in world units.
TerrainMap map_of(const std::vector<std::string>& rows, const std::vector<std::string>& heights) {
    TerrainMap m;
    m.width = static_cast<int>(rows[0].size());
    m.height = static_cast<int>(rows.size());
    m.ground_classes = {{"grass", {}}, {"sand", {}}, {"slab", {}}, {"sea", {}, true}};
    m.ground_looks.resize(m.ground_classes.size());
    m.ground_looks[Sand].sand = 1;
    m.ground_looks[Slab].stone = true;
    for (int y = 0; y < m.height; ++y)
        for (int x = 0; x < m.width; ++x) {
            TerrainFacts f;
            const char k = rows[y][x];
            f.source = TerrainFacts::Source::Map;
            f.height = static_cast<float>(heights[y][x] - '0');
            f.blocked = k != '.' && k != '~' && k != 'R';
            f.water = k == '~';
            if (k == 'w' || k == 'W') f.coast = 0.f, f.coast_wet = k == 'W', f.role = SurfaceRole::Face;
            if (k == 'r' || k == 'R') f.sea_rock = 0.f, f.role = SurfaceRole::Face;
            if (k == 'B') f.object = ObjectGround::Boulder;
            for (int& g : f.ground) g = k == '~' ? Sea : Grass;
            m.tiles.push_back(f);
        }
    return m;
}

TerrainFacts& facts(TerrainMap& m, int x, int y) { return m.tiles[static_cast<size_t>(y) * m.width + x]; }

/// The one tile of a map with nothing around it.
struct Alone {
    TerrainTile tile;
    ShoreCell shore;
};
Alone alone(char kind, const std::function<void(TerrainFacts&)>& change = [](TerrainFacts&) {}) {
    auto m = map_of({std::string(1, kind)}, {"1"});
    change(m.tiles[0]);
    auto p = classify_terrain(m);
    return {p.tiles[0], p.shore[0]};
}

}  // namespace

TEST_SUITE("data") {
    TEST_CASE("a tile's surface follows from what the game has there") {
        CHECK(alone('.').tile.surface == Surface::Floor);
        CHECK(alone('#').tile.surface == Surface::Slope);
        CHECK(alone('~').tile.surface == Surface::Water);
        CHECK(alone('w').tile.surface == Surface::Bank);
        CHECK(alone('r').tile.surface == Surface::Outcrop);
        CHECK(alone('R').tile.surface == Surface::Landing);
        CHECK(alone('B').tile.surface == Surface::Boulder);
        CHECK(alone('r', [](auto& f) { f.role = SurfaceRole::Ground; }).tile.surface == Surface::Shelf);
        CHECK(alone('.', [](auto& f) { f.waterfall = true; }).tile.surface == Surface::Slope);
        CHECK(alone('.', [](auto& f) { f.shallow = true; }).tile.surface == Surface::Water);
        CHECK(alone('.', [](auto& f) { f.source = TerrainFacts::Source::Absent; }).tile.surface == Surface::None);
        // past the map there is only the border's sea, or ground for its trees
        CHECK(alone('#', [](auto& f) { f.source = TerrainFacts::Source::Border; }).tile.surface == Surface::Floor);
        CHECK(alone('~', [](auto& f) { f.source = TerrainFacts::Source::Border; }).tile.surface == Surface::Water);
    }

    TEST_CASE("the top of a cliff is as level as the ground people walk on") {
        const auto kind = [](SurfaceRole role, int ground_class, std::optional<ObjectGround> object = {}) {
            auto m = map_of({"#"}, {"1"});
            m.ground_classes = {{"ground.ash", {}}, {"water", {}}, {"rock", {}}};
            m.ground_classes[1].fill_last = true;
            m.ground_looks.resize(3);
            m.ground_looks[2].stone = true;
            m.tiles[0].role = role;
            m.tiles[0].object = object;
            std::fill(std::begin(m.tiles[0].ground), std::end(m.tiles[0].ground), ground_class);
            return classify_terrain(m).tiles[0].surface;
        };
        CHECK(kind(SurfaceRole::Ground, 0) == Surface::Floor);
        CHECK(kind(SurfaceRole::Ground, 2) == Surface::Floor);
        // a lawn is level up to its lip, and bare rock rounds off there
        CHECK(kind(SurfaceRole::Lip, 0) == Surface::Floor);
        CHECK(kind(SurfaceRole::Lip, 2) == Surface::Slope);
        CHECK(kind(SurfaceRole::Lip, 1) == Surface::Slope);
        // a tree on it changes nothing, but elsewhere the ground under trees may slope
        CHECK(kind(SurfaceRole::Lip, 0, ObjectGround::Free) == Surface::Floor);
        CHECK(kind(SurfaceRole::Lip, 2, ObjectGround::Free) == Surface::Slope);
        CHECK(kind(SurfaceRole::Ground, 0, ObjectGround::Free) == Surface::Slope);
        // the cliff's own tiles slope, and so does what nobody has named or what shows no ground
        for (auto role : {SurfaceRole::Face, SurfaceRole::Corner, SurfaceRole::Unknown})
            CHECK(kind(role, 0) == Surface::Slope);
        CHECK(kind(SurfaceRole::Ground, -1) == Surface::Slope);
        CHECK(kind(SurfaceRole::Ground, 1) == Surface::Slope);
    }

    TEST_CASE("an object decides the ground it stands on") {
        auto with = [](char kind, ObjectGround ground) {
            return alone(kind, [&](auto& f) { f.object = ground; }).tile;
        };
        CHECK(with('#', ObjectGround::Level).surface == Surface::Floor);
        CHECK(with('#', ObjectGround::Free).surface == Surface::Slope);
        CHECK(with('#', ObjectGround::Water).surface == Surface::Water);
        CHECK(with('#', ObjectGround::Shallow).surface == Surface::Water);
        CHECK(with('#', ObjectGround::Recess).surface == Surface::Recess);
        // what is built on a coastal wall or a sea rock replaces it
        CHECK(with('w', ObjectGround::Level).surface == Surface::Floor);
        CHECK(with('r', ObjectGround::Level).surface == Surface::Floor);
        // openings and what people climb must meet their exact outline; a sign needn't
        CHECK(with('#', ObjectGround::Recess).pinned);
        CHECK_FALSE(with('#', ObjectGround::Level).pinned);
        CHECK(alone('.', [](auto& f) { f.ledge = true; }).tile.pinned);
        CHECK(alone('.', [](auto& f) {
                  f.object = ObjectGround::Level;
                  f.raised = true;
              }).tile.pinned);
        // a bridge shows the water under it, not its own planks' height
        auto bridge = alone('.', [](auto& f) {
            f.object = ObjectGround::Bridge;
            f.under_bridge = 0.f;
        });
        CHECK(bridge.tile.surface == Surface::Water);
        CHECK(bridge.tile.height == 0);
        CHECK(bridge.shore.surface == ShoreSurface::Water);
    }

    TEST_CASE("a cliff that meets a bridge on both sides runs on under it") {
        // the sea to the west, the land a step up to the east, and a dock two tiles wide
        // (row 2 and 3) that starts on the land's edge
        auto coast = [](const std::vector<std::string>& rows, const std::vector<std::string>& heights) {
            auto m = map_of(rows, heights);
            for (int y : {1, 2})
                for (int x : {0, 1}) {
                    auto& f = facts(m, x, y);
                    f.object = ObjectGround::Bridge;
                    f.under_bridge = 0.f;
                }
            return m;
        };
        const std::vector<std::string> rows{"~w.", "...", "...", "~w."}, heights{"001", "111", "111", "001"};
        auto m = coast(rows, heights);
        facts(m, 1, 0).style = facts(m, 1, 3).style = 2;
        auto p = classify_terrain(m);
        for (int y : {1, 2}) {
            const auto& under = p.tiles[static_cast<size_t>(y) * m.width + 1];
            CHECK(under.surface == Surface::Bank);
            CHECK(under.role == SurfaceRole::Face);
            CHECK(under.style == 2);
            CHECK(under.height == 0);
            CHECK(under.standing_water() == 0.f);
            CHECK(p.tiles[static_cast<size_t>(y) * m.width].surface == Surface::Water);  // past the cliff
        }
        auto under = [&](const std::function<void(TerrainMap&)>& change) {
            auto changed = coast(rows, heights);
            change(changed);
            return classify_terrain(changed).tiles[4].surface;
        };
        CHECK(under([](auto&) {}) == Surface::Bank);
        // the cliff stops at the bridge, or goes on at another height
        CHECK(under([](auto& c) { facts(c, 1, 3).coast.reset(); }) == Surface::Water);
        CHECK(under([](auto& c) { facts(c, 1, 3).height = 1; }) == Surface::Water);
        // two banks facing each other across the bridge: it spans the water between them
        CHECK(under([](auto& c) { facts(c, 2, 0).height = facts(c, 2, 3).height = 0; }) == Surface::Water);
    }

    TEST_CASE("a bank's foot is ground where its artwork has sand, water where it has water, else stone") {
        auto stone = alone('w'), wet = alone('W');
        auto sandy = alone('w', [](auto& f) { f.ground[2] = f.ground[3] = Sand; });
        for (const auto& t : {stone.tile, wet.tile, sandy.tile}) {
            CHECK(t.height == 1);
            CHECK(t.foot == 0);
        }
        CHECK(stone.tile.meets == Foot::Stone);
        CHECK(wet.tile.meets == Foot::Water);
        CHECK(sandy.tile.meets == Foot::Ground);
        CHECK(sandy.tile.sand == 0b1100);
        CHECK(stone.shore.surface == ShoreSurface::Cliff);
        CHECK(wet.shore.surface == ShoreSurface::Outcrop);
        CHECK(sandy.shore.surface == rock_bank(0b1100));
        // water is drawn under the wet one, at the foot
        CHECK_FALSE(water_plane(stone.tile));
        CHECK(water_plane(wet.tile) == 0.f);
        // only a tile that is all foot stands in the water: this one is the wall above it
        CHECK(wet.tile.waterline() == 0.f);
        CHECK_FALSE(wet.tile.standing_water());
    }

    TEST_CASE("a boulder is land to the shoreline, also where its metatile stands in the shallows") {
        auto shallow = [](auto& f) { f.shallow = true; };
        CHECK(alone('.', shallow).shore.surface == ShoreSurface::Water);
        CHECK(alone('B', shallow).tile.surface == Surface::Boulder);
        CHECK(alone('B', shallow).shore.surface == ShoreSurface::Default);
        CHECK_FALSE(alone('B', shallow).shore.shallow);
    }

    TEST_CASE("bare stone meets the water right beside it and no further along the wall") {
        auto p = classify_terrain(map_of({"~wwww", "....."}, {"00001", "00000"}));
        CHECK(p.tiles[1].meets == Foot::WetStone);
        CHECK(p.tiles[1].standing_water() == 0.f);
        CHECK(p.shore[1].surface == ShoreSurface::Outcrop);
        for (int x : {2, 3, 4}) CHECK_FALSE(p.tiles[x].waterline());
        CHECK(p.shore[4].surface == ShoreSurface::Cliff);
        // the wall above the foot stays dry, and so does a foot over or under the water's level
        CHECK(classify_terrain(map_of({"~w"}, {"01"})).tiles[1].meets == Foot::Stone);
        CHECK(classify_terrain(map_of({"~w"}, {"10"})).tiles[1].meets == Foot::Stone);
    }

    TEST_CASE("level rock that runs on to a drop stays dry, up to the foot of a wall") {
        // the water at 1, two tiles of rock as high, and lower ground behind them
        auto foot = [](const char* wall, int x) {
            auto m = map_of({"#ww#", "~ww#"}, {wall, "1110"});
            for (auto& f : m.tiles)
                if (f.coast) f.coast = 1.f;
            const auto p = classify_terrain(m);
            const auto& t = p.tiles[4 + static_cast<size_t>(x)];
            CHECK(water_plane(t).has_value() == (t.meets == Foot::WetStone));
            return t.meets;
        };
        CHECK(foot("1110", 1) == Foot::Stone);
        CHECK(foot("1110", 2) == Foot::Stone);
        CHECK(foot("2110", 1) == Foot::WetStone);
        CHECK(foot("2110", 2) == Foot::Stone);
        CHECK(foot("1111", 1) == Foot::Stone);  // the drop is still beside the lower one
        CHECK(classify_terrain(map_of({"~w."}, {"000"})).tiles[1].meets == Foot::WetStone);  // no drop
    }

    TEST_CASE("water carries on under the higher ground beside it, unless that falls away on another side") {
        auto p = classify_terrain(map_of({"~..", "~..", "~..", "~.."}, {"133", "133", "133", "130"}));
        CHECK(water_plane(p.tiles[1]) == 1.f);
        CHECK_FALSE(water_plane(p.tiles[2]));  // away from the water
        CHECK_FALSE(water_plane(p.tiles[7]));  // the low tile is beside it
        CHECK_FALSE(water_plane(classify_terrain(map_of({"~."}, {"31"})).tiles[1]));
    }

    TEST_CASE("bare stone also meets the water around a rock in the sea, whatever the rock's height") {
        auto m = map_of({"rw"}, {"30"});
        CHECK(classify_terrain(m).tiles[1].meets == Foot::WetStone);
        facts(m, 0, 0).sea_rock = 1.f;  // another water level
        CHECK(classify_terrain(m).tiles[1].meets == Foot::Stone);
    }

    TEST_CASE("the corner of two wet banks reaches into the water diagonally below the land") {
        const std::vector<std::string> heights{"00", "01"};
        auto shoulder = [&](const std::function<void(TerrainMap&)>& change) {
            auto m = map_of({"~W", "w."}, heights);
            facts(m, 1, 0).style = facts(m, 0, 1).style = 2;
            change(m);
            return classify_terrain(m).tiles[0];
        };
        auto t = shoulder([](auto&) {});
        CHECK(t.surface == Surface::Shoulder);
        CHECK(t.style == 2);  // the banks' rock
        CHECK(t.waterline() == 0.f);
        CHECK(water_plane(t) == 0.f);
        CHECK(shoulder([](auto& m) { facts(m, 0, 1).style = 1; }).surface == Surface::Water);
        CHECK(shoulder([](auto& m) { facts(m, 1, 1).height = 0; }).surface == Surface::Water);
        CHECK(shoulder([](auto& m) { facts(m, 1, 1).blocked = true; }).surface == Surface::Water);
        CHECK(shoulder([](auto& m) { facts(m, 0, 0).blocked = true; }).surface == Surface::Water);
        CHECK(shoulder([](auto& m) { facts(m, 0, 1).coast.reset(); }).surface == Surface::Water);
    }

    TEST_CASE("a boulder stands on the floors along its sides when they agree") {
        auto height = [](const std::vector<std::string>& heights) {
            auto m = map_of({"....", ".BB.", ".BB.", "...."}, heights);
            m.boulders.push_back({1, 1, 2, 2});
            auto p = classify_terrain(m);
            CHECK(p.tiles[5].rock_edges == (RockEdgeN | RockEdgeW));
            CHECK(p.tiles[10].rock_edges == (RockEdgeS | RockEdgeE));
            CHECK(p.tiles[5].height == p.tiles[10].height);
            return p.tiles[5].height;
        };
        CHECK(height({"1111", "1331", "1331", "1111"}) == 1);
        CHECK(height({"2112", "1331", "1331", "2112"}) == 1);  // the corners don't touch it
        CHECK(height({"1111", "1331", "1331", "1221"}) == 3);  // two shelves meet: as solved
    }

    TEST_CASE("only a real drop or a rise behind it makes blocked ground steep at the water") {
        auto shore = [](const std::vector<std::string>& rows, const std::vector<std::string>& heights) {
            return classify_terrain(map_of(rows, heights)).shore[1].surface;
        };
        CHECK(shore({"~#."}, {"000"}) == ShoreSurface::Default);
        CHECK(shore({"~#."}, {"001"}) == ShoreSurface::Cliff);
        CHECK(shore({"~#."}, {"011"}) == ShoreSurface::Cliff);
        CHECK(shore({"~..", "..."}, {"011", "000"}) == ShoreSurface::Default);  // a walkable one is a beach
        CHECK(shore({"~#.", "..."}, {"000", "001"}) == ShoreSurface::Cliff);     // a mound's corner
        // the lip of a cliff that drops into the water on its far side, its face not drawn
        auto lip = map_of({"~."}, {"01"});
        facts(lip, 1, 0).role = SurfaceRole::Lip;
        CHECK(classify_terrain(lip).shore[1].surface == ShoreSurface::Cliff);
        // ground drawn as water, such as a puddle
        auto m = map_of({"~."}, {"00"});
        for (int& g : facts(m, 1, 0).ground) g = Sea;
        CHECK(classify_terrain(m).shore[1].surface == ShoreSurface::Edge);
        facts(m, 1, 0).ground[3] = Grass;
        CHECK(classify_terrain(m).shore[1].surface == ShoreSurface::Default);
    }

    TEST_CASE("a ledge with higher ground behind it is a step, standing on the ground it drops to") {
        auto m = map_of({"...", "..."}, {"110", "111"});
        for (int y : {0, 1}) facts(m, 1, y).ledge = true, facts(m, 1, y).drops_x = 1;
        for (int& g : facts(m, 2, 0).ground) g = Sand;
        auto p = classify_terrain(m);
        const auto &step = p.tiles[1], &mound = p.tiles[4];
        CHECK(step.step);
        CHECK(step.height == 1);   // the ground around still ends at it as high as before
        CHECK(step.drawn_level() == 0);
        CHECK_FALSE(mound.step);
        CHECK(mound.drawn_level() == 1);
        // below its rock is the ground it drops to, behind that its own
        auto ground = [&](int qx, int qy) { return p.ground[static_cast<size_t>(qy) * 2 * m.width + qx]; };
        CHECK(ground(2, 0) == Grass);
        CHECK(ground(3, 0) == Sand);
        CHECK(ground(3, 2) == Grass);
        // nothing is known past the map's edge
        facts(m, 1, 0).drops_x = 0, facts(m, 1, 0).drops_y = -1;
        CHECK_FALSE(classify_terrain(m).tiles[1].step);
    }

    TEST_CASE("the front of a cliff is rock also where the game leaves it open") {
        // over Fiery Path's entrance, Route 112 (11, 35): 0x256, not blocked, between two face tiles
        auto m = map_of({"...", "#.#", "..."}, {"111", "000", "000"});
        for (int x : {0, 1, 2}) facts(m, x, 1).role = SurfaceRole::Face;
        CHECK(classify_terrain(m).tiles[4].surface == Surface::Slope);
        facts(m, 1, 0).height = 0;   // level with it: a floor
        CHECK(classify_terrain(m).tiles[4].surface == Surface::Floor);
        facts(m, 1, 0).height = 1, facts(m, 2, 1).role = SurfaceRole::Ground;
        CHECK(classify_terrain(m).tiles[4].surface == Surface::Floor);
    }

    TEST_CASE("the ground beside a dry foot carries on up to the wall") {
        // sand to the south of the middle wall, sea to the west one
        auto m = map_of({"www", "~.."}, {"000", "000"});
        for (int& g : facts(m, 1, 1).ground) g = Sand;
        auto p = classify_terrain(m);
        CHECK(p.tiles[0].meets == Foot::WetStone);
        CHECK(p.tiles[1].meets == Foot::Ground);
        auto ground = [&](int qx, int qy) { return p.ground[static_cast<size_t>(qy) * 2 * m.width + qx]; };
        CHECK(ground(2, 1) == Sand);
        CHECK(ground(3, 1) == Sand);
        CHECK(ground(2, 0) == Grass);  // the upper quarters don't touch the floor
        // the water draws land over the bare stone and the sea, never the reverse
        auto land = shore_ground(m, p);
        REQUIRE(land.size() == p.ground.size());
        for (int c : land) CHECK((c == Grass || c == Sand));
        CHECK(shore_ground(map_of({"~~"}, {"00"}), classify_terrain(map_of({"~~"}, {"00"}))).empty());
    }

    TEST_CASE("a corner between two lips has the ground on top, not that at its foot") {
        // as on Route 115 at (14, 61), where lawn meets the beach
        auto m = map_of({"....", ".w..", "...."}, {"0000", "0011", "1111"});
        for (auto [x, y] : {std::pair{0, 0}, {1, 0}, {2, 0}, {3, 0}, {0, 1}, {1, 1}})
            for (int& g : facts(m, x, y).ground) g = Sand;
        auto corner = [&] {
            auto p = classify_terrain(m);
            return std::vector{p.ground[2 * 8 + 2], p.ground[2 * 8 + 3], p.ground[3 * 8 + 2], p.ground[3 * 8 + 3]};
        };
        CHECK(corner() == std::vector<int>(4, Sand));
        facts(m, 1, 1).role = SurfaceRole::Corner;
        facts(m, 2, 1).role = facts(m, 1, 2).role = SurfaceRole::Lip;
        CHECK(corner() == std::vector<int>(4, Grass));
    }

    TEST_CASE("unknown ground is filled in from its own level, and a stone floor is stone all over") {
        auto m = map_of({"..."}, {"001"});
        for (int& g : facts(m, 0, 0).ground) g = Slab;
        for (int& g : facts(m, 1, 0).ground) g = -1;
        auto p = classify_terrain(m);
        for (int qx : {2, 3}) CHECK(p.ground[qx] == Slab);
        CHECK(p.tiles[0].stone_ground);
        CHECK(p.tiles[1].stone_ground);
        CHECK_FALSE(p.tiles[2].stone_ground);
        facts(m, 0, 0).ground[1] = Grass;
        CHECK_FALSE(classify_terrain(m).tiles[0].stone_ground);
    }

    TEST_CASE("the sea lies in a cut bank where its tiles or the land's lip draw one") {
        // a lawn in the sea: its lip to the north, marked water on its other sides
        auto m = map_of({"~~~~", "~..~", "~..~", "~~~~"}, {"0000", "0000", "0000", "0000"});
        auto banked = [&](int x, int y) {
            return classify_terrain(m).shore[static_cast<size_t>(y) * m.width + x].banked;
        };
        CHECK_FALSE(banked(1, 0));
        for (int x : {1, 2}) facts(m, x, 1).bank_lip = true, facts(m, x, 3).cut_bank = true;
        for (int y : {1, 2}) facts(m, 0, y).cut_bank = facts(m, 3, y).cut_bank = true;
        for (int x : {1, 2}) CHECK(banked(x, 0));
        CHECK_FALSE(banked(1, 1));   // the lawn itself
        for (int x : {0, 3})
            for (int y : {0, 3}) CHECK(banked(x, y));   // the open water at its corners

        // a rock at the shore hides its tile's bank, and the bank carries on past it
        facts(m, 3, 1).cut_bank = false;
        CHECK_FALSE(banked(3, 1));
        facts(m, 3, 1).object = ObjectGround::Water;
        facts(m, 3, 1).water = false;   // as the game has it: nobody surfs there
        CHECK(banked(3, 1));
    }

    TEST_CASE("a bank with a beach at its other end stops there") {
        auto m = map_of({"~~~~", "...."}, {"0000", "0000"});
        facts(m, 0, 1).bank_lip = true;
        facts(m, 1, 1).object = ObjectGround::Free;
        auto p = classify_terrain(m);
        CHECK(p.shore[0].banked);
        for (int x : {1, 2, 3}) CHECK_FALSE(p.shore[x].banked);

        // water nobody surfs can draw the bank itself, as Route 119's does above its waterfall
        facts(m, 1, 0).object = ObjectGround::Water;
        facts(m, 1, 0).water = false;
        CHECK_FALSE(classify_terrain(m).shore[1].banked);
        facts(m, 1, 0).cut_bank = true;
        CHECK(classify_terrain(m).shore[1].banked);
    }

}  // TEST_SUITE
