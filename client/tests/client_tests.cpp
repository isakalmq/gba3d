// Presentation, the text's keypad icons and the intent descriptions: no Godot, no ROM.
#include <string>
#include <vector>

#include "doctest/doctest.h"
#include "intents.hpp"
#include "presentation.hpp"
#include "text_icons.hpp"

using namespace emerald;
using gba3d::Presentation;
using gba3d::TileVec;

namespace {

ObjectInfo object(int slot, int x, int y, bool player = false) {
    ObjectInfo o{};
    o.slot = slot;
    o.local_id = player ? 0xFF : slot;
    o.gfx_id = player ? 0 : 7;
    o.x = x, o.y = y, o.prev_x = x, o.prev_y = y;
    o.facing = o.movement_dir = Dir::South;
    o.is_player = player;
    return o;
}

/// A loaded map with the player (slot 0) at (x, y) and nothing else.
Snapshot field(uint32_t frame, int x, int y) {
    Snapshot s;
    s.frame = frame;
    s.mode = Mode::Overworld;
    s.map_group = 0, s.map_num = 9;
    s.map_loaded = true;
    s.objects.push_back(object(0, x, y, true));
    PlayerInfo p{};
    p.x = x, p.y = y;
    p.facing = Dir::South;
    p.object_slot = 0;
    s.player = p;
    return s;
}

}  // namespace

TEST_SUITE("client") {
    TEST_CASE("a step glides over the game's frames") {
        Presentation pres;
        pres.reset(field(100, 5, 5));
        REQUIRE(pres.player());
        CHECK(pres.player()->at(100) == TileVec(5, 5));

        auto s = field(101, 5, 6);
        s.objects[0].step_frames = 16;   // a walk
        pres.update(s);
        const auto& t = *pres.player();
        CHECK(t.from == TileVec(5, 5));
        CHECK(t.to == TileVec(5, 6));
        CHECK(t.duration == 16);
        CHECK(t.at(101 + 8).y == doctest::Approx(5.5f));
        CHECK(t.at(101 + 16) == TileVec(5, 6));
        CHECK(t.at(500) == TileVec(5, 6));
    }

    TEST_CASE("a run takes 8 frames when the game doesn't say") {
        Presentation pres;
        pres.reset(field(0, 2, 2));
        auto s = field(1, 3, 2);
        s.player->running = true;
        pres.update(s);
        CHECK(pres.player()->duration == 8);
    }

    TEST_CASE("a warp snaps instead of gliding") {
        Presentation pres;
        pres.reset(field(0, 2, 2));
        pres.update(field(1, 12, 9));   // more than two tiles at once
        CHECK(pres.player()->from == TileVec(12, 9));
        CHECK(pres.player()->at(1) == TileVec(12, 9));
    }

    TEST_CASE("a ledge jump goes on to the landing tile") {
        Presentation pres;
        pres.reset(field(0, 4, 4));
        auto s = field(1, 4, 5);   // the game moves onto the ledge tile first
        s.objects[0].jumping = true;
        pres.update(s);
        const auto& t = *pres.player();
        CHECK(t.jump);
        CHECK(t.duration == 32);
        CHECK(t.to == TileVec(4, 6));
        CHECK(t.hop(1 + 16) > 0.9f);   // near the top halfway
        CHECK(t.hop(1 + 32) == 0.f);
    // halfway the game moves it on to the landing tile, where the track already goes
        auto s2 = field(17, 4, 6);
        pres.update(s2);
        CHECK(pres.player()->to == TileVec(4, 6));
        CHECK(pres.player()->start_frame == 1);
    }

    TEST_CASE("an icon over someone's head pops up and drops back") {
        Presentation pres;
        auto s = field(0, 4, 4);
        pres.reset(s);
        CHECK(pres.player()->emote == Emote::None);
        s.frame = 10;
        s.objects[0].emote = Emote::Exclamation;
        pres.update(s);
        // SpriteCB_TrainerIcons adds sYVelocity, from -5 and one more each frame, until it is back
        int offset = 0, speed = -5;
        for (int f = 1; f <= 20; f++) {
            s.frame = 10 + static_cast<uint32_t>(f);
            pres.update(s);
            offset += speed;
            speed = offset ? speed + 1 : 0;
            CHECK(pres.player()->emote_rise(10 + f) == doctest::Approx(-offset / 16.f));
        }
        s.objects[0].emote = Emote::None;
        pres.update(s);
        CHECK(pres.player()->emote == Emote::None);
    }

    TEST_CASE("someone buried stays down until they jump out of the ground") {
        Presentation pres;
        auto s = field(0, 4, 4);
        s.objects.push_back(object(1, 6, 4, false));
        s.objects[1].buried = true;
        pres.reset(s);
        const auto& t = pres.tracks().at(1);
        CHECK(t.sunk(0) == 1.f);
        CHECK(t.hop(0) == 0.f);
        CHECK(pres.scattered(6, 4, 0) == 0.f);
        s.frame = 10;
        s.objects[1].buried = false;
        s.objects[1].unearthed = true;
        pres.update(s);
        CHECK(t.sunk(10) == 1.f);
        CHECK(t.sunk(14) == doctest::Approx(0.5f));
        CHECK(t.sunk(18) == 0.f);
        // the heap goes as they come out of it, and only theirs
        CHECK(pres.scattered(6, 4, 10) == 0.f);
        CHECK(pres.scattered(6, 4, 14) == doctest::Approx(0.5f));
        CHECK(pres.scattered(6, 4, 18) == 1.f);
        CHECK(pres.scattered(7, 4, 18) == 0.f);
        CHECK(t.hop(10) == 0.f);
        CHECK(t.hop(10 + 7) == 1.f);   // sJumpY_High, an entry a frame
        CHECK(t.hop(10 + 16) == 0.f);
        CHECK(t.at(26) == TileVec(6, 4));
        // someone who was out when the map loaded doesn't jump
        pres.reset(s);
        CHECK(pres.tracks().at(1).sunk(10) == 0.f);
        CHECK(pres.tracks().at(1).hop(14) == 0.f);
        CHECK(pres.scattered(6, 4, 10) == 1.f);
    }

    TEST_CASE("the jump onto the surfing Pokémon hops one tile, whatever sprite the player changes to") {
        Presentation pres;
        pres.reset(field(0, 4, 13));
        auto s = field(1, 4, 14);   // the game moves the player and changes their sprite at once
        s.objects[0].mounting = true;
        s.objects[0].step_frames = 32;
        s.objects[0].gfx_id = 2;
        pres.update(s);
        const auto& t = *pres.player();
        CHECK(t.gfx_id == 2);
        CHECK(t.jump);
        CHECK(t.from == TileVec(4, 13));
        CHECK(t.to == TileVec(4, 14));
        CHECK(t.duration == 32);
        CHECK(t.hop(1 + 16) > 0.9f);
        CHECK(t.at(1 + 32) == TileVec(4, 14));
        // someone else in an object's slot starts where they are
        auto other = field(40, 4, 14);
        other.objects.push_back(object(1, 2, 2, false));
        pres.update(other);
        other = field(41, 4, 14);
        other.objects.push_back(object(1, 3, 2, false));
        other.objects[1].gfx_id = 8;
        pres.update(other);
        CHECK(pres.tracks().at(1).from == TileVec(3, 2));
    }

    TEST_CASE("crossing a connection moves the tracks with the coordinates") {
        Presentation pres;
        pres.reset(field(0, 10, 0));
        auto s = field(1, 10, -1);   // stepping north out of the map
        s.objects[0].step_frames = 16;
        pres.update(s);
    // the next map loads: its coordinates are 20 tiles further down, the step carries on
        auto next = field(2, 10, 19);
        next.map_num = 10;
        next.map_shift = MapShift{0, 20};
        pres.update(next);
        const auto& t = *pres.player();
        CHECK(t.from == TileVec(10, 20));
        CHECK(t.to == TileVec(10, 19));
        CHECK(t.start_frame == 1);
    }

    TEST_CASE("with no map loaded the tracks hold, then snap") {
        Presentation pres;
        pres.reset(field(0, 3, 3));
        Snapshot loading;
        loading.frame = 1;
        pres.update(loading);
        CHECK(pres.player()->at(1) == TileVec(3, 3));
        pres.update(field(2, 4, 3));   // back, one tile on: a snap, not a step
        CHECK(pres.player()->from == TileVec(4, 3));
    }

    TEST_CASE("doors move between frames and hold while no map is loaded") {
        Presentation pres;
        auto s = field(10, 3, 3);
        s.doors = {{5, 8, 0.5f, 0.05f}, {9, 9, 1, 0}};
        pres.reset(s);
        CHECK(pres.door_open(5, 8, 10) == doctest::Approx(0.5f));
        CHECK(pres.door_open(5, 8, 10.5) == doctest::Approx(0.525f));
        CHECK(pres.door_open(5, 8, 100) == 1);
        CHECK(pres.door_open(9, 9, 10.5) == 1);
        CHECK(pres.door_open(1, 1, 10) == 0);
        Snapshot loading;
        loading.frame = 11;
        pres.update(loading);
        CHECK(pres.door_open(9, 9, 11) == 1);   // the last picture, under the fade
        pres.update(field(12, 3, 3));
        CHECK(pres.door_open(9, 9, 12) == 0);
    }

    TEST_CASE("logs sink under the player's steps, frame by frame, and are gone on another map") {
        Presentation pres;
        pres.reset(field(10, 5, 4));
        const std::vector<gba3d::FloatingBody> logs{{5, 5, 1, 2, 0.13f, {{0.f}, 0.15f, 0.15f, 0.2f, 1.f, 0.4f}}};
        pres.place_floats(logs);
        const float rest = *pres.float_top(5, 5, 10);
        auto s = field(11, 5, 5);
        s.objects[0].step_frames = 16;
        pres.update(s);
        CHECK(*pres.float_top(5, 5, 11) == doctest::Approx(rest).epsilon(0.1));   // they have only set off
        for (uint32_t f = 12; f < 72; f++) {
            s.frame = f;
            pres.update(s);
        }
        const float sunk = *pres.float_top(5, 5, 71);
        CHECK(sunk < rest - 0.1f);
        pres.update(s);   // the same frame again: no time has passed
        CHECK(*pres.float_top(5, 5, 71) == sunk);
        s.frame = 72;
        s.map_num = 10;
        pres.update(s);
        CHECK_FALSE(pres.float_top(5, 5, 72));
    }

    TEST_CASE("objects that leave are dropped") {
        Presentation pres;
        auto s = field(0, 1, 1);
        s.objects.push_back(object(3, 6, 6));
        pres.reset(s);
        CHECK(pres.tracks().size() == 2);
        pres.update(field(1, 1, 1));
        CHECK(pres.tracks().size() == 1);
    }

    TEST_CASE("keypad icons split out of text") {
        auto runs = gba3d::text_runs("{DPAD_UPDOWN}PICK {A_BUTTON}NEXT {B_BUTTON}CANCEL");
        REQUIRE(runs.size() == 6);
        CHECK(runs[0].icon);
        CHECK(runs[0].dpad);
        CHECK(runs[1].text == "PICK ");
        CHECK(runs[2].icon);
        CHECK(runs[2].text == "A");
        CHECK(runs[3].text == "NEXT ");
        CHECK(runs[4].text == "B");
        CHECK(runs[5].text == "CANCEL");

        auto plain = gba3d::text_runs("a {not an icon} and {START_BUTTON}");
        REQUIRE(plain.size() == 2);
        CHECK(plain[0].text == "a {not an icon} and ");
        CHECK(plain[1].text == "START");
        CHECK(gba3d::text_runs("no braces").size() == 1);
        CHECK(gba3d::text_runs("open { only")[0].text == "open { only");
    }

    TEST_CASE("intents describe themselves") {
        auto press = Intent::press(keys::L | keys::A, 4);
        press.id = 3;
        CHECK(gba3d::intents::describe(press) == "#3 press 201 x4");
        auto face = Intent::face(Dir::West);
        face.id = 4;
        CHECK(gba3d::intents::describe(face) == "#4 face West");
    }

}  // TEST_SUITE
