#include "rom_menus.hpp"

#include <algorithm>
#include <set>
#include <string>

#include "doctest/doctest.h"

namespace emerald::test {

void open_start_menu(GameHost& host) {
    host.step(keys::Start);
    REQUIRE(host.run_until([](const FrameResult& r) { return r.snapshot->mode == Mode::Menu; }, 30));
    host.step(0);
}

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

}  // namespace emerald::test
