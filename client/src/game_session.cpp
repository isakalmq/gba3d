#include "game_session.hpp"

#include <filesystem>
#include <fstream>
#include <iterator>
#include <string_view>

#include <godot_cpp/classes/engine.hpp>
#include <godot_cpp/classes/image.hpp>
#include <godot_cpp/classes/input.hpp>
#include <godot_cpp/classes/input_event_key.hpp>
#include <godot_cpp/classes/viewport.hpp>
#include <godot_cpp/classes/window.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

#include "game_data.hpp"
#include "gbahost.h"
#include "intents.hpp"

using namespace godot;
namespace keys = emerald::keys;

namespace gba3d {

namespace {

/// The game's solved tile heights, parsed once.
const emerald::Heights& game_heights() {
    static const emerald::Heights heights = emerald::Heights::parse(emerald::bpee_heights_json);
    return heights;
}

std::vector<uint8_t> read_file(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) throw std::runtime_error("can't read " + path);
    return {std::istreambuf_iterator<char>(f), {}};
}

const std::pair<Key, uint32_t> KeyMap[] = {
    {KEY_UP, keys::Up},   {KEY_DOWN, keys::Down},       {KEY_LEFT, keys::Left},       {KEY_RIGHT, keys::Right},
    {KEY_Z, keys::A},     {KEY_X, keys::B},             {KEY_ENTER, keys::Start},     {KEY_BACKSPACE, keys::Select},
    {KEY_A, keys::L},     {KEY_S, keys::R},
};

/// Raw buttons from the keyboard, passed straight to the game.
uint32_t read_raw_keys() {
    uint32_t k = 0;
    auto* input = Input::get_singleton();
    for (auto [key, bit] : KeyMap)
        if (input->is_physical_key_pressed(key)) k |= bit;
    return k;
}

}  // namespace

GameSession::GameSession() = default;

const emerald::Data& GameSession::game_data() {
    static const emerald::Data data = emerald::Data::parse(emerald::bpee_json);
    return data;
}

GameSession::~GameSession() {
    host_.reset();
    core_.reset();
    if (gh_) gh_close(gh_);
}

const emerald::Data& GameSession::data() const { return game_data(); }

const emerald::Heights& GameSession::heights() { return game_heights(); }

std::string GameSession::open(const std::string& rom, const std::string& save, const std::string& state) {
    try {
        if (gh_color_bits() != 32) return "libmgba must be built with 32-bit color";
        gh_ = gh_open(rom.c_str(), save.empty() ? nullptr : save.c_str());
        if (!gh_) return "could not open ROM " + rom;
        core_ = std::make_unique<emerald::MgbaCore>(gh_);
        host_ = std::make_unique<emerald::Host>(*core_, game_data());
        state_path = state.empty() ? std::filesystem::path(rom).replace_extension(".ss1").string() : state;
        if (!state.empty() && std::filesystem::exists(state)) load_state(state);
        presentation_.reset(snapshot());
        windows = WindowStyles::load(game_data().game_code);
        audio.start(this, gh_);
        return "";
    } catch (const std::exception& e) {
        host_.reset();
        core_.reset();
        if (gh_) gh_close(gh_);
        gh_ = nullptr;
        return e.what();
    }
}

void GameSession::load_state(const std::string& path) {
    auto bytes = read_file(path);
    if (bytes.size() != gh_state_size(gh_) || !gh_load_state(gh_, bytes.data()))
        throw std::runtime_error("could not load state " + path);
    host_->reset("state_loaded");
    audio.clear();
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
    uint32_t raw = (get_window()->has_focus() ? read_raw_keys() : 0) | script_keys;
    // An exception must not leave this callback: Godot can't unwind through it and would
    // abort. The bridge throws on a read it can't make (MemoryError) or data it lacks; the
    // game can't go on from there, so stop stepping and let the client say why.
    try {
        for (int i = 0; i < speed; i++) {
            auto r = host_->step(raw);
            stepped_ = true;
            presentation_.update(*r.snapshot);
            for (const auto& e : r.events)
                if (e.kind != "player_step") add_event(intents::describe(e));
        }
        audio.pump(speed == 1);
    } catch (const std::exception& e) {
        fail(e.what());
    } catch (...) {
        fail("unknown error");
    }
}

void GameSession::fail(const std::string& what) {
    error_ = what;
    UtilityFunctions::printerr(String::utf8(("the game stopped at frame " + std::to_string(snapshot().frame) + ": " + what).c_str()));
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
    PackedByteArray rgba;
    rgba.resize(240 * 160 * 4);
    uint8_t* dst = rgba.ptrw();
    for (int y = 0; y < 160; y++)
        for (int x = 0; x < 240; x++) {
            const uint8_t* s = src + (y * w + x) * 4;
            uint8_t* d = dst + (y * 240 + x) * 4;
            d[0] = s[0], d[1] = s[1], d[2] = s[2], d[3] = 255;
        }
    auto img = Image::create_from_data(240, 160, false, Image::FORMAT_RGBA8, rgba);
    if (screen_.is_null()) screen_ = ImageTexture::create_from_image(img);
    else screen_->update(img);
    return screen_;
}

void GameSession::_unhandled_input(const Ref<InputEvent>& event) {
    Ref<InputEventKey> k = event;
    if (!host_ || !error_.empty() || k.is_null() || !k->is_pressed() || k->is_echo()) return;
    Key key = k->get_physical_keycode();
    std::string name = std::filesystem::path(state_path).filename().string();
    if (key == KEY_SPACE) submit(emerald::Intent::advance_text());
    else if (key >= KEY_0 && key <= KEY_9) submit(emerald::Intent::choose(key - KEY_0));
    else if (key == KEY_TAB) speed = speed == 1 ? 4 : 1;
    else if (key == KEY_M) {
        audio.muted = !audio.muted;
        add_event(audio.muted ? "sound off" : "sound on");
    }
    else if (key == KEY_F5 && !state_path.empty()) {
        std::vector<uint8_t> buf(gh_state_size(gh_));
        if (!gh_save_state(gh_, buf.data())) return;
        std::ofstream(state_path, std::ios::binary).write(reinterpret_cast<const char*>(buf.data()), buf.size());
        add_event("saved state " + name);
    } else if (key == KEY_F9 && std::filesystem::exists(state_path)) {
        try {
            load_state(state_path);
        } catch (const std::exception& e) {
            add_event(e.what());
            return;
        }
        presentation_.reset(snapshot());
        add_event("loaded state " + name);
    } else return;
    get_viewport()->set_input_as_handled();
}

}  // namespace gba3d
