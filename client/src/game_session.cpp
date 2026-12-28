#include "game_session.hpp"

#include <filesystem>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <optional>
#include <string_view>

#include <godot_cpp/classes/engine.hpp>
#include <godot_cpp/classes/image.hpp>
#include <godot_cpp/classes/input_event_key.hpp>
#include <godot_cpp/classes/line_edit.hpp>
#include <godot_cpp/classes/viewport.hpp>
#include <godot_cpp/classes/window.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

#include "game_data.hpp"
#include "gbahost.h"
#include "intents.hpp"
#include "objects.hpp"
#include "rom_launcher.hpp"
#include "tiles.hpp"

using namespace godot;

namespace gba3d {

namespace {

std::optional<std::vector<uint8_t>> read_file(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return std::nullopt;
    std::vector<uint8_t> bytes{std::istreambuf_iterator<char>(f), {}};
    if (f.bad()) return std::nullopt;
    return bytes;
}

/// Write the whole file or leave the old one: the bytes go to a file beside it first.
bool write_file(const std::string& path, const std::vector<uint8_t>& bytes) {
    std::string tmp = path + ".tmp";
    {
        std::ofstream f(tmp, std::ios::binary | std::ios::trunc);
        f.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
        f.close();
        if (!f) {
            std::error_code ec;
            std::filesystem::remove(tmp, ec);
            return false;
        }
    }
    std::error_code ec;
    std::filesystem::rename(tmp, path, ec);
    if (ec) std::filesystem::remove(tmp, ec);
    return !ec;
}

}  // namespace

static FILE* scratch_open(const char* suffix) {
    const char* p = std::getenv("GBA_DUMP");
    return p ? std::fopen((std::string(p) + suffix).c_str(), "wb") : nullptr;
}
static void scratch_dump(::gh* g, GameSession& s) {
    static FILE* v = scratch_open(".rgb");
    static FILE* t = scratch_open(".txt");
    if (!v) return;
    unsigned w = 0, h = 0;
    auto* src = static_cast<const uint8_t*>(gh_video(g, &w, &h));
    std::vector<uint8_t> o(size_t(w) * h * 3);
    for (size_t i = 0; i < size_t(w) * h; i++)
        for (int c = 0; c < 3; c++) o[i * 3 + c] = src[i * 4 + c];
    std::fwrite(o.data(), 1, o.size(), v);
    const auto& n = s.snapshot();
    static int fr = 0;
    fr++;
    if (const char* at = std::getenv("STATE_AT"); at && std::atoi(at) == fr) {
        std::vector<uint8_t> b(gh_state_size(g));
        gh_save_state(g, b.data());
        if (FILE* f = scratch_open(".out.ss1")) std::fwrite(b.data(), 1, b.size(), f), std::fclose(f);
    }
    std::fprintf(t, "%s %d %d mode%d fade%.2f\n", n.map_name.c_str(), n.player ? n.player->x : -1,
                 n.player ? n.player->y : -1, int(n.mode), double(n.fade.amount));
    std::fflush(t);
}
template <class C, class H>
static void scratch_mute(C& c, H* host, ::gh* g) {
    static const bool on = std::getenv("MUTE_BGM") != nullptr;
    if (!on) return;
    (void)host;
    const uint32_t bgm = 0x03007420;
    uint32_t tracks = c.u32(bgm + 0x2c), n = c.u8(bgm + 8);
    if (tracks < 0x02000000 || n > 16) return;
    for (uint32_t i = 0; i < n; i++) {
        uint32_t a = tracks + i * 0x50;
        gh_poke8(g, a + 0x13, 0);
        gh_poke8(g, a, uint8_t(c.u8(a) | 3));
    }
}

GameSession::GameSession() = default;

std::string GameSession::unsupported_game(const std::string& code) {
    std::string known;
    for (const auto& c : emerald::Game::codes()) known += (known.empty() ? "" : ", ") + c;
    return "this ROM's game code is '" + code + "'; gba3d plays " + known + " (Pokémon Emerald (US) is BPEE)";
}

GameSession::~GameSession() {
    host_.reset();
    core_.reset();
    if (gh_) gh_close(gh_);
}

std::string GameSession::open(const std::string& rom, const std::string& save, const std::string& state) {
    // Nothing here throws (the web build can't catch exceptions): each step says what failed.
    auto close = [&](std::string why) {
        host_.reset();
        core_.reset();
        if (gh_) gh_close(gh_);
        gh_ = nullptr;
        return why;
    };
    if (gh_color_bits() != 32) return "libmgba must be built with 32-bit color";
    gh_ = gh_open(rom.c_str(), save.empty() ? nullptr : save.c_str());
    if (!gh_) return save.empty() ? "could not open ROM " + rom : "could not open ROM " + rom + " with save " + save;
    core_ = std::make_unique<emerald::MgbaCore>(gh_);
    // Which game it is: the cartridge header's game code picks the game's files. Parsing
    // them is the only parsing that may throw (make test parses every game's), and it happens
    // here, at startup, rather than the first time a view needs a table.
    std::string code = emerald::Game::code_in(*core_);
    game_ = emerald::Game::find(code);
    if (!game_) return close(unsupported_game(code));
    host_ = std::make_unique<emerald::Host>(*core_, game_->data);
    if (!host_->error().empty()) return close(host_->error());
    std::error_code ec;
    state_path = state.empty() ? std::filesystem::path(rom).replace_extension(".ss1").string() : state;
    states_ = std::make_unique<StateLibrary>(state_path, rom);
    if (!state.empty() && std::filesystem::exists(state, ec))
        if (auto err = load_state(state); !err.empty()) return close(err);
    presentation_.reset(snapshot());
    floats_version_ = -1;
    place_floats();
    windows = WindowStyles::load(game_->code);
    looks = CharacterLooks::load(game_->code);
    audio.start(this, gh_);
    return "";
}

std::string GameSession::load_state(const std::string& path) {
    auto bytes = read_file(path);
    if (!bytes || bytes->size() != gh_state_size(gh_) || !gh_load_state(gh_, bytes->data()))
        return "could not load state " + path;
    audio.clear();
    return host_->reset("state_loaded");
}

void GameSession::place_floats() {
    const emerald::MapGrid* map = grid();
    if (!map || !snapshot().map_loaded || grid_version() == floats_version_) return;
    floats_version_ = grid_version();
    presentation_.place_floats(floating_bodies(*map, *game_, snapshot().map_name));
}

double GameSession::render_frame() const {
    return presentation_.frame() + Engine::get_singleton()->get_physics_interpolation_fraction();
}

std::shared_ptr<emerald::Intent> GameSession::submit(emerald::Intent intent) {
    intent.id = ++next_intent_id_;
    auto it = host_->submit(std::move(intent));
    recent_intents_.push_front(it);
    while (recent_intents_.size() > 6) recent_intents_.pop_back();
    return it;
}

void GameSession::add_event(std::string e) {
    for (size_t i; (i = e.find('\n')) != std::string::npos;) e.replace(i, 1, " / ");
    recent_events_.push_front(std::move(e));
    while (recent_events_.size() > 10) recent_events_.pop_back();
}

void GameSession::_physics_process(double) {
    if (!host_ || !error_.empty()) return;
    // not the keys typed into a text field (the debug panel's state name)
    Control* focus = get_viewport()->gui_get_focus_owner();
    uint32_t raw = input.held(get_window()->has_focus() && !Object::cast_to<LineEdit>(focus));
    // The bridge doesn't throw: a read it can't make ends the frame with an error, and the
    // game can't go on from there, so stop stepping and let the client say why.
    for (int i = 0; i < speed; i++) {
        scratch_mute(*core_, host_.get(), gh_);
        auto r = host_->step(raw);
        scratch_dump(gh_, *this);
        if (!r.error.empty()) {
            fail(r.error);
            return;
        }
        stepped_ = true;
        steps_++;
        presentation_.update(*r.snapshot);
        place_floats();
        // only the HUD shows them, so only describe them while it's shown
        if (debug.status)
            for (const auto& e : r.events)
                if (e.kind != emerald::EventKind::PlayerStep) add_event(intents::describe(e));
    }
    audio.pump(speed == 1);
}

void GameSession::fail(const std::string& what) {
    error_ = what;
    UtilityFunctions::printerr(
        String::utf8(("the game stopped at frame " + std::to_string(snapshot().frame) + ": " + what).c_str()));
    set_physics_process(false);
}

Ref<ImageTexture> GameSession::screen() {
    if (!host_ || !stepped_) return screen_;
    if (snapshot().frame == screen_frame_) return screen_;
    screen_frame_ = snapshot().frame;
    unsigned w = 0, h = 0;
    auto* src = static_cast<const uint8_t*>(gh_video(gh_, &w, &h));
    if (!src) return screen_;
    // XBGR words, R in the low byte: RGBA with the alpha set
    // the size the core draws at (the GBA's 240x160); update() needs the texture's own size
    PackedByteArray rgba;
    rgba.resize(static_cast<int64_t>(w) * h * 4);
    uint8_t* dst = rgba.ptrw();
    for (size_t i = 0, n = static_cast<size_t>(w) * h; i < n; i++) {
        const uint8_t* s = src + i * 4;
        uint8_t* d = dst + i * 4;
        d[0] = s[0], d[1] = s[1], d[2] = s[2], d[3] = 255;
    }
    auto img =
        Image::create_from_data(static_cast<int32_t>(w), static_cast<int32_t>(h), false, Image::FORMAT_RGBA8, rgba);
    if (screen_.is_null() || screen_->get_width() != static_cast<int32_t>(w) ||
        screen_->get_height() != static_cast<int32_t>(h))
        screen_ = ImageTexture::create_from_image(img);
    else screen_->update(img);
    return screen_;
}

void GameSession::_unhandled_input(const Ref<InputEvent>& event) {
    Ref<InputEventKey> k = event;
    if (!host_ || !error_.empty() || k.is_null() || !k->is_pressed() || k->is_echo()) return;
    Key key = k->get_physical_keycode();
    if (key == KEY_SPACE) submit(emerald::Intent::advance_text());
    else if (key >= KEY_0 && key <= KEY_9) submit(emerald::Intent::choose(key - KEY_0));
    else if (key == KEY_TAB) speed = speed == 1 ? 4 : 1;
    else if (key == KEY_M) {
        audio.muted = !audio.muted;
        add_event(audio.muted ? "sound off" : "sound on");
    } else if (key == KEY_F5) save_quick_state();
    else if (key == KEY_F9) load_quick_state();
    else return;
    get_viewport()->set_input_as_handled();
}

bool GameSession::has_quick_state() const {
    std::error_code ec;
    return !state_path.empty() && std::filesystem::exists(state_path, ec);
}

std::string GameSession::save_quick_state() {
    if (state_path.empty()) return "no state file";
    return save_state_to(state_path, std::filesystem::path(state_path).filename().string());
}

std::string GameSession::load_quick_state() {
    if (!has_quick_state()) return "no saved state yet";
    return load_state_from(state_path, std::filesystem::path(state_path).filename().string());
}

std::string GameSession::save_named_state(const std::string& wanted) {
    if (!states_) return "the game has not started";
    std::string name = StateLibrary::clean(wanted);
    std::error_code ec;
    std::filesystem::create_directories(states_->folder(), ec);
    std::string said = save_state_to(states_->path_of(name).string(), name);
    // the GBA screen beside it, to tell states apart in the list
    Ref<ImageTexture> shot = screen();
    if (shot.is_valid() && shot->get_image().is_valid())
        shot->get_image()->save_png(String::utf8(states_->picture_of(name).string().c_str()));
    RomLauncher::sync_storage();
    return said;
}

std::string GameSession::load_saved_state(const SavedState& state) { return load_state_from(state.path, state.name); }

std::string GameSession::delete_saved_state(const SavedState& state) {
    if (!states_ || !states_->remove(state)) return "could not delete " + state.name;
    RomLauncher::sync_storage();
    add_event("deleted state " + state.name);
    return "deleted state " + state.name;
}

std::string GameSession::save_state_to(const std::string& path, const std::string& name) {
    if (!host_) return "the game has not started";
    std::string said;
    std::vector<uint8_t> buf(gh_state_size(gh_));
    if (!gh_save_state(gh_, buf.data())) said = "could not save state";
    else if (!write_file(path, buf)) said = "could not write state " + name;
    else {
        said = "saved state " + name;
        RomLauncher::sync_storage();   // in a browser, so the state outlives the page
    }
    add_event(said);
    return said;
}

std::string GameSession::load_state_from(const std::string& path, const std::string& name) {
    if (!host_ || !error_.empty()) return "the game has stopped";
    if (auto err = load_state(path); !err.empty()) {
        add_event(err);
        return err;
    }
    presentation_.reset(snapshot());
    floats_version_ = -1;
    place_floats();
    add_event("loaded state " + name);
    return "loaded state " + name;
}

}  // namespace gba3d
