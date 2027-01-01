// The bridge against the real Pokémon Emerald (US) ROM: EMERALD_ROM, or build/emerald.gba
// from `make rom`. Without one they fail.
//
// Each test starts from a state reached by playing a new game (rom_states; the first run
// builds and caches them, which takes a minute or two). Expected positions, sizes and texts
// come from the pokeemerald decomp's map data, not from what the bridge reports.
#include <array>
#include <cmath>
#include <algorithm>
#include <fstream>
#include <functional>
#include <iterator>
#include <memory>
#include <set>
#include <string>
#include <tuple>
#include <vector>

#include "game_data.hpp"
#include "heights.hpp"
#include "gbahost.h"
#include "map_features.hpp"
#include "objects.hpp"
#include "rom.hpp"
#include "support.hpp"
#include "text.hpp"
#include "tiles.hpp"

using namespace emerald;
using namespace emerald::test;
using rom_states::open;
using std::get;

namespace {

// -- helpers ------------------------------------------------------------------------------------

/// Hold keys until done holds, recording every frame.
void until(GameHost& host, uint32_t keys, const std::function<bool(const Snapshot&)>& done,
           std::vector<FrameResult>& seen, int max = 600) {
    for (int i = 0; i < max; i++) {
        seen.push_back(host.step(keys));
        if (done(host.s())) return;
    }
    FAIL("timed out holding " << keys << ": " << name_of(host.s().mode) << " " << host.s().screen << " "
                              << host.s().map_name);
}

/// Walk into a warp the player is facing or standing next to, and wait until the next map is
/// loaded and the player can move.
std::vector<FrameResult> take_warp(GameHost& host, uint32_t key) {
    std::vector<FrameResult> seen;
    until(host, key, [](const Snapshot& s) { return s.mode != Mode::Overworld; }, seen);
    until(host, 0, [](const Snapshot& s) { return s.mode == Mode::Overworld; }, seen);
    return seen;
}

Pos pos(GameHost& host) {
    REQUIRE(host.s().player);
    return {host.s().player->x, host.s().player->y};
}

Pos saved_pos(GameHost& host) {
    uint32_t sb1 = host.core().u32(host.data().symbol("gSaveBlock1Ptr"));
    return {host.core().s16(sb1), host.core().s16(sb1 + 2)};
}

std::string player_name(GameHost& host) {
    auto name = host.core().bytes(host.core().u32(host.data().symbol("gSaveBlock2Ptr")), 8);
    return decode_text(name.data(), name.size(), host.data().charset);
}

void open_start_menu(GameHost& host) {
    host.step(keys::Start);
    REQUIRE(host.run_until([](const FrameResult& r) { return r.snapshot->mode == Mode::Menu; }, 30));
    host.step(0);
}

/// Frames between the starts of two steps holding Right plus extra, and whether the snapshot
/// called the second one a run.
std::pair<int, bool> time_one_step(GameHost& host, uint32_t extra) {
    std::vector<std::pair<int, bool>> starts;
    int x = pos(host).first;
    for (int i = 0; i < 60 && starts.size() < 2; i++) {
        host.step(keys::Right | extra);
        if (pos(host).first != x) {
            x = pos(host).first;
            starts.push_back({i, host.s().player->running});
        }
    }
    for (int i = 0; i < 30; i++) host.step(0);
    REQUIRE(starts.size() == 2);
    return {starts[1].first - starts[0].first, starts[1].second};
}

MapFeature ledge(int x, int y, Dir f, LedgeShape shape = LedgeShape::Straight) {
    return {FeatureKind::Ledge, x, y, f, shape};
}

std::vector<MapFeature> of_kind(const std::vector<MapFeature>& f, FeatureKind kind) {
    std::vector<MapFeature> out;
    std::copy_if(f.begin(), f.end(), std::back_inserter(out), [&](const MapFeature& x) { return x.kind == kind; });
    return out;
}

std::vector<ObjectInstance> of_type(const std::vector<ObjectInstance>& objects, const std::string& type) {
    std::vector<ObjectInstance> out;
    std::copy_if(objects.begin(), objects.end(), std::back_inserter(out),
                 [&](const ObjectInstance& o) { return o.type == type; });
    return out;
}

/// The single whole object of a type, checked to be the building whose door (from the
/// decomp's warps) is in its bottom row.
ObjectInstance check_building_with_door(const std::vector<ObjectInstance>& objects, const std::string& type, int door_x,
                                        int door_y) {
    auto found = of_type(objects, type);
    std::erase_if(found, [](const ObjectInstance& o) { return o.fragment; });
    REQUIRE(found.size() == 1);
    auto& b = found[0];
    CHECK(b.covers(door_x, door_y));
    CHECK(door_y == b.y + b.height - 1);
    return b;
}

const GameEvent* event(const FrameResult& r, EventKind kind) {
    for (auto& e : r.events)
        if (e.kind == kind) return &e;
    return nullptr;
}

const EventValue& field(const GameEvent& e, const std::string& key) {
    for (auto& [k, v] : e.data)
        if (k == key) return v;
    FAIL("no " << key << " in " << name_of(e.kind));
    throw;   // unreachable
}

const ObjectInfo* object(const Snapshot& s, const std::string& gfx) {
    const ObjectInfo* found = nullptr;
    for (auto& o : s.objects)
        if (o.gfx == gfx) {
            REQUIRE_MESSAGE(!found, "more than one " << gfx);
            found = &o;
        }
    return found;
}

const ObjectInfo& player_object(const Snapshot& s) {
    for (auto& o : s.objects)
        if (o.is_player) return o;
    FAIL("no player object");
    throw;   // unreachable
}

/// Walk between two grass tiles, holding keys only in the overworld, until stop holds.
void walk_in_grass(GameHost& host, Pos a, Pos b, const std::function<bool()>& stop, bool hold_only_in_overworld) {
    for (int i = 0; i < 400 && !stop(); i++) {
        Pos p = pos(host);
        Pos target = p == a ? b : a;
        uint32_t key = target.first > p.first     ? keys::Right
                       : target.first < p.first   ? keys::Left
                       : target.second > p.second ? keys::Down
                                                  : keys::Up;
        for (int f = 0; f < 20 && !stop(); f++)
            host.step(!hold_only_in_overworld || host.s().mode == Mode::Overworld ? key : 0);
    }
}

}  // namespace

TEST_SUITE("rom") {
// -- booting ------------------------------------------------------------------------------------

    TEST_CASE("boot reaches the title screen") {
        auto hp = rom_states::boot();
        auto& host = *hp;
    // the intro movie runs until a button skips it
        std::set<std::string> seen;
        for (int i = 0; i < 60 * 30 && !seen.contains("CB2_InitTitleScreen"); i++)
            seen.insert(host.step(i % 60 < 4 ? keys::A : 0).snapshot->screen);
        CHECK(host.s().mode == Mode::Screen);
        CHECK(seen.contains("CB2_InitTitleScreen"));
    }

    TEST_CASE("a new game starts in the truck") {
        auto hp = open(State::Truck);
        auto& host = *hp;
        auto& s = host.s();
        CHECK(s.mode == Mode::Overworld);
        CHECK(s.map_name == "INSIDE_OF_TRUCK");
        CHECK(pos(host) == Pos{2, 2});   // where the new game puts you
        CHECK(std::count_if(s.objects.begin(), s.objects.end(), [](auto& o) { return o.gfx == "MOVING_BOX"; }) == 3);
        CHECK(s.player->gender == 0);
        CHECK_FALSE(s.player->has_running_shoes);
        CHECK(s.window_frame == 0);   // "Type 1", a new game's default
    }

// -- sound --------------------------------------------------------------------------------------

    TEST_CASE("Littleroot's music comes out at the rate asked for") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
    // the GBA: 16.78 MHz over 280896 cycles a frame
        CHECK(gh_frame_rate(host.gh()) == doctest::Approx(16777216.0 / 280896).epsilon(1e-9));
        gh_set_audio_rate(host.gh(), 48000);
        std::vector<int16_t> buf(8192 * 2);
        gh_read_audio(host.gh(), buf.data(), 8192);   // what was made before the rate was set
        size_t total = 0;
        double sum_sq = 0;
        int frames = 120;
        for (int i = 0; i < frames; i++) {
            host.step();
            size_t n = gh_read_audio(host.gh(), buf.data(), 8192);
            total += n;
            for (size_t j = 0; j < 2 * n; j++) sum_sq += double(buf[j]) * buf[j];
        }
    // 48000 samples per emulated second, whatever the frames' count
        CHECK(double(total) == doctest::Approx(48000.0 * frames / gh_frame_rate(host.gh())).epsilon(0.01));
    // and it isn't silence: the town's theme plays
        CHECK(std::sqrt(sum_sq / (2.0 * total)) > 100);
    }

// -- Littleroot: snapshot, grid and features ----------------------------------------------------

    TEST_CASE("the snapshot matches the game in Littleroot") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        auto& s = host.s();
        CHECK(s.mode == Mode::Overworld);
        CHECK(s.map_name == "LITTLEROOT_TOWN");
        CHECK(s.map_loaded);
        CHECK(std::tuple{s.player->x, s.player->y, s.player->facing} == std::tuple{5, 9, Dir::South});
        CHECK(saved_pos(host) == pos(host));
        CHECK_FALSE(s.player->has_running_shoes);
        auto& player = player_object(s);
        CHECK(Pos{player.x, player.y} == Pos{5, 9});
        CHECK(player.slot == s.player->object_slot);
    // the town's people (map.json) the game has loaded, those near the camera: the fat man and
    // the boy (the twin, further east, isn't); they wander
        std::vector<std::string> people;
        for (auto& o : s.objects)
            if (!o.is_player) people.push_back(o.gfx);
        std::sort(people.begin(), people.end());
        CHECK(people == std::vector<std::string>{"BOY_2", "FAT_MAN"});
        CHECK(host.grid().map_bounds() == Pos{20, 20});
        CHECK_FALSE(s.text);
        CHECK_FALSE(s.menu);
        CHECK(s.fade == ScreenFade{});
    }

    TEST_CASE("the grid matches Littleroot") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        auto& g = host.grid();
        CHECK(collision_at(g, 5, 9) == 0);    // where the player stands
        CHECK(collision_at(g, 5, 8) == 1);    // Brendan's door
        CHECK(collision_at(g, 14, 8) == 1);   // May's door
        CHECK(collision_at(g, 4, 4) == 0);    // a roof row is walkable
        CHECK(behavior_at(g, 5, 8) == host.data().behavior("MB_ANIMATED_DOOR"));
    // Route 101 is connected to the north: its south edge is in the buffer above the town
        CHECK(defined_at(g, 10, -1));
        CHECK(collision_at(g, 10, -1) == 0);
        CHECK((g.connections & 2) == 2);
    }

/// The ROM file's bytes, as a cartridge image with no emulator.
    RomImage rom_image() {
        std::ifstream f(rom_states::rom(), std::ios::binary);
        return RomImage(std::vector<uint8_t>(std::istreambuf_iterator<char>(f), {}));
    }

    TEST_CASE("a map loaded from the ROM's data is the grid the game builds") {
    // the static load of the map the game has loaded holds the same buffer, connections,
    // border and behaviours as the game's own (Littleroot's scripts change no metatiles)
        for (State state : {State::Littleroot, State::RunningShoes}) {
            auto hp = open(state);
            auto& host = *hp;
            RomImage rom = rom_image();
            GridReader reader(host.data());
            auto g = reader.load(rom, host.s().map_group, host.s().map_num);
            INFO(host.s().map_name << " " << host.s().map_group << "." << host.s().map_num);
            REQUIRE(g);
            const MapGrid& live = host.grid();
            CHECK(g->width == live.width);
            CHECK(g->height == live.height);
            CHECK(g->blocks == live.blocks);
            CHECK(g->behaviors == live.behaviors);
            CHECK(g->border == live.border);
            CHECK(g->connections == live.connections);
            CHECK(g->primary_tileset == live.primary_tileset);
        }
    }

    TEST_CASE("the grid reader sees when the map buffer changes, and only then") {
        auto hp = open(State::RunningShoes);
        GridReader reader(hp->data());
        auto first = reader.read_if_changed(hp->core());
        REQUIRE(first);
        CHECK_FALSE(reader.read_if_changed(hp->core()));
        for (int i = 0; i < 30; i++) hp->host().step();   // standing still: the same buffer
        CHECK_FALSE(reader.read_if_changed(hp->core()));
        reader.forget();
        REQUIRE(reader.read_if_changed(hp->core()));
        // across the connection into Route 101 the buffer holds another map
        RomPlay(*hp).walk_to(10, 0);
        std::vector<FrameResult> seen;
        until(*hp, keys::Up, [](auto& s) { return s.map_name == "ROUTE101"; }, seen);
        auto route = reader.read_if_changed(hp->core());
        REQUIRE(route);
        CHECK(route->blocks != first->blocks);
        CHECK_FALSE(reader.read_if_changed(hp->core()));
    }

    TEST_CASE("the host widens the grid it reads by the margin a view asks for") {
    // Littleroot (20x20) has Route 101 above it at offset 0 (LittlerootTown/map.json)
        auto hp = open(State::RunningShoes);
        auto& host = hp->host();
        REQUIRE(host.grid());
        CHECK(host.wide_grid() == host.grid());   // no margin: the buffer alone
        int version = host.grid_version();
        host.set_grid_margin(12);
        CHECK(host.grid_version() != version);    // views rebuild for the wider grid
        REQUIRE(host.wide_grid());
        const MapGrid& wide = *host.wide_grid();
        CHECK(wide.offset == gen3::MapOffset + 12);
        CHECK(wide.map_bounds() == host.grid()->map_bounds());
        RomImage rom = rom_image();
        GridReader reader(hp->data());
        auto expected = reader.widen(rom, *host.grid(), hp->s().map_group, hp->s().map_num, 12);
        REQUIRE(expected);
        CHECK(wide.blocks == expected->blocks);
        CHECK(wide.behaviors == expected->behaviors);
    // Route 101's rows past the buffer's 7, above Littleroot
        auto route = reader.load(rom, 0, 16);   // ROUTE101 (include/constants/map_groups.h)
        REQUIRE(route);
        for (int y = -19; y < -gen3::MapOffset; y++)
            for (int x = 0; x < 20; x++) {
                INFO(x << "," << y);
                CHECK(wide.drawn_metatile_at(x, y) == route->drawn_metatile_at(x, y + 20));
            }
    // the same margin, once more, changes nothing
        version = host.grid_version();
        host.set_grid_margin(12);
        CHECK(host.grid_version() == version);
    // across the connection the wide grid is Route 101's, replaced with the grid
        RomPlay(*hp).walk_to(10, 0);
        std::vector<FrameResult> seen;
        until(*hp, keys::Up, [](auto& s) { return s.map_name == "ROUTE101"; }, seen);
        until(*hp, 0, [](auto& s) { return s.mode == Mode::Overworld && !s.player->moving; }, seen);
        REQUIRE(host.wide_grid());
        CHECK(host.wide_grid()->offset == gen3::MapOffset + 12);
        auto town = reader.load(rom, 0, 9);   // LITTLEROOT_TOWN
        REQUIRE(town);
        for (int y = 20 + gen3::MapOffset; y < 20 + 19; y++)
            for (int x = 0; x < 20; x++) {
                INFO(x << "," << y);
                CHECK(host.wide_grid()->drawn_metatile_at(x, y) == town->drawn_metatile_at(x, y - 20));
            }
    }

    TEST_CASE("maps load from the ROM's data without the game") {
    // data/layouts/Route101 is 20x20; its connections (Route101/map.json): Oldale Town up,
    // Littleroot Town down, both at offset 0
        RomImage rom = rom_image();
        Data d = Data::parse(bpee_json);
        GridReader reader(d);
        std::pair<int, int> id{-1, -1};
        for (const auto& [k, name] : d.maps)
            if (name == "ROUTE101") id = k;
        auto g = reader.load(rom, id.first, id.second);
        REQUIRE(g);
        CHECK(g->map_bounds() == Pos{20, 20});
        CHECK(g->connections == 3);   // south and north
        CHECK(defined_at(*g, 10, -1));     // Oldale's south edge above
        CHECK(defined_at(*g, 10, 20));     // Littleroot's north edge below
        CHECK_FALSE(defined_at(*g, -1, 10));
        CHECK_FALSE(reader.load(rom, 200, 0));
    }

    TEST_CASE("a widened grid carries the connected maps on past the buffer") {
    // Route 101 (data/layouts/Route101, 20x20) has Littleroot below it at offset 0
    // (Route101/map.json); the game's buffer holds Littleroot's top 7 rows
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        RomPlay(host).walk_to(10, 0);
        std::vector<FrameResult> seen;
        until(host, keys::Up, [](auto& s) { return s.map_name == "ROUTE101"; }, seen);
        until(host, 0, [](auto& s) { return s.mode == Mode::Overworld && !s.player->moving; }, seen);
        RomImage rom = rom_image();
        GridReader reader(host.data());
        const MapGrid& live = host.grid();
        auto wide = reader.widen(rom, live, host.s().map_group, host.s().map_num, 12);
        REQUIRE(wide);
        CHECK(wide->map_bounds() == live.map_bounds());
        CHECK(wide->offset == gen3::MapOffset + 12);
    // the buffer, unchanged, in the middle
        for (int y = -gen3::MapOffset; y < 20 + gen3::MapOffset; y++)
            for (int x = -gen3::MapOffset; x < 20 + gen3::MapOffset + 1; x++) {
                INFO(x << "," << y);
                REQUIRE(wide->drawn_metatile_at(x, y) == live.drawn_metatile_at(x, y));
                REQUIRE(defined_at(*wide, x, y) == defined_at(live, x, y));
            }
    // and past it Littleroot's rows 7 to 18, as the game's own Littleroot buffer has them
        auto town = reader.load(rom, 0, 9);   // LITTLEROOT_TOWN (include/constants/map_groups.h)
        REQUIRE(town);
        for (int y = 20 + gen3::MapOffset; y < 20 + 19; y++)
            for (int x = 0; x < 20; x++) {
                INFO(x << "," << y);
                REQUIRE(defined_at(*wide, x, y));
                CHECK(wide->drawn_metatile_at(x, y) == town->drawn_metatile_at(x, y - 20));
                CHECK(behavior_at(*wide, x, y) == behavior_at(*town, x, y - 20));
            }
    // so Littleroot's houses are whole, as they are seen from Littleroot (the buffer cuts
    // them off at the roofs)
        auto houses = of_type(Game::of(host.data()).objects.find(*wide, "ROUTE101", 6), "house.littleroot");
        CHECK(houses.size() == 2);
    // a map further on: Oldale Town (data/layouts/OldaleTown, 20x20) above Route 101, its
    // rows 1 to 12, above the buffer's 7
        auto oldale = reader.load(rom, 0, 10);   // OLDALE_TOWN (include/constants/map_groups.h)
        REQUIRE(oldale);
        for (int y = -19; y < -gen3::MapOffset; y++)
            for (int x = 0; x < 20; x++) {
                INFO(x << "," << y);
                CHECK(wide->drawn_metatile_at(x, y) == oldale->drawn_metatile_at(x, y + 20));
            }
    // the links name the connected maps
        REQUIRE(wide->links.size() == 2);
        std::set<std::pair<Dir, int>> links;
        for (const auto& l : wide->links) links.insert({l.direction, l.height});
        CHECK(links == std::set<std::pair<Dir, int>>{{Dir::South, 20}, {Dir::North, 20}});
    // not for a map the ROM doesn't have
        CHECK_FALSE(reader.widen(rom, live, 200, 0, 12));
    }

    TEST_CASE("objects: Littleroot's houses, lab, signs, trees and flowers") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        const MapGrid& g = host.grid();
        auto objects = Game::of(host.data()).objects.find(g, "LITTLEROOT_TOWN", 6);
    // Brendan's house (door on the right, 5x5) and May's, its mirror image; doors from the decomp's warps
        auto houses = of_type(objects, "house.littleroot");
        std::sort(houses.begin(), houses.end(), [](auto& a, auto& b) { return a.x < b.x; });
        REQUIRE(houses.size() == 2);
        CHECK_FALSE(houses[0].mirrored);
        CHECK(houses[1].mirrored);
        check_building_with_door({houses[0]}, "house.littleroot", 5, 8);
        check_building_with_door({houses[1]}, "house.littleroot", 14, 8);
        CHECK(houses[0].width == 5);
        auto lab = check_building_with_door(objects, "lab.birch", 7, 16);
        CHECK(lab.width == 7);
    // the signs (bg_events): both houses', the lab's and the town sign
        for (Pos sign : {Pos{7, 8}, Pos{12, 8}, Pos{6, 17}, Pos{15, 13}}) {
            CAPTURE(sign);
            CHECK(std::any_of(objects.begin(), objects.end(),
                              [&](auto& o) { return o.type == "sign" && Pos{o.x, o.y} == sign; }));
        }
    // trees stand on their trunks: the bottom row of a 2x2 tree is a trunk pair
        auto trees = of_type(objects, "tree");
        REQUIRE_FALSE(trees.empty());
        for (const auto& t : trees) {
            if (t.fragment) continue;
            Pos at{t.x, t.y};
            CAPTURE(at);
            CHECK(t.width == 2);
            int mt = g.drawn_metatile_at(t.x, t.y + 1);
            CHECK((mt == 0x1DC || mt == 0x1E4 || mt == 0x1E6));
        }
        CHECK_FALSE(of_type(objects, "flowers").empty());
    // nothing in town is left unnamed: every object here is one we know
        for (const auto& o : objects) {
            CAPTURE(o.type);
            Pos at{o.x, o.y};
            CAPTURE(at);
            if (o.x >= 0 && o.y >= 0 && o.x < 20 && o.y < 20) CHECK(o.type.rfind("unknown", 0) != 0);
        }
    }

    TEST_CASE("the ledges of Route 101") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
    // seen from Littleroot, Route 101's lower ledge is in the buffer's margin above the town
        std::vector<Pos> town;
        for (auto& x : of_kind(features::find(host.grid()), FeatureKind::Ledge)) town.push_back({x.x, x.y});
        CHECK(town == std::vector<Pos>{{8, -7}, {9, -7}, {10, -7}, {11, -7}});

        RomPlay(host).cross(keys::Up, "ROUTE101");
        auto ledges = of_kind(features::find(host.grid()), FeatureKind::Ledge);
        const Dir S = Dir::South;
        std::vector<MapFeature> expected = {
        // the upper ledge: east of x=6 on row 6, west of it on row 7, joined by two corners
            ledge(6, 6, S, LedgeShape::InnerCorner),
            ledge(7, 6, S),
            ledge(8, 6, S),
            ledge(9, 6, S),
            ledge(10, 6, S, LedgeShape::EndRight),
            ledge(2, 7, S, LedgeShape::EndLeft),
            ledge(3, 7, S),
            ledge(4, 7, S),
            ledge(5, 7, S),
            ledge(6, 7, S, LedgeShape::OuterCorner),
        // the lower ledge
            ledge(8, 13, S, LedgeShape::EndLeft),
            ledge(9, 13, S),
            ledge(10, 13, S),
            ledge(11, 13, S, LedgeShape::EndRight),
        };
        CHECK(ledges == expected);
    }

// -- talking, text and intents ------------------------------------------------------------------

    TEST_CASE("reading the town sign prints its text") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        RomPlay play(host);
        play.walk_to(15, 14);   // below the sign at (15, 13)
        auto it = host.run_intent(Intent::interact_at(15, 13));
        CHECK(it->status == IntentStatus::Done);
        CHECK(it->reason == "started:script");
        REQUIRE(host.run_until([](auto& r) { return r.snapshot->text.has_value(); }, 60));
        auto t = *host.s().text;
        CHECK(host.s().mode == Mode::Script);
        CHECK(t.full == "LITTLEROOT TOWN\n“A town that can’t be shaded any hue.”");
        CHECK(t.printing);
        CHECK(t.shown.size() < t.full.size());   // printed a character at a time
        REQUIRE(host.run_until([](auto& r) { return r.snapshot->text && !r.snapshot->text->printing; }, 300));
        CHECK(host.s().text->box() == t.full);
        CHECK(host.run_intent(Intent::advance_text(true))->reason.starts_with("closed"));
        host.step(0);
        CHECK_FALSE(host.s().text);
        CHECK(host.s().mode == Mode::Overworld);
    }

    TEST_CASE("the house sign names the player") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        RomPlay(host).walk_to(7, 9);
        CHECK(host.run_intent(Intent::interact_at(7, 8))->status == IntentStatus::Done);
        REQUIRE(host.run_until([](auto& r) { return r.snapshot->text && !r.snapshot->text->printing; }, 300));
        CHECK(host.s().text->full == player_name(host) + "’s HOUSE");
    }

    TEST_CASE("talking to Mom starts a script") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        RomPlay play(host);
        play.warp(5, 8, keys::Up, "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F");
        auto mom = *object(host.s(), "MOM");
    // stand next to her, on whichever side is free
        Pos side{-1, -1};
        for (Pos d : {Pos{0, 1}, Pos{1, 0}, Pos{-1, 0}, Pos{0, -1}})
            if (collision_at(host.grid(), mom.x + d.first, mom.y + d.second) == 0) {
                side = {mom.x + d.first, mom.y + d.second};
                break;
            }
        play.walk_to(side.first, side.second);
        auto it = host.run_intent(Intent::interact(mom.local_id));
        CHECK(it->status == IntentStatus::Done);
        CHECK(it->reason == "started:script");
        CHECK(host.s().mode == Mode::Script);
        REQUIRE(host.run_until([](auto& r) { return r.snapshot->text.has_value(); }, 60));
        CHECK(host.run_intent(Intent::advance_text(true))->status == IntentStatus::Done);
    }

    TEST_CASE("interact needs an adjacent target") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        auto boy = *object(host.s(), "BOY_2");   // across town, at (14, 17)
        auto it = host.run_intent(Intent::interact(boy.local_id));
        CHECK(it->status == IntentStatus::Aborted);
        CHECK(it->reason == "not_adjacent");
        CHECK(pos(host) == Pos{5, 9});   // it never walks
        it = host.run_intent(Intent::interact(99));
        CHECK(it->status == IntentStatus::Aborted);
        CHECK(it->reason == "no_such_object");
    }

    TEST_CASE("face turns without walking, and modes are enforced") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        CHECK(host.run_intent(Intent::face(Dir::East))->status == IntentStatus::Done);
        CHECK(host.s().player->facing == Dir::East);
        CHECK(pos(host) == Pos{5, 9});
        auto it = host.run_intent(Intent::advance_text());
        CHECK(it->status == IntentStatus::Aborted);
        CHECK(it->reason == "overworld");
    }

// -- walking, running and warps -----------------------------------------------------------------

    TEST_CASE("raw input walks and reports steps") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        bool stepped = false;
        for (int i = 0; i < 40; i++) stepped |= event(host.step(keys::Down), EventKind::PlayerStep) != nullptr;
        for (int i = 0; i < 20; i++) stepped |= event(host.step(0), EventKind::PlayerStep) != nullptr;
        CHECK(pos(host).second >= 11);
        CHECK(pos(host).first == 5);
        CHECK(saved_pos(host) == pos(host));
        CHECK(stepped);
        CHECK(host.s().player->facing == Dir::South);
    }

    TEST_CASE("running only where the game allows it") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        CHECK(host.s().player->has_running_shoes);
        RomPlay play(host);
    // outdoors with the shoes, B runs: 8 frames a tile, and the snapshot says so
        play.walk_to(8, 11);   // open ground east of here
        play.face(keys::Right);
        CHECK(time_one_step(host, keys::B) == std::pair{8, true});
        CHECK(time_one_step(host, 0) == std::pair{16, false});

    // indoors B does nothing: the player walks and the snapshot doesn't claim a run
        play.warp(5, 8, keys::Up, "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F");
        play.walk_to(5, 7);
        play.face(keys::Right);
        CHECK(time_one_step(host, keys::B) == std::pair{16, false});
    }

    TEST_CASE("a step says how many frames it takes") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        RomPlay play(host);
        play.walk_to(8, 11);
        play.face(keys::Right);
    // MOVEMENT_ACTION_PLAYER_RUN_* (MOVE_SPEED_FAST_1: sStepTimes 8), WALK_NORMAL_* (16)
        for (auto [extra, frames] : {std::pair{keys::B, 8}, std::pair{0u, 16}}) {
            std::vector<int> seen;
            int x = pos(host).first;
            for (int i = 0; i < 60 && seen.size() < 2; i++) {
                host.step(keys::Right | extra);
                if (pos(host).first != x) {
                    x = pos(host).first;
                    seen.push_back(player_object(host.s()).step_frames);
                }
            }
            for (int i = 0; i < 30; i++) host.step(0);
            CHECK(seen == std::vector<int>{frames, frames});
            CHECK(player_object(host.s()).step_frames == 0);   // standing
        }
    }

    TEST_CASE("walking north crosses the map connection") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        RomPlay(host).walk_to(10, 0);
        std::vector<std::pair<std::shared_ptr<const Snapshot>, FrameResult>> frames;
        for (int i = 0; i < 60; i++) {
            auto before = host.snapshot();
            frames.push_back({before, host.step(keys::Up)});
        }
        CHECK(host.s().map_name == "ROUTE101");

    // the frame the map changed: coordinates moved down by Route 101's height (20), and the
    // step out of the old map (y=0 to y=-1 there) is the step from y=20 to y=19 here
        int crossings = 0;
        size_t at = 0;
        for (size_t i = 0; i < frames.size(); i++)
            if (event(frames[i].second, EventKind::MapChanged)) crossings++, at = i;
        REQUIRE(crossings == 1);
        auto& [prev, cross] = frames[at];
        auto& changed = *event(cross, EventKind::MapChanged);
        CHECK(get<std::string>(field(changed, "via")) == "connection");
        CHECK(get<int>(field(changed, "dx")) == 0);
        CHECK(get<int>(field(changed, "dy")) == 20);
        REQUIRE(cross.snapshot->map_shift);
        CHECK(Pos{cross.snapshot->map_shift->dx, cross.snapshot->map_shift->dy} == Pos{0, 20});
        auto& p = player_object(*cross.snapshot);
        CHECK(std::tuple{p.prev_x, p.prev_y, p.x, p.y} == std::tuple{10, 0 + 20, 10, -1 + 20});
        CHECK(Pos{prev->player->x, prev->player->y} == Pos{10, 0});
        CHECK(p.facing == Dir::North);
        for (size_t i = 0; i < frames.size(); i++)
            if (i != at) CHECK_FALSE(frames[i].second.snapshot->map_shift);
    // and no snapshot ever had the player off the map it names
        for (auto& f : frames) {
            CHECK(f.second.snapshot->player->y >= 0);   // both maps are 20 tall
            CHECK(f.second.snapshot->player->y <= 19);
        }
        CHECK(saved_pos(host) == pos(host));
    }

    TEST_CASE("a door warp loads the map in transition mode and comes back out") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        auto seen = take_warp(host, keys::Up);   // into the door at (5, 8)
        CHECK(host.s().map_name == "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F");
    // the door's warp leads to the house's warp 1, the mat at (8, 8)
        CHECK(std::tuple{host.s().player->x, host.s().player->y, host.s().player->facing} ==
              std::tuple{8, 8, Dir::North});
        CHECK(host.grid().map_bounds() == Pos{11, 9});
    // the game's map load runs through these callbacks; none of them is a SCREEN
        std::set<std::string> screens;
        for (auto& r : seen) screens.insert(r.snapshot->screen);
        for (auto cb : {"CB2_LoadMap", "CB2_DoChangeMap", "CB2_LoadMap2"}) CHECK(screens.contains(cb));
        int warps = 0;
        for (auto& r : seen) {
            CHECK(r.snapshot->mode != Mode::Screen);
            CHECK_FALSE(r.snapshot->map_shift);
            if (auto e = event(r, EventKind::MapChanged)) {
                warps++;
                CHECK(get<std::string>(field(*e, "via")) == "warp");
            }
        }
        CHECK(warps == 1);
    // the game hides the player in the doorway
        CHECK(std::any_of(seen.begin(), seen.end(), [](auto& r) { return player_object(*r.snapshot).invisible; }));
        CHECK_FALSE(player_object(host.s()).invisible);

    // back out: down on the mat, out of the doorway, below the door again
        seen = take_warp(host, keys::Down);
        CHECK(host.s().map_name == "LITTLEROOT_TOWN");
        CHECK(std::tuple{host.s().player->x, host.s().player->y, host.s().player->facing} ==
              std::tuple{5, 9, Dir::South});
        for (auto& r : seen) CHECK(r.snapshot->mode != Mode::Screen);
    }

    TEST_CASE("the grid follows the map as soon as it is loaded") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        std::vector<FrameResult> seen;
        until(host, keys::Up, [](auto& s) { return s.mode != Mode::Overworld; }, seen);
        auto town = host.grid_ptr();
    // the map id changes first, before the map is loaded: keep the old grid
        until(host, 0, [](auto& s) { return s.map_name.ends_with("HOUSE_1F"); }, seen);
        CHECK_FALSE(host.s().map_loaded);
        CHECK(host.grid_ptr() == town);
    // the first frame the house is loaded it is still fading in, with controls locked, and the
    // grid is already the house's
        until(host, 0, [](auto& s) { return s.map_loaded; }, seen);
        CHECK(host.s().mode == Mode::Transition);
        CHECK(host.grid().map_bounds() == Pos{11, 9});
        CHECK(behavior_at(host.grid(), 8, 8) == host.data().behavior("MB_SOUTH_ARROW_WARP"));
        CHECK(behavior_at(host.grid(), 9, 8) == host.data().behavior("MB_SOUTH_ARROW_WARP"));
    }

    TEST_CASE("the screen fade covers the whole warp") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        CHECK(host.s().fade.amount == 0);
        auto seen = take_warp(host, keys::Up);
        std::vector<float> fades;
        for (auto& r : seen) fades.push_back(r.snapshot->fade.amount);
        size_t changed = 0, loaded = 0;
        while (changed < seen.size() && !event(seen[changed], EventKind::MapChanged)) changed++;
        REQUIRE(changed < seen.size());
        loaded = changed;
        while (loaded < seen.size() && !seen[loaded].snapshot->map_loaded) loaded++;
        REQUIRE(loaded < seen.size());
        auto between = [](float a) { return a > 0 && a < 1; };
    // fades out in steps, black from before the map changes until the new map is loaded ...
        std::vector<float> out(fades.begin(), fades.begin() + static_cast<long>(changed));
        out.erase(out.begin(), std::find_if(out.begin(), out.end(), [](float a) { return a != 0; }));
        CHECK(std::is_sorted(out.begin(), out.end()));
        CHECK(std::any_of(out.begin(), out.end(), between));
        for (size_t i = changed; i <= loaded; i++) CHECK(fades[i] == 1.f);
    // ... and back in on the new map
        std::vector<float> in(fades.begin() + static_cast<long>(loaded), fades.end());
        CHECK(std::is_sorted(in.rbegin(), in.rend()));
        CHECK(std::any_of(in.begin(), in.end(), between));
        CHECK(host.s().fade == ScreenFade{});
        auto& f = seen[loaded].snapshot->fade;
        CHECK(std::tuple{f.r, f.g, f.b} == std::tuple<uint8_t, uint8_t, uint8_t>{0, 0, 0});
    }

    TEST_CASE("the stairs lead up to Brendan's room and back") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        RomPlay play(host);
        play.warp(5, 8, keys::Up, "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F");
        play.walk_to(8, 3);   // below the stairs at (8, 2)
        take_warp(host, keys::Up);
        CHECK(host.s().map_name == "LITTLEROOT_TOWN_BRENDANS_HOUSE_2F");
        CHECK(host.grid().map_bounds() == Pos{9, 8});
    // the stairs lead to the room's warp at (7, 1), and the player walks off them
        CHECK(pos(host) == Pos{7, 2});
        CHECK(collision_at(host.grid(), 5, 1) != 0);   // the wall clock
    // and back down: up into the stairs again, to the 1F stairs' warp
        take_warp(host, keys::Up);
        CHECK(host.s().map_name == "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F");
        CHECK(pos(host).first == 8);
    }

    TEST_CASE("May's house is Brendan's mirrored") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        RomPlay play(host);
        play.warp(14, 8, keys::Up, "LITTLEROOT_TOWN_MAYS_HOUSE_1F");
    // May's door leads to her house's warp 1, the mat at (2, 8): left where Brendan's is right
        CHECK(pos(host) == Pos{2, 8});
        CHECK(host.grid().map_bounds() == Pos{11, 9});
        CHECK(behavior_at(host.grid(), 1, 8) == host.data().behavior("MB_SOUTH_ARROW_WARP"));
        CHECK(behavior_at(host.grid(), 2, 8) == host.data().behavior("MB_SOUTH_ARROW_WARP"));
    // the stairs at the top left, mirroring Brendan's
        play.walk_to(2, 3);
        take_warp(host, keys::Up);
        CHECK(host.s().map_name == "LITTLEROOT_TOWN_MAYS_HOUSE_2F");
        CHECK(host.grid().map_bounds() == Pos{9, 8});
        CHECK(pos(host) == Pos{1, 2});
    }

// -- the start menu and saving ------------------------------------------------------------------

    TEST_CASE("the start menu is read and chosen from") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        open_start_menu(host);
        auto& s = host.s();
        CHECK(s.mode == Mode::Menu);
        CHECK(s.screen == "start_menu");
        REQUIRE(s.menu);
        CHECK(s.menu->kind == MenuKind::Start);
    // no Pokémon or Pokédex yet
        CHECK(s.menu->items == std::vector<std::string>{"BAG", player_name(host), "SAVE", "OPTION", "EXIT"});
        CHECK(std::tuple{s.menu->cursor, s.menu->min, s.menu->max} == std::tuple{0, 0, 4});
        host.step(keys::Up);   // wraps around to EXIT
        host.step(0);
        CHECK(host.s().menu->cursor == 4);
        host.step(keys::B);   // B closes it
        for (int i = 0; i < 10; i++) host.step(0);
        CHECK(host.s().mode == Mode::Overworld);
        CHECK_FALSE(host.s().menu);

        open_start_menu(host);
        CHECK(host.s().menu->cursor == 4);   // the game remembers the cursor
        CHECK(host.run_intent(Intent::choose(4))->status == IntentStatus::Done);   // EXIT
        for (int i = 0; i < 10; i++) host.step(0);
        CHECK(host.s().mode == Mode::Overworld);
    }

    TEST_CASE("the start menu lists what the player has") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        open_start_menu(host);
        CHECK(host.s().menu->items ==
              std::vector<std::string>{"POKéDEX", "POKéMON", "BAG", player_name(host), "SAVE", "OPTION", "EXIT"});
    }

    TEST_CASE("opening the start menu never shows the screen") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        std::vector<Mode> modes{host.step(keys::Start).snapshot->mode};
        for (int i = 0; i < 20; i++) modes.push_back(host.step(0).snapshot->mode);
        CHECK(std::find(modes.begin(), modes.end(), Mode::Screen) == modes.end());
        auto menu_at = std::find(modes.begin(), modes.end(), Mode::Menu);
        REQUIRE(menu_at != modes.end());
        CHECK(menu_at != modes.begin());
        CHECK(std::all_of(modes.begin(), menu_at, [](Mode m) { return m == Mode::Transition; }));
        CHECK(std::all_of(menu_at, modes.end(), [](Mode m) { return m == Mode::Menu; }));
    }

    TEST_CASE("exit closes the start menu without showing the screen") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        open_start_menu(host);
        host.step(keys::Up);   // EXIT
        host.step(0);
        std::vector<std::shared_ptr<const Snapshot>> seen{host.step(keys::A).snapshot};
        for (int i = 0; i < 5; i++) seen.push_back(host.step(0).snapshot);
        for (auto& s : seen) CHECK(s->mode != Mode::Screen);
        CHECK(seen[0]->mode == Mode::Transition);
        CHECK((seen[0]->menu && seen[0]->menu->kind == MenuKind::Start));
        for (size_t i = 1; i < seen.size(); i++) CHECK(seen[i]->mode == Mode::Overworld);
    }

    TEST_CASE("coming back from the bag reopens the start menu without flicker") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        open_start_menu(host);
        host.step(keys::A);   // BAG, the first item here
        REQUIRE(host.run_until([](auto& r) { return r.snapshot->screen == "CB2_BagMenuRun"; }, 120));
        CHECK(host.s().mode == Mode::Screen);
        for (int i = 0; i < 30; i++) host.step(0);

        std::vector<std::shared_ptr<const Snapshot>> seen{host.step(keys::B).snapshot};
        for (int i = 0; i < 80; i++) seen.push_back(host.step(0).snapshot);
        std::vector<Mode> modes;
        for (auto& s : seen) modes.push_back(s->mode);
        auto past_bag = std::find_if(modes.begin() + 1, modes.end(), [](Mode m) { return m != Mode::Screen; });
        CHECK(std::find(past_bag, modes.end(), Mode::Screen) == modes.end());
        CHECK(std::find(modes.begin(), modes.end(), Mode::Overworld) == modes.end());
        auto menu_at = std::find(modes.begin(), modes.end(), Mode::Menu);
        REQUIRE(menu_at != modes.end());
        CHECK(menu_at != modes.begin());
        CHECK(std::all_of(menu_at, modes.end(), [](Mode m) { return m == Mode::Menu; }));
        for (auto& s : seen)
            if (s->mode != Mode::Screen && s->fade.amount < 1) CHECK((s->menu && s->menu->kind == MenuKind::Start));
        CHECK(host.s().menu->cursor == 0);   // still on BAG
    }

    TEST_CASE("not saving goes back to the start menu") {
        auto hp = open(State::Littleroot);
        auto& host = *hp;
        open_start_menu(host);
        host.run_intent(Intent::choose(2));   // SAVE
        REQUIRE(
            host.run_until([](auto& r) { return r.snapshot->menu && r.snapshot->menu->kind == MenuKind::YesNo; }, 200));
        auto& s = host.s();
        CHECK(s.mode == Mode::Script);
        CHECK(s.screen == "save");
        REQUIRE(s.text);
        CHECK(s.text->full == "Would you like to save the game?");
        CHECK(s.menu->items == std::vector<std::string>{"YES", "NO"});
        REQUIRE(s.save_info);
        CHECK(s.save_info->location == "LITTLEROOT TOWN");
        std::vector<std::string> labels;
        for (auto& r : s.save_info->rows) labels.push_back(r.label);
        CHECK(labels == std::vector<std::string>{"PLAYER", "BADGES", "TIME"});   // no Pokédex yet
        CHECK(s.save_info->rows[0].value == player_name(host));
        CHECK(s.save_info->rows[1].value == "0");
        CHECK(host.run_intent(Intent::choose(1))->status == IntentStatus::Done);   // NO
        host.step(0);
        CHECK(host.s().mode == Mode::Menu);
        REQUIRE(host.s().menu);
        CHECK(host.s().menu->kind == MenuKind::Start);
        CHECK_FALSE(host.s().save_info);
        CHECK_FALSE(host.s().text);
    }

    TEST_CASE("saving is a dialogue over the field") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        open_start_menu(host);
        std::vector<std::shared_ptr<const Snapshot>> seen;
        auto yes_no = [&] { return host.s().menu && host.s().menu->kind == MenuKind::YesNo; };
        host.submit(Intent::choose(4));   // SAVE
        for (int i = 0; i < 200 && !yes_no(); i++) seen.push_back(host.step().snapshot);
        auto& s = host.s();
        CHECK(s.mode == Mode::Script);
        CHECK(s.screen == "save");
        REQUIRE(s.save_info);
        CHECK(s.save_info->location == "LITTLEROOT TOWN");
        std::vector<std::string> labels;
        for (auto& r : s.save_info->rows) labels.push_back(r.label);
        CHECK(labels == std::vector<std::string>{"PLAYER", "BADGES", "POKéDEX", "TIME"});
        CHECK(host.run_intent(Intent::choose(0))->status == IntentStatus::Done);   // YES
        for (int i = 0; i < 600 && host.s().mode != Mode::Overworld; i++) {
            seen.push_back(host.step().snapshot);
        // a first save asks nothing more; answer YES if the game asks to overwrite
            if (yes_no()) host.run_intent(Intent::choose(0));
            else if (host.s().text && host.s().text->waiting) host.run_intent(Intent::advance_text());
        }
        CHECK(host.s().mode == Mode::Overworld);
        for (auto& x : seen) CHECK(x->mode != Mode::Screen);
        std::string saved = player_name(host) + " saved the game.";
        CHECK(std::any_of(seen.begin(), seen.end(), [&](auto& x) { return x->text && x->text->full == saved; }));
    }

// -- encounters and battles ---------------------------------------------------------------------

    TEST_CASE("an encounter switches to screen mode and back") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        RomPlay play(host);
        play.cross(keys::Up, "ROUTE101");
        auto [a, b] = play.grass_pair();
        play.walk_to(a.first, a.second);
    // back and forth in the grass until something jumps out
        walk_in_grass(host, a, b, [&] { return host.s().mode != Mode::Overworld; }, false);
        CHECK(host.s().mode == Mode::Transition);
        auto start = host.run_until([](auto& r) { return event(r, EventKind::BattleStarted) != nullptr; }, 300);
        REQUIRE(start);
        CHECK(start->snapshot->mode == Mode::Screen);
        CHECK(start->snapshot->battle);
        play.settle();   // fight it out
        CHECK(host.s().mode == Mode::Overworld);
        CHECK(host.s().map_name == "ROUTE101");
    }

    TEST_CASE("a battle transition keeps the field through its intro") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        RomPlay play(host);
        play.cross(keys::Up, "ROUTE101");
        auto [a, b] = play.grass_pair();
        play.walk_to(a.first, a.second);
    // walk in the grass until the wild battle's transition starts
        walk_in_grass(host, a, b, [&] { return host.s().screen == "CB2_OverworldBasic"; }, true);
        REQUIRE(host.s().screen == "CB2_OverworldBasic");
    // up to the battle screen: the field stays (TRANSITION, map loaded) the whole time the game
    // still draws it, through the intro's flashes and the main effect
        std::vector<std::shared_ptr<const Snapshot>> frames{host.snapshot()};
        while (frames.size() < 400 && host.s().mode != Mode::Screen) frames.push_back(host.step(0).snapshot);
        REQUIRE(host.s().mode == Mode::Screen);
        frames.pop_back();
        bool flashed = false;
        std::vector<std::shared_ptr<const FieldComposite>> slice;
        for (auto& s : frames) {
            CHECK(s->mode == Mode::Transition);
            CHECK(s->map_loaded);
            CHECK(s->player);
            flashed |= s->fade.amount > 0;   // the intro's flashes
            if (s->field_composite) slice.push_back(s->field_composite);
        }
        CHECK(flashed);
    // the wild battle against a weaker Pokémon here is the slice transition: the game's screen
    // reworks the field, which the snapshot describes
        CHECK(slice.size() >= 10);
        REQUIRE(slice.size() <= 60);
    // the field slides away line by line: line 2 (an odd line's, scrolled left) shows the field
    // from further right every frame, all the way off the screen, and less of the field shows
    // each frame; the battle screen follows straight on
        std::vector<int> offsets, shown;
        for (auto& c : slice) {
            offsets.push_back(static_cast<int>(c->field[2 * 240 * 4]));
            int n = 0;
            for (int i = 0; i < c->width * c->height; i++) n += c->field[static_cast<size_t>(i) * 4 + 3] != 0;
            shown.push_back(n);
        }
        CHECK(std::is_sorted(offsets.begin(), offsets.end()));
        CHECK(offsets.front() == 0);
        CHECK(offsets.back() >= 232);
        CHECK(shown.front() == 240 * 160);
        CHECK(std::is_sorted(shown.rbegin(), shown.rend()));
        CHECK(shown.back() < 240 * 160 / 20);
        CHECK(host.run_until([](auto& r) { return r.snapshot->battle.has_value(); }, 300));
    }

// -- ledges -------------------------------------------------------------------------------------

    TEST_CASE("a ledge jump moves like the game, and only one way") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        RomPlay play(host);
        play.cross(keys::Up, "ROUTE101");
        play.walk_to(8, 5);   // above the upper ledge at (8, 6)
        play.face(keys::Down);
    // the coordinates move onto the ledge when the jump starts and on to the landing tile
    // halfway through, and the object's movement action says it is a jump the whole time
        using Seen = std::tuple<int, int, bool>;
        std::vector<Seen> seen{{8, 5, false}};
        for (int i = 0; i < 50; i++) {
            auto r = host.step(i < 4 ? keys::Down : 0);
            auto& p = player_object(*r.snapshot);
            if (seen.back() != Seen{p.x, p.y, p.jumping}) seen.push_back({p.x, p.y, p.jumping});
        }
        CHECK(seen == std::vector<Seen>{{8, 5, false}, {8, 6, true}, {8, 7, true}, {8, 7, false}});
    // and not back up
        for (int i = 0; i < 40; i++) host.step(keys::Up);
        for (int i = 0; i < 20; i++) host.step(0);
        CHECK(pos(host) == Pos{8, 7});
    }

// -- Oldale -------------------------------------------------------------------------------------

    TEST_CASE("a call on the PokéNav is read as a call") {
    // Match Call needs the PokéNav and trainers registered in it, hours into the game: the
    // finished game has both. The game calls by itself (TryStartMatchCall) outdoors, on a
    // step every so often, a third of the time.
        auto hp = rom_states::finished();
        auto& host = *hp;
        REQUIRE(host.s().mode == Mode::Overworld);

    // walk back and forth between two tiles with no encounters
        auto quiet = [&](int x, int y) {
            return defined_at(host.grid(), x, y) && collision_at(host.grid(), x, y) == 0 &&
                   !host.data().encounter.contains(behavior_at(host.grid(), x, y));
        };
        Pos a = pos(host), b = a;
        for (auto [dx, dy] : {Pos{-1, 0}, Pos{1, 0}, Pos{0, -1}})
            if (quiet(a.first + dx, a.second + dy)) {
                b = {a.first + dx, a.second + dy};
                break;
            }
        REQUIRE(b != a);
    // a step's check comes once per ten minutes on the game's clock, so try each from the
    // same moment, some frames later each time (the game draws a random number every frame)
        auto start = host.save_state();
        std::vector<std::shared_ptr<const Snapshot>> call;
        for (int attempt = 0; attempt < 60 && call.empty(); attempt++) {
            host.load_state(start);
            for (int f = 0; f < attempt * 3; f++) host.step(0);
            for (int step = 0; step < 12 && call.empty(); step++) {
                Pos target = pos(host) == a ? b : a;
                uint32_t key = target.first > pos(host).first     ? keys::Right
                               : target.first < pos(host).first   ? keys::Left
                               : target.second > pos(host).second ? keys::Down
                                                                  : keys::Up;
                for (int f = 0; f < 24; f++) {
                    auto r = host.step(host.s().mode == Mode::Overworld ? key : 0);
                    if (r.snapshot->text && r.snapshot->text->kind == TextKind::Call) {
                        call.push_back(r.snapshot);
                        break;
                    }
                }
            }
        }
        REQUIRE_FALSE(call.empty());
        host.step(0);
    // the "………………" first (sText_PokenavCallEllipsis), a character at a time, then a page prompt
        for (int i = 0; i < 600 && host.s().text && host.s().text->full.starts_with("…"); i++) {
            call.push_back(host.snapshot());
            if (host.s().text->waiting) host.step(keys::A), host.step(0);
            else host.step(0);
        }
        for (auto& s : call) {
            CHECK(s->mode == Mode::Script);
            REQUIRE(s->text);
            CHECK(s->text->kind == TextKind::Call);
            CHECK(s->text->full == "………………\n\n");
            CHECK(s->text->full.starts_with(s->text->shown));
        }
        CHECK(call.front()->text->shown.empty());
        CHECK(std::any_of(call.begin(), call.end(), [](auto& s) { return s->text->waiting; }));
    // then the caller's message, which waits for A at the end and the call hangs up
        REQUIRE(host.s().text);
        CHECK(host.s().text->kind == TextKind::Call);
    // SelectMatchCallMessage's for whichever registered trainer called: some words of its own
        CHECK(host.s().text->full.size() > 20);
        CHECK(host.s().text->full != "………………\n\n");
        CHECK(host.s().mode == Mode::Script);
        auto hang_up = host.run_intent(Intent::advance_text(true), 3000);
        CHECK(hang_up->status == IntentStatus::Done);
        REQUIRE(host.run_until([](const FrameResult& r) { return r.snapshot->mode == Mode::Overworld; }, 300));
        CHECK_FALSE(host.s().text);
    }

    TEST_CASE("entering a map slides its name in and out at the top") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        RomPlay play(host);
        CHECK_FALSE(host.s().map_popup);
        play.walk_to(10, 0);
    // walking across the connection: Route 101's name (region_map_sections.json), on wood
    // (sMapSectionToThemeId), slid down 2 of 40 pixels a frame, held, and slid back up
        std::vector<std::optional<MapPopup>> seen;
        bool crossed = false;
        for (int i = 0; i < 400; i++) {
            host.step(crossed ? 0 : keys::Up);
            crossed |= host.s().map_name == "ROUTE101";
            if (crossed) seen.push_back(host.s().map_popup);
        }
        REQUIRE(crossed);
        auto first = std::find_if(seen.begin(), seen.end(), [](auto& p) { return p.has_value(); });
        REQUIRE(first != seen.end());
        auto end = std::find_if(first, seen.end(), [](auto& p) { return !p.has_value(); });
        REQUIRE(end != seen.end());   // gone again before the frames ran out
        CHECK(std::none_of(end, seen.end(), [](auto& p) { return p.has_value(); }));
        std::vector<float> shown;
        for (auto it = first; it != end; ++it) {
            CHECK((*it)->name == "ROUTE 101");
            CHECK((*it)->theme == "wood");
            shown.push_back((*it)->shown);
        }
        auto top = std::max_element(shown.begin(), shown.end());
        CHECK(*top == doctest::Approx(1.0));
        CHECK(std::is_sorted(shown.begin(), top + 1));
        CHECK(std::is_sorted(top, shown.end(), std::greater<float>()));
        CHECK(shown.front() == 0.f);   // printed, still above the screen
        CHECK(shown.back() <= doctest::Approx(2 / 40.0));
        auto held = std::count_if(shown.begin(), shown.end(), [](float f) { return f == 1.f; });
        CHECK(held >= 120);   // STATE_WAIT: two seconds
        CHECK(held <= 122);
        auto sliding = std::count_if(shown.begin(), shown.end(), [](float f) { return f > 0 && f < 1; });
        CHECK(sliding == 2 * 19);   // 2 pixels a frame, in and out

    // a building with show_map_name false has none; coming back out names the town
        play.cross(keys::Up, "OLDALE_TOWN");
        play.warp(6, 16, keys::Up, "OLDALE_TOWN_POKEMON_CENTER_1F");
        bool popup = false;
        for (int i = 0; i < 200; i++) popup |= host.step().snapshot->map_popup.has_value();
        CHECK_FALSE(popup);
        play.warp(7, 8, keys::Down, "OLDALE_TOWN");
        std::string name;
        for (int i = 0; i < 200 && name.empty(); i++)
            if (auto& p = host.step().snapshot->map_popup) name = p->name;
        CHECK(name == "OLDALE TOWN");
    }

    TEST_CASE("Route 104 has both pond and ocean surfaces on surfable tiles") {
        const auto& d = bpee();
        RomImage rom = rom_image();
        auto grid = GridReader(d).load(rom, 0, 19);
        REQUIRE(grid);
    // Route104/map.bin and the General tileset's metatile attributes.
        auto surface = [&](int x, int y) {
            int beh = grid->behavior_at(x + grid->offset, y + grid->offset);
            CHECK(d.surfable.contains(beh));
            return Game::of(d).tiles.of_behavior(beh);
        };
        CHECK(surface(19, 12) == TileClass::Pond);
        CHECK(surface(10, 65) == TileClass::Ocean);
    }

    TEST_CASE("objects: all eight gyms line up with their door warps and gym sign events") {
        RomImage rom = rom_image();
        const auto& d = bpee();
        GridReader reader(d);
    // Group 0, warp_events and bg_events in each town's map.json.
        struct Gym {
            int map, door_x, door_y, sign_x, sign_y;
        };
        for (auto [map, dx, dy, sx, sy] :
             {Gym{0, 15, 8, 17, 10}, Gym{2, 8, 5, 11, 6}, Gym{3, 27, 19, 23, 19}, Gym{4, 22, 11, 26, 10},
              Gym{6, 38, 9, 34, 9}, Gym{7, 31, 32, 33, 34}, Gym{11, 8, 17, 11, 16}, Gym{12, 5, 15, 7, 15}}) {
            CAPTURE(map);
            auto grid = reader.load(rom, 0, map);
            REQUIRE(grid);
            auto objects = Game::of(d).objects.find(*grid, d.maps.at({0, map}), 0);
            auto gym = check_building_with_door(objects, "gym", dx, dy);
            CHECK(gym.width == 6);
            CHECK(gym.height == 5);
            CHECK(gym.x + 3 == dx);
            auto signs = of_type(objects, "gym_sign");
            REQUIRE(signs.size() == 1);
            CHECK(signs[0].width == 1);
            CHECK(signs[0].height == 2);
            CHECK(signs[0].x == sx);
            CHECK(signs[0].y + 1 == sy);
        }
    }

    TEST_CASE("objects: four land boulder corners identify one terrain footprint") {
        RomImage rom = rom_image();
        const auto& d = bpee();
        GridReader reader(d);
        const auto& objects = Game::of(d).objects;
        struct Boulder {
            int map, x, y;
        };
        for (auto [map, x, y] : {
                 Boulder{26, 11, 45},           // Route 111 desert
                 Boulder{27, 25, 8},  // Route 112
                 Boulder{29, 22, 38},    // Route 114 grass
                 Boulder{30, 29, 40},    // Route 115 cliff plateau
                 Boulder{35, 3, 50},           // Route 120 grass
             }) {
            CAPTURE(map);
            auto grid = reader.load(rom, 0, map);
            REQUIRE(grid);
            auto found = objects.find(*grid, d.maps.at({0, map}));
            if (map == 30) {
                // the one-tile rock beside it, 0x255, is no part of a boulder
                for (const auto& o : found)
                    if (o.covers(28, 38)) CHECK(o.type == "stone.pale");
            }
            int covering = 0;
            for (const auto& o : found) {
                if (!o.covers(x, y)) continue;
                ++covering;
                CHECK(o.type == "boulder");
                CHECK((o.x == x && o.y == y && o.width == 2 && o.height == 2 && !o.fragment));
            }
            CHECK(covering == 1);
        }
    }

    TEST_CASE("sea rock footprints stay level including those crossing a map connection") {
        RomImage rom = rom_image();
        const auto& d = bpee();
        GridReader reader(d);
        const auto& objects = Game::of(d).objects;
        const Heights heights = Heights::parse(bpee_heights_json);
        int complete = 0, split = 0;
        for (const auto& [id, name] : d.maps) {
            const auto* map = heights.map(name);
            if (!map) continue;
            auto grid = reader.load(rom, id.first, id.second);
            REQUIRE(grid);
            for (const auto& o : objects.find(*grid, name)) {
                if (o.type != "sea_rock" || o.fragment || !map->inside(o.x, o.y)) continue;
                INFO(name << " " << o.x << "," << o.y);
                int level = map->at(o.x, o.y);
                for (int dy : {0, 1})
                    for (int dx : {0, 1}) CHECK(heights.at(name, o.x + dx, o.y + dy) == level);
                if (map->inside(o.x + 1, o.y + 1)) ++complete;
                else ++split;
            }
        }
    // Count complete General rock patterns in the outdoor layouts, excluding margins.
        CHECK(complete == 1017);
        CHECK(split > 0);
    }

    TEST_CASE("objects: General planter pairs beside the Petalburg house and at the Battle Frontier") {
        RomImage rom = rom_image();
        const auto& d = bpee();
        GridReader reader(d);
        const auto& objects = Game::of(d).objects;
    // Count 0x007 cells in each layout's map.bin, excluding connection margins.
        auto planters = [&](int group, int num) {
            auto grid = reader.load(rom, group, num);
            REQUIRE(grid);
            auto [w, h] = grid->map_bounds();
            std::set<Pos> cells;
            for (const auto& o : objects.find(*grid, d.maps.at({group, num}))) {
                if (o.type != "planter" || o.x < 0 || o.y < 0 || o.x >= w || o.y >= h) continue;
                CHECK(grid->drawn_metatile_at(o.x, o.y) == 0x007);
                CHECK(cells.emplace(o.x, o.y).second);
            }
            return cells;
        };
        const std::set<Pos> garden{{23, 22}, {24, 22}, {23, 23}, {24, 23}};
        CHECK(planters(0, 0) == garden);
        CHECK(planters(26, 4).size() == 3);
        CHECK(planters(26, 14).size() == 9);
    }

    TEST_CASE("objects: Petalburg's blocked scenery has complete models") {
        RomImage rom = rom_image();
        const auto& d = bpee();
        auto grid = GridReader(d).load(rom, 0, 0);
        REQUIRE(grid);
        const auto& catalog = Game::of(d).objects;
        auto objects = catalog.find(*grid, "PETALBURG_CITY");
    // A tree shares the Mart's roof row. A roof alone would still cover both cells.
        CHECK(std::any_of(objects.begin(), objects.end(),
                          [](const auto& o) { return o.type == "tree" && !o.fragment && o.x == 26 && o.y == 8; }));
        auto [width, height] = grid->map_bounds();
        for (int y = 0; y < height; ++y) {
            for (int x = 0; x < width; ++x) {
                if (!collision_at(*grid, x, y)) continue;
                CAPTURE(x);
                CAPTURE(y);
                CHECK(std::any_of(objects.begin(), objects.end(), [&](const ObjectInstance& o) {
                    return o.covers(x, y) && !o.fragment && !catalog.type(o.type)->drawn_as<Crate>();
                }));
            }
        }
    }

    TEST_CASE("objects: the tree row behind Wally's house and Petalburg Gym") {
        RomImage rom = rom_image();
        const auto& d = bpee();
        auto grid = GridReader(d).load(rom, 0, 0);
        REQUIRE(grid);
    // PetalburgCity/map.bin, rows 0 and 1. The trunk pairs change at both
    // ends of the hedge and again where the staggered trees meet the pond.
        std::set<int> trunks;
        for (const auto& o : Game::of(d).objects.find(*grid, "PETALBURG_CITY")) {
            if (o.y < 0 || o.y > 1 || o.x < 4 || o.x > 19) continue;
            CAPTURE(o.x);
            CHECK(o.type == "tree");
            CHECK_FALSE(o.fragment);
            CHECK(o.y == 0);
            CHECK(o.width == 2);
            CHECK(o.height == 2);
            CHECK(trunks.insert(o.x).second);
        }
        const std::set<int> expected{4, 6, 8, 10, 12, 14, 16, 18};
        CHECK(trunks == expected);
    }

    TEST_CASE("objects: Petalburg's garden hedges follow the blocked rows beside the gym and houses") {
        RomImage rom = rom_image();
        const auto& d = bpee();
        auto grid = GridReader(d).load(rom, 0, 0);
        REQUIRE(grid);
        auto hedges = of_type(Game::of(d).objects.find(*grid, "PETALBURG_CITY"), "hedge");
    // PetalburgCity/map.bin. Only the left of the two parallel rows turns at the sign.
        REQUIRE(hedges.size() == 44);
        auto links = [&](int x, int y) {
            auto it = std::find_if(hedges.begin(), hedges.end(), [&](const auto& o) { return o.x == x && o.y == y; });
            REQUIRE(it != hedges.end());
            return it->connections;
        };
        using O = ObjectInstance;
    // Both roof rows hide the middle of continuous hedges.
        for (auto [x, y, end] : {std::tuple{4, 2, 10}, std::tuple{18, 21, 25}}) {
            CHECK(links(x, y) == (O::South | O::East));
            for (int i = x + 1; i < end; ++i) CHECK(links(i, y) == (O::West | O::East));
            CHECK(links(end, y) == (O::West | O::South));
        }
        CHECK(links(11, 4) == O::South);
        for (int y = 5; y <= 8; ++y) {
            CHECK(links(10, y) == (O::North | O::South));
            CHECK(links(11, y) == (O::North | O::South));
        }
        CHECK(links(9, 9) == O::East);
        CHECK(links(10, 9) == (O::West | O::North));
        CHECK(links(11, 9) == O::North);
        CHECK(links(25, 26) == O::North);
    }

    TEST_CASE("objects: Petalburg's two small houses and Wally's wider house") {
        RomImage rom = rom_image();
        const auto& d = bpee();
        auto grid = GridReader(d).load(rom, 0, 0);  // PETALBURG_CITY
        REQUIRE(grid);
        auto objects = Game::of(d).objects.find(*grid, "PETALBURG_CITY", 0);
        auto houses = of_type(objects, "house.petalburg");
        std::erase_if(houses, [](const ObjectInstance& o) { return o.fragment; });
        REQUIRE(houses.size() == 2);
    // Warp positions from PetalburgCity/map.json. Only Wally's door is centred.
        auto wide = check_building_with_door(objects, "house.petalburg.wide", 7, 5);
        CHECK(wide.width == 5);
        CHECK(wide.height == 4);
        CHECK(wide.x + 2 == 7);
        for (auto [x, y] : {Pos{10, 19}, Pos{20, 24}}) {
            CHECK(std::any_of(houses.begin(), houses.end(), [&](const auto& h) {
                return !h.fragment && h.width == 4 && h.height == 4 && h.x + 1 == x && h.y + 3 == y;
            }));
        }
    }

    TEST_CASE("objects: Oldale's buildings") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        RomPlay play(host);
        play.cross(keys::Up, "ROUTE101");
        play.cross(keys::Up, "OLDALE_TOWN");
        auto objects = Game::of(host.data()).objects.find(host.grid(), "OLDALE_TOWN", 6);
    // each where its door is (the decomp's warps)
        check_building_with_door(objects, "pokemon_center", 6, 16);
        check_building_with_door(objects, "poke_mart", 14, 6);
        CHECK(of_type(objects, "house.oldale").size() == 2);
    }

    TEST_CASE("objects: Rustboro's lamp posts, each a head over a blocked post") {
    // data/layouts/RustboroCity/map.bin: every lamp is its head (metatile 0x212, or 0x213 at
    // (15, 17), over other paving) on the tile above its post (0x21a). The post's tile is
    // blocked; the head's is walkable, drawn over people who pass behind the lamp. By post:
        const std::set<Pos> posts{{19, 16}, {22, 16}, {8, 18},  {15, 18}, {9, 20},  {14, 20},
                                  {19, 24}, {22, 24}, {19, 31}, {22, 31}, {19, 38}, {22, 38},
                                  {19, 45}, {22, 45}, {29, 49}, {14, 55}, {17, 55}};
        RomImage rom = rom_image();
        const auto& d = bpee();
        auto grid = GridReader(d).load(rom, 0, 3);
        REQUIRE(grid);
        REQUIRE(d.maps.at({0, 3}) == "RUSTBORO_CITY");
        const ObjectMap& objects = Game::of(d).objects;
        auto lamps = of_type(objects.find(*grid, "RUSTBORO_CITY", 0), "lamppost");
        std::set<Pos> found;
        for (const auto& o : lamps) {
            CAPTURE(o.x);
            CAPTURE(o.y);
            CHECK_FALSE(o.fragment);
            CHECK(o.width == 1);
            CHECK(o.height == 2);
            CHECK(collision_at(*grid, o.x, o.y) == 0);
            CHECK(collision_at(*grid, o.x, o.y + 1) != 0);
        // the head is a part of the lamp too (the 2D view asks)
            const std::string* head = objects.part(*grid, o.x + grid->offset, o.y + grid->offset);
            REQUIRE(head);
            CHECK(*head == "lamppost");
            found.insert({o.x, o.y + 1});
        }
        CHECK(lamps.size() == posts.size());
        CHECK(found == posts);
    // drawn with its model, standing on the post's tile
        const ObjectType* type = objects.type("lamppost");
        REQUIRE(type);
        REQUIRE(type->placement());
        CHECK(type->placement()->at.first == doctest::Approx(0.5f));
        CHECK(type->placement()->at.second == doctest::Approx(1.5f));
        CHECK(type->placement()->ground(1, 2) == std::pair{0, 1});
    }

    TEST_CASE("objects: Route 105's blocked open sea is just water") {
        // data/layouts/Route105/map.bin: the sea past the route's west edge is the border block,
        // open water (General 0x170) the game blocks; the island's trees (Dewford 0x243, blocked,
        // at (14, 43)) still stand
        RomImage rom = rom_image();
        Data d = Data::parse(bpee_json);
        GridReader reader(d);
        std::pair<int, int> id{-1, -1};
        for (const auto& [k, name] : d.maps)
            if (name == "ROUTE105") id = k;
        auto g = reader.load(rom, id.first, id.second);
        REQUIRE(g);
        const int margin = 6;
        REQUIRE(g->drawn_metatile(g->offset - 1, g->offset + 40) == 0x170);
        CHECK(g->collision(g->offset - 1, g->offset + 40) != 0);
        // past the buffer the game still draws it: the 3D view's open sea goes on there
        CHECK(g->drawn_behavior(-5, g->offset + 40) == d.behavior("MB_OCEAN_WATER"));
        auto found = Game::of(d).objects.find(*g, "ROUTE105", margin);
        CHECK(std::none_of(found.begin(), found.end(), [](auto& o) { return o.x < 0; }));
        CHECK(std::any_of(found.begin(), found.end(), [](auto& o) { return o.covers(14, 43); }));
    }

    TEST_CASE("objects: Route 104's stairs down to the beach") {
    // data/layouts/Route104/map.bin: two flights in the cliff above the beach, each metatile
    // 0x0AF (the left end, with the cliff's shadow on it) then 0x0CF, at (16, 54) and (28, 70)
        RomImage rom = rom_image();
        Data d = Data::parse(bpee_json);
        GridReader reader(d);
        std::pair<int, int> id{-1, -1};
        for (const auto& [k, name] : d.maps)
            if (name == "ROUTE104") id = k;
        auto g = reader.load(rom, id.first, id.second);
        REQUIRE(g);
        const ObjectMap& map = Game::of(d).objects;
        auto steps = of_type(map.find(*g, "ROUTE104"), "stairs");
        REQUIRE(steps.size() == 4);
        for (auto [x, y] : {std::pair{16, 54}, std::pair{17, 54}, std::pair{28, 70}, std::pair{29, 70}}) {
            CAPTURE(x);
            CHECK(std::count_if(steps.begin(), steps.end(),
                                [&](auto& o) { return o.covers(x, y) && o.width == 1 && o.height == 1; }) == 1);
        }
    // people stand halfway up them
        CHECK(map.type("stairs")->stand_height == doctest::Approx(0.5f));
        CHECK(map.type("stairs")->risers.size() == 2);
    }

    TEST_CASE("objects: Route 104's dock and the bridge over its pond") {
    // data/layouts/Route104/map.bin, Rustboro's secondary tileset: the dock west of Mr.
    // Briney's cottage, 0x33d 0x26e 0x26e 0x32e over 0x345 0x26d 0x26d 0x336 at (11-14, 51-52),
    // its tip (x 11) blocked water; and the bridge over the pond north of Petalburg Woods: two
    // tiles wide down from (24, 9) (0x350 0x351, then 0x34e 0x34f) to row 16 (0x346 0x347),
    // east along rows 15-16 (0x344 over 0x34c) and down again from (30, 15) to row 21
        RomImage rom = rom_image();
        Data d = Data::parse(bpee_json);
        GridReader reader(d);
        std::pair<int, int> id{-1, -1};
        for (const auto& [k, name] : d.maps)
            if (name == "ROUTE104") id = k;
        auto g = reader.load(rom, id.first, id.second);
        REQUIRE(g);
        const ObjectMap& map = Game::of(d).objects;
        std::set<Pos> expected;
        auto block = [&](int x0, int y0, int x1, int y1) {
            for (int y = y0; y <= y1; y++)
                for (int x = x0; x <= x1; x++) expected.insert({x, y});
        };
        block(11, 51, 14, 52);   // the dock
        block(24, 9, 25, 16);    // the bridge
        block(26, 15, 29, 16);
        block(30, 15, 31, 21);
        std::set<Pos> found;
        for (const auto& o : of_type(map.find(*g, "ROUTE104"), "bridge")) {
            CAPTURE(o.x);
            CAPTURE(o.y);
            CHECK(o.width == 1);
            CHECK(o.height == 1);
            CHECK(found.insert({o.x, o.y}).second);
            CHECK(o.piece == (o.x == 11 ? "half" : ""));   // the dock's tip: 0x33d and 0x345
        }
        CHECK(found == expected);
        // people walk on all of it but the dock's tip; the bridge is over pond water, which
        // people surf under
        CHECK(collision_at(*g, 11, 51) != 0);
        CHECK(collision_at(*g, 12, 51) == 0);
        CHECK(behavior_at(*g, 24, 12) == d.behavior("MB_REFLECTION_UNDER_BRIDGE"));
        CHECK(collision_at(*g, 24, 12) == 0);
        const ObjectType* type = map.type("bridge");
        REQUIRE(type);
        CHECK(type->ground == ObjectType::Ground::Bridge);
        CHECK(type->stand_height > 0);
        const auto* planks = type->drawn_as<PlanksModel>();
        REQUIRE(planks);
        CHECK(planks->across == "planks");
        CHECK(planks->waterline == "ripples");
        CHECK(planks->across_low == "planks_low");
    }

    TEST_CASE("objects: the log bridges of Routes 119 and 120") {
        // data/layouts/Route119 and Route120/map.bin, Fortree's secondary tileset: two rows
        // of planks each, 0x210 to 0x21f and their kin
        RomImage rom = rom_image();
        Data d = Data::parse(bpee_json);
        GridReader reader(d);
        const ObjectMap& map = Game::of(d).objects;
        struct Span {
            const char* map;
            int x0, x1, y;
        };
        std::map<std::string, std::set<Pos>> expected, found;
        for (const Span& b :
             {Span{"ROUTE119", 14, 22, 33}, {"ROUTE119", 7, 33, 84}, {"ROUTE120", 8, 27, 15}, {"ROUTE120", 23, 32, 67}})
            for (int x = b.x0; x <= b.x1; x++)
                for (int y : {b.y, b.y + 1}) expected[b.map].insert({x, y});
        for (const auto& [name, tiles] : expected) {
            CAPTURE(name);
            std::pair<int, int> id{-1, -1};
            for (const auto& [k, n] : d.maps)
                if (n == name) id = k;
            auto g = reader.load(rom, id.first, id.second);
            REQUIRE(g);
            for (const auto& o : of_type(map.find(*g, name), "bridge.logs")) found[name].insert({o.x, o.y});
            CHECK(found[name] == tiles);
            // every tile of two levels is one of theirs, and each has a deck
            for (int y = 0; y < g->map_bounds().second; y++)
                for (int x = 0; x < g->map_bounds().first; x++)
                    if (elevation_at(*g, x, y) == 15) CHECK(tiles.contains({x, y}));
            for (auto [x, y] : tiles) CHECK(Game::of(d).heights.deck_at(name, x, y));
        }
    }

    TEST_CASE("objects: Fortree's tree houses, rope bridges and giant trees") {
        RomImage rom = rom_image();
        Data d = Data::parse(bpee_json);
        const Game& game = Game::of(d);
        std::pair<int, int> id{-1, -1};
        for (const auto& [k, n] : d.maps)
            if (n == "FORTREE_CITY") id = k;
        auto g = GridReader(d).load(rom, id.first, id.second);
        REQUIRE(g);
        REQUIRE(g->map_bounds() == Pos{40, 20});
        const auto objects = game.objects.find(*g, "FORTREE_CITY");
        auto places = [&](const std::string& type, const std::string& piece) {
            std::set<Pos> out;
            for (const auto& o : of_type(objects, type))
                if (o.piece == piece && !o.fragment) out.insert({o.x, o.y});
            return out;
        };
        // the doors of FortreeCity/map.json's warps to HOUSE1 to HOUSE5 and the DECORATION_SHOP
        const std::set<Pos> doors = {{10, 3}, {17, 3}, {25, 3}, {32, 2}, {12, 13}, {37, 13}};
        CHECK(places("treehouse", "house") == doors);
        // each has the back of its platform behind the door, and a ladder where people walk up
        // (data/layouts/FortreeCity/map.bin: 0x245 over 0x24d; the second house has none)
        std::set<Pos> backs;
        for (auto [x, y] : doors) backs.insert({x - 2, y - 1});
        CHECK(places("treehouse.platform", "back") == backs);
        CHECK(places("treehouse.ladder", "ramp") == std::set<Pos>{{10, 5}, {25, 5}, {32, 5}, {12, 15}, {37, 15}});
        // the bridges along y 4 and 14: 0x24e over grass and 0x256 over the trees
        std::set<Pos> slats;
        for (int x : {13, 14, 20, 21, 22, 28, 29}) slats.insert({x, 4});
        for (int x = 15; x <= 34; x++) slats.insert({x, 14});
        CHECK(places("bridge.rope", "") == slats);
        CHECK(places("tree.fortree", "tall") == std::set<Pos>{{13, 7}, {29, 7}});
        CHECK(places("tree.fortree", "low") == std::set<Pos>{{2, 2}, {15, 17}, {28, 18}});
        // the town is one level: its ground is at elevation 3 everywhere, and everything at 4
        // (or 15, where people pass under) is a deck two tiles up
        for (int y = 0; y < g->map_bounds().second; y++)
            for (int x = 0; x < g->map_bounds().first; x++) {
                CAPTURE(x);
                CAPTURE(y);
                CHECK(game.heights.at("FORTREE_CITY", x, y) == 0);
                const int elevation = elevation_at(*g, x, y);
                if (collision_at(*g, x, y) != 0 || (elevation != 4 && elevation != 15)) continue;
                const auto deck = game.heights.deck_at("FORTREE_CITY", x, y);
                REQUIRE(deck);
                CHECK(deck->height == 4);   // half-steps
            }
    }

    TEST_CASE("the Pokémon Center has its own room") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        RomPlay play(host);
        play.cross(keys::Up, "ROUTE101");
        play.cross(keys::Up, "OLDALE_TOWN");
        play.warp(6, 16, keys::Up, "OLDALE_TOWN_POKEMON_CENTER_1F");
        CHECK(host.grid().map_bounds() == Pos{14, 9});
        CHECK(pos(host) == Pos{7, 8});   // warp 0, the right of the mat
        CHECK(std::any_of(host.s().objects.begin(), host.s().objects.end(),
                          [](auto& o) { return o.gfx == "NURSE" && o.x == 7 && o.y == 2; }));
        CHECK(behavior_at(host.grid(), 6, 8) == host.data().behavior("MB_SOUTH_ARROW_WARP"));
        CHECK(collision_at(host.grid(), 7, 3) == 1);   // the counter
    }

    TEST_CASE("the PC's menus are read with their labels") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        RomPlay play(host);
        play.cross(keys::Up, "ROUTE101");
        play.cross(keys::Up, "OLDALE_TOWN");
        play.warp(6, 16, keys::Up, "OLDALE_TOWN_POKEMON_CENTER_1F");
    // the PC is the counter tile with MB_PC (the layout's metatile)
        std::optional<Pos> pc;
        for (int y = 0; y < 9 && !pc; y++)
            for (int x = 0; x < 14 && !pc; x++)
                if (behavior_at(host.grid(), x, y) == host.data().behavior("MB_PC")) pc = Pos{x, y};
        REQUIRE(pc);
        play.walk_to(pc->first, pc->second + 1);
        auto use = host.run_intent(Intent::interact_at(pc->first, pc->second));
        REQUIRE(use->status == IntentStatus::Done);
        auto text_until_menu = [&](const std::string& kind) {
            host.run_intent(Intent::advance_text(true));
            REQUIRE(host.run_until(
                [&](const FrameResult& r) { return r.snapshot->menu && menu_name(*r.snapshot->menu) == kind; }, 300));
            for (int i = 0; i < 10; i++) host.step();   // let the menu take input
            return *host.s().menu;
        };
        auto check_window = [](const MenuInfo& m) {
            CHECK(m.left >= 0);
            CHECK(m.top >= 0);
            CHECK(m.left + m.width <= 30);
            CHECK(m.top + m.height <= 20);
            CHECK(m.height == 2 * static_cast<int>(m.items.size()));   // a line is 2 tiles
        };
        std::string player = player_name(host);

    // "Which PC should be accessed?" (data/scripts/pc.inc), CreatePCMultichoice's list
        auto which = text_until_menu("multichoice");
        CHECK(which.items == std::vector<std::string>{"SOMEONE’S PC", player + "’s PC", "LOG OFF"});
        CHECK(which.left == 1);   // CreateWindowFromRect(0, 0, ...): the inside starts a tile in
        CHECK(which.top == 1);
        REQUIRE(host.s().text);   // the question, though the menu put the player's PC's name in gStringVar4
        CHECK(host.s().text->full == "Which PC should be accessed?");
        check_window(which);

    // the Pokémon Storage System: sMainMenuTexts, and the option under the cursor described
        REQUIRE(host.run_intent(Intent::choose(0))->status == IntentStatus::Done);
        auto storage = text_until_menu("pc_storage");
        CHECK(storage.items ==
              std::vector<std::string>{"WITHDRAW POKéMON", "DEPOSIT POKéMON", "MOVE POKéMON", "MOVE ITEMS", "SEE YA!"});
        CHECK(storage.cursor == 0);
        check_window(storage);
        REQUIRE(host.s().text);
        CHECK(host.s().text->full == "Move POKéMON stored in BOXES to\nyour party.");
        CHECK(host.s().mode == Mode::Script);
        for (int i = 0; i < 3; i++) host.step(keys::Down);
        for (int i = 0; i < 10; i++) host.step(0);
        CHECK(host.s().menu->cursor == 1);
        CHECK(host.s().text->full == "Store POKéMON in your party in BOXES.");

    // SEE YA! goes back to the PC list; the player's PC has its own menu, then item storage
        REQUIRE(host.run_intent(Intent::choose(4))->status == IntentStatus::Done);
        REQUIRE(host.run_until(
            [](const FrameResult& r) { return r.snapshot->menu && r.snapshot->menu->kind == MenuKind::Multichoice; },
            300));
        for (int i = 0; i < 10; i++) host.step();
        REQUIRE(host.run_intent(Intent::choose(1))->status == IntentStatus::Done);
        auto player_pc = text_until_menu("player_pc");
        CHECK(player_pc.items ==
              std::vector<std::string>{"ITEM STORAGE", "MAILBOX", "TURN OFF"});   // sPlayerPC_OptionOrder
        check_window(player_pc);
        REQUIRE(host.run_intent(Intent::choose(0))->status == IntentStatus::Done);
        REQUIRE(host.run_until(
            [](const FrameResult& r) { return r.snapshot->menu && menu_name(*r.snapshot->menu) == "item_storage"; },
            300));
        auto items = *host.s().menu;
        CHECK(items.items == std::vector<std::string>{"WITHDRAW ITEM", "DEPOSIT ITEM", "TOSS ITEM", "CANCEL"});
        check_window(items);
        REQUIRE(host.s().text);
        CHECK(host.s().text->full == "Take out items from the PC.");
    }

    TEST_CASE("the Mart has its own room") {
        auto hp = open(State::RunningShoes);
        auto& host = *hp;
        RomPlay play(host);
        play.cross(keys::Up, "ROUTE101");
        play.cross(keys::Up, "OLDALE_TOWN");
        play.warp(14, 6, keys::Up, "OLDALE_TOWN_MART");
        CHECK(host.grid().map_bounds() == Pos{11, 8});
        CHECK(pos(host) == Pos{3, 7});   // warp 0
        CHECK(std::any_of(host.s().objects.begin(), host.s().objects.end(),
                          [](auto& o) { return o.gfx == "MART_EMPLOYEE"; }));
    }
}

namespace {

/// The moves of the Pokémon in a party slot (0 for an empty one). struct Pokemon (100 bytes):
/// personality and OT id, then 48 bytes of four 12-byte substructs, XORed with
/// personality ^ otId and in an order chosen by personality % 24; the attacks are the moves
/// (include/pokemon.h, src/pokemon.c GetSubstruct).
std::array<int, 4> party_moves(GameHost& host, int slot) {
    static const char* orders[24] = {"GAEM", "GAME", "GEAM", "GEMA", "GMAE", "GMEA", "AGEM", "AGME",
                                     "AEGM", "AEMG", "AMGE", "AMEG", "EGAM", "EGMA", "EAGM", "EAMG",
                                     "EMGA", "EMAG", "MGAE", "MGEA", "MAGE", "MAEG", "MEGA", "MEAG"};
    auto& c = host.core();
    uint32_t m = host.data().symbol("gPlayerParty") + static_cast<uint32_t>(slot * 100);
    uint32_t pid = c.u32(m), key = pid ^ c.u32(m + 4);
    if (!pid) return {};
    auto attacks = m + 0x20 + static_cast<uint32_t>(std::string(orders[pid % 24]).find('A') * 12);
    uint32_t w0 = c.u32(attacks) ^ key, w1 = c.u32(attacks + 4) ^ key;
    return {int(w0 & 0xFFFF), int(w0 >> 16), int(w1 & 0xFFFF), int(w1 >> 16)};
}

/// The species of the Pokémon in a party slot: the first u16 of its growth substruct.
int party_species(GameHost& host, int slot) {
    static const char* orders[24] = {"GAEM", "GAME", "GEAM", "GEMA", "GMAE", "GMEA", "AGEM", "AGME",
                                     "AEGM", "AEMG", "AMGE", "AMEG", "EGAM", "EGMA", "EAGM", "EAMG",
                                     "EMGA", "EMAG", "MGAE", "MGEA", "MAGE", "MAEG", "MEGA", "MEAG"};
    auto& c = host.core();
    uint32_t m = host.data().symbol("gPlayerParty") + static_cast<uint32_t>(slot * 100);
    uint32_t pid = c.u32(m), key = pid ^ c.u32(m + 4);
    auto growth = m + 0x20 + static_cast<uint32_t>(std::string(orders[pid % 24]).find('G') * 12);
    return static_cast<int>((c.u32(growth) ^ key) & 0xFFFF);
}

/// Press a key as a person does: 4 frames on, 4 off.
void tap(GameHost& host, uint32_t key) {
    for (int i = 0; i < 4; i++) host.step(key);
    for (int i = 0; i < 4; i++) host.step(0);
}

/// Open the map to pick where to fly to, in a finished game. Returns the party slot that flies.
int open_fly_map(GameHost& host) {
    // the party menu (the start menu's POKéMON), the Pokémon that knows FLY (include/constants/
    // moves.h: MOVE_FLY 19), and FLY in its menu: SUMMARY first, then its field moves in the
    // order it knows them (SetPartyMonFieldSelectionActions; src/party_menu.c sFieldMoves)
    constexpr int Fly = 19;
    const std::set<int> field_moves{15, 148, 249, 70, 57, 19, 291, 127, 100, 91, 290, 208, 135, 230};
    int slot = -1, item = 1;
    for (int i = 0; i < 6 && slot < 0; i++) {
        auto moves = party_moves(host, i);
        if (std::find(moves.begin(), moves.end(), Fly) == moves.end()) continue;
        slot = i;
        for (int m : moves) {
            if (m == Fly) break;
            item += field_moves.count(m);
        }
    }
    REQUIRE(slot >= 0);
    auto wait_for = [&](const std::string& screen) {
        return host.run_until([&](const FrameResult& r) { return r.snapshot->screen == screen; }, 600).has_value();
    };
    open_start_menu(host);
    REQUIRE(host.s().menu->items[1] == "POKéMON");
    host.run_intent(Intent::choose(1));
    REQUIRE(wait_for("CB2_UpdatePartyMenu"));
    for (int i = 0; i < 40; i++) host.step(0);
    for (int i = 0; i < slot; i++) tap(host, keys::Down);
    tap(host, keys::A);
    for (int i = 0; i < 20; i++) host.step(0);
    for (int i = 0; i < item; i++) tap(host, keys::Down);
    tap(host, keys::A);
    REQUIRE(wait_for("CB2_FlyMap"));
    for (int i = 0; i < 60; i++) host.step(0);
    return slot;
}

/// Fly to a town, by its square on the map (src/data/region_map/region_map_sections.json).
void fly_to(GameHost& host, int x, int y, const std::string& map) {
    open_fly_map(host);
    // counted from the map's top left corner, which the cursor stops at
    for (int i = 0; i < 16; i++) tap(host, keys::Up);
    for (int i = 0; i < 28; i++) tap(host, keys::Left);
    for (int i = 0; i < x; i++) tap(host, keys::Right);
    for (int i = 0; i < y; i++) tap(host, keys::Down);
    tap(host, keys::A);
    REQUIRE(host.run_until(
        [&](const FrameResult& r) {
            return r.snapshot->map_name == map && r.snapshot->mode == Mode::Overworld && !r.snapshot->fly;
        },
        2000));
}

}  // namespace

TEST_CASE("flying takes off on a bird and lands with it") {
    auto hp = rom_states::finished();
    auto& host = *hp;
    std::string from = host.s().map_name;
    int slot = open_fly_map(host);
    // up the map until a place the player has been to, and fly there
    for (int t = 0; t < 12 && host.s().screen == "CB2_FlyMap"; t++) {
        tap(host, keys::Up);
        tap(host, keys::A);
        for (int i = 0; i < 4 && host.s().screen == "CB2_FlyMap"; i++) host.step(0);
    }
    REQUIRE(host.s().screen != "CB2_FlyMap");

    std::vector<std::shared_ptr<const Snapshot>> out, in;
    std::string to;
    for (int f = 0; f < 1200 && !(to.size() && host.s().mode == Mode::Overworld && !host.s().fly); f++) {
        auto r = host.step(0);
        if (!r.snapshot->fly) continue;
        (r.snapshot->fly->phase == "out" ? out : in).push_back(r.snapshot);
        if (r.snapshot->fly->phase == "in") to = r.snapshot->map_name;
    }
    REQUIRE(out.size() > 0);
    REQUIRE(in.size() > 0);
    CHECK(out.front()->map_name == from);
    CHECK(to != from);
    CHECK(host.s().map_name == to);
    CHECK(host.s().mode == Mode::Overworld);
    CHECK_FALSE(host.s().fly);

    // each phase runs its steps in the game's order (fly_out_steps, fly_in_steps)
    auto steps = [](const auto& snaps, const std::vector<std::string>& names) {
        std::vector<int> seen;
        for (auto& s : snaps) {
            int i = static_cast<int>(std::find(names.begin(), names.end(), s->fly->step) - names.begin());
            if (seen.empty() || seen.back() != i) seen.push_back(i);
        }
        return seen;
    };
    auto out_steps = steps(out, host.data().fly_out_steps), in_steps = steps(in, host.data().fly_in_steps);
    CHECK(std::is_sorted(out_steps.begin(), out_steps.end()));
    CHECK(std::is_sorted(in_steps.begin(), in_steps.end()));
    CHECK(out_steps.size() >= 7);
    CHECK(in_steps.size() >= 6);

    // the bird comes out of its ball at the player: SpriteCB_FlyBirdLeaveBall starts it at
    // (0x76, -0x30) plus (Cos, Sin)(0x40, 0x78), about (118, 72) on the screen, and it has
    // moved a step round its circle by the first frame it is drawn
    auto first = std::find_if(out.begin(), out.end(), [](auto& s) { return s->fly->bird; });
    REQUIRE(first != out.end());
    CHECK((*first)->fly->step == "wait_bird_leave");
    CHECK(std::abs((*first)->fly->bird_x) < 0.5);
    CHECK(std::abs((*first)->fly->bird_y) < 0.5);
    // it swoops in from the right (StartFlyBirdSwoopDown: (DISPLAY_WIDTH / 2, 0) plus
    // (Cos, Sin)(0, 0x8c / 0x48), so (260, 0)), and the player gets on after jump_on_bird
    auto swoop = std::find_if(out.begin(), out.end(), [](auto& s) { return s->fly->step == "jump_on_bird"; });
    REQUIRE(swoop != out.end());
    CHECK((*swoop)->fly->bird_x == doctest::Approx(140 / 16.0));
    CHECK((*swoop)->fly->bird_y == doctest::Approx(-72 / 16.0));
    for (auto& s : out) {
        bool riding = s->fly->step == "wait_fly_off" || s->fly->step == "end";
        if (s->fly->bird) CHECK(s->fly->rider == riding);
    }
    // landing: the bird swoops in with the player on it, meeting the player's tile, (120, 72),
    // where it drops the player off, then flies round and goes back in its ball
    for (auto& s : in)
        if (s->fly->bird) CHECK(s->fly->rider == (s->fly->step == "fly_in_with_bird"));
    CHECK(std::any_of(in.begin(), in.end(), [](auto& s) {
        return s->fly->rider && std::abs(s->fly->bird_x) < 0.01 && std::abs(s->fly->bird_y) < 0.01;
    }));
    CHECK(std::any_of(in.begin(), in.end(),
                      [](auto& s) { return s->fly->step == "bird_return_to_ball" && s->fly->bird; }));
    CHECK_FALSE(in.back()->fly->bird);

    // before the bird, the banner shows the Pokémon that knows FLY (FldEff_FieldMoveShowMon;
    // outdoors on Route 104): window 0 grows from the right edge 16 pixels a frame, out to the
    // band from a quarter of the screen's height to DISPLAY_WIDTH / 2 (the game's own bound),
    // then closes to the middle
    std::vector<FieldMoveBanner> banners;
    for (auto& s : out)
        if (s->field_move_banner) {
            banners.push_back(*s->field_move_banner);
            CHECK((s->fly->step == "show_mon" || s->fly->step == "bird_leave_ball"));
        }
    for (auto& s : in) CHECK_FALSE(s->field_move_banner);
    REQUIRE(banners.size() > 10);
    CHECK(banners.front().left == 240 - 16);
    CHECK(banners.front().right == 240);
    CHECK(std::any_of(banners.begin(), banners.end(),
                      [](auto& b) { return b.left == 0 && b.right == 240 && b.top == 40 && b.bottom == 120; }));
    CHECK(banners.back().bottom - banners.back().top < 80);
    CHECK(banners.front().species == party_species(host, slot));
    CHECK(std::all_of(banners.begin(), banners.end(), [&](auto& b) { return b.species == banners.front().species; }));
}

TEST_CASE("a person on a bridge and one under it are told apart") {
    auto hp = rom_states::finished();
    auto& host = *hp;
    fly_to(host, 12, 0, "FORTREE_CITY");

    RomPlay play(host);
    auto me = [&] {
        auto& o = host.s().objects;
        return *std::find_if(o.begin(), o.end(), [](auto& x) { return x.is_player; });
    };
    play.cross(keys::Left, "ROUTE119");
    CHECK(me().level == 3);
    // the bridge over the north river: 4 at its ends, 15 (ELEVATION_MULTI_LEVEL) between
    // (data/layouts/Route119/map.bin)
    play.walk_to(18, 33);
    CHECK(elevation_at(host.grid(), 18, 33) == 15);
    CHECK(me().level == 4);
    // the long bridge at y 84 and 85, over a path at x 26 and 27: across it, round, and
    // back under it at 3, the path's elevation
    play.walk_to(26, 84);
    CHECK(elevation_at(host.grid(), 26, 84) == 15);
    CHECK(me().level == 4);
    play.walk_to(27, 88);
    CHECK(me().level == 3);
    play.walk_to(27, 84);
    CHECK(elevation_at(host.grid(), 27, 84) == 15);
    CHECK(me().level == 3);
}

TEST_CASE("Fortree's rope bridges are walked over, sagging under the player, and walked under") {
    auto hp = rom_states::finished();
    auto& host = *hp;
    fly_to(host, 12, 0, "FORTREE_CITY");
    RomPlay play(host);
    auto level = [&] {
        auto& o = host.s().objects;
        return std::find_if(o.begin(), o.end(), [](auto& x) { return x.is_player; })->level;
    };
    auto bridge_at = [&](int x, int y) {
        for (const auto& o : of_type(Game::of(host.data()).objects.find(host.grid(), "FORTREE_CITY"), "bridge.rope"))
            if (o.x == x && o.y == y) return o.piece;
        return std::string("none");
    };
    // up the first house's ladder, whose tiles lead between the levels (0), to the bridge at 4
    play.walk_to(14, 4);
    CHECK(level() == 4);
    // the game lowers the tile a person stands on (FortreeBridgePerStepCallback: 0x257 for 0x256)
    CHECK(bridge_at(14, 4) == "low");
    CHECK(bridge_at(13, 4) == "");
    play.walk_to(15, 4);
    CHECK(bridge_at(14, 4) == "");
    // under the long one, at 3, the grass's elevation: nothing sags
    play.walk_to(32, 14);
    CHECK(elevation_at(host.grid(), 32, 14) == 15);
    CHECK(level() == 3);
    CHECK(bridge_at(32, 14) == "");
}

// data/maps/Route113/map.json: a Ninja Boy at (29, 6), MOVEMENT_TYPE_BURIED. Talking to them makes them jump
// out (trainer_see.c, SetBuriedTrainerMovement).
TEST_CASE("a trainer buried in Route 113's ash is hidden until they jump out") {
    auto hp = rom_states::finished();
    auto& host = *hp;
    fly_to(host, 3, 0, "FALLARBOR_TOWN");
    RomPlay play(host);
    play.settle();
    play.cross(keys::Right, "ROUTE113");
    play.walk_to(30, 6, 400);
    auto boy = [&] {
        auto& o = host.s().objects;
        auto it = std::find_if(o.begin(), o.end(), [](auto& x) { return x.x == 29 && x.y == 6; });
        REQUIRE(it != o.end());
        return *it;
    };
    CHECK(boy().gfx == "NINJA_BOY");
    CHECK(boy().buried);
    CHECK_FALSE(boy().unearthed);
    for (const auto& o : host.s().objects) CHECK((o.buried == (o.x == 29 && o.y == 6)));
    play.face(keys::Left);
    host.step(keys::A);
    int out = 0;
    for (int i = 0; i < 120 && boy().buried; i++, out++) host.step(0);
    // once the puff of ash is at its third picture, at 6 frames each
    CHECK(out >= 12);
    // and never back into it, though the movement type changes only after the jump
    for (int i = 0; i < 60; i++) {
        CHECK_FALSE(boy().buried);
        CHECK(boy().unearthed);
        host.step(0);
    }
}

TEST_CASE("Pacifidlog's logs are the same logs while the game sinks them under the player") {
    auto hp = rom_states::finished();
    auto& host = *hp;
    fly_to(host, 17, 10, "PACIFIDLOG_TOWN");
    RomPlay play(host);
    const auto& objects = Game::of(host.data()).objects;
    auto logs_at = [&](int x, int y) {
        for (const auto& o : objects.find(host.grid(), "PACIFIDLOG_TOWN"))
            if (o.x == x && o.y == y && o.type == "logs" && !o.fragment) return o.height;
        return 0;
    };
    // south of the Pokemon Center's raft: logs of two tiles, at y 19 and 20, 21 and 22
    play.walk_to(8, 18);
    auto metatile = [&](int x, int y) { return host.grid().drawn_metatile_at(x, y); };
    CHECK(metatile(8, 19) == 0x258);
    // METATILE_Pacifidlog_*Logs_VerticalTop: afloat, awash for some frames, then sunk
    std::set<int> seen;
    for (int i = 0; i < 40; i++) {
        host.step(i < 16 ? keys::Down : 0);
        seen.insert(metatile(8, 19));
        CHECK(logs_at(8, 19) == 2);
        CHECK(logs_at(8, 21) == 2);
    }
    CHECK(seen == std::set<int>{0x258, 0x259, 0x25a});
}

TEST_CASE("Route 110's Cycling Road is ridden over and walked under") {
    auto hp = rom_states::finished();
    auto& host = *hp;
    fly_to(host, 8, 6, "MAUVILLE_CITY");
    RomPlay play(host);
    auto level = [&] {
        auto& o = host.s().objects;
        return std::find_if(o.begin(), o.end(), [](auto& x) { return x.is_player; })->level;
    };
    play.settle();
    play.cross(keys::Down, "ROUTE110");
    play.walk_to(15, 17);
    const auto at_the_gate = host.save_state();
    // data/layouts/Route110/map.bin: the grass at 3 runs on under the road at y 69 to 71
    play.walk_to(17, 70, 400);
    CHECK(elevation_at(host.grid(), 17, 70) == 15);
    CHECK(level() == 3);

    // on the Mach Bike (SELECT, as the save registers it) through the gate, a tile at a time so
    // that it doesn't coast
    host.load_state(at_the_gate);
    host.step(0);
    tap(host, keys::Select);
    for (int i = 0; i < 90; i++) host.step(0);
    auto ride = [&](uint32_t key, int x, int y) {
        auto there = [&] { return host.s().player && pos(host) == Pos{x, y}; };
        for (int i = 0; i < 60 && !there(); i++)
            for (int f = 0; f < 24; f++) host.step(f < 2 ? key : 0);
        CAPTURE(x);
        CAPTURE(y);
        REQUIRE(there());
        for (int f = 0; f < 60; f++) host.step(0);
    };
    ride(keys::Up, 1, 5);   // Route110_SeasideCyclingRoadNorthEntrance: in at its west door
    ride(keys::Up, 1, 4);
    ride(keys::Right, 12, 4);
    ride(keys::Down, 18, 17);   // and out at its east one
    ride(keys::Right, 21, 17);
    ride(keys::Up, 21, 13);
    // the ramp's foot is a way between levels (0): the rider still has the ground's there
    CHECK(elevation_at(host.grid(), 21, 13) == 0);
    CHECK(level() == 3);
    ride(keys::Up, 21, 12);
    CHECK(level() == 4);
    ride(keys::Up, 21, 8);
    ride(keys::Right, 27, 8);
    ride(keys::Down, 27, 15);   // over the path at 3 that passes here
    CHECK(elevation_at(host.grid(), 27, 15) == 15);
    CHECK(level() == 4);
}

// Route 120's south has WEATHER_SUNNY_CLOUDS (Route120_EventScript_SetWeather, from y 61 on), which
// mirrors three clouds in its ponds (src/field_weather_effect.c): sCloudSpriteMapCoords puts the
// middle of each on the north west corner of the tiles below, UpdateCloudSprite moves it a pixel
// west every other frame, and Weather_SetTargetBlendCoeffs(12, 8, 1) fades it in to 12 of 16.
TEST_CASE("clouds drift over Route 120's still water") {
    auto hp = rom_states::finished();
    GameHost& host = *hp;
    fly_to(host, 18, 3, "LILYCOVE_CITY");
    CHECK(host.s().clouds.clouds.empty());
    RomPlay play(host);
    play.cross(keys::Left, "ROUTE121");
    CHECK(host.s().clouds.clouds.empty());
    CHECK(host.s().clouds.opacity == 0);
    play.cross(keys::Left, "ROUTE120");
    REQUIRE(host.s().player->y >= 61);
    REQUIRE((host.s().clouds.clouds.size() == 3 ||
             host.run_until([](const FrameResult& r) { return r.snapshot->clouds.clouds.size() == 3; }, 300)));

    // a sprite's x has 9 bits on the hardware and its y 8: 32 by 16 tiles
    const CloudReflections first = host.s().clouds;
    CHECK(first.repeat_x == 32.f);
    CHECK(first.repeat_y == 16.f);
    CHECK(first.speed == -1.f / 32.f);
    const std::vector<Pos> tiles{{0, 66}, {5, 73}, {10, 78}};
    auto apart = [](float a, float b, float repeat) { return std::abs(std::remainder(a - b, repeat)); };
    for (size_t i = 0; i < tiles.size(); i++) {
        CHECK(apart(first.clouds[i].y, static_cast<float>(tiles[i].second) - 0.5f, 16) == 0);
        // side by side as they were made: they all move alike
        CHECK(apart(first.clouds[i].x - first.clouds[0].x, static_cast<float>(tiles[i].first), 32) == 0);
    }

    // over the map, whatever the camera does: the player walks north meanwhile
    int from = host.s().player->y;
    float before = first.clouds[0].x;
    for (int f = 1; f <= 96; f++) {
        host.step(keys::Up);
        const CloudReflections& now = host.s().clouds;
        REQUIRE(now.clouds.size() == 3);
        CHECK(apart(now.clouds[0].x, before - 1.f / 32.f, 32) == 0);
        CHECK(now.clouds[0].y == first.clouds[0].y);
        CHECK(now.opacity <= 12.f / 16.f);
        before = now.clouds[0].x;
    }
    CHECK(host.s().player->y < from);
    CHECK(host.s().clouds.opacity == 12.f / 16.f);
}

// Route 120 has WEATHER_SUNNY_CLOUDS where the player comes in from Route 121, and a coord event with
// COORD_EVENT_WEATHER_RAIN at (12, 64) (data/maps/Route120/map.json). Rain_InitVars: a drop more every
// 9 frames (rainSpriteVisibleDelay 8) up to 10 of MAX_RAIN_SPRITES (24), and a step darker every 20
// (colorMapStepDelay) up to the third.
TEST_CASE("rain comes in over Route 120") {
    auto hp = rom_states::finished();
    GameHost& host = *hp;
    fly_to(host, 18, 3, "LILYCOVE_CITY");
    CHECK(host.s().weather.kind == WeatherKind::None);   // WEATHER_SUNNY
    CHECK(host.s().weather.dark == 0);
    RomPlay play(host);
    play.cross(keys::Left, "ROUTE121");
    play.cross(keys::Left, "ROUTE120");
    REQUIRE(host.run_until([](const FrameResult& r) { return r.snapshot->weather.kind == WeatherKind::Clouds; }, 300));
    CHECK(host.s().weather.rain == 0);
    play.walk_to(12, 64);
    REQUIRE(host.run_until([](const FrameResult& r) { return r.snapshot->weather.kind == WeatherKind::Rain; }, 300));

    float rain = 0, dark = 0;
    int steps = 0;
    for (int f = 0; f < 200; f++) {
        host.step();
        const Weather& now = host.s().weather;
        REQUIRE(now.kind == WeatherKind::Rain);
        CHECK(now.rain >= rain);
        CHECK(now.dark >= dark);
        CHECK(now.flash == 0);
        steps += now.dark > dark;
        rain = now.rain, dark = now.dark;
    }
    CHECK(rain == 10.f / 24.f);
    CHECK(dark == 1);
    CHECK(steps == 3);
}

// data/maps/Route102/map.json: Youngster Calvin at (33, 14), facing down, who sees 3 tiles. The "!" is one
// picture for 60 frames (trainer_see.c, sSpriteAnim_Icons1), and Calvin comes over only once it is gone.
TEST_CASE("a trainer who sees the player gets a ! over their head") {
    auto hp = rom_states::open(State::RunningShoes);
    auto& host = *hp;
    RomPlay play(host);
    play.cross(keys::Up, "ROUTE101");
    play.cross(keys::Up, "OLDALE_TOWN");
    play.cross(keys::Left, "ROUTE102");
    play.walk_to(34, 16);
    auto calvin = [&] {
        auto& o = host.s().objects;
        auto it = std::find_if(o.begin(), o.end(), [](auto& x) { return x.x == 33 && x.y == 14; });
        REQUIRE(it != o.end());
        return *it;
    };
    CHECK(calvin().gfx == "YOUNGSTER");
    for (const auto& o : host.s().objects) CHECK(o.emote == Emote::None);
    for (int i = 0; i < 60 && calvin().emote == Emote::None; i++) host.step(host.s().player->x > 33 ? keys::Left : 0);
    CHECK(host.s().player->x == 33);
    int shown = 0;
    while (shown < 100 && calvin().emote != Emote::None) {
        for (const auto& o : host.s().objects)
            CHECK(o.emote == (o.x == 33 && o.y == 14 ? Emote::Exclamation : Emote::None));
        host.step(0);
        shown++;
    }
    // give or take the frames on which the sprite is made and taken away
    CHECK(shown >= 59);
    CHECK(shown <= 62);
}

// data/maps/Route113/map.json: COORD_EVENT_WEATHER_VOLCANIC_ASH at x 19, y 10 to 14, and SUNNY at x 14.
// Ash_Main fades it in from 0 to 16 (Weather_SetTargetBlendCoeffs(16, 0, 1)); Weather_UpdateBlend moves
// it a step every fourth frame. Its colour map is 0: no dark.
TEST_CASE("ash comes in over Route 113 and goes again") {
    auto hp = rom_states::finished();
    auto& host = *hp;
    fly_to(host, 3, 0, "FALLARBOR_TOWN");
    RomPlay play(host);
    play.settle();
    play.cross(keys::Right, "ROUTE113");
    CHECK(host.s().weather.kind != WeatherKind::Ash);
    CHECK(host.s().weather.haze == 0);
    play.walk_to(19, 11);
    REQUIRE(host.run_until([](const FrameResult& r) { return r.snapshot->weather.kind == WeatherKind::Ash; }, 300));

    float haze = host.s().weather.haze;
    CHECK(haze < 0.2f);
    int steps = 0;
    for (int f = 0; f < 120; f++) {
        host.step();
        const Weather& now = host.s().weather;
        CHECK(now.haze >= haze);
        CHECK(now.haze - haze <= 1 / 16.f);
        CHECK(now.dark == 0);
        CHECK(now.rain == 0);
        steps += now.haze > haze;
        haze = now.haze;
    }
    CHECK(haze == 1);
    CHECK(steps >= 14);

    play.walk_to(14, 11);
    REQUIRE(host.run_until([](const FrameResult& r) { return r.snapshot->weather.kind == WeatherKind::None; }, 300));
    CHECK(host.s().weather.haze == 0);
}

// Lavaridge's gym has WEATHER_FOG_HORIZONTAL (data/maps/LavaridgeTown_Gym_1F/map.json), its door is at (5, 15).
// FogHorizontal_InitAll has it all the way in as the map loads: a blend of 12 (Weather_SetTargetBlendCoeffs(12, 8, 3)).
TEST_CASE("Lavaridge's gym is full of fog, the town is not") {
    auto hp = rom_states::finished();
    auto& host = *hp;
    fly_to(host, 5, 3, "LAVARIDGE_TOWN");
    RomPlay play(host);
    play.settle();
    CHECK(host.s().weather.kind == WeatherKind::None);
    CHECK(host.s().weather.haze == 0);
    play.warp(5, 16, keys::Up, "LAVARIDGE_TOWN_GYM_1F");
    CHECK(host.s().weather.kind == WeatherKind::Fog);
    CHECK(host.s().weather.haze == 1);
    CHECK(host.s().weather.dark == 0);
}
