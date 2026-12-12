// The real game for the tests: a host over libmgba on a ROM (GameHost), the checkpoints the
// real-ROM tests start from (RomStates), and a player that reaches them by playing (RomPlay).
#pragma once

#include <cstdint>
#include <functional>
#include <memory>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "controller.hpp"
#include "data.hpp"
#include "host.hpp"
#include "map_grid.hpp"
#include "memory.hpp"
#include "snapshot.hpp"

struct gh;

namespace emerald::test {

/// Emerald's data, parsed once.
const Data& bpee();

using Pos = std::pair<int, int>;

/// mGBA on a ROM with the bridge's host over it.
class GameHost {
public:
    /// Throws std::runtime_error if the ROM can't be opened. check_rom: see Host. With a save,
    /// the game boots with that battery save (a .sav, which the game also writes to).
    explicit GameHost(const std::string& rom, bool check_rom = true, const std::string& save = "");
    ~GameHost();
    GameHost(const GameHost&) = delete;
    GameHost& operator=(const GameHost&) = delete;

    Host& host() { return *host_; }
    MgbaCore& core() { return *core_; }
    const Data& data() const { return bpee(); }
    const Snapshot& s() const { return *host_->snapshot(); }
    std::shared_ptr<const Snapshot> snapshot() const { return host_->snapshot(); }
    /// The grid; fails the test if there is none.
    const MapGrid& grid() const;
    std::shared_ptr<const MapGrid> grid_ptr() const { return host_->grid(); }

    FrameResult step(std::optional<uint32_t> keys = std::nullopt) { return host_->step(keys); }
    std::shared_ptr<Intent> submit(Intent it) { return host_->submit(std::move(it)); }
    /// Submit and step until the intent finishes (cancelled after max_frames).
    std::shared_ptr<Intent> run_intent(Intent it, int max_frames = 3000);
    /// Step until pred holds for a frame's result; nothing if it never did.
    std::optional<FrameResult> run_until(const std::function<bool(const FrameResult&)>& pred, int max_frames = 600);

    std::vector<uint8_t> save_state();
    void load_state(const std::vector<uint8_t>& state);

private:
    ::gh* gh_ = nullptr;
    std::unique_ptr<MgbaCore> core_;
    std::unique_ptr<Host> host_;
};

// -- map-coordinate queries on a grid -----------------------------------------------------------

inline int collision_at(const MapGrid& g, int x, int y) { return g.collision(x + G::MapOffset, y + G::MapOffset); }
inline int behavior_at(const MapGrid& g, int x, int y) { return g.behavior_at(x + G::MapOffset, y + G::MapOffset); }
inline bool defined_at(const MapGrid& g, int x, int y) { return g.defined(x + G::MapOffset, y + G::MapOffset); }

// -- checkpoints --------------------------------------------------------------------------------

/// The checkpoints, in story order. Each starts from the one before it.
enum class State {
    /// A new game (default gender and name), the player in the moving truck.
    Truck,
    /// The intro done (Mom, the clock, the TV, meeting May in her room), the player outside
    /// below Brendan's door at (5, 9), facing south. No Pokémon yet.
    Littleroot,
    /// Birch saved, a starter trained in Route 101's grass, the rival beaten on Route 103, the
    /// Pokédex from the lab and the Running Shoes from Mom: the player in Littleroot at (10, 9).
    RunningShoes,
};

/// Game states for the real-ROM tests, reached by playing a new game from boot (RomPlay) and
/// kept as savestates so each test starts from one in a moment.
///
/// The ROM is EMERALD_ROM, or build/emerald.gba (`make rom` builds it from the decomp).
/// Without either, open() and boot() fail the test that asked, saying how to get one. States
/// are cached in build/rom-states (EMERALD_STATES overrides it) per ROM and per Version:
/// bump Version whenever a route changes, so stale states are rebuilt.
namespace rom_states {
constexpr int Version = 2;

/// The ROM's path; throws, saying how to get one, when there is none.
std::string rom();
/// A host on the real ROM at the state, one frame on so the snapshot and grid are current.
std::unique_ptr<GameHost> open(State state);
/// A host on the real ROM just booted.
std::unique_ptr<GameHost> boot();

/// A finished game, for what the route above doesn't reach (Match Call, Fly, the late
/// story): a battery save with the game beaten, EMERALD_FINISHED_SAVE or
/// build/saves/emerald_finished.sav. Like the ROM, it is never committed. Nothing when there
/// is none: tests that need it then say so and pass without checking anything (see
/// FINISHED_SAVE_OR_RETURN).
std::optional<std::string> finished_save();
/// A host on the real ROM booted with a copy of the finished save, CONTINUE picked: the
/// player standing where the save was made, free to walk. Cached as a savestate like the
/// checkpoints. Fails the test if there is no finished save.
std::unique_ptr<GameHost> finished();
}  // namespace rom_states

/// The first line of a test that needs the finished game: returns (the test passing, with a
/// message) when there is no finished save.
#define FINISHED_SAVE_OR_RETURN()                                                                   \
    do {                                                                                            \
        if (!::emerald::test::rom_states::finished_save()) {                                        \
            MESSAGE("no finished save (EMERALD_FINISHED_SAVE or build/saves/emerald_finished.sav)"); \
            return;                                                                                 \
        }                                                                                           \
    } while (0)

// -- playing ------------------------------------------------------------------------------------

/// Plays the real game from boot the way a person would: mashes through the intro, walks with
/// held d-pad keys along a path found on the map grid, and clicks through scripts.
class RomPlay {
public:
    explicit RomPlay(GameHost& host) : h_(host) {}

    /// Throws std::runtime_error with the game's state and the last steps taken.
    [[noreturn]] void fail(const std::string& why) const;

    /// The player can walk: overworld mode with nothing running.
    bool free() const;

    void frames(int n, uint32_t keys = 0);
    /// Tap A (4 frames on, 4 off) until done holds.
    void mash_until(const std::function<bool(const Snapshot&)>& done, int max_frames, const std::string& what);
    /// Click through whatever the game is doing (text, cutscenes, yes/no: the default, usually
    /// YES) until the player can walk again, and stays able to for a moment.
    void settle(int max_frames = 6000);
    /// Boot and mash through the title screen, the professor's speech (default gender and
    /// name) and the truck ride, to the player standing in the truck.
    void new_game();
    /// Walk to (x, y) on the current map, clicking through any script on the way. Stops early
    /// if the map changes.
    void walk_to(int x, int y, int max_steps = 200);
    /// Hold a direction until the player has moved a tile, turned, or the game took over.
    void step(uint32_t key);
    /// Walk to the nearest tile on the map's edge that way, then across the map connection
    /// there until the map is `to`.
    void cross(uint32_t key, const std::string& to);
    /// Walk onto (x, y), then hold `dir` into the warp there until the next map is loaded and
    /// the player can walk in it.
    void warp(int x, int y, uint32_t dir, const std::string& to = "");
    /// Set the wall clock at (x, y): confirm the time shown, then answer YES to "Is this the
    /// correct time?", whose cursor starts on NO.
    void set_clock(int x, int y);
    /// Turn the player toward key's direction without walking.
    void face(uint32_t key);
    /// Face (x, y) next to the player and press A; click through what follows.
    void use(int x, int y);
    /// A pair of side-by-side tall grass tiles reachable on this map, nearest first.
    std::pair<Pos, Pos> grass_pair();
    /// Walk back and forth in tall grass until `count` wild battles have started (each is
    /// clicked through: FIGHT, first move, until it ends).
    void wild_battles(int count, int max_steps = 2000);

private:
    const Snapshot& s() const { return h_.s(); }
    void note(const std::string& what);
    bool walkable(int x, int y, Pos goal) const;
    /// The key of the first step of a shortest walk to (x, y), or nothing if there is none.
    std::optional<uint32_t> next_step(int x, int y) const;
    /// Tiles reachable on foot from start, nearest first.
    std::vector<Pos> reachable(Pos start) const;

    GameHost& h_;
    std::vector<std::string> log_;
};

}  // namespace emerald::test
