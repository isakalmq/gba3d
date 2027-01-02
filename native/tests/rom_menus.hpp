// The real game's menus for the tests: opening them, and flying from the party's.
#pragma once

#include <array>
#include <cstdint>
#include <string>

#include "rom.hpp"

namespace emerald::test {

void open_start_menu(GameHost& host);

/// The moves of the Pokémon in a party slot (0 for an empty one). struct Pokemon (100 bytes):
/// personality and OT id, then 48 bytes of four 12-byte substructs, XORed with
/// personality ^ otId and in an order chosen by personality % 24; the attacks are the moves
/// (include/pokemon.h, src/pokemon.c GetSubstruct).
std::array<int, 4> party_moves(GameHost& host, int slot);

/// Press a key as a person does: 4 frames on, 4 off.
void tap(GameHost& host, uint32_t key);

/// Open the map to pick where to fly to, in a finished game. Returns the party slot that flies.
int open_fly_map(GameHost& host);

/// Fly to a town, by its square on the map (src/data/region_map/region_map_sections.json).
void fly_to(GameHost& host, int x, int y, const std::string& map);

}  // namespace emerald::test
