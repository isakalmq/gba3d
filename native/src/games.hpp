// The games whose data is compiled in (native/data, docs/game-data.md), found by the ROM's
// game code. Each brings its own data files; the code that reads them is the same.
#pragma once

#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

#include "data.hpp"
#include "heights.hpp"
#include "objects.hpp"
#include "tiles.hpp"

namespace emerald {

/// One game's data, parsed: addresses and names (Data), what its tiles mean (Tiles), what
/// stands on its maps (ObjectMap) and its solved tile heights (Heights).
struct Game {
    std::string code;   // the ROM header's game code: BPEE
    Data data;
    Tiles tiles;
    ObjectMap objects;
    Heights heights;
};

/// The game with this ROM header code, parsed on first use; null if none is compiled in.
/// Parsing throws std::runtime_error (or nlohmann's errors) on bad data: the tests parse
/// every game, and the client does it at startup.
const Game* find_game(std::string_view code);
/// The game codes compiled in (BPEE).
std::vector<std::string> game_codes();
/// Why a ROM with this game code can't be played: no game with that code is compiled in.
std::string unsupported_game(std::string_view code);
/// The game code in a GBA ROM's header (4 bytes at 0xAC), or "" if the image is too short.
std::string rom_game_code(std::span<const uint8_t> rom);

}  // namespace emerald
