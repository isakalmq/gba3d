#include "rom.hpp"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>
#include <mutex>
#include <set>
#include <stdexcept>

#include "game_data.hpp"
#include "gbahost.h"

#include <unistd.h>

namespace fs = std::filesystem;

namespace emerald::test {

const Data& bpee() {
    static const Data data = Data::parse(bpee_json);
    return data;
}

// -- GameHost -----------------------------------------------------------------------------------

namespace {
int64_t test_clock_ms() {
    if (const char* v = std::getenv("EMERALD_TEST_CLOCK")) return std::stoll(v) * 1000;
    return 1765537200000;   // 2025-12-12 11:00 UTC
}
}  // namespace

GameHost::GameHost(const std::string& rom, bool check_rom, const std::string& save) {
    gh_ = gh_open(rom.c_str(), save.empty() ? nullptr : save.c_str());
    if (!gh_) throw std::runtime_error("mGBA can't open " + rom);
    // The game reads the time from the cartridge's clock (Match Call, berries, tides): run it
    // on emulated time from a fixed moment, so a test doesn't depend on when it runs.
    clock_ms_ = test_clock_ms();
    gh_set_clock(gh_, clock_ms_);
    core_ = std::make_unique<MgbaCore>(gh_);
    host_ = std::make_unique<Host>(*core_, bpee(), check_rom);
    if (!host_->error().empty()) throw std::runtime_error("the host can't start: " + host_->error());
}

GameHost::~GameHost() {
    host_.reset();
    core_.reset();
    if (gh_) gh_close(gh_);
}

void GameHost::advance_clock(int minutes) {
    clock_ms_ += int64_t{minutes} * 60'000;
    gh_set_clock(gh_, clock_ms_);
}

const MapGrid& GameHost::grid() const {
    if (!host_->grid()) throw std::runtime_error("no map grid");
    return *host_->grid();
}

std::shared_ptr<Intent> GameHost::run_intent(Intent it, int max_frames) {
    auto intent = host_->submit(std::move(it));
    for (int i = 0; i < max_frames && !intent->finished(); i++) step();
    if (!intent->finished()) host_->cancel("timeout");
    return intent;
}

std::optional<FrameResult> GameHost::run_until(const std::function<bool(const FrameResult&)>& pred, int max_frames) {
    for (int i = 0; i < max_frames; i++) {
        auto r = step();
        if (pred(r)) return r;
    }
    return std::nullopt;
}

std::vector<uint8_t> GameHost::save_state() {
    std::vector<uint8_t> state(gh_state_size(gh_));
    if (state.empty() || !gh_save_state(gh_, state.data())) throw std::runtime_error("the core can't save states");
    return state;
}

void GameHost::load_state(const std::vector<uint8_t>& state) {
    if (!gh_load_state(gh_, state.data())) throw std::runtime_error("the core can't load the state");
    if (auto& err = host_->reset("state_loaded"); !err.empty())
        throw std::runtime_error("the host can't read the state: " + err);
}

// -- RomStates ----------------------------------------------------------------------------------

namespace rom_states {
namespace {

std::string env(const char* name) {
    const char* v = std::getenv(name);
    return v ? v : "";
}

/// The repository: the nearest directory up from here (or the working directory) holding
/// native/data/bpee.json.
std::optional<fs::path> repo() {
    for (const fs::path& start : {fs::path(__FILE__).parent_path(), fs::current_path()})
        for (auto dir = fs::absolute(start); !dir.empty(); dir = dir.parent_path()) {
            if (fs::exists(dir / "native" / "data" / "bpee.json")) return dir;
            if (dir == dir.parent_path()) break;
        }
    return std::nullopt;
}

std::vector<uint8_t> read_file(const fs::path& p) {
    std::ifstream in(p, std::ios::binary);
    return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}

/// The cache directory for this ROM: named by a hash of its bytes (64-bit FNV-1a) and Version.
fs::path cache_dir() {
    std::string root = env("EMERALD_STATES");
    fs::path dir = !root.empty() ? fs::path(root) : repo().value_or(fs::temp_directory_path()) / "build" / "rom-states";
    uint64_t h = 0xcbf29ce484222325ull;
    for (uint8_t b : read_file(rom())) h = (h ^ b) * 0x100000001b3ull;
    char name[40];
    std::snprintf(name, sizeof name, "%012llx-v%d", static_cast<unsigned long long>(h & 0xFFFFFFFFFFFFull), Version);
    return dir / name;
}

const char* state_name(State s) {
    switch (s) {
        case State::Truck: return "Truck";
        case State::Littleroot: return "Littleroot";
        case State::RunningShoes: return "RunningShoes";
    }
    return "?";
}

std::vector<uint8_t> get(State state);

std::vector<uint8_t> build(State state) {
    auto host = state == State::Truck ? std::make_unique<GameHost>(rom())
                                      : open(static_cast<State>(static_cast<int>(state) - 1));
    RomPlay play(*host);
    using namespace keys;
    switch (state) {
        case State::Truck: play.new_game(); break;

        case State::Littleroot:
            play.warp(4, 2, Right, "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F");   // Mom walks you in
            play.warp(8, 2, Up, "LITTLEROOT_TOWN_BRENDANS_HOUSE_2F");
            play.walk_to(5, 2);
            play.set_clock(5, 1);
            play.warp(7, 1, Up, "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F");      // the TV with Mom
            play.warp(8, 8, Down, "LITTLEROOT_TOWN");
            play.warp(14, 8, Up, "LITTLEROOT_TOWN_MAYS_HOUSE_1F");
            play.warp(2, 2, Up, "LITTLEROOT_TOWN_MAYS_HOUSE_2F");
            play.walk_to(5, 3);
            play.use(5, 4);                                                // May comes in
            play.warp(1, 1, Up, "LITTLEROOT_TOWN_MAYS_HOUSE_1F");
            play.warp(2, 8, Down, "LITTLEROOT_TOWN");
            play.walk_to(5, 9);
            play.face(Down);
            break;

        case State::RunningShoes:
            play.walk_to(11, 1);                         // the twin sends you to Birch
            play.cross(Up, "ROUTE101");                  // Birch chased by a Zigzagoon
            play.walk_to(8, 14);
            play.use(7, 14);                             // his bag: a starter, a battle, the lab
            play.warp(6, 12, Down, "LITTLEROOT_TOWN");
            play.cross(Up, "ROUTE101");
            // mashing A only ever uses the first move, and the rival's starter is strong
            // against yours: train first, healing in Oldale between rounds
            for (int round = 0; round < 3; round++) {
                play.wild_battles(3);
                play.cross(Up, "OLDALE_TOWN");
                play.warp(6, 16, Up, "OLDALE_TOWN_POKEMON_CENTER_1F");
                play.walk_to(7, 4);
                play.use(7, 3);                          // the nurse, across the counter
                play.warp(7, 8, Down, "OLDALE_TOWN");
                if (round < 2) play.cross(Down, "ROUTE101");
            }
            play.cross(Up, "ROUTE103");
            play.walk_to(10, 4);
            play.use(10, 3);                             // the rival battle
            if (host->s().map_name != "ROUTE103") play.fail("lost to the rival");
            play.cross(Down, "OLDALE_TOWN");
            play.cross(Down, "ROUTE101");
            play.cross(Down, "LITTLEROOT_TOWN");
            play.warp(7, 16, Up, "LITTLEROOT_TOWN_PROFESSOR_BIRCHS_LAB");   // the Pokédex
            play.warp(6, 12, Down, "LITTLEROOT_TOWN");
            play.walk_to(10, 9);                         // Mom brings the shoes
            if (!host->s().player || !host->s().player->has_running_shoes) play.fail("no running shoes");
            break;
    }
    play.settle();
    return host->save_state();
}

std::recursive_mutex gate;
std::map<State, std::vector<uint8_t>> loaded;

std::vector<uint8_t> get(State state) {
    std::lock_guard lock(gate);
    if (auto it = loaded.find(state); it != loaded.end()) return it->second;
    fs::path file = cache_dir() / (std::string(state_name(state)) + ".ss1");
    std::vector<uint8_t> bytes;
    if (fs::exists(file)) bytes = read_file(file);
    else {
        bytes = build(state);
        fs::create_directories(file.parent_path());
        fs::path tmp = file;
        tmp += "." + std::to_string(::getpid()) + ".tmp";   // several test processes may be making it
        std::ofstream(tmp, std::ios::binary)
            .write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
        fs::rename(tmp, file);
    }
    return loaded[state] = bytes;
}

}  // namespace

std::string rom() {
    std::string path = env("EMERALD_ROM");
    if (path.empty())
        if (auto r = repo(); r && fs::exists(*r / "build" / "emerald.gba"))
            path = (*r / "build" / "emerald.gba").string();
    if (!path.empty() && fs::exists(path)) return path;
    throw std::runtime_error(
        (path.empty() ? std::string("No Pokémon Emerald (US) ROM") : "EMERALD_ROM=" + path + " doesn't exist") +
        " for the real-ROM tests: build build/emerald.gba with `make rom` "
        "(needs git, build-essential, libpng-dev, binutils-arm-none-eabi) or set EMERALD_ROM.");
}

std::unique_ptr<GameHost> open(State state) {
    auto bytes = get(state);
    auto host = std::make_unique<GameHost>(rom());
    host->load_state(bytes);
    host->step(0);
    return host;
}

std::unique_ptr<GameHost> boot() { return std::make_unique<GameHost>(rom()); }

/// The finished game's battery save.
fs::path finished_save() {
    std::string path = env("EMERALD_FINISHED_SAVE");
    if (!path.empty()) return path;
    return repo().value_or(fs::current_path()) / "native" / "tests" / "saves" / "emerald_finished.sav";
}

std::unique_ptr<GameHost> finished() {
    auto save = finished_save();
    if (!fs::exists(save)) throw std::runtime_error("no finished save at " + save.string());
    std::lock_guard lock(gate);
    // the game writes to its battery save, so it runs on a copy; the state is cached per save
    // (by a hash of its bytes) as well as per ROM
    uint64_t hash = 1469598103934665603ull;   // FNV-1a
    for (uint8_t byte : read_file(save)) hash = (hash ^ byte) * 1099511628211ull;
    fs::path file = cache_dir() / ("Finished-" + std::to_string(hash) + ".ss1");
    fs::path copy = fs::temp_directory_path() / ("gba3d-finished-" + std::to_string(::getpid()) + ".sav");
    fs::copy_file(save, copy, fs::copy_options::overwrite_existing);
    auto host = std::make_unique<GameHost>(rom(), true, copy.string());
    if (fs::exists(file)) host->load_state(read_file(file));
    else {
        // the title screen, then CONTINUE (the main menu's first item with a save)
        RomPlay play(*host);
        play.mash_until([](const Snapshot& s) { return s.mode == Mode::Overworld && !s.map_name.empty(); }, 20000,
                        "the finished game's overworld");
        play.settle();
        auto bytes = host->save_state();
        fs::create_directories(file.parent_path());
        fs::path tmp = file;
        tmp += "." + std::to_string(::getpid()) + ".tmp";   // several test processes may be making it
        std::ofstream(tmp, std::ios::binary)
            .write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
        fs::rename(tmp, file);
    }
    host->step(0);
    return host;
}

}  // namespace rom_states

// -- RomPlay ------------------------------------------------------------------------------------

namespace {

struct StepDir {
    Dir dir;
    uint32_t key;
    int dx, dy;
};

constexpr StepDir Steps[] = {
    {Dir::North, keys::Up, 0, -1},
    {Dir::South, keys::Down, 0, 1},
    {Dir::West, keys::Left, -1, 0},
    {Dir::East, keys::Right, 1, 0},
};

const StepDir& step_of_key(uint32_t key) {
    for (auto& s : Steps)
        if (s.key == key) return s;
    throw std::invalid_argument("not a direction key");
}

}  // namespace

void RomPlay::fail(const std::string& why) const {
    auto& snap = s();
    std::string msg = why + " (frame " + std::to_string(snap.frame) + ", " + mode_name(snap.mode) + " " + snap.screen +
                      " " + snap.map_name;
    if (snap.player) msg += " (" + std::to_string(snap.player->x) + "," + std::to_string(snap.player->y) + ")";
    msg += ", text '" + (snap.text ? snap.text->box() : std::string()) + "')";
    size_t from = log_.size() > 20 ? log_.size() - 20 : 0;
    for (size_t i = from; i < log_.size(); i++) msg += "\n" + log_[i];
    throw std::runtime_error(msg);
}

void RomPlay::note(const std::string& what) {
    log_.push_back(std::to_string(s().frame) + ": " + what + " [" + mode_name(s().mode) + " " + s().map_name + "]");
}

bool RomPlay::free() const {
    auto& snap = s();
    return snap.mode == Mode::Overworld && !snap.script_running && !snap.field_locked && snap.player &&
           !snap.player->moving;
}

void RomPlay::frames(int n, uint32_t keys) {
    for (int i = 0; i < n; i++) h_.step(keys);
}

void RomPlay::mash_until(const std::function<bool(const Snapshot&)>& done, int max_frames, const std::string& what) {
    for (int f = 0; f < max_frames; f++) {
        if (done(s())) return;
        h_.step((f / 4) % 2 == 0 ? keys::A : 0);
    }
    fail("timed out waiting for " + what);
}

void RomPlay::settle(int max_frames) {
    int free_frames = 0;
    for (int f = 0; f < max_frames; f++) {
        if (free()) {
            if (++free_frames >= 20) return;
            h_.step(0);
            continue;
        }
        free_frames = 0;
        h_.step((f / 4) % 2 == 0 ? keys::A : 0);
    }
    fail("timed out waiting for the player to be free");
}

void RomPlay::new_game() {
    mash_until([](const Snapshot& s) { return s.mode == Mode::Overworld && s.map_name == "INSIDE_OF_TRUCK"; }, 20000,
               "the truck");
    settle();
    note("new game");
}

bool RomPlay::walkable(int x, int y, Pos goal) const {
    auto& g = h_.grid();
    auto [w, hgt] = g.map_bounds();
    if (x < 0 || y < 0 || x >= w || y >= hgt) return false;
    if (Pos{x, y} == goal) return true;   // a door is entered by walking into it
    if (collision_at(g, x, y) != 0) return false;
    auto it = h_.data().mb_names.find(behavior_at(g, x, y));
    std::string mb = it != h_.data().mb_names.end() ? it->second : "";
    if (mb.starts_with("MB_JUMP_") || mb.find("WATER") != std::string::npos || mb == "MB_DEEP_SAND") return false;
    for (auto& o : s().objects)
        if (!o.is_player && !o.invisible && o.x == x && o.y == y) return false;
    return true;
}

std::optional<uint32_t> RomPlay::next_step(int x, int y) const {
    // Where the walk stands: a tile, and the elevation the player has on it. A bridge people
    // also pass under is one tile at two elevations.
    struct At {
        Pos tile;
        int elevation;
        auto operator<=>(const At&) const = default;
    };
    auto& g = h_.grid();
    auto& p = *s().player;
    auto me = std::find_if(s().objects.begin(), s().objects.end(), [](auto& o) { return o.is_player; });
    At start{{p.x, p.y}, me != s().objects.end() ? me->elevation : 0};
    Pos goal{x, y};
    std::map<At, At> from{{start, start}};
    std::deque<At> queue{start};
    while (!queue.empty()) {
        At c = queue.front();
        queue.pop_front();
        if (c.tile == goal) {
            while (from.at(c) != start) c = from.at(c);
            for (auto& st : Steps)
                if (st.dx == c.tile.first - start.tile.first && st.dy == c.tile.second - start.tile.second)
                    return st.key;
            return std::nullopt;
        }
        for (auto& st : Steps) {
            Pos n{c.tile.first + st.dx, c.tile.second + st.dy};
            if (!walkable(n.first, n.second, goal)) continue;
            // src/event_object_movement.c IsElevationMismatchAt and ObjectEventUpdateElevation
            int e = elevation_at(g, n.first, n.second);
            if (e != 0 && e != gen3::MultiLevel && c.elevation != 0 && c.elevation != e) continue;
            At next{n, e == gen3::MultiLevel ? c.elevation : e};
            if (from.emplace(next, c).second) queue.push_back(next);
        }
    }
    return std::nullopt;
}

void RomPlay::walk_to(int x, int y, int max_steps) {
    std::string map = s().map_name;
    note("walk to (" + std::to_string(x) + "," + std::to_string(y) + ")");
    int stuck = 0;
    for (int i = 0; i < max_steps && stuck < 8; i++) {
        if (!free()) settle();
        if (s().map_name != map) return;
        auto p = *s().player;
        if (p.x == x && p.y == y) return;
        auto key = next_step(x, y);
        if (!key) fail("no path to (" + std::to_string(x) + "," + std::to_string(y) + ")");
        step(*key);
        auto& q = s().player;
        // a turn in place is progress once; a script pushing the player back is not
        bool same_tile = q && q->x == p.x && q->y == p.y;
        stuck = same_tile && q->facing == p.facing ? stuck + 1 : 0;
        if (same_tile && q->facing != p.facing) stuck++;
    }
    fail("never reached (" + std::to_string(x) + "," + std::to_string(y) + ")");
}

void RomPlay::step(uint32_t key) {
    auto p = *s().player;
    std::string map = s().map_name;
    for (int f = 0; f < 40; f++) {
        h_.step(key);
        auto& q = s().player;
        if (!q || s().mode != Mode::Overworld || q->x != p.x || q->y != p.y || q->facing != p.facing ||
            s().map_name != map)
            break;
    }
    h_.step(0);   // release
    for (int f = 0; f < 60 && !(free() || s().mode != Mode::Overworld); f++) h_.step(0);
}

std::vector<Pos> RomPlay::reachable(Pos start) const {
    std::vector<Pos> out;
    std::set<Pos> seen{start};
    std::deque<Pos> queue{start};
    while (!queue.empty()) {
        Pos c = queue.front();
        queue.pop_front();
        out.push_back(c);
        for (auto& st : Steps) {
            Pos n{c.first + st.dx, c.second + st.dy};
            if (walkable(n.first, n.second, {-1, -1}) && seen.insert(n).second) queue.push_back(n);
        }
    }
    return out;
}

void RomPlay::cross(uint32_t key, const std::string& to) {
    note("cross to " + to);
    if (!free()) settle();
    auto& st = step_of_key(key);
    auto& g = h_.grid();
    auto [w, hgt] = g.map_bounds();
    // the map buffer holds a margin of the connected map, so the tile beyond the edge can be checked too
    auto on_edge = [&](Pos c) {
        bool edge = st.dy == -1   ? c.second == 0
                    : st.dy == 1  ? c.second == hgt - 1
                    : st.dx == -1 ? c.first == 0
                                  : c.first == w - 1;
        return edge && defined_at(g, c.first + st.dx, c.second + st.dy) &&
               collision_at(g, c.first + st.dx, c.second + st.dy) == 0;
    };
    auto tiles = reachable({s().player->x, s().player->y});
    auto edge = std::find_if(tiles.begin(), tiles.end(), on_edge);
    if (edge == tiles.end()) fail("no way to the edge toward " + to);
    walk_to(edge->first, edge->second);
    for (int i = 0; i < 10 && s().map_name != to; i++) {
        if (!free()) settle();
        if (s().map_name != to) step(key);
    }
    if (s().map_name != to) fail("never reached " + to);
    settle();
}

void RomPlay::warp(int x, int y, uint32_t dir, const std::string& to) {
    std::string map = s().map_name;
    walk_to(x, y);
    // some warps fire on stepping onto them, doors and exit mats on walking into them
    int tries = 0;
    for (int f = 0; f < 600 && s().map_name == map; f++) {
        if (free() && tries++ < 5) step(dir);
        else h_.step(0);
    }
    if (s().map_name == map) fail("no warp at (" + std::to_string(x) + "," + std::to_string(y) + ")");
    settle();
    if (!to.empty() && s().map_name != to) fail("expected " + to);
    note("warped to " + s().map_name);
}

void RomPlay::set_clock(int x, int y) {
    h_.host().raw_keys = 0;
    h_.run_intent(Intent::interact_at(x, y));
    mash_until([](const Snapshot& s) { return s.mode == Mode::Screen; }, 2000, "the clock screen");
    frames(60);
    frames(4, keys::A);   // confirm the time
    frames(60);
    frames(4, keys::Up);   // NO -> YES
    frames(10);
    frames(4, keys::A);
    settle();
    note("clock set");
}

void RomPlay::face(uint32_t key) {
    h_.host().raw_keys = 0;
    auto r = h_.run_intent(Intent::face(step_of_key(key).dir));
    if (r->status != IntentStatus::Done) fail("turning: " + r->reason);
    frames(10);
}

void RomPlay::use(int x, int y) {
    h_.host().raw_keys = 0;
    auto r = h_.run_intent(Intent::interact_at(x, y));
    if (r->status != IntentStatus::Done)
        fail("interacting with (" + std::to_string(x) + "," + std::to_string(y) + "): " + r->reason);
    settle();
}

std::pair<Pos, Pos> RomPlay::grass_pair() {
    auto& g = h_.grid();
    int grass = h_.data().behavior("MB_TALL_GRASS");
    for (auto c : reachable({s().player->x, s().player->y})) {
        if (behavior_at(g, c.first, c.second) != grass) continue;
        for (auto& st : Steps) {
            Pos n{c.first + st.dx, c.second + st.dy};
            if (behavior_at(g, n.first, n.second) == grass && walkable(n.first, n.second, {-1, -1})) return {c, n};
        }
    }
    fail("no tall grass here");
}

void RomPlay::wild_battles(int count, int max_steps) {
    std::string map = s().map_name;
    auto [a, b] = grass_pair();
    int battles = 0;
    Pos target = a;
    for (int i = 0; i < max_steps && battles < count; i++) {
        Pos p{s().player->x, s().player->y};
        if (p == target) target = target == a ? b : a;
        auto key = next_step(target.first, target.second);
        if (!key) fail("lost the grass");
        step(*key);
        if (s().mode == Mode::Overworld) continue;
        // a battle (or something else) took over: click through it
        bool battle = false;
        for (int f = 0; f < 20000 && !free(); f++) {
            battle |= s().battle.has_value();
            h_.step((f / 4) % 2 == 0 ? keys::A : 0);
        }
        if (battle) {
            battles++;
            note("wild battle " + std::to_string(battles));
        }
        if (s().map_name != map) fail("left the map during wild battles (whited out?)");
    }
    if (battles < count) fail("only " + std::to_string(battles) + " wild battles");
    settle();
}

}  // namespace emerald::test
