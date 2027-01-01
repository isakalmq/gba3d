// A game's files, together: its data (symbols, constants, maps), what its tiles mean, the
// objects its metatiles draw, its solved heights and how its ground looks. One set per game,
// compiled in (game_data.hpp) and chosen by the ROM's game code, so code that needs a table
// asks the game it is drawing (Game::of a grid's data) instead of assuming Emerald.
#pragma once

#include <string>
#include <string_view>
#include <vector>

#include "data.hpp"
#include "grass_profiles.hpp"
#include "heights.hpp"
#include "memory.hpp"
#include "objects.hpp"
#include "tiles.hpp"

namespace emerald {

class Game {
public:
    std::string code;   // the cartridge header's game code (BPEE)
    Data data;
    Tiles tiles;
    ObjectMap objects;
    Heights heights;
    /// How each of heights.ground_classes is drawn, by index.
    std::vector<GroundLook> ground_looks;
    GrassProfiles grass_profiles;

    /// The compiled-in game with this game code, parsed on first use; nullptr for a game the
    /// library has no files for. Parsing throws on a malformed file (make test parses them all).
    static const Game* find(std::string_view code);
    /// The game a Data belongs to: the game it was parsed for, or the compiled-in game of its
    /// game code. Throws std::out_of_range for a game the library has no files for.
    static const Game& of(const Data& d);
    /// The game codes the library has files for.
    static std::vector<std::string> codes();

    /// Where every GBA cartridge header keeps its 4-character game code.
    static constexpr uint32_t CodeAddress = 0x080000AC;
    /// The game code of a ROM (a cartridge image or a running core).
    static std::string code_in(Memory& rom);

    Game(const Game&) = delete;
    Game& operator=(const Game&) = delete;

private:
    Game() = default;
    friend struct GameLoader;
};

}  // namespace emerald
